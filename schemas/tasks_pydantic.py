
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, ConfigDict


IssueType = Literal["task", "bug", "story", "epic"]
Priority = Literal["lowest", "low", "medium", "high", "highest"]


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    expected_deliverables: str | None = Field(default=None, max_length=2000)
    assigned_to: int | None = Field(default=None, gt=0)
    assigned_to_ids: list[int] | None = Field(default=None, max_length=100)

    issue_type: IssueType = "task"
    priority: Priority = "medium"
    due_date: date | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    expected_deliverables: str | None = Field(default=None, max_length=2000)

    issue_type: IssueType | None = None
    priority: Priority | None = None
    due_date: date | None = None


class TaskAssignment(BaseModel):
    assigned_to: int = Field(gt=0)


class TaskResponse(BaseModel):
    id: int
    issue_key: str | None = None
    title: str
    description: str | None
    expected_deliverables: str | None = None
    status: str
    project_id: int
    assigned_to: int | None = None
    assignee_name: str | None = None
    task_group_id: str | None = None

    issue_type: str
    priority: str
    due_date: date | None = None

    submission_text: str | None = None
    submission_url: str | None = None
    submitted_at: datetime | None = None

    review_feedback: str | None = None
    reviewed_at: datetime | None = None
    reviewed_by: int | None = None

    model_config = ConfigDict(from_attributes=True)

    
class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    total: int
    page: int
    page_size: int
    total_pages: int

