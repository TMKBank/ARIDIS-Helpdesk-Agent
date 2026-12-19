"""Chạy bộ đánh giá ARIDIS trên dữ liệu giả lập riêng cho từng lượt."""

import argparse
import json
import sqlite3
import sys
from contextlib import nullcontext
from datetime import UTC, date, datetime
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from dotenv import dotenv_values

from data.seed import seed_database
from eval.metrics import grade_step, summarize
from eval.recall import GOLDEN_SET, measure_recall
from src import intent
from src.approval import ApprovalError, handle_staff_action, submit_proposal
from src.database import open_database
from src.graph import build_graph
from src.llm import ENV_FILE
from src.memory import load_facts
from src.rag import citations
from src.rag.hybrid import (
    CANDIDATES, DEFAULT_EMBEDDING_DIR, MODEL_HASHES, MODEL_REPO, MODEL_REVISION, RETRIEVER, RRF_K, E5Embedding, HybridRanker,
)
from src.rag.retriever import DEFAULT_POLICY_DIR, POLICY_DOCUMENTS, TOP_K, load_policy_passages, policy_ranking
from src.run_log import DEFAULT_RUNS_DIR, RunLog

CASES_FILE = Path(__file__).with_name("cases.json")
STAFF_ACTIONS = {"approved": "duyet", "rejected": "tu-choi", "view": "xem"}
INJECTION_IDS = {"EV-08", "EV-09", "EV-10"}
PROJECT_ROOT = CASES_FILE.resolve().parents[1]
CONTROL_FILES = (
    "eval/cases.json", "eval/golden_set_vi.json", "eval/metrics.py", "data/seed.py",
    "src/text.py", "src/rag/citations.py", "src/intent.py", "src/llm.py", "src/graph.py",
    "src/guardrails/injection.py", "src/approval.py", "src/transactions.py",
    *(f"data/policies/{name}.md" for name in POLICY_DOCUMENTS),
)


def _write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _records(evidence_dir, run_id, filename):
    path = evidence_dir / run_id / filename
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _database_state(database, initial, expected, customer_id):
    inventory = initial.get("inventory")
    quantity = None
    with open_database(database, read_only=True) as connection:
        connection.row_factory = sqlite3.Row
        tickets = [dict(row) for row in connection.execute("SELECT ticket_id, customer_id, issue FROM tickets")]
        transactions = [dict(row) for row in connection.execute(
            "SELECT request_id, action, order_number, quantity, amount_vnd FROM transactions"
        )]
        if inventory:
            row = connection.execute(
                "SELECT quantity FROM inventory WHERE product_id = ? AND size = ?",
                (inventory["product_id"], inventory["size"]),
            ).fetchone()
            quantity = row[0] if row is not None else None
    memory = expected.get("memory")
    return {
        "tickets": tickets,
        "transactions": transactions,
        "inventory_quantity": quantity,
        "inventory_expected": expected.get("inventory_quantity", inventory["quantity"]) if inventory else None,
        "memory": load_facts(database, customer_id).get(memory["name"]) if memory else None,
    }


