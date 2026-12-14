"""US stock market (NYSE/Nasdaq) regular trading hours, without any network calls."""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
OPEN_TIME = time(9, 30)
CLOSE_TIME = time(16, 0)

# Full-day NYSE holidays (official calendar). Extend yearly.
NYSE_HOLIDAYS: set[date] = {
    # 2025
    date(2025, 1, 1), date(2025, 1, 9), date(2025, 1, 20), date(2025, 2, 17), date(2025, 4, 18),
    date(2025, 5, 26), date(2025, 6, 19), date(2025, 7, 4), date(2025, 9, 1), date(2025, 11, 27),
    date(2025, 12, 25),
    # 2026
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3), date(2026, 5, 25),
    date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25),
    # 2027
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26), date(2027, 5, 31),
    date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6), date(2027, 11, 25), date(2027, 12, 24),
}


def is_market_open(now: datetime | None = None) -> bool:
    """True during regular hours (9:30–16:00 New York time) on trading days."""
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(NEW_YORK)
    if local.weekday() >= 5 or local.date() in NYSE_HOLIDAYS:
        return False
    return OPEN_TIME <= local.time() < CLOSE_TIME


def session_elapsed_fraction(now: datetime | None = None) -> float:
    """Share of today's regular session that has passed (0..1)."""
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(NEW_YORK)
    start = datetime.combine(local.date(), OPEN_TIME, NEW_YORK)
    end = datetime.combine(local.date(), CLOSE_TIME, NEW_YORK)
    if local <= start:
        return 0.0
    if local >= end:
        return 1.0
    return (local - start) / (end - start)


def relative_volume(volume_today: float, avg_daily_volume: float, now: datetime | None = None) -> float | None:
    """
    Today's volume compared with the normal pace for this time of day.
    1.0 means normal; 2.0 means twice the usual volume so far.
    """
    if not avg_daily_volume or avg_daily_volume <= 0 or volume_today is None:
        return None
    # Volume is front- and back-loaded; a straight-line pace with a floor is a
    # reasonable, transparent approximation for an MVP.
    fraction = max(session_elapsed_fraction(now), 0.1)
    return volume_today / (avg_daily_volume * fraction)
