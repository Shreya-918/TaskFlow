
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse
import uuid

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

from core.avatars import (
    MAX_AVATAR_BYTES,
    delete_avatar,
    resolve_avatar_path,
    save_avatar,
)
from core.csrf import get_csrf_token, require_csrf, validate_csrf
from core.db import get_db
from core.jwt_helper import (
    create_access_token,
    get_current_user_from_cookie,
    get_current_user_from_cookie_allow_password_change,
)
from core.security import hash_password, verify_password
from core.task_history import record_task_history
from core.team import assign_intern_to_manager, get_assignable_interns
from core.uploads import (
    MAX_UPLOAD_BYTES,
    delete_stored_file,
    resolve_storage_path,
    save_upload,
)
from manager_invitation_service import (
    mark_invitation_accepted,
    validate_password_strength,
)
from notification_service import (
    notify_changes_requested,
    notify_manager_task_submitted,
    notify_task_approved,
    notify_task_assigned,
)
from models.manager_invitation_model import ManagerInvitation
from models.project_model import Project
from models.task_attachment_model import TaskAttachment
from models.task_history_model import TaskHistory
from models.task_model import Task
from models.task_review_model import TaskReview
from models.task_submission_model import TaskSubmission
from models.user_model import User
from schemas.projects_pydantic import ProjectCreate
from schemas.tasks_pydantic import TaskCreate

router = APIRouter(tags=["Frontend"])

templates = Jinja2Templates(directory="frontend/templates")


@router.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"csrf_token": get_csrf_token(request)}
    )


@router.get("/signup")
def signup_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="signup.html",
        context={"csrf_token": get_csrf_token(request)}
    )


@router.post("/web/login")
def web_login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db)
):
    validate_csrf(request, csrf_token)

    email = (email or "").strip().lower()

    user = db.query(User).filter(
        func.lower(User.email) == email
    ).first()

    if user is None or not verify_password(password, user.password):
        return RedirectResponse(
            url="/login?error=invalid",
            status_code=303
        )

    if not user.is_active:
        return RedirectResponse(
            url="/login?error=inactive",
            status_code=303
        )

    now = datetime.now(timezone.utc)

    if (
        user.must_change_password
        and user.temp_password_expires_at is not None
        and user.temp_password_expires_at <= now
    ):
        return RedirectResponse(
            url="/login?error=expired",
            status_code=303
        )

    redirect_url = "/profile" if user.must_change_password else _dashboard_url(
        user
    )

    response = RedirectResponse(
        url=redirect_url,
        status_code=303
    )

    _set_session_cookie(response, user)

    return response


def _dashboard_url(user: User) -> str:
    return (
        "/manager/dashboard-v2"
        if user.role == "manager"
        else "/intern/dashboard"
    )


def _set_session_cookie(response, user: User) -> None:
    access_token = create_access_token(
        data={"sub": str(user.id)}
    )

    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=False,  # Local development using HTTP
        samesite="lax",
        max_age=1800,
        path="/"
    )


_PROFILE_ERROR_MESSAGES = {
    "wrong_password": "Current password is incorrect.",
    "mismatch": "The new passwords do not match.",
    "weak": (
        "Choose a password with at least 10 characters, including a letter "
        "and a number."
    ),
    "same": "Choose a new password that is different from your current one.",
    "expired": (
        "Your temporary password has expired. Ask your administrator to "
        "reset it."
    ),
    "inactive": "This account is inactive.",
    "missing": "Complete all password fields.",
    "profile_updated": "Profile updated successfully.",
    "password_changed": "Password updated successfully.",
    "name_too_long": "Your display name must be 120 characters or fewer.",
    "bio_too_long": "Your bio must be 500 characters or fewer.",
    "skills_too_long": "Your skills list must be 500 characters or fewer.",
    "photo_invalid": (
        "Choose a PNG, JPG or JPEG photo. The file must match its type."
    ),
    "photo_too_large": "Profile photos must be 2 MB or smaller.",
    "profile_update_failed": "Could not save your profile. Please try again.",
}


