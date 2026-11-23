"""ลบระบบบัญชีผู้ใช้ (app_user และ user_session)

ระบบเหลือเฉพาะ API ที่ส่วนขยายเรียกใช้ ส่วนขยายไม่มีการเข้าสู่ระบบ
บัญชีผู้ใช้มีไว้สำหรับหน้าเว็บซึ่งถูกเอาออกแล้ว จึงไม่มีเหตุผลต้องเก็บข้อมูลบัญชีต่อ

**upgrade ลบข้อมูลบัญชีทั้งหมดในฐานข้อมูลอย่างถาวร**
downgrade สร้างตารางคืนในโครงสร้างล่าสุด (หลัง a7f2c4e81b03) แต่ได้ตารางว่าง ข้อมูลเดิมไม่กลับมา

Revision ID: e3b9d5f20c17
Revises: a7f2c4e81b03
Create Date: 2026-11-23 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e3b9d5f20c17'
down_revision: Union[str, None] = 'a7f2c4e81b03'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('user_session', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_user_session_user_id'))
        batch_op.drop_index(batch_op.f('ix_user_session_token_hash'))
        batch_op.drop_index(batch_op.f('ix_user_session_expires_at'))
    op.drop_table('user_session')

    with op.batch_alter_table('app_user', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_app_user_email_hash'))
    op.drop_table('app_user')


def downgrade() -> None:
    op.create_table('app_user',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('email_hash', sa.String(length=64), nullable=False),
    sa.Column('email_encrypted', sa.Text(), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=True),
    sa.Column('consent_version', sa.String(length=20), nullable=False),
    sa.Column('consent_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    # ต่อท้ายตามลำดับเดิม (a7f2c4e81b03 เพิ่มคอลัมน์นี้ด้วย ALTER)
    sa.Column('google_linked_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('user_id')
    )
    with op.batch_alter_table('app_user', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_app_user_email_hash'), ['email_hash'], unique=True)

    op.create_table('user_session',
    sa.Column('session_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['app_user.user_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('session_id')
    )
    with op.batch_alter_table('user_session', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_user_session_expires_at'), ['expires_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_user_session_token_hash'), ['token_hash'], unique=True)
        batch_op.create_index(batch_op.f('ix_user_session_user_id'), ['user_id'], unique=False)
