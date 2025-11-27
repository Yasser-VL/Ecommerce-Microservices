import redis
import json
import threading
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from . import crud, models, schemas
from .database import SessionLocal, engine

models.Base.metadata.create_all(bind=engine)
app = FastAPI(title="Shipping Service", version="1.0.0")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def subscribe_to_payments():
    """Thread-safe subscriber to 'payment_completed' (runs in background)."""
    r = redis.Redis(host='redis', port=6379, decode_responses=True)
    pubsub = r.pubsub()
    pubsub.subscribe("payment_completed")
    print("Shipping Service subscribed to 'payment_completed'")
    
    for message in pubsub.listen():
        if message['type'] == 'message':
            event = json.loads(message['data'])
            order_id = event['order_id']
            print(f"Received payment for order {order_id}—creating shipment")
            
            db = SessionLocal()
            try:
                shipment = schemas.ShipmentCreate(order_id=order_id, status="processing")
                db_shipment = crud.create_shipment(db, shipment)
                
                # Publish 'shipment_sent'
                r = redis.Redis(host='redis', port=6379, decode_responses=True)
                sent_event = json.dumps({"order_id": order_id, "shipment_id": db_shipment.id, "status": "sent"})
                r.publish("shipment_sent", sent_event)
                print(f"Shipment {db_shipment.id} created and 'shipment_sent' published for order {order_id}")
                
            finally:
                db.close()

@app.on_event("startup")
def startup_event():
    """Start Redis subscriber in a background thread (non-blocking)."""
    subscriber_thread = threading.Thread(target=subscribe_to_payments, daemon=True)
    subscriber_thread.start()
    print("Background Redis subscriber started for Shipping Service")

@app.post("/shipments/", response_model=schemas.Shipment)
def create_shipment_endpoint(shipment: schemas.ShipmentCreate, db: Session = Depends(get_db)):
    return crud.create_shipment(db, shipment)

@app.get("/shipments/", response_model=list[schemas.Shipment])
def read_shipments(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return crud.get_shipments(db, skip=skip, limit=limit)

@app.get("/shipments/{shipment_id}", response_model=schemas.Shipment)
def read_shipment(shipment_id: int, db: Session = Depends(get_db)):
    db_shipment = crud.get_shipment(db, shipment_id)
    if db_shipment is None:
        raise HTTPException(status_code=404, detail="Shipment not found")
    return db_shipment

@app.put("/shipments/{shipment_id}", response_model=schemas.Shipment)
def update_shipment_endpoint(shipment_id: int, shipment: schemas.ShipmentUpdate, db: Session = Depends(get_db)):
    db_shipment = crud.update_shipment(db, shipment_id, shipment)
    if db_shipment is None:
        raise HTTPException(status_code=404, detail="Shipment not found")
    return db_shipment

@app.delete("/shipments/{shipment_id}", response_model=schemas.Shipment)
def delete_shipment_endpoint(shipment_id: int, db: Session = Depends(get_db)):
    db_shipment = crud.delete_shipment(db, shipment_id)
    if db_shipment is None:
        raise HTTPException(status_code=404, detail="Shipment not found")
    return db_shipment