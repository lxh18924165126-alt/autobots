from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel

SENSITIVE_KEY_PARTS = (
    "secret",
    "token",
    "password",
    "webhook",
    "appkey",
    "app_key",
    "sessionwebhook",
    "access_token",
    "downloadcode",
    "picturedownloadcode",
    "downloadurl",
)


def is_sensitive_key(key: str) -> bool:
    normalized = key.replace("-", "_").lower()
    compact = normalized.replace("_", "")
    return any(part in normalized or part in compact for part in SENSITIVE_KEY_PARTS)


def redact_secret_value(value: Any) -> Any:
    if value is None:
        return None
    text = str(value)
    if len(text) <= 8:
        return "*" * len(text)
    return f"{text[:2]}********{text[-2:]}"


def redact_mapping(payload: Mapping[str, Any]) -> dict[str, Any]:
    redacted: dict[str, Any] = {}
    for key, value in payload.items():
        if is_sensitive_key(key):
            redacted[key] = redact_secret_value(value)
        elif isinstance(value, Mapping):
            redacted[key] = redact_mapping(value)
        elif isinstance(value, list):
            redacted[key] = [
                redact_mapping(item) if isinstance(item, Mapping) else item for item in value
            ]
        else:
            redacted[key] = value
    return redacted


def redact_sensitive_payload(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return redact_sensitive_payload(value.model_dump(mode="json", by_alias=True))
    if isinstance(value, Mapping):
        return {
            key: redact_secret_value(item)
            if is_sensitive_key(str(key))
            else redact_sensitive_payload(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_sensitive_payload(item) for item in value]
    if isinstance(value, tuple):
        return [redact_sensitive_payload(item) for item in value]
    return value
