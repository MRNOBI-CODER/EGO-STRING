"""Zero-dependency authenticated Session Vault (EGO-LOCKED-v1).

Encrypts/decrypts Telegram string sessions offline using:
- Random 16-byte salt
- PBKDF2-HMAC-SHA256 (200,000 iterations) -> 32-byte enc_key + 32-byte mac_key
- SHA-256 counter-mode keystream (CTR)
- Encrypt-then-MAC (HMAC-SHA256) with constant-time verification

100% Python standard library — works natively on Termux Python 3.13 without
compiling Rust/C extensions.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct

VAULT_PREFIX = "EGO-LOCKED-v1:"
_PBKDF2_ITERS = 200_000
_SALT_LEN = 16
_MAC_LEN = 32


def _derive_keys(passphrase: str, salt: bytes) -> tuple[bytes, bytes]:
    material = hashlib.pbkdf2_hmac(
        "sha256",
        passphrase.encode("utf-8"),
        salt,
        _PBKDF2_ITERS,
        dklen=64,
    )
    return material[:32], material[32:]


def _keystream(enc_key: bytes, salt: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(enc_key + salt + struct.pack(">I", counter)).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_session_vault(session_string: str, passphrase: str) -> str:
    """Lock a Telegram string session with a user passphrase."""
    plain = session_string.strip()
    pwd = passphrase.strip()
    if len(plain) < 50:
        raise ValueError("Session string is too short to lock.")
    if len(pwd) < 4:
        raise ValueError("Passphrase must be at least 4 characters.")

    salt = secrets.token_bytes(_SALT_LEN)
    enc_key, mac_key = _derive_keys(pwd, salt)
    pt_bytes = plain.encode("utf-8")
    stream = _keystream(enc_key, salt, len(pt_bytes))
    ct = bytes(a ^ b for a, b in zip(pt_bytes, stream))
    tag = hmac.new(mac_key, b"EGO-VAULT-V1" + salt + ct, hashlib.sha256).digest()
    token = base64.urlsafe_b64encode(salt + tag + ct).decode("ascii").rstrip("=")
    return f"{VAULT_PREFIX}{token}"


def decrypt_session_vault(locked_token: str, passphrase: str) -> str:
    """Unlock an EGO-LOCKED-v1 string session with the original passphrase."""
    raw = locked_token.strip()
    pwd = passphrase.strip()
    if not raw.startswith(VAULT_PREFIX):
        raise ValueError(f"Invalid vault string. Must start with '{VAULT_PREFIX}'.")
    if not pwd:
        raise ValueError("Passphrase cannot be empty.")

    b64_part = raw[len(VAULT_PREFIX) :].strip()
    padding = "=" * (-len(b64_part) % 4)
    try:
        blob = base64.urlsafe_b64decode(b64_part + padding)
    except Exception as exc:
        raise ValueError("Corrupted vault encoding.") from exc

    if len(blob) <= _SALT_LEN + _MAC_LEN:
        raise ValueError("Vault payload is truncated or corrupted.")

    salt = blob[:_SALT_LEN]
    tag = blob[_SALT_LEN : _SALT_LEN + _MAC_LEN]
    ct = blob[_SALT_LEN + _MAC_LEN :]

    enc_key, mac_key = _derive_keys(pwd, salt)
    expected_tag = hmac.new(mac_key, b"EGO-VAULT-V1" + salt + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Wrong passphrase or tampered vault string.")

    stream = _keystream(enc_key, salt, len(ct))
    pt = bytes(a ^ b for a, b in zip(ct, stream))
    return pt.decode("utf-8")
