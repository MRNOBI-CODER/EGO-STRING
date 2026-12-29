"""Pure-Python offline Telegram String Session converter, decoder & multi-format bundler.

Supports:
- Pyrogram v2 / Pyrofork (`>BI?256sQ?`, 271 bytes)
- Pyrogram v1 legacy (`>B?256sI?`, 267 bytes)
- Telethon v1 (`1` + base64(`>B4sH256s` or `>B16sH256s`), 263 or 275 bytes)
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import struct
from dataclasses import dataclass

PYRO_V2_FMT = ">BI?256sQ?"
PYRO_V1_FMT = ">B?256sI?"
TELETHON_V4_FMT = ">B4sH256s"
TELETHON_V6_FMT = ">B16sH256s"

TELEGRAM_DC_IPV4: dict[int, str] = {
    1: "149.154.175.53",
    2: "149.154.167.51",
    3: "149.154.175.100",
    4: "149.154.167.91",
    5: "91.108.56.130",
}

TELEGRAM_DC_REGIONS: dict[int, str] = {
    1: "Miami, USA (Americas)",
    2: "Amsterdam, NL (Europe)",
    3: "Miami, USA (Americas)",
    4: "Amsterdam, NL (Europe)",
    5: "Singapore (Asia-Pacific)",
}


@dataclass(frozen=True)
class DecodedSession:
    format_name: str
    dc_id: int
    auth_key: bytes
    api_id: int = 0
    user_id: int = 0
    is_bot: bool = False
    test_mode: bool = False
    server_ip: str = ""
    port: int = 443

    @property
    def dc_region(self) -> str:
        return TELEGRAM_DC_REGIONS.get(self.dc_id, f"Custom DC {self.dc_id}")

    @property
    def key_fingerprint(self) -> str:
        """Short non-reversible SHA-256 fingerprint of the auth_key."""
        return hashlib.sha256(self.auth_key).hexdigest()[:12].upper()


def _b64_decode(raw: str) -> bytes:
    cleaned = raw.strip()
    padding = "=" * (-len(cleaned) % 4)
    return base64.urlsafe_b64decode(cleaned + padding)


def decode_session_string(session: str) -> DecodedSession:
    s = session.strip()
    if not s or len(s) < 200:
        raise ValueError("Invalid session string: too short.")

    if s.startswith("1"):
        try:
            raw = _b64_decode(s[1:])
            if len(raw) == struct.calcsize(TELETHON_V4_FMT):
                dc_id, ip_bytes, port, auth_key = struct.unpack(TELETHON_V4_FMT, raw)
                return DecodedSession(
                    format_name="telethon",
                    dc_id=dc_id,
                    auth_key=auth_key,
                    server_ip=str(ipaddress.IPv4Address(ip_bytes)),
                    port=port,
                )
            if len(raw) == struct.calcsize(TELETHON_V6_FMT):
                dc_id, ip_bytes, port, auth_key = struct.unpack(TELETHON_V6_FMT, raw)
                return DecodedSession(
                    format_name="telethon",
                    dc_id=dc_id,
                    auth_key=auth_key,
                    server_ip=str(ipaddress.IPv6Address(ip_bytes)),
                    port=port,
                )
        except Exception:
            pass

    try:
        raw = _b64_decode(s)
    except Exception as exc:
        raise ValueError("String is not valid base64.") from exc

    if len(raw) == struct.calcsize(PYRO_V2_FMT):
        dc_id, api_id, test_mode, auth_key, user_id, is_bot = struct.unpack(PYRO_V2_FMT, raw)
        return DecodedSession(
            format_name="pyrogram_v2",
            dc_id=dc_id,
            auth_key=auth_key,
            api_id=api_id,
            user_id=user_id,
            is_bot=is_bot,
            test_mode=test_mode,
            server_ip=TELEGRAM_DC_IPV4.get(dc_id, ""),
            port=443,
        )

    if len(raw) == struct.calcsize(PYRO_V1_FMT):
        dc_id, test_mode, auth_key, user_id, is_bot = struct.unpack(PYRO_V1_FMT, raw)
        return DecodedSession(
            format_name="pyrogram_v1",
            dc_id=dc_id,
            auth_key=auth_key,
            user_id=user_id,
            is_bot=is_bot,
            test_mode=test_mode,
            server_ip=TELEGRAM_DC_IPV4.get(dc_id, ""),
            port=443,
        )

    raise ValueError(f"Unrecognized Telegram string session format (decoded length={len(raw)}).")


def encode_telethon_session(dc_id: int, auth_key: bytes, server_ip: str = "", port: int = 443) -> str:
    if len(auth_key) != 256:
        raise ValueError("auth_key must be exactly 256 bytes.")
    ip_str = server_ip or TELEGRAM_DC_IPV4.get(dc_id)
    if not ip_str:
        raise ValueError(f"Unknown Telegram DC ID: {dc_id}")
    ip_obj = ipaddress.ip_address(ip_str)
    if isinstance(ip_obj, ipaddress.IPv4Address):
        packed = struct.pack(TELETHON_V4_FMT, dc_id, ip_obj.packed, port, auth_key)
    else:
        packed = struct.pack(TELETHON_V6_FMT, dc_id, ip_obj.packed, port, auth_key)
    return "1" + base64.urlsafe_b64encode(packed).decode("ascii")


def encode_pyrogram_v2_session(
    dc_id: int,
    auth_key: bytes,
    api_id: int,
    user_id: int = 0,
    is_bot: bool = False,
    test_mode: bool = False,
) -> str:
    if len(auth_key) != 256:
        raise ValueError("auth_key must be exactly 256 bytes.")
    packed = struct.pack(PYRO_V2_FMT, dc_id, int(api_id), bool(test_mode), auth_key, int(user_id), bool(is_bot))
    return base64.urlsafe_b64encode(packed).decode("ascii").rstrip("=")


def encode_pyrogram_v1_session(
    dc_id: int,
    auth_key: bytes,
    user_id: int = 0,
    is_bot: bool = False,
    test_mode: bool = False,
) -> str:
    if len(auth_key) != 256:
        raise ValueError("auth_key must be exactly 256 bytes.")
    uid32 = int(user_id) & 0xFFFFFFFF
    packed = struct.pack(PYRO_V1_FMT, dc_id, bool(test_mode), auth_key, uid32, bool(is_bot))
    return base64.urlsafe_b64encode(packed).decode("ascii").rstrip("=")


def convert_session_string(session: str, default_api_id: int = 6) -> tuple[str, str, DecodedSession]:
    """Convert Telethon -> Pyrogram v2, or Pyrogram v1/v2 -> Telethon."""
    info = decode_session_string(session)
    if info.format_name == "telethon":
        out = encode_pyrogram_v2_session(
            dc_id=info.dc_id,
            auth_key=info.auth_key,
            api_id=default_api_id,
            user_id=info.user_id,
            is_bot=info.is_bot,
            test_mode=info.test_mode,
        )
        return "Pyrogram v2 / Pyrofork", out, info

    out = encode_telethon_session(
        dc_id=info.dc_id,
        auth_key=info.auth_key,
        server_ip=info.server_ip,
        port=info.port,
    )
    return "Telethon", out, info


def export_all_formats(session: str, default_api_id: int = 6) -> tuple[dict[str, str], DecodedSession]:
    """Decode any Telegram string session and export ALL 3 formats offline at once."""
    info = decode_session_string(session)
    api_id = info.api_id or default_api_id or 6
    bundle = {
        "Pyrogram v2 / Pyrofork": encode_pyrogram_v2_session(
            dc_id=info.dc_id,
            auth_key=info.auth_key,
            api_id=api_id,
            user_id=info.user_id,
            is_bot=info.is_bot,
            test_mode=info.test_mode,
        ),
        "Telethon": encode_telethon_session(
            dc_id=info.dc_id,
            auth_key=info.auth_key,
            server_ip=info.server_ip,
            port=info.port,
        ),
        "Pyrogram v1 Legacy": encode_pyrogram_v1_session(
            dc_id=info.dc_id,
            auth_key=info.auth_key,
            user_id=info.user_id,
            is_bot=info.is_bot,
            test_mode=info.test_mode,
        ),
    }
    return bundle, info
