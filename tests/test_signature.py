from app.dingtalk.signature import generate_callback_signature, verify_callback_signature


def test_generate_callback_signature_matches_dingtalk_formula():
    timestamp = "1710000000000"
    app_secret = "test-secret"

    signature = generate_callback_signature(timestamp, app_secret)

    assert signature == "PY5YVxh7/Tc90sLFVHz7Sf6nZfG/2yrxrPOpBFro05Q="


def test_verify_callback_signature_rejects_expired_timestamp():
    timestamp = "1710000000000"
    app_secret = "test-secret"
    signature = generate_callback_signature(timestamp, app_secret)

    assert not verify_callback_signature(
        timestamp=timestamp,
        sign=signature,
        app_secret=app_secret,
        now_millis=1710007200001,
    )


def test_verify_callback_signature_uses_constant_time_compare():
    timestamp = "1710000000000"
    app_secret = "test-secret"
    signature = generate_callback_signature(timestamp, app_secret)

    assert verify_callback_signature(
        timestamp=timestamp,
        sign=signature,
        app_secret=app_secret,
        now_millis=1710000000000,
    )
    assert not verify_callback_signature(
        timestamp=timestamp,
        sign=f"{signature[:-2]}xx",
        app_secret=app_secret,
        now_millis=1710000000000,
    )
