import uuid

import redis.asyncio as aioredis
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.product import ProductRepository
from app.schemas.product import ProductCreate, ProductResponse, ProductUpdate


class ProductService:
    def __init__(self, db: AsyncSession, redis_client: aioredis.Redis):
        self.repo = ProductRepository(db)
        self.redis = redis_client

    async def create(self, data: ProductCreate) -> ProductResponse:
        product = await self.repo.create(data.name, float(data.price), data.total_inventory)
        # Initialize Redis inventory counter
        await self.redis.set(f"inventory:{product.id}", product.available_inventory)
        return ProductResponse.model_validate(product)

    async def get_all(self) -> list[ProductResponse]:
        products = await self.repo.get_all()
        return [ProductResponse.model_validate(p) for p in products]

    async def get_by_id(self, product_id: uuid.UUID) -> ProductResponse:
        product = await self.repo.get_by_id(product_id)
        if not product:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        return ProductResponse.model_validate(product)

    async def update(self, product_id: uuid.UUID, data: ProductUpdate) -> ProductResponse:
        update_data = data.model_dump(exclude_unset=True)
        if not update_data:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields to update")

        product = await self.repo.update(product_id, **update_data)
        if not product:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

        # Sync Redis counter
        await self.redis.set(f"inventory:{product.id}", product.available_inventory)
        return ProductResponse.model_validate(product)
