"""病历、检查检验、AI诊断 API"""



from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.utils.db import db_get, db_str_to_uuid
from app.models import (
    Patient,
    User,
    MedicalRecord,
    Examination,
    LabResult,
    AILog,
    RecordType,
    RecordStatus,
)
from app.middleware.auth import get_current_user
from app.schemas.medical_record import (
    EmergencyInput,
    InpatientInput,
    DailyProgressInput,
    RescueInput,
    DischargeSummaryInput,
    DiagnosisInput,
    RecordResponse,
    RecordUpdate,
    RecordListResponse,
    ExaminationCreate,
    ExaminationResponse,
    LabResultCreate,
    LabResultResponse,
    AILogResponse,
    AILogListResponse,
)
from app.services.ai_engine import AIEngine, get_ai_engine

router = APIRouter(prefix="/api/records", tags=["病历管理"])


def assert_patient_access(patient: Patient | None, current_user: User):
    if not patient or patient.doctor_id != current_user.id:
        raise HTTPException(status_code=404, detail="患者不存在")


def _extract_meta(result: dict) -> dict:
    """从 AI 返回结果中提取 _meta 并移除"""
    return result.pop("_meta", {})


def _assert_ai_success(meta: dict):
    """检查 AI 调用是否成功，失败时抛出 502"""
    if not meta.get("success"):
        raise HTTPException(
            status_code=502,
            detail=f"AI 引擎调用失败：{meta.get('error_message', '未知错误')}",
        )


def _calc_cost(prompt_tokens: int | None, completion_tokens: int | None) -> float | None:
    """DeepSeek 费用估算（约 ¥1/百万token 输入，¥2/百万token 输出）"""
    if prompt_tokens is None or completion_tokens is None:
        return None
    return round(prompt_tokens / 1_000_000 * 1.0 + completion_tokens / 1_000_000 * 2.0, 6)


async def _save_ai_log(
    db: AsyncSession,
    meta: dict,
    call_type: str,
    doctor_id: str | None = None,
    patient_id: str | None = None,
    medical_record_id: str | None = None,
):
    """保存 AI 调用日志"""
    system_prompt = meta.get("system_prompt", "")
    user_prompt = meta.get("prompt", "")
    log = AILog(
        doctor_id=doctor_id,
        patient_id=patient_id,
        medical_record_id=medical_record_id,
        call_type=call_type,
        model=meta.get("model", ""),
        prompt=f"[SYSTEM]\n{system_prompt}\n\n[USER]\n{user_prompt}" if system_prompt else user_prompt,
        response="(stored in record)",
        prompt_tokens=meta.get("prompt_tokens"),
        completion_tokens=meta.get("completion_tokens"),
        total_tokens=meta.get("total_tokens"),
        cost=_calc_cost(meta.get("prompt_tokens"), meta.get("completion_tokens")),
        duration_ms=meta.get("duration_ms"),
        success=meta.get("success", False),
        error_message=meta.get("error_message"),
    )
    db.add(log)


# ===== 门急诊病历 =====

