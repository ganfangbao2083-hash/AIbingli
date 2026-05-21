"""跨数据库 UUID 兼容类型"""
from sqlalchemy.types import TypeDecorator
from sqlalchemy import String
import uuid as _uuid


class Guid(TypeDecorator):
    """
    跨 PostgreSQL / SQLite 的 UUID 主键类型。
    PostgreSQL:   原生 UUID 列（高效、紧凑）
    SQLite:       VARCHAR(36) 存储 "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
    Python 侧始终使用 uuid.UUID 对象。
    """
    impl = String(36)
    cache_ok = True
    _uuid_cls = _uuid.UUID

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            from sqlalchemy.dialects.postgresql import UUID as PG_UUID
            return dialect.type_descriptor(PG_UUID())
        return dialect.type_descriptor(String(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if isinstance(value, self._uuid_cls):
            return str(value)
        return str(self._uuid_cls(value))

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        if isinstance(value, self._uuid_cls):
            return value
        return self._uuid_cls(str(value))