from pydantic import BaseModel, Field


class PaymentBase(BaseModel):
    order_id: int
    customer_id: int | None = None
    amount: float = Field(ge=0)
    status: str = "pending"


class PaymentCreate(PaymentBase):
    pass


class PaymentUpdate(BaseModel):
    status: str | None = None


class Payment(PaymentBase):
    id: int

    class Config:
        from_attributes = True