@router.post("/emergency", response_model=RecordResponse, status_code=status.HTTP_201_CREATED)
async def create_emergency_record(
    data: EmergencyInput,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    ai: AIEngine = Depends(get_ai_engine),
):
    """AI 生成门急诊病历"""
    patient = await db_get(db, Patient, data.patient_id)
    assert_patient_access(patient, current_user)

    exam_texts = []
    lab_texts = []
    if data.examination_ids:
        for eid in data.examination_ids:
            exam = await db_get(db, Examination, eid)
            if exam and exam.patient_id == patient.id:
                exam_texts.append(
                    f"[{exam.exam_type}] {exam.exam_part or ''}: {exam.findings or ''} → {exam.impression or ''}"
                )
    if data.lab_result_ids:
        for lid in data.lab_result_ids:
            lab = await db_get(db, LabResult, lid)
            if lab and lab.patient_id == patient.id:
                lab_texts.append(
                    f"{lab.test_name}: {lab.result_value}{lab.unit or ''} (参考: {lab.reference_range or ''})"
                )

    result = await ai.generate_emergency_record(
        chief_complaint=data.chief_complaint,
        present_illness=data.present_illness,
        past_history=data.past_history,
        physical_exam=data.physical_exam,
        exams="\n".join(exam_texts) if exam_texts else None,
        labs="\n".join(lab_texts) if lab_texts else None,
        patient_info=f"{patient.name}，{patient.gender}",
    )

    meta = _extract_meta(result)
    _assert_ai_success(meta)

    record = MedicalRecord(
        patient_id=patient.id,
        doctor_id=current_user.id,
        record_type=RecordType.EMERGENCY_OUTPATIENT,
        status=RecordStatus.DRAFT,
        chief_complaint=data.chief_complaint,
        present_illness=data.present_illness,
        past_history=data.past_history,
        physical_exam=data.physical_exam,
        diagnosis=result.get("diagnosis"),
        treatment=result.get("treatment"),
        admission_status=result.get("admission_status"),
        content=result.get("content"),
        ai_generated=True,
        ai_confidence=result.get("confidence", 0.0),
        ai_warnings=result.get("warnings", []),
    )
    db.add(record)
    await db.flush()

    await _save_ai_log(
        db, meta, call_type="generate_emergency",
        doctor_id=current_user.id, patient_id=patient.id,
        medical_record_id=record.id,
    )
    await db.commit()
    await db.refresh(record)
    return record


# ===== 住院病历 =====

@router.post("/inpatient", response_model=RecordResponse, status_code=status.HTTP_201_CREATED)
async def create_inpatient_record(
    data: InpatientInput,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    ai: AIEngine = Depends(get_ai_engine),
):
    """AI 生成住院病历（入院记录 + 首次病程）"""
    patient = await db_get(db, Patient, data.patient_id)
    assert_patient_access(patient, current_user)

    result = await ai.generate_inpatient_record(
        chief_complaint=data.chief_complaint,
        present_illness=data.present_illness,
        past_history=data.past_history,
        physical_exam=data.physical_exam,
        patient_info=f"{patient.name}，{patient.gender}",
    )

    meta = _extract_meta(result)
    _assert_ai_success(meta)

    record = MedicalRecord(
        patient_id=patient.id,
        doctor_id=current_user.id,
        parent_id=data.from_emergency_id,
        record_type=RecordType.INPATIENT_ADMISSION,
        status=RecordStatus.DRAFT,
        chief_complaint=data.chief_complaint,
        present_illness=data.present_illness,
        past_history=data.past_history,
        physical_exam=data.physical_exam,
        diagnosis=result.get("diagnosis"),
        treatment=result.get("treatment"),
        content=result.get("content"),
        ai_generated=True,
        ai_confidence=result.get("confidence", 0.0),
        ai_warnings=result.get("warnings", []),
    )
    db.add(record)
    await db.flush()

    await _save_ai_log(
        db, meta, call_type="generate_inpatient",
        doctor_id=current_user.id, patient_id=patient.id,
        medical_record_id=record.id,
    )
    await db.commit()
    await db.refresh(record)
    return record


# ===== 每日病程记录 =====

