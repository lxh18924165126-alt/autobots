import base64
import hashlib
import hmac
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone

KEY_ID_HEADER = "X-Yuxi-Key-Id"
TIMESTAMP_HEADER = "X-Yuxi-Timestamp"
NONCE_HEADER = "X-Yuxi-Nonce"
SIGNATURE_HEADER = "X-Yuxi-Signature"


@dataclass(frozen=True)
class HmacHeaders:
    key_id: str
    timestamp: str
    nonce: str
    signature: str

    def as_dict(self) -> dict[str, str]:
        return {
            KEY_ID_HEADER: self.key_id,
            TIMESTAMP_HEADER: self.timestamp,
            NONCE_HEADER: self.nonce,
            SIGNATURE_HEADER: self.signature,
        }


@dataclass(frozen=True)
class HmacVerificationResult:
    ok: bool
    reason: str | None = None
    key_id: str | None = None
    nonce: str | None = None
    timestamp: str | None = None


def build_hmac_headers(
    *,
    method: str,
    path: str,
    body: bytes,
    key_id: str,
    secret: str,
    now: datetime | None = None,
    nonce: str | None = None,
) -> HmacHeaders:
    timestamp = str(int(_aware_utc(now or datetime.now(timezone.utc)).timestamp()))
    nonce_value = nonce or uuid.uuid4().hex
    signature = sign_body(
        method=method,
        path=path,
        timestamp=timestamp,
        nonce=nonce_value,
        body=body,
        secret=secret,
    )
    return HmacHeaders(
        key_id=key_id,
        timestamp=timestamp,
        nonce=nonce_value,
        signature=signature,
    )


def sign_body(
    *,
    method: str,
    path: str,
    timestamp: str,
    nonce: str,
    body: bytes,
    secret: str,
) -> str:
    body_hash = hashlib.sha256(body).hexdigest()
    signing_string = "\n".join([method.upper(), path, timestamp, nonce, body_hash])
    digest = hmac.new(secret.encode("utf-8"), signing_string.encode("utf-8"), hashlib.sha256)
    return digest.hexdigest()


def verify_hmac_headers(
    *,
    method: str,
    path: str,
    body: bytes,
    headers: Mapping[str, str],
    expected_key_id: str,
    secret: str,
    now: datetime | None = None,
    window_seconds: int = 300,
) -> HmacVerificationResult:
    normalized = {key.lower(): value for key, value in headers.items()}
    key_id = normalized.get(KEY_ID_HEADER.lower())
    timestamp = normalized.get(TIMESTAMP_HEADER.lower())
    nonce = normalized.get(NONCE_HEADER.lower())
    signature = normalized.get(SIGNATURE_HEADER.lower())
    if not key_id or not timestamp or not nonce or not signature:
        return HmacVerificationResult(ok=False, reason="missing_header")
    if key_id != expected_key_id:
        return HmacVerificationResult(
            ok=False,
            reason="invalid_key_id",
            key_id=key_id,
            nonce=nonce,
            timestamp=timestamp,
        )
    if not _timestamp_in_window(timestamp, now or datetime.now(timezone.utc), window_seconds):
        return HmacVerificationResult(
            ok=False,
            reason="timestamp_out_of_window",
            key_id=key_id,
            nonce=nonce,
            timestamp=timestamp,
        )

    expected_hex = sign_body(
        method=method,
        path=path,
        timestamp=timestamp,
        nonce=nonce,
        body=body,
        secret=secret,
    )
    expected_base64 = _hex_to_base64(expected_hex)
    if not (
        hmac.compare_digest(signature, expected_hex)
        or hmac.compare_digest(signature, expected_base64)
    ):
        return HmacVerificationResult(
            ok=False,
            reason="invalid_signature",
            key_id=key_id,
            nonce=nonce,
            timestamp=timestamp,
        )

    return HmacVerificationResult(ok=True, key_id=key_id, nonce=nonce, timestamp=timestamp)


def _timestamp_in_window(timestamp: str, now: datetime, window_seconds: int) -> bool:
    try:
        raw_value = float(timestamp)
    except ValueError:
        return False
    if raw_value > 10_000_000_000:
        raw_value = raw_value / 1000
    now_seconds = _aware_utc(now).timestamp()
    return abs(now_seconds - raw_value) <= window_seconds


def _hex_to_base64(value: str) -> str:
    return base64.b64encode(bytes.fromhex(value)).decode("ascii")


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
