from pydantic import BaseModel
from typing import Optional

class PaymentBase(BaseModel):
    order_id: int
    amount: float
    status: str = "pending"

class PaymentCreate(PaymentBase):
    pass

class PaymentUpdate(BaseModel):
    status: Optional[str] = None

class Payment(PaymentBase):
    id: int

    class Config:
        from_attributes = True