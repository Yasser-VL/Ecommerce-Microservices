from pydantic import BaseModel, Field


class ProductBase(BaseModel):
    name: str = Field(min_length=1)
    stock: int = Field(ge=0)
    price: float = Field(ge=0)


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    stock: int | None = Field(default=None, ge=0)
    price: float | None = Field(default=None, ge=0)


class StockChange(BaseModel):
    quantity: int = Field(gt=0)


class Product(ProductBase):
    id: int

    class Config:
        from_attributes = True
