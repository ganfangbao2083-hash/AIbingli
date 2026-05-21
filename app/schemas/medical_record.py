"""病历相关 Pydantic Schema"""

from datetime import datetime


from pydantic import BaseModel, Field, field_validator


# ---- 门急诊病历输入 ----
class EmergencyInput(BaseModel):
    """门急诊病历 AI 生成 - 输入"""
    patient_id: str
    chief_complaint: str = Field(..., min_length=1, description="主诉")
    present_illness: str = Field(..., min_length=1, description="现病史")
    past_history: str = Field(default="", description="既往史")
    physical_exam: str = Field(default="", description="查体所见")
    # 可选的补充信息
    examination_ids: list[str] | None = None  # 已有检查ID
    lab_result_ids: list[str] | None = None   # 已有检验ID


# ---- 住院病历输入 ----
class InpatientInput(BaseModel):
    """住院病历/首次病程 输入"""
    patient_id: str
    chief_complaint: str = Field(..., min_length=1)
    present_illness: str = Field(..., min_length=1)
    past_history: str = Field(default="")
    physical_exam: str = Field(default="")
    from_emergency_id: str | None = None  # 关联的门急诊病历ID


# ---- 每日病程输入 ----
class DailyProgressInput(BaseModel):
    """每日病程记录 输入"""
    patient_id: str
    inpatient_record_id: str  # 关联的入院记录
    condition_change: str = Field(..., description="病情变化")
    new_examination_ids: list[str] | None = None
    new_lab_result_ids: list[str] | None = None
    doctor_note: str = Field(default="", description="医生补充说明")


# ---- 抢救记录输入 ----
class RescueInput(BaseModel):
    """抢救记录 输入"""
    patient_id: str
    inpatient_record_id: str
    rescue_start: datetime
    rescue_end: datetime | None = None
    condition: str = Field(..., description="抢救前病情")
    measures: str = Field(..., description="抢救措施")
    result: str = Field(default="", description="抢救结果")


# ---- 出院小结输入 ----
class DischargeSummaryInput(BaseModel):
    """出院小结 AI 生成 - 输入"""
    patient_id: str
    inpatient_record_id: str  # 关联的入院记录
    condition: str = Field(default="", description="出院时情况")


# ---- AI 诊断分析输入 ----
class DiagnosisInput(BaseModel):
    """独立 AI 诊断分析 - 输入"""
    patient_id: str
    chief_complaint: str = Field(..., min_length=1)
    present_illness: str = Field(..., min_length=1)
    physical_exam: str = Field(default="")
    examination_ids: list[str] | None = None
    lab_result_ids: list[str] | None = None


# ---- 通用病历输出 ----
class DiagnosisItem(BaseModel):
    """诊断项"""
    name: str
    code: str | None = None  # ICD-10 编码
    is_main: bool = False
    confidence: float | None = None  # AI 诊断可信度 0-1


class TreatmentPlan(BaseModel):
    """处置方案"""
    medications: list[str] = []   # 用药
    procedures: list[str] = []    # 操作/检查
    advice: str = ""              # 医嘱建议


class AIWarning(BaseModel):
    """AI 预警"""
    risk: str           # 风险描述
    probability: str    # 可能性: 低/中/高
    timeframe: str      # 时间范围: 24h/72h/1周
    suggestion: str     # 建议措施


class AIAnalysis(BaseModel):
    """AI 分析结果"""
    reasoning: str | None = None          # AI 推理过程
    disease_analysis: str | None = None   # 病情分析
    progression_risk: str | None = None   # 病情进展风险


class RecordResponse(BaseModel):
    """病历返回"""
    id: str
    patient_id: str
    doctor_id: str
    parent_id: str | None
    record_type: str
    status: str

    chief_complaint: str | None
    present_illness: str | None
    past_history: str | None
    physical_exam: str | None
    diagnosis: dict | None  # list[DiagnosisItem] in dict form
    treatment: dict | None
    admission_status: str | None

    content: str | None  # Markdown 正文
    ai_generated: bool
    ai_confidence: float | None
    ai_warnings: list | None

    record_time: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("id", "patient_id", "doctor_id", "parent_id", mode="before")
    @classmethod
    def coerce_uuid(cls, v):
        return str(v) if v is not None else v


class RecordUpdate(BaseModel):
    """病历更新字段"""
    chief_complaint: str | None = None
    present_illness: str | None = None
    past_history: str | None = None
    physical_exam: str | None = None
    diagnosis: dict | None = None
    treatment: dict | None = None
    admission_status: str | None = None
    content: str | None = None
    status: str | None = None


class RecordListResponse(BaseModel):
    """病历列表"""
    items: list[RecordResponse]
    total: int
    page: int
    page_size: int


# ---- 检查检验 ----
class ExaminationCreate(BaseModel):
    patient_id: str
    medical_record_id: str | None = None
    exam_type: str = Field(..., max_length=50)
    exam_part: str | None = None
    findings: str | None = None
    impression: str | None = None
    image_urls: list[str] | None = None
    exam_date: datetime | None = None


class ExaminationResponse(BaseModel):
    id: str
    patient_id: str
    medical_record_id: str | None
    exam_type: str
    exam_part: str | None
    findings: str | None
    impression: str | None
    image_urls: list | None
    exam_date: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("id", "patient_id", "medical_record_id", mode="before")
    @classmethod
    def coerce_uuid(cls, v):
        return str(v) if v is not None else v


class LabResultCreate(BaseModel):
    patient_id: str
    medical_record_id: str | None = None
    test_name: str = Field(..., max_length=100)
    result_value: str = Field(..., max_length=50)
    unit: str | None = None
    reference_range: str | None = None
    test_date: datetime | None = None


class LabResultResponse(BaseModel):
    id: str
    patient_id: str
    medical_record_id: str | None
    test_name: str
    result_value: str
    unit: str | None
    reference_range: str | None
    is_abnormal: bool
    abnormal_flag: str | None
    test_date: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("id", "patient_id", "medical_record_id", mode="before")
    @classmethod
    def coerce_uuid(cls, v):
        return str(v) if v is not None else v


# ---- AI 调用日志 ----
class AILogResponse(BaseModel):
    """AI 调用日志条目"""
    id: str
    doctor_id: str | None
    patient_id: str | None
    medical_record_id: str | None
    call_type: str
    model: str
    prompt: str
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    cost: float | None
    duration_ms: int | None
    success: bool
    error_message: str | None
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("id", "doctor_id", "patient_id", "medical_record_id", mode="before")
    @classmethod
    def coerce_uuid(cls, v):
        return str(v) if v is not None else v


class AILogListResponse(BaseModel):
    """AI 调用日志列表"""
    items: list[AILogResponse]
    total: int
    page: int
    page_size: int
