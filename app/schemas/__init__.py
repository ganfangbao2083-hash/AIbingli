"""Schema 包 - 统一导出"""

from app.schemas.user import (
    UserRegister, UserLogin, UserResponse, TokenResponse, UserUpdate,
)
from app.schemas.patient import (
    PatientCreate, PatientUpdate, PatientResponse, PatientListResponse,
)
from app.schemas.medical_record import (
    EmergencyInput, InpatientInput, DailyProgressInput, RescueInput,
    DischargeSummaryInput, DiagnosisInput,
    DiagnosisItem, TreatmentPlan, AIWarning, AIAnalysis,
    RecordResponse, RecordUpdate, RecordListResponse,
    ExaminationCreate, ExaminationResponse,
    LabResultCreate, LabResultResponse,
    AILogResponse, AILogListResponse,
)

__all__ = [
    "UserRegister", "UserLogin", "UserResponse", "TokenResponse", "UserUpdate",
    "PatientCreate", "PatientUpdate", "PatientResponse", "PatientListResponse",
    "EmergencyInput", "InpatientInput", "DailyProgressInput", "RescueInput",
    "DischargeSummaryInput", "DiagnosisInput",
    "DiagnosisItem", "TreatmentPlan", "AIWarning", "AIAnalysis",
    "RecordResponse", "RecordUpdate", "RecordListResponse",
    "ExaminationCreate", "ExaminationResponse",
    "LabResultCreate", "LabResultResponse",
    "AILogResponse", "AILogListResponse",
]
