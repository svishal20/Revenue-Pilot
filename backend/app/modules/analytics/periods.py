"""
Deterministic, timezone-safe period resolution shared by every
analytics endpoint. All datetimes are UTC-aware; "now" is captured
once per request so a single request's current-period and
previous-period windows are always internally consistent.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException, Query, status

PERIOD_DAYS = {"7d": 7, "30d": 30, "90d": 90}


@dataclass(frozen=True)
class ResolvedPeriod:
    label: str
    start: datetime
    end: datetime
    days: int

    @property
    def previous_start(self) -> datetime:
        return self.start - timedelta(days=self.days)

    @property
    def previous_end(self) -> datetime:
        return self.start


def _end_of_day_utc(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, 23, 59, 59, 999999, tzinfo=timezone.utc)


def _start_of_day_utc(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, 0, 0, 0, 0, tzinfo=timezone.utc)


def resolve_period(
    period: str = Query("30d", description="One of '7d', '30d', '90d', or 'custom'"),
    start_date: date | None = Query(None, description="Required when period=custom (inclusive, UTC)"),
    end_date: date | None = Query(None, description="Required when period=custom (inclusive, UTC)"),
) -> ResolvedPeriod:
    now = datetime.now(timezone.utc)

    if period == "custom":
        if start_date is None or end_date is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="start_date and end_date are both required when period=custom",
            )
        if start_date > end_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="start_date must not be after end_date",
            )
        start = _start_of_day_utc(start_date)
        end = _end_of_day_utc(end_date)
        days = (end_date - start_date).days + 1
        return ResolvedPeriod(label="custom", start=start, end=end, days=days)

    if period not in PERIOD_DAYS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"period must be one of {list(PERIOD_DAYS.keys()) + ['custom']}",
        )

    days = PERIOD_DAYS[period]
    end = now
    start = now - timedelta(days=days)
    return ResolvedPeriod(label=period, start=start, end=end, days=days)