def _build_profile_summary(db: Session, user: User) -> dict:
    """Collect the project / activity summary shown on the profile page."""

    status_counts = {
        "pending": 0,
        "in_progress": 0,
        "in_review": 0,
        "completed": 0,
    }

    if user.role == "manager":
        owned_projects = db.query(Project).filter(
            Project.owner_id == user.id
        ).order_by(Project.name).all()

        tasks = db.query(Task).join(
            Project, Task.project_id == Project.id
        ).filter(
            Project.owner_id == user.id
        ).order_by(Task.id.desc()).all()

        team_size = db.query(func.count(User.id)).filter(
            User.manager_id == user.id,
            User.role == "intern",
        ).scalar() or 0

        reviews_count = db.query(func.count(TaskReview.id)).filter(
            TaskReview.reviewer_id == user.id
        ).scalar() or 0

        submissions_count = 0
        project_list = owned_projects
    else:
        owned_projects = []
        tasks = db.query(Task).filter(
            Task.assigned_to == user.id
        ).order_by(Task.id.desc()).all()

        team_size = 0

        submissions_count = db.query(func.count(TaskSubmission.id)).filter(
            TaskSubmission.intern_id == user.id
        ).scalar() or 0

        task_ids = [task.id for task in tasks]

        reviews_count = (
            db.query(func.count(TaskReview.id)).filter(
                TaskReview.task_id.in_(task_ids)
            ).scalar() or 0
            if task_ids else 0
        )

        project_map = {
            task.project.id: task.project
            for task in tasks
            if task.project is not None
        }
        project_list = sorted(
            project_map.values(),
            key=lambda project: project.name.lower(),
        )

    for task in tasks:
        status_key = task.status if task.status in status_counts else "pending"
        status_counts[status_key] += 1

    project_cards = []

    for project in project_list:
        project_tasks = [
            task for task in tasks if task.project_id == project.id
        ]
        completed = sum(
            1 for task in project_tasks if task.status == "completed"
        )

        project_cards.append({
            "project": project,
            "total_tasks": len(project_tasks),
            "completed_tasks": completed,
            "progress": (
                round(completed / len(project_tasks) * 100)
                if project_tasks else 0
            ),
        })

    task_ids = [task.id for task in tasks]
    history = []

    if task_ids:
        history = db.query(TaskHistory).filter(
            TaskHistory.task_id.in_(task_ids)
        ).order_by(
            TaskHistory.created_at.desc(),
            TaskHistory.id.desc(),
        ).limit(12).all()

    return {
        "is_manager": user.role == "manager",
        "projects": project_cards,
        "total_projects": len(project_cards),
        "total_tasks": len(tasks),
        "status_counts": status_counts,
        "submissions": submissions_count,
        "reviews": reviews_count,
        "team_size": team_size,
        "history": history,
        "recent_tasks": tasks[:6],
    }


@router.get("/profile")
def profile_page(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        get_current_user_from_cookie_allow_password_change
    )
):
    invitation = (
        db.query(ManagerInvitation)
        .filter(ManagerInvitation.created_user_id == current_user.id)
        .order_by(ManagerInvitation.id.desc())
        .first()
    )

    display_name = current_user.full_name or current_user.username
    initial = (display_name or "?")[:1].upper()
    role_label = "Manager" if current_user.role == "manager" else "Intern"

    skills_list = [
        item.strip()
        for item in (current_user.skills or "").split(",")
        if item.strip()
    ]

    return templates.TemplateResponse(
        request=request,
        name="profile.html",
        context={
            "user": current_user,
            "display_name": display_name,
            "initial": initial,
            "role_label": role_label,
            "manager": current_user.manager,
            "invitation": invitation,
            "summary": _build_profile_summary(db, current_user),
            "skills_list": skills_list,
            "error": _PROFILE_ERROR_MESSAGES.get(
                request.query_params.get("error")
            ),
            "success": _PROFILE_ERROR_MESSAGES.get(
                request.query_params.get("success")
            ),
            "dashboard_url": _dashboard_url(current_user),
            "must_change_password": current_user.must_change_password,
            "temp_password_expires_at": current_user.temp_password_expires_at,
            "csrf_token": get_csrf_token(request),
        }
    )


@router.get("/settings")
def settings_page():
    return RedirectResponse(url="/profile", status_code=303)


@router.post("/web/profile/update")
async def update_profile_web(
    request: Request,
    full_name: str = Form(""),
    bio: str = Form(""),
    skills: str = Form(""),
    remove_photo: str | None = Form(None),
    avatar: UploadFile | None = File(None),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        get_current_user_from_cookie_allow_password_change
    )
):
    validate_csrf(request, csrf_token)

    if not current_user.is_active:
        return RedirectResponse(
            url="/login?error=inactive",
            status_code=303
        )

    full_name = (full_name or "").strip()
    bio = (bio or "").strip()
    skills = (skills or "").strip()

    if len(full_name) > 120:
        return RedirectResponse(
            url="/profile?error=name_too_long",
            status_code=303
        )

    if len(bio) > 500:
        return RedirectResponse(
            url="/profile?error=bio_too_long",
            status_code=303
        )

    if len(skills) > 500:
        return RedirectResponse(
            url="/profile?error=skills_too_long",
            status_code=303
        )

    old_avatar = current_user.avatar_path
    new_avatar = None
    remove_photo = bool(remove_photo)

    if avatar is not None and avatar.filename:
        data = await avatar.read(MAX_AVATAR_BYTES + 1)

        if len(data) > MAX_AVATAR_BYTES:
            return RedirectResponse(
                url="/profile?error=photo_too_large",
                status_code=303
            )

        try:
            saved = save_avatar(current_user.id, avatar.filename, data)
        except ValueError:
            return RedirectResponse(
                url="/profile?error=photo_invalid",
                status_code=303
            )

        new_avatar = saved["storage_path"]
        current_user.avatar_path = new_avatar
    elif remove_photo:
        current_user.avatar_path = None

    current_user.full_name = full_name or None
    current_user.bio = bio or None
    current_user.skills = skills or None

    try:
        db.commit()
    except Exception:
        db.rollback()

        if new_avatar:
            delete_avatar(new_avatar)

        return RedirectResponse(
            url="/profile?error=profile_update_failed",
            status_code=303
        )

    if new_avatar or remove_photo:
        delete_avatar(old_avatar)

    return RedirectResponse(
        url="/profile?success=profile_updated",
        status_code=303
    )


