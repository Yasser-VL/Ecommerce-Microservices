from pydantic import BaseModel


class ShipmentBase(BaseModel):
    order_id: int
    status: str = "processing"


class ShipmentCreate(ShipmentBase):
    pass


class ShipmentUpdate(BaseModel):
    status: str | None = None


class Shipment(ShipmentBase):
    id: int

    class Config:
        from_attributes = True
