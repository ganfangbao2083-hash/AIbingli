"""AI 调用日志模型"""

from datetime import datetime
import uuid as _uuid

from sqlalchemy import String, DateTime, Text, Integer, Float, ForeignKey, func, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.guid import Guid


class AILog(Base):
    __tablename__ = "ai_logs"

    id: Mapped[_uuid.UUID] = mapped_column(Guid(), primary_key=True, default=_uuid.uuid4)
    doctor_id: Mapped[_uuid.UUID | None] = mapped_column(Guid(), ForeignKey("users.id", ondelete="SET NULL"), index=True)
    patient_id: Mapped[_uuid.UUID | None] = mapped_column(Guid(), ForeignKey("patients.id", ondelete="SET NULL"), index=True)
    medical_record_id: Mapped[_uuid.UUID | None] = mapped_column(Guid(), ForeignKey("medical_records.id", ondelete="SET NULL"), index=True)
    call_type: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(50), default="deepseek-chat")
    prompt: Mapped[str] = mapped_column(Text)
    response: Mapped[str | None] = mapped_column(Text)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    total_tokens: Mapped[int | None] = mapped_column(Integer)
    cost: Mapped[float | None] = mapped_column(Float)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    doctor: Mapped["User"] = relationship(back_populates="ai_logs")

    def __repr__(self):
        return f"<AILog {self.call_type} tokens={self.total_tokens}>"
