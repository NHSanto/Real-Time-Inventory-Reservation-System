import uuid

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_redis_client
from app.core.database import get_db
from app.models.user import User
from app.schemas.reservation import CheckoutResponse, ReservationCreate, ReservationResponse
from app.services.reservation import ReservationService

router = APIRouter(prefix="/api", tags=["reservations"])


@router.post("/reservations", response_model=ReservationResponse, status_code=201)
async def create_reservation(
    data: ReservationCreate,
    db: AsyncSession = Depends(get_db),
    redis_client: aioredis.Redis = Depends(get_redis_client),
    user: User = Depends(get_current_user),
):
    service = ReservationService(db, redis_client)
    return await service.create_reservation(user.id, data.product_id, data.quantity)


@router.get("/reservations", response_model=list[ReservationResponse])
async def get_my_reservations(
    db: AsyncSession = Depends(get_db),
    redis_client: aioredis.Redis = Depends(get_redis_client),
    user: User = Depends(get_current_user),
):
    service = ReservationService(db, redis_client)
    return await service.get_user_reservations(user.id)


@router.post("/checkout/{reservation_id}", response_model=CheckoutResponse)
async def checkout(
    reservation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    redis_client: aioredis.Redis = Depends(get_redis_client),
    user: User = Depends(get_current_user),
):
    service = ReservationService(db, redis_client)
    return await service.checkout(user.id, reservation_id)
