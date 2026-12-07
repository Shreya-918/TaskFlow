"""add manager profile fields and temporary passwords

Revision ID: a1b2c3d4e5f6
Revises: f7a8b9c0d1e2
Create Date: 2026-12-07 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "f7a8b9c0d1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    user_columns = {
        column["name"]
        for column in inspector.get_columns("users")
    }

    if "full_name" not in user_columns:
        op.add_column(
            "users",
            sa.Column("full_name", sa.String(length=120), nullable=True),
        )

    if "is_active" not in user_columns:
        op.add_column(
            "users",
            sa.Column(
                "is_active",
                sa.Boolean(),
                server_default=sa.text("true"),
                nullable=False,
            ),
        )

    if "must_change_password" not in user_columns:
        op.add_column(
            "users",
            sa.Column(
                "must_change_password",
                sa.Boolean(),
                server_default=sa.text("false"),
                nullable=False,
            ),
        )

    if "temp_password_expires_at" not in user_columns:
        op.add_column(
            "users",
            sa.Column(
                "temp_password_expires_at",
                sa.DateTime(timezone=True),
                nullable=True,
            ),
        )

    if "last_password_change_at" not in user_columns:
        op.add_column(
            "users",
            sa.Column(
                "last_password_change_at",
                sa.DateTime(timezone=True),
                nullable=True,
            ),
        )

    invitation_columns = {
        column["name"]
        for column in inspector.get_columns("manager_invitations")
    }

    if "created_user_id" not in invitation_columns:
        op.add_column(
            "manager_invitations",
            sa.Column("created_user_id", sa.Integer(), nullable=True),
        )
        op.create_foreign_key(
            "fk_manager_invitations_created_user_id_users",
            "manager_invitations",
            "users",
            ["created_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.create_index(
            op.f("ix_manager_invitations_created_user_id"),
            "manager_invitations",
            ["created_user_id"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    invitation_columns = {
        column["name"]
        for column in inspector.get_columns("manager_invitations")
    }

    if "created_user_id" in invitation_columns:
        op.drop_index(
            op.f("ix_manager_invitations_created_user_id"),
            table_name="manager_invitations",
        )
        op.drop_constraint(
            "fk_manager_invitations_created_user_id_users",
            "manager_invitations",
            type_="foreignkey",
        )
        op.drop_column("manager_invitations", "created_user_id")

    user_columns = {
        column["name"]
        for column in inspector.get_columns("users")
    }

    for column in (
        "last_password_change_at",
        "temp_password_expires_at",
        "must_change_password",
        "is_active",
        "full_name",
    ):
        if column in user_columns:
            op.drop_column("users", column)