@router.post("/web/profile/change-password")
def change_password_web(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        get_current_user_from_cookie_allow_password_change
    )
):
    validate_csrf(request, csrf_token)

    if not current_user.is_active:
        return RedirectResponse(
            url="/login?error=inactive",
            status_code=303
        )

    if not verify_password(current_password, current_user.password):
        return RedirectResponse(
            url="/profile?error=wrong_password",
            status_code=303
        )

    now = datetime.now(timezone.utc)

    if (
        current_user.must_change_password
        and current_user.temp_password_expires_at is not None
        and current_user.temp_password_expires_at <= now
    ):
        return RedirectResponse(
            url="/profile?error=expired",
            status_code=303
        )

    if not new_password or not confirm_password:
        return RedirectResponse(
            url="/profile?error=missing",
            status_code=303
        )

    if new_password != confirm_password:
        return RedirectResponse(
            url="/profile?error=mismatch",
            status_code=303
        )

    if verify_password(new_password, current_user.password):
        return RedirectResponse(
            url="/profile?error=same",
            status_code=303
        )

    strength_error = validate_password_strength(
        new_password,
        email=current_user.email,
        username=current_user.username,
    )

    if strength_error is not None:
        return RedirectResponse(
            url="/profile?error=weak",
            status_code=303
        )

    current_user.password = hash_password(new_password)
    current_user.must_change_password = False
    current_user.temp_password_expires_at = None
    current_user.last_password_change_at = now

    mark_invitation_accepted(db, current_user)

    try:
        db.commit()
    except Exception:
        db.rollback()
        return RedirectResponse(
            url="/profile?error=weak",
            status_code=303
        )

    response = RedirectResponse(
        url=f"{_dashboard_url(current_user)}?password_changed=1",
        status_code=303
    )

    _set_session_cookie(response, current_user)

    return response


