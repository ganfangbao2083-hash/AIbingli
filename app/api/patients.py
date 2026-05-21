"""患者管理 API"""

import uuid as _uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Patient, User, AILog, LabResult, Examination, MedicalRecord
from app.middleware.auth import get_current_user
from app.schemas.patient import (
    PatientCreate,
    PatientUpdate,
    PatientResponse,
    PatientListResponse,
)

router = APIRouter(prefix="/api/patients", tags=["患者管理"])


@router.post("", response_model=PatientResponse, status_code=status.HTTP_201_CREATED)
async def create_patient(
    data: PatientCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """新增患者"""
    patient = Patient(doctor_id=current_user.id, **data.model_dump())
    db.add(patient)
    await db.commit()
    await db.refresh(patient)
    return patient


@router.get("", response_model=PatientListResponse)
async def list_patients(
    keyword: str | None = Query(None, description="搜索姓名/手机号"),
    tag: str | None = Query(None, description="按标签筛选"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """患者列表"""
    query = select(Patient).where(Patient.doctor_id == current_user.id)

    if keyword:
        query = query.where(
            Patient.name.ilike(f"%{keyword}%")
            | Patient.phone.ilike(f"%{keyword}%")
        )
    if tag:
        query = query.where(Patient.tags.any(tag))

    # 总数
    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    # 分页
    query = query.order_by(Patient.created_at.desc()).offset(
        (page - 1) * page_size
    ).limit(page_size)
    result = await db.execute(query)
    patients = result.scalars().all()

    return PatientListResponse(
        items=patients,
        total=total,
        page=page,
        page_size=page_size,
    )


def parse_uuid(s: str) -> _uuid.UUID | None:
    """Safe UUID parsing — removes all quotes/whitespace then parses."""
    try:
        cleaned = s.strip().replace("'", "").replace('"', "")
        return _uuid.UUID(str(cleaned))
    except (ValueError, AttributeError):
        return None


@router.get("/{patient_id}", response_model=PatientResponse)
async def get_patient(
    patient_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """患者详情"""
    pid = parse_uuid(patient_id)
    if not pid:
        raise HTTPException(status_code=404, detail="患者不存在")
    patient = (await db.execute(select(Patient).where(Patient.id == str(pid)))).scalar_one_or_none()
    if not patient or patient.doctor_id != current_user.id:
        raise HTTPException(status_code=404, detail="患者不存在")
    return patient


@router.put("/{patient_id}", response_model=PatientResponse)
async def update_patient(
    patient_id: str,
    data: PatientUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新患者信息"""
    pid = parse_uuid(patient_id)
    if not pid:
        raise HTTPException(status_code=404, detail="患者不存在")
    patient = (await db.execute(select(Patient).where(Patient.id == str(pid)))).scalar_one_or_none()
    if not patient or patient.doctor_id != current_user.id:
        raise HTTPException(status_code=404, detail="患者不存在")

    for key, val in data.model_dump(exclude_unset=True).items():
        setattr(patient, key, val)
    await db.commit()
    await db.refresh(patient)
    return patient


@router.delete("/{patient_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_patient(
    patient_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除患者（级联删除关联的病历、检查、检验、AI日志）"""
    pid = parse_uuid(patient_id)
    if not pid:
        raise HTTPException(status_code=404, detail="患者不存在")
    patient = (await db.execute(select(Patient).where(Patient.id == str(pid)))).scalar_one_or_none()
    if not patient or patient.doctor_id != current_user.id:
        raise HTTPException(status_code=404, detail="患者不存在")

    # 先删子记录（使用批量 DELETE 避免 N+1）
    for model in [MedicalRecord, LabResult, Examination, AILog]:
        await db.execute(
            delete(model).where(model.patient_id == str(pid))
        )

    await db.delete(patient)
    await db.commit()
