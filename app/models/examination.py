"""检查/检验模型"""

from datetime import datetime
import uuid as _uuid

from sqlalchemy import String, DateTime, Text, Float, ForeignKey, func, JSON, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.guid import Guid


class Examination(Base):
    __tablename__ = "examinations"

    id: Mapped[_uuid.UUID] = mapped_column(Guid(), primary_key=True, default=_uuid.uuid4)
    patient_id: Mapped[_uuid.UUID] = mapped_column(Guid(), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    medical_record_id: Mapped[_uuid.UUID | None] = mapped_column(Guid(), ForeignKey("medical_records.id", ondelete="SET NULL"), index=True)
    exam_type: Mapped[str] = mapped_column(String(50), nullable=False)
    exam_part: Mapped[str | None] = mapped_column(String(100))
    findings: Mapped[str | None] = mapped_column(Text)
    impression: Mapped[str | None] = mapped_column(Text)
    image_urls: Mapped[list | None] = mapped_column(JSON)
    exam_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    patient: Mapped["Patient"] = relationship(back_populates="examinations")
    medical_record: Mapped["MedicalRecord"] = relationship(back_populates="examinations")

    def __repr__(self):
        return f"<Examination {self.exam_type}-{self.exam_part}>"


class LabResult(Base):
    __tablename__ = "lab_results"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(_uuid.uuid4())
    )
    patient_id: Mapped[_uuid.UUID] = mapped_column(
        Guid(), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    medical_record_id: Mapped[_uuid.UUID | None] = mapped_column(
        Guid(), ForeignKey("medical_records.id", ondelete="SET NULL"), index=True
    )
    test_name: Mapped[str] = mapped_column(String(100), nullable=False)
    result_value: Mapped[str] = mapped_column(String(50), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(20))
    reference_range: Mapped[str | None] = mapped_column(String(100))
    is_abnormal: Mapped[bool] = mapped_column(Boolean, default=False)
    abnormal_flag: Mapped[str | None] = mapped_column(String(5))
    test_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    patient: Mapped["Patient"] = relationship(back_populates="lab_results")
    medical_record: Mapped["MedicalRecord"] = relationship(back_populates="lab_results")

    def __repr__(self):
        return f"<LabResult {self.test_name}: {self.result_value}{self.unit}>"
