from app.services.auth.security import hash_password, token_digest, verify_password


def test_password_hash_is_argon2id_and_verifies_without_exposing_password():
    secret = "CorrectHorseBattery9!"
    encoded = hash_password(secret)
    assert encoded.startswith("$argon2id$")
    assert encoded != secret
    assert verify_password(secret, encoded)
    assert not verify_password("incorrect", encoded)


def test_malformed_password_hash_fails_closed():
    assert not verify_password("anything", "not-a-password-hash")


def test_session_token_digest_is_one_way_sha256_hex():
    token = "opaque-random-session-token"
    digest = token_digest(token)
    assert len(digest) == 64
    assert digest != token
    assert digest == token_digest(token)
