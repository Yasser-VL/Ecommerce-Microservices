"""Behaviour when a dependency is down."""

import uuid

from conftest import url


def test_stock_is_returned_when_payment_cannot_be_requested(api, admin_headers, stack):
    customer, headers = api.new_customer(f"fail-{uuid.uuid4().hex[:8]}@example.com")
    product = api.new_product(admin_headers, stock=4)

    stack.stop("payment")
    try:
        resp = api.order(headers, customer["id"], product["id"], quantity=2)
        assert resp.status_code in (502, 503), resp.text
    finally:
        stack.start("payment")

    after = api.http.get(f"{url('inventory')}/products/{product['id']}", headers=admin_headers).json()
    assert after["stock"] == 4

    orders = api.http.get(f"{url('order')}/orders/", headers=headers).json()
    assert [o["status"] for o in orders] == ["failed"]
