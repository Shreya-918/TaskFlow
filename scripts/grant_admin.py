"""Grant company-administrator rights to an existing manager.

    python -m scripts.grant_admin --email manager@company.com

This does not change the user's role, projects, tasks or intern assignments.
"""

import argparse

from core.db import SessionLocal
from models.user_model import User


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Grant manager invitation rights to an existing manager."
    )
    parser.add_argument(
        "--email",
        required=True,
        help="Email address of an existing manager account.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    email = args.email.strip().lower()
    db = SessionLocal()

    try:
        user = db.query(User).filter(
            User.email == email
        ).first()

        if user is None:
            print(f"Error: no user found for {email}.")
            return 1

        if user.role != "manager":
            print(f"Error: {email} is not a manager account.")
            return 1

        user.is_admin = True
        db.commit()
        print(f"{user.username} ({user.email}) is now a company administrator.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
