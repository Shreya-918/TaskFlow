import unittest

from fastapi.testclient import TestClient

import main  # noqa: F401  (registers models and creates tables)
from core.db import SessionLocal
from core.jwt_helper import create_access_token
from core.uploads import UPLOAD_ROOT
from models.notification_model import Notification
from models.task_attachment_model import TaskAttachment
from models.task_history_model import TaskHistory
from models.task_model import Task
from models.task_review_model import TaskReview
from models.task_submission_model import TaskSubmission
from models.user_model import User


class NotificationWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.created_task_ids = []
        self.created_attachment_paths = []

    def tearDown(self):
        db = SessionLocal()

        try:
            for task_id in self.created_task_ids:
                attachment_paths = [
                    row[0]
                    for row in db.query(TaskAttachment.storage_path)
                    .join(
                        TaskSubmission,
                        TaskAttachment.submission_id == TaskSubmission.id,
                    )
                    .filter(TaskSubmission.task_id == task_id)
                    .all()
                ]
                self.created_attachment_paths.extend(attachment_paths)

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

            db.commit()
        finally:
            db.close()

        for storage_path in set(self.created_attachment_paths):
            path = UPLOAD_ROOT / storage_path
            if path.is_file():
                path.unlink()
            if path.parent.is_dir() and path.parent != UPLOAD_ROOT:
                try:
                    path.parent.rmdir()
                except OSError:
                    pass

    def login_as(self, user_id: int, page: str):
        self.client.cookies.clear()
        token = create_access_token({"sub": str(user_id)})
        self.client.cookies.set("access_token", token)

        response = self.client.get(page)
        self.assertEqual(response.status_code, 200, response.text)

        csrf_token = self.client.cookies.get("csrf_token")
        self.assertTrue(csrf_token)

        return {"X-CSRF-Token": csrf_token}

    def bearer_headers(self, user_id: int):
        token = create_access_token({"sub": str(user_id)})
        return {"Authorization": f"Bearer {token}"}

    def create_task(
        self,
        title: str,
        assigned_to: int | None = 2,
        description: str = "Created by the notification workflow test.",
        expected_deliverables: str = "- Notification list\n- Details page",
    ):
        headers = self.login_as(1, "/manager/dashboard-v2")

        response = self.client.post(
            "/web/projects/1/tasks",
            json={
                "title": title,
                "description": description,
                "expected_deliverables": expected_deliverables,
                "assigned_to": assigned_to,
                "issue_type": "task",
                "priority": "medium",
                "due_date": "2026-12-20",
            },
            headers=headers,
        )
        self.assertEqual(response.status_code, 201, response.text)

        task_id = response.json()["id"]
        self.created_task_ids.append(task_id)
        return task_id

    def get_notifications(self, headers, **params):
        response = self.client.get(
            "/notifications",
            params={"limit": 100, **params},
            headers=headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def find_notification(self, items, notification_type: str, task_id: int):
        return next(
            (
                item
                for item in items
                if item["notification_type"] == notification_type
                and item["task_id"] == task_id
            ),
            None,
        )

    def unread_count(self, headers):
        response = self.client.get(
            "/notifications/unread-count",
            headers=headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["unread_count"]

    def test_assignment_submission_review_and_notification_flow(self):
        title = "Notification lifecycle test task"
        description = "Created by the notification workflow test."
        expected_deliverables = "- Notification list\n- Details page"
        task_id = self.create_task(
            title,
            description=description,
            expected_deliverables=expected_deliverables,
        )

        intern_headers = self.login_as(2, "/intern/dashboard")
        intern_notifications = self.get_notifications(intern_headers)

        assigned = self.find_notification(
            intern_notifications,
            "task_assigned",
            task_id,
        )
        self.assertIsNotNone(assigned)
        self.assertEqual(assigned["message"], "You have a new task assigned.")
        self.assertNotIn(title, assigned["message"])
        self.assertNotIn(description, assigned["message"])
        self.assertFalse(assigned["is_read"])
        self.assertEqual(
            assigned["task_url"],
            f"/intern/tasks/{task_id}",
        )

        # The details page carries the full task information, not the
        # notification dropdown.
        response = self.client.get(
            f"/intern/tasks/{task_id}",
            headers=intern_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn(title, response.text)
        self.assertIn(description, response.text)
        self.assertIn("Expected deliverables", response.text)
        self.assertIn("- Notification list", response.text)
        self.assertIn("Assigned manager", response.text)
        self.assertIn("Start task", response.text)

        before_mark = self.unread_count(intern_headers)
        response = self.client.patch(
            f"/notifications/{assigned['id']}/read",
            headers=intern_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["notification"]["is_read"])
        self.assertEqual(self.unread_count(intern_headers), before_mark - 1)

        response = self.client.patch(
            "/notifications/read-all",
            headers=intern_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.unread_count(intern_headers), 0)

        # Start and submit the task.
        response = self.client.post(
            f"/web/tasks/{task_id}/status",
            json={"status": "in_progress"},
            headers=intern_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)

        response = self.client.post(
            f"/web/tasks/{task_id}/submit",
            data={
                "work_summary": "Finished the notification test implementation.",
                "deliverables": "- Notifications\n- Tests",
                "github_url": "https://github.com/example/notifications",
                "additional_notes": "Ready for review.",
            },
            files={},
            headers=intern_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)

        manager_headers = self.login_as(1, "/manager/dashboard-v2")
        manager_notifications = self.get_notifications(manager_headers)

        submitted = self.find_notification(
            manager_notifications,
            "task_submitted",
            task_id,
        )
        self.assertIsNotNone(submitted)
        self.assertEqual(
            submitted["message"],
            "An intern has submitted a task for review.",
        )
        self.assertNotIn(title, submitted["message"])
        self.assertEqual(
            submitted["task_url"],
            f"/manager/tasks/{task_id}",
        )

        # The manager review page shows the complete submission.
        response = self.client.get(
            f"/manager/tasks/{task_id}",
            headers=manager_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Intern's submission", response.text)
        self.assertIn(
            "Finished the notification test implementation.",
            response.text,
        )
        self.assertIn("- Notifications", response.text)
        self.assertIn(
            "https://github.com/example/notifications",
            response.text,
        )

        # Request changes and verify the intern sees the feedback on the
        # details page, not in the short notification.
        feedback = "Please add a test for the mark-all endpoint."
        response = self.client.post(
            f"/web/manager/tasks/{task_id}/review",
            json={"action": "request_changes", "feedback": feedback},
            headers=manager_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)

        intern_headers = self.login_as(2, "/intern/dashboard")
        intern_notifications = self.get_notifications(intern_headers)
        changes = self.find_notification(
            intern_notifications,
            "changes_requested",
            task_id,
        )
        self.assertIsNotNone(changes)
        self.assertEqual(
            changes["message"],
            "Your task submission needs improvement.",
        )
        self.assertNotIn(feedback, changes["message"])

        response = self.client.get(
            f"/intern/tasks/{task_id}",
            headers=intern_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn(feedback, response.text)
        self.assertIn("Resubmit Task", response.text)
        self.assertIn(
            "Finished the notification test implementation.",
            response.text,
        )

        # Resubmit and verify the manager receives a short resubmission
        # notification while the details page holds the submission history.
        response = self.client.post(
            f"/web/tasks/{task_id}/submit",
            data={
                "work_summary": "Added the requested mark-all test.",
                "deliverables": "- Notifications\n- Tests\n- Mark-all coverage",
                "github_url": "",
                "additional_notes": "",
            },
            files={},
            headers=intern_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)

        manager_headers = self.login_as(1, "/manager/dashboard-v2")
        manager_notifications = self.get_notifications(manager_headers)
        resubmitted = self.find_notification(
            manager_notifications,
            "task_resubmitted",
            task_id,
        )
        self.assertIsNotNone(resubmitted)
        self.assertEqual(
            resubmitted["message"],
            "An intern has resubmitted a task for review.",
        )
        self.assertNotIn(title, resubmitted["message"])

        response = self.client.get(
            f"/manager/tasks/{task_id}",
            headers=manager_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Added the requested mark-all test.", response.text)
        self.assertIn(feedback, response.text)
        self.assertIn("Previous submissions", response.text)

        # Approve and verify the intern sees the approval details.
        response = self.client.post(
            f"/web/manager/tasks/{task_id}/review",
            json={"action": "approve", "feedback": "Looks good now."},
            headers=manager_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)

        intern_headers = self.login_as(2, "/intern/dashboard")
        intern_notifications = self.get_notifications(intern_headers)
        approved = self.find_notification(
            intern_notifications,
            "task_approved",
            task_id,
        )
        self.assertIsNotNone(approved)
        self.assertEqual(approved["message"], "Your task has been approved.")
        self.assertNotIn("Looks good now.", approved["message"])

        response = self.client.get(
            f"/intern/tasks/{task_id}",
            headers=intern_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Approval", response.text)
        self.assertIn("Approved", response.text)
        self.assertIn("Looks good now.", response.text)
        self.assertIn("Completed", response.text)

        # Notifications survive logout/login because they are persisted.
        self.client.cookies.clear()
        intern_headers = self.login_as(2, "/intern/dashboard")
        persisted = self.get_notifications(intern_headers)
        self.assertIsNotNone(
            self.find_notification(persisted, "task_approved", task_id)
        )
        self.assertIsNotNone(
            self.find_notification(persisted, "changes_requested", task_id)
        )

    def test_notification_access_control_bearer_auth_and_page(self):
        headers_3 = self.login_as(3, "/intern/dashboard")
        count_before = self.unread_count(headers_3)

        task_id = self.create_task("Notification access control task")
        self.assertEqual(self.unread_count(headers_3), count_before)

        intern_headers = self.login_as(2, "/intern/dashboard")
        intern_notifications = self.get_notifications(intern_headers)
        assigned = self.find_notification(
            intern_notifications,
            "task_assigned",
            task_id,
        )
        self.assertIsNotNone(assigned)

        # The assigned intern can open the details page.
        response = self.client.get(
            f"/intern/tasks/{task_id}",
            headers=intern_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)

        # Another intern cannot open the task details page.
        headers_3 = self.login_as(3, "/intern/dashboard")
        response = self.client.get(
            f"/intern/tasks/{task_id}",
            headers=headers_3,
        )
        self.assertEqual(response.status_code, 404, response.text)

        # A manager cannot use the intern details route.
        manager_headers = self.login_as(1, "/manager/dashboard-v2")
        response = self.client.get(
            f"/intern/tasks/{task_id}",
            headers=manager_headers,
        )
        self.assertEqual(response.status_code, 403, response.text)

        # An intern cannot use the manager review route.
        intern_headers = self.login_as(2, "/intern/dashboard")
        response = self.client.get(
            f"/manager/tasks/{task_id}",
            headers=intern_headers,
        )
        self.assertEqual(response.status_code, 403, response.text)

        # Another intern cannot mark this notification as read.
        headers_3 = self.login_as(3, "/intern/dashboard")
        response = self.client.patch(
            f"/notifications/{assigned['id']}/read",
            headers=headers_3,
        )
        self.assertEqual(response.status_code, 404, response.text)

        # Cookie-authenticated PATCH requires CSRF.
        intern_headers = self.login_as(2, "/intern/dashboard")
        response = self.client.patch(
            f"/notifications/{assigned['id']}/read"
        )
        self.assertEqual(response.status_code, 403, response.text)

        # Bearer auth works without CSRF for JSON clients.
        self.client.cookies.clear()
        bearer = self.bearer_headers(2)
        response = self.client.get("/notifications", headers=bearer)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(
            any(item["id"] == assigned["id"] for item in response.json())
        )

        response = self.client.patch(
            f"/notifications/{assigned['id']}/read",
            headers=bearer,
        )
        self.assertEqual(response.status_code, 200, response.text)

        response = self.client.patch(
            "/notifications/read-all",
            headers=bearer,
        )
        self.assertEqual(response.status_code, 200, response.text)

        # The full notifications page is available to cookie users.
        self.login_as(2, "/intern/dashboard")
        response = self.client.get("/notifications/view")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Notifications", response.text)

    def test_manager_updates_and_reassignment_notify_intern(self):
        title = "Notification update test task"
        task_id = self.create_task(title, assigned_to=None)

        manager_bearer = self.bearer_headers(1)

        response = self.client.patch(
            f"/projects/1/tasks/{task_id}/assign",
            json={"assigned_to": 2},
            headers=manager_bearer,
        )
        self.assertEqual(response.status_code, 200, response.text)

        intern_headers = self.login_as(2, "/intern/dashboard")
        notifications = self.get_notifications(intern_headers)
        assigned = self.find_notification(
            notifications,
            "task_assigned",
            task_id,
        )
        self.assertIsNotNone(assigned)
        self.assertEqual(assigned["message"], "You have a new task assigned.")

        response = self.client.patch(
            f"/projects/1/tasks/{task_id}",
            json={
                "description": "Updated by the manager.",
                "priority": "high",
                "due_date": "2026-12-24",
            },
            headers=manager_bearer,
        )
        self.assertEqual(response.status_code, 200, response.text)

        notifications = self.get_notifications(intern_headers)
        updated = self.find_notification(
            notifications,
            "task_updated",
            task_id,
        )
        deadline = self.find_notification(
            notifications,
            "deadline_updated",
            task_id,
        )

        self.assertIsNotNone(updated)
        self.assertIsNotNone(deadline)
        self.assertEqual(
            updated["message"],
            "A task assigned to you has been updated.",
        )
        self.assertEqual(
            deadline["message"],
            "Your task deadline has been updated.",
        )
        self.assertNotIn("Dec 24, 2026", updated["message"])
        self.assertNotIn("Dec 24, 2026", deadline["message"])

        # The details page shows the updated values.
        response = self.client.get(
            f"/intern/tasks/{task_id}",
            headers=intern_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Updated by the manager.", response.text)
        self.assertIn("Dec 24, 2026", response.text)

        # The manager review page keeps the previous and updated deadline in
        # the task history.
        manager_headers = self.login_as(1, "/manager/dashboard-v2")
        response = self.client.get(
            f"/manager/tasks/{task_id}",
            headers=manager_headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("due date:", response.text)
        self.assertIn("Dec 20, 2026", response.text)
        self.assertIn("Dec 24, 2026", response.text)
        self.assertIn("priority:", response.text)

        # Applying identical values must not create duplicate notifications.
        count_before = len(notifications)
        response = self.client.patch(
            f"/projects/1/tasks/{task_id}",
            json={
                "description": "Updated by the manager.",
                "priority": "high",
                "due_date": "2026-12-24",
            },
            headers=manager_bearer,
        )
        self.assertEqual(response.status_code, 200, response.text)

        intern_headers = self.login_as(2, "/intern/dashboard")
        self.assertEqual(
            len(self.get_notifications(intern_headers)),
            count_before,
        )


if __name__ == "__main__":
    unittest.main()
