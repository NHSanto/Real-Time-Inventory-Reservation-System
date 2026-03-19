"""
Reservation Worker — consumes reservation requests from RabbitMQ,
processes them against PostgreSQL with atomic updates, and publishes
the result back to Redis for the API to pick up.

Architecture: API -> RabbitMQ Queue -> This Worker -> PostgreSQL
Result feedback: Worker -> Redis LPUSH -> API BLPOP
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone

import aio_pika
import redis.asyncio as aioredis
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.rabbitmq import RESERVATION_QUEUE
from app.models.product import Product
from app.models.reservation import Reservation, ReservationEvent

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("reservation_worker")

engine = create_async_engine(settings.DATABASE_URL, pool_size=10)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def process_reservation(message: aio_pika.IncomingMessage, redis_client: aioredis.Redis):
    async with message.process():
        data = json.loads(message.body)
        request_id = data["request_id"]
        reservation_id = uuid.UUID(data["reservation_id"])
        user_id = uuid.UUID(data["user_id"])
        product_id = uuid.UUID(data["product_id"])
        quantity = data["quantity"]

        result_key = f"reservation:result:{request_id}"
        inventory_key = f"inventory:{product_id}"

        async with SessionLocal() as db:
            try:
                # Atomic DB update — WHERE clause prevents overselling
                result = await db.execute(
                    update(Product)
                    .where(Product.id == product_id)
                    .where(Product.available_inventory >= quantity)
                    .values(available_inventory=Product.available_inventory - quantity)
                )

                if result.rowcount == 0:
                    # DB rejected — restore Redis counter
                    await redis_client.incrby(inventory_key, quantity)
                    await redis_client.lpush(
                        result_key,
                        json.dumps({"status": "error", "message": "Insufficient inventory"}),
                    )
                    return

                expires_at = datetime.now(timezone.utc) + timedelta(
                    minutes=settings.RESERVATION_TTL_MINUTES
                )

                reservation = Reservation(
                    id=reservation_id,
                    user_id=user_id,
                    product_id=product_id,
                    quantity=quantity,
                    status="reserved",
                    expires_at=expires_at,
                )
                db.add(reservation)

                event = ReservationEvent(
                    reservation_id=reservation_id, event_type="created"
                )
                db.add(event)

                await db.commit()

                reservation_data = {
                    "id": str(reservation_id),
                    "user_id": str(user_id),
                    "product_id": str(product_id),
                    "quantity": quantity,
                    "status": "reserved",
                    "expires_at": expires_at.isoformat(),
                    "created_at": reservation.created_at.isoformat(),
                }

                await redis_client.lpush(
                    result_key,
                    json.dumps({"status": "success", "reservation": reservation_data}),
                )
                # Set TTL on result key so it auto-cleans
                await redis_client.expire(result_key, 30)

                logger.info(f"Reservation {reservation_id} created for product {product_id}")

            except Exception as e:
                await db.rollback()
                await redis_client.incrby(inventory_key, quantity)
                await redis_client.lpush(
                    result_key,
                    json.dumps({"status": "error", "message": str(e)}),
                )
                logger.error(f"Reservation processing failed: {e}")


async def main():
    logger.info("Starting reservation worker...")

    redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

    # Retry connection to RabbitMQ
    connection = None
    for attempt in range(30):
        try:
            connection = await aio_pika.connect_robust(settings.RABBITMQ_URL)
            break
        except Exception:
            logger.info(f"Waiting for RabbitMQ... (attempt {attempt + 1})")
            await asyncio.sleep(2)

    if not connection:
        logger.error("Could not connect to RabbitMQ")
        return

    channel = await connection.channel()
    await channel.set_qos(prefetch_count=10)
    queue = await channel.declare_queue(RESERVATION_QUEUE, durable=True)

    logger.info("Reservation worker ready. Consuming messages...")

    async with queue.iterator() as queue_iter:
        async for message in queue_iter:
            await process_reservation(message, redis_client)


if __name__ == "__main__":
    asyncio.run(main())
