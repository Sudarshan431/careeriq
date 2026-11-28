"""richer signup data, recruiter profiles, candidate<->recruiter chat

Revision ID: 0005_profiles_and_chat
Revises: 0004_rag_and_background_tasks
Create Date: 2026-11-24

Adds nullable columns to users/candidates (existing rows remain valid) and
three new tables. No PostgreSQL ENUM types are created or altered.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_profiles_and_chat"
down_revision: Union[str, None] = "0004_rag_and_background_tasks"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("full_name", sa.String(120), nullable=True))
    op.add_column("users", sa.Column("phone", sa.String(30), nullable=True))
    op.add_column("candidates", sa.Column("headline", sa.String(200), nullable=True))
    op.add_column("candidates", sa.Column("desired_role", sa.String(150), nullable=True))
    op.add_column("candidates", sa.Column("linkedin_url", sa.String(300), nullable=True))
    op.add_column("candidates", sa.Column("github_url", sa.String(300), nullable=True))

    op.create_table(
        "recruiter_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("company_name", sa.String(200), nullable=False),
        sa.Column("designation", sa.String(150), nullable=True),
        sa.Column("company_website", sa.String(300), nullable=True),
        sa.Column("industry", sa.String(120), nullable=True),
        sa.Column("company_size", sa.String(50), nullable=True),
        sa.Column("location", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "chat_threads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recruiter_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("candidate_id", "recruiter_user_id", name="uq_chat_thread_pair"),
    )
    op.create_index("ix_chat_threads_candidate_id", "chat_threads", ["candidate_id"])
    op.create_index("ix_chat_threads_recruiter_user_id", "chat_threads", ["recruiter_user_id"])

    op.create_table(
        "chat_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chat_threads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_chat_messages_thread_created", "chat_messages", ["thread_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_chat_messages_thread_created", table_name="chat_messages")
    op.drop_table("chat_messages")
    op.drop_index("ix_chat_threads_recruiter_user_id", table_name="chat_threads")
    op.drop_index("ix_chat_threads_candidate_id", table_name="chat_threads")
    op.drop_table("chat_threads")
    op.drop_table("recruiter_profiles")
    for col in ("github_url", "linkedin_url", "desired_role", "headline"):
        op.drop_column("candidates", col)
    op.drop_column("users", "phone")
    op.drop_column("users", "full_name")
