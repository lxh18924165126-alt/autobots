from datetime import datetime, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def unix_millis() -> int:
    return int(utc_now().timestamp() * 1000)
