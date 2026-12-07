"""Pure unit tests for period resolution -- no database required."""
from datetime import date

import pytest
from fastapi import HTTPException

from app.modules.analytics.periods import resolve_period


def test_resolve_7d():
    period = resolve_period(period="7d", start_date=None, end_date=None)
    assert period.label == "7d"
    assert period.days == 7


def test_resolve_30d_default():
    period = resolve_period(period="30d", start_date=None, end_date=None)
    assert period.days == 30


def test_resolve_90d():
    period = resolve_period(period="90d", start_date=None, end_date=None)
    assert period.days == 90


def test_resolve_custom():
    period = resolve_period(period="custom", start_date=date(2026, 8, 1), end_date=date(2026, 8, 15))
    assert period.label == "custom"
    assert period.days == 15


def test_custom_missing_dates_raises_422():
    with pytest.raises(HTTPException) as exc_info:
        resolve_period(period="custom", start_date=None, end_date=None)
    assert exc_info.value.status_code == 422


def test_custom_start_after_end_raises_422():
    with pytest.raises(HTTPException) as exc_info:
        resolve_period(period="custom", start_date=date(2026, 8, 15), end_date=date(2026, 8, 1))
    assert exc_info.value.status_code == 422


def test_invalid_period_raises_422():
    with pytest.raises(HTTPException) as exc_info:
        resolve_period(period="bogus", start_date=None, end_date=None)
    assert exc_info.value.status_code == 422


def test_previous_period_is_contiguous_and_non_overlapping():
    period = resolve_period(period="30d", start_date=None, end_date=None)
    assert period.previous_end == period.start
    assert (period.start - period.previous_start).days == period.days
