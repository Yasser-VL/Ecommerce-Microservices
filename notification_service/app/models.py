from sqlalchemy import Column, Integer, String

from app.database import Base


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    customer_id = Column(Integer)
    message = Column(String)
    type = Column(String, default="email")
