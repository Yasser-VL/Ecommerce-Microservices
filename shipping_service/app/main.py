from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from . import crud, models, schemas
from .database import SessionLocal, engine
from .events import log, publish, start_consumer
from .security import require_roles

models.Base.metadata.create_all(bind=engine)

READERS = ("service", "staff", "admin")


def on_payment_completed(event: dict) -> None:
    """A payment succeeded: create the shipment and announce that it was sent."""
    order_id = event["order_id"]
    db = SessionLocal()
    try:
        shipment = crud.create_shipment(db, schemas.ShipmentCreate(order_id=order_id, status="processing"))
        shipment_id = shipment.id
    finally:
        db.close()
    publish(
        "shipment_sent",
        {"order_id": order_id, "customer_id": event.get("customer_id"), "shipment_id": shipment_id, "status": "sent"},
    )
    log.info("Shipment %s created for order %s", shipment_id, order_id)


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_consumer({"payment_completed": on_payment_completed})
    yield


app = FastAPI(title="Shipping Service", version="1.1.0", lifespan=lifespan)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/shipments/", response_model=schemas.Shipment, status_code=201)
def create_shipment_endpoint(
    shipment: schemas.ShipmentCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("admin")),
):
    return crud.create_shipment(db, shipment)


@app.get("/shipments/", response_model=list[schemas.Shipment])
def read_shipments(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles(*READERS)),
):
    return crud.get_shipments(db, skip=skip, limit=limit)


@app.get("/shipments/{shipment_id}", response_model=schemas.Shipment)
def read_shipment(
    shipment_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_roles(*READERS))
):
    db_shipment = crud.get_shipment(db, shipment_id)
    if db_shipment is None:
        raise HTTPException(status_code=404, detail="Shipment not found")
    return db_shipment


@app.put("/shipments/{shipment_id}", response_model=schemas.Shipment)
def update_shipment_endpoint(
    shipment_id: int,
    shipment: schemas.ShipmentUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("admin", "staff")),
):
    db_shipment = crud.update_shipment(db, shipment_id, shipment)
    if db_shipment is None:
        raise HTTPException(status_code=404, detail="Shipment not found")
    return db_shipment


@app.delete("/shipments/{shipment_id}", response_model=schemas.Shipment)
def delete_shipment_endpoint(
    shipment_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_roles("admin"))
):
    db_shipment = crud.delete_shipment(db, shipment_id)
    if db_shipment is None:
        raise HTTPException(status_code=404, detail="Shipment not found")
    return db_shipment
