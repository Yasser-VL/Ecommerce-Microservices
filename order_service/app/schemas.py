from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class OrderBase(BaseModel):
    customer_id: int
    product_id: int
    quantity: int
    status: str

class OrderCreate(OrderBase):
    pass

class OrderUpdate(OrderBase):
    customer_id: Optional[int] = None
    product_id: Optional[int] = None
    quantity: Optional[int] = None
    status: Optional[str] = None

class Order(OrderBase):
    id: int
    created_date: datetime

    class Config:
        from_attributes = True