@router.post("/daily-progress", response_model=RecordResponse, status_code=status.HTTP_201_CREATED)
async def create_daily_progress(
    data: DailyProgressInput,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    ai: AIEngine = Depends(get_ai_engine),
):
    """AI 生成每日病程记录"""
    patient = await db_get(db, Patient, data.patient_id)
    assert_patient_access(patient, current_user)

    inpatient = await db_get(db, MedicalRecord, data.inpatient_record_id)
    if not inpatient or inpatient.patient_id != patient.id:
        raise HTTPException(404, detail="入院记录不存在")

    exam_texts = []
    lab_texts = []
    if data.new_examination_ids:
        for eid in data.new_examination_ids:
            exam = await db_get(db, Examination, eid)
            if exam:
                exam_texts.append(f"[{exam.exam_type}] {exam.findings or ''}")
    if data.new_lab_result_ids:
        for lid in data.new_lab_result_ids:
            lab = await db_get(db, LabResult, lid)
            if lab:
                lab_texts.append(f"{lab.test_name}: {lab.result_value}{lab.unit or ''}")

    result = await ai.generate_daily_progress(
        condition_change=data.condition_change,
        inpatient_content=inpatient.content or "",
        exams="\n".join(exam_texts) if exam_texts else None,
        labs="\n".join(lab_texts) if lab_texts else None,
        doctor_note=data.doctor_note,
        patient_info=f"{patient.name}，{patient.gender}",
    )

    meta = _extract_meta(result)
    _assert_ai_success(meta)

    record = MedicalRecord(
        patient_id=patient.id,
        doctor_id=current_user.id,
        parent_id=data.inpatient_record_id,
        record_type=RecordType.DAILY_PROGRESS,
        status=RecordStatus.DRAFT,
        content=result.get("content"),
        ai_generated=True,
        ai_confidence=result.get("confidence", 0.0),
        ai_warnings=result.get("warnings", []),
    )
    db.add(record)
    await db.flush()

    await _save_ai_log(
        db, meta, call_type="generate_daily_progress",
        doctor_id=current_user.id, patient_id=patient.id,
        medical_record_id=record.id,
    )
    await db.commit()
    await db.refresh(record)
    return record


# ===== 抢救记录 =====

@router.post("/rescue", response_model=RecordResponse, status_code=status.HTTP_201_CREATED)
async def create_rescue_record(
    data: RescueInput,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    ai: AIEngine = Depends(get_ai_engine),
):
    """AI 生成抢救记录"""
    patient = await db_get(db, Patient, data.patient_id)
    assert_patient_access(patient, current_user)

    inpatient = await db_get(db, MedicalRecord, data.inpatient_record_id)
    if not inpatient or inpatient.patient_id != patient.id:
        raise HTTPException(404, detail="入院记录不存在")

    result = await ai.generate_rescue_record(
        condition=data.condition,
        measures=data.measures,
        result_text=data.result,
        rescue_start=data.rescue_start.isoformat(),
        rescue_end=data.rescue_end.isoformat() if data.rescue_end else None,
        patient_info=f"{patient.name}，{patient.gender}",
    )

    meta = _extract_meta(result)
    _assert_ai_success(meta)

    record = MedicalRecord(
        patient_id=patient.id,
        doctor_id=current_user.id,
        parent_id=data.inpatient_record_id,
        record_type=RecordType.RESCUE,
        status=RecordStatus.DRAFT,
        content=result.get("content"),
        ai_generated=True,
        ai_confidence=result.get("confidence", 0.0),
    )
    db.add(record)
    await db.flush()

    await _save_ai_log(
        db, meta, call_type="generate_rescue",
        doctor_id=current_user.id, patient_id=patient.id,
        medical_record_id=record.id,
    )
    await db.commit()
    await db.refresh(record)
    return record


# ===== 出院小结 =====

