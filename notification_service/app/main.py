from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from . import crud, models, schemas
from .database import SessionLocal, engine
from .events import log, start_consumer
from .security import get_current_user, require_roles

models.Base.metadata.create_all(bind=engine)


def notify(customer_id, message: str) -> None:
    if customer_id is None:
        log.warning("Skipping notification without a customer: %s", message)
        return
    db = SessionLocal()
    try:
        crud.create_notification(db, schemas.NotificationCreate(customer_id=customer_id, message=message, type="email"))
    finally:
        db.close()


def on_payment_completed(event: dict) -> None:
    notify(event.get("customer_id"), f"Payment completed for order {event['order_id']}")


def on_shipment_sent(event: dict) -> None:
    notify(event.get("customer_id"), f"Order {event['order_id']} has been shipped")


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_consumer({"payment_completed": on_payment_completed, "shipment_sent": on_shipment_sent})
    yield


app = FastAPI(title="Notification Service", version="1.1.0", lifespan=lifespan)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/notifications/", response_model=schemas.Notification, status_code=201)
def create_notification_endpoint(
    notification: schemas.NotificationCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("admin")),
):
    return crud.create_notification(db=db, notification=notification)


@app.get("/notifications/", response_model=list[schemas.Notification])
def read_notifications(
    skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)
):
    if current_user["role"] == "customer":
        return (
            db.query(models.Notification)
            .filter(models.Notification.customer_id == current_user["customer_id"])
            .order_by(models.Notification.id)
            .offset(skip)
            .limit(limit)
            .all()
        )
    return crud.get_notifications(db=db, skip=skip, limit=limit)


@app.get("/notifications/{notification_id}", response_model=schemas.Notification)
def read_notification(
    notification_id: int, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)
):
    db_notification = crud.get_notification(db=db, notification_id=notification_id)
    if db_notification is None or (
        current_user["role"] == "customer" and db_notification.customer_id != current_user["customer_id"]
    ):
        raise HTTPException(status_code=404, detail="Notification not found")
    return db_notification


@app.put("/notifications/{notification_id}", response_model=schemas.Notification)
def update_notification_endpoint(
    notification_id: int,
    notification: schemas.NotificationUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("admin")),
):
    db_notification = crud.update_notification(db=db, notification_id=notification_id, notification=notification)
    if db_notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return db_notification


@app.delete("/notifications/{notification_id}", response_model=schemas.Notification)
def delete_notification_endpoint(
    notification_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_roles("admin"))
):
    db_notification = crud.delete_notification(db=db, notification_id=notification_id)
    if db_notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    return db_notification
