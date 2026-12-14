"""Risk control endpoints — pause, resume, emergency stop."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import Broker, DbSession, Risk
from app.services.risk.state import save_control_state, sync_daily_stats
from app.services.risk import limits as risk_limits
from app.api.rate_limit import bot_control_limiter
from app.config import get_settings
from app.schemas.core import RiskStatusOut

router = APIRouter(prefix="/api", tags=["risk"])


@router.get("/risk/status", response_model=RiskStatusOut)
async def get_risk_status(risk: Risk, broker: Broker, db: DbSession):
    await sync_daily_stats(db, risk)
    status = risk.get_status()
    positions = await broker.get_positions()
    market_open = await broker.is_market_open()
    settings = get_settings()

    warnings: list[str] = []
    if status["daily_loss_pct"] > 80:
        warnings.append(f"Daily loss at {status['daily_loss_pct']:.0f}% of limit")
    if not market_open:
        warnings.append("Market is currently closed")
    if status["emergency_stopped"]:
        warnings.append("EMERGENCY STOP is active")

    return RiskStatusOut(
        bot_running=status["bot_running"],
        paper_mode=status["paper_mode"],
        emergency_stopped=status["emergency_stopped"],
        daily_loss_usd=status["daily_loss_usd"],
        max_daily_loss_usd=status["max_daily_loss_usd"],
        daily_loss_pct=status["daily_loss_pct"],
        open_positions=len(positions),
        max_open_positions=settings.max_open_positions,
        trades_today=status["trades_today"],
        trading_allowed=status["bot_running"] and market_open,
        market_open=market_open,
        risk_warnings=warnings,
    )


@router.post("/bot/pause", dependencies=[Depends(bot_control_limiter)])
async def pause_bot(risk: Risk, db: DbSession):
    risk.pause()
    await save_control_state(db, risk)
    return {"status": "paused", "message": "Bot has been manually paused. No new trades will execute."}


@router.post("/bot/resume", dependencies=[Depends(bot_control_limiter)])
async def resume_bot(risk: Risk, db: DbSession):
    if risk.get_status()["emergency_stopped"]:
        raise HTTPException(
            status_code=400,
            detail="Cannot resume: emergency stop is active. Reset it first (POST /api/bot/reset-emergency).",
        )
    risk.resume()
    await save_control_state(db, risk)
    return {"status": "running", "message": "Bot resumed."}


@router.post("/bot/emergency-stop", dependencies=[Depends(bot_control_limiter)])
async def emergency_stop(risk: Risk, broker: Broker, db: DbSession):
    risk.emergency_stop()
    await save_control_state(db, risk)

    # Close all positions on emergency stop and record every close as an order
    from app.services.strategy.order_recorder import record_broker_order

    positions = await broker.get_positions()
    closed: list[str] = []
    failed: list[str] = []
    for pos in positions:
        order = await broker.close_position(pos.ticker)
        if order and order.status not in ("rejected", "error", "cancelled"):
            closed.append(pos.ticker)
            await record_broker_order(db, order, reason="emergency_stop", paper_mode=broker.is_paper)
        else:
            failed.append(pos.ticker)

    message = "Emergency stop activated."
    if closed:
        message += f" Close orders sent for {len(closed)} position(s)."
    if failed:
        message += f" FAILED to close: {', '.join(failed)} — check the broker manually."
    return {
        "status": "emergency_stopped",
        "message": message,
        "positions_closed": closed,
        "positions_failed": failed,
    }


@router.post("/bot/reset-emergency", dependencies=[Depends(bot_control_limiter)])
async def reset_emergency(risk: Risk, db: DbSession):
    """Clear the emergency stop. The bot stays PAUSED until resumed explicitly."""
    risk.reset_emergency_stop()
    risk.pause()
    await save_control_state(db, risk)
    return {"status": "paused", "message": "Emergency stop cleared. Bot is paused; press Resume to start trading."}


@router.get("/risk/limits")
async def get_risk_limits():
    return risk_limits.describe_limits()


@router.put("/risk/limits", dependencies=[Depends(bot_control_limiter)])
async def update_risk_limits(changes: dict[str, float], db: DbSession):
    """Change risk limits. They can only be made stricter than the .env values."""
    try:
        clean = risk_limits.validate_limits(changes)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    risk_limits.apply_limits(clean)
    await risk_limits.save_limits(db, clean)
    return risk_limits.describe_limits()
