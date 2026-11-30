"""Conversation turns: speaker, spoken language and conversion checks on transcript segments.

Idempotent: on a fresh database 0001 already creates these from the current models.

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

from app.db.base import JSONType

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TYPE draft_source ADD VALUE IF NOT EXISTS 'ai_incorporated'")
        op.execute("ALTER TYPE draft_source ADD VALUE IF NOT EXISTS 'ai_check'")
    existing = {c["name"] for c in sa.inspect(bind).get_columns("transcript_segments")}
    if "speaker" not in existing:
        op.add_column("transcript_segments", sa.Column("speaker", sa.String(16), nullable=False,
                                                       server_default="complainant"))
    if "spoken_language" not in existing:
        op.add_column("transcript_segments", sa.Column("spoken_language", sa.String(8), nullable=True))
    if "flags" not in existing:
        op.add_column("transcript_segments", sa.Column("flags", JSONType, nullable=True))


def downgrade() -> None:
    for col in ("flags", "spoken_language", "speaker"):
        op.drop_column("transcript_segments", col)
