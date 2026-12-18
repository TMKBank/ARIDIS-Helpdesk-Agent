"""SQLite schema and connections for the fictional shop."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

DEFAULT_DATABASE = Path(__file__).resolve().parents[1] / "data" / "helpdesk.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE
) STRICT;

CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL UNIQUE,
    price_vnd INTEGER NOT NULL CHECK (price_vnd >= 0)
) STRICT;

CREATE TABLE IF NOT EXISTS inventory (
    product_id TEXT NOT NULL REFERENCES products(product_id),
    size INTEGER NOT NULL CHECK (size > 0),
    quantity INTEGER NOT NULL CHECK (quantity >= 0),
    PRIMARY KEY (product_id, size)
) STRICT;

CREATE TABLE IF NOT EXISTS orders (
    order_number TEXT PRIMARY KEY NOT NULL,
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    status TEXT NOT NULL CHECK (status IN ('processing', 'shipped', 'delivered', 'cancelled')),
    ordered_on TEXT NOT NULL,
    delivered_on TEXT,
    CHECK ((status = 'delivered') = (delivered_on IS NOT NULL)),
    CHECK (delivered_on >= ordered_on)
) STRICT;

CREATE TABLE IF NOT EXISTS order_items (
    order_number TEXT NOT NULL REFERENCES orders(order_number),
    product_id TEXT NOT NULL,
    size INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_vnd INTEGER NOT NULL CHECK (unit_price_vnd >= 0),
    PRIMARY KEY (order_number, product_id, size),
    FOREIGN KEY (product_id, size) REFERENCES inventory(product_id, size)
) STRICT;
"""


@contextmanager
def open_database(path: Path = DEFAULT_DATABASE) -> Iterator[sqlite3.Connection]:
    """Enable foreign keys, commit successful writes, and always close the connection."""
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection
