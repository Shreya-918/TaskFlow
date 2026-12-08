"""add profile fields and task groups

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-08 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_names(table_name: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {column["name"] for column in inspector.get_columns(table_name)}


def _index_names(table_name: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {index["name"] for index in inspector.get_indexes(table_name)}


def upgrade() -> None:
    user_columns = _column_names("users")

    if "joined_at" not in user_columns:
        op.add_column(
            "users",
            sa.Column(
                "joined_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
        )

    if "avatar_path" not in user_columns:
        op.add_column(
            "users",
            sa.Column("avatar_path", sa.String(length=255), nullable=True),
        )

    if "bio" not in user_columns:
        op.add_column(
            "users",
            sa.Column("bio", sa.String(length=500), nullable=True),
        )

    if "skills" not in user_columns:
        op.add_column(
            "users",
            sa.Column("skills", sa.String(length=500), nullable=True),
        )

    task_columns = _column_names("tasks")

    if "task_group_id" not in task_columns:
        op.add_column(
            "tasks",
            sa.Column("task_group_id", sa.String(length=36), nullable=True),
        )

    task_indexes = _index_names("tasks")

    if "ix_tasks_task_group_id" not in task_indexes:
        op.create_index(
            op.f("ix_tasks_task_group_id"),
            "tasks",
            ["task_group_id"],
            unique=False,
        )


def downgrade() -> None:
    task_indexes = _index_names("tasks")

    if "ix_tasks_task_group_id" in task_indexes:
        op.drop_index(
            op.f("ix_tasks_task_group_id"),
            table_name="tasks",
        )

    task_columns = _column_names("tasks")

    if "task_group_id" in task_columns:
        op.drop_column("tasks", "task_group_id")

    user_columns = _column_names("users")

    for column in ("skills", "bio", "avatar_path", "joined_at"):
        if column in user_columns:
            op.drop_column("users", column)
