from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class Clock:
    """Wall clock. Replaced by a fixed clock in tests."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


def today_in(tz_name: str, now_utc: datetime) -> date:
    return now_utc.astimezone(ZoneInfo(tz_name)).date()


def week_start(d: date) -> date:
    """Monday of the week containing d."""
    return d - timedelta(days=d.weekday())


def validate_timezone(tz_name: str) -> str:
    try:
        ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"unknown timezone: {tz_name}") from exc
    return tz_name
