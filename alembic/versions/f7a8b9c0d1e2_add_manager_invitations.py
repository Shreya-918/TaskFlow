"""add manager verification and invitations

Revision ID: f7a8b9c0d1e2
Revises: e6f7a8b9c0d1
Create Date: 2026-12-05 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f7a8b9c0d1e2"
down_revision: Union[str, Sequence[str], None] = "e6f7a8b9c0d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    user_columns = {
        column["name"]
        for column in inspector.get_columns("users")
    }

    if "is_admin" not in user_columns:
        op.add_column(
            "users",
            sa.Column(
                "is_admin",
                sa.Boolean(),
                server_default=sa.text("false"),
                nullable=False,
            ),
        )

    # Existing managers are trusted administrators for the initial rollout.
    # Their role, projects, tasks and intern assignments are unchanged.
    op.execute("UPDATE users SET is_admin = true WHERE role = 'manager'")

    if "manager_invitations" in inspector.get_table_names():
        return

    op.create_table(
        "manager_invitations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("email", sa.String(length=100), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "used_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("used_by_id", sa.Integer(), nullable=True),
        sa.Column(
            "revoked_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["used_by_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        op.f("ix_manager_invitations_id"),
        "manager_invitations",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_manager_invitations_code_hash"),
        "manager_invitations",
        ["code_hash"],
        unique=True,
    )
    op.create_index(
        "ix_manager_invitations_email",
        "manager_invitations",
        ["email"],
        unique=False,
    )
    op.create_index(
        op.f("ix_manager_invitations_created_by_id"),
        "manager_invitations",
        ["created_by_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_manager_invitations_used_by_id"),
        "manager_invitations",
        ["used_by_id"],
        unique=False,
    )
    op.create_index(
        "ix_manager_invitations_expires_at",
        "manager_invitations",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "manager_invitations" in inspector.get_table_names():
        op.drop_index(
            "ix_manager_invitations_expires_at",
            table_name="manager_invitations",
        )
        op.drop_index(
            op.f("ix_manager_invitations_used_by_id"),
            table_name="manager_invitations",
        )
        op.drop_index(
            op.f("ix_manager_invitations_created_by_id"),
            table_name="manager_invitations",
        )
        op.drop_index(
            "ix_manager_invitations_email",
            table_name="manager_invitations",
        )
        op.drop_index(
            op.f("ix_manager_invitations_code_hash"),
            table_name="manager_invitations",
        )
        op.drop_index(
            op.f("ix_manager_invitations_id"),
            table_name="manager_invitations",
        )
        op.drop_table("manager_invitations")

    user_columns = {
        column["name"]
        for column in inspector.get_columns("users")
    }

    if "is_admin" in user_columns:
        op.drop_column("users", "is_admin")
