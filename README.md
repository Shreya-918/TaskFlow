# TaskFlow

TaskFlow is a role-based task management application for managers and interns.
Managers create projects, assign work to their interns, and review submissions.
Interns track assigned tasks, submit deliverables, and receive notifications.

## Features

- Manager and intern dashboards with separate data access
- Projects, tasks, priorities, due dates, and expected deliverables
- Task assignment limited to a manager's own interns
- Work submissions with attachments and review history
- Approve / request-changes review workflow
- In-app notifications for assignment, updates, submissions, and reviews
- Administrator-created manager accounts with one-time temporary passwords
- Forced password change on first sign-in and a shared profile/settings page
- Role and ownership checks enforced on the server for every request

## Tech stack

- FastAPI + Jinja2 templates
- PostgreSQL with SQLAlchemy
- Alembic migrations
- JWT authentication (Bearer token or HTTP-only cookie)
- Vanilla JavaScript and CSS for the dashboards

## Project structure

```
alembic/            Database migrations
core/               Auth, database, CSRF, and JWT helpers
frontend/           Templates and static assets
models/             SQLAlchemy models
routers/            API and web routes
schemas/            Pydantic request/response schemas
scripts/            Admin/bootstrap CLI tools
tests/              Unit and workflow tests
main.py             FastAPI application entry point
```

## Setup

1. Create and activate a virtual environment:

   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Create `.env` from the example and set your PostgreSQL connection:

   ```powershell
   Copy-Item .env.example .env
   ```

4. Apply database migrations:

   ```powershell
   .\venv\Scripts\python.exe -m alembic upgrade head
   ```

5. Start the application:

   ```powershell
   .\venv\Scripts\python.exe -m uvicorn main:app --reload
   ```

Open `http://127.0.0.1:8000`.

## Account and role model

- Interns self-register from `/signup`. The backend always assigns the intern role.
- Managers are created by a company administrator with an email address and an
  optional full name. No email or SMTP setup is required.
- The backend generates a unique temporary password for each manager account.
  Only its hash is stored; the plaintext password is returned to the
  administrator exactly once.
- On first sign-in the manager is sent to `/profile` and must choose a new
  password before the dashboard unlocks.
- Only company administrators (`role = manager` and `is_admin = true`) can create
  manager accounts, reset temporary passwords, or revoke pending accounts.
- Existing managers keep their dashboards and data; the migration marks existing
  managers as administrators.

### Create a manager account

Administrators can create accounts from the **Manager accounts** panel on the
manager dashboard, or from the server shell:

```powershell
.\venv\Scripts\python.exe -m scripts.create_manager_invitation --email manager@company.com --name "Manager Name"
```

The temporary password is printed once. Share it with the manager; it cannot be
retrieved again. The administrator can reset it from the dashboard if needed.

### Grant administrator rights to an existing manager

```powershell
.\venv\Scripts\python.exe -m scripts.grant_admin --email manager@company.com
```

This does not change the manager's role, projects, tasks, or intern assignments.

## Running tests

```powershell
$env:PYTHONPATH="."
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Security notes

- `.env`, virtual environments, uploads, and caches are ignored by git.
- JWTs carry only the user ID; the current role is re-read from the database on
  every request.
- Cross-manager access is prevented through project ownership and
  `manager_id` checks.
- Temporary passwords and internal invitation references are never returned by
  list endpoints or written to logs.
- Deactivated accounts and managers who still need to change their password are
  blocked from dashboard routes by the JWT dependencies and web middleware.
