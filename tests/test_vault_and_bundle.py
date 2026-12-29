import os
import pytest

from ego_string.core.converter import (
    decode_session_string,
    encode_pyrogram_v2_session,
    export_all_formats,
)
from ego_string.core.vault import VAULT_PREFIX, decrypt_session_vault, encrypt_session_vault


def test_vault_roundtrip_and_tamper_protection():
    auth_key = os.urandom(256)
    session = encode_pyrogram_v2_session(dc_id=5, auth_key=auth_key, api_id=12345, user_id=987654321)

    locked = encrypt_session_vault(session, "EgoUltra@2026")
    assert locked.startswith(VAULT_PREFIX)
    assert session not in locked

    unlocked = decrypt_session_vault(locked, "EgoUltra@2026")
    assert unlocked == session

    # Wrong passphrase must fail
    with pytest.raises(ValueError, match="Wrong passphrase"):
        decrypt_session_vault(locked, "WrongPassword")

    # Tampered ciphertext must fail HMAC check
    tampered = locked[:-2] + ("AA" if not locked.endswith("AA") else "BB")
    with pytest.raises(ValueError):
        decrypt_session_vault(tampered, "EgoUltra@2026")


def test_bundle_all_three_formats_and_dc_metadata():
    auth_key = os.urandom(256)
    session = encode_pyrogram_v2_session(dc_id=5, auth_key=auth_key, api_id=32507150, user_id=8890380042)

    bundle, decoded = export_all_formats(session, default_api_id=32507150)
    assert decoded.dc_id == 5
    assert "Singapore" in decoded.dc_region
    assert len(decoded.key_fingerprint) == 12
    assert set(bundle.keys()) == {"Pyrogram v2 / Pyrofork", "Telethon", "Pyrogram v1 Legacy"}

    # Every exported string must decode back to the exact same 256-byte auth_key
    for label, s in bundle.items():
        d = decode_session_string(s)
        assert d.auth_key == auth_key, f"Auth key mismatch for {label}"
        assert d.dc_id == 5
