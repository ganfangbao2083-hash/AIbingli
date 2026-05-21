"""病历 API 集成测试"""

import pytest
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.database import get_db
from app.services.ai_engine import get_ai_engine
from tests.conftest import create_mock_ai_engine


# ─── Fixtures ───────────────────────────────────────────────────

@pytest.fixture
async def patient(registered_user) -> tuple[AsyncClient, str]:
    """创建测试患者，返回 (client, patient_id)"""
    client, _, _ = registered_user
    resp = await client.post("/api/patients", json={
        "name": "病历测试患者",
        "gender": "女",
        "phone": "13711112222",
        "date_of_birth": "1975-03-15",
    })
    assert resp.status_code == 201
    return client, resp.json()["id"]


@pytest.fixture
async def patient_with_exam(patient) -> tuple[AsyncClient, str, str]:
    """创建患者并添加一个检查，返回 (client, patient_id, exam_id)"""
    client, patient_id = patient
    resp = await client.post("/api/exams", json={
        "patient_id": patient_id,
        "exam_type": "血常规",
        "exam_part": "血液",
        "findings": "白细胞偏高",
        "impression": "考虑感染",
    })
    assert resp.status_code == 201
    return client, patient_id, resp.json()["id"]


@pytest.fixture
async def patient_with_record(patient) -> tuple[AsyncClient, str, str]:
    """创建患者 + 一个 AI 生成的急诊病历，返回 (client, patient_id, record_id)"""
    client, patient_id = patient

    # Override AI engine with dependency injection
    ai_response = {
        "diagnosis": {
            "main": {"name": "急性上呼吸道感染", "code": "J06.900", "confidence": 0.92},
            "differential": [],
        },
        "treatment": {"medications": ["对乙酰氨基酚 500mg tid"], "procedures": [], "advice": "多饮水，休息"},
        "admission_status": "离院",
        "content": "# 门急诊病历",
        "confidence": 0.92,
        "warnings": [],
    }
    app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=ai_response)

    resp = await client.post("/api/records/emergency", json={
        "patient_id": patient_id,
        "chief_complaint": "发热3天",
        "present_illness": "体温38.5℃，伴咳嗽",
        "past_history": "无",
        "physical_exam": "咽红",
    })
    assert resp.status_code == 201

    return client, patient_id, resp.json()["id"]


# ─── 病历列表 & 详情 ───────────────────────────────────────────

