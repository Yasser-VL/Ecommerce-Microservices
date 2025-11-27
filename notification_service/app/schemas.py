from pydantic import BaseModel
from typing import Optional

class NotificationBase(BaseModel):
    customer_id: int
    message: str
    type: str

class NotificationCreate(NotificationBase):
    pass

class NotificationUpdate(NotificationBase):
    customer_id: Optional[int] = None
    message: Optional[str] = None
    type: Optional[str] = None

class Notification(NotificationBase):
    id: int

    class Config:
        from_attributes = True