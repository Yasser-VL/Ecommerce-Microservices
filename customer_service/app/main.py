import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import crud, models, schemas
from .database import SessionLocal, engine
from .security import create_token, get_current_user, require_roles

models.Base.metadata.create_all(bind=engine)


def bootstrap_admin() -> None:
    """Create the first administrator from ADMIN_EMAIL / ADMIN_PASSWORD when they are set and no such account exists."""
    email, password = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
    if not (email and password):
        return
    db = SessionLocal()
    try:
        if crud.get_customer_by_email(db, email) is None:
            crud.create_customer(db, name="Administrator", email=email, address="-", password=password, role="admin")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    bootstrap_admin()
    yield


app = FastAPI(title="Customer Service", version="1.1.0", lifespan=lifespan)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/auth/login", response_model=schemas.Token)
def login(login: schemas.Login, db: Session = Depends(get_db)):
    customer = crud.authenticate_user(db, login)
    if not customer:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return {"access_token": create_token(customer.email, customer.role, customer_id=customer.id)}


@app.post("/customers/", response_model=schemas.Customer, status_code=201)
def register_customer(customer: schemas.CustomerRegister, db: Session = Depends(get_db)):
    """Public sign-up. The role is always 'customer'; administrators promote accounts later."""
    try:
        return crud.create_customer(db, **customer.model_dump(), role="customer")
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email already registered") from None


@app.get("/customers/", response_model=list[schemas.Customer])
def read_customers(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] == "customer":
        own = crud.get_customer_by_email(db, current_user["email"])
        return [own] if own else []
    return crud.get_customers(db=db, skip=skip, limit=limit)


@app.get("/customers/{customer_id}", response_model=schemas.Customer)
def read_customer(customer_id: int, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    db_customer = crud.get_customer(db, customer_id)
    if db_customer is None or (current_user["role"] == "customer" and db_customer.email != current_user["email"]):
        raise HTTPException(status_code=404, detail="Customer not found")
    return db_customer


@app.put("/customers/{customer_id}", response_model=schemas.Customer)
def update_customer_endpoint(
    customer_id: int,
    customer: schemas.CustomerUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("admin")),
):
    try:
        db_customer = crud.update_customer(db=db, customer_id=customer_id, customer=customer)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email already registered") from None
    if db_customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return db_customer


@app.delete("/customers/{customer_id}", response_model=schemas.Customer)
def delete_customer_endpoint(
    customer_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_roles("admin"))
):
    db_customer = crud.delete_customer(db=db, customer_id=customer_id)
    if db_customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return db_customer
