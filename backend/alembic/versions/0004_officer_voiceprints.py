"""Officer voiceprints for automatic speaker detection.

Idempotent: on a fresh database 0001 already creates this table from the current models.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

from app.db.base import Blob

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "officer_voiceprints" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "officer_voiceprints",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("wrapped_dek", Blob, nullable=False),
        sa.Column("embedding_enc", Blob, nullable=False),
        sa.Column("model_name", sa.String(64), nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("officer_voiceprints")
