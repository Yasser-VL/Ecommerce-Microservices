from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBearer
from sqlalchemy.orm import Session
from . import crud, models, schemas
from .database import SessionLocal, engine
import httpx
import jwt

SECRET_KEY = "secret"
ALGORITHM = "HS256"

security = HTTPBearer()

def get_current_user(credentials: HTTPBearer = Depends(security)):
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
    def role_checker(current_user = Depends(get_current_user)):
        if current_user["role"] != required_role:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return current_user
    return role_checker

app = FastAPI(title="Order Service", version="1.0.0")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.post("/orders/", response_model=schemas.Order)
async def create_order_endpoint(order: schemas.OrderCreate, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    if current_user["role"] not in ["customer", "staff", "admin"]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Step 1: Validate customer
        try:
            cust_resp = await client.get(f"http://customer_service:8001/customers/{order.customer_id}")
            cust_resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            raise HTTPException(status_code=400, detail="Invalid customer")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Customer service unreachable: {str(e)}")

        # Step 2: Validate & update inventory
        try:
            prod_resp = await client.get(f"http://inventory_service:8002/products/{order.product_id}")
            prod_resp.raise_for_status()
            product_data = prod_resp.json()
            if product_data["stock"] < order.quantity:
                raise HTTPException(status_code=400, detail="Insufficient stock")
            update_data = {"stock": product_data["stock"] - order.quantity}
            update_resp = await client.put(f"http://inventory_service:8002/products/{order.product_id}", json=update_data)
            update_resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            raise HTTPException(status_code=400, detail="Invalid product")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Inventory service error: {str(e)}")

        # Step 3: Create payment
        try:
            pay_data = {"order_id": 0, "amount": 100.0, "status": "pending"}
            pay_resp = await client.post("http://payment_service:8003/payments/", json=pay_data)
            pay_resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            raise HTTPException(status_code=500, detail="Payment failed")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Payment service unreachable: {str(e)}")

    db_order = crud.create_order(db=db, order=order)
    return db_order

@app.get("/orders/", response_model=list[schemas.Order])
def read_orders(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    if current_user["role"] == "customer":
        # Own orders (filter by customer_id)
        return db.query(models.Order).filter(models.Order.customer_id == 2).offset(skip).limit(limit).all()  # Map email to ID
    elif current_user["role"] == "staff":
        return crud.get_orders(db=db, skip=skip, limit=limit)
    return crud.get_orders(db=db, skip=skip, limit=limit)

@app.get("/orders/{order_id}", response_model=schemas.Order)
def read_order(order_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    if current_user["role"] == "customer":
        db_order = db.query(models.Order).filter(models.Order.id == order_id, models.Order.customer_id == 2).first()
    else:
        db_order = crud.get_order(db=db, order_id=order_id)
    if db_order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return db_order

@app.put("/orders/{order_id}", response_model=schemas.Order)
def update_order_endpoint(order_id: int, order: schemas.OrderUpdate, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    if current_user["role"] not in ["staff", "admin"]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    db_order = crud.update_order(db=db, order_id=order_id, order=order)
    if db_order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return db_order

@app.delete("/orders/{order_id}", response_model=schemas.Order)
def delete_order_endpoint(order_id: int, db: Session = Depends(get_db), current_user = Depends(require_role("admin"))):
    db_order = crud.delete_order(db=db, order_id=order_id)
    if db_order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return db_order