@router.get("/intern/dashboard")
def intern_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    if current_user.role != "intern":
        raise HTTPException(
            status_code=403,
            detail="Access denied. Interns only."
        )

    tasks = db.query(Task).filter(
        Task.assigned_to == current_user.id
    ).order_by(Task.id.desc()).all()

    status_counts = {
        "pending": 0,
        "in_progress": 0,
        "in_review": 0,
        "completed": 0,
    }

    tasks_by_status = {
        "pending": [],
        "in_progress": [],
        "in_review": [],
        "completed": [],
    }

    priority_counts = {
        "highest": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "lowest": 0,
    }

    for task in tasks:
        status_key = task.status if task.status in status_counts else "pending"
        status_counts[status_key] += 1
        tasks_by_status[status_key].append(task)

        priority_key = task.priority if task.priority in priority_counts else "medium"
        priority_counts[priority_key] += 1

    today = date.today()
    upcoming_limit = today + timedelta(days=7)

    todays_tasks = sorted(
        [
            task for task in tasks
            if task.due_date == today and task.status != "completed"
        ],
        key=lambda task: task.id
    )

    upcoming_tasks = sorted(
        [
            task for task in tasks
            if task.due_date
            and today < task.due_date <= upcoming_limit
            and task.status != "completed"
        ],
        key=lambda task: (task.due_date, task.id)
    )

    overdue_tasks = sorted(
        [
            task for task in tasks
            if task.due_date
            and task.due_date < today
            and task.status != "completed"
        ],
        key=lambda task: (task.due_date, task.id)
    )

    total_tasks = len(tasks)
    completion_pct = (
        round(status_counts["completed"] / total_tasks * 100)
        if total_tasks else 0
    )
    in_progress_pct = (
        round(status_counts["in_progress"] / total_tasks * 100)
        if total_tasks else 0
    )

    project_cards = []
    projects_by_id = {}

    for task in tasks:
        if task.project is not None:
            projects_by_id[task.project.id] = task.project

    for project in sorted(
        projects_by_id.values(),
        key=lambda project: project.name.lower()
    ):
        project_tasks = [
            task for task in tasks if task.project_id == project.id
        ]
        completed_tasks = sum(
            1 for task in project_tasks if task.status == "completed"
        )
        project_progress = (
            round(completed_tasks / len(project_tasks) * 100)
            if project_tasks else 0
        )

        project_cards.append({
            "project": project,
            "total_tasks": len(project_tasks),
            "completed_tasks": completed_tasks,
            "progress": project_progress,
        })

    week_start = today - timedelta(days=today.weekday())
    week_days = []

    for offset in range(7):
        day = week_start + timedelta(days=offset)
        day_tasks = [task for task in tasks if task.due_date == day]
        week_days.append({
            "label": day.strftime("%a"),
            "date": day.strftime("%d"),
            "total": len(day_tasks),
            "completed": sum(
                1 for task in day_tasks if task.status == "completed"
            ),
            "is_today": day == today,
        })

    max_week_total = max([day["total"] for day in week_days] + [1])

    for day in week_days:
        day["height"] = max(
            round(day["total"] / max_week_total * 100), 4
        )
        day["completed_height"] = round(
            day["completed"] / max_week_total * 100
        )

    return templates.TemplateResponse(
        request=request,
        name="intern_dashboard.html",
        context={
            "user": current_user,
            "manager": current_user.manager,
            "tasks": tasks,
            "status_counts": status_counts,
            "tasks_by_status": tasks_by_status,
            "priority_counts": priority_counts,
            "todays_tasks": todays_tasks,
            "upcoming_tasks": upcoming_tasks,
            "overdue_tasks": overdue_tasks,
            "total_tasks": total_tasks,
            "completion_pct": completion_pct,
            "in_progress_pct": in_progress_pct,
            "project_cards": project_cards,
            "total_projects": len(project_cards),
            "week_days": week_days,
            "today": today,
            "csrf_token": get_csrf_token(request),
        }
    )