class TestListRecords:
    async def test_list_records_empty(self, patient):
        client, patient_id = patient
        resp = await client.get("/api/records", params={"patient_id": patient_id})
        assert resp.status_code == 200

    async def test_list_records_requires_patient_id(self, registered_user):
        client, _, _ = registered_user
        resp = await client.get("/api/records")
        assert resp.status_code == 422

    async def test_list_records_pagination(self, patient):
        client, patient_id = patient
        resp = await client.get("/api/records", params={
            "patient_id": patient_id,
            "page": 1,
            "page_size": 10,
        })
        assert resp.status_code == 200

    async def test_list_records_with_data(self, patient_with_record):
        """list_records 成功情况 - 有数据返回"""
        client, patient_id, _ = patient_with_record
        resp = await client.get("/api/records", params={"patient_id": patient_id})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert len(data["items"]) >= 1
        assert data["items"][0]["patient_id"] == patient_id

    async def test_list_records_filter_by_record_type(self, patient_with_record):
        """list_records 按 record_type 筛选"""
        client, patient_id, _ = patient_with_record
        resp = await client.get("/api/records", params={
            "patient_id": patient_id,
            "record_type": "emergency_outpatient",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        for item in data["items"]:
            assert item["record_type"] == "emergency_outpatient"

    async def test_list_records_pagination_page2(self, patient):
        """分页第二页"""
        client, patient_id = patient
        resp = await client.get("/api/records", params={
            "patient_id": patient_id,
            "page": 2,
            "page_size": 5,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["page"] == 2


class TestRecordAccessControl:
    """list_records 的 WHERE 逻辑回归"""

    async def test_cannot_access_other_doctor_patient_records(self, patient, another_user):
        client1, patient_id = patient
        client2, _, _ = another_user

        resp = await client2.get("/api/records", params={"patient_id": patient_id})
        assert resp.status_code == 404

        resp2 = await client2.get("/api/records/some-record-id")
        assert resp2.status_code == 404


class TestGetRecord:

    async def test_get_record_success(self, patient_with_record):
        client, patient_id, record_id = patient_with_record
        resp = await client.get(f"/api/records/{record_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == record_id
        assert data["patient_id"] == patient_id

    async def test_get_record_not_found(self, patient):
        client, patient_id = patient
        resp = await client.get("/api/records/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404


class TestConfirmRecord:

    async def test_confirm_record_success(self, patient_with_record):
        client, patient_id, record_id = patient_with_record
        resp = await client.put(f"/api/records/{record_id}/confirm")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "confirmed"

    async def test_confirm_record_not_found(self, patient):
        client, patient_id = patient
        resp = await client.put("/api/records/00000000-0000-0000-0000-000000000000/confirm")
        assert resp.status_code == 404


class TestUpdateRecord:

    async def test_update_record_success(self, patient_with_record):
        client, patient_id, record_id = patient_with_record
        resp = await client.put(f"/api/records/{record_id}", json={
            "chief_complaint": "更新后的主诉",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["chief_complaint"] == "更新后的主诉"

    async def test_update_record_partial(self, patient_with_record):
        client, patient_id, record_id = patient_with_record
        resp = await client.put(f"/api/records/{record_id}", json={
            "present_illness": "部分更新现病史",
        })
        assert resp.status_code == 200

    async def test_update_record_confirmed_still_editable(self, patient_with_record):
        client, patient_id, record_id = patient_with_record
        await client.put(f"/api/records/{record_id}/confirm")
        resp = await client.put(f"/api/records/{record_id}", json={
            "physical_exam": "确认后仍可编辑",
        })
        assert resp.status_code == 200

    async def test_update_record_not_found(self, patient):
        client, patient_id = patient
        resp = await client.put("/api/records/00000000-0000-0000-0000-000000000000", json={
            "chief_complaint": "test",
        })
        assert resp.status_code == 404

    async def test_update_record_other_doctor(self, patient_with_record, another_user):
        client1, _, record_id = patient_with_record
        client2, _, _ = another_user
        resp = await client2.put(f"/api/records/{record_id}", json={
            "chief_complaint": "其他医生尝试编辑",
        })
        assert resp.status_code == 404

    async def test_update_record_empty_body(self, patient_with_record):
        client, _, record_id = patient_with_record
        resp = await client.put(f"/api/records/{record_id}", json={})
        assert resp.status_code == 200


# ─── 门急诊病历 ───────────────────────────────────────────────

class TestEmergencyRecord:

    async def _do_emergency(self, client: AsyncClient, patient_id: str, ai_response: dict):
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=ai_response)
        resp = await client.post("/api/records/emergency", json={
            "patient_id": patient_id,
            "chief_complaint": "发热3天",
            "present_illness": "体温38.5℃，伴咳嗽",
            "past_history": "无",
            "physical_exam": "咽红",
        })
        return resp

    async def test_emergency_record_success(self, patient):
        client, patient_id = patient
        ai_resp = {
            "diagnosis": {"main": {"name": "急性上呼吸道感染", "code": "J06.900", "confidence": 0.92}, "differential": []},
            "treatment": {"medications": ["对乙酰氨基酚 500mg tid"], "procedures": [], "advice": "多饮水，休息"},
            "admission_status": "离院",
            "content": "# 门急诊病历",
            "confidence": 0.92,
            "warnings": [],
        }
        resp = await self._do_emergency(client, patient_id, ai_resp)
        assert resp.status_code == 201
        data = resp.json()
        assert data["ai_generated"] is True
        assert data["record_type"] == "emergency_outpatient"
        assert data["status"] == "draft"
        assert data["diagnosis"] is not None

    async def test_emergency_record_with_exam_ids(self, patient_with_exam):
        """AI 生成门急诊病历 - 关联已有检查"""
        client, patient_id, exam_id = patient_with_exam
        ai_resp = {
            "diagnosis": {"main": {"name": "上感", "code": "J06.900", "confidence": 0.9}, "differential": []},
            "treatment": {"medications": [], "procedures": [], "advice": ""},
            "admission_status": "离院",
            "content": "# 病历",
            "confidence": 0.9,
            "warnings": [],
        }
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=ai_resp)
        resp = await client.post("/api/records/emergency", json={
            "patient_id": patient_id,
            "chief_complaint": "发热",
            "present_illness": "体温38℃",
            "examination_ids": [exam_id],
        })
        assert resp.status_code == 201

    async def test_emergency_record_patient_not_found(self, patient):
        client, _ = patient
        ai_resp = {"diagnosis": {}, "content": "# 病历", "confidence": 0.9, "warnings": [], "treatment": {}}
        resp = await self._do_emergency(client, "00000000-0000-0000-0000-000000000000", ai_resp)
        assert resp.status_code == 404

    async def test_emergency_record_ai_fail(self, patient):
        """AI 引擎失败返回 502"""
        client, patient_id = patient
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(
            response={}, raise_error=Exception("DeepSeek API unavailable")
        )
        resp = await client.post("/api/records/emergency", json={
            "patient_id": patient_id,
            "chief_complaint": "胸痛",
            "present_illness": "持续1小时",
        })
        assert resp.status_code == 502


class TestInpatientRecord:
    """住院病历生成"""

    async def _do_inpatient(self, client: AsyncClient, patient_id: str, ai_response: dict):
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=ai_response)
        resp = await client.post("/api/records/inpatient", json={
            "patient_id": patient_id,
            "chief_complaint": "咳嗽咳痰10天",
            "present_illness": "咳白色粘痰，轻度发热",
            "past_history": "无",
            "physical_exam": "双肺呼吸音粗",
        })
        return resp

    async def test_inpatient_record_success(self, patient):
        """AI 生成住院病历"""
        client, patient_id = patient
        ai_resp = {
            "diagnosis": {"main": {"name": "肺炎", "code": "J18.900", "confidence": 0.88}},
            "content": "# 住院病历",
            "confidence": 0.88,
            "warnings": [],
            "treatment": {},
        }
        resp = await self._do_inpatient(client, patient_id, ai_resp)
        assert resp.status_code == 201
        data = resp.json()
        assert data["record_type"] == "inpatient_admission"
        assert data["ai_generated"] is True

    async def test_inpatient_record_ai_fail(self, patient):
        """AI 失败返回 502"""
        client, patient_id = patient
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(
            response={}, raise_error=Exception("DeepSeek API unavailable")
        )
        resp = await client.post("/api/records/inpatient", json={
            "patient_id": patient_id,
            "chief_complaint": "腹痛",
            "present_illness": "持续3天",
        })
        assert resp.status_code == 502


class TestDailyProgress:
    """每日病程记录"""

    async def test_daily_progress_success(self, patient_with_record):
        """AI 生成每日病程记录"""
        client, patient_id, inpatient_id = patient_with_record

        ai_resp = {
            "content": "## 病程记录\n患者今日一般情况可...",
            "condition_assessment": "病情稳定",
            "confidence": 0.85,
            "warnings": [],
        }
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=ai_resp)
        resp = await client.post("/api/records/daily-progress", json={
            "patient_id": patient_id,
            "inpatient_record_id": inpatient_id,
            "condition_change": "患者体温恢复正常，咳嗽减轻",
            "doctor_note": "继续当前方案",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["record_type"] == "daily_progress"
        assert data["ai_generated"] is True

    async def test_daily_progress_inpatient_not_found(self, patient):
        """关联的入院记录不存在返回 404"""
        client, patient_id = patient
        ai_resp = {"content": "病程记录", "confidence": 0.8, "warnings": []}
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=ai_resp)
        resp = await client.post("/api/records/daily-progress", json={
            "patient_id": patient_id,
            "inpatient_record_id": "00000000-0000-0000-0000-000000000000",
            "condition_change": "病情变化",
        })
        assert resp.status_code == 404


class TestRescueRecord:
    """抢救记录"""

    async def test_rescue_record_success(self, patient_with_record):
        """AI 生成抢救记录"""
        client, patient_id, inpatient_id = patient_with_record
        ai_resp = {
            "content": "## 抢救记录\n抢救时间：...\n抢救措施：...",
            "confidence": 0.90,
        }
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=ai_resp)
        resp = await client.post("/api/records/rescue", json={
            "patient_id": patient_id,
            "inpatient_record_id": inpatient_id,
            "rescue_start": "2024-01-15T10:00:00",
            "rescue_end": "2024-01-15T10:45:00",
            "condition": "患者突发心悸，大汗淋漓",
            "measures": "心电监护，建立静脉通道",
            "result": "病情稳定，转入普通病房",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["record_type"] == "rescue"
        assert data["ai_generated"] is True

    async def test_rescue_record_inpatient_not_found(self, patient):
        """关联的入院记录不存在返回 404"""
        client, patient_id = patient
        ai_resp = {"content": "抢救记录", "confidence": 0.9}
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=ai_resp)
        resp = await client.post("/api/records/rescue", json={
            "patient_id": patient_id,
            "inpatient_record_id": "00000000-0000-0000-0000-000000000000",
            "rescue_start": "2024-01-15T10:00:00",
            "condition": "病情突变",
            "measures": "心肺复苏",
        })
        assert resp.status_code == 404

    async def test_rescue_record_ai_fail(self, patient):
        """AI 引擎失败返回 502"""
        client, patient_id = patient
        # 先创建一个入院记录
        inpatient_ai_resp = {
            "diagnosis": {"main": {"name": "住院", "code": "J18.900", "confidence": 0.9}},
            "content": "# 住院",
            "confidence": 0.9,
            "warnings": [],
            "treatment": {},
        }
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=inpatient_ai_resp)
        inpatient_resp = await client.post("/api/records/inpatient", json={
            "patient_id": patient_id,
            "chief_complaint": "住院",
            "present_illness": "病情需要",
        })
        assert inpatient_resp.status_code == 201
        inpatient_id = inpatient_resp.json()["id"]

        # 测试抢救失败
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(
            response={}, raise_error=Exception("DeepSeek API unavailable")
        )
        rescue_resp = await client.post("/api/records/rescue", json={
            "patient_id": patient_id,
            "inpatient_record_id": inpatient_id,
            "rescue_start": "2024-01-15T10:00:00",
            "condition": "病情突变",
            "measures": "心肺复苏",
        })
        assert rescue_resp.status_code == 502


class TestDischargeSummary:
    """出院小结"""

    async def test_discharge_summary_success(self, patient):
        """AI 生成出院小结"""
        client, patient_id = patient

        # 第一次调用：入院记录
        inpatient_ai_resp = {
            "diagnosis": {"main": {"name": "肺炎", "code": "J18.900", "confidence": 0.9}},
            "content": "# 住院",
            "confidence": 0.9,
            "warnings": [],
            "treatment": {},
        }
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=inpatient_ai_resp)
        inpatient_resp = await client.post("/api/records/inpatient", json={
            "patient_id": patient_id,
            "chief_complaint": "住院",
            "present_illness": "病情需要",
        })
        assert inpatient_resp.status_code == 201
        inpatient_id = inpatient_resp.json()["id"]

        # 第二次调用：出院小结
        discharge_ai_resp = {
            "content": "# 出院小结\n患者住院期间...",
            "diagnosis": {
                "admission": {"main": {"name": "肺炎", "code": "J18.900"}},
                "discharge": {"main": {"name": "肺炎好转", "code": "J18.900"}},
            },
            "treatment_result": "好转",
            "confidence": 0.90,
        }
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=discharge_ai_resp)
        resp = await client.post("/api/records/discharge-summary", json={
            "patient_id": patient_id,
            "inpatient_record_id": inpatient_id,
            "condition": "体温正常，咳嗽明显好转，予以出院",
        })

        assert resp.status_code == 201
        data = resp.json()
        assert data["record_type"] == "discharge_summary"
        assert data["admission_status"] == "好转"


# ─── AI 诊断（独立）────────────────────────────────────────────

class TestAiDiagnosis:
    """AI 独立诊断分析"""

    async def _do_diagnosis(self, client: AsyncClient, patient_id: str, ai_response: dict | None = None, ai_fail: bool = False):
        if ai_fail:
            app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(
                response={}, raise_error=Exception("DeepSeek API unavailable")
            )
        else:
            ai_response = ai_response or {
                "top_diagnoses": [
                    {"name": "急性胃炎", "code": "K29.100", "probability": 0.85, "evidence": ["餐后腹痛", "恶心呕吐"]}
                ],
                "must_exclude": [{"name": "急性心肌梗死", "reason": "需排除", "urgency": "紧急"}],
                "diagnostic_reasoning": "根据症状分析...",
                "recommended_exams": ["心电图", "血常规"],
                "warning_signs": ["持续胸痛不缓解"],
                "confidence": 0.88,
            }
            app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(response=ai_response)
        resp = await client.post("/api/records/diagnosis", json={
            "patient_id": patient_id,
            "chief_complaint": "上腹痛",
            "present_illness": "餐后30分钟开始腹痛，伴恶心",
            "physical_exam": "腹部平软，上腹部轻压痛",
        })
        return resp

    async def test_diagnosis_success(self, patient):
        """AI 诊断成功"""
        client, patient_id = patient
        resp = await self._do_diagnosis(client, patient_id)
        assert resp.status_code == 200
        data = resp.json()
        assert "top_diagnoses" in data
        assert len(data["top_diagnoses"]) == 1

    async def test_diagnosis_ai_fail(self, patient):
        """AI 引擎失败返回 502"""
        client, patient_id = patient
        resp = await self._do_diagnosis(client, patient_id, ai_fail=True)
        assert resp.status_code == 502


# ─── 检查检验管理 ────────────────────────────────────────────

class TestExamEntry:
    """检查记录管理"""

    async def test_create_exam_success(self, patient):
        client, patient_id = patient
        resp = await client.post("/api/exams", json={
            "patient_id": patient_id,
            "exam_type": "CT",
            "exam_part": "胸部",
            "findings": "右肺中叶团块影",
            "impression": "建议进一步检查",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["exam_type"] == "CT"
        assert data["exam_part"] == "胸部"

    async def test_create_exam_patient_not_found(self, patient):
        """患者不存在返回 404"""
        client, _ = patient
        resp = await client.post("/api/exams", json={
            "patient_id": "00000000-0000-0000-0000-000000000000",
            "exam_type": "X光",
            "findings": "正常",
        })
        assert resp.status_code == 404

    async def test_create_exam_missing_required(self, patient):
        """缺少必填字段返回 422"""
        client, patient_id = patient
        resp = await client.post("/api/exams", json={
            "patient_id": patient_id,
            # exam_type 缺失
        })
        assert resp.status_code == 422


class TestLabResult:
    """检验记录管理"""

    async def test_create_lab_result_success(self, patient):
        client, patient_id = patient
        resp = await client.post("/api/exams/lab", json={
            "patient_id": patient_id,
            "test_name": "血红蛋白",
            "result_value": "130",
            "unit": "g/L",
            "reference_range": "110-160",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["test_name"] == "血红蛋白"
        assert data["result_value"] == "130"

    async def test_create_lab_result_abnormal_flag(self, patient):
        client, patient_id = patient
        resp = await client.post("/api/exams/lab", json={
            "patient_id": patient_id,
            "test_name": "白细胞",
            "result_value": "15.0",
            "unit": "10^9/L",
            "reference_range": "4-10",
            # Note: abnormal_flag is auto-computed by API, not from input
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["is_abnormal"] is True
        assert data["abnormal_flag"] == "\u2191"  # ↑ auto-computed when val > upper bound

    async def test_create_lab_result_patient_not_found(self, patient):
        client, _ = patient
        resp = await client.post("/api/exams/lab", json={
            "patient_id": "00000000-0000-0000-0000-000000000000",
            "test_name": "血糖",
            "result_value": "5.5",
        })
        assert resp.status_code == 404

    # NOTE: GET /api/exams and GET /api/exams/lab endpoints do not exist in medical_records.py
    # Tests below are commented out; they would return 405 Method Not Allowed if enabled.
    # async def test_get_exams(self, patient_with_exam): ...
    # async def test_get_exams_empty(self, patient): ...
    # async def test_get_lab_results(self, patient): ...
    # async def test_get_lab_results_empty(self, patient): ...


# ─── AI 调用日志查询 ──────────────────────────────────────────

class TestAiLogs:
    """AI 调用日志查询"""

    async def test_list_ai_logs(self, patient_with_record):
        """查询 AI 日志 - 有数据"""
        client, patient_id, _ = patient_with_record
        resp = await client.get("/api/ai-logs", params={"patient_id": patient_id})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert len(data["items"]) >= 1
        log = data["items"][0]
        assert "call_type" in log
        assert log["success"] is True

    async def test_list_ai_logs_empty(self, patient):
        """查询 AI 日志 - 空列表"""
        client, patient_id = patient
        resp = await client.get("/api/ai-logs")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 0

    async def test_list_ai_logs_filter_by_call_type(self, patient_with_record):
        """按 call_type 筛选日志"""
        client, patient_id, _ = patient_with_record
        resp = await client.get("/api/ai-logs", params={"call_type": "generate_emergency"})
        assert resp.status_code == 200
        data = resp.json()
        for item in data["items"]:
            assert item["call_type"] == "generate_emergency"

    async def test_list_ai_logs_pagination(self, patient_with_record):
        """AI 日志分页"""
        client, patient_id, _ = patient_with_record
        resp = await client.get("/api/ai-logs", params={"page": 1, "page_size": 5})
        assert resp.status_code == 200
        data = resp.json()
        assert data["page"] == 1
        assert data["page_size"] == 5


# ─── 科研数据导出 ─────────────────────────────────────────────

class TestExportPatientData:
    """导出患者全部数据"""

    async def test_export_patient_data(self, patient):
        """导出患者数据（空记录也返回有效 JSON）"""
        client, patient_id = patient
        resp = await client.get(f"/api/records/export/{patient_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert "patient" in data
        assert "export_csv" in data
        assert data["record_count"] == 0
        assert data["exam_count"] == 0
        assert data["lab_count"] == 0

    async def test_export_patient_with_records(self, patient_with_record):
        """导出患者数据 - 有病历和检验"""
        client, patient_id, _ = patient_with_record
        await client.post("/api/exams/lab", json={
            "patient_id": patient_id,
            "test_name": "血红蛋白",
            "result_value": "130",
            "unit": "g/L",
            "reference_range": "110-160",
        })
        resp = await client.get(f"/api/records/export/{patient_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["record_count"] >= 1
        assert data["lab_count"] >= 1

    async def test_export_other_doctor_patient(self, patient, another_user):
        """无法导出其他医生的患者数据"""
        client, patient_id = patient
        client2, _, _ = another_user
        resp = await client2.get(f"/api/records/export/{patient_id}")
        assert resp.status_code == 404


# ─── AI 诊断（mock 化）────────────────────────────────────────

class TestAiDiagnosisMock:
    """AI 诊断验证测试"""

    async def test_diagnosis_requires_fields(self, patient):
        client, patient_id = patient
        resp = await client.post("/api/records/diagnosis", json={
            "patient_id": patient_id,
            "chief_complaint": "胸痛",
            "present_illness": "",
        })
        assert resp.status_code == 422

    async def test_diagnosis_requires_auth(self, client: AsyncClient):
        resp = await client.post("/api/records/diagnosis", json={
            "patient_id": "any",
            "chief_complaint": "胸痛",
            "present_illness": "持续2小时",
        })
        assert resp.status_code == 401


# ─── 健康检查 ─────────────────────────────────────────────────

class TestHealthCheck:
    async def test_root(self, client: AsyncClient):
        resp = await client.get("/")
        assert resp.status_code == 200