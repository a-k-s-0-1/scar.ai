"""Pydantic schemas for signup, login and the account summary."""

import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

# Deliberately loose: a shape check catches a typo, while an address that only
# exists but is unreachable is something only a verification email can catch,
# which this plan puts out of scope.
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SignupRequest(BaseModel):
    """The three fields signup accepts."""

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)
    display_name: str | None = Field(default=None, max_length=80)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        """Normalise the address the same way it is stored and looked up."""
        normalized = value.strip().lower()
        if not _EMAIL_PATTERN.match(normalized):
            raise ValueError("Enter a valid email address.")
        return normalized


class LoginRequest(BaseModel):
    """Login never normalises away what the user typed: the service does."""

    email: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class AccountModel(BaseModel):
    """One account, its balances and whether the starter pack was granted."""

    id: str
    email: str
    display_name: str | None = None
    is_active: bool = True
    starter_pack_granted: bool
    #: Basic, standard and deep, zero-filled.
    balances: dict[str, int]
    created_at: datetime


class AuthResponse(BaseModel):
    """What signup and login return: the token and the account it belongs to."""

    token: str
    expires_at: datetime
    account: AccountModel
