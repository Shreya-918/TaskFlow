import base64
import unittest
from datetime import datetime, timezone

from fastapi.testclient import TestClient

import main  # noqa: F401  (registers models and creates tables)
from core.avatars import delete_avatar, resolve_avatar_path
from core.db import SessionLocal
from core.jwt_helper import create_access_token
from core.security import hash_password, verify_password
from models.notification_model import Notification
from models.project_model import Project
from models.task_attachment_model import TaskAttachment
from models.task_history_model import TaskHistory
from models.task_model import Task
from models.task_review_model import TaskReview
from models.task_submission_model import TaskSubmission
from models.user_model import User


PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
    "/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


class TeamAndProfileFeatureTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.suffix = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
        self.counter = 0
        self.user_ids = []
        self.project_ids = []
        self.task_ids = []

    def tearDown(self):
        db = SessionLocal()

        try:
            for task_id in self.task_ids:
                db.query(Notification).filter(
                    Notification.task_id == task_id
                ).delete(synchronize_session=False)
                db.query(TaskHistory).filter(
                    TaskHistory.task_id == task_id
                ).delete(synchronize_session=False)
                db.query(TaskReview).filter(
                    TaskReview.task_id == task_id
                ).delete(synchronize_session=False)

                submission_ids = [
                    row[0]
                    for row in db.query(TaskSubmission.id)
                    .filter(TaskSubmission.task_id == task_id)
                    .all()
                ]

                if submission_ids:
                    db.query(TaskAttachment).filter(
                        TaskAttachment.submission_id.in_(submission_ids)
                    ).delete(synchronize_session=False)

                db.query(TaskSubmission).filter(
                    TaskSubmission.task_id == task_id
                ).delete(synchronize_session=False)
                db.query(Task).filter(Task.id == task_id).delete(
                    synchronize_session=False
                )

            for project_id in self.project_ids:
                db.query(Project).filter(Project.id == project_id).delete(
                    synchronize_session=False
                )

            if self.user_ids:
                users = db.query(User).filter(
                    User.id.in_(self.user_ids)
                ).all()

                for user in users:
                    delete_avatar(user.avatar_path)

                db.query(Notification).filter(
                    Notification.user_id.in_(self.user_ids)
                ).delete(synchronize_session=False)
                db.query(User).filter(
                    User.id.in_(self.user_ids)
                ).update(
                    {User.manager_id: None},
                    synchronize_session=False,
                )
                db.query(User).filter(
                    User.id.in_(self.user_ids)
                ).delete(synchronize_session=False)

            db.commit()
        finally:
            db.close()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def unique(self, prefix: str) -> str:
        self.counter += 1
        return f"{prefix}-{self.suffix}-{self.counter}"

    def create_user(self, role: str, *, manager_id: int | None = None) -> int:
        db = SessionLocal()

        try:
            username = self.unique(role)
            user = User(
                username=username,
                email=f"{username}@example.com",
                password=hash_password("TestPass123!"),
                role=role,
                manager_id=manager_id,
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            self.user_ids.append(user.id)
            return user.id
        finally:
            db.close()

    def create_project(self, manager_id: int, name: str = "Test project") -> int:
        db = SessionLocal()

        try:
            project = Project(
                name=f"{name} {self.unique('project')}",
                description="Feature test project",
                owner_id=manager_id,
            )
            db.add(project)
            db.commit()
            db.refresh(project)
            self.project_ids.append(project.id)
            return project.id
        finally:
            db.close()

    def login(self, user_id: int) -> None:
        self.client.cookies.clear()
        token = create_access_token({"sub": str(user_id)})
        self.client.cookies.set("access_token", token)
        self.client.get("/login")
        self.assertTrue(self.client.cookies.get("csrf_token"))

    def csrf(self) -> str:
        token = self.client.cookies.get("csrf_token")

        if not token:
            self.client.get("/login")
            token = self.client.cookies.get("csrf_token")

        self.assertTrue(token)
        return token

    # ------------------------------------------------------------------
    # Team assignment
    # ------------------------------------------------------------------

    def test_manager_assigns_self_registered_intern_from_team_panel(self):
        manager_id = self.create_user("manager")
        intern_id = self.create_user("intern")

        self.login(manager_id)

        dashboard = self.client.get("/manager/dashboard-v2")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(
            f'data-assign-intern="{intern_id}"',
            dashboard.text,
        )

        response = self.client.post(
            "/web/team/assign-intern",
            json={"intern_id": intern_id},
            headers={"X-CSRF-Token": self.csrf()},
        )
        self.assertEqual(response.status_code, 200, response.text)

        db = SessionLocal()

        try:
            intern = db.query(User).filter(User.id == intern_id).first()
            self.assertEqual(intern.manager_id, manager_id)
        finally:
            db.close()

        # An intern cannot be assigned twice.
        response = self.client.post(
            "/web/team/assign-intern",
            json={"intern_id": intern_id},
            headers={"X-CSRF-Token": self.csrf()},
        )
        self.assertEqual(response.status_code, 409, response.text)

    def test_assign_endpoint_rejects_manager_role(self):
        manager_id = self.create_user("manager")
        other_manager_id = self.create_user("manager")

        self.login(manager_id)

        response = self.client.post(
            "/web/team/assign-intern",
            json={"intern_id": other_manager_id},
            headers={"X-CSRF-Token": self.csrf()},
        )
        self.assertEqual(response.status_code, 400, response.text)

    def test_assign_endpoint_requires_csrf(self):
        manager_id = self.create_user("manager")
        intern_id = self.create_user("intern")

        self.login(manager_id)

        response = self.client.post(
            "/web/team/assign-intern",
            json={"intern_id": intern_id},
        )
        self.assertEqual(response.status_code, 403, response.text)

    # ------------------------------------------------------------------
    # Multi-intern task copies
    # ------------------------------------------------------------------

    def test_one_task_action_creates_a_copy_for_each_intern(self):
        manager_id = self.create_user("manager")
        intern_a = self.create_user("intern", manager_id=manager_id)
        intern_b = self.create_user("intern", manager_id=manager_id)
        project_id = self.create_project(manager_id)

        self.login(manager_id)

        response = self.client.post(
            f"/web/projects/{project_id}/tasks",
            json={
                "title": "Shared research task",
                "description": "Prepare notes",
                "assigned_to_ids": [intern_a, intern_b],
                "issue_type": "task",
                "priority": "medium",
            },
            headers={"X-CSRF-Token": self.csrf()},
        )
        self.assertEqual(response.status_code, 201, response.text)

        data = response.json()
        self.assertEqual(data["created_count"], 2)
        created_ids = data["task_ids"]
        self.assertEqual(len(created_ids), 2)
        self.task_ids.extend(created_ids)

        db = SessionLocal()

        try:
            tasks = db.query(Task).filter(
                Task.id.in_(created_ids)
            ).all()
            self.assertEqual(
                {task.assigned_to for task in tasks},
                {intern_a, intern_b},
            )
            self.assertEqual(len({task.task_group_id for task in tasks}), 1)
            self.assertIsNotNone(tasks[0].task_group_id)

            notifications = db.query(Notification).filter(
                Notification.task_id.in_(created_ids),
                Notification.notification_type == "task_assigned",
            ).all()
            self.assertEqual(
                {notification.user_id for notification in notifications},
                {intern_a, intern_b},
            )
        finally:
            db.close()

    # ------------------------------------------------------------------
    # Profile editing and photo upload
    # ------------------------------------------------------------------

    def test_profile_update_and_photo_upload_then_removal(self):
        user_id = self.create_user("manager")
        self.login(user_id)

        response = self.client.post(
            "/web/profile/update",
            data={
                "full_name": "Ada Lovelace",
                "bio": "Building analytical engines.",
                "skills": "Python, SQL, Analytics",
                "csrf_token": self.csrf(),
            },
            files={
                "avatar": ("photo.png", PNG_1PX, "image/png"),
            },
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("success=profile_updated", response.headers["location"])

        db = SessionLocal()

        try:
            user = db.query(User).filter(User.id == user_id).first()
            self.assertEqual(user.full_name, "Ada Lovelace")
            self.assertEqual(user.bio, "Building analytical engines.")
            self.assertEqual(user.skills, "Python, SQL, Analytics")
            self.assertTrue(user.avatar_path)
            self.assertTrue(verify_password("TestPass123!", user.password))

            stored_path = resolve_avatar_path(user.avatar_path)
            self.assertTrue(stored_path.is_file())
            avatar_path = user.avatar_path
        finally:
            db.close()

        photo = self.client.get(f"/users/{user_id}/avatar")
        self.assertEqual(photo.status_code, 200)
        self.assertEqual(photo.headers["content-type"], "image/png")

        profile = self.client.get("/profile")
        self.assertEqual(profile.status_code, 200)
        self.assertIn("Ada Lovelace", profile.text)
        self.assertIn("Python", profile.text)
        self.assertIn("Activity &amp; learning summary", profile.text)

        response = self.client.post(
            "/web/profile/update",
            data={
                "full_name": "Ada Lovelace",
                "bio": "Building analytical engines.",
                "skills": "Python, SQL, Analytics",
                "remove_photo": "1",
                "csrf_token": self.csrf(),
            },
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 303, response.text)

        db = SessionLocal()

        try:
            user = db.query(User).filter(User.id == user_id).first()
            self.assertIsNone(user.avatar_path)
        finally:
            db.close()

        self.assertFalse(resolve_avatar_path(avatar_path).exists())

    def test_profile_photo_rejects_wrong_type_and_oversized_file(self):
        user_id = self.create_user("intern")
        self.login(user_id)

        response = self.client.post(
            "/web/profile/update",
            data={
                "full_name": "Test Intern",
                "csrf_token": self.csrf(),
            },
            files={
                "avatar": ("photo.png", b"not really a png", "image/png"),
            },
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("error=photo_invalid", response.headers["location"])

        oversized = PNG_1PX + b"\x00" * (2 * 1024 * 1024)

        response = self.client.post(
            "/web/profile/update",
            data={
                "full_name": "Test Intern",
                "csrf_token": self.csrf(),
            },
            files={
                "avatar": ("large.png", oversized, "image/png"),
            },
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("error=photo_too_large", response.headers["location"])

        db = SessionLocal()

        try:
            user = db.query(User).filter(User.id == user_id).first()
            self.assertIsNone(user.avatar_path)
        finally:
            db.close()

    def test_profile_summary_lists_project_and_activity(self):
        manager_id = self.create_user("manager")
        intern_id = self.create_user("intern", manager_id=manager_id)
        project_id = self.create_project(manager_id, name="Onboarding app")

        db = SessionLocal()

        try:
            task = Task(
                title="Build the welcome screen",
                project_id=project_id,
                assigned_to=intern_id,
                status="completed",
                issue_type="task",
                priority="medium",
            )
            db.add(task)
            db.commit()
            db.refresh(task)
            self.task_ids.append(task.id)
        finally:
            db.close()

        self.login(intern_id)
        profile = self.client.get("/profile")
        self.assertEqual(profile.status_code, 200)
        self.assertIn("Onboarding app", profile.text)
        self.assertIn("Build the welcome screen", profile.text)
        self.assertIn("Completed", profile.text)

    # ------------------------------------------------------------------
    # API fan-out and avatar rendering smoke tests
    # ------------------------------------------------------------------

    def test_jwt_task_creation_fans_out_to_multiple_interns(self):
        manager_id = self.create_user("manager")
        intern_a = self.create_user("intern", manager_id=manager_id)
        intern_b = self.create_user("intern", manager_id=manager_id)
        project_id = self.create_project(manager_id)
        title = self.unique("JWT fan out")

        token = create_access_token({"sub": str(manager_id)})
        response = self.client.post(
            f"/projects/{project_id}/tasks/",
            json={
                "title": title,
                "assigned_to_ids": [intern_a, intern_b],
                "issue_type": "task",
                "priority": "medium",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 201, response.text)

        db = SessionLocal()

        try:
            tasks = db.query(Task).filter(
                Task.project_id == project_id,
                Task.title == title,
            ).all()
            self.assertEqual(len(tasks), 2)
            self.assertEqual(
                {task.assigned_to for task in tasks},
                {intern_a, intern_b},
            )
            self.assertEqual(len({task.task_group_id for task in tasks}), 1)
            self.task_ids.extend(task.id for task in tasks)
        finally:
            db.close()

    def test_avatar_initials_render_on_dashboard_project_and_profile(self):
        manager_id = self.create_user("manager")
        intern_id = self.create_user("intern", manager_id=manager_id)
        self.create_project(manager_id)

        self.login(manager_id)

        for path in ("/manager/dashboard-v2", "/manager/projects"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIn('class="avatar"', response.text)

        response = self.client.get("/profile")
        self.assertEqual(response.status_code, 200, "/profile")
        self.assertIn('class="profile-avatar"', response.text)

        self.login(intern_id)

        response = self.client.get("/intern/dashboard")
        self.assertEqual(response.status_code, 200, "/intern/dashboard")
        self.assertIn('class="avatar"', response.text)

        response = self.client.get("/profile")
        self.assertEqual(response.status_code, 200, "/profile")
        self.assertIn('class="profile-avatar"', response.text)


if __name__ == "__main__":
    unittest.main()
