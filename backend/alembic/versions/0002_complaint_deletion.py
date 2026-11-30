"""Complaint deletion with officer-recorded outcome (converted / not converted).

Idempotent: on a fresh database 0001 already creates these from the current models.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

NEW_COLUMNS = [
    ("outcome", sa.String(16)),
    ("deleted_at", sa.DateTime(timezone=True)),
    ("deleted_by", sa.Uuid()),
    ("deletion_note", sa.Text()),
]


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TYPE complaint_status ADD VALUE IF NOT EXISTS 'deleted'")
    existing = {c["name"] for c in sa.inspect(bind).get_columns("complaints")}
    for name, type_ in NEW_COLUMNS:
        if name not in existing:
            op.add_column("complaints", sa.Column(name, type_, nullable=True))
    if "deleted_by" not in existing and bind.dialect.name == "postgresql":
        op.create_foreign_key("fk_complaints_deleted_by", "complaints", "users", ["deleted_by"], ["id"])
    op.alter_column("complaints", "wrapped_final_dek", nullable=True)


def downgrade() -> None:
    for name, _ in NEW_COLUMNS:
        op.drop_column("complaints", name)
