"""数据库兼容工具"""
import uuid as _uuid
from typing import TypeVar
from sqlalchemy.ext.asyncio import AsyncSession

ModelT = TypeVar("ModelT")


def db_str_to_uuid(value: str) -> _uuid.UUID:
    """将字符串转换为 UUID，清理引号和空白"""
    if isinstance(value, _uuid.UUID):
        return value
    cleaned = value.strip().replace("'", "").replace('"', "")
    return _uuid.UUID(str(cleaned))


async def db_get(db: AsyncSession, model: type[ModelT], ident: str | _uuid.UUID) -> ModelT | None:
    """兼容 PostgreSQL (Uuid) 和 SQLite (str) 的 db.get() 替代"""
    from sqlalchemy import select
    if isinstance(ident, str):
        cleaned = ident.strip().replace("'", "").replace('"', "")
        try:
            ident = _uuid.UUID(cleaned)
        except ValueError:
            return None
    result = await db.execute(select(model).where(model.id == ident))
    return result.scalar_one_or_none()