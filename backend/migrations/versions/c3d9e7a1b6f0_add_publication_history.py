"""add publication history and acquisition publication fields

Revision ID: c3d9e7a1b6f0
Revises: b7f4c0a1d9e2
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "c3d9e7a1b6f0"
down_revision: Union[str, Sequence[str], None] = "b7f4c0a1d9e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE acquisition_submissions SET status = 'pending' WHERE status = 'submitted'")
    op.execute("UPDATE acquisition_submissions SET status = 'needs_review' WHERE status = 'under_review'")
    op.drop_constraint("ck_acquisition_status", "acquisition_submissions", type_="check")
    op.create_check_constraint("ck_acquisition_status", "acquisition_submissions", "status IN ('draft', 'pending', 'verified', 'needs_review', 'rejected')")
    op.drop_constraint("ck_verification_decision", "verification_events", type_="check")
    op.create_check_constraint("ck_verification_decision", "verification_events", "decision IN ('needs_review', 'verified', 'rejected')")
    op.add_column("acquisition_submissions", sa.Column("published_by", sa.Integer(), nullable=True))
    op.add_column("acquisition_submissions", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("acquisition_submissions", sa.Column("published_entity_id", sa.Integer(), nullable=True))
    op.add_column("acquisition_submissions", sa.Column("published_entity_type", sa.String(length=30), nullable=True))
    op.create_foreign_key("fk_acquisition_published_by", "acquisition_submissions", "users", ["published_by"], ["id"], ondelete="RESTRICT")
    op.create_table(
        "publication_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("submission_id", sa.Integer(), nullable=False),
        sa.Column("publisher_id", sa.Integer(), nullable=False),
        sa.Column("entity_type", sa.String(length=30), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["submission_id"], ["acquisition_submissions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["publisher_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("idx_publication_events_submission", "publication_events", ["submission_id"])


def downgrade() -> None:
    op.drop_index("idx_publication_events_submission", table_name="publication_events")
    op.drop_table("publication_events")
    op.drop_constraint("fk_acquisition_published_by", "acquisition_submissions", type_="foreignkey")
    op.drop_column("acquisition_submissions", "published_entity_type")
    op.drop_column("acquisition_submissions", "published_entity_id")
    op.drop_column("acquisition_submissions", "published_at")
    op.drop_column("acquisition_submissions", "published_by")
    op.drop_constraint("ck_verification_decision", "verification_events", type_="check")
    op.create_check_constraint("ck_verification_decision", "verification_events", "decision IN ('under_review', 'verified', 'rejected', 'superseded')")
    op.drop_constraint("ck_acquisition_status", "acquisition_submissions", type_="check")
    op.create_check_constraint("ck_acquisition_status", "acquisition_submissions", "status IN ('submitted', 'under_review', 'verified', 'rejected', 'superseded')")
