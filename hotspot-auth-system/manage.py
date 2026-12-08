import argparse
import getpass
import sys

from app.auth import service as auth_service
from db import init_db


def cmd_create_admin(args):
    password = args.password or getpass.getpass("Admin password: ")
    try:
        auth_service.create_user(args.username, password, is_admin=True)
    except auth_service.AuthError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"Admin user '{args.username}' created.")


def cmd_add_user(args):
    password = args.password or getpass.getpass("Password: ")
    try:
        auth_service.create_user(args.username, password, is_admin=args.admin)
    except auth_service.AuthError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"User '{args.username}' created.")


def cmd_list_users(args):
    for u in auth_service.list_users():
        role = "admin" if u["is_admin"] else "user"
        status = "disabled" if u["disabled"] else "active"
        print(f"{u['id']:>4}  {u['username']:<20} {role:<6} {status:<10} {u['created_at']}")


def cmd_disable_user(args):
    auth_service.set_disabled(args.user_id, True)
    print(f"User {args.user_id} disabled.")


def cmd_enable_user(args):
    auth_service.set_disabled(args.user_id, False)
    print(f"User {args.user_id} enabled.")


def cmd_delete_user(args):
    auth_service.delete_user(args.user_id)
    print(f"User {args.user_id} deleted.")


def main():
    parser = argparse.ArgumentParser(description="Hotspot auth system user management")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("create-admin", help="Create the first admin user")
    p.add_argument("username")
    p.add_argument("--password", help="If omitted, prompts securely")
    p.set_defaults(func=cmd_create_admin)

    p = sub.add_parser("add-user", help="Create a regular (or admin) user")
    p.add_argument("username")
    p.add_argument("--password", help="If omitted, prompts securely")
    p.add_argument("--admin", action="store_true", help="Grant admin access")
    p.set_defaults(func=cmd_add_user)

    p = sub.add_parser("list-users", help="List all users")
    p.set_defaults(func=cmd_list_users)

    p = sub.add_parser("disable-user", help="Disable a user by id")
    p.add_argument("user_id", type=int)
    p.set_defaults(func=cmd_disable_user)

    p = sub.add_parser("enable-user", help="Enable a user by id")
    p.add_argument("user_id", type=int)
    p.set_defaults(func=cmd_enable_user)

    p = sub.add_parser("delete-user", help="Delete a user by id")
    p.add_argument("user_id", type=int)
    p.set_defaults(func=cmd_delete_user)

    args = parser.parse_args()
    init_db()
    args.func(args)


if __name__ == "__main__":
    main()
