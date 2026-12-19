"""Runs the real nginx.conf in front of the stack (only the upstream addresses are rewritten)."""

import re
import shutil
import subprocess
import uuid

import httpx
import pytest
from conftest import ADMIN, PORTS, ROOT, _wait_for

GATEWAY_PORT = 18080
BASE = f"http://127.0.0.1:{GATEWAY_PORT}"


@pytest.fixture(scope="module")
def gateway(stack, tmp_path_factory):
    if not shutil.which("nginx"):
        pytest.skip("nginx is not installed")
    workdir = tmp_path_factory.mktemp("nginx")
    conf = (ROOT / "nginx.conf").read_text()
    conf = re.sub(r"\s*resolver [^;]+;[^\n]*", "", conf)  # Docker's DNS does not exist here
    conf = conf.replace("listen 80;", f"listen {GATEWAY_PORT};")
    conf = re.sub(r"server (\w+)_service:\d+;", lambda m: f"server 127.0.0.1:{PORTS[m.group(1)]};", conf)
    conf = conf.replace("access_log /dev/stdout;", "access_log off;")
    (workdir / "nginx.conf").write_text(conf)

    proc = subprocess.Popen(
        ["nginx", "-c", str(workdir / "nginx.conf"), "-p", str(workdir), "-g", f"daemon off; pid {workdir}/nginx.pid;"],
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for(lambda: httpx.get(f"{BASE}/health").status_code == 200, "the gateway")
        yield BASE
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_health_and_unknown_routes(gateway):
    assert httpx.get(f"{gateway}/health").text.strip() == "healthy"
    resp = httpx.get(f"{gateway}/nothing-here")
    assert resp.status_code == 404 and resp.json() == {"detail": "Not Found"}


def test_cors_preflight_is_answered_by_the_gateway(gateway):
    resp = httpx.options(f"{gateway}/api/orders/", headers={"Origin": "http://example.com"})
    assert resp.status_code == 204
    assert resp.headers["access-control-allow-origin"] == "*"
    assert "Authorization" in resp.headers["access-control-allow-headers"]


def test_a_customer_can_shop_entirely_through_the_gateway(gateway):
    http = httpx.Client(timeout=15.0)
    email = f"gw-{uuid.uuid4().hex[:8]}@example.com"
    body = {"name": "Gateway User", "email": email, "address": "1 Test Street", "password": "correct-horse-battery"}

    customer = http.post(f"{gateway}/api/customers/", json=body).json()
    token = http.post(f"{gateway}/auth/login", json={"email": email, "password": body["password"]}).json()
    admin = http.post(f"{gateway}/auth/login", json={"email": ADMIN["email"], "password": ADMIN["password"]}).json()
    customer_auth, admin_auth = bearer(token["access_token"]), bearer(admin["access_token"])

    product = http.post(
        f"{gateway}/api/products/", json={"name": "Gadget", "stock": 5, "price": 2.5}, headers=admin_auth
    ).json()
    order = http.post(
        f"{gateway}/api/orders/",
        json={"customer_id": customer["id"], "product_id": product["id"], "quantity": 2},
        headers=customer_auth,
    )
    assert order.status_code == 201, order.text

    assert http.get(f"{gateway}/api/orders/{order.json()['id']}", headers=customer_auth).status_code == 200
    for route in ("payments", "shipments", "notifications"):
        assert http.get(f"{gateway}/api/{route}/", headers=admin_auth).status_code == 200, route


def test_login_attempts_are_rate_limited(gateway):
    """Runs last in this file: it exhausts the per-client login allowance."""
    statuses = [
        httpx.post(
            f"{gateway}/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"}
        ).status_code
        for _ in range(12)
    ]
    assert 401 in statuses and 429 in statuses
    assert statuses.index(429) > statuses.index(401)
