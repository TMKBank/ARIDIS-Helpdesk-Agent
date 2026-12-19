import sqlite3
import sys
from pathlib import Path

import pytest

from data import seed
from data.seed import seed_database
from src.database import open_database


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "helpdesk.sqlite"
    seed_database(path)
    return path


def test_seed_contains_complete_fictional_data(database: Path) -> None:
    with open_database(database) as connection:
        counts = connection.execute(
            """
            SELECT (SELECT COUNT(*) FROM customers), (SELECT COUNT(*) FROM products),
                   (SELECT COUNT(*) FROM inventory), (SELECT COUNT(*) FROM orders),
                   (SELECT COUNT(DISTINCT order_number) FROM order_items)
            """
        ).fetchone()
        assert counts == (5, 10, 30, 20, 20)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        stock_range = connection.execute(
            "SELECT MIN(quantity), MAX(quantity) FROM inventory"
        ).fetchone()
        assert stock_range is not None and stock_range[0] == 0 and stock_range[1] > 0
        assert connection.execute("SELECT COUNT(DISTINCT status) FROM orders").fetchone() == (4,)


def test_rerun_preserves_changes_and_reset_restores_seed(database: Path) -> None:
    stock_query = "SELECT quantity FROM inventory WHERE product_id = 'SKU-001' AND size = 40"
    with open_database(database) as connection:
        initial_stock = connection.execute(stock_query).fetchone()
        connection.execute("UPDATE inventory SET quantity = 99 WHERE product_id = 'SKU-001'")

    assert seed_database(database) is False
    with open_database(database) as connection:
        assert connection.execute(stock_query).fetchone() == (99,)

    assert seed_database(database, reset=True) is True
    with open_database(database) as connection:
        assert connection.execute(stock_query).fetchone() == initial_stock
        assert connection.execute("SELECT COUNT(*) FROM orders").fetchone() == (20,)


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE inventory SET quantity = -1",
        "UPDATE inventory SET quantity = 1.5",
        "UPDATE orders SET customer_id = 'UNKNOWN'",
        "UPDATE order_items SET size = 99",
    ],
)
def test_database_rejects_invalid_data(database: Path, statement: str) -> None:
    with pytest.raises(sqlite3.IntegrityError), open_database(database) as connection:
        connection.execute(statement)


def test_failed_reset_rolls_back(database: Path) -> None:
    with open_database(database) as connection:
        connection.execute("UPDATE inventory SET quantity = 99 WHERE product_id = 'SKU-001'")
        connection.execute(
            """
            CREATE TRIGGER block_seed BEFORE INSERT ON order_items
            BEGIN SELECT RAISE(ABORT, 'simulated seed failure'); END
            """
        )

    with pytest.raises(sqlite3.IntegrityError, match="simulated seed failure"):
        seed_database(database, reset=True)

    with open_database(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM order_items").fetchone() == (20,)
        assert connection.execute(
            "SELECT DISTINCT quantity FROM inventory WHERE product_id = 'SKU-001'"
        ).fetchall() == [(99,)]


@pytest.mark.parametrize(
    ("args", "message"), [((), "Kept existing data"), (("--reset",), "Seeded")]
)
def test_seed_command(database, monkeypatch, capsys, args, message):
    monkeypatch.setattr(seed, "DEFAULT_DATABASE", database)
    monkeypatch.setattr(sys, "argv", ["seed", *args])

    assert seed.main() == 0
    assert message in capsys.readouterr().out


def test_seed_command_reports_database_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(seed, "DEFAULT_DATABASE", tmp_path / "missing" / "helpdesk.sqlite")
    monkeypatch.setattr(sys, "argv", ["seed"])

    assert seed.main() == 1
    assert "Could not seed helpdesk.sqlite" in capsys.readouterr().err


def test_demo_order_is_recent_and_stable(tmp_path, monkeypatch):
    from datetime import date
    from src import returns

    db = tmp_path / "shop.sqlite"
    monkeypatch.setattr(returns, "today_in_vietnam", lambda: date(2027, 1, 1))
    assert seed_database(db)
    monkeypatch.setattr(returns, "today_in_vietnam", lambda: date(2027, 2, 1))
    assert not seed_database(db)
    with open_database(db) as conn:
        assert conn.execute(
            """SELECT phone, ordered_on, delivered_on, product_id, size, quantity, unit_price_vnd
               FROM orders JOIN customers USING(customer_id) JOIN order_items USING(order_number)
               WHERE order_number='ORD-0001'"""
        ).fetchone() == ("+84823101791", "2026-12-29", "2026-12-31", "SKU-001", 39, 1, 490000)
