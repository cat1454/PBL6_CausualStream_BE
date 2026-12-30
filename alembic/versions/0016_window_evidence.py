"""Store recognition times and allow one image per intersecting window."""

import sqlalchemy as sa
from alembic import op

revision = "0016_window_evidence"
down_revision = "0015_edge_scene_summaries"
branch_labels = None
depends_on = None


def _slot_constraint(condition: str) -> None:
    with op.batch_alter_table("evidence_images") as batch:
        batch.drop_constraint("ck_evidence_images_slot", type_="check")
        batch.create_check_constraint("ck_evidence_images_slot", condition)


def upgrade() -> None:
    _slot_constraint("slot >= 1")
    op.add_column("action_events", sa.Column("recognition_ms", sa.JSON(), nullable=True))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM evidence_images WHERE slot > 3")):
        raise RuntimeError("Archive evidence beyond slot 3 before downgrading.")
    _slot_constraint("slot BETWEEN 1 AND 3")
    op.drop_column("action_events", "recognition_ms")
