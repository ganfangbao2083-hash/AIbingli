"""病历模型"""

from datetime import datetime
from enum import Enum
import uuid as _uuid

from sqlalchemy import String, DateTime, Text, Float, ForeignKey, func, JSON
import uuid as _uuid

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.guid import Guid


class RecordType(str, Enum):
    EMERGENCY_OUTPATIENT = "emergency_outpatient"
    INPATIENT_ADMISSION = "inpatient_admission"
    FIRST_COURSE = "first_course"
    DAILY_PROGRESS = "daily_progress"
    RESCUE = "rescue"
    DISCHARGE_SUMMARY = "discharge_summary"
    CONSULTATION = "consultation"
    TRANSFER = "transfer"


class RecordStatus(str, Enum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    ARCHIVED = "archived"


class MedicalRecord(Base):
    __tablename__ = "medical_records"

    id: Mapped[_uuid.UUID] = mapped_column(Guid(), primary_key=True, default=_uuid.uuid4)
    patient_id: Mapped[_uuid.UUID] = mapped_column(Guid(), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    doctor_id: Mapped[_uuid.UUID] = mapped_column(Guid(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_id: Mapped[_uuid.UUID | None] = mapped_column(Guid(), ForeignKey("medical_records.id", ondelete="CASCADE"))
    record_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    chief_complaint: Mapped[str | None] = mapped_column(Text)
    present_illness: Mapped[str | None] = mapped_column(Text)
    past_history: Mapped[str | None] = mapped_column(Text)
    physical_exam: Mapped[str | None] = mapped_column(Text)
    diagnosis: Mapped[dict | None] = mapped_column(JSON)
    treatment: Mapped[dict | None] = mapped_column(JSON)
    admission_status: Mapped[str | None] = mapped_column(String(50))
    content: Mapped[str | None] = mapped_column(Text)
    ai_generated: Mapped[bool] = mapped_column(default=False)
    ai_confidence: Mapped[float | None] = mapped_column(Float)
    ai_warnings: Mapped[list | None] = mapped_column(JSON)
    record_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    patient: Mapped["Patient"] = relationship(back_populates="medical_records")
    doctor: Mapped["User"] = relationship(back_populates="medical_records")
    examinations: Mapped[list["Examination"]] = relationship(back_populates="medical_record", lazy="dynamic")
    lab_results: Mapped[list["LabResult"]] = relationship(back_populates="medical_record", lazy="dynamic")
    children: Mapped[list["MedicalRecord"]] = relationship(
        "MedicalRecord", foreign_keys=[parent_id], lazy="dynamic"
    )

    def __repr__(self):
        return f"<MedicalRecord {self.record_type} #{self.id}>"
