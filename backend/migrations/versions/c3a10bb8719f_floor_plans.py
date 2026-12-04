"""Store each project's validated floor plan."""
import sqlalchemy as sa
from alembic import op

revision = "c3a10bb8719f"
down_revision = "b184c347a021"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("floor_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("pages", sa.Integer(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )


def downgrade():
    op.drop_table("floor_plans")
