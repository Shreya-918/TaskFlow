from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from core.csrf import require_csrf_for_cookie
from core.db import get_db
from core.jwt_helper import get_current_user_from_bearer_or_cookie
from models.notification_model import Notification
from models.user_model import User

router = APIRouter(tags=["Notifications"])


def serialize_notification(
    notification: Notification,
    current_user: User,
) -> dict:
    task_url = None

    if notification.task_id is not None:
        if current_user.role == "manager":
            task_url = f"/manager/tasks/{notification.task_id}"
        elif current_user.role == "intern":
            task_url = f"/intern/tasks/{notification.task_id}"

    return {
        "id": notification.id,
        "task_id": notification.task_id,
        "message": notification.message,
        "notification_type": notification.notification_type,
        "is_read": notification.is_read,
        "created_at": notification.created_at.isoformat(),
        "task_url": task_url,
    }


@router.get("/notifications")
def get_notifications(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    unread_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_bearer_or_cookie),
):
    query = db.query(Notification).filter(
        Notification.user_id == current_user.id
    )

    if unread_only:
        query = query.filter(Notification.is_read.is_(False))

    notifications = (
        query
        .order_by(
            Notification.created_at.desc(),
            Notification.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )

    return [
        serialize_notification(notification, current_user)
        for notification in notifications
    ]


@router.get("/notifications/unread-count")
def get_unread_notification_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_bearer_or_cookie),
):
    unread_count = db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_read.is_(False),
    ).count()

    return {"unread_count": unread_count}


@router.patch("/notifications/read-all")
def mark_all_notifications_read(
    csrf: None = Depends(require_csrf_for_cookie),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_bearer_or_cookie),
):
    updated = (
        db.query(Notification)
        .filter(
            Notification.user_id == current_user.id,
            Notification.is_read.is_(False),
        )
        .update(
            {Notification.is_read: True},
            synchronize_session=False,
        )
    )

    db.commit()

    return {
        "message": "All notifications marked as read.",
        "updated": updated,
        "unread_count": 0,
    }


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    csrf: None = Depends(require_csrf_for_cookie),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_bearer_or_cookie),
):
    notification = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == current_user.id,
    ).first()

    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )

    if not notification.is_read:
        notification.is_read = True
        db.commit()
        db.refresh(notification)

    return {
        "message": "Notification marked as read.",
        "notification": serialize_notification(notification, current_user),
    }
