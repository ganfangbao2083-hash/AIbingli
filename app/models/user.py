"""用户模型"""

from datetime import datetime
import uuid as _uuid

from sqlalchemy import String, Boolean, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.guid import Guid


class User(Base):
    __tablename__ = "users"

    id: Mapped[_uuid.UUID] = mapped_column(Guid(), primary_key=True, default=_uuid.uuid4)
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    hospital: Mapped[str | None] = mapped_column(String(200))
    department: Mapped[str | None] = mapped_column(String(100))
    title: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    patients: Mapped[list["Patient"]] = relationship(back_populates="doctor", lazy="dynamic")
    medical_records: Mapped[list["MedicalRecord"]] = relationship(back_populates="doctor", lazy="dynamic")
    ai_logs: Mapped[list["AILog"]] = relationship(back_populates="doctor", lazy="dynamic")

    def __repr__(self):
        return f"<User {self.name} ({self.phone})>"
