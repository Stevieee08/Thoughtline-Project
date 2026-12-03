from datetime import UTC, datetime


def utcnow() -> datetime:
    """Naive UTC timestamp (MySQL DATETIME has no tz); all app timestamps use this."""
    return datetime.now(UTC).replace(tzinfo=None)


def iso(dt):
    return dt.isoformat() + "Z" if dt else None
