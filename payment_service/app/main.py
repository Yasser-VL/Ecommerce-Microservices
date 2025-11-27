import redis
import json
from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from . import crud, models, schemas
from .database import SessionLocal, engine

models.Base.metadata.create_all(bind=engine)
app = FastAPI(title="Payment Service", version="1.0.0")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

async def process_after_payment(payment_id: int, order_id: int):
    db = SessionLocal()
    try:
        crud.update_payment(db, payment_id, schemas.PaymentUpdate(status="success"))
        
        # Publish to Redis channel (triggers Shipping via pub/sub)
        r = redis.Redis(host='redis', port=6379, decode_responses=True)
        event = json.dumps({"order_id": order_id, "status": "completed"})
        r.publish("payment_completed", event)
        print(f"Published 'payment_completed' event for order {order_id} to Redis")
        
        # No sync HTTP to Shipping—event-driven!
        
    finally:
        db.close()

@app.post("/payments/", response_model=schemas.Payment)
async def create_payment_endpoint(payment: schemas.PaymentCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    db_payment = crud.create_payment(db=db, payment=payment)
    background_tasks.add_task(process_after_payment, db_payment.id, payment.order_id)
    return db_payment

@app.get("/payments/", response_model=list[schemas.Payment])
def read_payments(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return crud.get_payments(db=db, skip=skip, limit=limit)

@app.get("/payments/{payment_id}", response_model=schemas.Payment)
def read_payment(payment_id: int, db: Session = Depends(get_db)):
    db_payment = crud.get_payment(db=db, payment_id=payment_id)
    if db_payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    return db_payment

@app.put("/payments/{payment_id}", response_model=schemas.Payment)
def update_payment_endpoint(payment_id: int, payment: schemas.PaymentUpdate, db: Session = Depends(get_db)):
    db_payment = crud.update_payment(db=db, payment_id=payment_id, payment=payment)
    if db_payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    return db_payment

@app.delete("/payments/{payment_id}", response_model=schemas.Payment)
def delete_payment_endpoint(payment_id: int, db: Session = Depends(get_db)):
    db_payment = crud.delete_payment(db=db, payment_id=payment_id)
    if db_payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    return db_payment