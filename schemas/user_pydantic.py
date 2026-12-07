from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserCreate(BaseModel):
    # Reject unknown fields so a client cannot submit `role`, `is_admin`, or
    # `registration_type`. Public signup always creates an intern account.
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=50)
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    id: int
    username: str
    full_name: str | None = None
    email: EmailStr
    role: str
    is_admin: bool = False
    is_active: bool = True
    must_change_password: bool = False

    model_config = ConfigDict(from_attributes=True)
