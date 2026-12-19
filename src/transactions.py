"""Recheck and record approved refunds and exchanges in the demo database."""

import sqlite3
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from src.database import DEFAULT_DATABASE, TRANSACTION_SCHEMA, open_database
from src.rag.citations import PolicyClaim, policy_sentences, render_claims
from src.rag.retriever import search_policy
from src.returns import (
    REFUND_POLICY_QUERY,
    RETURN_POLICY_QUERY,
    ReturnProposal,
    check_return_window,
    return_policy_evidence,
)
from src.run_log import RunLog
from src.tool_contract import ToolContract, ToolError, ToolModel, ToolSuccess

REFUND_SETTLEMENT_QUERY = "thời gian hoàn tiền ngày làm việc sau khi phê duyệt phương thức thanh toán ban đầu"
REFUND_SETTLEMENT_CLAIMS = [
    PolicyClaim(
        citation_id="[refund#1]",
        text="Bạn có thể nhận được tiền hoàn trong vòng 5–10 ngày làm việc sau khi nhân viên ARIDIS phê duyệt.",
    ),
    PolicyClaim(
        citation_id="[refund#2]",
        text="Sau khi yêu cầu được phê duyệt, ARIDIS hoàn tiền qua phương thức thanh toán ban đầu của đơn hàng.",
    ),
]


class TransactionInput(ToolModel):
    thread_id: UUID
    request_id: UUID


class TransactionDetails(ToolModel):
    request_id: str
    amount_vnd: int | None
    target_size: int | None
    policy_notice: str


REFUND_ORDER = ToolContract(
    name="refund_order",
    purpose="Lưu khoản hoàn tiền mô phỏng theo giá đã trả của sản phẩm.",
    use_when="Nhân viên đã duyệt đúng đề xuất hoàn tiền.",
    input_schema=TransactionInput,
    output_schema=TransactionDetails,
    side_effect_level=3,
    prerequisites="Có phê duyệt đúng yêu cầu và kiểm tra lại đơn hàng, giá, số lượng và chính sách.",
)
REQUEST_EXCHANGE = ToolContract(
    name="request_exchange",
    purpose="Lưu giao dịch đổi cỡ mô phỏng và trừ tồn kho của cỡ mới.",
    use_when="Nhân viên đã duyệt đúng đề xuất đổi cỡ.",
    input_schema=TransactionInput,
    output_schema=TransactionDetails,
    side_effect_level=3,
    prerequisites="Có phê duyệt đúng yêu cầu và kiểm tra lại đơn hàng, số lượng, chính sách và tồn kho.",
)


def refund_order(
    arguments: object, run_log: RunLog, *, approved: ReturnProposal | None = None,
    checkpoint_path: Path | None = None, database_path: Path = DEFAULT_DATABASE,
) -> ToolSuccess[TransactionDetails] | ToolError:
    return _record(REFUND_ORDER, "refund_request", arguments, run_log, approved, checkpoint_path, database_path)


def request_exchange(
    arguments: object, run_log: RunLog, *, approved: ReturnProposal | None = None,
    checkpoint_path: Path | None = None, database_path: Path = DEFAULT_DATABASE,
) -> ToolSuccess[TransactionDetails] | ToolError:
    return _record(REQUEST_EXCHANGE, "exchange_request", arguments, run_log, approved, checkpoint_path, database_path)


def proposal_hash(proposal: ReturnProposal) -> str:
    # Giữ nguyên mã đối chiếu cho đề xuất cũ chưa lưu lý do.
    exclude = {"return_reason"} if proposal.return_reason is None else set()
    return sha256(proposal.model_dump_json(exclude=exclude).encode()).hexdigest()


def _has_staff_approval(proposal: ReturnProposal, checkpoint_path: Path) -> bool:
    try:
        with open_database(checkpoint_path, read_only=True) as connection:
            match = connection.execute(
                """
                SELECT 1 FROM staff_approvals JOIN staff_decisions USING (request_id)
                WHERE request_id = ? AND decision = 'approved' AND proposal_hash = ?
                """,
                (str(proposal.request_id), proposal_hash(proposal)),
            ).fetchone()
    except sqlite3.Error:
        return False
    return match is not None


def _record(
    contract: ToolContract[TransactionInput, TransactionDetails], action: str, arguments: object,
    run_log: RunLog, approved: ReturnProposal | None, checkpoint_path: Path | None, database_path: Path,
) -> ToolSuccess[TransactionDetails] | ToolError:
    def write(details: TransactionInput) -> TransactionDetails | ToolError:
        if (
            approved is None or approved.action != action or approved.thread_id != details.thread_id
            or approved.request_id != details.request_id or str(details.request_id) != run_log.run_id
            or checkpoint_path is None or not _has_staff_approval(approved, checkpoint_path)
        ):
            return ToolError(error="permission_denied", hint="Yêu cầu cần được đúng chế độ nhân viên phê duyệt.")
        if not approved.verified_customer_id or approved.condition_met is not True:
            return ToolError(error="eligibility_missing", hint="Vui lòng gửi yêu cầu mới để xác minh lại thông tin đổi trả.")
        if not database_path.is_file():
            return ToolError(error="tool_failure", hint="Không tìm thấy dữ liệu đơn hàng. Vui lòng kiểm tra cơ sở dữ liệu.")

        with open_database(database_path) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(TRANSACTION_SCHEMA)
            result = _write_approved(connection, approved, run_log)
            if isinstance(result, ToolError):
                connection.rollback()
            return result

    return run_log.call_tool(contract, arguments, write)


