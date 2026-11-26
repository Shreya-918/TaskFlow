from fastapi import FastAPI
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

from core.db import Base, engine
from models.user_model import User
from models.project_model import Project
from models.task_model import Task

from routers.auth_API import router as auth_router
from routers.projects_API import router as projects_router 
from routers.tasks_API import router as tasks_router
from routers.my_tasks_API import router as my_tasks_router
from routers.users_API import router as users_router

from routers.frontend_API import router as frontend_router



Base.metadata.create_all(bind=engine)


app = FastAPI(
    title="TaskFlow API"
)

templates = Jinja2Templates(directory="frontend/templates")

app.mount(
    "/static",
    StaticFiles(directory="frontend/static"),
    name="static"
)

app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(tasks_router)
app.include_router(my_tasks_router)
app.include_router(users_router)

app.include_router(frontend_router)
