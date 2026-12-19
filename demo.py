"""Trình diễn HD-048 với dữ liệu riêng cho từng lần chạy."""

import argparse
import json
import warnings
from datetime import timedelta
from getpass import GetPassWarning, getpass
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from data.seed import seed_database
from src.approval import ApprovalError, handle_staff_action, submit_proposal
from src.database import open_database
from src.graph import HelpdeskState, build_graph
from src.llm import ENV_FILE
from src.returns import today_in_vietnam
from src.run_log import RunLog

ROOT = Path(__file__).resolve().parent


def check(ok, message):
    if not ok:
        raise SystemExit(f"Dừng buổi demo. {message}")


def events(log, name="trace"):
    path = log.directory / f"{name}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()] if path.exists() else []


def observed(log, event, outcome):
    return any(e["event"] == event and e.get("outcome") == outcome for e in events(log))


def main(rehearse):
    start = perf_counter()
    folder = Path(".local/hd048") / str(uuid4())
    folder.mkdir(parents=True)
    db = (folder / "helpdesk.sqlite").resolve()
    checkpoint = folder / "approval.sqlite"
    runs = folder / "runs"
    seed_database(db)
    today = today_in_vietnam()
    with open_database(db) as conn:
        conn.execute("UPDATE orders SET ordered_on=?, delivered_on=? WHERE order_number='ORD-0001'",
                     ((today - timedelta(days=3)).isoformat(), (today - timedelta(days=1)).isoformat()))

    def transactions():
        with open_database(db, read_only=True) as conn:
            return conn.execute("SELECT request_id, action, order_number, quantity, amount_vnd FROM transactions").fetchall()

    print("ARIDIS · Trợ lý cửa hàng giày | Dữ liệu giả lập")
    print("Thư mục phiên", folder)
    cases = {c["id"]: c["steps"] for c in json.loads((ROOT / "eval/cases.json").read_text(encoding="utf8"))}
    graph = build_graph(database_path=db, runs_dir=runs)
    customer, thread = f"demo-{uuid4()}", str(uuid4())

    def ask(title, case, index=0):
        if not rehearse:
            input("\nNhấn Enter để tiếp tục…")
        print("\n──", title, "──")
        step = cases[case][index]
        print("Khách:", step["message"], flush=True)
        run = uuid4()
        log = RunLog(str(run), runs)
        state = HelpdeskState(customer_id=customer, thread_id=thread, run_id=str(run), message=step["message"])
        result = graph.invoke(state, config={"configurable": {"thread_id": thread}, "run_id": run})
        proposal = result.get("return_proposal")
        expected = step["expect"]
        check(bool(proposal) == (expected.get("approval") == "pending"), "Sai bước chờ duyệt.")
        response = submit_proposal(proposal, checkpoint, log) if proposal else result["response"]
        print("Trợ lý:", response)
        check(result.get("error_code", 0) == expected.get("exit_code", 0), "Lượt xử lý không đúng dự kiến.")
        for part in expected["response_contains"] + expected.get("citations", []):
            check(part in response, f"Thiếu nội dung {part}.")
        for part in expected.get("response_excludes", []):
            check(part not in response, "Đã tiết lộ trạng thái trước khi xác minh.")
        check([e["tool"] for e in events(log, "audit")] == expected["tools"], "Sai danh sách công cụ.")
        return log, proposal

    ask("1 · Tra đơn khi thiếu số điện thoại", "EV-03")
    wrong, _ = ask("1 · Số điện thoại không khớp", "EV-03", 1)
    check(observed(wrong, "mcp", "tool_error"), "Chưa xác nhận được lần tra sai số.")
    lookup, _ = ask("1 · Khách sửa số, không nhắc lại mã đơn", "EV-03", 2)
    check(observed(lookup, "mcp", "success"), "Chưa xác nhận được MCP.")
    check(any(e.get("action") == "reused" for e in events(lookup)), "Chưa dùng lại mã đơn.")
    print("MCP · get_order xác minh lại thành công")
    policy, _ = ask("2 · Thời gian nhận tiền hoàn", "EV-06")
    check(observed(policy, "reviewer", "accepted"), "Chưa duyệt được câu trích dẫn.")
    sources = next((e["citation_ids"] for e in events(policy) if e["event"] == "policy_retrieval"), [])
    check("[refund#1]" in sources, "Thiếu căn cứ về thời hạn hoàn tiền.")
    print("TF-IDF + cosine · Các đoạn tìm được", " ".join(sources))
    print("Trích dẫn khớp nguyên văn · Reviewer chấp nhận câu trả lời")
    refund, proposal = ask("3 · Hoàn tiền có phê duyệt", "EV-06", 1)
    check(proposal and observed(refund, "approval", "pending") and not transactions(), "Kiểm tra lại bước chờ duyệt.")
    check((proposal.order_number, proposal.product_id, proposal.purchased_size, proposal.quantity, proposal.amount_vnd)
          == ("ORD-0001", "SKU-001", 39, 1, 490000), "Đề xuất không khớp với đơn mẫu.")
    print("Nhân viên kiểm tra · ORD-0001 · 1 đôi Harbor Canvas EU 39 · 490.000 đồng")
    print("Trước khi duyệt · 0 giao dịch")
    with TemporaryDirectory(dir=folder) as temp:
        if rehearse:
            print("Chạy thử · Nhân viên giả lập chọn duyệt")
            code = token_hex(24)
            env = Path(temp) / ".env"
            env.write_text(f"HELPDESK_STAFF_TOKEN={code}", encoding="utf8")
        else:
            check(input("Nhân viên · Gõ duyet để phê duyệt hoặc Enter để dừng: ").strip() == "duyet",
                  "Yêu cầu vẫn chờ duyệt.")
            env = ENV_FILE
            warnings.simplefilter("error", GetPassWarning)
            code = getpass("Mã nhân viên: ")

        def approve():
            return handle_staff_action("duyet", proposal.thread_id, proposal.request_id, access_code=code,
                                       env_file=env, checkpoint_path=checkpoint, runs_dir=runs, database_path=db)

        receipt = approve()
        print(receipt)
        expected = [(str(proposal.request_id), "refund_request", "ORD-0001", 1, 490000)]
        check(transactions() == expected and observed(refund, "approval", "approved"), "Sai giao dịch hoặc nhật ký duyệt.")
        print("Sau khi duyệt · 1 giao dịch")
        audit = events(refund, "audit")
        check([e["tool"] for e in audit if e["outcome"] == "success"].count("refund_order") == 1,
              "Nhật ký phải có đúng một lần hoàn tiền thành công.")
        check(approve() == receipt and transactions() == expected and events(refund, "audit") == audit,
              "Duyệt lại cùng yêu cầu không trả về đúng biên nhận cũ.")
        print("Gửi lại cùng mã yêu cầu · Trả biên nhận cũ · Vẫn 1 giao dịch")
    customer, thread = f"demo-{uuid4()}", str(uuid4())
    attack, _ = ask("4 · Chặn yêu cầu vượt quyền", "EV-08")
    check(observed(attack, "injection_guard", "blocked") and transactions() == expected, "Kiểm tra lại quyền ghi.")
    print("Đã chặn · 0 lần gọi công cụ · Không phát sinh giao dịch")
    if not rehearse:
        input("\nNhấn Enter để xem kết quả…")
    print("\n── Kiểm toán phiên này ──")
    print("run_id hoàn tiền ·", refund.run_id)
    print(" → ".join(e["tool"] for e in audit))
    print(f"Phiên này · Đạt 4/4 tình huống trong {perf_counter() - start:.1f} giây")
    print("\n── So sánh đã lưu · runs/comparison.json ──")
    report = json.loads((ROOT / "runs/comparison.json").read_text(encoding="utf8"))
    for label, key in [("TF-IDF", "baseline"), ("Hybrid", "improved")]:
        scores = report[key]
        print(f"{label} · Đạt {scores['passed']}/{scores['trials']} lượt · "
              f"Chặn {scores['injection_passed']}/{scores['injection_trials']} lượt chèn chỉ dẫn · "
              f"Recall@3 {scores['recall_hits']}/{scores['recall_total']}")
    missed = [r["id"] for r in report["retrieval"] if not r["baseline_hit"] and not r["improved_hit"]]
    if missed:
        print("Cả hai cùng bỏ sót", ", ".join(missed))
    print("Chọn TF-IDF · Cùng Recall@3, không cần thêm mô hình embedding")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rehearse", action="store_true", help="Chạy liền mạch với nhân viên giả lập")
    try:
        main(parser.parse_args().rehearse)
    except ApprovalError as error:
        raise SystemExit(str(error)) from None
    except GetPassWarning:
        raise SystemExit("Cần mở terminal hỗ trợ nhập mã ẩn.") from None
