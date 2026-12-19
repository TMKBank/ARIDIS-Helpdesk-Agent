from datetime import datetime
from uuid import uuid4

from src.memory import load_facts, save_facts


def test_updating_shared_fact_names_preserves_other_customers_values_and_sources(tmp_path):
    database = tmp_path / "helpdesk.sqlite"
    first_customer = f"demo-{uuid4()}"
    other_customer = f"demo-{uuid4()}"
    initial_run, other_run, new_run = (str(uuid4()) for _ in range(3))

    save_facts(database, first_customer, {"order_number": "ORD-0001"}, source="customer_message", run_id=initial_run)
    save_facts(database, other_customer, {"order_number": "ORD-0002"}, source="get_order", run_id=other_run)
    first_before = load_facts(database, first_customer)["order_number"]
    other_before = load_facts(database, other_customer)["order_number"]

    save_facts(database, first_customer, {"order_number": "ORD-0006"}, source="get_order", run_id=new_run)

    updated = load_facts(database, first_customer)["order_number"]
    assert (updated.value, updated.source, updated.source_run_id) == ("ORD-0006", "get_order", new_run)
    assert datetime.fromisoformat(updated.collected_at) >= datetime.fromisoformat(first_before.collected_at)
    assert (other_before.value, other_before.source, other_before.source_run_id) == ("ORD-0002", "get_order", other_run)
    assert load_facts(database, other_customer)["order_number"] == other_before
    assert load_facts(database, f"demo-{uuid4()}") == {}
