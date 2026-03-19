"""Seed script — creates an admin user and sample products."""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.security import hash_password
from app.models.product import Product
from app.models.user import User


async def seed():
    engine = create_async_engine(settings.DATABASE_URL)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with SessionLocal() as db:
        # Create admin user if not exists
        result = await db.execute(select(User).where(User.username == "admin"))
        if not result.scalar_one_or_none():
            admin = User(
                email="admin@example.com",
                username="admin",
                hashed_password=hash_password("admin123"),
                is_admin=True,
            )
            db.add(admin)
            print("Created admin user (admin / admin123)")

        # Create sample products if none exist
        result = await db.execute(select(Product).limit(1))
        if not result.scalar_one_or_none():
            products = [
                Product(name="iPhone 16 Pro", price=999.99, total_inventory=50, available_inventory=50),
                Product(name="MacBook Air M3", price=1099.00, total_inventory=30, available_inventory=30),
                Product(name="AirPods Pro 2", price=249.99, total_inventory=100, available_inventory=100),
                Product(name="iPad Mini", price=499.00, total_inventory=40, available_inventory=40),
                Product(name="Apple Watch Ultra 2", price=799.00, total_inventory=25, available_inventory=25),
            ]
            db.add_all(products)
            print("Created 5 sample products")

        await db.commit()

    await engine.dispose()
    print("Seed complete.")


if __name__ == "__main__":
    asyncio.run(seed())
