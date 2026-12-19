"""Authentication and authorization across the services."""

import uuid

from conftest import url


def email() -> str:
    return f"user-{uuid.uuid4().hex[:8]}@example.com"


def test_every_service_is_healthy(api):
    for service in ("customer", "inventory", "order", "payment", "shipping", "notification"):
        assert api.http.get(f"{url(service)}/health").json() == {"status": "ok"}


def test_sign_up_ignores_a_requested_role(api):
    resp = api.register(email(), role="admin")
    assert resp.status_code == 201
    assert resp.json()["role"] == "customer"


def test_duplicate_email_is_a_conflict_not_a_server_error(api):
    address = email()
    assert api.register(address).status_code == 201
    assert api.register(address).status_code == 409


def test_weak_password_is_rejected(api):
    assert api.register(email(), password="short").status_code == 422


def test_wrong_password_cannot_log_in(api):
    address = email()
    api.register(address)
    resp = api.http.post(f"{url('customer')}/auth/login", json={"email": address, "password": "wrong-password"})
    assert resp.status_code == 401


def test_a_token_from_the_customer_service_is_accepted_by_the_other_services(api):
    _, headers = api.new_customer(email())
    assert api.http.get(f"{url('inventory')}/products/", headers=headers).status_code == 200
    assert api.http.get(f"{url('order')}/orders/", headers=headers).status_code == 200
    assert api.http.get(f"{url('notification')}/notifications/", headers=headers).status_code == 200


def test_forged_and_missing_tokens_are_rejected(api):
    forged = {"Authorization": "Bearer not-a-real-token"}
    assert api.http.get(f"{url('inventory')}/products/", headers=forged).status_code == 401
    assert api.http.get(f"{url('inventory')}/products/").status_code in (401, 403)


def test_internal_services_are_closed_to_anonymous_and_customer_callers(api):
    _, customer = api.new_customer(email())
    for service, path in (("payment", "/payments/"), ("shipping", "/shipments/")):
        assert api.http.get(f"{url(service)}{path}").status_code in (401, 403)
        assert api.http.get(f"{url(service)}{path}", headers=customer).status_code == 403
    resp = api.http.post(f"{url('payment')}/payments/", json={"order_id": 1, "amount": 1.0}, headers=customer)
    assert resp.status_code == 403


def test_customers_cannot_manage_the_catalogue_or_other_accounts(api, admin_headers):
    victim, _ = api.new_customer(email())
    _, customer = api.new_customer(email())
    body = {"name": "Free stuff", "stock": 5, "price": 0}
    assert api.http.post(f"{url('inventory')}/products/", json=body, headers=customer).status_code == 403
    assert api.http.delete(f"{url('customer')}/customers/{victim['id']}", headers=customer).status_code == 403
    assert api.http.get(f"{url('customer')}/customers/{victim['id']}", headers=customer).status_code == 404
    assert len(api.http.get(f"{url('customer')}/customers/", headers=customer).json()) == 1
    assert len(api.http.get(f"{url('customer')}/customers/", headers=admin_headers).json()) > 1


def test_only_admins_can_promote_accounts(api, admin_headers):
    record, customer = api.new_customer(email())
    resp = api.http.put(f"{url('customer')}/customers/{record['id']}", json={"role": "staff"}, headers=customer)
    assert resp.status_code == 403
    resp = api.http.put(f"{url('customer')}/customers/{record['id']}", json={"role": "staff"}, headers=admin_headers)
    assert resp.status_code == 200 and resp.json()["role"] == "staff"
