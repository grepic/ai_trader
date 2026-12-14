"""Shared risk engine instance + database persistence of its state.

The API (pause / resume / emergency stop) and the background scheduler MUST
use the same RiskEngine, otherwise pressing "emergency stop" in the dashboard
would not stop the bot. Always get it through get_risk_engine().
"""

from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.core import UserConfig
from app.services.risk.engine import RiskEngine

logger = logging.getLogger(__name__)

_CONTROL_KEY = "bot_control_state"
_risk_engine: RiskEngine | None = None


def get_risk_engine() -> RiskEngine:
    global _risk_engine
    if _risk_engine is None:
        _risk_engine = RiskEngine()
    return _risk_engine


def reset_risk_engine() -> None:
    """Testing helper: drop the shared instance."""
    global _risk_engine
    _risk_engine = None


async def save_control_state(db: AsyncSession, risk: RiskEngine) -> None:
    value = json.dumps(risk.export_control_state())
    row = (await db.execute(select(UserConfig).where(UserConfig.key == _CONTROL_KEY))).scalar_one_or_none()
    if row:
        row.value = value
    else:
        db.add(UserConfig(key=_CONTROL_KEY, value=value, description="Pause / emergency stop state"))
    await db.flush()


async def load_control_state(db: AsyncSession, risk: RiskEngine) -> None:
    row = (await db.execute(select(UserConfig).where(UserConfig.key == _CONTROL_KEY))).scalar_one_or_none()
    if not row:
        return
    try:
        risk.import_control_state(json.loads(row.value))
        logger.warning("Restored bot control state: %s", row.value)
    except (ValueError, TypeError) as e:
        logger.error("Invalid stored bot control state %r: %s", row.value, e)


async def sync_daily_stats(db: AsyncSession, risk: RiskEngine) -> None:
    """Recalculate today's realized P&L and trade counts from the order table."""
    from app.services.strategy.pnl_tracker import PnLTracker

    tracker = PnLTracker()
    realized = await tracker.get_daily_realized_pnl(db)
    per_ticker = await tracker.get_trades_per_ticker_today(db)
    risk.sync_daily_stats(realized, sum(per_ticker.values()), per_ticker)
