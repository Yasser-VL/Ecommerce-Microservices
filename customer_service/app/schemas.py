from pydantic import BaseModel
from typing import Optional

class CustomerBase(BaseModel):
    name: str
    email: str
    address: str
    role: str = "customer"

class CustomerCreate(CustomerBase):
    password: str  # Plain password for hashing

class CustomerUpdate(CustomerBase):
    name: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    role: Optional[str] = None
    password: Optional[str] = None  # For update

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