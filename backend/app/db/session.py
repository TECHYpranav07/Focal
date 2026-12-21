from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

options = {}
if settings.DATABASE_URL.startswith("sqlite"):
    options = {"connect_args": {"check_same_thread": False}}
elif settings.DATABASE_URL.startswith("postgresql+asyncpg://"):
    options = dict(
        pool_size=10, max_overflow=10, pool_timeout=30, pool_recycle=900,
        pool_use_lifo=True, pool_pre_ping=True,
        connect_args={"timeout": 10, "command_timeout": 30},
    )

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    **options,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncSession:  # type: ignore[misc]
    """Dependency that yields an async database session."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
