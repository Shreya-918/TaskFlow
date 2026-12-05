"""Create a one-time manager invitation from the server shell.

Use this for the initial rollout or when no administrator account exists yet:

    python -m scripts.create_manager_invitation --email manager@company.com

The plaintext code is printed once and is never stored.
"""

import argparse

from core.db import SessionLocal
from manager_invitation_service import InvitationError, create_invitation


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a TaskFlow manager invitation."
    )
    parser.add_argument(
        "--email",
        required=True,
        help="Email address the invitation is bound to.",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Days until the invitation expires (1-90).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    db = SessionLocal()

    try:
        invitation, code = create_invitation(
            db,
            email=args.email,
            created_by_id=None,
            expires_in_days=args.days,
        )
        db.commit()
        db.refresh(invitation)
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

    print("Manager invitation created.")
    print(f"Email: {invitation.email}")
    print(f"Expires: {invitation.expires_at.isoformat()}")
    print(f"Invitation code: {code}")
    print("Share this code once. It is not stored in plaintext.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
