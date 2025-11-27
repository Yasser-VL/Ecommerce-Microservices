import bcrypt
from sqlalchemy.orm import Session
from app.models import Customer
from app.schemas import CustomerCreate, CustomerUpdate, Login

def create_customer(db: Session, customer: CustomerCreate):
    hashed = bcrypt.hashpw(customer.password.encode('utf-8'), bcrypt.gensalt())
    customer_dict = customer.dict(exclude={'password'})
    db_customer = Customer(password_hash=hashed, **customer_dict)
    db.add(db_customer)
    db.commit()
    db.refresh(db_customer)
    return db_customer

def get_customers(db: Session, skip: int = 0, limit: int = 100):
    return db.query(Customer).offset(skip).limit(limit).all()

def get_customer(db: Session, customer_id: int):
    return db.query(Customer).filter(Customer.id == customer_id).first()

def update_customer(db: Session, customer_id: int, customer: CustomerUpdate):
    db_customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if db_customer:
        update_data = customer.dict(exclude_unset=True)
        for key, value in update_data.items():
            if key == "password":
                # Re-hash if password updated
                setattr(db_customer, "password_hash", bcrypt.hashpw(value.encode('utf-8'), bcrypt.gensalt()))
            else:
                setattr(db_customer, key, value)
        db.commit()
        db.refresh(db_customer)
    return db_customer

def delete_customer(db: Session, customer_id: int):
    db_customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if db_customer:
        db.delete(db_customer)
        db.commit()
    return db_customer

def authenticate_user(db: Session, login: Login):
    customer = db.query(Customer).filter(Customer.email == login.email).first()
    if customer and bcrypt.checkpw(login.password.encode('utf-8'), customer.password_hash):
        return customer
    return None