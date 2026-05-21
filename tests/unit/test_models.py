"""模型层测试 — 验证 SQLAlchemy 模型的基本行为"""

import pytest
from datetime import date
from sqlalchemy import select

from app.models import User, Patient, MedicalRecord, Examination, LabResult, AILog, RecordType


class TestUserModel:
    async def test_user_default_active(self, db_session):
        user = User(
            phone="13800138100",
            name="模型测试用户",
            password_hash="fake_hash",
        )
        db_session.add(user)
        await db_session.commit()
        assert user.is_active is True
        assert user.id is not None

    async def test_user_repr(self, db_session):
        user = User(phone="13800138101", name="repr测试", password_hash="x")
        db_session.add(user)
        await db_session.commit()
        assert "repr测试" in repr(user)


class TestPatientModel:
    async def test_patient_json_fields(self, db_session, registered_user):
        """JSON 字段（allergies、medical_history、tags）正常存取"""
        _, user_id, _ = registered_user
        patient = Patient(
            doctor_id=user_id,
            name="JSON测试",
            gender="女",
            allergies={"青霉素": "皮疹"},
            medical_history={"糖尿病": "2型，3年"},
            tags=["慢病", "VIP"],
        )
        db_session.add(patient)
        await db_session.commit()
        await db_session.refresh(patient)

        assert patient.allergies == {"青霉素": "皮疹"}
        assert patient.medical_history == {"糖尿病": "2型，3年"}
        assert patient.tags == ["慢病", "VIP"]


class TestMedicalRecordModel:
    async def test_record_type_enum(self):
        assert RecordType.EMERGENCY_OUTPATIENT == "emergency_outpatient"
        assert RecordType.INPATIENT_ADMISSION == "inpatient_admission"
        assert RecordType.DAILY_PROGRESS == "daily_progress"
        assert RecordType.RESCUE == "rescue"
        assert RecordType.DISCHARGE_SUMMARY == "discharge_summary"

    async def test_record_default_status(self, db_session, registered_user):
        _, user_id, _ = registered_user
        patient = Patient(doctor_id=user_id, name="状态测试", gender="男")
        db_session.add(patient)
        await db_session.flush()

        record = MedicalRecord(
            patient_id=patient.id,
            doctor_id=user_id,
            record_type=RecordType.DAILY_PROGRESS,
            chief_complaint="测试",
        )
        db_session.add(record)
        await db_session.commit()

        assert record.status == "draft"
        assert record.ai_generated is False


class TestLabResultAbnormal:
    async def test_abnormal_detection_low(self, db_session, registered_user):
        _, user_id, _ = registered_user
        patient = Patient(doctor_id=user_id, name="异常检测", gender="男")
        db_session.add(patient)
        await db_session.flush()

        lab = LabResult(
            patient_id=patient.id,
            test_name="血红蛋白",
            result_value="90",
            unit="g/L",
            reference_range="110-160",
            is_abnormal=True,
            abnormal_flag="↓",
        )
        db_session.add(lab)
        await db_session.commit()
        await db_session.refresh(lab)
        assert lab.is_abnormal is True
        assert lab.abnormal_flag == "↓"


class TestAiLogModel:
    async def test_ai_log_defaults(self, db_session):
        log = AILog(
            call_type="generate_emergency",
            model="deepseek-chat",
            prompt="test prompt",
            success=True,
        )
        db_session.add(log)
        await db_session.commit()
        assert log.id is not None
        assert log.success is True
        assert log.cost is None  # 未设置