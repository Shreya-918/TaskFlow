"""add task submissions, review fields and task history

Revision ID: b7f3c1a2d9e4
Revises: 9c8989da2e31
Create Date: 2026-12-03 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b7f3c1a2d9e4"
down_revision: Union[str, Sequence[str], None] = "9c8989da2e31"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    task_columns = {column["name"] for column in inspector.get_columns("tasks")}

    if "submission_text" not in task_columns:
        op.add_column("tasks", sa.Column("submission_text", sa.Text(), nullable=True))
    if "submission_url" not in task_columns:
        op.add_column(
            "tasks",
            sa.Column("submission_url", sa.String(length=500), nullable=True),
        )
    if "submitted_at" not in task_columns:
        op.add_column(
            "tasks",
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "review_feedback" not in task_columns:
        op.add_column("tasks", sa.Column("review_feedback", sa.Text(), nullable=True))
    if "reviewed_at" not in task_columns:
        op.add_column(
            "tasks",
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "reviewed_by" not in task_columns:
        op.add_column("tasks", sa.Column("reviewed_by", sa.Integer(), nullable=True))
        op.create_foreign_key(
            "fk_tasks_reviewed_by_users",
            "tasks",
            "users",
            ["reviewed_by"],
            ["id"],
        )

    if "task_history" not in inspector.get_table_names():
        op.create_table(
            "task_history",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("task_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("action", sa.String(length=40), nullable=False),
            sa.Column("from_status", sa.String(length=20), nullable=True),
            sa.Column("to_status", sa.String(length=20), nullable=True),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_task_history_id"),
            "task_history",
            ["id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_task_history_task_id"),
            "task_history",
            ["task_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_task_history_user_id"),
            "task_history",
            ["user_id"],
            unique=False,
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_task_history_user_id"), table_name="task_history")
    op.drop_index(op.f("ix_task_history_task_id"), table_name="task_history")
    op.drop_index(op.f("ix_task_history_id"), table_name="task_history")
    op.drop_table("task_history")

    op.drop_constraint("fk_tasks_reviewed_by_users", "tasks", type_="foreignkey")
    op.drop_column("tasks", "reviewed_by")
    op.drop_column("tasks", "reviewed_at")
    op.drop_column("tasks", "review_feedback")
    op.drop_column("tasks", "submitted_at")
    op.drop_column("tasks", "submission_url")
    op.drop_column("tasks", "submission_text")
