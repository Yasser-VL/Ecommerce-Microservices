from sqlalchemy import Column, Float, Integer, String

from .database import Base


class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer)
    customer_id = Column(Integer, nullable=True)
    amount = Column(Float)
    status = Column(String, default="pending")
