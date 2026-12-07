"""Store authentication families and hashed refresh token history (timestamps in UTC)."""
import sqlalchemy as sa
from alembic import op

revision = "e73204b28f51"
down_revision = "d48a30ab127e"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("auth_sessions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("last_activity_at", sa.DateTime, nullable=False, index=True),
        sa.Column("revoked_at", sa.DateTime))
    op.create_table("refresh_tokens",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("family_id", sa.Uuid, sa.ForeignKey("auth_sessions.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("digest", sa.String(64), nullable=False, unique=True),
        sa.Column("issued_at", sa.DateTime, nullable=False),
        sa.Column("expires_at", sa.DateTime, nullable=False, index=True),
        sa.Column("consumed_at", sa.DateTime),
        sa.Column("successor_id", sa.Uuid))


def downgrade():
    op.drop_table("refresh_tokens")
    op.drop_table("auth_sessions")
