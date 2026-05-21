"""初始迁移 - 创建所有表

Revision ID: 001_initial
Revises: None
Create Date: 2026-05-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '001_initial'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # users
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('phone', sa.String(20), unique=True, index=True, nullable=False),
        sa.Column('name', sa.String(50), nullable=False),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('hospital', sa.String(200), nullable=True),
        sa.Column('department', sa.String(100), nullable=True),
        sa.Column('title', sa.String(50), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # patients
    op.create_table(
        'patients',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('doctor_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('name', sa.String(50), nullable=False),
        sa.Column('gender', sa.String(10), nullable=False),
        sa.Column('date_of_birth', sa.Date(), nullable=True),
        sa.Column('id_number', sa.String(100), nullable=True),
        sa.Column('phone', sa.String(20), nullable=True),
        sa.Column('blood_type', sa.String(5), nullable=True),
        sa.Column('allergies', postgresql.JSONB(), nullable=True),
        sa.Column('medical_history', postgresql.JSONB(), nullable=True),
        sa.Column('tags', postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # medical_records
    op.create_table(
        'medical_records',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('patient_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('patients.id'), nullable=False, index=True),
        sa.Column('doctor_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('parent_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('medical_records.id'), nullable=True),
        sa.Column('record_type', sa.String(50), nullable=False),
        sa.Column('status', sa.String(20), server_default='draft'),
        sa.Column('chief_complaint', sa.Text(), nullable=True),
        sa.Column('present_illness', sa.Text(), nullable=True),
        sa.Column('past_history', sa.Text(), nullable=True),
        sa.Column('physical_exam', sa.Text(), nullable=True),
        sa.Column('diagnosis', postgresql.JSONB(), nullable=True),
        sa.Column('treatment', postgresql.JSONB(), nullable=True),
        sa.Column('admission_status', sa.String(50), nullable=True),
        sa.Column('content', sa.Text(), nullable=True),
        sa.Column('ai_generated', sa.Boolean(), server_default=sa.text('false')),
        sa.Column('ai_confidence', sa.Float(), nullable=True),
        sa.Column('ai_warnings', postgresql.JSONB(), nullable=True),
        sa.Column('record_time', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # examinations
    op.create_table(
        'examinations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('patient_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('patients.id'), nullable=False, index=True),
        sa.Column('medical_record_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('medical_records.id'), nullable=True, index=True),
        sa.Column('exam_type', sa.String(50), nullable=False),
        sa.Column('exam_part', sa.String(100), nullable=True),
        sa.Column('findings', sa.Text(), nullable=True),
        sa.Column('impression', sa.Text(), nullable=True),
        sa.Column('image_urls', postgresql.ARRAY(sa.String()), nullable=True),
        sa.Column('exam_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # lab_results
    op.create_table(
        'lab_results',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('patient_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('patients.id'), nullable=False, index=True),
        sa.Column('medical_record_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('medical_records.id'), nullable=True, index=True),
        sa.Column('test_name', sa.String(100), nullable=False),
        sa.Column('result_value', sa.String(50), nullable=False),
        sa.Column('unit', sa.String(20), nullable=True),
        sa.Column('reference_range', sa.String(100), nullable=True),
        sa.Column('is_abnormal', sa.Boolean(), server_default=sa.text('false')),
        sa.Column('abnormal_flag', sa.String(5), nullable=True),
        sa.Column('test_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ai_logs
    op.create_table(
        'ai_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('doctor_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id'), nullable=True, index=True),
        sa.Column('patient_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('patients.id'), nullable=True, index=True),
        sa.Column('medical_record_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('medical_records.id'), nullable=True, index=True),
        sa.Column('call_type', sa.String(50), nullable=False),
        sa.Column('model', sa.String(50), server_default='deepseek-chat'),
        sa.Column('prompt', sa.Text(), nullable=False),
        sa.Column('response', sa.Text(), nullable=True),
        sa.Column('prompt_tokens', sa.Integer(), nullable=True),
        sa.Column('completion_tokens', sa.Integer(), nullable=True),
        sa.Column('total_tokens', sa.Integer(), nullable=True),
        sa.Column('cost', sa.Float(), nullable=True),
        sa.Column('duration_ms', sa.Integer(), nullable=True),
        sa.Column('success', sa.Boolean(), server_default=sa.text('true')),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table('ai_logs')
    op.drop_table('lab_results')
    op.drop_table('examinations')
    op.drop_table('medical_records')
    op.drop_table('patients')
    op.drop_table('users')
