from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.db.orm_models import UserORM
from app.db.session import get_db_session
from app.services.auth import password_hasher, create_access_token
from app.services.auth_schemas import (
    RegisterRequest, LoginRequest, UserPublic, TokenResponse
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserPublic, status_code=201)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db_session)):
    hashed = await run_in_threadpool(password_hasher.hash, payload.password)
    user = UserORM(id=str(uuid4()), username=payload.username, password_hash=hashed)
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Username already registered") from exc
    return UserPublic(id=user.id, username=user.username)


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db_session)):
    user = await db.scalar(select(UserORM).where(UserORM.username == payload.username))
    valid = False
    if user is not None:
        valid = await run_in_threadpool(
            password_hasher.verify, payload.password, user.password_hash
        )
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenResponse(access_token=create_access_token(user.id))
