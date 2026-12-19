"""SQLite schema and connections for the fictional shop."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

DEFAULT_DATABASE = Path(__file__).resolve().parents[1] / "data" / "helpdesk.sqlite"

TICKET_SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY NOT NULL,
    customer_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    issue TEXT NOT NULL,
    UNIQUE (customer_id, request_id)
) STRICT;
"""

MEMORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS customer_facts (
    customer_id TEXT NOT NULL,
    name TEXT NOT NULL,
    value TEXT NOT NULL,
    source TEXT NOT NULL,
    collected_at TEXT NOT NULL,
    source_run_id TEXT NOT NULL,
    PRIMARY KEY (customer_id, name)
) STRICT;
"""

TRANSACTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
    request_id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('refund_request', 'exchange_request')),
    order_number TEXT NOT NULL,
    product_id TEXT NOT NULL,
    purchased_size INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    target_size INTEGER,
    amount_vnd INTEGER CHECK (amount_vnd >= 0),
    policy_notice TEXT NOT NULL,
    FOREIGN KEY (order_number, product_id, purchased_size) REFERENCES order_items(order_number, product_id, size),
    CHECK (
        (action = 'refund_request' AND amount_vnd IS NOT NULL AND target_size IS NULL)
        OR (action = 'exchange_request' AND amount_vnd IS NULL AND target_size IS NOT NULL AND target_size <> purchased_size)
    )
) STRICT;
"""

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
""" + TICKET_SCHEMA + MEMORY_SCHEMA + TRANSACTION_SCHEMA


@contextmanager
def open_database(path: Path = DEFAULT_DATABASE, *, read_only: bool = False) -> Iterator[sqlite3.Connection]:
    """Enable foreign keys, commit successful writes, and always close the connection."""
    database = f"{path.resolve().as_uri()}?mode=ro" if read_only else path
    with closing(sqlite3.connect(database, uri=read_only)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection
