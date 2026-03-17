from __future__ import annotations

from datetime import date, datetime

from django.utils import timezone


def today_local() -> date:
    return timezone.localdate()


def hours_between(start: datetime | None, end: datetime | None) -> float | None:
    if not start or not end:
        return None
    delta = end - start
    return round(delta.total_seconds() / 3600.0, 2)
