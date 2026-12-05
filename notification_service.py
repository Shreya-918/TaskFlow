"""Reusable, transaction-aware notification creation for TaskFlow.

The functions in this module add Notification rows to the current SQLAlchemy
session. They intentionally do not commit; callers commit the task change and
its notifications together so both are saved or rolled back atomically.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from models.notification_model import Notification


def create_notification(
    db: Session,
    *,
    user_id: int | None,
    message: str,
    notification_type: str,
    task_id: int | None = None,
) -> Notification | None:
    """Create one notification for a user without committing it."""

    if not user_id:
        return None

    message = (message or "").strip()
    notification_type = (notification_type or "").strip()

    if not message or not notification_type:
        return None

    notification = Notification(
        user_id=user_id,
        task_id=task_id,
        message=message,
        notification_type=notification_type,
    )
    db.add(notification)
    return notification


def notify_task_assigned(
    db: Session,
    task,
    intern,
) -> Notification | None:
    """Notify an intern that a manager assigned a task to them.

    The notification intentionally contains only a short summary. The full
    task title, description, deliverables and manager instructions are shown
    on the task details page.
    """

    return create_notification(
        db,
        user_id=getattr(intern, "id", None),
        task_id=getattr(task, "id", None),
        notification_type="task_assigned",
        message="You have a new task assigned.",
    )


def notify_task_updated(
    db: Session,
    task,
    changed_fields: list[str],
) -> list[Notification]:
    """Notify the assigned intern about task field changes.

    A deadline change gets its own notification type so clients can style or
    filter it separately, while other changes are grouped into one update.
    """

    if not getattr(task, "assigned_to", None):
        return []

    notifications: list[Notification] = []
    general_fields = {
        "title",
        "description",
        "issue_type",
        "priority",
        "expected_deliverables",
    }

    if any(field in general_fields for field in changed_fields):
        notifications.append(
            create_notification(
                db,
                user_id=task.assigned_to,
                task_id=task.id,
                notification_type="task_updated",
                message="A task assigned to you has been updated.",
            )
        )

    if "due_date" in changed_fields:
        notifications.append(
            create_notification(
                db,
                user_id=task.assigned_to,
                task_id=task.id,
                notification_type="deadline_updated",
                message="Your task deadline has been updated.",
            )
        )

    return [notification for notification in notifications if notification]


def notify_manager_task_submitted(
    db: Session,
    task,
    intern,
    *,
    is_resubmission: bool,
) -> Notification | None:
    """Notify the project manager when an intern submits or resubmits work."""

    manager_id = None

    if getattr(task, "project", None) is not None:
        manager_id = task.project.owner_id
    elif getattr(intern, "manager_id", None):
        manager_id = intern.manager_id

    notification_type = (
        "task_resubmitted" if is_resubmission else "task_submitted"
    )

    message = (
        "An intern has resubmitted a task for review."
        if is_resubmission
        else "An intern has submitted a task for review."
    )

    return create_notification(
        db,
        user_id=manager_id,
        task_id=task.id,
        notification_type=notification_type,
        message=message,
    )


def notify_changes_requested(
    db: Session,
    task,
    feedback: str | None,
) -> Notification | None:
    """Notify the assigned intern that a manager requested changes.

    The feedback itself stays on the task/review record and is shown on the
    intern task details page, keeping the notification short.
    """

    if not getattr(task, "assigned_to", None):
        return None

    return create_notification(
        db,
        user_id=task.assigned_to,
        task_id=task.id,
        notification_type="changes_requested",
        message="Your task submission needs improvement.",
    )


def notify_task_approved(
    db: Session,
    task,
) -> Notification | None:
    """Notify the assigned intern that their submission was approved."""

    if not getattr(task, "assigned_to", None):
        return None

    return create_notification(
        db,
        user_id=task.assigned_to,
        task_id=task.id,
        notification_type="task_approved",
        message="Your task has been approved.",
    )