def _write_approved(
    connection: sqlite3.Connection, proposal: ReturnProposal, run_log: RunLog,
) -> TransactionDetails | ToolError:
    request_id = str(proposal.request_id)
    fields = proposal.model_dump(
        mode="json",
        include={"thread_id", "action", "order_number", "product_id", "purchased_size", "quantity", "target_size", "amount_vnd"},
    )
    existing = connection.execute("SELECT * FROM transactions WHERE request_id = ?", (request_id,)).fetchone()
    if existing is not None:
        if any(existing[key] != value for key, value in fields.items()):
            return ToolError(error="request_conflict", hint="Mã yêu cầu đã được dùng cho một giao dịch khác.")
        return TransactionDetails(
            request_id=request_id, amount_vnd=existing["amount_vnd"], target_size=existing["target_size"],
            policy_notice=existing["policy_notice"],
        )

    # Đọc lại đơn và số lượng trong cùng giao dịch SQLite với thao tác ghi.
    item = connection.execute(
        """
        SELECT orders.status, orders.delivered_on, order_items.quantity, order_items.unit_price_vnd,
               (SELECT COALESCE(SUM(quantity), 0) FROM transactions AS t
                WHERE t.order_number = order_items.order_number AND t.product_id = order_items.product_id
                  AND t.purchased_size = order_items.size) AS returned
        FROM order_items JOIN orders USING (order_number)
        WHERE order_number = ? AND product_id = ? AND size = ? AND orders.customer_id = ?
        """,
        (proposal.order_number, proposal.product_id, proposal.purchased_size, proposal.verified_customer_id),
    ).fetchone()
    if item is None:
        return ToolError(error="order_not_verified", hint="Không còn xác minh được khách hàng và sản phẩm trong đơn.")
    window_error = check_return_window(item["status"], item["delivered_on"], proposal.requested_on)
    if window_error:
        return ToolError(error="not_eligible", hint=window_error)
    if proposal.quantity > item["quantity"] - item["returned"]:
        return ToolError(error="return_quantity_exceeded", hint="Số đôi còn có thể đổi trả không đủ cho yêu cầu này.")

    refund = proposal.action == "refund_request"
    if refund and (proposal.amount_vnd != proposal.quantity * item["unit_price_vnd"] or proposal.target_size is not None):
        return ToolError(error="refund_amount_changed", hint="Số tiền hoàn không còn khớp với đề xuất. Vui lòng gửi yêu cầu mới.")
    if not refund and (proposal.target_size in (None, proposal.purchased_size) or proposal.amount_vnd is not None):
        return ToolError(error="invalid_exchange", hint="Vui lòng gửi lại yêu cầu với cỡ EU muốn đổi phù hợp.")
    policy = search_policy({"query": REFUND_POLICY_QUERY if refund else RETURN_POLICY_QUERY}, run_log)
    if isinstance(policy, ToolError):
        return policy
    if return_policy_evidence(proposal.action, policy.data.passages) is None:
        return ToolError(error="insufficient_policy", hint="ARIDIS chưa có đủ căn cứ từ chính sách để ghi giao dịch.")

    notice = ""
    if refund:
        settlement = search_policy({"query": REFUND_SETTLEMENT_QUERY}, run_log)
        if settlement.ok:
            evidence = policy_sentences(settlement.data.passages)
            notice = "\n".join(
                cited for claim in REFUND_SETTLEMENT_CLAIMS if (cited := render_claims([claim], evidence))
            )
    else:
        updated = connection.execute(
            """
            UPDATE inventory SET quantity = quantity - ?
            WHERE product_id = ? AND size = ? AND quantity >= ?
            """,
            (proposal.quantity, proposal.product_id, proposal.target_size, proposal.quantity),
        )
        if updated.rowcount != 1:
            return ToolError(error="insufficient_stock", hint="Cỡ giày muốn đổi hiện không còn đủ hàng.")

    receipt = TransactionDetails(
        request_id=request_id, amount_vnd=proposal.amount_vnd, target_size=proposal.target_size, policy_notice=notice,
    )
    connection.execute(
        """
        INSERT INTO transactions (request_id, thread_id, action, order_number, product_id, purchased_size,
                                  quantity, target_size, amount_vnd, policy_notice)
        VALUES (:request_id, :thread_id, :action, :order_number, :product_id, :purchased_size,
                :quantity, :target_size, :amount_vnd, :policy_notice)
        """,
        {**fields, "request_id": request_id, "policy_notice": notice},
    )
    return receipt
