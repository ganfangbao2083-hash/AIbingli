"""用户相关 Pydantic Schema"""

from datetime import datetime


from pydantic import BaseModel, Field, field_validator


def _str(v):
    return str(v) if v is not None else None


class UserRegister(BaseModel):
    """注册请求"""
    phone: str = Field(..., pattern=r"^1[3-9]\d{9}$", description="手机号")
    name: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=6, max_length=50)
    hospital: str | None = Field(None, max_length=200)
    department: str | None = Field(None, max_length=100)
    title: str | None = Field(None, max_length=50)


class UserLogin(BaseModel):
    """登录请求"""
    phone: str = Field(..., pattern=r"^1[3-9]\d{9}$")
    password: str = Field(...)


class UserResponse(BaseModel):
    """用户信息返回"""
    id: str
    phone: str
    name: str
    hospital: str | None
    department: str | None
    title: str | None
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("id", mode="before")
    @classmethod
    def coerce_id(cls, v):
        return _str(v) if v is not None else v


class TokenResponse(BaseModel):
    """登录返回"""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class UserUpdate(BaseModel):
    """更新用户信息"""
    name: str | None = Field(None, min_length=1, max_length=50)
    hospital: str | None = None
    department: str | None = None
    title: str | None = None


class SmsSendRequest(BaseModel):
    """发送短信验证码请求"""
    phone: str = Field(..., pattern=r"^1[3-9]\d{9}$")


class SmsLoginRequest(BaseModel):
    """短信验证码登录"""
    phone: str = Field(..., pattern=r"^1[3-9]\d{9}$")
    code: str = Field(..., min_length=6, max_length=6)
