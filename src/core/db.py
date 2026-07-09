from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from src.core.config import settings


class Base(DeclarativeBase):
    pass


def _resolved_database_url() -> str:
    if settings.database_use_pgbouncer and settings.database_url_pgbouncer.strip():
        return settings.database_url_pgbouncer
    if settings.database_url_direct.strip():
        return settings.database_url_direct
    return settings.database_url


# Celery workers use asyncio.run() inside prefork processes, so pooled asyncpg
# connections can get bound to the wrong event loop. NullPool avoids cross-loop reuse.
engine = create_async_engine(
    _resolved_database_url(),
    echo=False,
    future=True,
    poolclass=NullPool,
    pool_pre_ping=settings.database_pool_pre_ping,
)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