@router.post("/discharge-summary", response_model=RecordResponse, status_code=status.HTTP_201_CREATED)
async def create_discharge_summary(
    data: DischargeSummaryInput,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    ai: AIEngine = Depends(get_ai_engine),
):
    """AI 生成出院小结"""
    patient = await db_get(db, Patient, data.patient_id)
    assert_patient_access(patient, current_user)

    inpatient = await db_get(db, MedicalRecord, data.inpatient_record_id)
    if not inpatient or inpatient.patient_id != patient.id:
        raise HTTPException(404, detail="入院记录不存在")

    daily_result = await db.execute(
        select(MedicalRecord)
        .where(
            MedicalRecord.parent_id == db_str_to_uuid(data.inpatient_record_id),
            MedicalRecord.record_type == RecordType.DAILY_PROGRESS,
        )
        .order_by(MedicalRecord.created_at)
    )
    daily_records = daily_result.scalars().all()
    daily_text = "\n\n".join(
        [r.content or "" for r in daily_records]
    ) if daily_records else ""

    result = await ai.generate_discharge_summary(
        inpatient_content=inpatient.content or "",
        daily_progresses=daily_text,
        condition=data.condition,
        patient_info=f"{patient.name}，{patient.gender}",
    )

    meta = _extract_meta(result)
    _assert_ai_success(meta)

    record = MedicalRecord(
        patient_id=patient.id,
        doctor_id=current_user.id,
        parent_id=data.inpatient_record_id,
        record_type=RecordType.DISCHARGE_SUMMARY,
        status=RecordStatus.DRAFT,
        diagnosis=result.get("diagnosis"),
        treatment=result.get("discharge_instructions"),
        content=result.get("content"),
        admission_status=result.get("treatment_result"),
        ai_generated=True,
        ai_confidence=result.get("confidence", 0.0),
    )
    db.add(record)
    await db.flush()

    await _save_ai_log(
        db, meta, call_type="generate_discharge_summary",
        doctor_id=current_user.id, patient_id=patient.id,
        medical_record_id=record.id,
    )
    await db.commit()
    await db.refresh(record)
    return record


# ===== AI 诊断分析 =====

@router.post("/diagnosis")
async def ai_diagnosis(
    data: DiagnosisInput,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    ai: AIEngine = Depends(get_ai_engine),
):
    """AI 独立诊断分析（不生成病历，仅辅助诊断）"""
    patient = await db_get(db, Patient, data.patient_id)
    assert_patient_access(patient, current_user)

    exam_texts = []
    lab_texts = []
    if data.examination_ids:
        for eid in data.examination_ids:
            exam = await db_get(db, Examination, eid)
            if exam and exam.patient_id == patient.id:
                exam_texts.append(
                    f"[{exam.exam_type}] {exam.exam_part or ''}: {exam.findings or ''} → {exam.impression or ''}"
                )
    if data.lab_result_ids:
        for lid in data.lab_result_ids:
            lab = await db_get(db, LabResult, lid)
            if lab and lab.patient_id == patient.id:
                lab_texts.append(
                    f"{lab.test_name}: {lab.result_value}{lab.unit or ''} (参考: {lab.reference_range or ''})"
                )

    result = await ai.analyze_diagnosis(
        chief_complaint=data.chief_complaint,
        present_illness=data.present_illness,
        physical_exam=data.physical_exam,
        exams="\n".join(exam_texts) if exam_texts else "",
        labs="\n".join(lab_texts) if lab_texts else "",
        patient_info=f"{patient.name}，{patient.gender}",
    )

    meta = _extract_meta(result)
    _assert_ai_success(meta)

    await _save_ai_log(
        db, meta, call_type="diagnosis",
        doctor_id=current_user.id, patient_id=patient.id,
    )
    await db.commit()

    return result


# ===== 病历列表/详情 =====

