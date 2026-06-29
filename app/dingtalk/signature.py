import base64
import hashlib
import hmac

MAX_CALLBACK_DRIFT_MILLIS = 60 * 60 * 1000


def generate_callback_signature(timestamp: str, app_secret: str) -> str:
    string_to_sign = f"{timestamp}\n{app_secret}"
    digest = hmac.new(
        app_secret.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return base64.b64encode(digest).decode("utf-8")


def verify_callback_signature(
    timestamp: str,
    sign: str,
    app_secret: str,
    now_millis: int,
) -> bool:
    try:
        callback_millis = int(timestamp)
    except (TypeError, ValueError):
        return False

    if abs(now_millis - callback_millis) > MAX_CALLBACK_DRIFT_MILLIS:
        return False

    expected = generate_callback_signature(timestamp, app_secret)
    return hmac.compare_digest(expected, sign)
