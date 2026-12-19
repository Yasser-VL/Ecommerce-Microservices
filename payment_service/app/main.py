from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from . import crud, models, schemas
from .database import SessionLocal, engine
from .events import log, publish
from .security import require_roles

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Payment Service", version="1.1.0")

# Everything here is internal: only the order service (role "service") and back-office users may call it.
INTERNAL = ("service", "staff", "admin")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def process_after_payment(payment_id: int):
    """Simulated payment provider: approve the payment, then announce it so shipping and notifications can react."""
    db = SessionLocal()
    try:
        payment = crud.update_payment(db, payment_id, schemas.PaymentUpdate(status="success"))
        try:
            publish(
                "payment_completed",
                {"order_id": payment.order_id, "customer_id": payment.customer_id, "status": "completed"},
            )
            log.info("Published payment_completed for order %s", payment.order_id)
        except Exception:
            log.exception("Could not publish payment_completed for order %s", payment.order_id)
    finally:
        db.close()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/payments/", response_model=schemas.Payment, status_code=201)
def create_payment_endpoint(
    payment: schemas.PaymentCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles(*INTERNAL)),
):
    db_payment = crud.create_payment(db=db, payment=payment)
    background_tasks.add_task(process_after_payment, db_payment.id)
    return db_payment


@app.get("/payments/", response_model=list[schemas.Payment])
def read_payments(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles(*INTERNAL)),
):
    return crud.get_payments(db=db, skip=skip, limit=limit)


@app.get("/payments/{payment_id}", response_model=schemas.Payment)
def read_payment(
    payment_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_roles(*INTERNAL))
):
    db_payment = crud.get_payment(db=db, payment_id=payment_id)
    if db_payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    return db_payment


@app.put("/payments/{payment_id}", response_model=schemas.Payment)
def update_payment_endpoint(
    payment_id: int,
    payment: schemas.PaymentUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("admin")),
):
    db_payment = crud.update_payment(db=db, payment_id=payment_id, payment=payment)
    if db_payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    return db_payment


@app.delete("/payments/{payment_id}", response_model=schemas.Payment)
def delete_payment_endpoint(
    payment_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_roles("admin"))
):
    db_payment = crud.delete_payment(db=db, payment_id=payment_id)
    if db_payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    return db_payment
