"""Explicit operator-only platform administrator provisioning by existing user UUID.

No HTTP route calls this module. Verify the account owner's identity out of band before
running the interactive command; an email address alone is never sufficient authority.
"""
import argparse
import os
from uuid import UUID

from .db import system_tx

ALLOWED_ENVIRONMENTS = {"development", "test", "production"}


def provision_platform_admin(user_id: str) -> None:
    """Grant platform-admin access to one existing account without changing its credentials."""
    try:
        parsed_id = UUID(user_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("A valid existing user UUID is required") from exc

    with system_tx() as tx:
        user = tx.one("select id from users where id = %s", [parsed_id])
        if not user:
            raise ValueError("No existing user has that UUID")
        tx.q("insert into platform_admins (user_id) values (%s) on conflict do nothing", [user["id"]])


def main() -> None:
    environment = os.environ.get("ENV")
    if environment not in ALLOWED_ENVIRONMENTS:
        raise SystemExit("Refusing admin provisioning: set ENV explicitly to development, test, or production.")

    parser = argparse.ArgumentParser(description="Grant platform-admin access to an existing ELARA user.")
    parser.add_argument("user_id", help="Existing ELARA user UUID; verify the owner's identity out of band first")
    args = parser.parse_args()
    try:
        user_id = str(UUID(args.user_id))
    except ValueError:
        raise SystemExit("A valid existing user UUID is required.")

    confirmation = input(f"Type this user UUID to confirm platform-admin provisioning: {user_id}\n> ").strip()
    if confirmation != user_id:
        raise SystemExit("Confirmation did not match; no changes were made.")

    try:
        provision_platform_admin(user_id)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print("Platform-admin access granted to the existing account.")


if __name__ == "__main__":
    main()
