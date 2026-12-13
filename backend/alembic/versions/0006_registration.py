"""Place and time the complaint was registered.

Idempotent: on a fresh database 0001 already creates these columns from the current models.

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("complaints")}
    if "registered_place" not in cols:
        op.add_column("complaints", sa.Column("registered_place", sa.String(300), nullable=True))
    if "registered_at" not in cols:
        op.add_column("complaints", sa.Column("registered_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("complaints", "registered_at")
    op.drop_column("complaints", "registered_place")
