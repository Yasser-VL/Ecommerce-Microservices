from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["customer", "staff", "admin"]
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class CustomerRegister(BaseModel):
    """Public sign-up payload. There is deliberately no role field: new accounts are always customers."""

    name: str = Field(min_length=1)
    email: str = Field(pattern=EMAIL_PATTERN)
    address: str
    password: str = Field(min_length=8, max_length=72)


class CustomerBase(BaseModel):
    name: str
    email: str
    address: str
    role: Role = "customer"


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    email: str | None = Field(default=None, pattern=EMAIL_PATTERN)
    address: str | None = None
    role: Role | None = None
    password: str | None = Field(default=None, min_length=8, max_length=72)


class Customer(CustomerBase):
    id: int

    class Config:
        from_attributes = True


class Login(BaseModel):
    email: str
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
