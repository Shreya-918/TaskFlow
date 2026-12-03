from models.task_history_model import TaskHistory


def record_task_history(
    db,
    task,
    user,
    action: str,
    from_status: str | None = None,
    to_status: str | None = None,
    note: str | None = None,
    submission=None,
) -> TaskHistory:
    """Add a task history entry to the current database session."""

    entry = TaskHistory(
        task_id=task.id,
        user_id=getattr(user, "id", None),
        action=action,
        from_status=from_status,
        to_status=to_status,
        note=note.strip() if isinstance(note, str) and note.strip() else None,
        submission_id=getattr(submission, "id", None),
    )

    db.add(entry)
    return entry
