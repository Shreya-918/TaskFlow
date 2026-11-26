
from datetime import datetime


def notify_task_assigned(
    username: str,
    task_title: str,
    issue_key: str
) -> None:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    print("\n" + "=" * 50)
    print("TASKFLOW BACKGROUND NOTIFICATION")
    print(f"Time: {timestamp}")
    print(f"To: {username}")
    print(f"Task: {issue_key} - {task_title}")
    print("Message: A new task has been assigned to you.")
    print("=" * 50 + "\n")
