import os
import pytest

from ego_string.core.converter import (
    convert_session_string,
    decode_session_string,
    encode_pyrogram_v1_session,
    encode_pyrogram_v2_session,
)


def test_roundtrip_pyrogram_v2_telethon_and_v1():
    auth_key = os.urandom(256)
    pyro2 = encode_pyrogram_v2_session(dc_id=5, auth_key=auth_key, api_id=2040, user_id=987654321)
    dec2 = decode_session_string(pyro2)
    assert dec2.format_name == "pyrogram_v2"
    assert dec2.auth_key == auth_key

    target, tele, _ = convert_session_string(pyro2, default_api_id=2040)
    assert target == "Telethon"
    dec_t = decode_session_string(tele)
    assert dec_t.format_name == "telethon"
    assert dec_t.auth_key == auth_key

    pyro1 = encode_pyrogram_v1_session(dc_id=5, auth_key=auth_key, user_id=12345)
    dec1 = decode_session_string(pyro1)
    assert dec1.format_name == "pyrogram_v1"
    assert dec1.auth_key == auth_key


def test_invalid_session_raises():
    with pytest.raises(ValueError):
        decode_session_string("invalid")