@router.get("/intern/tasks/{task_id}")
def intern_task_details(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    if current_user.role != "intern":
        raise HTTPException(
            status_code=403,
            detail="Access denied. Interns only."
        )

    # Access control: an intern can only open a task assigned to them.
    task = db.query(Task).filter(
        Task.id == task_id,
        Task.assigned_to == current_user.id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found or not assigned to you."
        )

    history = db.query(TaskHistory).filter(
        TaskHistory.task_id == task.id
    ).order_by(
        TaskHistory.created_at.desc(),
        TaskHistory.id.desc()
    ).all()

    manager = task.project.owner if task.project else current_user.manager

    return templates.TemplateResponse(
        request=request,
        name="intern_task_details.html",
        context={
            "user": current_user,
            "task": task,
            "project": task.project,
            "manager": manager,
            "latest_submission": task.latest_submission,
            "previous_submissions": task.submissions[1:],
            "reviews": task.reviews,
            "latest_review": task.latest_review,
            "history": history,
            "today": date.today(),
            "csrf_token": get_csrf_token(request),
        }
    )


@router.get("/notifications/view")
def notifications_page(
    request: Request,
    current_user: User = Depends(get_current_user_from_cookie)
):
    dashboard_url = (
        "/manager/dashboard-v2"
        if current_user.role == "manager"
        else "/intern/dashboard"
    )

    return templates.TemplateResponse(
        request=request,
        name="notifications.html",
        context={
            "user": current_user,
            "dashboard_url": dashboard_url,
            "csrf_token": get_csrf_token(request),
        }
    )


@router.get("/manager/projects")
def manager_projects(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    # Only managers can access this page
    if current_user.role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Access denied. Managers only."
        )

    # Fetch projects belonging to the logged-in manager
    projects = db.query(Project).filter(
        Project.owner_id == current_user.id
    ).order_by(Project.id.desc()).all()

    project_cards = []
    assigned_intern_ids = set()

    for project in projects:
        tasks = sorted(project.tasks, key=lambda task: task.id)

        assigned_interns = {}
        for task in tasks:
            if task.assignee is not None:
                assigned_interns[task.assignee.id] = task.assignee
                assigned_intern_ids.add(task.assignee.id)

        interns = sorted(
            assigned_interns.values(),
            key=lambda intern: intern.username.lower()
        )

        total_tasks = len(tasks)
        completed_tasks = sum(
            1 for task in tasks if task.status == "completed"
        )
        progress = (
            round(completed_tasks / total_tasks * 100)
            if total_tasks else 0
        )

        project_cards.append({
            "project": project,
            "interns": interns,
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "progress": progress,
        })

    return templates.TemplateResponse(
        request=request,
        name="projects.html",
        context={
            "user": current_user,
            "projects": projects,
            "project_cards": project_cards,
            "total_projects": len(projects),
            "active_projects": sum(
                1 for project in projects if not project.is_completed
            ),
            "completed_projects": sum(
                1 for project in projects if project.is_completed
            ),
            "assigned_interns": len(assigned_intern_ids),
            "today": date.today(),
            "csrf_token": get_csrf_token(request),
        }
    )

@router.get("/manager/projects/{project_id}")
def project_details(
    project_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    if current_user.role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Managers only"
        )

    project = db.query(Project).filter(
        Project.id == project_id,
        Project.owner_id == current_user.id
    ).first()

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    return templates.TemplateResponse(
        request=request,
        name="project_details.html",
        context={
            "user": current_user,
            "project": project,
            "csrf_token": get_csrf_token(request),
        }
    )

@router.post("/web/projects/create")
def create_project_web(
    request: Request,
    name: str = Form(...),
    description: str = Form(""),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    validate_csrf(request, csrf_token)

    if current_user.role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Only managers can create projects"
        )

    # Validate the submitted form data
    project_data = ProjectCreate(
        name=name,
        description=description.strip() or None
    )

    # Create the project
    new_project = Project(
        name=project_data.name,
        description=project_data.description,
        owner_id=current_user.id
    )

    db.add(new_project)
    db.commit()

    return RedirectResponse(
        url="/manager/projects",
        status_code=303
    )


@router.get("/manager/dashboard-v2")
def manager_dashboard_v2(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    if current_user.role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Access denied. Managers only."
        )

    projects = db.query(Project).filter(
        Project.owner_id == current_user.id
    ).order_by(Project.name).all()

    tasks = db.query(Task).join(
        Project, Task.project_id == Project.id
    ).filter(
        Project.owner_id == current_user.id
    ).order_by(Task.id.desc()).all()

    interns = db.query(User).filter(
        User.manager_id == current_user.id,
        User.role == "intern"
    ).order_by(User.username).all()

    assignable_interns = get_assignable_interns(db)

    status_counts = {
        "pending": 0,
        "in_progress": 0,
        "in_review": 0,
        "completed": 0,
    }

    tasks_by_status = {
        "pending": [],
        "in_progress": [],
        "in_review": [],
        "completed": [],
    }

    priority_counts = {
        "highest": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "lowest": 0,
    }

    intern_task_counts = {}

    for task in tasks:
        status_key = task.status if task.status in status_counts else "pending"
        status_counts[status_key] += 1
        tasks_by_status[status_key].append(task)

        priority_key = task.priority if task.priority in priority_counts else "medium"
        priority_counts[priority_key] += 1

        if task.assigned_to is not None:
            intern_task_counts[task.assigned_to] = (
                intern_task_counts.get(task.assigned_to, 0) + 1
            )

    today = date.today()
    upcoming_limit = today + timedelta(days=7)

    todays_tasks = sorted(
        [
            task for task in tasks
            if task.due_date == today and task.status != "completed"
        ],
        key=lambda task: task.id
    )

    upcoming_tasks = sorted(
        [
            task for task in tasks
            if task.due_date
            and today < task.due_date <= upcoming_limit
            and task.status != "completed"
        ],
        key=lambda task: (task.due_date, task.id)
    )

    overdue_tasks = sorted(
        [
            task for task in tasks
            if task.due_date
            and task.due_date < today
            and task.status != "completed"
        ],
        key=lambda task: (task.due_date, task.id)
    )

    total_tasks = len(tasks)
    completion_pct = (
        round(status_counts["completed"] / total_tasks * 100)
        if total_tasks else 0
    )
    in_progress_pct = (
        round(status_counts["in_progress"] / total_tasks * 100)
        if total_tasks else 0
    )

    week_start = today - timedelta(days=today.weekday())
    week_days = []

    for offset in range(7):
        day = week_start + timedelta(days=offset)
        day_tasks = [task for task in tasks if task.due_date == day]
        week_days.append({
            "label": day.strftime("%a"),
            "date": day.strftime("%d"),
            "total": len(day_tasks),
            "completed": sum(
                1 for task in day_tasks if task.status == "completed"
            ),
            "is_today": day == today,
        })

    max_week_total = max([day["total"] for day in week_days] + [1])

    for day in week_days:
        day["height"] = max(
            round(day["total"] / max_week_total * 100), 4
        )
        day["completed_height"] = round(
            day["completed"] / max_week_total * 100
        )

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "user": current_user,
            "projects": projects,
            "tasks": tasks,
            "interns": interns,
            "assignable_interns": assignable_interns,
            "intern_task_counts": intern_task_counts,
            "status_counts": status_counts,
            "tasks_by_status": tasks_by_status,
            "priority_counts": priority_counts,
            "todays_tasks": todays_tasks,
            "upcoming_tasks": upcoming_tasks,
            "overdue_tasks": overdue_tasks,
            "total_tasks": total_tasks,
            "total_projects": len(projects),
            "active_projects": sum(
                1 for project in projects if not project.is_completed
            ),
            "total_interns": len(interns),
            "completion_pct": completion_pct,
            "in_progress_pct": in_progress_pct,
            "week_days": week_days,
            "today": today,
            "csrf_token": get_csrf_token(request),
        }
    )


