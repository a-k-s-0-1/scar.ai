"""003_durable_state

Adds the three tables the models had but no migration ever created:

* ``session_events``  — the durable broadcast log every finished run replays.
* ``memory_items``    — the entire cross-session long-term memory store.
* ``edge_provenances`` — where each knowledge-graph edge came from.

They were only ever present in databases built by ``Base.metadata.create_all``
(SQLite development), so a PostgreSQL deployment migrated to ``002`` was missing
the event log, all long-term memory and edge provenance. Columns and indexes are
copied from ``app/database/models.py``.

Revision ID: 003_durable_state
Revises: 002_learning_layer
Create Date: 2026-12-02 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "003_durable_state"
down_revision: str | None = "002_learning_layer"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The models use JSON with a JSONB variant on PostgreSQL.
JsonType = sa.JSON().with_variant(JSONB, "postgresql")

# Existing migrations named indexes by hand; the models derive `ix_*` names from
# `index=True`. `alembic check` reports every one of these as drift, so 003 renames
# them here (table, old name, new name, columns) and the downgrade puts them back.
INDEX_REMAP: list[tuple[str, str, str, list[str]]] = [
    ("claim_sources", "idx_claim_sources_claim", "ix_claim_sources_claim_id", ["claim_id"]),
    ("claim_sources", "idx_claim_sources_source", "ix_claim_sources_source_id", ["source_id"]),
    ("claims", "idx_claims_session", "ix_claims_session_id", ["session_id"]),
    ("claims", "idx_claims_session", "ix_claims_predicate", ["predicate"]),
    ("claims", "idx_claims_session", "ix_claims_subject", ["subject"]),
    ("contradictions", "idx_contradictions_session", "ix_contradictions_session_id", ["session_id"]),
    ("contradictions", "idx_contradictions_session", "ix_contradictions_claim_1_id", ["claim_1_id"]),
    ("contradictions", "idx_contradictions_session", "ix_contradictions_claim_2_id", ["claim_2_id"]),
    ("decisions", "idx_decisions_session", "ix_decisions_session_id", ["session_id"]),
    ("knowledge_edges", "idx_edges_session", "ix_knowledge_edges_session_id", ["session_id"]),
    ("knowledge_edges", "idx_edges_session", "ix_knowledge_edges_source_node_id", ["source_node_id"]),
    ("knowledge_edges", "idx_edges_session", "ix_knowledge_edges_target_node_id", ["target_node_id"]),
    ("knowledge_nodes", "idx_nodes_session", "ix_knowledge_nodes_session_id", ["session_id"]),
    ("research_actions", "idx_actions_session", "ix_research_actions_session_id", ["session_id"]),
    ("sources", "idx_sources_hash", "ix_sources_content_hash", ["content_hash"]),
    ("sources", "idx_sources_session", "ix_sources_session_id", ["session_id"]),
]

# The exact 001 index definitions, so downgrade can restore them with the columns
# they originally had (several share a table with a renamed index).
LEGACY_INDEXES: list[tuple[str, str, list[str]]] = [
    ("claim_sources", "idx_claim_sources_claim", ["claim_id"]),
    ("claim_sources", "idx_claim_sources_source", ["source_id"]),
    ("claims", "idx_claims_session", ["session_id"]),
    ("contradictions", "idx_contradictions_session", ["session_id"]),
    ("decisions", "idx_decisions_session", ["session_id"]),
    ("knowledge_edges", "idx_edges_session", ["session_id"]),
    ("knowledge_nodes", "idx_nodes_session", ["session_id"]),
    ("research_actions", "idx_actions_session", ["session_id"]),
    ("sources", "idx_sources_hash", ["content_hash"]),
    ("sources", "idx_sources_session", ["session_id"]),
]

# Indexes the models declare that no migration ever created.
ADDED_INDEXES: list[tuple[str, str, list[str]]] = [
    ("research_sessions", "ix_research_sessions_status", ["status"]),
    ("research_sessions", "ix_research_sessions_user_id", ["user_id"]),
]


def _remap_upgrade() -> None:
    for table, old, _columns in LEGACY_INDEXES:
        op.drop_index(old, table_name=table)
    for table, _old, new, columns in INDEX_REMAP:
        op.create_index(new, table, columns)
    for table, name, columns in ADDED_INDEXES:
        op.create_index(name, table, columns)
    # `users.api_key` was unique in the model but not in the migration.
    op.drop_index("ix_users_api_key", table_name="users")
    op.create_index("ix_users_api_key", "users", ["api_key"], unique=True)


def _remap_downgrade() -> None:
    op.drop_index("ix_users_api_key", table_name="users")
    op.create_index("ix_users_api_key", "users", ["api_key"])
    for table, name, columns in ADDED_INDEXES:
        op.drop_index(name, table_name=table)
    for table, _old, new, _columns in reversed(INDEX_REMAP):
        op.drop_index(new, table_name=table)
    for table, old, columns in LEGACY_INDEXES:
        op.create_index(old, table, columns)


def upgrade() -> None:
    op.create_table(
        "session_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "session_id",
            sa.String(length=36),
            sa.ForeignKey("research_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("iteration", sa.Integer(), nullable=True),
        sa.Column("payload", JsonType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_session_events_session_id", "session_events", ["session_id"])
    op.create_index(
        "idx_session_events_session_seq", "session_events", ["session_id", "seq"]
    )

    op.create_table(
        "memory_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("payload", JsonType, nullable=True),
        sa.Column("importance", sa.Float(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("embedding", JsonType, nullable=True),
        sa.Column("embedding_model", sa.String(length=100), nullable=True),
        sa.Column("source_session_id", sa.String(length=36), nullable=True),
        sa.Column("hits", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_memory_items_kind", "memory_items", ["kind"])
    op.create_index("ix_memory_items_key", "memory_items", ["key"])
    op.create_index("idx_memory_kind_key", "memory_items", ["kind", "key"])

    op.create_table(
        "edge_provenances",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "session_id",
            sa.String(length=36),
            sa.ForeignKey("research_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "edge_id",
            sa.String(length=36),
            sa.ForeignKey("knowledge_edges.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("payload", JsonType, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_edge_provenances_session_id", "edge_provenances", ["session_id"])
    op.create_index("ix_edge_provenances_edge_id", "edge_provenances", ["edge_id"])
    op.create_index(
        "idx_edge_provenance_session_edge",
        "edge_provenances",
        ["session_id", "edge_id"],
    )

    _remap_upgrade()


def downgrade() -> None:
    _remap_downgrade()
    op.drop_table("edge_provenances")
    op.drop_table("memory_items")
    op.drop_table("session_events")
