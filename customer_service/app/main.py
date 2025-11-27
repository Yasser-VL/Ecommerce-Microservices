from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from . import crud, models, schemas
from .database import SessionLocal, engine
import jwt
from datetime import datetime, timedelta
import os

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Customer Service", version="1.0.0")

# Use env var for security (set in docker-compose.yml)
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-change-in-prod")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

security = HTTPBearer()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        role: str = payload.get("role")
        if email is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        return {"email": email, "role": role}
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

def require_role(required_role: str):
    def role_checker(current_user: dict = Depends(get_current_user)):
        if current_user["role"] != required_role:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return current_user
    return role_checker

@app.post("/auth/login", response_model=schemas.Token)
def login(login: schemas.Login, db: Session = Depends(get_db)):
    customer = crud.authenticate_user(db, login)
    if not customer:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    access_token = create_access_token({"sub": customer.email, "role": customer.role})
    return {"access_token": access_token, "token_type": "bearer"}

# Create public for bootstrap (no auth required)
@app.post("/customers/", response_model=schemas.Customer)
def create_customer_endpoint(customer: schemas.CustomerCreate, db: Session = Depends(get_db)):
    return crud.create_customer(db=db, customer=customer)

@app.get("/customers/", response_model=list[schemas.Customer])
def read_customers(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    if current_user["role"] == "customer":
        return db.query(models.Customer).filter(models.Customer.email == current_user["email"]).offset(skip).limit(limit).all()
    return crud.get_customers(db=db, skip=skip, limit=limit)

@app.get("/customers/{customer_id}", response_model=schemas.Customer)
def read_customer(customer_id: int, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    if current_user["role"] == "customer":
        db_customer = db.query(models.Customer).filter(models.Customer.id == customer_id, models.Customer.email == current_user["email"]).first()
    else:
        db_customer = crud.get_customer(db, customer_id)
    if db_customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return db_customer

@app.put("/customers/{customer_id}", response_model=schemas.Customer)
def update_customer_endpoint(customer_id: int, customer: schemas.CustomerUpdate, db: Session = Depends(get_db), current_user: dict = Depends(require_role("admin"))):
    db_customer = crud.update_customer(db=db, customer_id=customer_id, customer=customer)
    if db_customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return db_customer

@app.delete("/customers/{customer_id}", response_model=schemas.Customer)
def delete_customer_endpoint(customer_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role("admin"))):
    db_customer = crud.delete_customer(db=db, customer_id=customer_id)
    if db_customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return db_customer