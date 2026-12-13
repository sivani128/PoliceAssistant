"""Statement language detected from the conversation (no language screen).

Idempotent: on a fresh database 0001 already creates these columns from the current models.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

from app.db.base import JSONType

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("complaints")}
    if "language_auto" not in cols:
        op.add_column("complaints", sa.Column("language_auto", sa.Boolean(), nullable=False, server_default=sa.false()))
    if "language_votes" not in cols:
        op.add_column("complaints", sa.Column("language_votes", JSONType, nullable=True))


def downgrade() -> None:
    op.drop_column("complaints", "language_votes")
    op.drop_column("complaints", "language_auto")
