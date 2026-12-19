"""The full order journey across all six services, including the Redis events."""

import uuid
from concurrent.futures import ThreadPoolExecutor

from conftest import url


def email() -> str:
    return f"buyer-{uuid.uuid4().hex[:8]}@example.com"


def stock_of(api, headers, product_id) -> int:
    return api.http.get(f"{url('inventory')}/products/{product_id}", headers=headers).json()["stock"]


def test_order_flows_through_payment_shipping_and_notifications(api, admin_headers):
    customer, headers = api.new_customer(email())
    product = api.new_product(admin_headers, stock=10, price=9.5)

    resp = api.order(headers, customer["id"], product["id"], quantity=3)
    assert resp.status_code == 201, resp.text
    order = resp.json()
    assert order["status"] == "pending" and order["quantity"] == 3

    # Payment -> shipment -> order status, driven by Redis events.
    shipped = api.wait_for(
        lambda: api.http.get(f"{url('order')}/orders/{order['id']}", headers=headers).json(),
        lambda o: o["status"] == "shipped",
        "order to be shipped",
    )
    assert shipped["customer_id"] == customer["id"]

    assert stock_of(api, headers, product["id"]) == 7

    payments = api.http.get(f"{url('payment')}/payments/", headers=admin_headers).json()
    payment = next(p for p in payments if p["order_id"] == order["id"])
    assert payment["amount"] == 28.5 and payment["customer_id"] == customer["id"] and payment["status"] == "success"

    shipments = api.http.get(f"{url('shipping')}/shipments/", headers=admin_headers).json()
    assert [s for s in shipments if s["order_id"] == order["id"]]

    notes = api.wait_for(
        lambda: api.http.get(f"{url('notification')}/notifications/", headers=headers).json(),
        lambda n: len(n) >= 2,
        "both notifications",
    )
    messages = " ".join(n["message"] for n in notes)
    assert f"Payment completed for order {order['id']}" in messages
    assert f"Order {order['id']} has been shipped" in messages


def test_orders_and_notifications_are_private_to_their_owner(api, admin_headers):
    alice, alice_headers = api.new_customer(email())
    _, bob_headers = api.new_customer(email())
    product = api.new_product(admin_headers, stock=5)

    order = api.order(alice_headers, alice["id"], product["id"]).json()
    api.wait_for(
        lambda: api.http.get(f"{url('notification')}/notifications/", headers=alice_headers).json(),
        lambda n: len(n) >= 1,
        "alice's notification",
    )

    assert api.http.get(f"{url('order')}/orders/{order['id']}", headers=bob_headers).status_code == 404
    assert api.http.get(f"{url('order')}/orders/", headers=bob_headers).json() == []
    assert api.http.get(f"{url('notification')}/notifications/", headers=bob_headers).json() == []


def test_a_customer_cannot_order_on_behalf_of_someone_else(api, admin_headers):
    victim, _ = api.new_customer(email())
    _, attacker = api.new_customer(email())
    product = api.new_product(admin_headers, stock=5)
    resp = api.order(attacker, victim["id"], product["id"])
    assert resp.status_code == 403
    assert stock_of(api, admin_headers, product["id"]) == 5


def test_insufficient_stock_is_refused_and_leaves_stock_alone(api, admin_headers):
    customer, headers = api.new_customer(email())
    product = api.new_product(admin_headers, stock=2)
    resp = api.order(headers, customer["id"], product["id"], quantity=3)
    assert resp.status_code == 400 and "stock" in resp.json()["detail"].lower()
    assert stock_of(api, admin_headers, product["id"]) == 2


def test_unknown_product_and_invalid_quantity(api, admin_headers):
    customer, headers = api.new_customer(email())
    assert api.order(headers, customer["id"], 999999).status_code == 400
    product = api.new_product(admin_headers, stock=2)
    assert api.order(headers, customer["id"], product["id"], quantity=0).status_code == 422
    assert api.order(headers, customer["id"], product["id"], quantity=-1).status_code == 422


def test_concurrent_orders_never_oversell(api, admin_headers):
    customers = [api.new_customer(email()) for _ in range(8)]
    product = api.new_product(admin_headers, stock=3)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda c: api.order(c[1], c[0]["id"], product["id"]).status_code, customers))

    assert results.count(201) == 3
    assert results.count(400) == 5
    assert stock_of(api, admin_headers, product["id"]) == 0
