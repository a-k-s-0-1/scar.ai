"""Password hashing with ``hashlib.scrypt``, so no new dependency is needed.

The stored format is ``scrypt$n$r$p$salt$key`` with the salt and key in
base64. The work parameters travel with every hash, so raising the work factor
later still verifies the passwords hashed under the old one instead of locking
every account out.
"""

import base64
import hashlib
import hmac
import secrets

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
KEY_LENGTH = 32
SALT_LENGTH = 16
ALGORITHM = "scrypt"


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def hash_password(password: str) -> str:
    """Hash ``password`` as ``scrypt$n$r$p$salt$key``."""
    salt = secrets.token_bytes(SALT_LENGTH)
    key = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=KEY_LENGTH,
    )
    return "$".join(
        [ALGORITHM, str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P), _b64(salt), _b64(key)]
    )


def verify_password(password: str, stored: str) -> bool:
    """Check ``password`` against a stored hash in constant time.

    A malformed or unknown-algorithm hash is a mismatch, never an exception:
    a corrupt row must fail the login, not the request.
    """
    try:
        algorithm, n, r, p, salt_b64, key_b64 = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(key_b64)
        candidate = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, expected)


_DUMMY_HASH: str | None = None


def dummy_password_hash() -> str:
    """A real hash used when the email is unknown, so timing does not leak.

    Computed lazily: hashing at import time would spend the scrypt cost on
    every import of the app, including every test collection.
    """
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("scar-dummy-password-for-timing")
    return _DUMMY_HASH
