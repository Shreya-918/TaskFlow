import unittest
from pathlib import Path

from fastapi.testclient import TestClient

import main  # noqa: F401  (registers all models and creates tables)
from core.db import SessionLocal
from core.jwt_helper import create_access_token
from core.uploads import MAX_UPLOAD_BYTES, UPLOAD_ROOT
from models.task_attachment_model import TaskAttachment
from models.task_history_model import TaskHistory
from models.task_model import Task
from models.task_review_model import TaskReview
from models.task_submission_model import TaskSubmission


class SubmissionWorkflowTests(unittest.TestCase):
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
        self.assertEqual(response.status_code, 200)

        csrf_token = self.client.cookies.get("csrf_token")
        self.assertTrue(csrf_token)

        return {"X-CSRF-Token": csrf_token}

    def create_task(self, title: str):
        headers = self.login_as(1, "/manager/dashboard-v2")

        response = self.client.post(
            "/web/projects/1/tasks",
            json={
                "title": title,
                "description": "Created by the submission workflow test.",
                "assigned_to": 2,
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

    def start_task(self, task_id: int):
        headers = self.login_as(2, "/intern/dashboard")
        response = self.client.post(
            f"/web/tasks/{task_id}/status",
            json={"status": "in_progress"},
            headers=headers,
        )
        self.assertEqual(response.status_code, 200, response.text)

    def test_full_submission_review_resubmission_and_security(self):
        task_id = self.create_task("Submission workflow test task")
        self.start_task(task_id)

        # State-changing request without CSRF must be rejected.
        response = self.client.post(
            f"/web/tasks/{task_id}/submit",
            data={
                "work_summary": "No CSRF token.",
                "deliverables": "- Nothing",
            },
            files={},
        )
        self.assertEqual(response.status_code, 403)

        # Only the assigned intern can submit.
        headers = self.login_as(3, "/intern/dashboard")
        response = self.client.post(
            f"/web/tasks/{task_id}/submit",
            data={
                "work_summary": "Wrong intern",
                "deliverables": "- None",
            },
            files={},
            headers=headers,
        )
        self.assertEqual(response.status_code, 404)

        # Missing deliverables is rejected.
        headers = self.login_as(2, "/intern/dashboard")
        response = self.client.post(
            f"/web/tasks/{task_id}/submit",
            data={"work_summary": "Only a summary"},
            files={},
            headers=headers,
        )
        self.assertIn(response.status_code, {400, 422})

        # Missing work summary is rejected.
        response = self.client.post(
            f"/web/tasks/{task_id}/submit",
            data={"work_summary": "   ", "deliverables": "- Nothing"},
            files={},
            headers=headers,
        )
        self.assertEqual(response.status_code, 400, response.text)

        # Unsafe or malformed project links are rejected.
        response = self.client.post(
            f"/web/tasks/{task_id}/submit",
            data={
                "work_summary": "Trying an invalid link.",
                "deliverables": "- None",
                "github_url": "javascript:alert(1)",
            },
            files={},
            headers=headers,
        )
        self.assertEqual(response.status_code, 400, response.text)

        # Invalid file types are rejected.
        response = self.client.post(
            f"/web/tasks/{task_id}/submit",
            data={
                "work_summary": "Trying an invalid file.",
                "deliverables": "- None",
            },
            files={
                "supporting_document": (
                    "malware.exe",
                    b"MZ\x90\x00unsafe",
                    "application/octet-stream",
                )
            },
            headers=self.login_as(2, "/intern/dashboard"),
        )
        self.assertEqual(response.status_code, 400, response.text)

        # Valid submission with a supported attachment.
        headers = self.login_as(2, "/intern/dashboard")
        first_summary = "Completed requirement analysis and architecture design."
        first_deliverables = (
            "- Requirement documentation\n"
            "- System architecture diagram\n"
            "- Initial database design"
        )
        response = self.client.post(
            f"/web/tasks/{task_id}/submit",
            data={
                "work_summary": first_summary,
                "deliverables": first_deliverables,
                "github_url": "https://github.com/example/project",
                "additional_notes": "Architecture diagrams are in the attached PDF.",
            },
            files={
                "supporting_document": (
                    "architecture.pdf",
                    b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n",
                    "application/pdf",
                )
            },
            headers=headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        first_submission_id = response.json()["submission_id"]

        db = SessionLocal()
        try:
            task = db.query(Task).filter(Task.id == task_id).first()
            self.assertEqual(task.status, "in_review")
            self.assertEqual(task.latest_submission.id, first_submission_id)

            attachment = (
                db.query(TaskAttachment)
                .filter(TaskAttachment.submission_id == first_submission_id)
                .first()
            )
            self.assertIsNotNone(attachment)
            self.assertTrue((UPLOAD_ROOT / attachment.storage_path).is_file())
            attachment_id = attachment.id
        finally:
            db.close()

        # Interns cannot review their own work.
        headers = self.login_as(2, "/intern/dashboard")
        response = self.client.post(
            f"/web/manager/tasks/{task_id}/review",
            json={"action": "approve", "feedback": "Self-approved."},
            headers=headers,
        )
        self.assertEqual(response.status_code, 403, response.text)

        # The manager sees the submission and can download the attachment.
        headers = self.login_as(1, "/manager/dashboard-v2")
        response = self.client.get(f"/manager/tasks/{task_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(first_summary, response.text)
        self.assertIn("System architecture diagram", response.text)
        self.assertIn("architecture.pdf", response.text)

        response = self.client.get(
            f"/web/tasks/{task_id}/attachments/{attachment_id}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n")

        # Another intern must not access the file.
        self.login_as(3, "/intern/dashboard")
        response = self.client.get(
            f"/web/tasks/{task_id}/attachments/{attachment_id}"
        )
        self.assertEqual(response.status_code, 403)

        # Manager requests changes with mandatory feedback.
        headers = self.login_as(1, "/manager/dashboard-v2")
        response = self.client.post(
            f"/web/manager/tasks/{task_id}/review",
            json={"action": "request_changes", "feedback": ""},
            headers=headers,
        )
        self.assertEqual(response.status_code, 400)

        feedback = "Add an error-handling section to the architecture."
        response = self.client.post(
            f"/web/manager/tasks/{task_id}/review",
            json={"action": "request_changes", "feedback": feedback},
            headers=headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "in_progress")

        # The dashboard shows a compact changes-requested indicator; the full
        # feedback lives on the task details page.
        headers = self.login_as(2, "/intern/dashboard")
        response = self.client.get("/intern/dashboard")
        self.assertIn("Changes requested", response.text)

        response = self.client.get(f"/intern/tasks/{task_id}")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn(feedback, response.text)
        self.assertIn("Resubmit Task", response.text)

        second_summary = "Added error handling and updated the diagrams."
        response = self.client.post(
            f"/web/tasks/{task_id}/submit",
            data={
                "work_summary": second_summary,
                "deliverables": "- Updated architecture\n- Error handling plan",
                "github_url": "https://github.com/example/project/pull/1",
                "additional_notes": "",
            },
            files={},
            headers=headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        second_submission_id = response.json()["submission_id"]

        # Manager approves.
        headers = self.login_as(1, "/manager/dashboard-v2")
        response = self.client.post(
            f"/web/manager/tasks/{task_id}/review",
            json={"action": "approve", "feedback": "Approved after resubmission."},
            headers=headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "completed")

        # Verify versioned history and completed state.
        db = SessionLocal()
        try:
            task = db.query(Task).filter(Task.id == task_id).first()
            self.assertEqual(task.status, "completed")
            self.assertEqual(task.reviewed_by, 1)

            submissions = (
                db.query(TaskSubmission)
                .filter(TaskSubmission.task_id == task_id)
                .order_by(TaskSubmission.id)
                .all()
            )
            self.assertEqual(len(submissions), 2)
            self.assertEqual(submissions[0].id, first_submission_id)
            self.assertEqual(submissions[1].id, second_submission_id)
            self.assertEqual(
                submissions[0].work_summary,
                first_summary,
            )

            reviews = (
                db.query(TaskReview)
                .filter(TaskReview.task_id == task_id)
                .order_by(TaskReview.id)
                .all()
            )
            self.assertEqual([review.action for review in reviews], [
                "request_changes",
                "approve",
            ])
            self.assertEqual(reviews[0].feedback, feedback)
            self.assertEqual(reviews[0].submission_id, first_submission_id)
            self.assertEqual(reviews[1].submission_id, second_submission_id)

            history = (
                db.query(TaskHistory)
                .filter(TaskHistory.task_id == task_id)
                .order_by(TaskHistory.id)
                .all()
            )
            self.assertEqual(
                [entry.action for entry in history],
                [
                    "created",
                    "status_changed",
                    "submitted",
                    "changes_requested",
                    "submitted",
                    "approved",
                ],
            )
            self.assertEqual(history[2].submission_id, first_submission_id)
            self.assertEqual(history[4].submission_id, second_submission_id)
        finally:
            db.close()

        # Previous submission remains visible on the task details page.
        self.login_as(1, "/manager/dashboard-v2")
        response = self.client.get(f"/manager/tasks/{task_id}")
        self.assertIn("Previous submissions", response.text)
        self.assertIn(first_summary, response.text)
        self.assertIn(second_summary, response.text)

    def test_oversized_upload_is_rejected(self):
        task_id = self.create_task("Oversized upload test task")
        self.start_task(task_id)
        headers = self.login_as(2, "/intern/dashboard")

        response = self.client.post(
            f"/web/tasks/{task_id}/submit",
            data={
                "work_summary": "Testing upload size.",
                "deliverables": "- Oversized file",
            },
            files={
                "supporting_document": (
                    "large.pdf",
                    b"%PDF-" + b"0" * (MAX_UPLOAD_BYTES + 1),
                    "application/pdf",
                )
            },
            headers=headers,
        )
        self.assertEqual(response.status_code, 400, response.text)


if __name__ == "__main__":
    unittest.main()
