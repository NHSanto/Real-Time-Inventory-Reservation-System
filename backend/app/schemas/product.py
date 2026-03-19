import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel


class ProductCreate(BaseModel):
    name: str
    price: Decimal
    total_inventory: int


class ProductUpdate(BaseModel):
    name: str | None = None
    price: Decimal | None = None
    total_inventory: int | None = None


class ProductResponse(BaseModel):
    id: uuid.UUID
    name: str
    price: Decimal
    total_inventory: int
    available_inventory: int
    created_at: datetime

    model_config = {"from_attributes": True}
