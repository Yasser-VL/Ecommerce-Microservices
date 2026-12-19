import bcrypt
from sqlalchemy.orm import Session

from app.models import Customer
from app.schemas import CustomerUpdate, Login


def _hash(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _matches(password: str, stored) -> bool:
    stored = stored.encode("utf-8") if isinstance(stored, str) else stored
    return bcrypt.checkpw(password.encode("utf-8"), stored)


def create_customer(db: Session, *, name: str, email: str, address: str, password: str, role: str = "customer"):
    db_customer = Customer(name=name, email=email, address=address, role=role, password_hash=_hash(password))
    db.add(db_customer)
    db.commit()
    db.refresh(db_customer)
    return db_customer


def get_customers(db: Session, skip: int = 0, limit: int = 100):
    return db.query(Customer).order_by(Customer.id).offset(skip).limit(limit).all()


def get_customer(db: Session, customer_id: int):
    return db.query(Customer).filter(Customer.id == customer_id).first()


def get_customer_by_email(db: Session, email: str):
    return db.query(Customer).filter(Customer.email == email).first()


def update_customer(db: Session, customer_id: int, customer: CustomerUpdate):
    db_customer = get_customer(db, customer_id)
    if db_customer:
        for key, value in customer.model_dump(exclude_unset=True).items():
            if key == "password":
                db_customer.password_hash = _hash(value)
            elif value is not None:
                setattr(db_customer, key, value)
        db.commit()
        db.refresh(db_customer)
    return db_customer


def delete_customer(db: Session, customer_id: int):
    db_customer = get_customer(db, customer_id)
    if db_customer:
        db.delete(db_customer)
        db.commit()
    return db_customer


def authenticate_user(db: Session, login: Login):
    customer = get_customer_by_email(db, login.email)
    if customer and _matches(login.password, customer.password_hash):
        return customer
    return None
