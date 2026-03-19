import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.reservation import Reservation, ReservationEvent


class ReservationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, reservation_id: uuid.UUID) -> Reservation | None:
        result = await self.db.execute(
            select(Reservation).where(Reservation.id == reservation_id)
        )
        return result.scalar_one_or_none()

    async def get_by_user(self, user_id: uuid.UUID) -> list[Reservation]:
        result = await self.db.execute(
            select(Reservation)
            .where(Reservation.user_id == user_id)
            .order_by(Reservation.created_at.desc())
        )
        return list(result.scalars().all())

    async def create(
        self,
        reservation_id: uuid.UUID,
        user_id: uuid.UUID,
        product_id: uuid.UUID,
        quantity: int,
        expires_at: datetime,
    ) -> Reservation:
        reservation = Reservation(
            id=reservation_id,
            user_id=user_id,
            product_id=product_id,
            quantity=quantity,
            status="reserved",
            expires_at=expires_at,
        )
        self.db.add(reservation)
        await self.db.flush()

        event = ReservationEvent(
            reservation_id=reservation.id, event_type="created"
        )
        self.db.add(event)
        await self.db.flush()
        return reservation

    async def mark_completed(self, reservation_id: uuid.UUID) -> bool:
        result = await self.db.execute(
            update(Reservation)
            .where(Reservation.id == reservation_id)
            .where(Reservation.status == "reserved")
            .values(status="completed")
        )
        if result.rowcount > 0:
            event = ReservationEvent(
                reservation_id=reservation_id, event_type="completed"
            )
            self.db.add(event)
            await self.db.flush()
            return True
        return False

    async def get_expired_reservations(self, limit: int = 100) -> list[Reservation]:
        now = datetime.now(timezone.utc)
        result = await self.db.execute(
            select(Reservation)
            .where(Reservation.status == "reserved")
            .where(Reservation.expires_at <= now)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def mark_expired(self, reservation_id: uuid.UUID) -> bool:
        result = await self.db.execute(
            update(Reservation)
            .where(Reservation.id == reservation_id)
            .where(Reservation.status == "reserved")
            .values(status="expired")
        )
        if result.rowcount > 0:
            event = ReservationEvent(
                reservation_id=reservation_id, event_type="expired"
            )
            self.db.add(event)
            await self.db.flush()
            return True
        return False