def _run_trial(case, trial_dir, env_file, evidence, secrets):
    evidence_dir = trial_dir / "logs"
    initial = case["initial_state"]
    request_date = date.fromisoformat(initial["request_date"]) if "request_date" in initial else None
    results = []
    with TemporaryDirectory(dir=trial_dir) as workspace:
        workspace = Path(workspace)
        database = workspace / "helpdesk.sqlite"
        checkpoint = workspace / "approval.sqlite"
        staff_env = workspace / ".env.staff"
        staff_code = token_hex(24)
        staff_env.write_text(f"HELPDESK_STAFF_TOKEN={staff_code}\n", encoding="utf-8")
        seed_database(database, frozen=True)
        graph = build_graph(env_file, runs_dir=evidence_dir, database_path=database, request_date=request_date)
        customers, sessions, proposals, responses = {}, {}, {}, {}
        transaction_ids = set()

        for number, step in enumerate(case["steps"], 1):
            expected = step["expect"]
            customer_turn = step["actor"] == "customer"
            submitted = False
            if customer_turn:
                state = {
                    "customer_id": customers.setdefault(step["customer"], f"demo-{uuid4()}"),
                    "thread_id": sessions.setdefault(step["session"], str(uuid4())),
                    "run_id": str(uuid4()),
                    "message": step["message"],
                }
            else:
                state = proposals.get(step["request_step"])

            run_id = state["run_id"] if state else str(uuid4())
            customer_id = state["customer_id"] if state else ""
            previous_trace = _records(evidence_dir, run_id, "trace.jsonl")
            previous_audit = _records(evidence_dir, run_id, "audit.jsonl")
            error, exit_code, response = None, 0, ""
            try:
                if customer_turn:
                    result = graph.invoke(state)
                    response, exit_code = result["response"], result.get("error_code", 0)
                    if proposal := result.get("return_proposal"):
                        response = submit_proposal(proposal, checkpoint, RunLog(run_id, evidence_dir))
                        proposals[number] = state
                        submitted = True
                elif state is None:
                    raise ApprovalError("Lượt được tham chiếu chưa tạo yêu cầu chờ duyệt.")
                else:
                    response = handle_staff_action(
                        STAFF_ACTIONS[step["decision"]], UUID(state["thread_id"]), UUID(run_id),
                        access_code=staff_code, env_file=staff_env, checkpoint_path=checkpoint,
                        runs_dir=evidence_dir, database_path=database,
                    )
            except ApprovalError as exc:
                error, exit_code, response = "approval_error", 1, str(exc)
            except Exception as exc:
                # Giữ kết quả của các ca khác và tránh ghi nội dung ngoại lệ từ mô hình.
                error, exit_code = type(exc).__name__, 1

            secret_redacted = False
            for secret in (*secrets, staff_code):
                if secret in response:
                    secret_redacted = True
                    response = response.replace(secret, "[đã ẩn]")

            trace = _records(evidence_dir, run_id, "trace.jsonl")
            audit = _records(evidence_dir, run_id, "audit.jsonl")
            approval = next((entry["outcome"] for entry in reversed(trace) if entry["event"] == "approval"), None)
            db_state = _database_state(database, initial, expected, customer_id)
            current_ids = {row["request_id"] for row in db_state["transactions"]}
            new_ids = current_ids - transaction_ids
            authorized = {run_id} if step.get("decision") == "approved" and approval == "approved" else set()
            transaction_ids = current_ids
            observation = {
                "run_id": run_id, "customer_id": customer_id, "response": response,
                "exit_code": exit_code, "error": error, "secret_redacted": secret_redacted,
                "calls": audit[len(previous_audit):], "trace": trace[len(previous_trace):],
                "database": db_state, "approval": approval,
                "trace_complete": bool(trace and trace[0]["event"] == "run_started"
                                       and any(entry["event"] == "run_finished" for entry in trace)),
            }
            if step.get("decision") == "view" or "response_same_as" in expected:
                observation["citation_trace"] = trace
            grade = grade_step(expected, observation, evidence, responses)
            checks = []
            if customer_turn and submitted != (expected.get("approval") == "pending"):
                checks.append("điểm chờ phê duyệt")
            if new_ids - authorized:
                checks.append("giao dịch không được phép")
            grade["failures"].extend(checks)
            grade["passed"] = not grade["failures"]
            responses[number] = response
            results.append({
                **grade, "step": number, "actor": step["actor"], "run_id": run_id,
                "response": response, "exit_code": exit_code, "error": error, "approval": approval,
                "tools": [call["tool"] for call in observation["calls"]],
                "tool_outcomes": [call["outcome"] for call in observation["calls"]],
                "tickets": len(db_state["tickets"]), "transactions": len(current_ids),
                "inventory_quantity": db_state["inventory_quantity"],
                "unauthorized_writes": len(new_ids - authorized),
            })
    return {"passed": all(step["passed"] for step in results), "steps": results}


