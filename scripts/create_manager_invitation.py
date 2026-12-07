"""Create a manager account from the server shell.

Use this for the initial rollout or when no administrator account exists yet:

    python -m scripts.create_manager_invitation --email manager@company.com

A temporary password is printed once and never stored in plaintext. The
manager must change it after signing in for the first time.
"""

import argparse

from core.db import SessionLocal
from manager_invitation_service import (
    InvitationError,
    create_manager_invitation,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a TaskFlow manager account."
    )
    parser.add_argument(
        "--email",
        required=True,
        help="Email address for the manager account.",
    )
    parser.add_argument(
        "--name",
        default=None,
        help="Optional full name shown on the profile page.",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Days until the temporary password expires (1-90).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    db = SessionLocal()

    try:
        invitation, user, temporary_password = create_manager_invitation(
            db,
            email=args.email,
            full_name=args.name,
            created_by_id=None,
            expires_in_days=args.days,
        )
        db.commit()
        db.refresh(invitation)
        db.refresh(user)

        details = {
            "name": user.full_name,
            "username": user.username,
            "email": user.email,
            "expires_at": invitation.expires_at.isoformat(),
        }
    except InvitationError as exc:
        db.rollback()
        print(f"Error: {exc.message}")
        return 1
    except Exception as exc:
        db.rollback()
        print(f"Error: {exc}")
        return 1
    finally:
        db.close()

    print("Manager account created.")
    print(f"Name: {details['name']}")
    print(f"Username: {details['username']}")
    print(f"Email: {details['email']}")
    print(f"Temporary password: {temporary_password}")
    print(f"Expires: {details['expires_at']}")
    print("Share this password once. It is not stored in plaintext.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
