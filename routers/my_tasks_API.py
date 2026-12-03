
from math import ceil
from datetime import date
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from core.jwt_helper import get_current_user, get_db
from models.user_model import User
from models.task_model import Task
from schemas.tasks_pydantic import TaskResponse, TaskListResponse

router = APIRouter(
    prefix="/tasks",
    tags=["My Tasks"]
)


@router.get("/my-tasks", response_model=TaskListResponse)
def get_my_tasks(
    status_filter: str | None = Query(
        default=None,
        alias="status",
        pattern="^(pending|in_progress|in_review|completed)$"
    ),
    priority: str | None = Query(
        default=None,
        pattern="^(lowest|low|medium|high|highest)$"
    ),
    issue_type: str | None = Query(
        default=None,
        pattern="^(task|bug|story|epic)$"
    ),
    search: str | None = Query(
    default=None,
    min_length=1,
    max_length=100
    ),
    due_before: date | None = Query(default=None),
    due_after: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Get only tasks assigned to the logged-in user
    query = db.query(Task).filter(
        Task.assigned_to == current_user.id
    )

    # Apply filters
    if status_filter is not None:
        query = query.filter(Task.status == status_filter)

    if priority is not None:
        query = query.filter(Task.priority == priority)

    if issue_type is not None:
        query = query.filter(Task.issue_type == issue_type)

    # Filter by due date
    if due_before is not None:
        query = query.filter(Task.due_date <= due_before)

    if due_after is not None:
       query = query.filter(Task.due_date >= due_after)

        # Search by task title or issue key
    if search is not None:
        search_term = f"%{search.strip()}%"
        query = query.filter(
            (Task.title.ilike(search_term)) |
            (Task.issue_key.ilike(search_term))
        ) 

    # Count all matching tasks before pagination
    total = query.count()

    # Calculate total pages
    total_pages = ceil(total / page_size)

    # Fetch tasks for the requested page
    tasks = (
        query.order_by(Task.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "items": tasks,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages
    }