@router.get("", response_model=RecordListResponse)
async def list_records(
    patient_id: str = Query(...),
    record_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """患者病历列表"""
    patient = await db_get(db, Patient, patient_id)
    assert_patient_access(patient, current_user)

    pid = db_str_to_uuid(patient_id)
    query = select(MedicalRecord).where(MedicalRecord.patient_id == pid)
    if record_type:
        query = query.where(MedicalRecord.record_type == record_type)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    query = query.order_by(MedicalRecord.created_at.desc()).offset(
        (page - 1) * page_size
    ).limit(page_size)
    result = await db.execute(query)
    records = result.scalars().all()

    return RecordListResponse(
        items=records,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{record_id}", response_model=RecordResponse)
async def get_record(
    record_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """病历详情"""
    record = await db_get(db, MedicalRecord, record_id)
    if not record or record.doctor_id != current_user.id:
        raise HTTPException(404, detail="病历不存在")
    return record


@router.put("/{record_id}/confirm", response_model=RecordResponse)
async def confirm_record(
    record_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """确认病历（草稿 → 已确认）"""
    record = await db_get(db, MedicalRecord, record_id)
    if not record or record.doctor_id != current_user.id:
        raise HTTPException(404, detail="病历不存在")
    record.status = RecordStatus.CONFIRMED
    await db.commit()
    await db.refresh(record)
    return record


@router.put("/{record_id}", response_model=RecordResponse)
async def update_record(
    record_id: str,
    data: RecordUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新病历（可修改正文和结构化字段）"""
    record = await db_get(db, MedicalRecord, record_id)
    if not record or record.doctor_id != current_user.id:
        raise HTTPException(404, detail="病历不存在")
    if record.status == RecordStatus.ARCHIVED:
        raise HTTPException(400, detail="已归档病历不可修改")

    update_data = data.model_dump(exclude_unset=True)
    for key, val in update_data.items():
        setattr(record, key, val)
    await db.commit()
    await db.refresh(record)
    return record


# ===== 科研数据导出 =====

@router.get("/export/{patient_id}")
async def export_patient_data(
    patient_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """导出患者全部病历数据（含检查检验）"""
    patient = await db_get(db, Patient, patient_id)
    assert_patient_access(patient, current_user)

    # 病历
    records_result = await db.execute(
        select(MedicalRecord)
        .where(MedicalRecord.patient_id == db_str_to_uuid(patient_id))
        .order_by(MedicalRecord.created_at)
    )
    records = records_result.scalars().all()

    # 检查
    exams_result = await db.execute(
        select(Examination)
        .where(Examination.patient_id == db_str_to_uuid(patient_id))
        .order_by(Examination.created_at)
    )
    examinations = exams_result.scalars().all()

    # 检验
    labs_result = await db.execute(
        select(LabResult)
        .where(LabResult.patient_id == db_str_to_uuid(patient_id))
        .order_by(LabResult.created_at)
    )
    lab_results = labs_result.scalars().all()

    def safe_get(obj, attr):
        val = getattr(obj, attr, None)
        return str(val) if val else ""

    # 构建 CSV
    lines = []
    lines.append("患者姓名,性别,出生日期,血型,过敏史,既往病史,标签")
    lines.append(
        f"{patient.name},{patient.gender},{patient.date_of_birth or ''},{patient.blood_type or ''},"
        f'"{patient.allergies or {}}","{patient.medical_history or {}}","{','.join(patient.tags or [])}"'
    )
    lines.append("")
    lines.append("类型,状态,主诉,现病史,既往史,查体,诊断,处置,收治情况,全文,AI生成,AI可信度,创建时间")

    for r in records:
        diag = r.diagnosis or {}
        main = diag.get("main", {}) if isinstance(diag, dict) else {}
        lines.append(
            f"{str(r.record_type)},"
            f"{str(r.status)},"
            f'"{safe_get(r, 'chief_complaint')}",'
            f'"{safe_get(r, 'present_illness')}",'
            f'"{safe_get(r, 'past_history')}",'
            f'"{safe_get(r, 'physical_exam')}",'
            f'"{main.get('name', '')}",'
            f'"{safe_get(r, 'treatment')}",'
            f"{safe_get(r, 'admission_status')},"
            f'"{safe_get(r, 'content')[:500]}",'
            f"{r.ai_generated},{r.ai_confidence},{r.created_at}"
        )

    return {
        "patient": {
            "name": patient.name,
            "gender": patient.gender,
            "age": getattr(patient, 'age', None),
        },
        "record_count": len(records),
        "exam_count": len(examinations),
        "lab_count": len(lab_results),
        "export_csv": "\n".join(lines),
    }


# ===== 检查检验管理 =====

exam_router = APIRouter(prefix="/api/exams", tags=["检查检验"])


@exam_router.post("", response_model=ExaminationResponse, status_code=status.HTTP_201_CREATED)
async def create_exam(
    data: ExaminationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    patient = await db_get(db, Patient, data.patient_id)
    if not patient or patient.doctor_id != current_user.id:
        raise HTTPException(404, detail="患者不存在")
    exam = Examination(**data.model_dump())
    db.add(exam)
    await db.commit()
    await db.refresh(exam)
    return exam


@exam_router.post("/lab", response_model=LabResultResponse, status_code=status.HTTP_201_CREATED)
async def create_lab_result(
    data: LabResultCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    patient = await db_get(db, Patient, data.patient_id)
    if not patient or patient.doctor_id != current_user.id:
        raise HTTPException(404, detail="患者不存在")

    is_abnormal = False
    abnormal_flag = None
    if data.reference_range and data.result_value:
        try:
            ref = data.reference_range.replace(" ", "")
            if "-" in ref:
                lo_str, hi_str = ref.split("-")
                lo, hi = float(lo_str), float(hi_str)
                val = float(data.result_value)
                if val < lo:
                    is_abnormal = True
                    abnormal_flag = "↓"
                elif val > hi:
                    is_abnormal = True
                    abnormal_flag = "↑"
        except (ValueError, IndexError):
            pass

    lab = LabResult(
        is_abnormal=is_abnormal,
        abnormal_flag=abnormal_flag,
        **data.model_dump(),
    )
    db.add(lab)
    await db.commit()
    await db.refresh(lab)
    return lab


@exam_router.get("", response_model=list[ExaminationResponse])
async def list_examinations(
    patient_id: str | None = Query(None, description="按患者筛选"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """查询检查列表"""
    query = select(Examination)
    if patient_id:
        pid = db_str_to_uuid(patient_id)
        if pid:
            query = query.where(Examination.patient_id == str(pid))

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    query = query.order_by(Examination.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    return result.scalars().all()


@exam_router.get("/lab", response_model=list[LabResultResponse])
async def list_lab_results(
    patient_id: str | None = Query(None, description="按患者筛选"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """查询检验列表"""
    query = select(LabResult)
    if patient_id:
        pid = db_str_to_uuid(patient_id)
        if pid:
            query = query.where(LabResult.patient_id == str(pid))

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    query = query.order_by(LabResult.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    return result.scalars().all()


@exam_router.delete("/{exam_id}")
async def delete_examination(
    exam_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除检查记录"""
    from sqlalchemy import select
    exam_row = await db.execute(select(Examination).where(Examination.id == db_str_to_uuid(exam_id)))
    exam = exam_row.scalar_one_or_none()
    if not exam:
        raise HTTPException(404, detail="检查不存在")
    # 验证所有权：检查关联的患者是否属于当前医生
    patient_row = await db.execute(select(Patient).where(Patient.id == str(exam.patient_id)))
    patient = patient_row.scalar_one_or_none()
    if not patient or patient.doctor_id != current_user.id:
        raise HTTPException(404, detail="检查不存在")
    await db.delete(exam)
    await db.commit()
    return {"message": "已删除"}


# ===== AI 调用日志查询 =====

logs_router = APIRouter(prefix="/api/ai-logs", tags=["AI日志"])


@logs_router.get("", response_model=AILogListResponse)
async def list_ai_logs(
    patient_id: str | None = Query(None, description="按患者筛选"),
    medical_record_id: str | None = Query(None, description="按病历筛选"),
    call_type: str | None = Query(None, description="调用类型"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """查询 AI 调用日志"""
    query = select(AILog).where(AILog.doctor_id == current_user.id)

    if patient_id:
        query = query.where(AILog.patient_id == db_str_to_uuid(patient_id))
    if medical_record_id:
        query = query.where(AILog.medical_record_id == medical_record_id)
    if call_type:
        query = query.where(AILog.call_type == call_type)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    query = query.order_by(AILog.created_at.desc()).offset(
        (page - 1) * page_size
    ).limit(page_size)
    result = await db.execute(query)
    logs = result.scalars().all()

    return AILogListResponse(
        items=logs,
        total=total,
        page=page,
        page_size=page_size,
    )
