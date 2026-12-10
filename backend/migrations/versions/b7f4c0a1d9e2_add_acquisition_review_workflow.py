"""add acquisition and verification workflow

Revision ID: b7f4c0a1d9e2
Revises: c2397ed7af93
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7f4c0a1d9e2"
down_revision: Union[str, Sequence[str], None] = "c2397ed7af93"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "acquisition_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("entity_type", sa.String(length=30), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("source_reference", sa.String(length=255), nullable=True),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("collector_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default="submitted", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("entity_type IN ('stop', 'route', 'transfer')", name="ck_acquisition_entity_type"),
        sa.CheckConstraint("status IN ('submitted', 'under_review', 'verified', 'rejected', 'superseded')", name="ck_acquisition_status"),
        sa.ForeignKeyConstraint(["collector_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("idx_acquisition_submissions_status", "acquisition_submissions", ["status"])

    op.create_table(
        "verification_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("submission_id", sa.Integer(), nullable=False),
        sa.Column("reviewer_id", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(length=30), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("decision IN ('under_review', 'verified', 'rejected', 'superseded')", name="ck_verification_decision"),
        sa.ForeignKeyConstraint(["submission_id"], ["acquisition_submissions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("idx_verification_events_submission", "verification_events", ["submission_id"])


def downgrade() -> None:
    op.drop_index("idx_verification_events_submission", table_name="verification_events")
    op.drop_table("verification_events")
    op.drop_index("idx_acquisition_submissions_status", table_name="acquisition_submissions")
    op.drop_table("acquisition_submissions")
