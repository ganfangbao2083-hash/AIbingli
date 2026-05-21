"""端到端测试 — 关键用户流程

覆盖：注册 → 登录 → 创建患者 → 门急诊病历 → 住院病历 → 每日病程 → 抢救记录 → 出院小结 → 检查检验
"""
import pytest
from httpx import AsyncClient

from app.main import app
from app.database import get_db
from app.services.ai_engine import get_ai_engine
from tests.conftest import create_mock_ai_engine


# ─── 端到端流程测试 ───────────────────────────────────────────

class TestE2EFullFlow:
    """完整关键用户流程：注册→登录→创建患者→病历→检查检验"""

    async def test_full_medical_flow(self, client: AsyncClient):
        """注册 → 登录 → 创建患者 → 门急诊病历 → 住院病历 → 每日病程 → 出院小结"""
        # ── 1. 注册 ──────────────────────────────────────────
        resp = await client.post("/api/auth/register", json={
            "phone": "13800138888",
            "name": "E2E测试医生",
            "password": "e2e_pass_123",
            "hospital": "E2E测试医院",
            "department": "急诊科",
            "title": "主治医师",
        })
        assert resp.status_code == 201, f"注册失败: {resp.json()}"
        token = resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # ── 2. 创建患者 ─────────────────────────────────────
        resp = await client.post(
            "/api/patients",
            headers=headers,
            json={
                "name": "E2E流程患者",
                "gender": "男",
                "phone": "13900139001",
                "date_of_birth": "1985-07-20",
                "blood_type": "O",
            },
        )
        assert resp.status_code == 201, f"创建患者失败: {resp.json()}"
        patient_id = resp.json()["id"]

        # ── 3. 门急诊病历（AI生成）───────────────────────────
        mock_response = {
            "diagnosis": {
                "diagnoses": [
                    {"name": "急性阑尾炎", "code": "K35.900", "is_main": True, "confidence": 0.92},
                ],
                "treatment": {
                    "medications": ["头孢曲松 2g qd 静滴", "奥硝唑 0.5g q12h 静滴"],
                    "procedures": ["急诊腹腔镜阑尾切除术"],
                    "advice": "急诊手术后住院观察，术后抗感染治疗",
                },
            },
            "ai_warnings": [
                {
                    "risk": "阑尾穿孔风险",
                    "probability": "中",
                    "timeframe": "6-12h",
                    "suggestion": "密切监测腹部体征，必要时紧急手术",
                },
            ],
            "disease_analysis": "患者表现为典型转移性右下腹痛，麦氏点压痛阳性，血象升高，符合急性阑尾炎表现。",
            "progression_risk": "中低风险，及时手术后预后良好。",
        }
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(mock_response)

        try:
            # POST /api/records/emergency
            resp = await client.post(
                "/api/records/emergency",
                headers=headers,
                json={
                    "patient_id": patient_id,
                    "chief_complaint": "转移性右下腹痛6小时",
                    "present_illness": "6小时前无明显诱因出现脐周疼痛，呈阵发性，数小时后转移至右下腹，疼痛逐渐加重，伴恶心，无呕吐、无发热。",
                    "past_history": "体健，否认高血压、糖尿病史，否认手术史。",
                    "physical_exam": "体温37.5°C，脉搏82次/分，血压120/75mmHg。腹平，右下腹麦氏点压痛阳性，轻度反跳痛，结肠充气征阳性。",
                },
            )
            assert resp.status_code in (200, 201), f"门急诊病历生成失败: {resp.json()}"
            data = resp.json()
            emergency_id = data["id"]
            assert data["ai_generated"] is True
            assert data["chief_complaint"] == "转移性右下腹痛6小时"
            assert data["status"] == "draft"

            # ── 4. 住院病历（AI生成）──────────────────────────
            # POST /api/records/inpatient
            resp = await client.post(
                "/api/records/inpatient",
                headers=headers,
                json={
                    "patient_id": patient_id,
                    "chief_complaint": "转移性右下腹痛6小时，拟急诊手术后入院",
                    "present_illness": "患者因急性阑尾炎行急诊腹腔镜阑尾切除术，术后恢复可，为进一步诊治入院。",
                    "past_history": "同门急诊病历。",
                    "physical_exam": "神清，精神可，腹部切口愈合良好，无红肿渗出，肠鸣音正常。",
                    "from_emergency_id": emergency_id,
                },
            )
            assert resp.status_code in (200, 201), f"住院病历生成失败: {resp.json()}"
            inpatient_id = resp.json()["id"]
            # parent_id 会被 coerce_uuid 转为 str
            assert str(resp.json()["parent_id"]) == str(emergency_id)

            # ── 5. 每日病程 ──────────────────────────────────
            # POST /api/records/daily-progress
            resp = await client.post(
                "/api/records/daily-progress",
                headers=headers,
                json={
                    "patient_id": patient_id,
                    "inpatient_record_id": inpatient_id,
                    "condition_change": "患者术后第1天，生命体征平稳，肛门已排气，进流质饮食，无明显腹痛腹胀。",
                    "doctor_note": "继续抗感染、补液治疗，观察腹部体征变化。",
                },
            )
            assert resp.status_code in (200, 201), f"每日病程生成失败: {resp.json()}"
            assert "content" in resp.json()

            # ── 6. 抢救记录 ──────────────────────────────────
            # POST /api/records/rescue
            resp = await client.post(
                "/api/records/rescue",
                headers=headers,
                json={
                    "patient_id": patient_id,
                    "inpatient_record_id": inpatient_id,
                    "rescue_start": "2024-01-15T10:00:00",
                    "rescue_end": "2024-01-15T10:30:00",
                    "condition": "腹腔镜术后监测中突发血压下降、心率加快",
                    "measures": "快速补液、升压药物维持、心电监护、查找出血原因",
                    "result": "血压回升，生命体征趋于稳定，转入ICU继续监护",
                },
            )
            assert resp.status_code == 201, f"抢救记录失败: {resp.json()}"

            # ── 7. 出院小结 ───────────────────────────────────
            # POST /api/records/discharge-summary
            resp = await client.post(
                "/api/records/discharge-summary",
                headers=headers,
                json={
                    "patient_id": patient_id,
                    "inpatient_record_id": inpatient_id,
                    "condition": "术后恢复良好，腹部切口愈合良好，无并发症，患者及家属对治疗效果满意。",
                },
            )
            assert resp.status_code in (200, 201), f"出院小结生成失败: {resp.json()}"

            # ── 8. 病历列表 ──────────────────────────────────
            # GET /api/records?patient_id=...
            resp = await client.get(
                f"/api/records?patient_id={patient_id}&page=1&page_size=10",
                headers=headers,
            )
            assert resp.status_code == 200, f"病历列表失败: {resp.json()}"
            data = resp.json()
            assert data["total"] >= 5  # 门急诊+住院+病程+抢救+出院小结

        finally:
            app.dependency_overrides.pop(get_ai_engine, None)

    async def test_examination_and_lab_flow(self, registered_user):
        """创建患者 → 添加检查 → 添加检验 → 查询列表"""
        client, _, token = registered_user
        headers = {"Authorization": f"Bearer {token}"}

        # 创建患者
        resp = await client.post(
            "/api/patients",
            headers=headers,
            json={"name": "检查检验测试", "gender": "女", "phone": "13911112222", "date_of_birth": "1990-01-01"},
        )
        assert resp.status_code == 201
        patient_id = resp.json()["id"]

        # 创建检查 — POST /api/exams
        resp = await client.post(
            "/api/exams",
            headers=headers,
            json={
                "patient_id": patient_id,
                "exam_type": "CT",
                "exam_part": "腹部",
                "findings": "阑尾增粗，周围渗出，符合阑尾炎表现",
                "impression": "急性阑尾炎",
                "exam_date": "2024-01-15T09:00:00",
            },
        )
        assert resp.status_code == 201, f"创建检查失败: {resp.json()}"
        exam_id = resp.json()["id"]

        # 创建检验 — POST /api/exams/lab
        resp = await client.post(
            "/api/exams/lab",
            headers=headers,
            json={
                "patient_id": patient_id,
                "test_name": "白细胞计数",
                "result_value": "12.5",
                "unit": "×10⁹/L",
                "reference_range": "3.5-9.5",
                "is_abnormal": True,
                "abnormal_flag": "H",
                "test_date": "2024-01-15T09:00:00",
            },
        )
        assert resp.status_code == 201, f"创建检验失败: {resp.json()}"

        # 批量获取检查和检验
        resp = await client.get(f"/api/exams?patient_id={patient_id}", headers=headers)
        assert resp.status_code == 200
        exams = resp.json()
        assert isinstance(exams, list) and len(exams) >= 1

        resp = await client.get(f"/api/exams/lab?patient_id={patient_id}", headers=headers)
        assert resp.status_code == 200
        labs = resp.json()
        assert isinstance(labs, list) and len(labs) >= 1

        # 删除检查
        resp = await client.delete(f"/api/exams/{exam_id}", headers=headers)
        assert resp.status_code in (200, 204)

    async def test_auth_security_flow(self, client: AsyncClient):
        """认证安全测试：token失效、无效token、越权访问"""
        # ── 1. 无token访问受保护资源 ─────────────────────────
        resp = await client.get("/api/patients")
        assert resp.status_code == 401, "未认证请求应返回401"

        # ── 2. 无效token ─────────────────────────────────────
        resp = await client.get(
            "/api/patients",
            headers={"Authorization": "Bearer invalid_token_12345"},
        )
        assert resp.status_code == 401, "无效token应返回401"

        # ── 3. 注册用户A ─────────────────────────────────────
        resp = await client.post("/api/auth/register", json={
            "phone": "13800238801",
            "name": "用户A",
            "password": "user_a_pass",
        })
        assert resp.status_code == 201
        token_a = resp.json()["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        # ── 4. 注册用户B ─────────────────────────────────────
        resp = await client.post("/api/auth/register", json={
            "phone": "13800238802",
            "name": "用户B",
            "password": "user_b_pass",
        })
        assert resp.status_code == 201
        token_b = resp.json()["access_token"]

        # ── 5. 用户A创建患者 ──────────────────────────────────
        resp = await client.post(
            "/api/patients",
            headers=headers_a,
            json={"name": "用户A的患者", "gender": "男", "phone": "13811111111", "date_of_birth": "1980-01-01"},
        )
        assert resp.status_code == 201
        patient_id = resp.json()["id"]

        # ── 6. 用户B访问用户A的患者 → 404（患者不存在于B的列表）──
        # get_patient 返回 404 因为 doctor_id 不匹配，而非显式 403
        resp = await client.get(
            f"/api/patients/{patient_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert resp.status_code == 404, f"越权访问应返回404，实际: {resp.status_code} {resp.json()}"

        # ── 7. 用户A获取自己的患者 → 成功 ──────────────────
        resp = await client.get(
            f"/api/patients/{patient_id}",
            headers=headers_a,
        )
        assert resp.status_code == 200, f"所有者访问应成功，实际: {resp.json()}"

    async def test_ai_log_tracking(self, registered_user):
        """验证AI调用日志正确记录"""
        client, _, token = registered_user
        headers = {"Authorization": f"Bearer {token}"}

        # 创建患者
        resp = await client.post(
            "/api/patients",
            headers=headers,
            json={"name": "AI日志测试患者", "gender": "男", "phone": "13822223333", "date_of_birth": "1970-05-05"},
        )
        assert resp.status_code == 201
        patient_id = resp.json()["id"]

        # 触发AI生成（门急诊病历）
        mock_response = {
            "diagnosis": {
                "diagnoses": [{"name": "急性胃肠炎", "is_main": True}],
                "treatment": {"medications": ["补液对症治疗"]},
            },
        }
        app.dependency_overrides[get_ai_engine] = lambda: create_mock_ai_engine(mock_response)

        try:
            # POST /api/records/emergency
            resp = await client.post(
                "/api/records/emergency",
                headers=headers,
                json={
                    "patient_id": patient_id,
                    "chief_complaint": "腹痛腹泻2天",
                    "present_illness": "2天前出现腹痛、腹泻，大便呈水样，共排稀便5次，量中等，伴恶心无呕吐。",
                    "past_history": "体健。",
                    "physical_exam": "体温37.2°C，腹软，脐周轻压痛，无反跳痛。",
                },
            )
            assert resp.status_code == 201
        finally:
            app.dependency_overrides.pop(get_ai_engine, None)

        # 验证AI日志记录 — GET /api/ai-logs
        resp = await client.get("/api/ai-logs?page=1&page_size=10", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        log = data["items"][0]
        assert log["call_type"] == "generate_emergency"
        assert log["success"] is True
        assert log["model"] == "mock/deepseek"


class TestPatientCRUDFlow:
    """患者 CRUD 完整流程"""

    async def test_patient_full_crud(self, registered_user):
        """创建 → 读取 → 更新 → 删除 患者"""
        client, _, token = registered_user
        headers = {"Authorization": f"Bearer {token}"}

        # CREATE
        resp = await client.post(
            "/api/patients",
            headers=headers,
            json={
                "name": "CRUD患者",
                "gender": "男",
                "phone": "13833334444",
                "date_of_birth": "1988-03-10",
                "blood_type": "AB",
                "allergies": {"海鲜": "过敏"},
                "medical_history": {"糖尿病": "2型，确诊1年"},
            },
        )
        assert resp.status_code == 201
        patient_id = resp.json()["id"]
        assert resp.json()["name"] == "CRUD患者"
        assert resp.json()["blood_type"] == "AB"

        # READ
        resp = await client.get(f"/api/patients/{patient_id}", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["allergies"] == {"海鲜": "过敏"}

        # UPDATE
        resp = await client.put(
            f"/api/patients/{patient_id}",
            headers=headers,
            json={"name": "CRUD患者_已改名", "blood_type": "A"},
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "CRUD患者_已改名"
        assert resp.json()["blood_type"] == "A"

        # DELETE
        resp = await client.delete(f"/api/patients/{patient_id}", headers=headers)
        assert resp.status_code in (200, 204)

        # 验证删除后无法访问
        resp = await client.get(f"/api/patients/{patient_id}", headers=headers)
        assert resp.status_code == 404

    async def test_patient_list_pagination(self, registered_user):
        """患者列表搜索和分页"""
        client, _, token = registered_user
        headers = {"Authorization": f"Bearer {token}"}

        # 创建多个患者
        for i in range(3):
            await client.post(
                "/api/patients",
                headers=headers,
                json={"name": f"列表测试患者{i+1}", "gender": "男" if i % 2 == 0 else "女", "phone": f"1384444{i:04d}", "date_of_birth": "1970-01-01"},
            )

        # 不带筛选
        resp = await client.get("/api/patients", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["total"] >= 3

        # 按姓名搜索
        resp = await client.get("/api/patients?keyword=患者1", headers=headers)
        assert resp.status_code == 200
        items = resp.json()["items"]
        assert any("患者1" in p["name"] for p in items)

        # 分页
        resp = await client.get("/api/patients?page=1&page_size=2", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["page"] == 1
        assert data["page_size"] == 2
        assert len(data["items"]) <= 2