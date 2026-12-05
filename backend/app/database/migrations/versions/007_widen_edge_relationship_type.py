"""007_widen_edge_relationship_type

Widens ``knowledge_edges.relationship_type`` from ``VARCHAR(100)`` to ``TEXT``.

The column stores free-text relationship phrases produced by the LLM extractor.
Real research sessions produced values longer than 100 characters, which made the
Postgres insert fail. ``TEXT`` removes the arbitrary cap. On Postgres this is a
metadata-only change and does not rewrite the table.

Revision ID: 007_widen_edge_relationship_type
Revises: 006_training_event_global_once
Create Date: 2026-12-05 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "007_widen_edge_relationship_type"
down_revision: str | None = "006_training_event_global_once"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("knowledge_edges") as batch:
        batch.alter_column(
            "relationship_type",
            existing_type=sa.String(length=100),
            type_=sa.Text(),
            existing_nullable=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("knowledge_edges") as batch:
        batch.alter_column(
            "relationship_type",
            existing_type=sa.Text(),
            type_=sa.String(length=100),
            existing_nullable=True,
        )
