
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from core.jwt_helper import create_access_token, get_current_user_from_cookie
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from datetime import date, timedelta

from core.db import get_db
from core.security import verify_password
from models.user_model import User
from models.project_model import Project
from models.task_model import Task

from schemas.projects_pydantic import ProjectCreate

from fastapi.responses import RedirectResponse

router = APIRouter(tags=["Frontend"])

templates = Jinja2Templates(directory="frontend/templates")


@router.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={}
    )


@router.get("/signup")
def signup_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="signup.html",
        context={}
    )


@router.post("/web/login")
def web_login(
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.email == email).first()

    if user is None or not verify_password(password, user.password):
        return RedirectResponse(
            url="/login?error=invalid",
            status_code=303
        )

    access_token = create_access_token(
        data={"sub": str(user.id)}
    )

    response = RedirectResponse(
        url="/manager/dashboard-v2" if user.role == "manager"
        else "/intern/dashboard",
        status_code=303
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

    return response

@router.get("/intern/dashboard")
def intern_dashboard(
    request: Request,
    current_user: User = Depends(get_current_user_from_cookie)
):
    # Check whether the logged-in user is an intern
    if current_user.role != "intern":
        raise HTTPException(
            status_code=403,
            detail="Access denied. Interns only."
        )

    return templates.TemplateResponse(
        request=request,
        name="intern_dashboard.html",
        context={"user": current_user}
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

    return templates.TemplateResponse(
        request=request,
        name="projects.html",
        context={
            "user": current_user,
            "projects": projects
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
            "project": project
        }
    )

@router.post("/web/projects/create")
def create_project_web(
    name: str = Form(...),
    description: str = Form(""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_cookie)
):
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

    status_counts = {
        "pending": 0,
        "in_progress": 0,
        "completed": 0,
    }

    tasks_by_status = {
        "pending": [],
        "in_progress": [],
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
        }
    )


@router.post("/logout")
def logout():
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
