"""Local-only account management. Never fall back to echoed password entry."""
import getpass
from pathlib import Path
import sqlite3
import sys
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from auth.models import HOME, set_password


def manage(create):
    if len(sys.argv) != 1 or not sys.stdin.isatty():
        raise SystemExit("Run interactively in Terminal without arguments.")
    warnings.simplefilter("error", getpass.GetPassWarning)
    try:
        name = input("Administrator username: ").strip()
        password = getpass.getpass("New password (15–1024 characters): ")
        if password != getpass.getpass("Confirm new password: "):
            raise SystemExit("Passwords did not match. No changes made.")
        set_password(HOME, name, password, create=create)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning, OSError, sqlite3.Error):
        raise SystemExit("Cannot update account. Check the terminal, account and database permissions.") from None
    print("Administrator created." if create else "Password reset. All sessions revoked.")
