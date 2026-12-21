from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator


# ── Request Schemas ──────────────────────────────────────────────────────────

class UserRegister(BaseModel):
    email: EmailStr = Field(max_length=255)
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=100)]
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def reject_email_like_username(cls, value: str) -> str:
        if "@" in value:
            raise ValueError("Choose a username without @")
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password cannot be blank")
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must fit within 72 UTF-8 bytes")
        return value


class UserLogin(BaseModel):
    username_or_email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    password: str = Field(min_length=1)


# ── Response Schemas ─────────────────────────────────────────────────────────

class UserResponse(BaseModel):
    id: int
    email: str
    username: str
    avatar_url: str | None = None

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
