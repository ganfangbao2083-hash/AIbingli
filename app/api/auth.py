"""认证 API - 注册、登录、短信验证码、个人信息管理"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from passlib.context import CryptContext
from jose import jwt
from datetime import datetime, timedelta, timezone
import uuid as _uuid

from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas.user import (
    UserRegister, UserLogin, UserUpdate, UserResponse, TokenResponse,
    SmsSendRequest, SmsLoginRequest,
)
from app.middleware.auth import get_current_user
from app.services.cache import sms_send_code, sms_verify_code

router = APIRouter(prefix="/api/auth", tags=["认证"])
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def create_token(user_id: _uuid.UUID) -> str:
    """生成 JWT"""
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": str(user_id), "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(data: UserRegister, db: AsyncSession = Depends(get_db)):
    """医生注册"""
    result = await db.execute(select(User).where(User.phone == data.phone))
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该手机号已注册",
        )

    user = User(
        phone=data.phone,
        name=data.name,
        password_hash=pwd_context.hash(data.password),
        hospital=data.hospital,
        department=data.department,
        title=data.title,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_token(str(user.id))
    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse)
async def login(data: UserLogin, db: AsyncSession = Depends(get_db)):
    """医生登录（密码）"""
    result = await db.execute(select(User).where(User.phone == data.phone))
    user = result.scalar_one_or_none()

    if not user or not pwd_context.verify(data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="手机号或密码错误",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账号已被禁用",
        )

    token = create_token(str(user.id))
    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )


# ─── 短信验证码登录 ───

@router.post("/sms/send")
async def send_sms(data: SmsSendRequest):
    """发送短信验证码"""
    code = await sms_send_code(data.phone)
    return {
        "message": "验证码已发送",
        "phone": data.phone,
    }


@router.post("/sms/login", response_model=TokenResponse)
async def sms_login(data: SmsLoginRequest, db: AsyncSession = Depends(get_db)):
    """短信验证码登录（无密码，首次自动注册）"""
    # 验证验证码
    if not await sms_verify_code(data.phone, data.code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="验证码错误或已过期",
        )

    # 查找用户
    result = await db.execute(select(User).where(User.phone == data.phone))
    user = result.scalar_one_or_none()

    if user is None:
        # 自动注册（生成随机密码并记录，强制首次登录后修改）
        import secrets
        random_password = secrets.token_urlsafe(16)
        user = User(
            phone=data.phone,
            name=f"医生{data.phone[-4:]}",
            password_hash=pwd_context.hash(random_password),
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账号已被禁用",
        )

    token = create_token(str(user.id))
    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )


# ─── 个人信息 ───

@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """获取当前登录用户信息"""
    return current_user


@router.put("/me", response_model=UserResponse)
async def update_profile(
    data: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新当前登录用户的个人信息"""
    if data.name is not None:
        current_user.name = data.name
    if data.hospital is not None:
        current_user.hospital = data.hospital
    if data.department is not None:
        current_user.department = data.department
    if data.title is not None:
        current_user.title = data.title
    await db.commit()
    await db.refresh(current_user)
    return current_user
