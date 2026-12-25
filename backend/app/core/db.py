from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings

engine = create_async_engine(get_settings().database_url, pool_pre_ping=True,
                             pool_size=15, max_overflow=5)  # opening a connection is slower than most queries
Session = async_sessionmaker(engine, expire_on_commit=False)


async def get_db():
    async with Session() as session:
        yield session


__all__ = ["AsyncSession", "Session", "engine", "get_db"]
