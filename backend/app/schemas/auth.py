from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.database.models.enums import UserRole


class UserRegisterRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=10, max_length=128)
    full_name: str | None = None
    role: UserRole = UserRole.DEVELOPER


class UserLoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    id: UUID
    email: EmailStr
    username: str
    full_name: str | None
    role: UserRole
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class AgentRegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = None
    department: str | None = None


class AgentRegisterResponse(BaseModel):
    id: UUID
    name: str
    api_key: str = Field(description="Plaintext API key, shown only once at creation")


class AgentLoginRequest(BaseModel):
    name: str
    api_key: str
