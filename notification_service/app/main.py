import redis
import json
import threading
from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBearer
from sqlalchemy.orm import Session
from . import crud, models, schemas
from .database import SessionLocal, engine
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

app = FastAPI(title="Notification Service", version="1.0.0")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def start_consumer():
    r = redis.Redis(host='redis', port=6379, decode_responses=True)
    pubsub = r.pubsub()
    pubsub.subscribe("payment_completed")
    print("Subscribed to Redis channel 'payment_completed'")

    for message in pubsub.listen():
        if message['type'] == 'message':
            event = json.loads(message['data'])
            order_id = event['order_id']
            db = SessionLocal()
            try:
                notif = schemas.NotificationCreate(customer_id=1, message=f"Payment completed for order {order_id}", type="email")
                crud.create_notification(db, notif)
            finally:
                db.close()
            print(f"Notification sent for order {order_id}")

threading.Thread(target=start_consumer, daemon=True).start()

@app.post("/notifications/", response_model=schemas.Notification)
def create_notification_endpoint(notification: schemas.NotificationCreate, db: Session = Depends(get_db), current_user = Depends(require_role("admin"))):
    return crud.create_notification(db=db, notification=notification)

@app.get("/notifications/", response_model=list[schemas.Notification])
def read_notifications(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    if current_user["role"] == "customer":
        # Own notifications
        return db.query(models.Notification).filter(models.Notification.customer_id == 1).offset(skip).limit(limit).all()
    return crud.get_notifications(db=db, skip=skip, limit=limit)

@app.get("/notifications/{notification_id}", response_model=schemas.Notification)
def read_notification(notification_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    if current_user["role"] == "customer":
        db_notification = db.query(models.Notification).filter(models.Notification.id == notification_id, models.Notification.customer_id == 1).first()
    else:
        db_notification = crud.get_notification(db=db, notification_id=notification_id)
    if db_notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return db_notification

@app.put("/notifications/{notification_id}", response_model=schemas.Notification)
def update_notification_endpoint(notification_id: int, notification: schemas.NotificationUpdate, db: Session = Depends(get_db), current_user = Depends(require_role("admin"))):
    db_notification = crud.update_notification(db=db, notification_id=notification_id, notification=notification)
    if db_notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return db_notification

@app.delete("/notifications/{notification_id}", response_model=schemas.Notification)
def delete_notification_endpoint(notification_id: int, db: Session = Depends(get_db), current_user = Depends(require_role("admin"))):
    db_notification = crud.delete_notification(db=db, notification_id=notification_id)
    if db_notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return db_notification