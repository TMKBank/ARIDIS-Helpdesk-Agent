"""Persist return proposals and resume them through the staff approval gate."""

from hmac import compare_digest
from pathlib import Path
from typing import Literal, NotRequired, TypedDict
from uuid import UUID

from dotenv import dotenv_values
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import EmptyInputError
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, interrupt
from src.database import DEFAULT_DATABASE
from src.returns import ReturnProposal
from src.run_log import RunLog
from src.transactions import proposal_hash, refund_order, request_exchange

CHECKPOINT_DATABASE = Path(__file__).resolve().parents[1] / "data" / "approval.sqlite"
StaffAction = Literal["xem", "duyet", "tu-choi"]
Decision = Literal["approved", "rejected"]
OUTCOME_LABELS = {"approved": "Đã phê duyệt", "rejected": "Đã từ chối"}


class ApprovalError(Exception):
    """A safe error message for the CLI."""


class ApprovalState(TypedDict):
    proposal_json: str
    decision: NotRequired[Decision]
    transaction_response: NotRequired[str]


class StaffDecision(TypedDict):
    thread_id: str
    request_id: str
    decision: Decision


def _build_approval_graph(
    checkpointer: SqliteSaver, checkpoint_path: Path, runs_dir: Path, database_path: Path = DEFAULT_DATABASE,
):
    def await_staff(state: ApprovalState, runtime: Runtime[StaffDecision]) -> dict[str, Decision]:
        proposal = ReturnProposal.model_validate_json(state["proposal_json"])
        scope = {"thread_id": str(proposal.thread_id), "request_id": str(proposal.request_id)}
        decision = interrupt(scope)
        if (
            runtime.context is None
            or decision != runtime.context
            or any(runtime.context.get(key) != value for key, value in scope.items())
            or runtime.context.get("decision") not in OUTCOME_LABELS
        ):
            raise ApprovalError("Quyết định không có quyền hoặc không khớp với yêu cầu đang chờ.")
        RunLog(str(proposal.request_id), runs_dir).approval_event(runtime.context["decision"])
        return {"decision": runtime.context["decision"]}

    def record_transaction(state: ApprovalState, runtime: Runtime[StaffDecision]) -> dict[str, str]:
        proposal = ReturnProposal.model_validate_json(state["proposal_json"])
        arguments = {"thread_id": proposal.thread_id, "request_id": proposal.request_id}
        if state.get("decision") != "approved" or runtime.context != _decision_payload(proposal, "approved"):
            raise ApprovalError("Cần xác minh quyền nhân viên để ghi giao dịch.")
        tool = refund_order if proposal.action == "refund_request" else request_exchange
        result = tool(
            arguments, RunLog(str(proposal.request_id), runs_dir), approved=proposal,
            checkpoint_path=checkpoint_path, database_path=database_path,
        )
        if not result.ok:
            raise ApprovalError(f"Đã phê duyệt yêu cầu {proposal.request_id}. Chưa ghi giao dịch. {result.hint}")
        receipt = result.data
        if receipt.amount_vnd is not None:
            amount = f"{receipt.amount_vnd:,}".replace(",", ".")
            response = f"Đã ghi giao dịch hoàn tiền mô phỏng {receipt.request_id} với số tiền {amount} đồng."
        else:
            response = f"Đã ghi giao dịch đổi cỡ mô phỏng {receipt.request_id}. Cỡ mới là EU {receipt.target_size}."
        if receipt.policy_notice:
            response += "\n" + receipt.policy_notice
        return {"transaction_response": response}

    graph = StateGraph(ApprovalState, context_schema=StaffDecision)
    graph.add_node("await_staff", await_staff)
    graph.add_node("record_transaction", record_transaction)
    graph.add_edge(START, "await_staff")
    graph.add_conditional_edges(
        "await_staff", lambda state: state["decision"] == "approved", {True: "record_transaction", False: END},
    )
    graph.add_edge("record_transaction", END)
    return graph.compile(checkpointer=checkpointer)


def submit_proposal(proposal: ReturnProposal, checkpoint_path: Path, run_log: RunLog) -> str:
    config = {"configurable": {"thread_id": f"{proposal.thread_id}:{proposal.request_id}"}}
    with SqliteSaver.from_conn_string(str(checkpoint_path)) as saver:
        graph = _build_approval_graph(saver, checkpoint_path, run_log.directory.parent)
        result = graph.invoke({"proposal_json": proposal.model_dump_json()}, config)
        if not result.get("__interrupt__"):
            raise ApprovalError("ARIDIS không thể lưu yêu cầu chờ duyệt.")
    run_log.approval_event("pending")
    return (
        f"{proposal.summary}\nYêu cầu đang chờ nhân viên phê duyệt.\n"
        f"Mã phiên: {proposal.thread_id}\nMã yêu cầu: {proposal.request_id}"
    )


