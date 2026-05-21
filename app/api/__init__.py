"""API 路由汇总"""

from app.api.auth import router as auth_router
from app.api.patients import router as patients_router
from app.api.medical_records import router as records_router, exam_router, logs_router

routers = [auth_router, patients_router, records_router, exam_router, logs_router]
