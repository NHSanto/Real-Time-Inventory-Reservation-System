import uuid
from datetime import datetime

from pydantic import BaseModel


class ReservationCreate(BaseModel):
    product_id: uuid.UUID
    quantity: int


class ReservationResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    product_id: uuid.UUID
    quantity: int
    status: str
    expires_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}


class CheckoutResponse(BaseModel):
    reservation_id: uuid.UUID
    status: str
    message: str