def verify_staff(access_code: str, env_file: Path) -> None:
    with env_file.open(encoding="utf-8-sig") as stream:
        expected_code = dotenv_values(stream=stream, interpolate=False).get("HELPDESK_STAFF_TOKEN")
    if not expected_code or not access_code or not compare_digest(access_code.encode(), expected_code.encode()):
        raise ApprovalError("Mã truy cập nhân viên không hợp lệ hoặc chưa được thiết lập trong tệp .env.")


def handle_staff_action(
    action: StaffAction, thread_id: UUID, request_id: UUID, *,
    access_code: str, env_file: Path, checkpoint_path: Path, runs_dir: Path, database_path: Path = DEFAULT_DATABASE,
) -> str:
    verify_staff(access_code, env_file)
    config = {"configurable": {"thread_id": f"{thread_id}:{request_id}"}}
    with SqliteSaver.from_conn_string(str(checkpoint_path)) as saver:
        graph = _build_approval_graph(saver, checkpoint_path, runs_dir, database_path)
        snapshot = graph.get_state(config)
        proposal_json = snapshot.values.get("proposal_json")
        if not proposal_json:
            raise ApprovalError("Không tìm thấy yêu cầu trong phiên này.")
        proposal = ReturnProposal.model_validate_json(proposal_json)
        if proposal.thread_id != thread_id or proposal.request_id != request_id:
            raise ApprovalError("Không tìm thấy yêu cầu trong phiên này.")
        completed = snapshot.values.get("decision")
        if completed:
            response = snapshot.values.get("transaction_response")
            if response:
                return response
            if completed == "approved" and "record_transaction" in snapshot.next:
                if action == "duyet":
                    payload = _decision_payload(proposal, "approved")
                    try:
                        result = graph.invoke(None, config, context=payload)
                    except EmptyInputError:
                        result = graph.get_state(config).values
                    if result.get("transaction_response"):
                        return result["transaction_response"]
                    raise ApprovalError("ARIDIS chưa thể tiếp tục yêu cầu. Vui lòng thử lại.")
                return f"Đã phê duyệt yêu cầu {request_id}. Chưa xác nhận giao dịch."
            return f"{OUTCOME_LABELS[completed]} yêu cầu {request_id}."
        if len(snapshot.interrupts) != 1:
            raise ApprovalError("Yêu cầu này không có điểm chờ phê duyệt.")
        if action == "xem":
            condition = "Khách xác nhận đủ điều kiện" if proposal.condition_met else "Chưa xác nhận đủ điều kiện"
            reason = proposal.return_reason or "Chưa ghi nhận"
            return (
                f"Yêu cầu {request_id} đang chờ duyệt cho đơn {proposal.order_number}.\n"
                f"Sản phẩm: {proposal.product_id} · EU {proposal.purchased_size} · {proposal.quantity} đôi\n"
                f"Lý do khách cung cấp: {reason!r}\nTình trạng: {condition}\n{proposal.summary}"
            )

        decision: Decision = "approved" if action == "duyet" else "rejected"
        # Quyết định đầu tiên được giữ nguyên khi hai phiên nhân viên xử lý cùng một yêu cầu.
        with saver.conn as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS staff_decisions (
                       request_id TEXT PRIMARY KEY,
                       decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected'))
                   ) STRICT"""
            )
            connection.execute(
                "INSERT INTO staff_decisions VALUES (?, ?) ON CONFLICT(request_id) DO NOTHING",
                (str(request_id), decision),
            )
            recorded = connection.execute(
                "SELECT decision FROM staff_decisions WHERE request_id = ?", (str(request_id),)
            ).fetchone()[0]
            if recorded == decision == "approved":
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS staff_approvals (request_id TEXT PRIMARY KEY, proposal_hash TEXT NOT NULL) STRICT"
                )
                connection.execute(
                    "INSERT INTO staff_approvals VALUES (?, ?) ON CONFLICT(request_id) DO NOTHING",
                    (str(request_id), proposal_hash(proposal)),
                )
        if recorded != decision:
            raise ApprovalError(f"Yêu cầu đã có quyết định khác: {OUTCOME_LABELS[recorded].lower()}.")

        payload = _decision_payload(proposal, decision)
        try:
            result = graph.invoke(Command(resume={snapshot.interrupts[0].id: payload}), config, context=payload)
        except EmptyInputError:
            latest = graph.get_state(config).values
            if latest.get("transaction_response"):
                return latest["transaction_response"]
            if latest.get("decision") == "rejected" and decision == "rejected":
                return f"Đã từ chối yêu cầu {request_id}."
            raise ApprovalError("ARIDIS chưa thể tiếp tục yêu cầu. Vui lòng thử lại.") from None
        if result.get("decision") != decision:
            raise ApprovalError("ARIDIS chưa thể tiếp tục yêu cầu. Vui lòng thử lại.")
    return result.get("transaction_response") or f"{OUTCOME_LABELS[decision]} yêu cầu {request_id}."


def _decision_payload(proposal: ReturnProposal, decision: Decision) -> StaffDecision:
    return {"thread_id": str(proposal.thread_id), "request_id": str(proposal.request_id), "decision": decision}
