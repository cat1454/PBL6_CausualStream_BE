"""Store Live v2 scene summaries on their analysis windows."""

import sqlalchemy as sa

from alembic import op

revision = "0015_edge_scene_summaries"
down_revision = "0014_edge_evidence_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("analysis_windows", sa.Column("summary_text", sa.Text(), nullable=True))
    op.add_column("analysis_windows", sa.Column("summary_people", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("analysis_windows") as batch:
        batch.drop_column("summary_people")
        batch.drop_column("summary_text")