@router.get("/web/team/assignable-interns")
def assignable_interns_json(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie),
):
    if current_user.role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Access denied. Managers only."
        )

    return [
        {
            "id": intern.id,
            "username": intern.username,
            "full_name": intern.full_name,
            "email": intern.email,
            "has_avatar": bool(intern.avatar_path),
        }
        for intern in get_assignable_interns(db)
    ]


@router.post("/web/team/assign-intern")
def assign_intern_web(
    payload: dict = Body(...),
    csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie),
):
    if current_user.role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Access denied. Managers only."
        )

    try:
        intern_id = int(payload.get("intern_id"))
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=400,
            detail="Choose an intern to assign.",
        )

    intern = assign_intern_to_manager(db, intern_id, current_user)

    return {
        "message": "Intern assigned successfully.",
        "intern_id": intern.id,
        "intern_username": intern.username,
        "manager_id": current_user.id,
    }


@router.get("/manager/tasks/{task_id}")
def manager_task_details(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    if current_user.role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Access denied. Managers only."
        )

    task = db.query(Task).join(
        Project, Task.project_id == Project.id
    ).filter(
        Task.id == task_id,
        Project.owner_id == current_user.id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found."
        )

    history = db.query(TaskHistory).filter(
        TaskHistory.task_id == task.id
    ).order_by(
        TaskHistory.created_at.desc(),
        TaskHistory.id.desc()
    ).all()

    return templates.TemplateResponse(
        request=request,
        name="task_details.html",
        context={
            "user": current_user,
            "task": task,
            "project": task.project,
            "assignee": task.assignee,
            "created_by": task.project.owner if task.project else None,
            "history": history,
            "latest_submission": task.latest_submission,
            "previous_submissions": task.submissions[1:],
            "reviews": task.reviews,
            "today": date.today(),
            "csrf_token": get_csrf_token(request),
        }
    )


@router.post("/web/projects/{project_id}/tasks", status_code=201)
def create_task_web(
    project_id: int,
    task_data: TaskCreate,
    csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    if current_user.role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Only managers can create tasks."
        )

    project = db.query(Project).filter(
        Project.id == project_id,
        Project.owner_id == current_user.id
    ).first()

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found."
        )

    assignee_ids = []

    if task_data.assigned_to_ids:
        for raw_id in task_data.assigned_to_ids:
            try:
                intern_id = int(raw_id)
            except (TypeError, ValueError):
                raise HTTPException(
                    status_code=400,
                    detail="Choose valid interns to assign.",
                )

            if intern_id not in assignee_ids:
                assignee_ids.append(intern_id)
    elif task_data.assigned_to is not None:
        assignee_ids = [task_data.assigned_to]

    assignees = []

    if assignee_ids:
        users = db.query(User).filter(
            User.id.in_(assignee_ids)
        ).all()
        users_by_id = {user.id: user for user in users}

        missing_ids = [
            intern_id for intern_id in assignee_ids
            if intern_id not in users_by_id
        ]

        if missing_ids:
            raise HTTPException(
                status_code=404,
                detail="One or more assigned users were not found."
            )

        for intern_id in assignee_ids:
            assignee = users_by_id[intern_id]

            if assignee.role != "intern":
                raise HTTPException(
                    status_code=400,
                    detail="Tasks can only be assigned to interns."
                )

            if not assignee.is_active:
                raise HTTPException(
                    status_code=400,
                    detail="Tasks cannot be assigned to inactive interns."
                )

            if assignee.manager_id != current_user.id:
                raise HTTPException(
                    status_code=403,
                    detail="You can assign tasks only to your own interns."
                )

            assignees.append(assignee)
    else:
        assignees = [None]

    # A single assignment keeps its original semantics. When several interns
    # are chosen, one task copy is created per intern and the copies share a
    # group id so the manager can see they belong together.
    task_group_id = uuid.uuid4().hex if len(assignees) > 1 else None
    created_tasks = []

    try:
        for assignee in assignees:
            new_task = Task(
                title=task_data.title,
                description=task_data.description,
                expected_deliverables=task_data.expected_deliverables,
                project_id=project.id,
                assigned_to=assignee.id if assignee else None,
                task_group_id=task_group_id,
                issue_type=task_data.issue_type,
                priority=task_data.priority,
                due_date=task_data.due_date,
            )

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

            if assignee is not None:
                notify_task_assigned(db, new_task, assignee)

            created_tasks.append(new_task)

        db.commit()

        for created_task in created_tasks:
            db.refresh(created_task)
    except Exception:
        db.rollback()
        raise

    first_task = created_tasks[0]

    return {
        "id": first_task.id,
        "issue_key": first_task.issue_key,
        "title": first_task.title,
        "task_ids": [task.id for task in created_tasks],
        "created_count": len(created_tasks),
        "message": (
            f"Task created for {len(created_tasks)} interns."
            if len(created_tasks) > 1
            else "Task created successfully."
        ),
    }


