"""``personal-finance users ...``: manage who can sign in."""
import argparse
import getpass
import sys

from personal_finance.auth.passwords import PasswordInvalid
from personal_finance.auth.repository import UsernameInvalid, UserNotFound, UserRepository
from personal_finance.db.session import make_engine


def add_users_command(commands) -> None:
    users = commands.add_parser("users", help="manage who can sign in")
    actions = users.add_subparsers(dest="action", required=True)
    for action, text in (
        ("add", "add a user (asks for the password)"),
        ("set-password", "set a new password and end the user's sessions"),
        ("disable", "stop a user signing in; their Books are kept"),
        ("enable", "let a disabled user sign in again"),
    ):
        actions.add_parser(action, help=text).add_argument("username")
    importers = actions.add_parser(
        "importers",
        help="let a user run importer scripts or not",
        description="Importer scripts run with the server's own access, so only allow people "
                    "you trust with everyone's data.",
    )
    importers.add_argument("username")
    importers.add_argument("allowed", choices=["on", "off"])
    actions.add_parser("list", help="list the users")


def run_users_command(args: argparse.Namespace, url: str) -> int:
    engine = make_engine(url)
    try:
        return _run(args, UserRepository(engine))
    except (PasswordInvalid, UsernameInvalid, UserNotFound) as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        engine.dispose()


def _run(args: argparse.Namespace, users: UserRepository) -> int:
    if args.action == "list":
        for user in users.list():
            notes = [n for n, on in (("importers", user.can_run_importers), ("disabled", user.disabled)) if on]
            print(user.username + (f" ({', '.join(notes)})" if notes else ""))
        return 0
    if args.action == "add":
        added = users.add(args.username, _ask_password())
        print(f"Added {added.user.username}.")
        if added.claimed_books:
            print(f"{added.claimed_books} existing Book(s) now belong to {added.user.username}.")
        return 0
    if args.action == "set-password":
        users.set_password(args.username, _ask_password())
    elif args.action == "importers":
        users.set_can_run_importers(args.username, args.allowed == "on")
    else:
        users.set_disabled(args.username, args.action == "disable")
    print("Done.")
    return 0


def _ask_password() -> str:
    password = getpass.getpass("Password: ")
    if getpass.getpass("Repeat password: ") != password:
        raise PasswordInvalid("The passwords don't match.")
    return password
