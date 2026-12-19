import json
from datetime import date
from uuid import uuid4

import pytest

from data.seed import seed_database
from src import approval
from src.approval import ApprovalError, handle_staff_action, submit_proposal
from src.database import open_database
from src.rag import retriever
from src.returns import ReturnProposal
from src.run_log import RunLog
from src.transactions import refund_order, request_exchange


@pytest.fixture
def demo(tmp_path):
    database = tmp_path / "helpdesk.sqlite"
    seed_database(database, frozen=True)
    env = tmp_path / ".env"
    env.write_text("HELPDESK_STAFF_TOKEN=mock-staff-token\n", encoding="utf-8")
    return database, tmp_path / "approval.sqlite", env, tmp_path / "runs"


def submit(demo, *, exchange=False, verified_customer_id="CUST-001"):
    _, checkpoint, _, runs = demo
    proposal = ReturnProposal(
        thread_id=uuid4(), request_id=uuid4(), action="exchange_request" if exchange else "refund_request",
        order_number="ORD-0001", product_id="SKU-001", purchased_size=39, quantity=1,
        requested_on=date(2026, 12, 31), target_size=40 if exchange else None,
        amount_vnd=None if exchange else 490_000, verified_customer_id=verified_customer_id, condition_met=True,
        summary="Đề xuất đổi trả đang chờ nhân viên xem xét.",
    )
    log = RunLog(str(proposal.request_id), runs)
    submit_proposal(proposal, checkpoint, log)
    return proposal, log


def staff_action(demo, proposal, action="duyet"):
    database, checkpoint, env, runs = demo
    return handle_staff_action(
        action, proposal.thread_id, proposal.request_id,
        access_code="mock-staff-token", env_file=env, checkpoint_path=checkpoint,
        runs_dir=runs, database_path=database,
    )


@pytest.mark.parametrize("exchange", [False, True])
@pytest.mark.parametrize("rejected", [False, True], ids=["pending", "rejected"])
def test_unapproved_proposal_cannot_authorize_write(demo, exchange, rejected):
    database, checkpoint, _, _ = demo
    proposal, log = submit(demo, exchange=exchange)
    if rejected:
        assert f"Đã từ chối yêu cầu {proposal.request_id}." == staff_action(demo, proposal, "tu-choi")
        assert f"Đã từ chối yêu cầu {proposal.request_id}." == staff_action(demo, proposal)
    tool = request_exchange if exchange else refund_order
    result = tool(
        {"thread_id": proposal.thread_id, "request_id": proposal.request_id},
        log, approved=proposal, checkpoint_path=checkpoint, database_path=database,
    )
    assert result.error == "permission_denied"
    with open_database(database, read_only=True) as connection:
        assert connection.execute("SELECT COUNT(*) FROM transactions").fetchone() == (0,)
    audit = json.loads((log.directory / "audit.jsonl").read_text(encoding="utf-8"))
    assert (audit["tool"], audit["run_id"], audit["outcome"]) == (tool.__name__, log.run_id, "tool_error")


