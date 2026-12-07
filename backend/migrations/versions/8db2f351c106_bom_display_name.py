"""Allow a bill of materials to have a user-assigned display name."""
from alembic import op
import sqlalchemy as sa

revision = "8db2f351c106"
down_revision = "0c2f34a59b71"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("boms", sa.Column("display_name", sa.String(255), nullable=True))


def downgrade():
    op.drop_column("boms", "display_name")
