from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String

from app.database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    customer_id = Column(Integer)
    product_id = Column(Integer)
    quantity = Column(Integer)
    status = Column(String, default="pending")
    created_date = Column(DateTime, default=datetime.utcnow)
