import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product import Product


class ProductRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, product_id: uuid.UUID) -> Product | None:
        result = await self.db.execute(select(Product).where(Product.id == product_id))
        return result.scalar_one_or_none()

    async def get_all(self) -> list[Product]:
        result = await self.db.execute(select(Product).order_by(Product.created_at.desc()))
        return list(result.scalars().all())

    async def create(self, name: str, price: float, total_inventory: int) -> Product:
        product = Product(
            name=name, price=price,
            total_inventory=total_inventory,
            available_inventory=total_inventory,
        )
        self.db.add(product)
        await self.db.commit()
        await self.db.refresh(product)
        return product

    async def update(self, product_id: uuid.UUID, **kwargs) -> Product | None:
        product = await self.get_by_id(product_id)
        if not product:
            return None

        # Handle total_inventory change: adjust available proportionally
        if "total_inventory" in kwargs and kwargs["total_inventory"] is not None:
            old_total = product.total_inventory
            new_total = kwargs["total_inventory"]
            diff = new_total - old_total
            product.available_inventory = max(0, product.available_inventory + diff)
            product.total_inventory = new_total

        # Apply other fields
        for key, value in kwargs.items():
            if value is not None and key not in ("total_inventory",):
                setattr(product, key, value)

        await self.db.commit()
        await self.db.refresh(product)
        return product

    async def atomic_decrement_inventory(self, product_id: uuid.UUID, quantity: int) -> bool:
        """Atomic UPDATE with WHERE check - prevents overselling at DB level."""
        result = await self.db.execute(
            update(Product)
            .where(Product.id == product_id)
            .where(Product.available_inventory >= quantity)
            .values(available_inventory=Product.available_inventory - quantity)
        )
        await self.db.flush()
        return result.rowcount > 0

    async def atomic_increment_inventory(self, product_id: uuid.UUID, quantity: int):
        """Restore inventory when reservation expires or fails."""
        await self.db.execute(
            update(Product)
            .where(Product.id == product_id)
            .values(available_inventory=Product.available_inventory + quantity)
        )
        await self.db.flush()

    async def decrement_total_inventory(self, product_id: uuid.UUID, quantity: int) -> bool:
        """Permanently reduce total inventory on checkout."""
        result = await self.db.execute(
            update(Product)
            .where(Product.id == product_id)
            .where(Product.total_inventory >= quantity)
            .values(total_inventory=Product.total_inventory - quantity)
        )
        await self.db.flush()
        return result.rowcount > 0
