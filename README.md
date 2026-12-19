# E-Commerce Microservices Platform

[![CI](https://github.com/Yasser-VL/Ecommerce-Microservices/actions/workflows/ci.yml/badge.svg)](https://github.com/Yasser-VL/Ecommerce-Microservices/actions/workflows/ci.yml)

A containerised e-commerce backend made of six independent FastAPI services behind an Nginx API gateway. Services call each other over authenticated HTTP for checkout and react to each other through Redis pub/sub events afterwards.

## Architecture

```
                          ┌─────────────────────────┐
   client ──► :8080 ────► │   Nginx API gateway     │  routing · rate limiting · CORS
                          └────────────┬────────────┘
        ┌───────────┬─────────────┬────┴───────┬─────────────┬───────────────┐
        ▼           ▼             ▼            ▼             ▼               ▼
    customer    inventory       order       payment       shipping      notification
     :8001       :8002          :8000        :8003         :8004          :8005
   accounts     catalogue      checkout     simulated     shipments      customer
   + JWT login  + stock        orchestrator  provider                    notifications
```

**Checkout** (synchronous, authenticated HTTP): the order service checks the customer exists, atomically reserves stock in the inventory service, records the order, and asks the payment service to charge `price × quantity`. If the payment cannot be requested, the stock is released and the order is marked `failed`.

**After payment** (asynchronous, Redis pub/sub): the payment service publishes `payment_completed`. Shipping creates a shipment and publishes `shipment_sent`. Notifications and the order service listen to both events.

```
 payment ──payment_completed──► shipping ──shipment_sent──┐
                │                                          │
                ├──► notification  (customer is told)      ├──► notification
                └──► order: pending → paid                 └──► order: paid → shipped
```

| Service | Port | Responsibility |
|---|---|---|
| `customer_service` | 8001 | Accounts, bcrypt password hashing, JWT login |
| `inventory_service` | 8002 | Products and stock, with atomic reserve and release |
| `order_service` | 8000 | Checkout orchestration and order history |
| `payment_service` | 8003 | Simulated payment provider; publishes `payment_completed` |
| `shipping_service` | 8004 | Creates shipments from payment events; publishes `shipment_sent` |
| `notification_service` | 8005 | Turns events into customer notifications |
| `api-gateway` (Nginx) | 8080 | Single public entry point |

## Security model

- **One shared secret.** Every service verifies the same HS256 JWT signing key, read from `SECRET_KEY`. Services refuse to start without it.
- **Roles:** `customer`, `staff`, `admin`, plus an internal `service` role that the order service uses when it calls the other services.
- **Sign-up always creates a `customer`.** Only an admin can promote an account. The first admin is created at startup from `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
- **Customers only see their own data:** their account, their orders and their notifications. They cannot place orders for someone else.
- **Payments and shipments are internal.** They are closed to anonymous callers and to customers.
- **Gateway limits:** 10 requests per second per client on the API, and about 5 login attempts per minute (after a small burst).
- Only the gateway is exposed publicly. Each service port is bound to `127.0.0.1` for debugging, and Redis is not published at all.

| Action | customer | staff | admin |
|---|:-:|:-:|:-:|
| Register, log in | ✓ | ✓ | ✓ |
| Browse products | ✓ | ✓ | ✓ |
| Place an order (customers: only for themselves) | ✓ | ✓ | ✓ |
| Read own orders and notifications | ✓ | all | all |
| Update order status | | ✓ | ✓ |
| Create and edit products | | | ✓ |
| Manage accounts, delete records | | | ✓ |
| Read payments and shipments | | ✓ | ✓ |

## Quick start

Requirements: Docker with Compose.

```bash
git clone https://github.com/Yasser-VL/Ecommerce-Microservices.git
cd Ecommerce-Microservices

cp .env.example .env
# edit .env: set SECRET_KEY and ADMIN_PASSWORD
#   python -c "import secrets; print(secrets.token_urlsafe(48))"

docker compose up --build
```

The gateway is then at `http://localhost:8080`. Each service also serves interactive API docs at `/docs` on its own port, for example `http://localhost:8001/docs`.

### Try it

```bash
API=http://localhost:8080

# 1. The administrator creates a product
ADMIN=$(curl -s $API/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"<ADMIN_PASSWORD>"}' | jq -r .access_token)
curl -s $API/api/products/ -H "Authorization: Bearer $ADMIN" -H 'Content-Type: application/json' \
  -d '{"name":"Keyboard","stock":10,"price":49.9}'

# 2. A customer signs up and logs in
curl -s $API/api/customers/ -H 'Content-Type: application/json' \
  -d '{"name":"Sara","email":"sara@example.com","address":"12 Rue Didouche","password":"a-long-password"}'
TOKEN=$(curl -s $API/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"sara@example.com","password":"a-long-password"}' | jq -r .access_token)

# 3. She orders two keyboards (customer_id and product_id come from the responses above)
curl -s $API/api/orders/ -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"customer_id":2,"product_id":1,"quantity":2}'

# 4. A moment later the order is shipped and she has two notifications
curl -s $API/api/orders/1 -H "Authorization: Bearer $TOKEN"
curl -s $API/api/notifications/ -H "Authorization: Bearer $TOKEN"
```

Use the trailing slash on collection URLs (`/api/products/`) so requests are not redirected.

### Gateway routes

| Route | Service |
|---|---|
| `POST /auth/login` | customer |
| `/api/customers/` | customer |
| `/api/products/` | inventory |
| `/api/orders/` | order |
| `/api/payments/` | payment |
| `/api/shipments/` | shipping |
| `/api/notifications/` | notification |
| `GET /health` | gateway |

## Configuration

| Variable | Used by | Purpose |
|---|---|---|
| `SECRET_KEY` | all services | JWT signing key. Required. |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | customer | Creates the first administrator on startup |
| `REDIS_HOST`, `REDIS_PORT` | order, payment, shipping, notification | Event bus location (default `redis:6379`) |
| `DATABASE_URL` | all services | Overrides the default SQLite file under `data/` |
| `CUSTOMER_SERVICE_URL`, `INVENTORY_SERVICE_URL`, `PAYMENT_SERVICE_URL` | order | Where the order service finds its dependencies |

Each service owns its own SQLite database, stored in a Docker volume. Nothing is committed to the repository.

## Tests

The test suite starts the real stack (all six services plus Redis, and Nginx with the real `nginx.conf`) and drives it over HTTP:

```bash
pip install -r requirements-dev.txt
sudo apt-get install redis-server nginx-light    # or the equivalent for your system
pytest
```

It covers authentication and authorization, the full order journey through payment, shipping and notifications, concurrent orders never overselling stock, stock being returned when payment cannot be requested, gateway routing and CORS, and login rate limiting. The tests run on every push through GitHub Actions, together with a lint check and a build of every Docker image.

## Design notes and known limits

- **Database per service.** SQLite keeps the project easy to run; each service could move to PostgreSQL by setting `DATABASE_URL`.
- **Redis pub/sub is fire and forget.** An event published while a consumer is down is lost. Consumers reconnect automatically, but a durable broker such as Redis Streams or RabbitMQ would be the next step for guaranteed delivery.
- **Payments are simulated.** The payment service approves every payment; no real provider is involved.
- **No TLS at the gateway.** Put it behind a TLS-terminating proxy in production and restrict the CORS origin, which is currently `*`.

## Tech stack

Python 3.12 · FastAPI · SQLAlchemy · Pydantic · PyJWT · bcrypt · httpx · Redis · Nginx · Docker Compose · pytest · Ruff · GitHub Actions
