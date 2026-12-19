"""Persist a small set of sourced facts for each fictional customer."""

from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from src.database import MEMORY_SCHEMA, open_database


class CustomerFact(NamedTuple):
    value: str
    source: str
    collected_at: str
    source_run_id: str


def load_facts(database_path: Path, customer_id: str) -> dict[str, CustomerFact]:
    if not database_path.is_file():
        return {}
    with open_database(database_path, read_only=True) as connection:
        if connection.execute(
            "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'customer_facts'"
        ).fetchone() is None:
            return {}
        rows = connection.execute(
            "SELECT name, value, source, collected_at, source_run_id FROM customer_facts WHERE customer_id = ?",
            (customer_id,),
        ).fetchall()
    return {name: CustomerFact(*fact) for name, *fact in rows}


def save_facts(
    database_path: Path, customer_id: str, values: dict[str, str], *, source: str, run_id: str
) -> None:
    collected_at = datetime.now(UTC).isoformat(timespec="microseconds")
    with open_database(database_path) as connection:
        connection.execute(MEMORY_SCHEMA)
        connection.executemany(
            """
            INSERT INTO customer_facts (customer_id, name, value, source, collected_at, source_run_id)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (customer_id, name) DO UPDATE SET
                value = excluded.value,
                source = excluded.source,
                collected_at = excluded.collected_at,
                source_run_id = excluded.source_run_id
            WHERE excluded.collected_at >= customer_facts.collected_at
            """,
            [(customer_id, name, value, source, collected_at, run_id) for name, value in values.items()],
        )
