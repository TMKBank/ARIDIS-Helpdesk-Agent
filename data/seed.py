"""Create or reset the local ARIDIS demo database."""

import argparse
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

from src.database import DEFAULT_DATABASE, SCHEMA, open_database

DEMO_PHONE = "+84823101791"
FIXTURE_DATE = date(2026, 12, 18)
SIZES = (39, 40, 41)
STATUSES = ("delivered", "shipped", "processing", "cancelled")
PRODUCTS = (
    ("Harbor Canvas", 490_000, (8, 4, 0)),
    ("Summit Trail", 890_000, (0, 6, 2)),
    ("Lantern Runner", 750_000, (5, 3, 1)),
    ("Drift Court", 640_000, (2, 0, 6)),
    ("Metro Knit", 720_000, (7, 4, 2)),
    ("Dune Walker", 680_000, (0, 1, 5)),
    ("Cedar Slip-On", 520_000, (6, 2, 0)),
    ("Breeze Trainer", 810_000, (3, 7, 8)),
    ("Pine Trek", 930_000, (1, 0, 4)),
    ("Delta Classic", 610_000, (4, 2, 5)),
)


def insert_fixtures(connection: sqlite3.Connection, *, frozen: bool) -> None:
    if frozen:
        # Giữ nguyên ngày và số trong các ca đánh giá đã công bố.
        today = FIXTURE_DATE
    else:
        from src.returns import today_in_vietnam

        today = today_in_vietnam()
    customer_ids = [f"CUST-{number:03d}" for number in range(1, 6)]
    phones = [f"+1202555{100 + i:04d}" for i in range(len(customer_ids))]
    if not frozen:
        phones[0] = DEMO_PHONE
    connection.executemany(
        "INSERT INTO customers (customer_id, name, phone) VALUES (?, ?, ?)",
        [
            (customer_id, f"Demo Customer {index + 1}", phones[index])
            for index, customer_id in enumerate(customer_ids)
        ],
    )

    product_ids = [f"SKU-{number:03d}" for number in range(1, len(PRODUCTS) + 1)]
    for product_id, (name, price, stock) in zip(product_ids, PRODUCTS, strict=True):
        connection.execute(
            "INSERT INTO products (product_id, name, price_vnd) VALUES (?, ?, ?)",
            (product_id, name, price),
        )
        connection.executemany(
            "INSERT INTO inventory (product_id, size, quantity) VALUES (?, ?, ?)",
            [(product_id, size, quantity) for size, quantity in zip(SIZES, stock, strict=True)],
        )

    for index in range(20):
        order_number = f"ORD-{index + 1:04d}"
        customer_id = customer_ids[index % len(customer_ids)]
        status = STATUSES[index % len(STATUSES)]
        ordered_on = today - timedelta(days=3 * (index + 1))
        delivered_on = (ordered_on + timedelta(days=2)).isoformat() if status == "delivered" else None
        connection.execute(
            """
            INSERT INTO orders (order_number, customer_id, status, ordered_on, delivered_on)
            VALUES (?, ?, ?, ?, ?)
            """,
            (order_number, customer_id, status, ordered_on.isoformat(), delivered_on),
        )
        product_index = index % len(PRODUCTS)
        connection.execute(
            """
            INSERT INTO order_items (order_number, product_id, size, quantity, unit_price_vnd)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                order_number,
                product_ids[product_index],
                SIZES[index % len(SIZES)],
                1,
                PRODUCTS[product_index][1],
            ),
        )


def seed_database(path: Path = DEFAULT_DATABASE, *, reset: bool = False, frozen: bool = False) -> bool:
    """Seed an empty database or replace its demo rows when reset is explicit."""
    with open_database(path) as connection:
        connection.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
        if reset:
            for table in ("transactions", "order_items", "orders", "inventory", "products", "customers"):
                connection.execute(f"DELETE FROM {table}")
        elif connection.execute(
            """
            SELECT EXISTS (SELECT 1 FROM customers UNION ALL SELECT 1 FROM products)
            """
        ).fetchone()[0]:
            return False

        insert_fixtures(connection, frozen=frozen)
        return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="Replace the existing demo rows.")
    args = parser.parse_args()
    try:
        changed = seed_database(DEFAULT_DATABASE, reset=args.reset)
    except sqlite3.Error as error:
        print(f"Could not seed {DEFAULT_DATABASE.name} ({error}).", file=sys.stderr)
        return 1

    action = "Seeded" if changed else "Kept existing data in"
    print(f"{action} {DEFAULT_DATABASE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
