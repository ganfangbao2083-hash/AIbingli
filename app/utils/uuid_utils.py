"""UUID 兼容工具"""
import uuid as _uuid

def str_to_uuid(value: str | _uuid.UUID | None) -> _uuid.UUID | None:
    """将字符串或 UUID 转换为 UUID 对象，兼容 PostgreSQL (Uuid) 和 SQLite (str)"""
    if value is None:
        return None
    if isinstance(value, _uuid.UUID):
        return value
    return _uuid.UUID(str(value))