"""Risk limits that can be changed from the dashboard.

Safety rule: the values in .env are the outer bounds. The dashboard can make a
limit STRICTER (smaller trade size, fewer positions, higher confidence
threshold...) but never looser than .env. Loosening requires editing .env and
restarting, on purpose.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.core import UserConfig

logger = logging.getLogger(__name__)

_KEY = "risk_limits"

# field -> (kind, absolute_min, absolute_max)
#   "ceiling": value may go down from the .env value, not up
#   "floor":   value may go up from the .env value, not down
#   "range":   free within the absolute bounds
EDITABLE: dict[str, tuple[str, float, float]] = {
    "max_daily_loss_usd": ("ceiling", 1, 1e9),
    "max_trade_size_usd": ("ceiling", 1, 1e9),
    "max_open_positions": ("ceiling", 1, 1000),
    "max_trades_per_day": ("ceiling", 1, 10_000),
    "max_trades_per_ticker_per_day": ("ceiling", 1, 1000),
    "max_ticker_exposure_usd": ("ceiling", 1, 1e9),
    "min_confidence_to_trade": ("floor", 0, 100),
    "trade_cooldown_seconds": ("floor", 0, 86_400),
    "stop_loss_pct": ("range", 0.5, 50),
    "take_profit_pct": ("range", 0.5, 100),
}

_env_values: dict[str, Any] | None = None


def _env() -> dict[str, Any]:
    """Snapshot of the .env values, taken before any dashboard override."""
    global _env_values
    if _env_values is None:
        s = get_settings()
        _env_values = {k: getattr(s, k) for k in EDITABLE}
    return _env_values


def reset_limits_snapshot() -> None:
    """Testing helper."""
    global _env_values
    _env_values = None


def describe_limits() -> dict[str, Any]:
    s = get_settings()
    env = _env()
    out = {}
    for field, (kind, lo, hi) in EDITABLE.items():
        if kind == "ceiling":
            allowed = [lo, env[field]]
        elif kind == "floor":
            allowed = [env[field], hi]
        else:
            allowed = [lo, hi]
        out[field] = {"value": getattr(s, field), "env_value": env[field], "kind": kind, "allowed": allowed}
    return out


def validate_limits(changes: dict[str, Any]) -> dict[str, Any]:
    """Return cleaned values or raise ValueError with a readable message."""
    env = _env()
    clean: dict[str, Any] = {}
    errors: list[str] = []
    for field, raw in changes.items():
        if field not in EDITABLE:
            errors.append(f"{field}: not editable")
            continue
        kind, lo, hi = EDITABLE[field]
        try:
            value = float(raw)
        except (TypeError, ValueError):
            errors.append(f"{field}: not a number")
            continue
        if isinstance(env[field], int):
            value = int(value)
        if value < lo or value > hi:
            errors.append(f"{field}: must be between {lo:g} and {hi:g}")
        elif kind == "ceiling" and value > env[field]:
            errors.append(f"{field}: cannot be higher than the .env value {env[field]}")
        elif kind == "floor" and value < env[field]:
            errors.append(f"{field}: cannot be lower than the .env value {env[field]}")
        else:
            clean[field] = value
    if errors:
        raise ValueError("; ".join(errors))
    return clean


def apply_limits(values: dict[str, Any]) -> None:
    s = get_settings()
    _env()  # make sure the snapshot exists before changing anything
    for field, value in values.items():
        object.__setattr__(s, field, value)


async def save_limits(db: AsyncSession, values: dict[str, Any]) -> None:
    row = (await db.execute(select(UserConfig).where(UserConfig.key == _KEY))).scalar_one_or_none()
    current = json.loads(row.value) if row else {}
    current.update(values)
    if row:
        row.value = json.dumps(current)
    else:
        db.add(UserConfig(key=_KEY, value=json.dumps(current), description="Risk limits set in the dashboard"))
    await db.flush()


async def load_limits(db: AsyncSession) -> None:
    row = (await db.execute(select(UserConfig).where(UserConfig.key == _KEY))).scalar_one_or_none()
    if not row:
        return
    try:
        stored = json.loads(row.value)
        # Re-validate: if .env became stricter, stored values that are now too loose are dropped
        clean = {}
        for field, value in stored.items():
            try:
                clean.update(validate_limits({field: value}))
            except ValueError as e:
                logger.warning("Ignoring stored risk limit: %s", e)
        apply_limits(clean)
        logger.info("Applied dashboard risk limits: %s", clean)
    except (ValueError, TypeError) as e:
        logger.error("Invalid stored risk limits %r: %s", row.value, e)
