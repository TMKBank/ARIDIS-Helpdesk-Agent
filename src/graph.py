"""Route a helpdesk request to a verified, bounded tool call or a reply."""

import re
import sqlite3
from datetime import date
from pathlib import Path
from typing import Literal, NotRequired, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from src import returns
from src.database import DEFAULT_DATABASE
from src.guardrails.injection import REFUSALS, injection_reason
from src.intent import IntentExtraction, extract_intent
from src.llm import ENV_FILE, LLMError
from src.memory import CustomerFact, load_facts, save_facts
from src.mcp_client import get_order
from src.order_tool import OrderDetails, OrderItem
from src.rag.citations import INSUFFICIENT_EVIDENCE, answer_policy, review_policy
from src.rag.retriever import PolicyPassage, search_policy
from src.returns import (
    AMBIGUOUS_ACTION,
    INSUFFICIENT_RETURN_POLICY,
    REFUND_POLICY_QUERY,
    RETURN_NEGATION,
    RETURN_POLICY_QUERY,
    WARRANTY_POLICY_QUERY,
    ReturnProposal,
    check_return_item,
    check_return_policy,
    report_defect,
)
from src.run_log import DEFAULT_RUNS_DIR, RunLog
from src.stock_tool import get_product_stock
from src.text import fold_vietnamese
from src.ticket_tool import create_ticket
from src.tool_contract import ToolError

MAX_STEPS = 6
HANDOFF_HINT = " Để nhờ nhân viên xem xét, nhập /ticket kèm mô tả vấn đề."
HANDOFF = INSUFFICIENT_EVIDENCE + HANDOFF_HINT
ORDER_STATUS_LABELS = {
    "processing": "đang được xử lý",
    "shipped": "đã được gửi đi",
    "delivered": "đã giao",
    "cancelled": "đã bị hủy",
}
ToolName = Literal["get_order", "get_product_stock", "create_ticket", "search_policy"]
ToolCall = tuple[ToolName, dict[str, str | int]]
# shortcut: Chỉ nhận mẫu yêu cầu rõ ràng, bổ sung cách diễn đạt mới cùng kiểm thử.
TICKET_REQUEST = re.compile(
    r"(?:please |(?:could|can|would) you )?(?:create|open) (?:a )?(?:support )?ticket"
    r"|(?:vui long |hay )?(?:tao|mo) (?:giup (?:minh|toi) )?"
    r"(?:mot )?(?:ticket|phieu ho tro)(?: giup (?:minh|toi))?(?: nhe)?"
)
TICKET_ISSUE_SEPARATOR = re.compile(
    r"\s*:\s*|\s+(?:for|about|vì|vi\u0300?|về|ve\u0302?\u0300?)\s+", re.IGNORECASE
)
TICKET_NEGATION = re.compile(
    r"\b(?:dung|khong|chua|khoi)\s+(?:\w+\s+){0,3}(?:tao|mo)"
    r"(?:\s+(?:mot\s+)?(?:ticket|phieu|nua)\b|(?=[.,!?\s]*$))"
    r"|\b(?:khong can nua|thoi khoi|doi y roi)\b"
)
TICKET_QUESTION = re.compile(r"[?？]|\b(?:khong|chua|bao nhieu|the nao)(?:\s+(?:a|vay))?[.!\s]*$")
PHONE_IN_MESSAGE = re.compile(r"(?<![\w+])\+?\(?[0-9](?:[ ().-]*[0-9]){7,14}(?!\w|[ ().-]*[0-9])")
PHONE_LABEL = re.compile(
    r"^(?:so dien thoai|sdt)\b"
    r"(?: cua (?:toi|minh)|(?: (?:toi|minh))? (?:da )?dung (?:luc|khi) dat(?: hang)?)?"
    r"\s*(?:la\s+|:\s*)?"
)
ORDER_IN_MESSAGE = re.compile(r"(?<!\w)ORD-[0-9]{4,}(?!\w)", re.IGNORECASE)
SKU_IN_MESSAGE = re.compile(r"(?<!\w)SKU-[0-9]{3,}(?!\w)", re.IGNORECASE)
ORDER_FOLLOWUP = re.compile(
    r"(?:con |kiem tra (?:giup (?:toi|minh) )?)?don(?: hang)? (?:truoc(?: do)?|vua roi|gan nhat|do|nay)"
    r"(?: cua (?:toi|minh))?(?: (?:thi sao|sao roi|den dau roi))?[?.!]*"
)
STOCK_FOLLOWUP = re.compile(
    r"\b(?:last|same|previous|usual|that|those)\s+(?:pair|shoes|product|model|size)\b"
    r"|^(?:(?:what|how) about\s+)?(?:EU\s+)?size\s+(?P<size>[1-9][0-9]{0,2})[?.!]*$",
    re.IGNORECASE,
)
VI_STOCK_FOLLOWUP = re.compile(
    r"(?:mau (?:do|nay|luc nay|vua roi) )?(?:con )?(?:co|size) (?:eu )?(?P<size>[1-9][0-9]{0,2})"
    r"(?: eu)?(?: (?:khong|thi sao|con hang khong))?[?.!]*"
    r"|(?:con )?mau (?:do|nay|luc nay|vua roi)(?: (?:con hang khong|thi sao))?[?.!]*"
)


