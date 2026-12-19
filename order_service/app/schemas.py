from datetime import datetime

from pydantic import BaseModel, Field


class OrderCreate(BaseModel):
    """What a client sends to place an order. The status is set by the service, never by the client."""

    customer_id: int
    product_id: int
    quantity: int = Field(gt=0)


class OrderUpdate(BaseModel):
    customer_id: int | None = None
    product_id: int | None = None
    quantity: int | None = Field(default=None, gt=0)
    status: str | None = None


class Order(OrderCreate):
    id: int
    status: str
    created_date: datetime

    class Config:
        from_attributes = True
