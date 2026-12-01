"""SQLite persistence layer for the Team Availability Tracker."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "team_availability.db"

SEED_USERS: list[tuple[str, str, str, str, int]] = [
    ("Aarav Mehta", "Backend Engineer", "Engineering", "#0f766e", 1),
    ("Maya Lin", "Product Designer", "Design", "#7c3aed", 1),
    ("Liam O'Connor", "Frontend Engineer", "Engineering", "#2563eb", 0),
    ("Sofia Alvarez", "Product Manager", "Product", "#db2777", 1),
    ("Noah Kim", "DevOps Engineer", "Infrastructure", "#d97706", 0),
    ("Priya Nair", "QA Lead", "Quality", "#059669", 1),
    ("Ethan Brooks", "Data Analyst", "Analytics", "#4f46e5", 0),
    ("Elena Rossi", "Engineering Manager", "Engineering", "#0284c7", 1),
]


def utc_now_iso() -> str:
    """Return the current UTC timestamp as an ISO-8601 string."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open a SQLite connection configured with row factory."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def _row_to_user(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite user row into a normalized dictionary with a Python bool."""
    return {
        "id": int(row["id"]),
        "name": str(row["name"]),
        "role": str(row["role"]),
        "department": str(row["department"]),
        "avatar_color": str(row["avatar_color"]),
        "is_available": bool(row["is_available"]),
        "updated_at": str(row["updated_at"]),
    }


def init_db(db_path: Path | str = DEFAULT_DB_PATH, seed: bool = True) -> None:
    """Create the users table if missing and optionally seed initial team members."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                role TEXT NOT NULL,
                department TEXT NOT NULL,
                avatar_color TEXT NOT NULL DEFAULT '#2563eb',
                is_available INTEGER NOT NULL DEFAULT 1 CHECK (is_available IN (0, 1)),
                updated_at TEXT NOT NULL
            )
            """
        )
        if seed:
            count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if count == 0:
                now = utc_now_iso()
                conn.executemany(
                    """
                    INSERT INTO users (name, role, department, avatar_color, is_available, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [(name, role, dept, color, avail, now) for name, role, dept, color, avail in SEED_USERS],
                )
        conn.commit()


def list_users(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    """Return all users ordered by name."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, name, role, department, avatar_color, is_available, updated_at "
            "FROM users ORDER BY id ASC"
        ).fetchall()
    return [_row_to_user(row) for row in rows]


def get_user(user_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    """Return a single user by ID, or None if not found."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, name, role, department, avatar_color, is_available, updated_at "
            "FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    return _row_to_user(row) if row is not None else None


def update_user_availability(
    user_id: int,
    is_available: bool,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any] | None:
    """Persist a user's boolean availability in SQLite and return the updated user."""
    if not isinstance(is_available, bool):
        raise TypeError("is_available must be a boolean")

    now = utc_now_iso()
    db_value = 1 if is_available else 0
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "UPDATE users SET is_available = ?, updated_at = ? WHERE id = ?",
            (db_value, now, user_id),
        )
        conn.commit()
        if cursor.rowcount == 0:
            return None

    return get_user(user_id, db_path=db_path)


def toggle_user_availability(
    user_id: int,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any] | None:
    """Flip a user's boolean availability in SQLite and return the updated user."""
    user = get_user(user_id, db_path=db_path)
    if user is None:
        return None
    return update_user_availability(user_id, not user["is_available"], db_path=db_path)


def create_user(
    name: str,
    role: str,
    department: str,
    is_available: bool = True,
    avatar_color: str = "#2563eb",
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Create a new user row and return the persisted record."""
    if not isinstance(is_available, bool):
        raise TypeError("is_available must be a boolean")

    clean_name = name.strip()
    clean_role = role.strip()
    clean_department = department.strip()
    if not clean_name or not clean_role or not clean_department:
        raise ValueError("name, role, and department must be non-empty")

    now = utc_now_iso()
    db_value = 1 if is_available else 0
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO users (name, role, department, avatar_color, is_available, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (clean_name, clean_role, clean_department, avatar_color, db_value, now),
        )
        conn.commit()
        new_id = int(cursor.lastrowid)

    created = get_user(new_id, db_path=db_path)
    if created is None:
        raise RuntimeError("Failed to read back created user")
    return created


def compute_summary(users: list[dict[str, Any]]) -> dict[str, int]:
    """Compute total, available, and unavailable counts from user records."""
    total = len(users)
    available = sum(1 for u in users if u["is_available"])
    return {
        "total": total,
        "available": available,
        "unavailable": total - available,
    }