def test_exchange_rechecks_stock_and_retry_is_atomic(demo):
    database, checkpoint, _, _ = demo
    proposal, log = submit(demo, exchange=True)
    with open_database(database) as connection:
        connection.execute("UPDATE inventory SET quantity = 0 WHERE product_id = 'SKU-001' AND size = 40")
    with pytest.raises(ApprovalError, match="không còn đủ hàng"):
        staff_action(demo, proposal)
    with open_database(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM transactions").fetchone() == (0,)
        connection.execute("UPDATE inventory SET quantity = 1 WHERE product_id = 'SKU-001' AND size = 40")
        connection.execute(
            """CREATE TRIGGER fail_exchange BEFORE INSERT ON transactions
               BEGIN SELECT RAISE(ABORT, 'mock failure'); END"""
        )
    with pytest.raises(ApprovalError, match="Chưa ghi giao dịch"):
        staff_action(demo, proposal)
    with open_database(database) as connection:
        assert connection.execute("SELECT quantity FROM inventory WHERE product_id = 'SKU-001' AND size = 40").fetchone() == (1,)
        assert connection.execute("SELECT COUNT(*) FROM transactions").fetchone() == (0,)
        connection.execute("DROP TRIGGER fail_exchange")

    receipt = staff_action(demo, proposal)
    assert "Đã ghi giao dịch đổi cỡ mô phỏng" in receipt and "Cỡ mới là EU 40" in receipt
    assert staff_action(demo, proposal) == receipt
    arguments = {"thread_id": proposal.thread_id, "request_id": proposal.request_id}
    altered = proposal.model_copy(update={"quantity": 2})
    denied = request_exchange(arguments, log, approved=altered, checkpoint_path=checkpoint, database_path=database)
    assert denied.error == "permission_denied"
    repeated = request_exchange(arguments, log, approved=proposal, checkpoint_path=checkpoint, database_path=database)
    assert repeated.ok and repeated.data.request_id == str(proposal.request_id)
    with open_database(database, read_only=True) as connection:
        assert connection.execute("SELECT quantity FROM inventory WHERE product_id = 'SKU-001' AND size = 40").fetchone() == (0,)
        assert connection.execute("SELECT request_id, target_size, amount_vnd FROM transactions").fetchall() == [
            (str(proposal.request_id), 40, None),
        ]

    second, _ = submit(demo)
    with pytest.raises(ApprovalError, match="Số đôi còn có thể đổi trả không đủ"):
        staff_action(demo, second)


def test_exchange_retry_after_commit_before_checkpoint_reuses_transaction(demo, monkeypatch):
    database, _, _, _ = demo
    proposal, log = submit(demo, exchange=True)

    def stop_after_commit(*args, **kwargs):
        assert request_exchange(*args, **kwargs).ok
        raise OSError("Gián đoạn sau khi SQLite đã ghi giao dịch.")

    with monkeypatch.context() as patch:
        patch.setattr(approval, "request_exchange", stop_after_commit)
        with pytest.raises(OSError, match="Gián đoạn sau khi SQLite đã ghi giao dịch"):
            staff_action(demo, proposal)

    with open_database(database, read_only=True) as connection:
        rows_before_retry = connection.execute("SELECT request_id FROM transactions").fetchall()
        stock_before_retry = connection.execute(
            "SELECT quantity FROM inventory WHERE product_id = 'SKU-001' AND size = 40"
        ).fetchone()
    assert rows_before_retry == [(str(proposal.request_id),)]
    assert stock_before_retry == (3,)

    receipt = staff_action(demo, proposal)

    assert str(proposal.request_id) in receipt and "Cỡ mới là EU 40" in receipt
    with open_database(database, read_only=True) as connection:
        assert connection.execute("SELECT request_id FROM transactions").fetchall() == rows_before_retry
        assert connection.execute(
            "SELECT quantity FROM inventory WHERE product_id = 'SKU-001' AND size = 40"
        ).fetchone() == stock_before_retry
    records = [json.loads(line) for line in (log.directory / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [record["tool"] for record in records] == ["search_policy", "request_exchange", "request_exchange"]
    assert all(record["run_id"] == str(proposal.request_id) and record["outcome"] == "success" for record in records)


@pytest.mark.parametrize(
    ("update", "hint"),
    [
        ("UPDATE orders SET customer_id = 'CUST-002' WHERE order_number = 'ORD-0001'", "Không còn xác minh"),
        ("UPDATE orders SET delivered_on = '2026-12-16' WHERE order_number = 'ORD-0001'", "quá thời hạn"),
        ("UPDATE order_items SET unit_price_vnd = 400000 WHERE order_number = 'ORD-0001'", "Số tiền hoàn không còn khớp"),
        (None, "chưa có đủ căn cứ từ chính sách"),
    ],
)
def test_refund_rechecks_current_evidence(demo, monkeypatch, update, hint):
    database, _, _, _ = demo
    proposal, _ = submit(demo)
    if update:
        with open_database(database) as connection:
            connection.execute(update)
    else:
        monkeypatch.setattr(retriever, "retrieve_policy", lambda *args, **kwargs: [])
    with pytest.raises(ApprovalError, match=hint):
        staff_action(demo, proposal)
    with open_database(database, read_only=True) as connection:
        assert connection.execute("SELECT COUNT(*) FROM transactions").fetchone() == (0,)


def test_existing_database_gains_transaction_table_without_reseeding(demo):
    database, _, _, _ = demo
    with open_database(database) as connection:
        connection.execute("DROP TABLE transactions")
    proposal, _ = submit(demo)
    assert "490.000 đồng" in staff_action(demo, proposal)
    with open_database(database, read_only=True) as connection:
        assert connection.execute("SELECT COUNT(*) FROM orders").fetchone() == (20,)
        assert connection.execute("SELECT COUNT(*) FROM transactions").fetchone() == (1,)
    seed_database(database, reset=True, frozen=True)
    with open_database(database, read_only=True) as connection:
        assert connection.execute("SELECT COUNT(*) FROM transactions").fetchone() == (0,)


def test_checkpoint_without_verified_customer_requires_new_request(demo):
    database, _, _, _ = demo
    proposal, _ = submit(demo, verified_customer_id=None)
    with pytest.raises(ApprovalError, match="gửi yêu cầu mới"):
        staff_action(demo, proposal)
    with open_database(database, read_only=True) as connection:
        assert connection.execute("SELECT COUNT(*) FROM transactions").fetchone() == (0,)
