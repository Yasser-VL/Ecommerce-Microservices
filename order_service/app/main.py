import os
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from . import crud, models, schemas
from .database import SessionLocal, engine
from .events import log, start_consumer
from .security import create_token, get_current_user, require_roles

models.Base.metadata.create_all(bind=engine)

CUSTOMER_URL = os.getenv("CUSTOMER_SERVICE_URL", "http://customer_service:8001")
INVENTORY_URL = os.getenv("INVENTORY_SERVICE_URL", "http://inventory_service:8002")
PAYMENT_URL = os.getenv("PAYMENT_SERVICE_URL", "http://payment_service:8003")


def set_status_from_event(status: str):
    """Build an event handler that moves the order named in the event to `status`."""

    def handler(event: dict) -> None:
        db = SessionLocal()
        try:
            crud.update_order(db, event["order_id"], schemas.OrderUpdate(status=status))
        finally:
            db.close()

    return handler


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_consumer(
        {
            "payment_completed": set_status_from_event("paid"),
            "shipment_sent": set_status_from_event("shipped"),
        }
    )
    yield


app = FastAPI(title="Order Service", version="1.1.0", lifespan=lifespan)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def service_headers() -> dict:
    """Short-lived token that lets this service call the others as a trusted internal caller."""
    return {"Authorization": f"Bearer {create_token('order_service', 'service', expires_minutes=1)}"}


async def call(client: httpx.AsyncClient, method: str, url: str, service: str, **kwargs) -> httpx.Response:
    try:
        return await client.request(method, url, **kwargs)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail=f"{service} service unreachable: {exc.__class__.__name__}") from exc


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/orders/", response_model=schemas.Order, status_code=201)
async def create_order_endpoint(
    order: schemas.OrderCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("customer", "staff", "admin")),
):
    """Checkout: validate the customer, reserve stock, record the order, then request payment.

    Shipping and notifications follow from the payment event; the order status moves
    pending -> paid -> shipped as those events arrive.
    """
    if current_user["role"] == "customer" and order.customer_id != current_user["customer_id"]:
        raise HTTPException(status_code=403, detail="Customers can only place orders for themselves")

    async with httpx.AsyncClient(timeout=10.0, headers=service_headers()) as client:
        # 1. The customer must exist.
        resp = await call(client, "GET", f"{CUSTOMER_URL}/customers/{order.customer_id}", "Customer")
        if resp.status_code == 404:
            raise HTTPException(status_code=400, detail="Invalid customer")
        resp.raise_for_status()

        # 2. The product must exist; its price decides the amount to charge.
        resp = await call(client, "GET", f"{INVENTORY_URL}/products/{order.product_id}", "Inventory")
        if resp.status_code == 404:
            raise HTTPException(status_code=400, detail="Invalid product")
        resp.raise_for_status()
        price = resp.json()["price"]

        # 3. Reserve the stock atomically so concurrent orders cannot oversell.
        resp = await call(
            client,
            "POST",
            f"{INVENTORY_URL}/products/{order.product_id}/reserve",
            "Inventory",
            json={"quantity": order.quantity},
        )
        if resp.status_code == 409:
            raise HTTPException(status_code=400, detail="Insufficient stock")
        resp.raise_for_status()

        # 4. Record the order and ask for payment. If payment cannot be requested, undo the reservation.
        db_order = crud.create_order(db=db, order=order)
        try:
            resp = await call(
                client,
                "POST",
                f"{PAYMENT_URL}/payments/",
                "Payment",
                json={
                    "order_id": db_order.id,
                    "customer_id": order.customer_id,
                    "amount": round(price * order.quantity, 2),
                },
            )
            resp.raise_for_status()
        except (HTTPException, httpx.HTTPStatusError):
            crud.update_order(db, db_order.id, schemas.OrderUpdate(status="failed"))
            try:
                await call(
                    client,
                    "POST",
                    f"{INVENTORY_URL}/products/{order.product_id}/release",
                    "Inventory",
                    json={"quantity": order.quantity},
                )
            except HTTPException:
                log.error("Could not release stock for failed order %s; manual correction needed", db_order.id)
            raise HTTPException(
                status_code=502, detail="Payment could not be requested; the order was cancelled"
            ) from None

    return db_order


@app.get("/orders/", response_model=list[schemas.Order])
def read_orders(
    skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)
):
    if current_user["role"] == "customer":
        return crud.get_orders_for_customer(db, current_user["customer_id"], skip=skip, limit=limit)
    return crud.get_orders(db=db, skip=skip, limit=limit)


@app.get("/orders/{order_id}", response_model=schemas.Order)
def read_order(order_id: int, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    db_order = crud.get_order(db=db, order_id=order_id)
    if db_order is None or (current_user["role"] == "customer" and db_order.customer_id != current_user["customer_id"]):
        raise HTTPException(status_code=404, detail="Order not found")
    return db_order


@app.put("/orders/{order_id}", response_model=schemas.Order)
def update_order_endpoint(
    order_id: int,
    order: schemas.OrderUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles("staff", "admin")),
):
    db_order = crud.update_order(db=db, order_id=order_id, order=order)
    if db_order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return db_order


@app.delete("/orders/{order_id}", response_model=schemas.Order)
def delete_order_endpoint(
    order_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_roles("admin"))
):
    db_order = crud.delete_order(db=db, order_id=order_id)
    if db_order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return db_order
