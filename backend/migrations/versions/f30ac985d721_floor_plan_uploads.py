"""Record completed upload attempts so browser retries can recover their outcome."""
import sqlalchemy as sa
from alembic import op

revision = "f30ac985d721"
down_revision = "e73204b28f51"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("floor_plan_uploads",
        sa.Column("project_id", sa.Uuid, sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("upload_id", sa.Uuid, primary_key=True),
        sa.Column("error", sa.Text),
        sa.Column("status", sa.Integer, nullable=False))


def downgrade():
    op.drop_table("floor_plan_uploads")
