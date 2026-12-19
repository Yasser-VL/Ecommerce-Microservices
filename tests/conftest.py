"""Starts the real stack (six services + Redis) as local processes and exposes it to the tests."""

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent
SECRET = "test-secret-key-not-for-production"
ADMIN = {"email": "admin@example.com", "password": "admin-password-123"}

PORTS = {
    "customer": 18001,
    "inventory": 18002,
    "order": 18000,
    "payment": 18003,
    "shipping": 18004,
    "notification": 18005,
}
REDIS_PORT = 16379


def url(service: str) -> str:
    return f"http://127.0.0.1:{PORTS[service]}"


def _wait_for(check, what: str, timeout: float = 30.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if check():
                return
        except Exception:
            pass
        time.sleep(0.2)
    raise RuntimeError(f"Timed out waiting for {what}")


def _redis_up(port: int) -> bool:
    with socket.create_connection(("127.0.0.1", port), timeout=0.5):
        return True


@pytest.fixture(scope="session")
def stack(tmp_path_factory):
    data = tmp_path_factory.mktemp("data")
    processes = {}

    redis_port = REDIS_PORT
    if shutil.which("redis-server"):
        processes["redis"] = subprocess.Popen(
            ["redis-server", "--port", str(redis_port), "--save", "", "--appendonly", "no"],
            stdout=subprocess.DEVNULL,
        )
    elif os.getenv("TEST_REDIS_PORT"):
        redis_port = int(os.environ["TEST_REDIS_PORT"])
    else:
        pytest.skip("redis-server is not installed and TEST_REDIS_PORT is not set")
    _wait_for(lambda: _redis_up(redis_port), "Redis")

    env = {
        **os.environ,
        "SECRET_KEY": SECRET,
        "ADMIN_EMAIL": ADMIN["email"],
        "ADMIN_PASSWORD": ADMIN["password"],
        "REDIS_HOST": "127.0.0.1",
        "REDIS_PORT": str(redis_port),
        "CUSTOMER_SERVICE_URL": url("customer"),
        "INVENTORY_SERVICE_URL": url("inventory"),
        "PAYMENT_SERVICE_URL": url("payment"),
    }
    stack = Stack(processes, env, data)
    try:
        for name in PORTS:
            stack.start(name)
        time.sleep(1.0)  # let the Redis subscribers attach
        yield stack
    finally:
        stack.shutdown()


class Stack:
    """The running services. Tests can stop and restart one to simulate an outage."""

    def __init__(self, processes, env, data_dir):
        self.processes = processes
        self.env = env
        self.data_dir = data_dir

    def start(self, name: str) -> None:
        env = {**self.env, "DATABASE_URL": f"sqlite:///{self.data_dir}/{name}.db"}
        self.processes[name] = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(PORTS[name]),
                "--log-level",
                "warning",
            ],
            cwd=ROOT / f"{name}_service",
            env=env,
        )
        _wait_for(lambda: httpx.get(f"{url(name)}/health").status_code == 200, f"{name} service")

    def stop(self, name: str) -> None:
        proc = self.processes[name]
        proc.terminate()
        proc.wait(timeout=10)

    def shutdown(self) -> None:
        for proc in self.processes.values():
            if proc.poll() is None:
                proc.terminate()
        for proc in self.processes.values():
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


class Api:
    """Tiny helper around httpx that talks to the services directly."""

    def __init__(self):
        self.http = httpx.Client(timeout=15.0)

    def login(self, email: str, password: str) -> dict:
        resp = self.http.post(f"{url('customer')}/auth/login", json={"email": email, "password": password})
        assert resp.status_code == 200, resp.text
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    def register(self, email: str, password: str = "correct-horse-battery", **extra) -> httpx.Response:
        body = {"name": "Test User", "email": email, "address": "1 Test Street", "password": password, **extra}
        return self.http.post(f"{url('customer')}/customers/", json=body)

    def new_customer(self, email: str) -> tuple[dict, dict]:
        """Register and log in. Returns (customer record, auth headers)."""
        resp = self.register(email)
        assert resp.status_code == 201, resp.text
        return resp.json(), self.login(email, "correct-horse-battery")

    def new_product(self, admin_headers: dict, name="Widget", stock=10, price=9.5) -> dict:
        resp = self.http.post(
            f"{url('inventory')}/products/", json={"name": name, "stock": stock, "price": price}, headers=admin_headers
        )
        assert resp.status_code == 201, resp.text
        return resp.json()

    def order(self, headers: dict, customer_id: int, product_id: int, quantity: int = 1) -> httpx.Response:
        return self.http.post(
            f"{url('order')}/orders/",
            json={"customer_id": customer_id, "product_id": product_id, "quantity": quantity},
            headers=headers,
        )

    def wait_for(self, fetch, predicate, what: str, timeout: float = 15.0):
        deadline = time.time() + timeout
        value = None
        while time.time() < deadline:
            value = fetch()
            if predicate(value):
                return value
            time.sleep(0.2)
        raise AssertionError(f"Timed out waiting for {what}; last value: {value}")


@pytest.fixture(scope="session")
def api(stack):
    return Api()


@pytest.fixture(scope="session")
def admin_headers(api):
    return api.login(ADMIN["email"], ADMIN["password"])
