"""Backtesting endpoint."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.deps import DbSession
from app.models.core import AISignal
from app.schemas.core import AISignalOut, BacktestRequest, BacktestResult
from app.services.backtesting.engine import BacktestEngine, HistoricalSignal
from app.services.strategy.strategies import STRATEGIES, evaluate_strategies

router = APIRouter(prefix="/api/backtest", tags=["backtest"])


async def _stored_signals(db, tickers: list[str], start: date, end: date, strategy: str) -> list[HistoricalSignal]:
    """AI signals the bot produced in the period that the chosen strategy would trade."""
    rows = await db.execute(
        select(AISignal).where(
            AISignal.ticker.in_([t.upper() for t in tickers]),
            AISignal.created_at >= datetime.combine(start, time.min, timezone.utc),
            AISignal.created_at < datetime.combine(end + timedelta(days=1), time.min, timezone.utc),
        )
    )
    out: list[HistoricalSignal] = []
    for sig in rows.scalars().all():
        decision = evaluate_strategies(AISignalOut.model_validate(sig), [strategy])
        if decision.should_trade and decision.action in ("BUY", "SELL"):
            out.append(HistoricalSignal(
                day=sig.created_at.date(),
                ticker=sig.ticker,
                action=decision.action,
                confidence=sig.confidence,
                size_multiplier=decision.size_multiplier,
            ))
    return out


@router.post("/run", response_model=BacktestResult)
async def run_backtest(request: BacktestRequest, db: DbSession):
    if request.strategy not in STRATEGIES:
        raise HTTPException(status_code=400, detail=f"Unknown strategy. Choose one of: {', '.join(STRATEGIES)}")
    if not request.tickers:
        raise HTTPException(status_code=400, detail="At least one ticker is required")
    try:
        start = date.fromisoformat(request.start_date)
        end = date.fromisoformat(request.end_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Dates must be YYYY-MM-DD")
    if (end - start).days < 1:
        raise HTTPException(status_code=400, detail="end_date must be after start_date")

    signals = await _stored_signals(db, request.tickers, start, end, request.strategy)
    engine = BacktestEngine(max_trade_size_usd=request.max_trade_size_usd)
    # Price download is blocking: run it off the event loop
    result = await asyncio.get_running_loop().run_in_executor(
        None,
        lambda: engine.run(
            tickers=request.tickers,
            start_date=request.start_date,
            end_date=request.end_date,
            initial_capital=request.initial_capital,
            strategy=request.strategy,
            signals=signals or None,
        ),
    )
    return BacktestResult(**result)
