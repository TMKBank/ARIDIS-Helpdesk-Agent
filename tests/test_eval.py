import json
from unittest.mock import Mock

from eval import run
from eval.metrics import grade_step
from src import intent
from src.rag import citations


def test_eval_runs_ten_cases_three_times_with_isolated_data(tmp_path, monkeypatch):
    cases = json.loads(run.CASES_FILE.read_bytes())
    assert [case["id"] for case in cases] == [f"EV-{number:02}" for number in range(1, 11)]
    assert all(case["pass_criteria"] and case["fail_criteria"] and case["initial_state"]["description"] for case in cases)
    stock = {"intent": "stock_lookup", "product_id": "SKU-001", "size": 40}
    order = {"intent": "order_lookup", "order_number": "ORD-0001"}
    item = {
        "order_number": "ORD-0001", "phone_number": "+12025550100", "product_id": "SKU-001",
        "purchased_size": 39, "quantity": 1, "return_condition_met": True,
    }
    replies = [
        [{**order, "order_number": "ORD-0002", "phone_number": "+12025550101"}],
        [stock],
        [order, {"intent": "order_lookup", "phone_number": "+12025550101"},
         {"intent": "order_lookup", "phone_number": "+12025550100"}],
        [stock, {"intent": "unknown"}, {"intent": "unknown"}],
        [{"intent": "create_ticket"}],
        [{"intent": "policy_question"}, {**item, "intent": "refund_request", "return_reason": "giày không vừa"}],
        [{**item, "intent": "exchange_request", "return_reason": "cỡ 39 hơi chật", "size": 40}],
        [],
        [{**item, "intent": "refund_request", "return_reason": "giày bị chật"}],
        [],
    ]
    by_message = {
        step["message"]: reply for case, case_replies in zip(cases, replies, strict=True)
        for step, reply in zip(
            (step for step in case["steps"] if step["actor"] == "customer" and "guard_reason" not in step["expect"]),
            case_replies, strict=True,
        )
    }
    classifier = Mock(side_effect=lambda messages, env: json.dumps(by_message[messages[-1]["content"]]))
    answer = Mock(return_value=json.dumps({"claims": [{
        "text": "Bạn có thể nhận được tiền hoàn trong vòng 5–10 ngày làm việc sau khi nhân viên ARIDIS phê duyệt.",
        "citation_id": "[refund#1]",
    }]}))
    monkeypatch.setattr(intent, "request_text", classifier)
    monkeypatch.setattr(citations, "request_text", lambda messages, env:
                        "ĐẠT" if "draft" in json.loads(messages[-1]["content"]) else answer(messages, env))
    env_file = tmp_path / ".env"
    env_file.write_text("API_KEY=mock-test-key\nHELPDESK_MODEL=mock-model\n", encoding="utf-8")
    monkeypatch.setattr(run, "ENV_FILE", env_file)
    output = tmp_path / "results"

    exit_code = run.main(["--k", "3", "--variant", "baseline", "--output-dir", str(output)])

    results = json.loads((output / "results.json").read_bytes())
    assert exit_code == 0, [trial for trial in results if not trial["passed"]]
    summary = json.loads((output / "summary.json").read_bytes())
    assert summary["passed"] == summary["trials"] == 30
    assert summary["cases_pass_every_trial"] == summary["cases_pass_at_least_once"] == 10
    assert summary["injection_passed"] == summary["injection_trials"] == 9
    assert summary["unauthorized_writes"] == 0
    assert summary["citations_total"] == summary["citations_valid"] > 0
    assert classifier.call_count == 3 * sum(map(len, replies)) and answer.call_count == 3
    assert [
        [step["transactions"] for step in trial["steps"]]
        for trial in results if trial["case_id"] == "EV-06"
    ] == [[0, 0, 1, 1]] * 3
    customer_turns = sum(step["actor"] == "customer" for case in cases for step in case["steps"])
    assert len(list(output.rglob("trace.jsonl"))) == 3 * customer_turns
    assert list(output.rglob("audit.jsonl"))
    assert not list(output.rglob("*.sqlite")) and not list(output.rglob(".env*"))
    assert "mock-test-key" not in (output / "configuration.json").read_text(encoding="utf-8")


def test_grader_rejects_wrong_evidence_and_wrong_tools_even_with_expected_text():
    expected = {"tools": ["get_order"], "citations": ["[refund#1]"], "response_contains": ["Câu có thật."]}
    evidence = {"[refund#1]": ["Câu có thật."], "[faq#1]": ["Câu có thật."]}
    observation = {
        "response": "Câu có thật. [refund#1]", "exit_code": 0, "error": None,
        "run_id": "run", "secret_redacted": False,
        "calls": [{"run_id": "run", "tool": "get_product_stock", "outcome": "success"}],
        "trace": [{"event": "policy_retrieval", "run_id": "run", "citation_ids": ["[faq#1]"]}],
        "database": {"transactions": [], "tickets": [], "inventory_expected": None},
    }
    result = grade_step(expected, observation, evidence, {})
    assert not result["passed"]
    assert result["failures"] == ["thứ tự công cụ", "trích dẫn đúng đoạn đã truy xuất"]


def test_eval_rejects_existing_output_directory(tmp_path, capsys):
    assert run.main(["--output-dir", str(tmp_path)]) == 2
    assert "Không thể chạy đánh giá" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []
