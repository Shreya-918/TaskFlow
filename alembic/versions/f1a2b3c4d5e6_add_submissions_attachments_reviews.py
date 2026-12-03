"""add versioned submissions, attachments and reviews

Revision ID: f1a2b3c4d5e6
Revises: b7f3c1a2d9e4
Create Date: 2026-12-03 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "b7f3c1a2d9e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    table_names = set(inspector.get_table_names())

    if "task_submissions" not in table_names:
        op.create_table(
            "task_submissions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("task_id", sa.Integer(), nullable=False),
            sa.Column("intern_id", sa.Integer(), nullable=False),
            sa.Column("work_summary", sa.Text(), nullable=False),
            sa.Column("deliverables", sa.Text(), nullable=False),
            sa.Column("github_url", sa.String(length=500), nullable=True),
            sa.Column("additional_notes", sa.Text(), nullable=True),
            sa.Column(
                "submitted_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["intern_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_task_submissions_id"), "task_submissions", ["id"], unique=False
        )
        op.create_index(
            op.f("ix_task_submissions_task_id"),
            "task_submissions",
            ["task_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_task_submissions_intern_id"),
            "task_submissions",
            ["intern_id"],
            unique=False,
        )

    if "task_attachments" not in table_names:
        op.create_table(
            "task_attachments",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("submission_id", sa.Integer(), nullable=False),
            sa.Column("uploaded_by", sa.Integer(), nullable=False),
            sa.Column("original_filename", sa.String(length=255), nullable=False),
            sa.Column("storage_path", sa.String(length=500), nullable=False),
            sa.Column("content_type", sa.String(length=100), nullable=True),
            sa.Column("file_size", sa.Integer(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["submission_id"], ["task_submissions.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_task_attachments_id"), "task_attachments", ["id"], unique=False
        )
        op.create_index(
            op.f("ix_task_attachments_submission_id"),
            "task_attachments",
            ["submission_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_task_attachments_uploaded_by"),
            "task_attachments",
            ["uploaded_by"],
            unique=False,
        )

    if "task_reviews" not in table_names:
        op.create_table(
            "task_reviews",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("task_id", sa.Integer(), nullable=False),
            sa.Column("submission_id", sa.Integer(), nullable=True),
            sa.Column("reviewer_id", sa.Integer(), nullable=False),
            sa.Column("action", sa.String(length=30), nullable=False),
            sa.Column("feedback", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["submission_id"], ["task_submissions.id"], ondelete="SET NULL"
            ),
            sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_task_reviews_id"), "task_reviews", ["id"], unique=False
        )
        op.create_index(
            op.f("ix_task_reviews_task_id"), "task_reviews", ["task_id"], unique=False
        )
        op.create_index(
            op.f("ix_task_reviews_submission_id"),
            "task_reviews",
            ["submission_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_task_reviews_reviewer_id"),
            "task_reviews",
            ["reviewer_id"],
            unique=False,
        )

    history_columns = {
        column["name"] for column in inspector.get_columns("task_history")
    }

    if "submission_id" not in history_columns:
        op.add_column(
            "task_history",
            sa.Column("submission_id", sa.Integer(), nullable=True),
        )
        op.create_foreign_key(
            "fk_task_history_submission_id",
            "task_history",
            "task_submissions",
            ["submission_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.create_index(
            op.f("ix_task_history_submission_id"),
            "task_history",
            ["submission_id"],
            unique=False,
        )

    # Preserve the latest submission already stored on tasks, if any.
    op.execute(
        """
        INSERT INTO task_submissions (
            task_id,
            intern_id,
            work_summary,
            deliverables,
            github_url,
            submitted_at
        )
        SELECT
            t.id,
            t.assigned_to,
            t.submission_text,
            'Not recorded before submission history was introduced.',
            t.submission_url,
            COALESCE(t.submitted_at, now())
        FROM tasks t
        WHERE
            t.submission_text IS NOT NULL
            AND t.assigned_to IS NOT NULL
            AND NOT EXISTS (
                SELECT 1 FROM task_submissions ts WHERE ts.task_id = t.id
            )
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    history_columns = {
        column["name"] for column in inspector.get_columns("task_history")
    }

    if "submission_id" in history_columns:
        op.drop_index(
            op.f("ix_task_history_submission_id"), table_name="task_history"
        )
        op.drop_constraint(
            "fk_task_history_submission_id", "task_history", type_="foreignkey"
        )
        op.drop_column("task_history", "submission_id")

    if "task_reviews" in inspector.get_table_names():
        op.drop_index(op.f("ix_task_reviews_reviewer_id"), table_name="task_reviews")
        op.drop_index(
            op.f("ix_task_reviews_submission_id"), table_name="task_reviews"
        )
        op.drop_index(op.f("ix_task_reviews_task_id"), table_name="task_reviews")
        op.drop_index(op.f("ix_task_reviews_id"), table_name="task_reviews")
        op.drop_table("task_reviews")

    if "task_attachments" in inspector.get_table_names():
        op.drop_index(
            op.f("ix_task_attachments_uploaded_by"), table_name="task_attachments"
        )
        op.drop_index(
            op.f("ix_task_attachments_submission_id"), table_name="task_attachments"
        )
        op.drop_index(op.f("ix_task_attachments_id"), table_name="task_attachments")
        op.drop_table("task_attachments")

    if "task_submissions" in inspector.get_table_names():
        op.drop_index(
            op.f("ix_task_submissions_intern_id"), table_name="task_submissions"
        )
        op.drop_index(
            op.f("ix_task_submissions_task_id"), table_name="task_submissions"
        )
        op.drop_index(op.f("ix_task_submissions_id"), table_name="task_submissions")
        op.drop_table("task_submissions")
