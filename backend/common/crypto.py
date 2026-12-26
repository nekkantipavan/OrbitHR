"""Encryption for sensitive columns (PAN, UAN, PF, ESI, bank account numbers).

Keys come from the environment (`ORBIT_FIELD_KEYS`, comma separated). The first key encrypts; every key can
decrypt, so a key is rotated by putting a new one first, running `reencrypt_fields`, then dropping the old one.
In debug mode only, a fixed development key is used when none is set. It protects nothing.
"""

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

PREFIX = "enc:v1:"
# Public on purpose: never used outside DEBUG.
_DEV_KEY = "b3JiaXRoci1kZXYtb25seS1rZXktbm90LXNlY3JldCE="

_cipher: MultiFernet | None = None


class DecryptionError(Exception):
    """A stored value could not be decrypted: wrong key, or the data was altered."""


def reset() -> None:
    global _cipher
    _cipher = None


def _get() -> MultiFernet:
    global _cipher
    if _cipher is None:
        keys = list(settings.FIELD_ENCRYPTION_KEYS)
        if not keys:
            if not settings.DEBUG:
                raise ImproperlyConfigured("Set ORBIT_FIELD_KEYS (a Fernet key) before storing sensitive data.")
            keys = [_DEV_KEY]
        _cipher = MultiFernet([Fernet(k) for k in keys])
    return _cipher


def encrypt(plain: str) -> str:
    if plain == "":
        return ""
    return PREFIX + _get().encrypt(plain.encode()).decode()


def decrypt(stored: str) -> str:
    if stored == "" or not stored.startswith(PREFIX):
        return stored  # empty, or a row saved before encryption existed (reencrypt_fields fixes these)
    try:
        return _get().decrypt(stored[len(PREFIX) :].encode()).decode()
    except InvalidToken as error:
        raise DecryptionError("Could not decrypt a stored value. Check ORBIT_FIELD_KEYS.") from error


def rotate(stored: str) -> str:
    """Re-encrypts with the newest key (also encrypts a legacy plaintext value)."""
    return encrypt(decrypt(stored))
