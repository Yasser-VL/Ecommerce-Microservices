from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from . import crud, models, schemas
from .database import SessionLocal, engine
from .security import get_current_user, require_roles

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Inventory Service", version="1.1.0")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/products/", response_model=schemas.Product, status_code=201)
def create_product_endpoint(
    product: schemas.ProductCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("admin")),
):
    return crud.create_product(db=db, product=product)


@app.get("/products/", response_model=list[schemas.Product])
def read_products(
    skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)
):
    return crud.get_products(db=db, skip=skip, limit=limit)


@app.get("/products/{product_id}", response_model=schemas.Product)
def read_product(product_id: int, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    db_product = crud.get_product(db=db, product_id=product_id)
    if db_product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return db_product


@app.put("/products/{product_id}", response_model=schemas.Product)
def update_product_endpoint(
    product_id: int,
    product: schemas.ProductUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("admin")),
):
    db_product = crud.update_product(db=db, product_id=product_id, product=product)
    if db_product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return db_product


@app.delete("/products/{product_id}", response_model=schemas.Product)
def delete_product_endpoint(
    product_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_roles("admin"))
):
    db_product = crud.delete_product(db=db, product_id=product_id)
    if db_product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return db_product


@app.post("/products/{product_id}/reserve", response_model=schemas.Product)
def reserve_product(
    product_id: int,
    change: schemas.StockChange,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("service", "admin")),
):
    """Take stock for an order. Atomic, so concurrent orders can never oversell."""
    if crud.get_product(db, product_id) is None:
        raise HTTPException(status_code=404, detail="Product not found")
    if not crud.reserve_stock(db, product_id, change.quantity):
        raise HTTPException(status_code=409, detail="Insufficient stock")
    return crud.get_product(db, product_id)


@app.post("/products/{product_id}/release", response_model=schemas.Product)
def release_product(
    product_id: int,
    change: schemas.StockChange,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("service", "admin")),
):
    """Give back stock that was reserved for an order that did not complete."""
    if not crud.release_stock(db, product_id, change.quantity):
        raise HTTPException(status_code=404, detail="Product not found")
    return crud.get_product(db, product_id)
