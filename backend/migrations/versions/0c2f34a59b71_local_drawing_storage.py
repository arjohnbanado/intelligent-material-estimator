"""Export and verify private drawing files before removing database blobs."""
import sqlalchemy as sa
from alembic import op

from services import drawing_storage

revision = "0c2f34a59b71"
down_revision = "f30ac985d721"
branch_labels = None
depends_on = None

TABLES = (("floor_plans", "floor-plans"), ("boms", "bom-references"))


def upgrade():
    conn = op.get_bind()
    conn.execute(sa.text("LOCK TABLE floor_plans, boms IN ACCESS EXCLUSIVE MODE"))
    for name, purpose in TABLES:
        op.add_column(name, sa.Column("storage_key", sa.String(255)))
        table = sa.table(name, *(sa.column(c) for c in ("id", "project_id", "filename", "content", "storage_key")))
        with conn.execute(sa.select(table.c.id, table.c.project_id, table.c.filename, table.c.content)
                          .execution_options(yield_per=1)) as records:
            for row in records:
                key = drawing_storage.object_key(purpose, row.project_id, row.id, row.filename)
                data = bytes(row.content)
                drawing_storage.write(key, data)
                if drawing_storage.read(key) != data:
                    raise RuntimeError(f"Drawing verification failed for {key}")
                conn.execute(table.update().where(table.c.id == row.id).values(storage_key=key))
        op.alter_column(name, "storage_key", nullable=False)
        op.create_unique_constraint(f"uq_{name}_storage_key", name, ["storage_key"])
        op.drop_column(name, "content")


def downgrade():
    conn = op.get_bind()
    conn.execute(sa.text("LOCK TABLE floor_plans, boms IN ACCESS EXCLUSIVE MODE"))
    for name, _ in TABLES:
        op.add_column(name, sa.Column("content", sa.LargeBinary))
        table = sa.table(name, sa.column("id"), sa.column("storage_key"), sa.column("content", sa.LargeBinary))
        for row in conn.execute(sa.select(table.c.id, table.c.storage_key)):
            conn.execute(table.update().where(table.c.id == row.id).values(content=drawing_storage.read(row.storage_key)))
        op.alter_column(name, "content", nullable=False)
        op.drop_column(name, "storage_key")
