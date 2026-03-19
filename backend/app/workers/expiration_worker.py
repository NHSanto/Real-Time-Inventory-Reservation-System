"""
Expiration Worker — periodically scans for expired reservations,
restores inventory to both PostgreSQL and Redis, and updates
reservation status.

Runs as a separate Docker service for independent scalability.
"""

import asyncio
import logging
from datetime import datetime, timezone

import redis.asyncio as aioredis
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.models.product import Product
from app.models.reservation import Reservation, ReservationEvent

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("expiration_worker")

engine = create_async_engine(settings.DATABASE_URL, pool_size=5)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def process_expired_reservations(redis_client: aioredis.Redis):
    """Find and process all expired reservations in a single sweep."""
    async with SessionLocal() as db:
        try:
            now = datetime.now(timezone.utc)

            # Fetch expired reservations
            result = await db.execute(
                select(Reservation)
                .where(Reservation.status == "reserved")
                .where(Reservation.expires_at <= now)
                .limit(200)
            )
            expired = list(result.scalars().all())

            if not expired:
                return 0

            count = 0
            for reservation in expired:
                # Atomically update status
                update_result = await db.execute(
                    update(Reservation)
                    .where(Reservation.id == reservation.id)
                    .where(Reservation.status == "reserved")
                    .values(status="expired")
                )

                if update_result.rowcount == 0:
                    continue

                # Restore inventory in PostgreSQL (capped at total_inventory)
                from sqlalchemy import func
                await db.execute(
                    update(Product)
                    .where(Product.id == reservation.product_id)
                    .values(
                        available_inventory=func.least(
                            Product.available_inventory + reservation.quantity,
                            Product.total_inventory,
                        )
                    )
                )

                # Log event
                event = ReservationEvent(
                    reservation_id=reservation.id, event_type="expired"
                )
                db.add(event)

                # Restore Redis counter
                inventory_key = f"inventory:{reservation.product_id}"
                await redis_client.incrby(inventory_key, reservation.quantity)

                count += 1
                logger.info(
                    f"Expired reservation {reservation.id}: "
                    f"restored {reservation.quantity} units to product {reservation.product_id}"
                )

            await db.commit()
            return count

        except Exception as e:
            await db.rollback()
            logger.error(f"Error processing expired reservations: {e}")
            return 0


async def reconcile_inventory(redis_client: aioredis.Redis):
    """Periodically sync Redis counters with PostgreSQL truth."""
    async with SessionLocal() as db:
        try:
            result = await db.execute(select(Product))
            products = result.scalars().all()
            for product in products:
                await redis_client.set(
                    f"inventory:{product.id}", product.available_inventory
                )
            logger.info(f"Reconciled {len(products)} product inventory counters")
        except Exception as e:
            logger.error(f"Reconciliation error: {e}")


async def main():
    logger.info("Starting expiration worker...")

    redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

    # Wait for database
    for attempt in range(30):
        try:
            async with SessionLocal() as db:
                await db.execute(text("SELECT 1"))
            break
        except Exception:
            logger.info(f"Waiting for database... (attempt {attempt + 1})")
            await asyncio.sleep(2)

    logger.info("Expiration worker ready.")

    cycle = 0
    while True:
        count = await process_expired_reservations(redis_client)
        if count:
            logger.info(f"Processed {count} expired reservations")

        cycle += 1
        # Reconcile every 60 cycles (~10 minutes at 10s interval)
        if cycle % 60 == 0:
            await reconcile_inventory(redis_client)

        await asyncio.sleep(10)


if __name__ == "__main__":
    asyncio.run(main())
