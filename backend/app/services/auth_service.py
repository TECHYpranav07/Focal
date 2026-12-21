from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.security import create_access_token, hash_password, verify_password
from app.models.models import User
from app.schemas.auth import UserRegister

# Keep the cost of a missing account comparable to a wrong password.
_DUMMY_HASH = hash_password("unused login placeholder")


async def register_user(data: UserRegister, db: AsyncSession) -> tuple[User, str]:
    """Register a new user and return (user, access_token)."""
    email = func.lower(func.trim(User.email))
    username = func.lower(func.trim(User.username))
    existing = await db.execute(
        select(User).where((email == data.email) | (username == data.username.lower()))
    )
    account = existing.scalars().first()
    if account is not None:
        if account.email.strip().lower() == data.email:
            raise HTTPException(409, detail="Email already registered")
        raise HTTPException(409, detail="Username already taken")

    user = User(
        email=data.email,
        username=data.username,
        hashed_password=await run_in_threadpool(hash_password, data.password),
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        # Another registration may have won the race after the initial lookup.
        if getattr(exc.orig, "sqlstate", None) != "23505" and "unique" not in str(exc.orig).lower():
            raise
        raise HTTPException(409, detail="Email or username already registered") from None
    await db.refresh(user)
    return user, create_access_token(subject=user.id)


async def authenticate_user(username_or_email: str, password: str, db: AsyncSession) -> tuple[User, str]:
    """Preserve case-sensitive usernames while matching legacy mixed-case emails."""
    identifier = username_or_email.strip().lower()
    matches = func.lower(func.trim(User.username)) == identifier
    if "@" in identifier:
        matches |= func.lower(func.trim(User.email)) == identifier
    result = await db.execute(select(User).where(matches).limit(2))
    accounts = result.scalars().all()
    # Fail closed if legacy identifiers collide.
    user = accounts[0] if len(accounts) == 1 else None
    valid = await run_in_threadpool(
        verify_password, password, user.hashed_password if user else _DUMMY_HASH
    )
    if user is None or not valid:
        raise HTTPException(401, detail="Invalid username/email or password")

    return user, create_access_token(subject=user.id)
