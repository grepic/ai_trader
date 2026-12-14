"""Persist broker orders and keep their status in sync with the broker.

Every order that leaves the app (bot entries, stop-loss / take-profit exits,
manual closes, emergency stop) gets an Order row, so the P&L tracker and the
daily loss limit see all of them.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.core import Order, SystemLog, TradeDecision
from app.services.broker.base import BrokerClient, BrokerOrder

logger = logging.getLogger(__name__)

OPEN_STATUSES = ("pending", "partially_filled")


async def record_broker_order(
    db: AsyncSession,
    order: BrokerOrder,
    reason: str,
    trade_decision_id: str | None = None,
    paper_mode: bool = True,
) -> Order:
    row = Order(
        trade_decision_id=trade_decision_id,
        broker_order_id=order.broker_order_id,
        ticker=order.ticker,
        side=order.side,
        order_type=order.order_type,
        quantity=order.quantity,
        limit_price=order.limit_price,
        filled_price=order.filled_price,
        filled_quantity=order.filled_quantity,
        status=order.status,
        paper_mode=paper_mode,
        submitted_at=order.submitted_at or datetime.now(timezone.utc),
        filled_at=order.filled_at,
        error_message=order.error_message,
    )
    db.add(row)
    db.add(SystemLog(
        level="INFO",
        component="orders",
        message=f"{reason}: {order.side.upper()} {order.quantity:g} {order.ticker} -> {order.status}",
        ticker=order.ticker,
        data={"broker_order_id": order.broker_order_id, "reason": reason},
    ))
    await db.flush()
    return row


async def reconcile_open_orders(db: AsyncSession, broker: BrokerClient) -> int:
    """
    Ask the broker for the latest status of every order we still think is open.
    A real broker (Alpaca) accepts a market order first and fills it a moment
    later, so without this step orders would stay "pending" forever.
    Returns the number of orders whose status changed.
    """
    result = await db.execute(select(Order).where(Order.status.in_(OPEN_STATUSES)))
    changed = 0
    for row in result.scalars().all():
        if not row.broker_order_id:
            continue
        latest = await broker.get_order(row.broker_order_id)
        if latest is None or latest.status == row.status:
            continue
        row.status = latest.status
        row.filled_price = latest.filled_price
        row.filled_quantity = latest.filled_quantity
        row.filled_at = latest.filled_at
        row.error_message = latest.error_message
        changed += 1
        if latest.status == "filled" and row.trade_decision_id:
            decision = await db.get(TradeDecision, row.trade_decision_id)
            if decision:
                decision.executed = True
        logger.info("Order %s %s %s -> %s", row.ticker, row.side, row.broker_order_id, latest.status)
    if changed:
        await db.flush()
    return changed
