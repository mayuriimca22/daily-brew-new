"""Import smoke tests, repository contract tests, and regression-prevention guards."""

from __future__ import annotations

import ast
import importlib
import sqlite3
from pathlib import Path

import pytest

import database
import database.repository as repo
from database.connection import DEFAULT_DB_PATH, DatabaseSchemaError, managed_connection
from database.schema import initialize_schema

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_import_app_and_database_exports() -> None:
    app_mod = importlib.import_module("app")
    assert hasattr(app_mod, "main")

    for name in database.__all__:
        assert hasattr(database, name), f"Missing export in database.__init__: {name}"

    required_repo_funcs = (
        "find_delayed_shipments_db",
        "find_multiple_open_ticket_customers_db",
        "get_dashboard_commerce_metrics",
        "get_dashboard_metrics",
        "get_open_tickets_enriched",
        "get_orders_by_status_counts",
        "get_orders_over_time",
        "get_recorded_order_value_over_time",
        "get_recent_orders",
        "get_tickets_by_status_counts",
        "search_orders",
    )
    for fn_name in required_repo_funcs:
        fn = getattr(repo, fn_name, None)
        assert callable(fn), f"Repository function missing or not callable: {fn_name}"


def test_app_and_ui_never_import_csv_loader() -> None:
    for rel_path in ("app.py", "ui/components.py", "ui/theme.py"):
        source = (PROJECT_ROOT / rel_path).read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "data_loader" not in node.module, (
                    f"{rel_path} must not import CSV data_loader ({node.module})."
                )
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    assert "data_loader" not in alias.name


def test_default_db_path_is_project_relative_and_cwd_independent(
    monkeypatch,
    tmp_path: Path,
) -> None:
    assert DEFAULT_DB_PATH.is_absolute()
    assert DEFAULT_DB_PATH == PROJECT_ROOT / "data" / "daily_brew_2.db"

    monkeypatch.chdir(tmp_path)
    metrics = repo.get_dashboard_metrics()
    assert metrics["total_orders"] >= 1000


def test_database_path_can_be_isolated_with_environment_override(
    monkeypatch,
    tmp_path: Path,
) -> None:
    import database.connection as db_conn

    isolated_path = tmp_path / "isolated.sqlite"
    monkeypatch.setenv("DAILY_BREW_DB_PATH", str(isolated_path))
    assert db_conn.resolve_db_path() == isolated_path
    assert db_conn.resolve_db_path(tmp_path / "explicit.sqlite") == tmp_path / "explicit.sqlite"


def test_brew_buddy_navigation_and_chat_persist_in_session(
    login_to_app,
    monkeypatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    streamlit_testing = pytest.importorskip("streamlit.testing.v1")
    at = streamlit_testing.AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
    at.query_params["page"] = "brew-buddy"
    at.run()
    login_to_app(at)
    assert not at.exception
    assert at.sidebar.radio[0].value == "Brew Buddy AI"
    assert at.chat_input

    at.chat_input[0].set_value("How should I store cold brew?").run()
    assert not at.exception
    combined = "\n".join(markdown.value for markdown in at.markdown)
    assert "2–6" in combined or "refrigerated" in combined.lower()

    assert at.button(key="brew_buddy_clear")
    assert at.button(key="brew_buddy_new")

    at.chat_input[0].set_value("Hello").run()
    assert at.chat_message
    at.button(key="brew_buddy_clear").click().run()
    assert at.session_state["brew_buddy_messages"] == []
    assert at.session_state["brew_buddy_conversation_id"] >= 2

    at.chat_input[0].set_value("Thank you").run()
    assert at.chat_message
    at.button(key="brew_buddy_new").click().run()
    assert at.session_state["brew_buddy_messages"] == []


def test_empty_database_and_missing_table_handling(monkeypatch, tmp_path: Path, login_to_app) -> None:
    empty_db = tmp_path / "empty.db"
    with managed_connection(empty_db, create_if_missing=True) as conn:
        initialize_schema(conn)

    metrics = repo.get_dashboard_metrics(db_path=empty_db)
    assert metrics == {
        "total_orders": 0,
        "open_tickets": 0,
        "delayed_shipments": 0,
        "multiple_open_ticket_customers": 0,
    }
    assert repo.get_recent_orders(db_path=empty_db) == []
    assert repo.get_open_tickets_enriched(db_path=empty_db) == []

    # Uninitialized SQLite file (no tables) -> raises DatabaseSchemaError
    blank_db = tmp_path / "blank.db"
    sqlite3.connect(str(blank_db)).close()
    with pytest.raises(DatabaseSchemaError):
        repo.get_dashboard_metrics(db_path=blank_db)

    # AppTest renders empty DB and schema error cleanly without crashing
    streamlit_testing = pytest.importorskip("streamlit.testing.v1")
    import database.connection as db_conn

    app_path = str(PROJECT_ROOT / "app.py")

    monkeypatch.setattr(db_conn, "DEFAULT_DB_PATH", empty_db)
    at_empty = streamlit_testing.AppTest.from_file(app_path, default_timeout=15)
    at_empty.run()
    assert not at_empty.exception
    at_empty.query_params["page"] = "dashboard"
    at_empty.run()
    login_to_app(at_empty)
    assert not at_empty.exception
    assert any("currently empty" in info.value for info in at_empty.info)

    monkeypatch.setattr(db_conn, "DEFAULT_DB_PATH", blank_db)
    at_schema = streamlit_testing.AppTest.from_file(app_path, default_timeout=15)
    at_schema.run()
    assert not at_schema.exception
    assert any("Schema validation failed" in err.value for err in at_schema.error)