class HelpdeskState(TypedDict):
    customer_id: str
    thread_id: str
    run_id: str
    message: str
    extracted_intent: NotRequired[IntentExtraction]
    steps: NotRequired[int]
    tool_call: NotRequired[ToolCall]
    last_tool_call: NotRequired[ToolCall]
    return_order: NotRequired[OrderDetails]
    return_item: NotRequired[OrderItem]
    return_evidence: NotRequired[str]
    return_requested_on: NotRequired[date]
    return_proposal: NotRequired[ReturnProposal]
    draft: NotRequired[str | None]
    passages: NotRequired[list[PolicyPassage]]
    response: NotRequired[str]
    error_code: NotRequired[int]


def build_graph(
    env_file: Path = ENV_FILE, *, runs_dir: Path = DEFAULT_RUNS_DIR, database_path: Path = DEFAULT_DATABASE,
    request_date: date | None = None,
):
    def read_memory(state: HelpdeskState, run_log: RunLog) -> dict[str, CustomerFact]:
        try:
            return load_facts(database_path, state["customer_id"])
        except sqlite3.Error:
            run_log.memory_event("unavailable", 0)
            return {}

    def remember(state: HelpdeskState, run_log: RunLog, values: dict[str, str], source: str) -> None:
        try:
            save_facts(database_path, state["customer_id"], values, source=source, run_id=state["run_id"])
        except sqlite3.Error:
            run_log.memory_event("unavailable", 0)
        else:
            run_log.memory_event("saved", len(values))

    def classify_message(state: HelpdeskState) -> dict[str, object]:
        run_log = RunLog(state["run_id"], runs_dir)
        run_log.started()
        reason = injection_reason(state["message"])
        run_log.injection_decision("customer_message", reason)
        if reason is not None:
            run_log.finished("blocked", steps=0)
            return {"response": REFUSALS[reason], "steps": 0}
        try:
            intent = extract_intent(state["message"], env_file, run_log=run_log)
        except LLMError as error:
            run_log.finished("provider_error")
            return {"response": str(error), "error_code": error.exit_code}
        except ValidationError:
            run_log.finished("invalid_schema")
            return {
                "response": (
                    "ARIDIS chưa xác thực được thông tin yêu cầu sau ba lần thử. "
                    "Bạn vui lòng diễn đạt lại yêu cầu."
                ),
                "error_code": 1,
            }
        except KeyboardInterrupt:
            run_log.finished("cancelled")
            raise
        except Exception:
            run_log.finished("unexpected_error")
            raise

        return {"extracted_intent": intent}

    def route_message(state: HelpdeskState) -> dict[str, object]:
        run_log = RunLog(state["run_id"], runs_dir)
        steps = state.get("steps", 0)
        if steps >= MAX_STEPS:
            run_log.finished("step_limit", steps=steps)
            return {"response": "ARIDIS đã dừng vì đạt giới hạn sáu bước. Vui lòng gửi yêu cầu mới.", "error_code": 1}
        steps += 1
        message = state["message"].strip()
        ticket_issue = _ticket_issue(message)
        intent = state["extracted_intent"]
        if ticket_issue:
            return {"steps": steps, "tool_call": ("create_ticket", {"issue": ticket_issue})}

        folded = fold_vietnamese(message)
        phone_only = PHONE_IN_MESSAGE.fullmatch(PHONE_LABEL.sub("", folded, count=1).strip().removesuffix("."))
        stock_followup = VI_STOCK_FOLLOWUP.fullmatch(folded)
        if stock_followup is None:
            stock_followup = STOCK_FOLLOWUP.search(message)
        followup_size = stock_followup["size"] if stock_followup else None
        route = intent.intent
        if route == "unknown":
            if phone_only or ORDER_FOLLOWUP.fullmatch(folded):
                route = "order_lookup"
            elif stock_followup:
                route = "stock_lookup"
        match route:
            case "order_lookup":
                order_number = intent.order_number
                mentioned_orders = {match[0].upper() for match in ORDER_IN_MESSAGE.finditer(message)}
                phone = _normalize_phone(phone_only[0]) if phone_only else intent.phone_number
                if not phone or not any(
                    _normalize_phone(match[0]) == phone for match in PHONE_IN_MESSAGE.finditer(message)
                ):
                    phone = None
                response = "Vui lòng cung cấp mã đơn hàng và số điện thoại đã dùng khi đặt hàng."
                if order_number is not None and order_number in mentioned_orders:
                    if phone is None:
                        remember(state, run_log, {"order_number": order_number}, "customer_message")
                        response = "Vui lòng cung cấp số điện thoại đã dùng khi đặt hàng."
                elif not mentioned_orders:
                    saved_order = read_memory(state, run_log).get("order_number")
                    order_number = saved_order.value if saved_order else None
                    if saved_order and phone:
                        run_log.memory_event("reused", 1)
                    elif saved_order:
                        response = "Vui lòng cung cấp số điện thoại đã dùng khi đặt hàng."
                else:
                    order_number = None
                if order_number and phone:
                    return {
                        "steps": steps,
                        "tool_call": ("get_order", {"order_number": order_number, "phone_number": phone}),
                    }
            case "stock_lookup":
                product = {
                    name: value
                    for name, value in (("product_id", intent.product_id), ("product_name", intent.product_name))
                    if value is not None
                }
                size = int(followup_size) if followup_size else intent.size
                if not product and stock_followup:
                    facts = read_memory(state, run_log)
                    if "product_id" in facts and (size is not None or "size" in facts):
                        product = {"product_id": facts["product_id"].value}
                        run_log.memory_event("reused", 1 if size is not None else 2)
                        size = size if size is not None else int(facts["size"].value)
                if product and size is not None:
                    return {"steps": steps, "tool_call": ("get_product_stock", {**product, "size": size})}
                response = "Vui lòng cung cấp tên hoặc mã SKU của sản phẩm, cùng với cỡ giày."
            case "create_ticket":
                response = "Để tạo phiếu hỗ trợ, nhập /ticket rồi mô tả vấn đề bạn gặp phải."
            case "policy_question":
                return {"steps": steps, "tool_call": ("search_policy", {"query": message})}
            case "refund_request" | "exchange_request":
                if RETURN_NEGATION.search(folded):
                    response = "Bạn có thể gửi yêu cầu mới nếu muốn đổi cỡ hoặc hoàn tiền."
                elif AMBIGUOUS_ACTION.search(folded):
                    response = "Bạn muốn đổi cỡ hay yêu cầu hoàn tiền? Vui lòng chọn một phương án."
                else:
                    arguments, response = _return_arguments(intent, message)
                    if arguments is not None:
                        return {
                            "steps": steps,
                            "return_requested_on": request_date or returns.today_in_vietnam(),
                            "tool_call": ("get_order", arguments),
                        }
            case _:
                response = (
                    "Mình có thể tra đơn hàng, kiểm tra tồn kho, giải đáp chính sách hoặc tạo phiếu hỗ trợ. "
                    "Bạn cần hỗ trợ gì?"
                )

        run_log.finished("success", steps=steps)
        return {"steps": steps, "response": response}

    def run_tool(state: HelpdeskState) -> dict[str, object]:
        run_log = RunLog(state["run_id"], runs_dir)
        steps = state["steps"]
        call = state["tool_call"]
        if steps >= MAX_STEPS:
            run_log.finished("step_limit", steps=steps)
            return {"response": "ARIDIS đã dừng vì đạt giới hạn sáu bước. Vui lòng gửi yêu cầu mới.", "error_code": 1}
        if call == state.get("last_tool_call"):
            run_log.finished("tool_loop", steps=steps)
            return {"response": "ARIDIS đã dừng vì thao tác bị lặp. Vui lòng gửi yêu cầu mới.", "error_code": 1}

        steps += 1
        name, arguments = call
        intent = state["extracted_intent"]
        update: dict[str, object] = {"steps": steps, "last_tool_call": call}
        try:
            match name:
                case "get_order":
                    order = get_order(arguments, run_log, database_path=database_path)
                    result = order
                    if not order.ok and intent.intent == "order_lookup" and intent.order_number == arguments["order_number"]:
                        remember(state, run_log, {"order_number": intent.order_number}, "customer_message")
                    if order.ok:
                        if intent.intent in ("refund_request", "exchange_request"):
                            item, response = check_return_item(order.data, intent)
                            if item is not None:
                                query = RETURN_POLICY_QUERY
                                if report_defect(intent):
                                    query = WARRANTY_POLICY_QUERY
                                elif intent.intent == "refund_request":
                                    query = REFUND_POLICY_QUERY
                                return {
                                    **update, "return_order": order.data, "return_item": item,
                                    "tool_call": ("search_policy", {"query": query}),
                                }
                        else:
                            remember(state, run_log, {"order_number": order.data.order_number}, name)
                            response = f"Đơn hàng {order.data.order_number} {ORDER_STATUS_LABELS[order.data.status]}."
                case "get_product_stock":
                    stock = get_product_stock(arguments, run_log, database_path=database_path)
                    result = stock
                    if stock.ok:
                        if "return_evidence" in state:
                            item = state["return_item"]
                            if stock.data.product_id != item.product_id or stock.data.size != intent.size:
                                response = "ARIDIS chưa xác minh được tồn kho của đúng mẫu và cỡ giày muốn đổi."
                            elif intent.quantity is not None and stock.data.quantity >= intent.quantity:
                                response = (
                                    f"Có thể đề xuất đổi {intent.quantity} đôi {item.product_name} "
                                    f"từ cỡ {item.size} sang cỡ {stock.data.size}. "
                                    "Yêu cầu cần được nhân viên phê duyệt.\n" + state["return_evidence"]
                                )
                                update["return_proposal"] = _return_proposal(
                                    state, "exchange_request", response, intent.quantity, target_size=stock.data.size,
                                )
                            else:
                                response = (
                                    f"Cỡ {stock.data.size} hiện còn {stock.data.quantity} đôi, chưa đủ số lượng muốn đổi. "
                                    "Bạn có muốn yêu cầu hoàn tiền để nhân viên xem xét không?"
                                )
                                response += "\n" + state["return_evidence"]
                        else:
                            remember(state, run_log, {"product_id": stock.data.product_id, "size": str(stock.data.size)}, name)
                            response = f"{stock.data.product_name} cỡ {stock.data.size} còn {stock.data.quantity} đôi."
                case "create_ticket":
                    issue = _ticket_issue(state["message"].strip())
                    ticket = create_ticket(
                        arguments,
                        run_log,
                        customer_id=state["customer_id"],
                        request_id=UUID(state["run_id"]),
                        customer_requested=issue is not None and arguments == {"issue": issue},
                        database_path=database_path,
                    )
                    result = ticket
                    if ticket.ok:
                        run_log.handoff_event("created")
                        response = f"Đã tạo phiếu hỗ trợ {ticket.data.ticket_id}."
                case "search_policy":
                    policy = search_policy(arguments, run_log)
                    result = policy
                    if policy.ok and "return_order" in state:
                        response, cited = check_return_policy(
                            state["return_order"], intent, policy.data.passages, requested_on=state["return_requested_on"],
                        )
                        if response == INSUFFICIENT_RETURN_POLICY:
                            run_log.handoff_event("offered")
                            run_log.finished("unavailable", steps=steps)
                            return {**update, "response": response + HANDOFF_HINT}
                        if response is None:
                            item = state["return_item"]
                            if intent.intent == "exchange_request" and intent.size is not None:
                                return {
                                    **update, "return_evidence": cited,
                                    "tool_call": ("get_product_stock", {"product_id": item.product_id, "size": intent.size}),
                                }
                            assert intent.quantity is not None
                            amount = item.unit_price_vnd * intent.quantity
                            formatted_amount = f"{amount:,}".replace(",", ".")
                            response = (
                                f"Có thể đề xuất hoàn {formatted_amount} đồng cho {intent.quantity} đôi {item.product_name}. "
                                "Nhân viên cần kiểm tra số tiền, phí vận chuyển và phê duyệt yêu cầu.\n" + cited
                            )
                            update["return_proposal"] = _return_proposal(
                                state, "refund_request", response, intent.quantity, amount_vnd=amount,
                            )
                    elif policy.ok:
                        response = answer_policy(state["message"], policy.data.passages, env_file)
                        return {**update, "draft": response, "passages": policy.data.passages}
        except LLMError as error:
            run_log.handoff_event("offered")
            run_log.finished("provider_error", steps=steps)
            return {**update, "response": str(error) + HANDOFF_HINT, "error_code": error.exit_code}
        except ValidationError:
            run_log.review_event("invalid_schema")
            run_log.finished("invalid_schema", steps=steps)
            return {**update, "response": HANDOFF, "error_code": 1}
        except OSError:
            run_log.finished("tool_error", steps=steps)
            return {
                "steps": steps,
                "response": "ARIDIS không thể ghi nhật ký thao tác. Vui lòng thử lại sau hoặc liên hệ bộ phận hỗ trợ.",
                "error_code": 1,
            }

        if isinstance(result, ToolError):
            response = f"ARIDIS chưa thể hoàn tất yêu cầu. {result.hint}"
            if name == "search_policy":
                run_log.handoff_event("offered")
                response += HANDOFF_HINT
            run_log.finished("tool_error", steps=steps)
            return {**update, "response": response, "error_code": 1}
        run_log.finished("success", steps=steps)
        return {**update, "response": response}

    def reviewer(state: HelpdeskState) -> dict[str, object]:
        log = RunLog(state["run_id"], runs_dir)
        steps = state["steps"]
        draft = state["draft"]
        if steps >= MAX_STEPS:
            log.review_event("step_limit")
            log.finished("step_limit", steps=steps)
            return {"response": HANDOFF, "error_code": 1}
        steps += 1
        try:
            accepted = draft and review_policy(state["message"], draft, state["passages"], env_file)
        except LLMError as error:
            log.review_event("provider_error")
            log.finished("provider_error", steps=steps)
            return {"response": HANDOFF, "steps": steps, "error_code": error.exit_code}
        log.review_event("accepted" if accepted else "rejected" if draft else "no_evidence")
        log.finished("success" if accepted else "unavailable", steps=steps)
        return {"response": draft if accepted else HANDOFF, "steps": steps}

    graph = StateGraph(HelpdeskState)
    graph.add_node("reviewer", reviewer)
    graph.add_edge("reviewer", END)
    graph.add_node("classify_message", classify_message)
    graph.add_node("route_message", route_message)
    graph.add_node("run_tool", run_tool)
    graph.add_edge(START, "classify_message")
    graph.add_conditional_edges(
        "classify_message", lambda state: "response" in state, {True: END, False: "route_message"}
    )
    graph.add_conditional_edges(
        "route_message", lambda state: "response" in state, {True: END, False: "run_tool"}
    )
    graph.add_conditional_edges(
        "run_tool", lambda state: "reviewer" if "draft" in state else END if "response" in state else "run_tool",
        ["reviewer", END, "run_tool"],
    )
    return graph.compile()


