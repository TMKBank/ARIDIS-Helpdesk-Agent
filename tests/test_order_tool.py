import json
from uuid import uuid4

from data.seed import seed_database
from src.order_tool import get_order
from src.run_log import RunLog


def test_get_order_returns_only_verified_order_and_audits_every_attempt(tmp_path):
    database = tmp_path / "helpdesk.sqlite"
    seed_database(database, frozen=True)
    run_log = RunLog(str(uuid4()), tmp_path / "runs")
    phone = "+12025550100"

    def lookup(order_number, phone_number):
        return get_order(
            {"order_number": order_number, "phone_number": phone_number},
            run_log,
            database_path=database,
        ).model_dump()

    assert lookup("ORD-0001", phone) == {
        "ok": True,
        "data": {
            "order_number": "ORD-0001",
            "customer_id": "CUST-001",
            "status": "delivered",
            "ordered_on": "2026-12-15",
            "delivered_on": "2026-12-17",
            "items": [{
                "product_id": "SKU-001",
                "product_name": "Harbor Canvas",
                "size": 39,
                "quantity": 1,
                "returned_quantity": 0,
                "unit_price_vnd": 490_000,
            }],
        },
    }
    wrong_phone = lookup("ORD-0001", "+12025550101")
    assert wrong_phone == lookup("ORD-9999", phone) == {
        "ok": False,
        "error": "order_not_verified",
        "hint": "Vui lòng kiểm tra mã đơn hàng và số điện thoại đã dùng khi đặt hàng.",
    }
    malformed = lookup("invalid", phone)
    assert malformed["error"] == "invalid_input"
    assert set(malformed) == {"ok", "error", "hint"}

    audit = (run_log.directory / "audit.jsonl").read_text(encoding="utf-8")
    records = [json.loads(line) for line in audit.splitlines()]
    assert [entry["outcome"] for entry in records] == ["success", "tool_error", "tool_error", "invalid_input"]
    assert {(entry["run_id"], entry["tool"]) for entry in records} == {(run_log.run_id, "get_order")}
    assert "ORD-0001" not in audit
    assert phone not in audit


def test_get_order_missing_database_fails_without_creating_it(tmp_path):
    database = tmp_path / "missing.sqlite"
    run_log = RunLog(str(uuid4()), tmp_path / "runs")

    result = get_order(
        {"order_number": "ORD-0001", "phone_number": "+12025550100"},
        run_log,
        database_path=database,
    )

    assert result.model_dump() == {
        "ok": False,
        "error": "tool_failure",
        "hint": "Vui lòng thử lại sau hoặc liên hệ bộ phận hỗ trợ.",
    }
    assert not database.exists()
    assert json.loads((run_log.directory / "audit.jsonl").read_text(encoding="utf-8"))["outcome"] == "exception"


def test_mcp_server_exposes_only_verified_lookup(tmp_path):
    import asyncio
    import sys

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    database = tmp_path / "orders.sqlite"
    seed_database(database, frozen=True)

    async def check():
        params = StdioServerParameters(command=sys.executable, args=[
            "-m", "src.mcp_server", "--database", str(database), "--runs", str(tmp_path),
        ])
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            assert [tool.name for tool in tools] == ["get_order"]
            assert set(tools[0].inputSchema["required"]) == {"order_number", "phone_number"}
            for phone, verified in [("+12025550100", True), ("+12025550101", False)]:
                result = await session.call_tool("get_order", {"order_number": "ORD-0001", "phone_number": phone})
                assert result.structuredContent["ok"] is verified
                if not verified:
                    assert result.structuredContent["error"] == "order_not_verified"
                    assert "data" not in result.structuredContent

    asyncio.run(check())
