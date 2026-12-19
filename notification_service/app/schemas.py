from pydantic import BaseModel


class NotificationBase(BaseModel):
    customer_id: int
    message: str
    type: str


class NotificationCreate(NotificationBase):
    pass


class NotificationUpdate(NotificationBase):
    customer_id: int | None = None
    message: str | None = None
    type: str | None = None


class Notification(NotificationBase):
    id: int

    class Config:
        from_attributes = True
