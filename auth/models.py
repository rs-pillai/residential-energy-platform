"""Local administrator and revocable login records. Never store household data here."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import time

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from flask_login import UserMixin

HOME = (Path(os.environ["LOCALAPPDATA"]) if os.name == "nt"
        else Path.home() / "Library" / "Application Support") / "SolarLab"
PASSWORD = PasswordHasher(type=Type.ID, memory_cost=65536, time_cost=3, parallelism=1)
DUMMY = PASSWORD.hash(secrets.token_urlsafe(32))
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin','standard','viewer'))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_admin ON users(role) WHERE role='admin';
CREATE TABLE IF NOT EXISTS sessions (
    digest TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    origin TEXT NOT NULL, started INTEGER NOT NULL, last_seen INTEGER NOT NULL
);
"""


@dataclass
class Principal(UserMixin):
    id: str  # random login identifier used by Flask-Login
    owner: str  # stable account ID for the scenario library
    name: str
    role: str


def check_private(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(info.st_mode) or (not directory and info.st_nlink != 1):
        raise PermissionError("Unsafe SolarLab database or directory permissions.")
    if os.name == "nt":
        from auth.windows import require_private
        if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise PermissionError("SolarLab account storage cannot be a link or junction.")
        require_private(path)
    elif info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("Unsafe SolarLab database or directory permissions.")


@contextmanager
def connect(root, create=False):
    path = root / "accounts.sqlite3"
    if create:
        # Python 3.12.4+ creates a restricted, inheritable ACL for 0700 on Windows.
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_private(root, True)
    if create and not path.exists():
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    check_private(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        if create:
            db.executescript(SCHEMA)
        yield db


def set_password(root, name, password, *, create):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", name):
        raise ValueError("Use 1–64 letters, digits, periods, underscores or hyphens.")
    if not 15 <= len(password) <= 1024 or not password.strip():
        raise ValueError("Choose a password between 15 and 1024 characters.")
    encoded = PASSWORD.hash(password)
    with connect(root, create) as db:
        if create:
            try:
                db.execute("INSERT INTO users VALUES(?,?,?,'admin')",
                           (secrets.token_hex(16), name, encoded))
            except sqlite3.IntegrityError:
                raise ValueError("An administrator already exists. Use reset_password.py.") from None
        else:
            changed = db.execute("UPDATE users SET password_hash=? WHERE name=? AND role='admin'",
                                 (encoded, name))
            if changed.rowcount != 1:
                raise ValueError("Administrator not found.")
            db.execute("DELETE FROM sessions WHERE owner IN (SELECT id FROM users WHERE name=?)", (name,))


def digest(token):
    return sha256(token.encode()).hexdigest()


def authenticate(root, name, password, origin, lifetime):
    try:
        with connect(root) as db:
            row = db.execute("SELECT id,password_hash FROM users WHERE name=? AND role='admin'",
                             (name,)).fetchone()
    except FileNotFoundError:
        row = None
    try:
        PASSWORD.verify(row[1] if row else DUMMY, password)
    except VerificationError:
        return None
    if not row:
        return None
    token, now = secrets.token_urlsafe(32), int(time.time())
    with connect(root) as db:
        db.execute("DELETE FROM sessions WHERE started<=?", (now-lifetime,))
        # A reset during slow password verification must also prevent this login.
        added = db.execute("""INSERT INTO sessions SELECT ?,id,?,?,? FROM users
                              WHERE id=? AND password_hash=? AND role='admin'""",
                           (digest(token), origin, now, now, *row))
        if added.rowcount == 1:
            return Principal(token, row[0], name, "admin")
    return None


def lookup(root, token, origin, idle, lifetime, *, touch=False):
    now = int(time.time())
    with connect(root) as db:
        key = digest(token)
        args = (key, origin, now-idle, now-lifetime)
        active = "digest=? AND origin=? AND last_seen>? AND started>?"
        if touch:
            db.execute("UPDATE sessions SET last_seen=max(last_seen,?) WHERE " + active, (now, *args))
        row = db.execute("SELECT id,name,role FROM users JOIN sessions ON owner=id WHERE " + active,
                         args).fetchone()
        if row:
            return Principal(token, *row)
        db.execute("DELETE FROM sessions WHERE digest=? AND origin=?", (key, origin))
    return None


def revoke(root, token):
    with connect(root) as db:
        db.execute("DELETE FROM sessions WHERE digest=?", (digest(token),))
