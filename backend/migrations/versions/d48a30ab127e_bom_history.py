"""Archive generated bills and their reference drawings."""
import sqlalchemy as sa
from alembic import op

revision = "d48a30ab127e"
down_revision = "c3a10bb8719f"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("boms",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("project_name", sa.String(120), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("pages", sa.Integer(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("rows", sa.JSON(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_index("ix_boms_owner_id", "boms", ["owner_id"])


def downgrade():
    op.drop_table("boms")
