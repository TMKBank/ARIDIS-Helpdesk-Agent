import json
from uuid import uuid4

from data.seed import seed_database
from src.database import open_database
from src.run_log import RunLog
from src.stock_tool import get_product_stock


def test_stock_by_sku_and_name_with_audited_failures(tmp_path):
    database = tmp_path / "helpdesk.sqlite"
    seed_database(database)
    run_log = RunLog(str(uuid4()), tmp_path / "runs")

    def lookup(arguments):
        return get_product_stock(arguments, run_log, database_path=database).model_dump()

    assert lookup({"product_id": "SKU-001", "size": 40}) == {
        "ok": True,
        "data": {"product_id": "SKU-001", "product_name": "Harbor Canvas", "size": 40, "quantity": 4},
    }
    assert lookup({"product_name": " harbor canvas ", "size": 41})["data"]["quantity"] == 0
    assert lookup({"product_id": "SKU-001", "size": 42})["error"] == "size_not_found"
    assert lookup({"product_id": "SKU-999", "size": 40})["error"] == "product_not_found"
    assert lookup({"product_id": "SKU-001", "product_name": "Summit Trail", "size": 40})["error"] == (
        "product_not_found"
    )
    assert lookup({"size": 40})["error"] == "invalid_input"
    assert lookup({"product_id": "SKU-001", "size": "40"})["error"] == "invalid_input"

    audit = (run_log.directory / "audit.jsonl").read_text(encoding="utf-8")
    records = [json.loads(line) for line in audit.splitlines()]
    assert [(entry["run_id"], entry["tool"]) for entry in records] == [
        (run_log.run_id, "get_product_stock")
    ] * 7
    assert [entry["outcome"] for entry in records] == [
        "success", "success", "tool_error", "tool_error", "tool_error", "invalid_input", "invalid_input"
    ]
    assert "SKU-001" not in audit
    assert "Harbor Canvas" not in audit


def test_ambiguous_product_name_requires_sku(tmp_path):
    database = tmp_path / "helpdesk.sqlite"
    seed_database(database)
    with open_database(database) as connection:
        connection.execute("INSERT INTO products VALUES (?, ?, ?)", ("SKU-011", "harbor canvas", 490_000))
    run_log = RunLog(str(uuid4()), tmp_path / "runs")

    result = get_product_stock({"product_name": "Harbor Canvas", "size": 40}, run_log, database_path=database)

    assert result.model_dump() == {
        "ok": False,
        "error": "ambiguous_product",
        "hint": "Vui lòng cung cấp mã SKU của sản phẩm.",
    }
