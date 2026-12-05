"""shorten existing notification messages

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-12-04 13:00:00.000000

Notifications created before this change embedded task titles and review
feedback in the message. The details now live on the task pages, so this
data migration normalises existing rows to the short summaries.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e6f7a8b9c0d1"
down_revision: Union[str, Sequence[str], None] = "d5e6f7a8b9c0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


MESSAGES = {
    "task_assigned": "You have a new task assigned.",
    "task_updated": "A task assigned to you has been updated.",
    "deadline_updated": "Your task deadline has been updated.",
    "changes_requested": "Your task submission needs improvement.",
    "task_approved": "Your task has been approved.",
    "task_submitted": "An intern has submitted a task for review.",
    "task_resubmitted": "An intern has resubmitted a task for review.",
}


def upgrade() -> None:
    bind = op.get_bind()

    for notification_type, message in MESSAGES.items():
        bind.execute(
            sa.text(
                "UPDATE notifications SET message = :message "
                "WHERE notification_type = :notification_type"
            ),
            {"message": message, "notification_type": notification_type},
        )


def downgrade() -> None:
    # The original detailed messages cannot be reconstructed from the short
    # summaries, so this data migration is intentionally irreversible.
    pass
