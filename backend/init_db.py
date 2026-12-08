import asyncio

# Importing the models package registers every model on Base.metadata.
from backend import models
from backend.core.database import engine


async def init_db():
    print("Initializing database...")
    async with engine.begin() as conn:
        # Create all tables
        await conn.run_sync(models.Base.metadata.create_all)
    print("Database initialization successful!")


if __name__ == "__main__":
    asyncio.run(init_db())
