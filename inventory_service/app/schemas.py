from pydantic import BaseModel
from typing import Optional

class ProductBase(BaseModel):
    name: str
    stock: int
    price: float

class ProductCreate(ProductBase):
    pass

class ProductUpdate(ProductBase):
    name: Optional[str] = None
    stock: Optional[int] = None
    price: Optional[float] = None

class Product(ProductBase):
    id: int

    class Config:
        from_attributes = True