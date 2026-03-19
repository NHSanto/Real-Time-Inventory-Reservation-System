from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.products import router as products_router
from app.api.reservations import router as reservations_router
from app.core.rabbitmq import close_rabbitmq, get_rabbitmq_channel
from app.core.redis import close_redis, get_redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: connect to Redis and RabbitMQ
    await get_redis()
    try:
        await get_rabbitmq_channel()
    except Exception:
        pass  # Workers may start before RabbitMQ is ready
    yield
    # Shutdown
    await close_redis()
    await close_rabbitmq()


app = FastAPI(
    title="Inventory Reservation System",
    description="High-traffic inventory reservation platform with concurrency control",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(products_router)
app.include_router(reservations_router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