@router.post("/web/tasks/{task_id}/status")
def update_intern_task_status_web(
    task_id: int,
    status_value: str = Body(..., embed=True, alias="status"),
    csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    if current_user.role != "intern":
        raise HTTPException(
            status_code=403,
            detail="Only interns can update their own task status."
        )

    allowed_statuses = {"pending", "in_progress"}

    if status_value not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail="Interns can move tasks to pending or in_progress. Submit for review to move a task to in_review."
        )

    task = db.query(Task).filter(
        Task.id == task_id,
        Task.assigned_to == current_user.id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found or not assigned to you."
        )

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

    return {
        "message": "Task status updated successfully.",
        "task_id": task.id,
        "status": task.status,
    }


@router.post("/web/tasks/{task_id}/submit")
async def submit_task_web(
    task_id: int,
    work_summary: str = Form(...),
    deliverables: str = Form(...),
    github_url: str = Form(""),
    additional_notes: str = Form(""),
    supporting_document: UploadFile | None = File(None),
    csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    if current_user.role != "intern":
        raise HTTPException(
            status_code=403,
            detail="Only interns can submit their own work."
        )

    work_summary = (work_summary or "").strip()
    deliverables = (deliverables or "").strip()
    github_url = (github_url or "").strip() or None
    additional_notes = (additional_notes or "").strip() or None

    if not work_summary:
        raise HTTPException(
            status_code=400,
            detail="Add a work summary before submitting for review."
        )

    if len(work_summary) > 5000:
        raise HTTPException(
            status_code=400,
            detail="Work summary must be 5000 characters or fewer."
        )

    if not deliverables:
        raise HTTPException(
            status_code=400,
            detail="List the completed deliverables before submitting for review."
        )

    if len(deliverables) > 5000:
        raise HTTPException(
            status_code=400,
            detail="Deliverables must be 5000 characters or fewer."
        )

    if additional_notes and len(additional_notes) > 2000:
        raise HTTPException(
            status_code=400,
            detail="Additional notes must be 2000 characters or fewer."
        )

    if github_url:
        if len(github_url) > 500:
            raise HTTPException(
                status_code=400,
                detail="Repository link must be 500 characters or fewer."
            )

        parsed_url = urlparse(github_url)

        if (
            parsed_url.scheme not in {"http", "https"}
            or not parsed_url.netloc
        ):
            raise HTTPException(
                status_code=400,
                detail="Repository link must be a valid http:// or https:// URL."
            )

    task = db.query(Task).filter(
        Task.id == task_id,
        Task.assigned_to == current_user.id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found or not assigned to you."
        )

    if task.status != "in_progress":
        raise HTTPException(
            status_code=400,
            detail="Start the task before submitting it for review."
        )

    file_data = None
    file_name = None

    if supporting_document is not None and supporting_document.filename:
        file_name = supporting_document.filename
        file_data = await supporting_document.read(MAX_UPLOAD_BYTES + 1)

    submitted_at = datetime.now(timezone.utc)

    is_resubmission = db.query(TaskSubmission).filter(
        TaskSubmission.task_id == task.id
    ).count() > 0

    submission = TaskSubmission(
        task_id=task.id,
        intern_id=current_user.id,
        work_summary=work_summary,
        deliverables=deliverables,
        github_url=github_url,
        additional_notes=additional_notes,
        submitted_at=submitted_at,
    )

    saved_attachment_path = None

    try:
        db.add(submission)
        db.flush()

        if file_data is not None:
            try:
                attachment_data = save_upload(
                    task_id=task.id,
                    filename=file_name,
                    data=file_data,
                )
            except ValueError as exc:
                db.rollback()
                raise HTTPException(
                    status_code=400,
                    detail=str(exc),
                )

            saved_attachment_path = attachment_data["storage_path"]

            db.add(
                TaskAttachment(
                    submission_id=submission.id,
                    uploaded_by=current_user.id,
                    **attachment_data,
                )
            )

        previous_status = task.status
        task.submission_text = work_summary
        task.submission_url = github_url
        task.submitted_at = submitted_at
        task.review_feedback = None
        task.reviewed_at = None
        task.reviewed_by = None
        task.status = "in_review"

        record_task_history(
            db=db,
            task=task,
            user=current_user,
            action="submitted",
            from_status=previous_status,
            to_status="in_review",
            note=work_summary,
            submission=submission,
        )

        notify_manager_task_submitted(
            db,
            task,
            current_user,
            is_resubmission=is_resubmission,
        )

        db.commit()
        db.refresh(submission)
        db.refresh(task)
    except HTTPException:
        raise
    except Exception:
        db.rollback()

        if saved_attachment_path:
            delete_stored_file(saved_attachment_path)

        raise

    return {
        "message": "Work submitted for manager review.",
        "task_id": task.id,
        "submission_id": submission.id,
        "status": task.status,
        "submitted_at": task.submitted_at.isoformat(),
        "attachment_count": len(submission.attachments),
    }


@router.post("/web/manager/tasks/{task_id}/review")
def review_task_web(
    task_id: int,
    payload: dict = Body(...),
    csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    if current_user.role != "manager":
        raise HTTPException(
            status_code=403,
            detail="Only managers can review tasks."
        )

    action = (payload.get("action") or "").strip()
    feedback = (payload.get("feedback") or "").strip() or None

    if action not in {"approve", "request_changes"}:
        raise HTTPException(
            status_code=400,
            detail="Review action must be approve or request_changes."
        )

    if action == "request_changes" and not feedback:
        raise HTTPException(
            status_code=400,
            detail="Add feedback explaining what the intern should change."
        )

    if feedback and len(feedback) > 4000:
        raise HTTPException(
            status_code=400,
            detail="Review feedback must be 4000 characters or fewer."
        )

    task = db.query(Task).join(
        Project, Task.project_id == Project.id
    ).filter(
        Task.id == task_id,
        Project.owner_id == current_user.id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found."
        )

    if task.status != "in_review":
        raise HTTPException(
            status_code=400,
            detail="Only tasks that are in review can be approved or sent back."
        )

    latest_submission = db.query(TaskSubmission).filter(
        TaskSubmission.task_id == task.id
    ).order_by(TaskSubmission.id.desc()).first()

    previous_status = task.status
    task.status = "completed" if action == "approve" else "in_progress"
    task.review_feedback = feedback
    task.reviewed_at = datetime.now(timezone.utc)
    task.reviewed_by = current_user.id

    review = TaskReview(
        task_id=task.id,
        submission_id=latest_submission.id if latest_submission else None,
        reviewer_id=current_user.id,
        action=action,
        feedback=feedback,
        created_at=task.reviewed_at,
    )
    db.add(review)

    record_task_history(
        db=db,
        task=task,
        user=current_user,
        action="approved" if action == "approve" else "changes_requested",
        from_status=previous_status,
        to_status=task.status,
        note=feedback,
        submission=latest_submission,
    )

    if action == "approve":
        notify_task_approved(db, task)
    else:
        notify_changes_requested(db, task, feedback)

    db.commit()
    db.refresh(task)

    return {
        "message": (
            "Task approved successfully."
            if action == "approve"
            else "Task sent back to the intern."
        ),
        "task_id": task.id,
        "status": task.status,
        "review_feedback": task.review_feedback,
    }


@router.get("/web/tasks/{task_id}/attachments/{attachment_id}")
def download_task_attachment(
    task_id: int,
    attachment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
    attachment = db.query(TaskAttachment).join(
        TaskSubmission, TaskAttachment.submission_id == TaskSubmission.id
    ).filter(
        TaskAttachment.id == attachment_id,
        TaskSubmission.task_id == task_id,
    ).first()

    if attachment is None:
        raise HTTPException(
            status_code=404,
            detail="Attachment not found."
        )

    task = attachment.submission.task

    is_assigned_intern = (
        current_user.role == "intern"
        and task.assigned_to == current_user.id
    )
    is_owning_manager = (
        current_user.role == "manager"
        and task.project is not None
        and task.project.owner_id == current_user.id
    )

    if not (is_assigned_intern or is_owning_manager):
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this attachment."
        )

    try:
        stored_path = resolve_storage_path(attachment.storage_path)
    except ValueError:
        raise HTTPException(
            status_code=404,
            detail="Attachment file not found."
        )

    if not stored_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Attachment file not found."
        )

    return FileResponse(
        path=stored_path,
        media_type=attachment.content_type or "application/octet-stream",
        filename=attachment.original_filename,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/logout")
def logout(
    request: Request,
    csrf_token: str = Form(...)
):
    validate_csrf(request, csrf_token)

    response = RedirectResponse(
        url="/login",
        status_code=303
    )

    response.delete_cookie(
        key="access_token",
        path="/",
        httponly=True,
        samesite="lax"
    )

    return response
