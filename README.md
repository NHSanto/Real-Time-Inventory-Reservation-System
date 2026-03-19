# Real-Time Inventory Reservation System

A high-traffic inventory reservation platform built for flash sales, guaranteeing correct inventory counts and fast responses under heavy concurrent load.

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Next.js 14 (App Router, TypeScript, Tailwind CSS) |
| Backend | FastAPI (Python 3.12, async) |
| Database | PostgreSQL 16 |
| Cache / Locks | Redis 7 |
| Message Queue | RabbitMQ 3 |
| Containerization | Docker Compose |

## System Architecture

```
┌─────────────┐     ┌──────────────────────────────────────────────┐
│   Next.js    │────>│              FastAPI (API)                   │
│   Frontend   │     │                                              │
│   :3000      │     │  1. Rate Limiter (Redis sliding window)     │
└─────────────┘     │  2. Redis DECRBY (atomic inventory check)   │
                     │  3. Publish to RabbitMQ                      │
                     │  4. Wait for result (Redis BLPOP)            │
                     └──────────┬────────────────────┬──────────────┘
                                │                    │
                     ┌──────────▼──────────┐  ┌──────▼──────┐
                     │     RabbitMQ        │  │   Redis     │
                     │  (reservation queue)│  │  (counters, │
                     │                     │  │   locks,    │
                     └──────────┬──────────┘  │   results)  │
                                │             └──────┬──────┘
                     ┌──────────▼──────────┐         │
                     │  Reservation Worker │─────────┘
                     │  (RabbitMQ consumer) │
                     │                     │
                     │  - Atomic SQL UPDATE │
                     │  - INSERT reservation│
                     │  - Push result Redis │
                     └──────────┬──────────┘
                                │
                     ┌──────────▼──────────┐
                     │    PostgreSQL       │
                     │  (source of truth)  │
                     │                     │
                     │  - Atomic updates   │
                     │  - CHECK constraints│
                     │  - Indexed queries  │
                     └─────────────────────┘

                     ┌─────────────────────┐
                     │  Expiration Worker  │  (runs every 10s)
                     │                     │
                     │  - Finds expired    │
                     │    reservations     │
                     │  - Restores stock   │
                     │  - Syncs Redis      │
                     └─────────────────────┘
```

### Request Flow (Reservation)

```
User clicks "Reserve" →
  1. API: Rate limit check (Redis INCR + EXPIRE)
  2. API: Redis DECRBY inventory counter (fast path reject if < 0)
  3. API: Publish reservation request to RabbitMQ
  4. API: BLPOP on Redis result key (5s timeout)
  5. Worker: Consume from RabbitMQ
  6. Worker: Atomic UPDATE products SET available_inventory = available_inventory - qty
            WHERE available_inventory >= qty
  7. Worker: INSERT INTO reservations
  8. Worker: LPUSH result to Redis
  9. API: Return reservation to user
```

## Race Condition Handling Strategy

The system uses a **multi-layered defense** against race conditions:

### Layer 1 — Redis Atomic Counter (Fast Path)
```
DECRBY inventory:{product_id} {quantity}
```
Redis operations are single-threaded and atomic. If the counter goes below zero, the request is immediately rejected and the counter is restored. This handles the majority of contention at Redis speed (~100k ops/sec) without touching the database.

### Layer 2 — RabbitMQ Serialization
Reservation requests flow through a RabbitMQ queue. The worker processes messages with `prefetch_count=10`, providing natural serialization and backpressure. Under extreme load, the queue absorbs the spike.

### Layer 3 — PostgreSQL Atomic UPDATE with WHERE Clause
```sql
UPDATE products
SET available_inventory = available_inventory - :qty
WHERE id = :product_id
  AND available_inventory >= :qty
```
This is the **source of truth**. The `WHERE available_inventory >= :qty` clause makes the update fail atomically if insufficient stock exists. Combined with `CHECK` constraints (`available_inventory >= 0`, `available_inventory <= total_inventory`), overselling is mathematically impossible.

### Layer 4 — Database CHECK Constraints
```sql
CHECK (available_inventory >= 0)
CHECK (total_inventory >= 0)
CHECK (available_inventory <= total_inventory)
```
Even if all other layers fail, the database constraints prevent invalid states.

### Consistency Recovery
- An **expiration worker** runs every 10 seconds to find expired reservations, restore inventory, and sync Redis counters.
- A **reconciliation cycle** runs every ~10 minutes to sync all Redis counters with PostgreSQL values, correcting any drift.

