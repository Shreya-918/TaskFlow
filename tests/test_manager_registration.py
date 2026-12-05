import hashlib
import unittest
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

import main  # noqa: F401  (registers models and creates tables)
from core.db import SessionLocal
from core.jwt_helper import create_access_token
from manager_invitation_service import create_invitation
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

            for invitation_id in self.created_invitation_ids:
                db.query(ManagerInvitation).filter(
                    ManagerInvitation.id == invitation_id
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

    def email(self, prefix: str = "user") -> str:
        return f"{self.unique(prefix)}@example.com"

    def signup(
        self,
        *,
        username: str,
        email: str,
        password: str = "TestPass123!",
        registration_type: str = "intern",
        invitation_code: str | None = None,
        extra: dict | None = None,
    ):
        payload = {
            "username": username,
            "email": email,
            "password": password,
            "registration_type": registration_type,
        }

        if invitation_code is not None:
            payload["invitation_code"] = invitation_code

        if extra:
            payload.update(extra)

        return self.client.post("/auth/signup", json=payload)

    def signup_user(
        self,
        *,
        prefix: str,
        registration_type: str = "intern",
        invitation_code: str | None = None,
        email: str | None = None,
    ) -> dict:
        email = email or self.email(prefix)
        response = self.signup(
            username=self.unique(prefix),
            email=email,
            registration_type=registration_type,
            invitation_code=invitation_code,
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.created_user_ids.append(data["id"])
        return data

    def create_invitation_record(
        self,
        email: str,
        *,
        days: int = 7,
        created_by_id: int | None = 1,
        expired: bool = False,
        used: bool = False,
        revoked: bool = False,
    ) -> tuple[int, str]:
        db = SessionLocal()

        try:
            invitation, code = create_invitation(
                db,
                email=email,
                created_by_id=created_by_id,
                expires_in_days=days,
            )

            now = datetime.now(timezone.utc)

            if expired:
                invitation.expires_at = now - timedelta(minutes=5)

            if used:
                invitation.used_at = now

            if revoked:
                invitation.revoked_at = now

            db.commit()
            db.refresh(invitation)
            self.created_invitation_ids.append(invitation.id)
            return invitation.id, code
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

    def bearer_headers(self, user_id: int) -> dict:
        token = create_access_token({"sub": str(user_id)})
        return {"Authorization": f"Bearer {token}"}

    # ------------------------------------------------------------------
    # Registration tests
    # ------------------------------------------------------------------

    def test_intern_signup_forces_intern_role(self):
        email = self.email("intern")
        response = self.signup(
            username=self.unique("intern"),
            email=email,
            registration_type="intern",
        )
        self.assertEqual(response.status_code, 200, response.text)

        data = response.json()
        self.created_user_ids.append(data["id"])
        self.assertEqual(data["role"], "intern")
        self.assertFalse(data["is_admin"])

        # A role submitted by the client must be rejected outright.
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

        # An invitation code is not accepted on the intern path.
        _, code = self.create_invitation_record(self.email("intern-code"))
        response = self.signup(
            username=self.unique("intern-code"),
            email=self.email("intern-code"),
            registration_type="intern",
            invitation_code=code,
        )
        self.assertEqual(response.status_code, 400, response.text)

        # The intern only reaches intern routes.
        headers = self.login_as(data["id"], "/intern/dashboard")
        response = self.client.get("/manager/dashboard-v2")
        self.assertEqual(response.status_code, 403, response.text)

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

    def test_manager_signup_with_valid_invitation(self):
        email = self.email("manager")
        invitation_id, code = self.create_invitation_record(email)

        response = self.signup(
            username=self.unique("manager"),
            email=email,
            registration_type="manager",
            invitation_code=code,
        )
        self.assertEqual(response.status_code, 200, response.text)

        data = response.json()
        self.created_user_ids.append(data["id"])
        self.assertEqual(data["role"], "manager")
        self.assertFalse(data["is_admin"])

        db = SessionLocal()

        try:
            invitation = db.query(ManagerInvitation).filter(
                ManagerInvitation.id == invitation_id
            ).first()
            self.assertIsNotNone(invitation.used_at)
            self.assertEqual(invitation.used_by_id, data["id"])
            self.assertEqual(
                invitation.code_hash,
                hashlib.sha256(code.encode("utf-8")).hexdigest(),
            )
            self.assertNotEqual(invitation.code_hash, code)
        finally:
            db.close()

        self.login_as(data["id"], "/manager/dashboard-v2")

    def test_manager_signup_requires_invitation(self):
        response = self.signup(
            username=self.unique("manager"),
            email=self.email("manager"),
            registration_type="manager",
        )
        self.assertEqual(response.status_code, 400, response.text)

        response = self.signup(
            username=self.unique("manager"),
            email=self.email("manager"),
            registration_type="manager",
            invitation_code="not-a-real-invitation",
        )
        self.assertEqual(response.status_code, 400, response.text)

    def test_expired_invitation_is_rejected(self):
        email = self.email("expired")
        _, code = self.create_invitation_record(email, expired=True)

        response = self.signup(
            username=self.unique("expired"),
            email=email,
            registration_type="manager",
            invitation_code=code,
        )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertIn("expired", response.json()["detail"].lower())

    def test_used_invitation_cannot_be_reused(self):
        email = self.email("used")
        _, code = self.create_invitation_record(email, used=True)

        response = self.signup(
            username=self.unique("used"),
            email=email,
            registration_type="manager",
            invitation_code=code,
        )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertIn("already been used", response.json()["detail"].lower())

    def test_revoked_invitation_is_rejected(self):
        email = self.email("revoked")
        _, code = self.create_invitation_record(email, revoked=True)

        response = self.signup(
            username=self.unique("revoked"),
            email=email,
            registration_type="manager",
            invitation_code=code,
        )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertIn("revoked", response.json()["detail"].lower())

    def test_invitation_email_must_match(self):
        invitation_email = self.email("invited")
        _, code = self.create_invitation_record(invitation_email)

        response = self.signup(
            username=self.unique("mismatch"),
            email=self.email("different"),
            registration_type="manager",
            invitation_code=code,
        )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertIn(
            "different email",
            response.json()["detail"].lower(),
        )

    def test_invitation_cannot_be_consumed_twice(self):
        email = self.email("reuse")
        _, code = self.create_invitation_record(email)

        first = self.signup(
            username=self.unique("reuse"),
            email=email,
            registration_type="manager",
            invitation_code=code,
        )
        self.assertEqual(first.status_code, 200, first.text)
        first_id = first.json()["id"]
        self.created_user_ids.append(first_id)

        # Free the email so the second attempt reaches the invitation check
        # instead of failing on a duplicate email.
        db = SessionLocal()

        try:
            db.query(User).filter(User.id == first_id).delete(
                synchronize_session=False
            )
            db.commit()
        finally:
            db.close()

        self.created_user_ids.remove(first_id)

        second = self.signup(
            username=self.unique("reuse"),
            email=email,
            registration_type="manager",
            invitation_code=code,
        )
        self.assertEqual(second.status_code, 400, second.text)
        self.assertIn(
            "already been used",
            second.json()["detail"].lower(),
        )

    # ------------------------------------------------------------------
    # Administrator invitation tests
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

    def test_admin_can_create_list_and_revoke_invitations(self):
        email = self.email("admin-created")
        headers = self.bearer_headers(1)

        response = self.client.post(
            "/manager/invitations",
            json={"email": email, "expires_in_days": 7},
            headers=headers,
        )
        self.assertEqual(response.status_code, 201, response.text)

        created = response.json()
        self.created_invitation_ids.append(created["id"])
        self.assertEqual(created["email"], email)
        self.assertEqual(created["status"], "pending")
        self.assertTrue(created["invitation_code"])
        self.assertNotIn("code_hash", created)

        response = self.client.get(
            "/manager/invitations",
            headers=headers,
        )
        self.assertEqual(response.status_code, 200, response.text)

        listed = response.json()
        self.assertTrue(
            any(item["id"] == created["id"] for item in listed)
        )

        for item in listed:
            self.assertNotIn("invitation_code", item)
            self.assertNotIn("code_hash", item)

        # Cookie-authenticated mutations still require CSRF.
        self.login_as(1, "/manager/dashboard-v2")
        response = self.client.post(
            "/manager/invitations",
            json={"email": self.email("csrf"), "expires_in_days": 7},
        )
        self.assertEqual(response.status_code, 403, response.text)

        response = self.client.post(
            f"/manager/invitations/{created['id']}/revoke",
            headers=headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "revoked")

        response = self.signup(
            username=self.unique("revoked-by-admin"),
            email=email,
            registration_type="manager",
            invitation_code=created["invitation_code"],
        )
        self.assertEqual(response.status_code, 400, response.text)

    def test_non_admin_manager_cannot_create_invitations(self):
        email = self.email("new-manager")
        _, code = self.create_invitation_record(email)
        manager = self.signup_user(
            prefix="new-manager",
            registration_type="manager",
            invitation_code=code,
            email=email,
        )
        self.assertFalse(manager["is_admin"])

        response = self.client.post(
            "/manager/invitations",
            json={"email": self.email("blocked"), "expires_in_days": 7},
            headers=self.bearer_headers(manager["id"]),
        )
        self.assertEqual(response.status_code, 403, response.text)

    # ------------------------------------------------------------------
    # Multiple-manager isolation
    # ------------------------------------------------------------------

    def test_two_managers_are_isolated(self):
        manager_a = 1

        manager_b_email = self.email("manager-b")
        _, manager_b_code = self.create_invitation_record(manager_b_email)
        manager_b = self.signup_user(
            prefix="manager-b",
            registration_type="manager",
            invitation_code=manager_b_code,
            email=manager_b_email,
        )

        intern_a = self.signup_user(prefix="intern-a")
        intern_b = self.signup_user(prefix="intern-b")

        response = self.client.patch(
            f"/users/{intern_a['id']}/assign-manager",
            headers=self.bearer_headers(manager_a),
        )
        self.assertEqual(response.status_code, 200, response.text)

        response = self.client.patch(
            f"/users/{intern_b['id']}/assign-manager",
            headers=self.bearer_headers(manager_b["id"]),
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
            headers=self.bearer_headers(manager_b["id"]),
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
            headers=self.bearer_headers(manager_b["id"]),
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
            headers=self.bearer_headers(manager_b["id"]),
        )
        self.assertEqual(response.status_code, 404, response.text)

        response = self.client.get(
            f"/projects/{project_b}/tasks/{task_b}",
            headers=self.bearer_headers(manager_a),
        )
        self.assertEqual(response.status_code, 404, response.text)

        response = self.client.get(
            f"/projects/{project_a}/tasks/{task_a}",
            headers=self.bearer_headers(manager_b["id"]),
        )
        self.assertEqual(response.status_code, 404, response.text)

        response = self.client.get(
            f"/projects/{project_a}/tasks/{task_a}",
            headers=self.bearer_headers(manager_a),
        )
        self.assertEqual(response.status_code, 200, response.text)

        response = self.client.get(
            f"/projects/{project_b}/tasks/{task_b}",
            headers=self.bearer_headers(manager_b["id"]),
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

        self.login_as(manager_b["id"], "/manager/dashboard-v2")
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
