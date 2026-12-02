"""phase2 schema hardening constraints indexes and immutability

Revision ID: c2a7e4b91d03
Revises: 95c6e666277a
Create Date: 2026-12-02 10:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c2a7e4b91d03"
down_revision: str | Sequence[str] | None = "95c6e666277a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply Phase 2 schema hardening: constraints, composite/partial indexes, server defaults, and audit immutability."""
    # 1. Users: drop redundant email/role indexes, add case-insensitive unique email & created_at index
    op.drop_index("idx_users_email", table_name="users")
    op.drop_index("idx_users_role", table_name="users")
    op.create_index("uq_users_email_lower", "users", [sa.text("LOWER(email)")], unique=True)
    op.create_index("idx_users_created_at", "users", ["created_at"], unique=False)
    op.alter_column("users", "role", server_default="user")
    op.alter_column("users", "is_active", server_default=sa.text("true"))
    op.alter_column("users", "created_at", server_default=sa.func.now())
    op.alter_column("users", "updated_at", server_default=sa.func.now())

    # 2. Documents: add integrity constraints, partial active indexes, and department expression index
    op.create_check_constraint("check_documents_file_size_positive", "documents", "file_size > 0")
    op.create_check_constraint("check_documents_chunk_count_non_negative", "documents", "chunk_count IS NULL OR chunk_count >= 0")
    op.create_check_constraint(
        "check_documents_deleted_consistency",
        "documents",
        "(status = 'deleted' AND deleted_at IS NOT NULL) OR (status <> 'deleted' AND deleted_at IS NULL)",
    )
    op.create_index("idx_documents_deleted_at", "documents", ["deleted_at"], unique=False)
    op.create_index(
        "idx_documents_active_status_upload",
        "documents",
        ["status", "upload_ts"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_documents_tags_department",
        "documents",
        [sa.text("(tags ->> 'department')")],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.alter_column("documents", "upload_ts", server_default=sa.func.now())
    op.alter_column("documents", "tags", server_default=sa.text("'{}'::jsonb"))
    op.alter_column("documents", "status", server_default="pending")
    op.alter_column("documents", "created_at", server_default=sa.func.now())
    op.alter_column("documents", "updated_at", server_default=sa.func.now())

    # 3. Chunks: drop redundant idx_chunks_document_id (covered by uq_chunks_doc_chunk_idx), add CHECKs & server_default
    op.drop_index("idx_chunks_document_id", table_name="chunks")
    op.create_check_constraint("check_chunks_index_non_negative", "chunks", "chunk_index >= 0")
    op.create_check_constraint("check_chunks_page_positive", "chunks", "page_number IS NULL OR page_number >= 1")
    op.create_check_constraint("check_chunks_token_non_negative", "chunks", "token_count IS NULL OR token_count >= 0")
    op.alter_column("chunks", "created_at", server_default=sa.func.now())

    # 4. Redaction Logs: CASCADE on chunk deletion, constraints, detected_at & composite indexes
    op.drop_constraint("redaction_logs_chunk_id_fkey", "redaction_logs", type_="foreignkey")
    op.create_foreign_key(
        "redaction_logs_chunk_id_fkey",
        "redaction_logs",
        "chunks",
        ["chunk_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint("check_redaction_confidence_range", "redaction_logs", "confidence_score >= 0 AND confidence_score <= 1")
    op.create_check_constraint(
        "check_redaction_char_span",
        "redaction_logs",
        "(start_char IS NULL AND end_char IS NULL) OR (start_char >= 0 AND end_char > start_char)",
    )
    op.create_index("idx_redaction_logs_detected_at", "redaction_logs", ["detected_at"], unique=False)
    op.create_index("idx_redaction_logs_doc_type", "redaction_logs", ["document_id", "entity_type"], unique=False)
    op.alter_column("redaction_logs", "detected_at", server_default=sa.func.now())

    # 5. Audit Events: FK to users(SET NULL), composite indexes, server defaults, and append-only DB trigger
    op.drop_index("idx_audit_action", table_name="audit_events")
    op.drop_index("idx_audit_actor", table_name="audit_events")
    op.drop_index("idx_audit_success", table_name="audit_events")
    op.create_foreign_key(
        "fk_audit_events_actor_id_users",
        "audit_events",
        "users",
        ["actor_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_audit_actor_ts", "audit_events", ["actor_id", "timestamp"], unique=False)
    op.create_index("idx_audit_action_ts", "audit_events", ["action_type", "timestamp"], unique=False)
    op.create_index(
        "idx_audit_failures",
        "audit_events",
        ["timestamp"],
        unique=False,
        postgresql_where=sa.text("success = false"),
    )
    op.alter_column("audit_events", "timestamp", server_default=sa.func.now())
    op.alter_column("audit_events", "request_metadata", server_default=sa.text("'{}'::jsonb"))
    op.alter_column("audit_events", "response_metadata", server_default=sa.text("'{}'::jsonb"))
    op.alter_column("audit_events", "source_refs", server_default=sa.text("'[]'::jsonb"))
    op.alter_column("audit_events", "success", server_default=sa.text("true"))

    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_audit_event_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events table is append-only; UPDATE and DELETE are prohibited';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_events_immutable
        BEFORE UPDATE OR DELETE ON audit_events
        FOR EACH ROW EXECUTE FUNCTION prevent_audit_event_mutation();
        """
    )


def downgrade() -> None:
    """Revert Phase 2 schema hardening."""
    op.execute("DROP TRIGGER IF EXISTS trg_audit_events_immutable ON audit_events;")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_event_mutation();")

    op.drop_index("idx_audit_failures", table_name="audit_events")
    op.drop_index("idx_audit_action_ts", table_name="audit_events")
    op.drop_index("idx_audit_actor_ts", table_name="audit_events")
    op.drop_constraint("fk_audit_events_actor_id_users", "audit_events", type_="foreignkey")
    op.create_index("idx_audit_success", "audit_events", ["success"], unique=False)
    op.create_index("idx_audit_actor", "audit_events", ["actor_id"], unique=False)
    op.create_index("idx_audit_action", "audit_events", ["action_type"], unique=False)

    op.drop_index("idx_redaction_logs_doc_type", table_name="redaction_logs")
    op.drop_index("idx_redaction_logs_detected_at", table_name="redaction_logs")
    op.drop_constraint("check_redaction_char_span", "redaction_logs", type_="check")
    op.drop_constraint("check_redaction_confidence_range", "redaction_logs", type_="check")
    op.drop_constraint("redaction_logs_chunk_id_fkey", "redaction_logs", type_="foreignkey")
    op.create_foreign_key(
        "redaction_logs_chunk_id_fkey",
        "redaction_logs",
        "chunks",
        ["chunk_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.drop_constraint("check_chunks_token_non_negative", "chunks", type_="check")
    op.drop_constraint("check_chunks_page_positive", "chunks", type_="check")
    op.drop_constraint("check_chunks_index_non_negative", "chunks", type_="check")
    op.create_index("idx_chunks_document_id", "chunks", ["document_id"], unique=False)

    op.drop_index("idx_documents_tags_department", table_name="documents")
    op.drop_index("idx_documents_active_status_upload", table_name="documents")
    op.drop_index("idx_documents_deleted_at", table_name="documents")
    op.drop_constraint("check_documents_deleted_consistency", "documents", type_="check")
    op.drop_constraint("check_documents_chunk_count_non_negative", "documents", type_="check")
    op.drop_constraint("check_documents_file_size_positive", "documents", type_="check")

    op.drop_index("idx_users_created_at", table_name="users")
    op.drop_index("uq_users_email_lower", table_name="users")
    op.create_index("idx_users_role", "users", ["role"], unique=False)
    op.create_index("idx_users_email", "users", ["email"], unique=False)
