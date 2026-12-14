"""SQLite connection management, transaction helpers, and safe backup utilities."""

from __future__ import annotations

import os
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "daily_brew_2.db"
BACKUP_DIR = PROJECT_ROOT / "data" / "backups"


class DatabaseError(Exception):
    """Base exception for SQLite database errors."""


class DatabaseNotFoundError(DatabaseError):
    """Raised when the SQLite database file does not exist for a read operation."""


class DatabaseSchemaError(DatabaseError):
    """Raised when expected SQLite tables are missing or schema is uninitialized."""


class DuplicateRecordError(DatabaseError):
    """Raised when attempting to insert a duplicate primary key."""


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    """Resolve an explicit path, a process-level override, or the project database path."""
    if db_path is not None:
        return Path(db_path)
    configured_path = os.getenv("DAILY_BREW_DB_PATH", "").strip()
    return Path(configured_path).expanduser() if configured_path else DEFAULT_DB_PATH


def get_connection(
    db_path: str | Path | None = None,
    *,
    create_if_missing: bool = False,
) -> sqlite3.Connection:
    """Open a configured SQLite connection.

    Raises:
        DatabaseNotFoundError: If ``create_if_missing`` is False and the DB file is absent.
        DatabaseError: If SQLite fails to open the file.
    """
    path = resolve_db_path(db_path)
    if not create_if_missing and not path.exists():
        raise DatabaseNotFoundError(
            f"SQLite database not found at '{path}'. "
            "Run 'py -3.12 -m database.seed' to initialize and migrate CSV data."
        )

    if create_if_missing:
        path.parent.mkdir(parents=True, exist_ok=True)

    try:
        conn = sqlite3.connect(str(path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        return conn
    except sqlite3.Error as exc:
        raise DatabaseError(f"Failed to connect to SQLite database '{path}': {exc}") from exc


@contextmanager
def managed_connection(
    db_path: str | Path | None = None,
    *,
    create_if_missing: bool = False,
) -> Iterator[sqlite3.Connection]:
    """Context manager providing automatic commit/rollback and guaranteed connection close."""
    conn = get_connection(db_path, create_if_missing=create_if_missing)
    try:
        yield conn
        conn.commit()
    except sqlite3.OperationalError as exc:
        conn.rollback()
        if "no such table" in str(exc).lower():
            raise DatabaseSchemaError(
                "Required SQLite tables ('orders', 'tickets') are missing. "
                "Run 'python -m database.seed' to initialize the schema."
            ) from exc
        raise DatabaseError(f"SQLite operational error: {exc}") from exc
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def backup_database(
    db_path: str | Path | None = None,
    backup_dir: str | Path | None = None,
) -> Path | None:
    """Create a timestamped backup copy of an existing SQLite database before destructive work."""
    source = resolve_db_path(db_path)
    if not source.exists():
        return None

    target_dir = Path(backup_dir) if backup_dir is not None else BACKUP_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = target_dir / f"{source.stem}_{stamp}{source.suffix}"
    shutil.copy2(source, dest)
    return dest