## High Traffic Handling Strategy

| Strategy | Implementation |
|----------|---------------|
| **Rate Limiting** | Redis sliding window: 10 requests/second/user |
| **Fast Path Rejection** | Redis atomic counter rejects impossible requests in <1ms |
| **Queue-Based Processing** | RabbitMQ absorbs traffic spikes, workers process at sustainable rate |
| **Worker Scalability** | `docker compose up --scale worker=N` to add more workers |
| **Backpressure** | RabbitMQ queue depth naturally limits throughput; API returns 504 on timeout |
| **Connection Pooling** | SQLAlchemy async pool (20 connections), Redis pool (200 connections) |
| **Optimized Queries** | Composite indexes on `(status, expires_at)` for expiration worker |

## Database Schema

### Tables

| Table | Purpose |
|-------|---------|
| `users` | User accounts with bcrypt-hashed passwords |
| `products` | Products with inventory counts and CHECK constraints |
| `reservations` | Reservation records with status lifecycle |
| `reservation_events` | Audit trail for all reservation state changes |

### Key Indexes

- `ix_users_email`, `ix_users_username` — fast auth lookups
- `ix_reservations_user_id` — user's reservation list
- `ix_reservations_status_expires_at` — composite index for expiration worker

### Constraints

- Foreign keys: `reservations.user_id → users.id`, `reservations.product_id → products.id`
- CHECK: `available_inventory >= 0`, `total_inventory >= 0`, `available_inventory <= total_inventory`

## Setup Instructions

### Prerequisites

- Docker and Docker Compose installed

### Quick Start

```bash
# Clone the repository
git clone <repo-url>
cd <repo-name>

# Start all services
docker compose up --build

# The system will:
#   1. Start PostgreSQL, Redis, RabbitMQ
#   2. Run database migrations
#   3. Seed an admin user and sample products
#   4. Start the API server, workers, and frontend
```

### Access Points

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3000 |
| API | http://localhost:8000 |
| API Docs (Swagger) | http://localhost:8000/docs |
| RabbitMQ Management | http://localhost:15672 (guest/guest) |

### Default Credentials

| User | Username | Password | Role |
|------|----------|----------|------|
| Admin | admin | admin123 | Admin (can manage products) |

Register new users through the UI or API.

### Scaling Workers

```bash
# Scale reservation workers to handle more traffic
docker compose up --scale worker=4
```

### API Endpoints

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/api/auth/register` | No | Register a new user |
| POST | `/api/auth/login` | No | Login and get JWT |
| GET | `/api/products` | Yes | List all products |
| GET | `/api/products/{id}` | Yes | Get product details |
| POST | `/api/products` | Admin | Create a product |
| PUT | `/api/products/{id}` | Admin | Update a product |
| POST | `/api/reservations` | Yes | Reserve inventory |
| GET | `/api/reservations` | Yes | Get user's reservations |
| POST | `/api/checkout/{id}` | Yes | Complete checkout |
| GET | `/api/health` | No | Health check |

## Project Structure

```
.
├── docker-compose.yml
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── entrypoint.sh
│   ├── alembic.ini
│   ├── alembic/
│   │   └── versions/
│   │       └── 001_initial_schema.py
│   └── app/
│       ├── main.py              # FastAPI application
│       ├── seed.py              # Database seeder
│       ├── core/
│       │   ├── config.py        # Settings (env-driven)
│       │   ├── database.py      # Async SQLAlchemy engine
│       │   ├── security.py      # JWT + bcrypt
│       │   ├── redis.py         # Redis connection pool
│       │   └── rabbitmq.py      # RabbitMQ connection
│       ├── models/              # SQLAlchemy ORM models
│       ├── schemas/             # Pydantic request/response schemas
│       ├── repositories/        # Data access layer
│       ├── services/            # Business logic layer
│       ├── api/                 # FastAPI route handlers
│       │   ├── deps.py          # Dependency injection
│       │   ├── auth.py
│       │   ├── products.py
│       │   └── reservations.py
│       └── workers/
│           ├── reservation_worker.py   # RabbitMQ consumer
│           └── expiration_worker.py    # Background scheduler
└── frontend/
    ├── Dockerfile
    ├── package.json
    └── src/
        ├── app/
        │   ├── login/page.tsx
        │   ├── register/page.tsx
        │   ├── products/page.tsx
        │   ├── products/[id]/page.tsx
        │   └── reservations/page.tsx
        └── lib/
            └── api.ts           # Typed API client
```
