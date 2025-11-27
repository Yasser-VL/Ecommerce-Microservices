from pydantic import BaseModel
from typing import Optional

class ShipmentBase(BaseModel):
    order_id: int
    status: str = "processing"

class ShipmentCreate(ShipmentBase):
    pass

class ShipmentUpdate(BaseModel):
    status: Optional[str] = None

class Shipment(ShipmentBase):
    id: int

    class Config:
        from_attributes = True