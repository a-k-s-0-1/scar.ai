"""006_training_event_global_once

Makes a global-scope training fold happen once per session.

``idx_training_event_session_scope`` (migration 005) is unique on
``(session_id, scope, owner_user_id)``. SQL treats NULLs as distinct, so global rows,
whose ``owner_user_id`` is NULL, were never de-duplicated by it. This partial unique
index covers exactly those rows, so a repeated global fold is refused by the database
rather than only by application code.

Revision ID: 006_training_event_global_once
Revises: 005_learning_ownership
Create Date: 2026-12-05 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "006_training_event_global_once"
down_revision: str | None = "005_learning_ownership"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX = "idx_training_event_global_once"


def upgrade() -> None:
    op.create_index(
        INDEX,
        "rl_training_events",
        ["session_id", "scope"],
        unique=True,
        sqlite_where=sa.text("owner_user_id IS NULL"),
        postgresql_where=sa.text("owner_user_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(INDEX, table_name="rl_training_events")
