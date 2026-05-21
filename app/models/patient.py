"""患者模型"""

from datetime import date, datetime
import uuid as _uuid

from sqlalchemy import String, Date, DateTime, Text, ForeignKey, func, JSON
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.guid import Guid


class _Tags(TypeDecorator):
    """Array as JSON on SQLite, native ARRAY on PostgreSQL."""
    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            from sqlalchemy.dialects.postgresql import ARRAY
            return dialect.type_descriptor(ARRAY(String))
        return dialect.type_descriptor(JSON())


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[_uuid.UUID] = mapped_column(Guid(), primary_key=True, default=_uuid.uuid4)
    doctor_id: Mapped[_uuid.UUID] = mapped_column(Guid(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    gender: Mapped[str] = mapped_column(String(10), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    id_number: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(20))
    blood_type: Mapped[str | None] = mapped_column(String(5))
    allergies: Mapped[dict | None] = mapped_column(JSON)
    medical_history: Mapped[dict | None] = mapped_column(JSON)
    tags: Mapped[list[str] | None] = mapped_column(_Tags(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    doctor: Mapped["User"] = relationship(back_populates="patients")
    medical_records: Mapped[list["MedicalRecord"]] = relationship(back_populates="patient", lazy="dynamic")
    examinations: Mapped[list["Examination"]] = relationship(back_populates="patient", lazy="dynamic")
    lab_results: Mapped[list["LabResult"]] = relationship(back_populates="patient", lazy="dynamic")

    def __repr__(self):
        return f"<Patient {self.name}>"