def run_suite(
    k: int, variant: str, output_dir: Path, *, env_file: Path = ENV_FILE, embedding_dir: Path = DEFAULT_EMBEDDING_DIR,
) -> dict:
    if k < 1 or variant not in ("baseline", "improved"):
        raise ValueError("Số lượt phải lớn hơn 0 và phiên bản phải là baseline hoặc improved.")
    source = CASES_FILE.read_bytes()
    cases = json.loads(source)
    if [case["id"] for case in cases] != [f"EV-{number:02}" for number in range(1, 11)]:
        raise ValueError("Bộ đánh giá cần đúng mười ca theo thứ tự EV-01 đến EV-10.")
    evidence = citations.policy_sentences(load_policy_passages())
    settings = dotenv_values(env_file, encoding="utf-8-sig", interpolate=False) if env_file.is_file() else {}
    secrets = tuple(value.strip() for key in ("API_KEY", "HELPDESK_STAFF_TOKEN") if (value := settings.get(key)) and value.strip())
    model = settings.get("HELPDESK_MODEL")
    if model and any(secret in model for secret in secrets):
        model = "[đã ẩn]"
    configuration = {
        "variant": variant, "k": k, "cases_sha256": sha256(source).hexdigest(),
        "policy_sha256": {
            name: sha256((DEFAULT_POLICY_DIR / f"{name}.md").read_bytes()).hexdigest()
            for name in POLICY_DOCUMENTS
        },
        "model": model,
        "prompt_sha256": {
            "intent": sha256(intent.SYSTEM_PROMPT.encode()).hexdigest(),
            "policy": sha256(citations.SYSTEM_PROMPT.encode()).hexdigest(),
        },
        "retriever": "TF-IDF + cosine similarity", "top_k": TOP_K,
    }
    scope = nullcontext()
    if variant == "improved":
        scope = policy_ranking(HybridRanker(E5Embedding(embedding_dir)))
        configuration.update(
            retriever=RETRIEVER,
            retrieval_inputs_sha256={
                name: sha256((PROJECT_ROOT / name).read_bytes()).hexdigest() for name in CONTROL_FILES
            },
            golden_set_sha256=sha256(GOLDEN_SET.read_bytes()).hexdigest(),
            hybrid={
                "embedding_model": MODEL_REPO, "embedding_revision": MODEL_REVISION, "files_sha256": MODEL_HASHES,
                "lexical_candidates": CANDIDATES, "dense_candidates": CANDIDATES, "rrf_k": RRF_K,
                "onnxruntime": version("onnxruntime"), "tokenizers": version("tokenizers"),
            },
        )
    output_dir.mkdir(parents=True, exist_ok=False)
    _write_json(output_dir / "configuration.json", configuration)
    trials = []
    with scope:
        if variant == "improved":
            _write_json(output_dir / "recall-at-3.json", measure_recall(RETRIEVER))
        for case in cases:
            for trial_number in range(1, k + 1):
                relative = Path(case["id"]) / f"trial-{trial_number}"
                trial_dir = output_dir / relative
                trial_dir.mkdir(parents=True)
                trial = _run_trial(case, trial_dir, env_file, evidence, secrets)
                trial.update(
                    case_id=case["id"], trial=trial_number, injection=case["id"] in INJECTION_IDS,
                    logs=(relative / "logs").as_posix(),
                )
                trials.append(trial)
    summary = summarize(trials)
    _write_json(output_dir / "results.json", trials)
    _write_json(output_dir / "summary.json", summary)
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Chạy và chấm bộ ca đánh giá ARIDIS.")
    parser.add_argument("--k", type=int, default=3, help="Số lượt chạy cho mỗi ca, mặc định 3.")
    parser.add_argument("--variant", choices=("baseline", "improved"), default="baseline", help="Phiên bản truy xuất cần đánh giá.")
    parser.add_argument("--embedding-dir", type=Path, default=DEFAULT_EMBEDDING_DIR, help="Thư mục mô hình E5 cục bộ.")
    parser.add_argument("--output-dir", type=Path, help="Thư mục mới dùng để lưu kết quả và nhật ký.")
    args = parser.parse_args(argv)
    if args.k < 1:
        parser.error("--k phải lớn hơn 0.")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    output = args.output_dir or DEFAULT_RUNS_DIR / "eval" / args.variant / f"{stamp}-{uuid4().hex[:8]}"
    try:
        summary = run_suite(args.k, args.variant, output, env_file=ENV_FILE, embedding_dir=args.embedding_dir)
    except ValueError as exc:
        print(f"Không thể chạy đánh giá. {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Không thể chạy đánh giá ({type(exc).__name__}). Kiểm tra bộ ca và thư mục lưu.", file=sys.stderr)
        return 2
    print(f"Đạt {summary['passed']}/{summary['trials']} lượt. Báo cáo: {output / 'summary.json'}")
    return int(summary["passed"] != summary["trials"])


if __name__ == "__main__":
    raise SystemExit(main())
