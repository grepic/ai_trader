"""Realized P&L tracker — calculates trade-by-trade profit/loss from order history.

Every filled order is replayed in time order per ticker. Buys open lots, sells
consume the oldest open lots first (FIFO). Each consumed piece becomes one
closed trade with a real entry and exit price, so wins and losses are actual
results, not estimates.
"""

from __future__ import annotations

import logging
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.core import Order

logger = logging.getLogger(__name__)


@dataclass
class ClosedTrade:
    ticker: str
    quantity: float
    entry_price: float
    exit_price: float
    exit_at: datetime | None

    @property
    def pnl(self) -> float:
        return (self.exit_price - self.entry_price) * self.quantity


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def match_fifo(orders: Iterable[Order]) -> list[ClosedTrade]:
    """Pair filled buys and sells per ticker using FIFO lots."""
    lots: dict[str, deque[list[float]]] = defaultdict(deque)  # ticker -> [[qty, price], ...]
    closed: list[ClosedTrade] = []
    ordered = sorted(
        (o for o in orders if o.status == "filled" and o.filled_price),
        key=lambda o: _as_utc(o.filled_at or o.submitted_at or o.created_at) or datetime.min.replace(tzinfo=timezone.utc),
    )
    for o in ordered:
        qty = float(o.filled_quantity or o.quantity or 0.0)
        if qty <= 0:
            continue
        price = float(o.filled_price)
        if o.side == "buy":
            lots[o.ticker].append([qty, price])
            continue
        remaining = qty
        queue = lots[o.ticker]
        while remaining > 1e-9 and queue:
            lot = queue[0]
            take = min(lot[0], remaining)
            closed.append(ClosedTrade(o.ticker, take, lot[1], price, _as_utc(o.filled_at)))
            lot[0] -= take
            remaining -= take
            if lot[0] <= 1e-9:
                queue.popleft()
        if remaining > 1e-9:
            logger.warning("Sell of %s %.4f has no matching buy lots (%.4f unmatched)", o.ticker, qty, remaining)
    return closed


def _day_bounds(target: date) -> tuple[datetime, datetime]:
    start = datetime.combine(target, datetime.min.time()).replace(tzinfo=timezone.utc)
    end = datetime.combine(target, datetime.max.time()).replace(tzinfo=timezone.utc)
    return start, end


class PnLTracker:
    """Recalculates realized P&L from order history each time (persists nothing)."""

    async def _filled_orders(self, db: AsyncSession) -> list[Order]:
        result = await db.execute(select(Order).where(Order.status == "filled"))
        return list(result.scalars().all())

    async def get_closed_trades(self, db: AsyncSession, report_date: date | None = None) -> list[ClosedTrade]:
        """Closed (round-trip) trades whose exit happened on `report_date` (UTC)."""
        start, end = _day_bounds(report_date or datetime.now(timezone.utc).date())
        trades = match_fifo(await self._filled_orders(db))
        return [t for t in trades if t.exit_at and start <= t.exit_at <= end]

    async def get_daily_realized_pnl(self, db: AsyncSession, report_date: date | None = None) -> float:
        """Sum of realized P&L for positions (partly) closed on a given date."""
        trades = await self.get_closed_trades(db, report_date)
        return round(sum(t.pnl for t in trades), 2)

    async def get_orders_today(self, db: AsyncSession, report_date: date | None = None) -> list[Order]:
        start, end = _day_bounds(report_date or datetime.now(timezone.utc).date())
        result = await db.execute(
            select(Order).where(
                Order.status == "filled",
                Order.filled_at >= start,
                Order.filled_at <= end,
            )
        )
        return list(result.scalars().all())

    async def get_trade_stats_today(self, db: AsyncSession, report_date: date | None = None) -> dict[str, Any]:
        """
        Win/loss stats from real closed trades today.

        total_trades = filled orders today (entries and exits);
        winning/losing = closed round trips today with positive/negative P&L.
        """
        orders_today = await self.get_orders_today(db, report_date)
        closed = await self.get_closed_trades(db, report_date)

        # Merge partial fills of the same exit into one result per ticker+exit time
        merged: dict[tuple[str, datetime | None], float] = defaultdict(float)
        for t in closed:
            merged[(t.ticker, t.exit_at)] += t.pnl

        wins = sum(1 for p in merged.values() if p > 0)
        losses = sum(1 for p in merged.values() if p < 0)
        best = max(merged.items(), key=lambda kv: kv[1], default=None)
        worst = min(merged.items(), key=lambda kv: kv[1], default=None)

        return {
            "total_trades": len(orders_today),
            "closed_trades": len(merged),
            "winning_trades": wins,
            "losing_trades": losses,
            "best_trade_ticker": best[0][0] if best else None,
            "best_trade_pl": round(best[1], 2) if best else None,
            "worst_trade_ticker": worst[0][0] if worst else None,
            "worst_trade_pl": round(worst[1], 2) if worst else None,
        }

    async def get_trades_per_ticker_today(self, db: AsyncSession) -> dict[str, int]:
        """New entries (filled buys) per ticker today — used for trade-count limits."""
        counts: dict[str, int] = defaultdict(int)
        for o in await self.get_orders_today(db):
            if o.side == "buy":
                counts[o.ticker] += 1
        return dict(counts)