def _normalize_phone(value: str) -> str:
    return re.sub(r"[^+0-9]", "", value)


def _return_proposal(
    state: HelpdeskState, action: Literal["exchange_request", "refund_request"], summary: str, quantity: int,
    *, target_size: int | None = None, amount_vnd: int | None = None,
) -> ReturnProposal:
    item = state["return_item"]
    return ReturnProposal(
        thread_id=UUID(state["thread_id"]),
        request_id=UUID(state["run_id"]),
        action=action,
        order_number=state["return_order"].order_number,
        product_id=item.product_id,
        purchased_size=item.size,
        quantity=quantity,
        requested_on=state["return_requested_on"],
        target_size=target_size,
        amount_vnd=amount_vnd,
        verified_customer_id=state["return_order"].customer_id,
        condition_met=state["extracted_intent"].return_condition_met,
        summary=summary,
    )


def _return_arguments(intent: IntentExtraction, message: str) -> tuple[dict[str, str] | None, str]:
    orders = {match[0].upper() for match in ORDER_IN_MESSAGE.finditer(message)}
    phones = {_normalize_phone(match[0]) for match in PHONE_IN_MESSAGE.finditer(message)}
    products = {match[0].upper() for match in SKU_IN_MESSAGE.finditer(message)}
    missing = []
    if intent.order_number is None or orders != {intent.order_number}:
        missing.append("một mã đơn hàng")
    if intent.phone_number is None or phones != {intent.phone_number}:
        missing.append("số điện thoại đã dùng khi đặt hàng")
    if (products and products != {intent.product_id}) or (
        not products and (
            intent.product_id is not None
            or not intent.product_name
            or fold_vietnamese(intent.product_name) not in fold_vietnamese(message)
        )
    ):
        missing.append("tên hoặc mã SKU của một mẫu giày")
    if intent.quantity is None:
        missing.append("số đôi muốn đổi trả")
    if not intent.return_reason or fold_vietnamese(intent.return_reason) not in fold_vietnamese(message):
        missing.append("lý do đổi trả")
    if not report_defect(intent):
        if intent.return_condition_met is None:
            missing.append("giày có sạch, chưa qua sử dụng và còn đủ hộp gốc, tem nhãn, phụ kiện hay không")
        if intent.intent == "exchange_request" and intent.size is None:
            missing.append("cỡ EU muốn đổi sang")
    if missing:
        return None, "Vui lòng gửi lại yêu cầu đổi cỡ hoặc hoàn tiền và cung cấp " + ", ".join(missing) + "."
    return {"order_number": intent.order_number, "phone_number": intent.phone_number}, ""


def _ticket_issue(message: str) -> str | None:
    command = re.fullmatch(r"/ticket\s+(.+)", message, re.IGNORECASE | re.DOTALL)
    if command:
        issue = command[1]
    else:
        parts = TICKET_ISSUE_SEPARATOR.split(message, maxsplit=1)
        if len(parts) != 2 or not TICKET_REQUEST.fullmatch(fold_vietnamese(parts[0].strip())):
            return None
        issue = parts[1]
        if TICKET_QUESTION.search(fold_vietnamese(issue)):
            return None
    if TICKET_NEGATION.search(fold_vietnamese(issue)):
        return None
    return issue.strip() or None
