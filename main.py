from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

from core.db import Base, engine, SessionLocal
from core.csrf import CSRF_COOKIE_NAME, CSRF_MAX_AGE, generate_csrf_token
from core.jwt_helper import verify_access_token
from models.user_model import User
from models.project_model import Project
from models.task_model import Task
from models.task_history_model import TaskHistory
from models.task_submission_model import TaskSubmission
from models.task_attachment_model import TaskAttachment
from models.task_review_model import TaskReview
from models.notification_model import Notification
from models.manager_invitation_model import ManagerInvitation

from routers.auth_API import router as auth_router
from routers.projects_API import router as projects_router 
from routers.tasks_API import router as tasks_router
from routers.my_tasks_API import router as my_tasks_router
from routers.users_API import router as users_router
from routers.notifications_API import router as notifications_router
from routers.invitations_API import router as invitations_router

from routers.frontend_API import router as frontend_router



Base.metadata.create_all(bind=engine)


app = FastAPI(
    title="TaskFlow API"
)


@app.middleware("http")
async def csrf_cookie_middleware(request, call_next):
    token = request.cookies.get(CSRF_COOKIE_NAME)
    set_cookie = token is None

    if set_cookie:
        token = generate_csrf_token()

    request.state.csrf_token = token

    response = await call_next(request)

    if set_cookie:
        response.set_cookie(
            key=CSRF_COOKIE_NAME,
            value=token,
            httponly=False,
            secure=request.url.scheme == "https",
            samesite="lax",
            max_age=CSRF_MAX_AGE,
            path="/",
        )

    return response


_PASSWORD_CHANGE_PROTECTED_PREFIXES = (
    "/manager",
    "/intern",
    "/notifications",
    "/web/manager",
    "/web/intern",
)


@app.middleware("http")
async def enforce_password_change_middleware(request, call_next):
    path = request.url.path

    if path.startswith(_PASSWORD_CHANGE_PROTECTED_PREFIXES):
        token = request.cookies.get("access_token")

        if token:
            user_id = verify_access_token(token)

            if user_id is not None:
                db = SessionLocal()

                try:
                    user = db.query(User).filter(
                        User.id == user_id
                    ).first()

                    if user is not None and user.must_change_password:
                        return RedirectResponse(
                            url="/profile",
                            status_code=303,
                        )
                finally:
                    db.close()

    return await call_next(request)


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
app.include_router(notifications_router)
app.include_router(invitations_router)

app.include_router(frontend_router)
