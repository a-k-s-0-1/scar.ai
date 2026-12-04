"""005_learning_ownership

Gives the learning layer an owner.

Long-term memory was one global store, so two accounts researching the same topic
overwrote each other's knowledge and every account could read everyone else's. This
migration adds the owner column (nullable, additive), the scope columns that let one
``rl_policies`` table hold both a per-user model and the shared global model, and the
marker table that makes incremental training idempotent.

A transition's owner is its session's owner (``research_sessions.user_id``), so no
duplicate column is added: per-user training joins the session. Existing memory rows
are backfilled from their source session; anything un-attributable keeps
``user_id IS NULL`` and stays service-only, exactly like legacy research sessions.

Revision ID: 005_learning_ownership
Revises: 004_accounts_and_billing
Create Date: 2026-12-04 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "005_learning_ownership"
down_revision: str | None = "004_accounts_and_billing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("memory_items") as batch:
        batch.add_column(sa.Column("user_id", sa.String(length=36), nullable=True))
        batch.create_foreign_key(
            "fk_memory_items_user_id",
            "users",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_index("idx_memory_owner_kind_key", ["user_id", "kind", "key"])

    with op.batch_alter_table("rl_policies") as batch:
        batch.add_column(
            sa.Column(
                "scope",
                sa.String(length=10),
                nullable=False,
                server_default="global",
            )
        )
        batch.add_column(
            sa.Column("owner_user_id", sa.String(length=36), nullable=True)
        )
        batch.create_foreign_key(
            "fk_rl_policies_owner_user_id",
            "users",
            ["owner_user_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_index(
            "idx_policy_scope_owner_active", ["scope", "owner_user_id", "active"]
        )
    # The default existed only to populate pre-existing rows. The model declares a
    # Python-side default, so the migrated schema must not keep one.
    with op.batch_alter_table("rl_policies") as batch:
        batch.alter_column("scope", server_default=None)

    op.create_table(
        "rl_training_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "session_id",
            sa.String(length=36),
            sa.ForeignKey("research_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scope", sa.String(length=10), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "idx_training_event_session_scope",
        "rl_training_events",
        ["session_id", "scope", "owner_user_id"],
        unique=True,
    )

    op.execute(
        "UPDATE memory_items SET user_id = ("
        "SELECT rs.user_id FROM research_sessions rs "
        "WHERE rs.id = memory_items.source_session_id"
        ") WHERE user_id IS NULL"
    )


def downgrade() -> None:
    op.drop_table("rl_training_events")

    with op.batch_alter_table("rl_policies") as batch:
        batch.drop_index("idx_policy_scope_owner_active")
        batch.drop_column("owner_user_id")
        batch.drop_column("scope")

    with op.batch_alter_table("memory_items") as batch:
        batch.drop_index("idx_memory_owner_kind_key")
        batch.drop_column("user_id")
