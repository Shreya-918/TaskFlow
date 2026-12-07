import unittest
from datetime import datetime, timezone

from fastapi.testclient import TestClient

import main  # noqa: F401  (registers models and creates tables)
from core.db import SessionLocal
from core.jwt_helper import create_access_token
from models.manager_invitation_model import ManagerInvitation
from models.notification_model import Notification
from models.project_model import Project
from models.task_attachment_model import TaskAttachment
from models.task_history_model import TaskHistory
from models.task_model import Task
from models.task_review_model import TaskReview
from models.task_submission_model import TaskSubmission
from models.user_model import User


class ManagerRegistrationTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.suffix = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
        self.counter = 0
        self.created_user_ids = []
        self.created_invitation_ids = []
        self.created_project_ids = []
        self.created_task_ids = []

    def tearDown(self):
        db = SessionLocal()

        try:
            for task_id in self.created_task_ids:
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

            for project_id in self.created_project_ids:
                db.query(Project).filter(Project.id == project_id).delete(
                    synchronize_session=False
                )

            for invitation_id in self.created_invitation_ids:
                db.query(ManagerInvitation).filter(
                    ManagerInvitation.id == invitation_id
                ).delete(synchronize_session=False)

            for user_id in self.created_user_ids:
                db.query(Notification).filter(
                    Notification.user_id == user_id
                ).delete(synchronize_session=False)

            if self.created_user_ids:
                db.query(User).filter(
                    User.id.in_(self.created_user_ids)
                ).update(
                    {User.manager_id: None},
                    synchronize_session=False,
                )

            for user_id in self.created_user_ids:
                db.query(User).filter(User.id == user_id).delete(
                    synchronize_session=False
                )

            db.commit()
        finally:
            db.close()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def unique(self, prefix: str) -> str:
        self.counter += 1
        return f"{prefix}-{self.suffix}-{self.counter}"

    def email(self, prefix: str = "user") -> str:
        return f"{self.unique(prefix)}@example.com"

    def signup(
        self,
        *,
        username: str,
        email: str,
        password: str = "TestPass123!",
        extra: dict | None = None,
    ):
        payload = {
            "username": username,
            "email": email,
            "password": password,
        }

        if extra:
            payload.update(extra)

        return self.client.post("/auth/signup", json=payload)

    def signup_intern(self, *, prefix: str = "intern") -> dict:
        self.client.cookies.clear()
        response = self.signup(
            username=self.unique(prefix),
            email=self.email(prefix),
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.created_user_ids.append(data["id"])
        return data

    def bearer_headers(self, user_id: int) -> dict:
        token = create_access_token({"sub": str(user_id)})
        return {"Authorization": f"Bearer {token}"}

    def csrf_token(self) -> str:
        self.client.get("/login")
        token = self.client.cookies.get("csrf_token")
        self.assertTrue(token)
        return token

    def create_manager_account(
        self,
        *,
        email: str | None = None,
        full_name: str | None = "Test Manager",
        expires_in_days: int = 7,
    ) -> dict:
        email = email or self.email("manager")
        self.client.cookies.clear()

        payload = {
            "email": email,
            "expires_in_days": expires_in_days,
        }

        if full_name is not None:
            payload["full_name"] = full_name

        response = self.client.post(
            "/manager/invitations",
            json=payload,
            headers=self.bearer_headers(1),
        )
        self.assertEqual(response.status_code, 201, response.text)

        data = response.json()
        self.created_invitation_ids.append(data["id"])
        self.created_user_ids.append(data["created_user_id"])
        self.assertEqual(data["email"], email)
        self.assertTrue(data["temporary_password"])
        self.assertNotIn("code_hash", data)
        return data

    def web_login(self, *, email: str, password: str):
        token = self.csrf_token()
        return self.client.post(
            "/web/login",
            data={
                "email": email,
                "password": password,
                "csrf_token": token,
            },
            follow_redirects=False,
        )

    def change_password(
        self,
        *,
        current_password: str,
        new_password: str,
        confirm_password: str | None = None,
    ):
        token = self.client.cookies.get("csrf_token") or self.csrf_token()
        return self.client.post(
            "/web/profile/change-password",
            data={
                "current_password": current_password,
                "new_password": new_password,
                "confirm_password": (
                    confirm_password
                    if confirm_password is not None
                    else new_password
                ),
                "csrf_token": token,
            },
            follow_redirects=False,
        )

    def finish_manager_setup(
        self,
        *,
        email: str,
        temporary_password: str,
        new_password: str = "ManagerPass123!",
    ) -> int:
        """Sign in with the temporary password and replace it."""

        self.client.cookies.clear()
        response = self.web_login(
            email=email,
            password=temporary_password,
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertEqual(response.headers["location"], "/profile")

        response = self.change_password(
            current_password=temporary_password,
            new_password=new_password,
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("/manager/dashboard-v2", response.headers["location"])

        db = SessionLocal()

        try:
            user = db.query(User).filter(
                User.email == email.lower()
            ).first()
            self.assertIsNotNone(user)
            self.assertFalse(user.must_change_password)
            self.assertIsNone(user.temp_password_expires_at)
            self.assertIsNotNone(user.last_password_change_at)
            return user.id
        finally:
            db.close()

    def login_as(self, user_id: int, page: str) -> dict:
        self.client.cookies.clear()
        token = create_access_token({"sub": str(user_id)})
        self.client.cookies.set("access_token", token)

        response = self.client.get(page)
        self.assertEqual(response.status_code, 200, response.text)

        csrf_token = self.client.cookies.get("csrf_token")
        self.assertTrue(csrf_token)

        return {"X-CSRF-Token": csrf_token}

    # ------------------------------------------------------------------
    # Public signup
    # ------------------------------------------------------------------

    def test_intern_signup_forces_intern_role(self):
        self.client.cookies.clear()
        email = self.email("intern")
        response = self.signup(
            username=self.unique("intern"),
            email=email,
        )
        self.assertEqual(response.status_code, 200, response.text)

        data = response.json()
        self.created_user_ids.append(data["id"])
        self.assertEqual(data["role"], "intern")
        self.assertFalse(data["is_admin"])
        self.assertTrue(data["is_active"])
        self.assertFalse(data["must_change_password"])

        # Public signup cannot smuggle in a manager role or admin flag.
        response = self.signup(
            username=self.unique("role-injection"),
            email=self.email("role-injection"),
            extra={"role": "manager"},
        )
        self.assertEqual(response.status_code, 422, response.text)

        response = self.signup(
            username=self.unique("admin-injection"),
            email=self.email("admin-injection"),
            extra={"is_admin": True},
        )
        self.assertEqual(response.status_code, 422, response.text)

        # The old manager invitation signup path is gone.
        response = self.signup(
            username=self.unique("manager-signup"),
            email=self.email("manager-signup"),
            extra={
                "registration_type": "manager",
                "invitation_code": "anything",
            },
        )
        self.assertEqual(response.status_code, 422, response.text)

        # The intern only reaches intern routes.
        self.login_as(data["id"], "/intern/dashboard")
        response = self.client.get("/manager/dashboard-v2")
        self.assertEqual(response.status_code, 403, response.text)

        # The shared profile page works for interns too.
        profile = self.client.get("/profile")
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertIn(email, profile.text)
        self.assertIn("Intern", profile.text)
        self.assertIn(
            f'<div class="profile-avatar" aria-hidden="true">'
            f'{data["username"][:1].upper()}</div>',
            profile.text,
        )

        response = self.client.get("/settings", follow_redirects=False)
        self.assertEqual(response.status_code, 303, response.text)
        self.assertEqual(response.headers["location"], "/profile")

        response = self.client.post(
            "/projects/",
            json={"name": "Forbidden project"},
            headers=self.bearer_headers(data["id"]),
        )
        self.assertEqual(response.status_code, 403, response.text)

        response = self.client.get(
            "/manager/invitations",
            headers=self.bearer_headers(data["id"]),
        )
        self.assertEqual(response.status_code, 403, response.text)

    # ------------------------------------------------------------------
    # Administrator account creation
    # ------------------------------------------------------------------

    def test_existing_manager_is_an_administrator(self):
        db = SessionLocal()

        try:
            manager = db.query(User).filter(User.id == 1).first()
            self.assertIsNotNone(manager)
            self.assertEqual(manager.role, "manager")
            self.assertTrue(manager.is_admin)
        finally:
            db.close()

    def test_admin_creates_manager_with_one_time_password(self):
        email = self.email("created-manager")
        created = self.create_manager_account(
            email=email,
            full_name="Ada Lovelace",
        )

        self.assertEqual(created["status"], "pending")
        self.assertEqual(created["full_name"], "Ada Lovelace")
        self.assertEqual(created["username"], "ada.lovelace")
        self.assertNotIn("invitation_code", created)
        self.assertNotIn("code_hash", created)

        db = SessionLocal()

        try:
            user = db.query(User).filter(User.id == created["created_user_id"]).first()
            self.assertIsNotNone(user)
            self.assertEqual(user.role, "manager")
            self.assertFalse(user.is_admin)
            self.assertTrue(user.is_active)
            self.assertTrue(user.must_change_password)
            self.assertIsNotNone(user.temp_password_expires_at)
            self.assertNotEqual(user.password, created["temporary_password"])

            invitation = db.query(ManagerInvitation).filter(
                ManagerInvitation.id == created["id"]
            ).first()
            self.assertEqual(invitation.created_user_id, user.id)
            self.assertIsNone(invitation.used_at)
        finally:
            db.close()

        # The temporary password is never listed again.
        response = self.client.get(
            "/manager/invitations",
            headers=self.bearer_headers(1),
        )
        self.assertEqual(response.status_code, 200, response.text)
        listed = response.json()
        self.assertTrue(any(item["id"] == created["id"] for item in listed))

        for item in listed:
            self.assertNotIn("temporary_password", item)
            self.assertNotIn("invitation_code", item)
            self.assertNotIn("code_hash", item)

    def test_temporary_passwords_are_unique_per_account(self):
        first = self.create_manager_account()
        second = self.create_manager_account()

        self.assertNotEqual(
            first["temporary_password"],
            second["temporary_password"],
        )

    def test_manager_must_change_password_before_dashboard(self):
        created = self.create_manager_account(
            email=self.email("forced"),
            full_name="Grace Hopper",
        )
        email = created["email"]
        temporary_password = created["temporary_password"]

        self.client.cookies.clear()

        # API login is blocked until the password is changed.
        response = self.client.post(
            "/auth/login",
            json={"email": email, "password": temporary_password},
        )
        self.assertEqual(response.status_code, 403, response.text)

        # Web login redirects to the profile page.
        response = self.web_login(
            email=email,
            password=temporary_password,
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertEqual(response.headers["location"], "/profile")

        # Dashboard access is redirected back to the profile page.
        response = self.client.get(
            "/manager/dashboard-v2",
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertEqual(response.headers["location"], "/profile")

        # API access with a Bearer token is blocked until the change.
        response = self.client.get(
            "/projects/",
            headers=self.bearer_headers(created["created_user_id"]),
        )
        self.assertEqual(response.status_code, 403, response.text)

        profile = self.client.get("/profile")
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertIn("Grace Hopper", profile.text)
        self.assertIn(email, profile.text)
        self.assertIn("Manager", profile.text)
        self.assertIn(
            '<div class="profile-avatar" aria-hidden="true">G</div>',
            profile.text,
        )

        response = self.change_password(
            current_password=temporary_password,
            new_password="ManagerPass123!",
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("/manager/dashboard-v2", response.headers["location"])

        dashboard = self.client.get("/manager/dashboard-v2")
        self.assertEqual(dashboard.status_code, 200, dashboard.text)
        self.assertIn("Grace Hopper", dashboard.text)
        self.assertIn('<span class="avatar">G</span>', dashboard.text)

        # The temporary password no longer works; the new one does.
        self.client.cookies.clear()
        response = self.web_login(
            email=email,
            password=temporary_password,
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("error=invalid", response.headers["location"])

        response = self.web_login(
            email=email,
            password="ManagerPass123!",
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("/manager/dashboard-v2", response.headers["location"])

    def test_password_change_rejects_weak_and_mismatched_passwords(self):
        created = self.create_manager_account(
            email=self.email("validation"),
        )
        self.client.cookies.clear()
        response = self.web_login(
            email=created["email"],
            password=created["temporary_password"],
        )
        self.assertEqual(response.status_code, 303, response.text)

        response = self.change_password(
            current_password=created["temporary_password"],
            new_password="short1",
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("error=weak", response.headers["location"])

        response = self.change_password(
            current_password=created["temporary_password"],
            new_password="ManagerPass123!",
            confirm_password="DifferentPass123!",
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("error=mismatch", response.headers["location"])

        response = self.change_password(
            current_password="wrong-password",
            new_password="ManagerPass123!",
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("error=wrong_password", response.headers["location"])

    def test_admin_can_reset_manager_password(self):
        created = self.create_manager_account(
            email=self.email("reset"),
            full_name="Reset Manager",
        )
        self.finish_manager_setup(
            email=created["email"],
            temporary_password=created["temporary_password"],
        )

        self.client.cookies.clear()
        response = self.client.post(
            f"/manager/invitations/{created['id']}/reset-password",
            headers=self.bearer_headers(1),
        )
        self.assertEqual(response.status_code, 200, response.text)

        reset = response.json()
        self.assertTrue(reset["temporary_password"])
        self.assertNotEqual(
            reset["temporary_password"],
            created["temporary_password"],
        )
        self.assertEqual(reset["status"], "pending")
        self.assertNotIn("code_hash", reset)

        db = SessionLocal()

        try:
            user = db.query(User).filter(User.id == created["created_user_id"]).first()
            self.assertTrue(user.must_change_password)
            self.assertTrue(user.is_active)
            self.assertIsNotNone(user.temp_password_expires_at)
        finally:
            db.close()

        # The old password and the previous temporary password both fail.
        self.client.cookies.clear()
        response = self.web_login(
            email=created["email"],
            password="ManagerPass123!",
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("error=invalid", response.headers["location"])

        response = self.web_login(
            email=created["email"],
            password=created["temporary_password"],
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("error=invalid", response.headers["location"])

        # The freshly reset temporary password works.
        response = self.web_login(
            email=created["email"],
            password=reset["temporary_password"],
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertEqual(response.headers["location"], "/profile")

    def test_revoking_pending_manager_deactivates_the_account(self):
        created = self.create_manager_account(
            email=self.email("revoked"),
        )

        self.client.cookies.clear()
        response = self.client.post(
            f"/manager/invitations/{created['id']}/revoke",
            headers=self.bearer_headers(1),
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "revoked")

        db = SessionLocal()

        try:
            user = db.query(User).filter(User.id == created["created_user_id"]).first()
            self.assertFalse(user.is_active)
        finally:
            db.close()

        self.client.cookies.clear()
        response = self.web_login(
            email=created["email"],
            password=created["temporary_password"],
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertIn("error=inactive", response.headers["location"])

        # A reset re-enables a revoked account with a fresh password.
        self.client.cookies.clear()
        response = self.client.post(
            f"/manager/invitations/{created['id']}/reset-password",
            headers=self.bearer_headers(1),
        )
        self.assertEqual(response.status_code, 200, response.text)
        reactivated = response.json()
        self.assertEqual(reactivated["status"], "pending")

        self.client.cookies.clear()
        response = self.web_login(
            email=created["email"],
            password=reactivated["temporary_password"],
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertEqual(response.headers["location"], "/profile")

        # An accepted invitation cannot be revoked.
        accepted = self.create_manager_account(email=self.email("accepted"))
        self.finish_manager_setup(
            email=accepted["email"],
            temporary_password=accepted["temporary_password"],
        )

        self.client.cookies.clear()
        response = self.client.post(
            f"/manager/invitations/{accepted['id']}/revoke",
            headers=self.bearer_headers(1),
        )
        self.assertEqual(response.status_code, 409, response.text)

    def test_non_admin_manager_cannot_create_invitations(self):
        created = self.create_manager_account(
            email=self.email("plain-manager"),
        )
        manager_id = self.finish_manager_setup(
            email=created["email"],
            temporary_password=created["temporary_password"],
        )

        self.client.cookies.clear()
        response = self.client.post(
            "/manager/invitations",
            json={"email": self.email("blocked"), "expires_in_days": 7},
            headers=self.bearer_headers(manager_id),
        )
        self.assertEqual(response.status_code, 403, response.text)

        # The account-management panel is only rendered for administrators.
        self.login_as(manager_id, "/manager/dashboard-v2")
        dashboard = self.client.get("/manager/dashboard-v2")
        self.assertEqual(dashboard.status_code, 200, dashboard.text)
        self.assertNotIn('id="manager-invites"', dashboard.text)
        self.assertNotIn("Manager accounts", dashboard.text)

    def test_cookie_mutations_require_csrf(self):
        self.login_as(1, "/manager/dashboard-v2")

        response = self.client.post(
            "/manager/invitations",
            json={"email": self.email("csrf"), "expires_in_days": 7},
        )
        self.assertEqual(response.status_code, 403, response.text)

    # ------------------------------------------------------------------
    # Multiple-manager isolation
    # ------------------------------------------------------------------

    def test_two_managers_are_isolated(self):
        manager_a = 1

        manager_b_created = self.create_manager_account(
            email=self.email("manager-b"),
        )
        manager_b = self.finish_manager_setup(
            email=manager_b_created["email"],
            temporary_password=manager_b_created["temporary_password"],
        )

        intern_a = self.signup_intern(prefix="intern-a")
        intern_b = self.signup_intern(prefix="intern-b")

        self.client.cookies.clear()
        response = self.client.patch(
            f"/users/{intern_a['id']}/assign-manager",
            headers=self.bearer_headers(manager_a),
        )
        self.assertEqual(response.status_code, 200, response.text)

        response = self.client.patch(
            f"/users/{intern_b['id']}/assign-manager",
            headers=self.bearer_headers(manager_b),
        )
        self.assertEqual(response.status_code, 200, response.text)

        response = self.client.post(
            "/projects/",
            json={"name": self.unique("project-a")},
            headers=self.bearer_headers(manager_a),
        )
        self.assertEqual(response.status_code, 201, response.text)
        project_a = response.json()["id"]
        self.created_project_ids.append(project_a)

        response = self.client.post(
            "/projects/",
            json={"name": self.unique("project-b")},
            headers=self.bearer_headers(manager_b),
        )
        self.assertEqual(response.status_code, 201, response.text)
        project_b = response.json()["id"]
        self.created_project_ids.append(project_b)

        response = self.client.post(
            f"/projects/{project_a}/tasks/",
            json={
                "title": self.unique("task-a"),
                "assigned_to": intern_a["id"],
                "issue_type": "task",
                "priority": "medium",
            },
            headers=self.bearer_headers(manager_a),
        )
        self.assertEqual(response.status_code, 201, response.text)
        task_a = response.json()["id"]
        self.created_task_ids.append(task_a)

        response = self.client.post(
            f"/projects/{project_b}/tasks/",
            json={
                "title": self.unique("task-b"),
                "assigned_to": intern_b["id"],
                "issue_type": "task",
                "priority": "medium",
            },
            headers=self.bearer_headers(manager_b),
        )
        self.assertEqual(response.status_code, 201, response.text)
        task_b = response.json()["id"]
        self.created_task_ids.append(task_b)

        # API isolation.
        response = self.client.get(
            f"/projects/{project_b}",
            headers=self.bearer_headers(manager_a),
        )
        self.assertEqual(response.status_code, 404, response.text)

        response = self.client.get(
            f"/projects/{project_a}",
            headers=self.bearer_headers(manager_b),
        )
        self.assertEqual(response.status_code, 404, response.text)

        response = self.client.get(
            f"/projects/{project_b}/tasks/{task_b}",
            headers=self.bearer_headers(manager_a),
        )
        self.assertEqual(response.status_code, 404, response.text)

        response = self.client.get(
            f"/projects/{project_a}/tasks/{task_a}",
            headers=self.bearer_headers(manager_b),
        )
        self.assertEqual(response.status_code, 404, response.text)

        response = self.client.get(
            f"/projects/{project_a}/tasks/{task_a}",
            headers=self.bearer_headers(manager_a),
        )
        self.assertEqual(response.status_code, 200, response.text)

        response = self.client.get(
            f"/projects/{project_b}/tasks/{task_b}",
            headers=self.bearer_headers(manager_b),
        )
        self.assertEqual(response.status_code, 200, response.text)

        # Manager detail-page isolation.
        self.login_as(manager_a, "/manager/dashboard-v2")
        response = self.client.get(f"/manager/tasks/{task_b}")
        self.assertEqual(response.status_code, 404, response.text)

        dashboard_a = self.client.get("/manager/dashboard-v2")
        self.assertEqual(dashboard_a.status_code, 200)
        self.assertIn(intern_a["username"], dashboard_a.text)
        self.assertNotIn(intern_b["username"], dashboard_a.text)

        self.login_as(manager_b, "/manager/dashboard-v2")
        response = self.client.get(f"/manager/tasks/{task_a}")
        self.assertEqual(response.status_code, 404, response.text)

        dashboard_b = self.client.get("/manager/dashboard-v2")
        self.assertEqual(dashboard_b.status_code, 200)
        self.assertIn(intern_b["username"], dashboard_b.text)
        self.assertNotIn(intern_a["username"], dashboard_b.text)

        # Interns cannot enter manager routes.
        self.login_as(intern_a["id"], "/intern/dashboard")
        response = self.client.get("/manager/dashboard-v2")
        self.assertEqual(response.status_code, 403, response.text)


if __name__ == "__main__":
    unittest.main()
