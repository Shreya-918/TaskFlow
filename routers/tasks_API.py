
from fastapi import APIRouter, Depends, HTTPException, status,Body ,BackgroundTasks
from sqlalchemy.orm import Session

from core.jwt_helper import get_current_user, get_db,manager_required
from core.task_history import record_task_history
from models.user_model import User
from models.project_model import Project
from models.task_model import Task
from schemas.tasks_pydantic import TaskCreate, TaskResponse,TaskUpdate,TaskAssignment
from notification_service import notify_task_assigned

router = APIRouter(
    prefix="/projects/{project_id}/tasks",
    tags=["Tasks"]
)



@router.post(
    "/",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED
)
def create_task(
    project_id: int,
    task_data: TaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(manager_required)
):
    # 1. Verify that the current manager owns the project
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.owner_id == current_user.id
    ).first()

    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found"
        )

    # 2. Validate the assignee, if provided
    assignee = None

    if task_data.assigned_to is not None:
        assignee = db.query(User).filter(
            User.id == task_data.assigned_to
        ).first()

        if assignee is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assigned user not found"
            )

        if assignee.role != "intern":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tasks can only be assigned to interns"
            )

        if assignee.manager_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can assign tasks only to your own interns"
            )

    # 3. Create the task with its new Jira-like fields
    new_task = Task(
        title=task_data.title,
        description=task_data.description,
        project_id=project.id,
        assigned_to=assignee.id if assignee else None,
        issue_type=task_data.issue_type,
        priority=task_data.priority,
        due_date=task_data.due_date
    )

    # 4. Get the generated database ID before creating the issue key
    try:
        db.add(new_task)
        db.flush()

        new_task.issue_key = f"TF-{new_task.id}"

        record_task_history(
            db=db,
            task=new_task,
            user=current_user,
            action="created",
            from_status=None,
            to_status="pending",
            note=(
                f"Task assigned to {assignee.username}."
                if assignee else None
            ),
        )

        db.commit()
        db.refresh(new_task)

    except Exception:
        db.rollback()
        raise

    return new_task



@router.get("/", response_model=list[TaskResponse])
def get_tasks(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    project = db.query(Project).filter(
        Project.id == project_id
    ).first()

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    if current_user.role == "manager":
        if project.owner_id != current_user.id:
            raise HTTPException(
                status_code=404,
                detail="Project not found"
            )

        tasks = db.query(Task).filter(
            Task.project_id == project_id
        ).order_by(Task.id).all()

    elif current_user.role == "intern":
        if project.owner_id != current_user.manager_id:
            raise HTTPException(
                status_code=404,
                detail="Project not found"
            )

        tasks = db.query(Task).filter(
            Task.project_id == project_id,
            Task.assigned_to == current_user.id
        ).order_by(Task.id).all()

    else:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    return tasks

@router.get("/", response_model=list[TaskResponse])
def get_project_tasks(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.owner_id == current_user.id
    ).first()

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    tasks = db.query(Task).filter(
        Task.project_id == project_id
    ).order_by(Task.id).all()

    return tasks



@router.get("/{task_id}", response_model=TaskResponse)
def get_task(
    project_id: int,
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    project = db.query(Project).filter(
        Project.id == project_id
    ).first()

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    if current_user.role == "manager":
        if project.owner_id != current_user.id:
            raise HTTPException(
                status_code=404,
                detail="Project not found"
            )

        task = db.query(Task).filter(
            Task.id == task_id,
            Task.project_id == project_id
        ).first()

    elif current_user.role == "intern":
        if project.owner_id != current_user.manager_id:
            raise HTTPException(
                status_code=404,
                detail="Project not found"
            )

        task = db.query(Task).filter(
            Task.id == task_id,
            Task.project_id == project_id,
            Task.assigned_to == current_user.id
        ).first()

    else:
        raise HTTPException(
            status_code=404,
            detail="Task not found"
        )

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found"
        )

    return task



@router.patch("/{task_id}", response_model=TaskResponse)
def update_task(
    project_id: int,
    task_id: int,
    task_data: TaskUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(manager_required)
):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.owner_id == current_user.id
    ).first()

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    task = db.query(Task).filter(
        Task.id == task_id,
        Task.project_id == project_id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found in this project"
        )

    update_data = task_data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(task, field, value)

    db.commit()
    db.refresh(task)

    return task


@router.delete("/{task_id}")
def delete_task(
    project_id: int,
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(manager_required)
):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.owner_id == current_user.id
    ).first()

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    task = db.query(Task).filter(
        Task.id == task_id,
        Task.project_id == project_id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found in this project"
        )

    db.delete(task)
    db.commit()

    return {"message": "Task deleted successfully"}


@router.patch("/{task_id}/assign", response_model=TaskResponse)
def assign_task(
    project_id: int,
    task_id: int,
    assignment_data: TaskAssignment,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(manager_required)
):
    project = db.query(Project).filter(
        Project.id == project_id,
        Project.owner_id == current_user.id
    ).first()

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    task = db.query(Task).filter(
        Task.id == task_id,
        Task.project_id == project_id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found in this project"
        )

    assignee = db.query(User).filter(
        User.id == assignment_data.assigned_to
    ).first()

    if assignee is None:
        raise HTTPException(
            status_code=404,
            detail="Assigned user not found"
        )

    if assignee.role != "intern":
       raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Tasks can only be assigned to interns"
    )

    if assignee.manager_id != current_user.id:
       raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You can assign tasks only to your own interns"
    )

    
# Check whether the assignee is actually changing
    assignee_changed = task.assigned_to != assignee.id

    if assignee_changed:
        task.assigned_to = assignee.id
        db.commit()
        db.refresh(task)

        background_tasks.add_task(
            notify_task_assigned,
            username=assignee.username,
            task_title=task.title,
            issue_key=task.issue_key
        )

    else:
        # No assignment change, so no notification is needed
        db.commit()
        db.refresh(task)

    return task

    db.commit()
    db.refresh(task)

    background_tasks.add_task(
    notify_task_assigned,
    username=assignee.username,
    task_title=task.title,
    issue_key=task.issue_key
   )

    return task


@router.patch("/{task_id}/status", response_model=TaskResponse)
def update_my_task_status(
    project_id: int,
    task_id: int,
    status_value: str = Body(..., embed=True, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # 1. Only interns can use this endpoint
    if current_user.role != "intern":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only interns can update task status here"
        )

    # 2. Interns can move work forward, but only managers can approve it.
    allowed_statuses = {"pending", "in_progress"}

    if status_value not in allowed_statuses:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Status must be pending or in_progress. Submit for review to move a task to in_review"
        )

    # 3. Find a task assigned to the logged-in intern
    task = db.query(Task).filter(
        Task.id == task_id,
        Task.project_id == project_id,
        Task.assigned_to == current_user.id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found or not assigned to you"
        )

    # 4. Update only the status
    previous_status = task.status
    task.status = status_value

    record_task_history(
        db=db,
        task=task,
        user=current_user,
        action="status_changed",
        from_status=previous_status,
        to_status=status_value,
    )

    db.commit()
    db.refresh(task)

    return task





