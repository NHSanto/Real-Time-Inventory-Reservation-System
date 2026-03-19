import json
import uuid
from datetime import datetime, timedelta, timezone

import redis.asyncio as aioredis
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rabbitmq import RESERVATION_QUEUE, publish_message
from app.repositories.product import ProductRepository
from app.repositories.reservation import ReservationRepository
from app.schemas.reservation import CheckoutResponse, ReservationResponse


class ReservationService:
    def __init__(self, db: AsyncSession, redis_client: aioredis.Redis):
        self.db = db
        self.product_repo = ProductRepository(db)
        self.reservation_repo = ReservationRepository(db)
        self.redis = redis_client

    async def create_reservation(
        self, user_id: uuid.UUID, product_id: uuid.UUID, quantity: int
    ) -> ReservationResponse:
        if quantity <= 0:
            raise HTTPException(status_code=400, detail="Quantity must be positive")

        # --- Layer 1: Rate Limiting (Redis sliding window) ---
        rate_key = f"rate_limit:{user_id}"
        current = await self.redis.incr(rate_key)
        await self.redis.expire(rate_key, settings.RATE_LIMIT_WINDOW_SECONDS)
        if current > settings.RATE_LIMIT_REQUESTS:
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again shortly.")

        # --- Layer 2: Redis Atomic Inventory Check (fast path) ---
        inventory_key = f"inventory:{product_id}"
        # Check if product exists in Redis; if not, load from DB
        exists = await self.redis.exists(inventory_key)
        if not exists:
            product = await self.product_repo.get_by_id(product_id)
            if not product:
                raise HTTPException(status_code=404, detail="Product not found")
            await self.redis.set(inventory_key, product.available_inventory)

        remaining = await self.redis.decrby(inventory_key, quantity)
        if remaining < 0:
            # Restore Redis counter and reject
            await self.redis.incrby(inventory_key, quantity)
            raise HTTPException(status_code=409, detail="Insufficient inventory")

        # --- Layer 3: Publish to RabbitMQ for worker processing ---
        reservation_id = uuid.uuid4()
        request_id = str(uuid.uuid4())
        message = {
            "request_id": request_id,
            "reservation_id": str(reservation_id),
            "user_id": str(user_id),
            "product_id": str(product_id),
            "quantity": quantity,
        }

        try:
            await publish_message(RESERVATION_QUEUE, json.dumps(message).encode())
        except Exception:
            # RabbitMQ down - restore Redis counter
            await self.redis.incrby(inventory_key, quantity)
            raise HTTPException(status_code=503, detail="Service temporarily unavailable")

        # --- Layer 4: Wait for worker result via Redis ---
        result_key = f"reservation:result:{request_id}"
        result = await self.redis.blpop(result_key, timeout=5)

        if not result:
            # Worker timeout — do NOT restore Redis counter here because the worker
            # may still process the message and commit to PostgreSQL. The expiration
            # worker and reconciliation cycle will correct any drift.
            raise HTTPException(status_code=504, detail="Reservation processing timed out")

        result_data = json.loads(result[1])
        if result_data.get("status") == "error":
            raise HTTPException(status_code=409, detail=result_data.get("message", "Reservation failed"))

        return ReservationResponse(**result_data["reservation"])

    async def get_user_reservations(self, user_id: uuid.UUID) -> list[ReservationResponse]:
        reservations = await self.reservation_repo.get_by_user(user_id)
        return [ReservationResponse.model_validate(r) for r in reservations]

    async def checkout(self, user_id: uuid.UUID, reservation_id: uuid.UUID) -> CheckoutResponse:
        reservation = await self.reservation_repo.get_by_id(reservation_id)
        if not reservation:
            raise HTTPException(status_code=404, detail="Reservation not found")
        if reservation.user_id != user_id:
            raise HTTPException(status_code=403, detail="Not your reservation")
        if reservation.status != "reserved":
            raise HTTPException(
                status_code=400,
                detail=f"Reservation is already {reservation.status}",
            )
        if reservation.expires_at < datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="Reservation has expired")

        # Mark completed and reduce total inventory
        success = await self.reservation_repo.mark_completed(reservation_id)
        if not success:
            raise HTTPException(status_code=409, detail="Reservation could not be completed")

        await self.product_repo.decrement_total_inventory(reservation.product_id, reservation.quantity)
        await self.db.commit()

        return CheckoutResponse(
            reservation_id=reservation_id,
            status="completed",
            message="Checkout successful",
        )
