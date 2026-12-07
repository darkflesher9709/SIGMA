from datetime import date

from app.agents.deadlines.rules import calculate_deadline


def test_next_business_day_and_weekend():
    assert calculate_deadline(date(2026, 12, 4), 1, set()) == date(2026, 12, 7)


def test_configured_holiday_is_skipped():
    assert calculate_deadline(date(2026, 12, 4), 1, {date(2026, 12, 7)}) == date(2026, 12, 8)


def test_received_on_weekend_starts_next_business_day():
    assert calculate_deadline(date(2026, 12, 5), 1, set()) == date(2026, 12, 7)


def test_ten_business_days():
    assert calculate_deadline(date(2026, 12, 4), 10, set()) == date(2026, 12, 18)
