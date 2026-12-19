import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from data.seed import seed_database
from src.database import open_database
from src.run_log import RunLog
from src.ticket_tool import create_ticket


def test_ticket_creation_is_idempotent_across_concurrent_runs(tmp_path):
    database = tmp_path / "helpdesk.sqlite"
    seed_database(database)
    # Simulate a database seeded before ticket support was added.
    with open_database(database) as connection:
        connection.execute("DROP TABLE tickets")

    customer_id = "demo-ticket-customer"
    request_id = uuid4()
    issue = "Private fictional issue with shoe packaging"

    def submit(issue_text):
        run_log = RunLog(str(uuid4()), tmp_path / "runs")
        result = create_ticket(
            {"issue": issue_text},
            run_log,
            customer_id=customer_id,
            request_id=request_id,
            customer_requested=True,
            database_path=database,
        )
        audit = (run_log.directory / "audit.jsonl").read_text(encoding="utf-8")
        record = json.loads(audit)
        assert record["run_id"] == run_log.run_id
        assert record["tool"] == "create_ticket"
        assert issue_text not in audit
        assert customer_id not in audit
        assert str(request_id) not in audit
        return result.model_dump(), record["outcome"]

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, retry = executor.map(submit, [issue, issue])

    assert first == retry
    result, outcome = first
    assert result["ok"] is True
    assert outcome == "success"
    ticket_id = result["data"]["ticket_id"]
    assert ticket_id.startswith("TKT-")
    conflict, outcome = submit("Changed fictional issue")
    assert conflict["error"] == "request_conflict"
    assert outcome == "tool_error"
    with open_database(database) as connection:
        assert connection.execute("SELECT ticket_id, customer_id, request_id, issue FROM tickets").fetchall() == [
            (ticket_id, customer_id, str(request_id), issue)
        ]


def test_ticket_requires_issue_and_trusted_customer_authorization(tmp_path):
    database = tmp_path / "helpdesk.sqlite"
    seed_database(database)
    run_log = RunLog(str(uuid4()), tmp_path / "runs")
    context = {"customer_id": "demo-customer", "request_id": uuid4(), "database_path": database}

    for arguments in ({}, {"issue": " "}, {"issue": "Damaged box", "customer_requested": True}):
        result = create_ticket(arguments, run_log, **context)
        assert result.model_dump() == {
            "ok": False,
            "error": "invalid_input",
            "hint": "Vui lòng kiểm tra các thông tin bắt buộc và định dạng của chúng.",
        }
    result = create_ticket({"issue": "Damaged box"}, run_log, **context)
    assert result.model_dump() == {
        "ok": False,
        "error": "permission_denied",
        "hint": "Vui lòng xác nhận bạn muốn tạo phiếu hỗ trợ.",
    }
    with open_database(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM tickets").fetchone() == (0,)

    audit = (run_log.directory / "audit.jsonl").read_text(encoding="utf-8")
    records = [json.loads(line) for line in audit.splitlines()]
    assert [record["outcome"] for record in records] == ["invalid_input"] * 3 + ["tool_error"]
