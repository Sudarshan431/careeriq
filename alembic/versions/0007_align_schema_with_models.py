"""align older tables with the ORM models (NOT NULL columns, unique email index)

Revision ID: 0007_align_schema_with_models
Revises: 0006_auth_hardening
Create Date: 2026-11-28

`alembic check` reported drift between the models and migrations 0001-0004: columns the models declare NOT NULL
(timestamps, statuses, JSON lists...) were created nullable, and users.email had both a UNIQUE constraint and a
non-unique index. Existing NULLs are first backfilled with the column's own server default, so this is safe on
populated databases. Uniqueness of users.email is never dropped: the unique index is created before the old
constraint is removed.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_align_schema_with_models"
down_revision: Union[str, None] = "0006_auth_hardening"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NOT_NULL_COLUMNS = [
    ("applications", "status"), ("applications", "applied_at"),
    ("assistant_conversations", "created_at"), ("assistant_conversations", "updated_at"),
    ("assistant_messages", "created_at"),
    ("background_tasks", "payload"), ("background_tasks", "retry_count"), ("background_tasks", "created_at"),
    ("candidate_skills", "source"),
    ("candidates", "created_at"), ("candidates", "updated_at"),
    ("jobs", "created_at"), ("jobs", "updated_at"),
    ("knowledge_chunks", "created_at"),
    ("knowledge_documents", "doc_metadata"), ("knowledge_documents", "created_at"), ("knowledge_documents", "updated_at"),
    ("learning_plan_items", "prerequisite_skills"), ("learning_plan_items", "suggested_resource_types"), ("learning_plan_items", "is_completed"),
    ("learning_plans", "strengths"), ("learning_plans", "created_at"), ("learning_plans", "updated_at"),
    ("matching_results", "created_at"),
    ("model_versions", "is_active"), ("model_versions", "created_at"),
    ("recommendations", "created_at"),
    ("resumes", "processing_status"), ("resumes", "uploaded_at"),
    ("skill_gaps", "matched_skills"), ("skill_gaps", "partially_matched_skills"),
    ("skill_gaps", "critical_missing_skills"), ("skill_gaps", "optional_missing_skills"),
    ("users", "created_at"), ("users", "updated_at"),
]


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    for table, column in NOT_NULL_COLUMNS:
        col = next(c for c in insp.get_columns(table) if c["name"] == column)
        if col["nullable"] is False:
            continue
        default = col.get("default")
        if default:  # the server default is itself a valid SQL expression, e.g. now(), 'APPLIED'::character varying
            op.execute(f'UPDATE "{table}" SET "{column}" = {default} WHERE "{column}" IS NULL')
        op.alter_column(table, column, existing_type=col["type"], nullable=False)

    op.drop_index("ix_users_email", table_name="users")
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.drop_constraint("users_email_key", "users", type_="unique")


def downgrade() -> None:
    op.create_unique_constraint("users_email_key", "users", ["email"])
    op.drop_index("ix_users_email", table_name="users")
    op.create_index("ix_users_email", "users", ["email"], unique=False)
    insp = sa.inspect(op.get_bind())
    for table, column in NOT_NULL_COLUMNS:
        col = next(c for c in insp.get_columns(table) if c["name"] == column)
        op.alter_column(table, column, existing_type=col["type"], nullable=True)
