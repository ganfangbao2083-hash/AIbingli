"""患者相关 Pydantic Schema"""

from datetime import date, datetime


from pydantic import BaseModel, Field, field_validator


class PatientCreate(BaseModel):
    """创建患者"""
    name: str = Field(..., min_length=1, max_length=50)
    gender: str = Field(..., pattern="^(男|女)$")
    date_of_birth: date | None = None
    id_number: str | None = Field(None, max_length=100)
    phone: str | None = Field(None, max_length=20)
    blood_type: str | None = Field(None, max_length=5)
    allergies: dict | None = None  # {"青霉素": "皮疹"}
    medical_history: dict | None = None  # {"高血压": "5年"}
    tags: list[str] | None = None


class PatientUpdate(BaseModel):
    """更新患者"""
    name: str | None = Field(None, min_length=1, max_length=50)
    gender: str | None = Field(None, pattern="^(男|女)$")
    date_of_birth: date | None = None
    id_number: str | None = None
    phone: str | None = None
    blood_type: str | None = None
    allergies: dict | None = None
    medical_history: dict | None = None
    tags: list[str] | None = None


class PatientResponse(BaseModel):
    """患者信息返回"""
    id: str
    doctor_id: str
    name: str
    gender: str
    date_of_birth: date | None
    age: int | None = None  # 计算字段
    id_number: str | None = None
    phone: str | None = None
    blood_type: str | None = None
    allergies: dict | None = None
    medical_history: dict | None = None
    tags: list | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("id", "doctor_id", mode="before")
    @classmethod
    def coerce_uuid(cls, v):
        return str(v) if v is not None else v


class PatientListResponse(BaseModel):
    """患者列表"""
    items: list[PatientResponse]
    total: int
    page: int
    page_size: int
