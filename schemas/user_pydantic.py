from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserCreate(BaseModel):
    # Reject unknown fields so a client cannot submit `role` and have it
    # silently ignored. Role selection is handled by registration_type.
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=50)
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    registration_type: Literal["intern", "manager"] = "intern"
    invitation_code: str | None = Field(default=None, max_length=200)


class UserResponse(BaseModel):
    id: int
    username: str
    email: EmailStr
    role: str
    is_admin: bool = False

    model_config = ConfigDict(from_attributes=True)
