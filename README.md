# E-Commerce Microservices Platform

A containerised e-commerce backend split into six independent FastAPI services behind an Nginx API gateway. Services talk to each other over HTTP and react to payment events through Redis pub/sub.

## Architecture

```
                         ┌────────────────────┐
   client ──► :8080 ───► │  Nginx API gateway │  rate limiting · CORS · routing
                         └─────────┬──────────┘
        ┌───────────┬──────────────┼──────────────┬───────────────┬───────────────┐
        ▼           ▼              ▼              ▼               ▼               ▼
   customer     inventory        order         payment         shipping      notification
   :8001        :8002            :8000         :8003           :8004         :8005
   auth + JWT   products         orchestrates  publishes ──► Redis ──► subscribe  subscribes
                                 the checkout  payment events  pub/sub
```

| Service | Port | Responsibility |
|---|---|---|
| `customer_service` | 8001 | Customer CRUD, password hashing (bcrypt), JWT login |
| `inventory_service` | 8002 | Product catalogue and stock |
| `order_service` | 8000 | Creates orders; validates the customer and stock by calling the other services |
| `payment_service` | 8003 | Payments; publishes a `payment_completed` event to Redis |
| `shipping_service` | 8004 | Shipments, triggered by payment events |
| `notification_service` | 8005 | Notifications, triggered by payment events |
| `api-gateway` (Nginx) | 8080 | Single entry point, 10 req/s rate limit per client, CORS |

## Highlights

- **Database per service** (SQLite via SQLAlchemy), so services share no tables. Each service ships with a small seeded database in its `data/` folder so the demo works immediately.
- **Synchronous calls** for checkout validation and **asynchronous events** (Redis pub/sub) for downstream work.
- **JWT authentication** with role checks (`customer`, `staff`, `admin`) on protected endpoints.
- **Gateway concerns handled at the edge:** routing, rate limiting, CORS and a health endpoint.
- **One command to run everything** with Docker Compose, including a Redis health check.

## Tech stack

Python · FastAPI · SQLAlchemy · Pydantic · PyJWT · bcrypt · httpx · Redis · Nginx · Docker Compose

## Getting started

Requirements: Docker and Docker Compose.

```bash
git clone https://github.com/Yasser-VL/Cose-Tp.git
cd Cose-Tp
docker compose up --build
```

The gateway is then available at `http://localhost:8080`.

| Route | Service |
|---|---|
| `POST /auth/login` | customer |
| `/api/customers` | customer |
| `/api/products` | inventory |
| `/api/orders` | order |
| `/api/payments` | payment |
| `/api/shipments` | shipping |
| `/api/notifications` | notification |
| `GET /health` | gateway |

Each service also serves interactive API docs at `/docs` on its own port (for example `http://localhost:8001/docs`).

## Configuration

Set `SECRET_KEY` in the environment before running anything outside local development. The JWT secret currently has a development fallback in the code and should not be used as is in production.

## Project status

Built as a coursework project to practise service decomposition, inter-service communication and containerisation. Natural next steps: shared JWT secret via environment in every service, automated tests, and a message broker with retries in place of Redis pub/sub.
