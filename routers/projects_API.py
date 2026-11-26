
from fastapi import APIRouter, Depends, HTTPException,Query
from sqlalchemy.orm import Session

from core.jwt_helper import get_current_user,manager_required
from core.db import get_db
from models.project_model import Project
from models.user_model import User
from schemas.projects_pydantic import ProjectCreate, ProjectResponse,ProjectUpdate

router = APIRouter(prefix="/projects", tags=["Projects"])

@router.post("/", response_model=ProjectResponse, status_code=201)
def create_project(
    project_data: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(manager_required)
):
    new_project = Project(
        name=project_data.name,
        description=project_data.description,
        owner_id=current_user.id
    )

    db.add(new_project)
    db.commit()
    db.refresh(new_project)

    return new_project



@router.get("/", response_model=list[ProjectResponse])
def get_my_projects(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(Project)

    if current_user.role == "manager":
        query = query.filter(Project.owner_id == current_user.id)

    elif current_user.role == "intern":
        query = query.filter(
            Project.tasks.any(
                Project.tasks.property.mapper.class_.assigned_to == current_user.id
            )
        )

    else:
        return []

    return (
        query.order_by(Project.id)
        .offset(skip)
        .limit(limit)
        .all()
    )



@router.get("/filter", response_model=list[ProjectResponse])
def filter_projects(
    name: str | None = None,
    is_completed: bool | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(Project).filter(
        Project.owner_id == current_user.id
    )

    if name is not None:
        query = query.filter(
            Project.name.ilike(f"%{name}%")
        )

    if is_completed is not None:
        query = query.filter(
            Project.is_completed == is_completed
        )

    return query.all()



@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(Project).filter(Project.id == project_id)

    if current_user.role == "manager":
        query = query.filter(Project.owner_id == current_user.id)

    elif current_user.role == "intern":
        from models.task_model import Task

        query = query.filter(
            Project.owner_id == current_user.manager_id,
            Project.tasks.any(Task.assigned_to == current_user.id)
        )

    else:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    project = query.first()

    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )

    return project


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: int,
    project_data: ProjectUpdate,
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
   
    update_data = project_data.model_dump(exclude_unset=True)

    for key, value in update_data.items():
        setattr(project, key, value)

    db.commit()
    db.refresh(project)

    return project


@router.delete("/{project_id}")
def delete_project(
    project_id: int,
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

    db.delete(project)
    db.commit()



    return {
        "message": "Project deleted successfully",
        "project_id": project_id
    }



