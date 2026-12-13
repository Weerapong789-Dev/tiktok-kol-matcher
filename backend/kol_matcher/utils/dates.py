"""Shared helpers for sorting scraped items (posts) by publish date, newest-first."""

from datetime import datetime, timezone

# Candidate field names a scraped item may use for its publish date/time.
DATE_FIELDS = ("time", "date", "createdTime", "publishedTime", "timestamp", "postDate")

# Timezone-aware sentinel for items with no parseable date, so it never gets compared
# against a timezone-aware parsed date (mixing naive/aware datetimes raises TypeError).
_MIN_DATETIME = datetime.min.replace(tzinfo=timezone.utc)


def _parse_date(value) -> datetime | None:
    if isinstance(value, (int, float)):
        seconds = value / 1000 if value > 1e12 else value
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        # A naive ISO string (no "Z"/offset) would otherwise crash when sorted
        # alongside timezone-aware dates from other items — assume UTC.
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    return None


def item_date(item: dict) -> datetime | None:
    for field in DATE_FIELDS:
        if field in item:
            parsed = _parse_date(item[field])
            if parsed is not None:
                return parsed
    return None


def sort_by_latest(items: list[dict]) -> list[dict]:
    """Sort items newest-first. Items with no recognizable date sink to the bottom."""
    return sorted(items, key=lambda item: item_date(item) or _MIN_DATETIME, reverse=True)
