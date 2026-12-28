"""Time-based one-time codes (RFC 6238, 30-second steps, 6 digits, SHA-1) with no outside package."""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP = 30
DIGITS = 6


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _counter_code(secret: str, counter: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 10**DIGITS
    return str(number).zfill(DIGITS)


def code_at(secret: str, at: float | None = None, offset: int = 0) -> str:
    """The code for the time `at` (now by default), `offset` steps later."""
    return _counter_code(secret, int((time.time() if at is None else at) // STEP) + offset)


def matching_counter(secret: str, code: str, window: int = 1, now: float | None = None) -> int | None:
    """The step number `code` belongs to, allowing one step either way for clock drift; None if it matches none."""
    code = (code or "").strip().replace(" ", "")
    now_counter = int((time.time() if now is None else now) // STEP)
    for counter in range(now_counter - window, now_counter + window + 1):
        if hmac.compare_digest(_counter_code(secret, counter), code):
            return counter
    return None


def uri(secret: str, account: str, issuer: str) -> str:
    return (
        f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}"
        f"&algorithm=SHA1&digits={DIGITS}&period={STEP}"
    )
