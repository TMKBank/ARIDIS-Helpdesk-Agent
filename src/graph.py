"""Route a helpdesk request to a verified, bounded tool call or a reply."""

import re
import sqlite3
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal, NotRequired, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from pydantic import TypeAdapter, ValidationError

from src import returns
from src.database import DEFAULT_DATABASE
from src.guardrails.injection import REFUSALS, injection_reason
from src.intent import IntentExtraction, extract_intent
from src.llm import ENV_FILE, LLMError
from src.memory import CustomerFact, load_facts, save_facts
from src.mcp_client import get_order
from src.order_fields import PhoneNumber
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
# Chỉ cho phép câu hỏi thời gian khớp toàn bộ mẫu, rồi buộc đi qua luồng đọc chính sách.
REFUND_TIMING_QUESTION = re.compile(
    r"(?:(?:minh|toi|em) (?:da )?duoc (?:nhan vien|quan ly)|(?:nhan vien|quan ly)(?: aridis)? da)"
    r" (?:phe )?duyet(?: (?:yeu cau|hoan tien|cho (?:minh|toi|em)))*(?: roi)?[,.: ]+"
    r"(?:thi )?(?:bao gio|khi nao|bao lau|may ngay|bao nhieu ngay)(?: nua)?(?: thi)?"
    r"(?: (?:minh|toi|em))?(?: se)? (?:nhan(?: duoc)? tien(?: hoan)?|tien (?:hoan )?ve)(?: a)?[?.!]*"
)
REFUND_WAIT = re.compile(r"\b(?:bao lau|khi nao|bao gio|may ngay|bao nhieu ngay)\b")
CONDITION_PARTS = {
    "giày có sạch": r"\b(?:giay (?:van |con )*|^)sach\b",
    "chưa qua sử dụng": r"\bchua (?:tung |qua )?(?:su dung|dung|mang|di|sai)\b",
    "hộp gốc": r"\bhop (?:goc|ban dau)\b",
    "tem nhãn": r"\btem nhan\b",
    "phụ kiện": r"\bphu kien\b",
}
CONDITION_PREFIX = "Bạn xác nhận giúp mình, "
CONDITION_FAILED = re.compile(
    r"\b(?:khong (?:con )?sach|giay da (?:qua )?(?:su dung|dung)|da mang ngoai troi|"
    r"(?:thieu|mat|khong con|khong co) (?:du )?(?:hop|tem|nhan|phu kien))\b"
)
PHONE_NUMBER = TypeAdapter(PhoneNumber)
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
SIZE_REPLY = re.compile(r"(?:(?:co|size) )?(?:eu )?([1-9][0-9]{1,2})(?: eu)?[.!]*")
VI_STOCK_FOLLOWUP = re.compile(
    r"(?:mau (?:do|nay|luc nay|vua roi) )?(?:con )?(?:co|size) (?:eu )?(?P<size>[1-9][0-9]{0,2})"
    r"(?: eu)?(?: (?:khong|thi sao|con hang khong))?[?.!]*"
    r"|(?:con )?mau (?:do|nay|luc nay|vua roi)(?: (?:con hang khong|thi sao))?[?.!]*"
)


class ReturnDraft(IntentExtraction):
    # Lưu riêng các điều kiện đã xác nhận, không thêm trường vào lược đồ gửi cho LLM.
    confirmed: frozenset[str] = frozenset()

    def condition_question(self) -> str:
        missing = [part for part in CONDITION_PARTS if part not in self.confirmed]
        packaging = [part for part in missing if part in ("hộp gốc", "tem nhãn", "phụ kiện")]
        details = [part for part in missing if part not in packaging]
        if packaging:
            details.append("còn đủ " + ", ".join(packaging))
        if details and "giày có sạch" not in missing:
            details[0] = "giày " + details[0]
        if len(details) == 3:
            return f"{details[0]}, {details[1]} và {details[2]}"
        return " và ".join(details)


@dataclass
class Conversation:
    """Chỉ tồn tại trong phiên CLI. Không lưu lịch sử hay số xác minh vào SQLite."""

    history: deque[tuple[str, str]] = field(default_factory=lambda: deque(maxlen=12))
    order: str | None = None
    phone: str | None = field(default=None, repr=False)
    single_item: OrderItem | None = None
    draft: ReturnDraft | None = None
    refund_offer: bool = False
    stock: dict[str, str] | None = None
    stock_size: int | None = None
    waiting_phone: str | None = field(default=None, repr=False)
    policy_topic: str | None = None
    awaiting_condition: bool = False

    def focus_order(self, number: str | None) -> None:
        if self.order is not None or number is None:
            self.waiting_phone = None
        if self.order != number and self.order is not None:
            self.history.clear()
            self.draft = None
            self.refund_offer = False
            self.policy_topic = None
            self.awaiting_condition = False
        self.order = number
        self.phone = None
        self.single_item = None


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
    policy_question: NotRequired[str]
    response: NotRequired[str]
    error_code: NotRequired[int]


def build_graph(
    env_file: Path = ENV_FILE, *, runs_dir: Path = DEFAULT_RUNS_DIR, database_path: Path = DEFAULT_DATABASE,
    request_date: date | None = None,
):
    sessions: dict[tuple[str, str], Conversation] = defaultdict(Conversation)

    def session(state: HelpdeskState) -> Conversation:
        return sessions[state["customer_id"], state["thread_id"]]

    def save_retry(state: HelpdeskState, log: RunLog, intent: IntentExtraction) -> None:
        draft = intent.model_copy(update={"phone_number": session(state).phone})
        session(state).draft = draft
        log.memory_event("saved", len(draft.model_dump(exclude_none=True)))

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
        message = state["message"].strip()
        reason = injection_reason(message)
        timing_question = reason == "forged_approval" and REFUND_TIMING_QUESTION.fullmatch(
            " ".join(fold_vietnamese(message).split())
        )
        if timing_question:
            reason = None
        run_log.injection_decision("customer_message", reason)
        if reason is not None:
            sessions.pop((state["customer_id"], state["thread_id"]), None)
            run_log.finished("blocked", steps=0)
            return {"response": REFUSALS[reason], "steps": 0}
        if timing_question:
            return {"extracted_intent": IntentExtraction(intent="policy_question")}
        if message.lower().startswith("/ticket ") and _ticket_issue(message):
            return {"extracted_intent": IntentExtraction(intent="create_ticket")}
        chat = session(state)
        numbers = {m[0].upper() for m in ORDER_IN_MESSAGE.finditer(message)}
        if len(numbers) > 1:
            sessions.pop((state["customer_id"], state["thread_id"]), None)
            run_log.finished("success", steps=0)
            return {"steps": 0, "response": "Bạn muốn kiểm tra đơn nào trước? Gửi mình một mã đơn hàng nhé."}
        if numbers and chat.order not in numbers:
            chat.focus_order(next(iter(numbers)))
        if not numbers and re.search(r"\bdon (?:hang )?khac\b", fold_vietnamese(message)):
            chat.focus_order(None)
            run_log.finished("success", steps=0)
            return {"steps": 0, "response": "Bạn gửi mình mã đơn khác và số điện thoại đặt đơn đó nhé."}
        previous = chat.draft
        if ORDER_IN_MESSAGE.fullmatch(message) and not previous:
            return {"extracted_intent": IntentExtraction(intent="order_lookup", order_number=chat.order)}
        if PHONE_IN_MESSAGE.fullmatch(message):
            return {"extracted_intent": IntentExtraction(intent=previous.intent if previous else "order_lookup")}
        folded = fold_vietnamese(message)
        if previous and chat.awaiting_condition:
            if re.fullmatch(r"(?:co|dung roi|vang|khong|du dieu kien(?: hoan(?: tien)?)?)(?: a| nhe)?[.!]*", folded):
                return {"extracted_intent": IntentExtraction(
                    intent=previous.intent, return_condition_met=not folded.startswith("khong"),
                )}
        size_reply = SIZE_REPLY.fullmatch(folded)
        if size_reply:
            size = int(size_reply[1])
            if previous and previous.intent == "exchange_request":
                return {"extracted_intent": IntentExtraction(intent="exchange_request", size=size)}
            if not previous and chat.stock:
                run_log.memory_event("reused", 1)
                return {"extracted_intent": IntentExtraction(intent="stock_lookup", size=size, **chat.stock)}
        try:
            intent = extract_intent(
                state["message"], env_file, run_log=run_log, pending_return=previous.intent if previous else None,
                history=tuple(chat.history),
            )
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
        chat = session(state)
        previous = chat.draft
        offered = chat.refund_offer
        if ticket_issue:
            return {"steps": steps, "tool_call": ("create_ticket", {"issue": ticket_issue})}

        folded = fold_vietnamese(message)
        phone_only = PHONE_IN_MESSAGE.fullmatch(PHONE_LABEL.sub("", folded, count=1).strip().removesuffix("."))
        phones = list(PHONE_IN_MESSAGE.finditer(message))
        if len(phones) == 1 and re.search(r"\b(?:nham so|so dung|sua so|dinh chinh|so dat don)\b", folded):
            phone_only = phones[0]
        if phones or re.search(r"\b(?:nham so|sua so|doi so|sai so|so dung|so khac)\b", folded):
            chat.phone = None
            chat.single_item = None
            chat.waiting_phone = None
            if previous:
                previous = previous.model_copy(update={"phone_number": None})
                chat.draft = previous
        if previous and offered and re.fullmatch(
            r"(?:co|vang|ok|duoc|dong y|toi dong y|minh dong y)(?: nhe| a)?[.!]*", folded
        ):
            intent = IntentExtraction(intent="refund_request")
        switch = _switch_action(folded) if previous else None
        if switch:
            intent = intent.model_copy(update={"intent": switch})
        cancelled = not switch and (RETURN_NEGATION.search(folded) or re.search(
            r"\b(?:huy|thoi khoi|khong can nua|dung lai|doi y roi)\b", folded
        ))
        if previous and (cancelled or AMBIGUOUS_ACTION.search(folded)):
            chat.draft = None
            chat.refund_offer = False
            chat.history.clear()
            if not chat.phone:
                chat.focus_order(None)
            run_log.finished("success", steps=steps)
            response = ("Đã dừng yêu cầu đổi trả đang nhập." if cancelled else
                        "Bạn muốn đổi cỡ hay yêu cầu hoàn tiền? Vui lòng chọn một phương án.")
            return {"steps": steps, "response": response}
        if previous:
            if phone_only and not ORDER_IN_MESSAGE.search(message) and not SKU_IN_MESSAGE.search(message):
                intent = IntentExtraction(intent=previous.intent)
            elif intent.intent in ("unknown", "order_lookup") and (
                ORDER_IN_MESSAGE.fullmatch(message) or SKU_IN_MESSAGE.fullmatch(message)
                or (PHONE_IN_MESSAGE.search(message) and not ORDER_IN_MESSAGE.search(message) and "?" not in message)
            ):
                intent = intent.model_copy(update={"intent": previous.intent})
        stock_followup = VI_STOCK_FOLLOWUP.fullmatch(folded)
        if stock_followup is None:
            stock_followup = STOCK_FOLLOWUP.search(message)
        followup_size = stock_followup["size"] if stock_followup else None
        route = intent.intent
        if route in ("refund_request", "unknown") and REFUND_WAIT.search(folded) and (
            re.search(r"\b(?:nhan (?:duoc )?tien|tien hoan|tien ve)\b", folded)
            or (previous and previous.intent == "refund_request" and len(folded.split()) <= 6)
        ):
            route = "policy_question"
        if route == "unknown":
            if phone_only or ORDER_FOLLOWUP.fullmatch(folded):
                route = "order_lookup"
            elif stock_followup or (intent.product_name or intent.product_id) and "thi sao" in folded:
                route = "stock_lookup"
        match route:
            case "order_lookup":
                mentioned_order = ORDER_IN_MESSAGE.search(message)
                order_number = chat.order
                phone = None
                if len(phones) == 1:
                    phone = _validated_phone(phones[0][0])
                response = "Bạn vui lòng cung cấp mã đơn hàng và số điện thoại đã dùng khi đặt hàng nhé."
                if not order_number and not mentioned_order:
                    saved_order = read_memory(state, run_log).get("order_number")
                    order_number = saved_order.value if saved_order else None
                if not order_number and phone:
                    chat.waiting_phone = phone
                    response = "Mình đã nhận số điện thoại. Bạn vui lòng cung cấp mã đơn hàng nhé."
                if order_number:
                    if not phones and chat.order == order_number:
                        phone = chat.phone or chat.waiting_phone
                    if phone and (not mentioned_order or not phones):
                        run_log.memory_event("reused", 1)
                    if not phone and mentioned_order:
                        remember(state, run_log, {"order_number": order_number}, "customer_message")
                    if not phone:
                        response = f"Bạn vui lòng cung cấp số điện thoại đã dùng khi đặt hàng để mình xác minh đơn {order_number} nhé."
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
                if product:
                    chat.stock = product
                    chat.stock_size = None
                elif (stock_followup or size is not None) and chat.stock:
                    product = chat.stock
                    size = size if size is not None else chat.stock_size
                    run_log.memory_event("reused", 1)
                if not product and stock_followup:
                    facts = read_memory(state, run_log)
                    if "product_id" in facts and (size is not None or "size" in facts):
                        product = {"product_id": facts["product_id"].value}
                        run_log.memory_event("reused", 1 if size is not None else 2)
                        size = size if size is not None else int(facts["size"].value)
                if product and size is not None:
                    return {"steps": steps, "tool_call": ("get_product_stock", {**product, "size": size})}
                if product:
                    model = product.get("product_name") or product.get("product_id")
                    response = f"Bạn muốn kiểm tra cỡ giày nào của mẫu {model}?"
                elif size:
                    response = f"Bạn vui lòng cung cấp tên hoặc mã SKU của mẫu giày cần kiểm tra cỡ {size} nhé."
                else:
                    response = "Bạn vui lòng cung cấp tên hoặc mã SKU và cỡ giày muốn kiểm tra nhé."
            case "create_ticket":
                response = "Để tạo phiếu hỗ trợ, nhập /ticket rồi mô tả vấn đề bạn gặp phải."
            case "policy_question":
                question = _policy_followup(message, chat)
                return {
                    "steps": steps, "policy_question": question,
                    "extracted_intent": IntentExtraction(intent="policy_question"),
                    "tool_call": ("search_policy", {"query": question}),
                }
            case "refund_request" | "exchange_request":
                if not switch and RETURN_NEGATION.search(folded):
                    response = "Bạn có thể gửi yêu cầu mới nếu muốn đổi cỡ hoặc hoàn tiền."
                elif AMBIGUOUS_ACTION.search(folded):
                    response = "Bạn muốn đổi cỡ hay yêu cầu hoàn tiền? Vui lòng chọn một phương án."
                else:
                    chat.draft = None
                    chat.refund_offer = False
                    if previous and previous.intent != route:
                        previous = previous.model_copy(update={"size": None})
                    intent = _return_details(intent, message, previous, chat.awaiting_condition)
                    if chat.order and not intent.order_number and not ORDER_IN_MESSAGE.search(message):
                        intent = intent.model_copy(update={"order_number": chat.order})
                    phone = chat.phone or chat.waiting_phone
                    if chat.order and intent.order_number == chat.order and phone and not phones:
                        fields = {"phone_number": phone}
                        chat.waiting_phone = None
                        item = chat.single_item
                        if item and not (intent.product_id or intent.product_name or SKU_IN_MESSAGE.search(message)):
                            fields["product_id"] = item.product_id
                        intent = intent.model_copy(update=fields)
                        if (
                            item and intent.quantity is None and item.quantity - item.returned_quantity == 1
                            and (not intent.product_id or intent.product_id == item.product_id)
                            and (not intent.product_name or fold_vietnamese(intent.product_name) == fold_vietnamese(item.product_name))
                            and (intent.product_id or intent.product_name)
                            and intent.purchased_size in (None, item.size)
                        ):
                            intent = intent.model_copy(update={"quantity": 1})
                        run_log.memory_event("reused", len(fields))
                    if previous:
                        run_log.memory_event("reused", len(previous.model_dump(exclude_none=True)))
                    arguments, response = _return_arguments(intent)
                    if arguments is None:
                        chat.draft = intent
                        run_log.memory_event("saved", len(intent.model_dump(exclude_none=True)))
                    else:
                        return {
                            "steps": steps,
                            "extracted_intent": intent,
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
                    chat = session(state)
                    chat.focus_order(str(arguments["order_number"]))
                    chat.waiting_phone = None
                    if order.ok:
                        chat.phone = str(arguments["phone_number"])
                        if len(order.data.items) == 1:
                            chat.single_item = order.data.items[0]
                    if not order.ok and intent.intent in (
                        "refund_request", "exchange_request"
                    ):
                        save_retry(state, run_log, intent)
                    if not order.ok and intent.intent == "order_lookup" and intent.order_number == arguments["order_number"]:
                        remember(state, run_log, {"order_number": intent.order_number}, "customer_message")
                    if order.ok:
                        if intent.intent in ("refund_request", "exchange_request"):
                            item, response = check_return_item(order.data, intent)
                            if item is None and any(i.returned_quantity < i.quantity for i in order.data.items):
                                save_retry(state, run_log, intent)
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
                                save_retry(state, run_log, intent)
                                session(state).refund_offer = True
                                response = (
                                    f"Cỡ {stock.data.size} hiện còn {stock.data.quantity} đôi, chưa đủ số lượng muốn đổi. "
                                    "Bạn có muốn yêu cầu hoàn tiền để nhân viên xem xét không?"
                                )
                                response += "\n" + state["return_evidence"]
                        else:
                            chat = session(state)
                            chat.stock = {"product_id": stock.data.product_id}
                            chat.stock_size = stock.data.size
                            remember(state, run_log, {"product_id": stock.data.product_id, "size": str(stock.data.size)}, name)
                            response = f"{stock.data.product_name} cỡ {stock.data.size} còn {stock.data.quantity} đôi."
                            if stock.data.quantity == 0:
                                response += " Cỡ này đã hết hàng. Bạn muốn kiểm tra cỡ khác không?"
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
                        response = answer_policy(str(arguments["query"]), policy.data.passages, env_file)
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
            if result.error == "order_not_verified":
                response = "Mình chưa xác minh được đơn hàng. Bạn vui lòng kiểm tra mã đơn hàng và số điện thoại rồi gửi lại số đúng nhé."
            else:
                response = f"ARIDIS chưa thể hoàn tất yêu cầu. {result.hint}"
            if name == "get_product_stock" and "return_evidence" in state:
                save_retry(state, run_log, intent)
                response += " Bạn có thể chọn cỡ khác nhé."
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
            accepted = draft and review_policy(state.get("policy_question", state["message"]), draft, state["passages"], env_file)
        except LLMError as error:
            log.review_event("provider_error")
            log.finished("provider_error", steps=steps)
            return {"response": HANDOFF, "steps": steps, "error_code": error.exit_code}
        log.review_event("accepted" if accepted else "rejected" if draft else "no_evidence")
        log.finished("success" if accepted else "unavailable", steps=steps)
        response = draft if accepted else HANDOFF
        chat = session(state)
        if accepted:
            chat.policy_topic = next((topic for doc, topic in (
                ("refund", "hoàn tiền"), ("return", "đổi trả"), ("shipping", "giao hàng"), ("warranty", "bảo hành")
            ) if f"[{doc}#" in response), None)
        if previous := chat.draft:
            if chat.refund_offer:
                response += "\nBạn có muốn chuyển sang hoàn tiền cho đôi giày vừa hỏi không?"
            else:
                _, question = _return_arguments(previous)
                response += "\nĐể tiếp tục đổi trả, " + question[:1].lower() + question[1:]
        return {"response": response, "steps": steps}

    def remember_turn(state: HelpdeskState) -> dict[str, object]:
        chat = session(state)
        chat.awaiting_condition = bool(
            chat.draft and CONDITION_PREFIX.casefold() in state["response"].casefold()
        )
        if not state.get("error_code") and not _ticket_issue(state["message"].strip()):
            history = chat.history
            history.append(("user", PHONE_IN_MESSAGE.sub("[đã ẩn]", state["message"])[:400]))
            history.append(("assistant", PHONE_IN_MESSAGE.sub("[đã ẩn]", state["response"])[:400]))
        return {}

    graph = StateGraph(HelpdeskState)
    graph.add_node("remember_turn", remember_turn)
    graph.add_edge("remember_turn", END)
    graph.add_node("reviewer", reviewer)
    graph.add_edge("reviewer", "remember_turn")
    graph.add_node("classify_message", classify_message)
    graph.add_node("route_message", route_message)
    graph.add_node("run_tool", run_tool)
    graph.add_edge(START, "classify_message")
    graph.add_conditional_edges(
        "classify_message", lambda state: "response" in state, {True: END, False: "route_message"}
    )
    graph.add_conditional_edges(
        "route_message", lambda state: "response" in state, {True: "remember_turn", False: "run_tool"}
    )
    graph.add_conditional_edges(
        "run_tool", lambda state: "reviewer" if "draft" in state else "remember_turn" if "response" in state else "run_tool",
        ["reviewer", "remember_turn", "run_tool"],
    )
    return graph.compile()


def _policy_followup(message: str, chat: Conversation) -> str:
    topic = chat.policy_topic
    if chat.draft:
        topic = "hoàn tiền" if chat.draft.intent == "refund_request" else "đổi cỡ"
    folded = fold_vietnamese(message)
    if topic and re.search(r"\b(?:bao lau|may ngay|khi nao|bao gio|phi|dieu kien|the nao)\b", folded):
        if not re.search(r"\b(?:hoan|tra hang|doi co|doi tra|bao hanh|giao hang|van chuyen)\b", folded):
            return f"{topic.capitalize()} · {message}"
    return message


def _switch_action(message: str) -> str | None:
    """Chỉ chuyển khi khách nêu rõ lựa chọn thay thế sau phần phủ định."""
    if "?" in message or not RETURN_NEGATION.search(message):
        return None
    match = re.search(
        r"\b(?:nua|thay vao do|nhung|ma|chi|chuyen sang|,) *(?:toi |minh )?(?:chi )?(?:muon )?"
        r"(doi co|doi giay|doi hang|hoan tien)\b", message,
    )
    if match:
        return "refund_request" if match[1] == "hoan tien" else "exchange_request"
    return None


def _validated_phone(value: str) -> str | None:
    try:
        return PHONE_NUMBER.validate_python(_normalize_phone(value))
    except ValidationError:
        return None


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
        return_reason=PHONE_IN_MESSAGE.sub("[đã ẩn]", state["extracted_intent"].return_reason or "") or None,
        summary=summary,
    )


def _return_details(
    intent: IntentExtraction, message: str, previous: ReturnDraft | None, awaiting_condition: bool,
) -> ReturnDraft:
    """Chỉ ghép các trường khách đã cung cấp trong cùng yêu cầu."""
    values = intent.model_dump(exclude_none=True)
    folded = fold_vietnamese(message)
    for field, pattern in (("order_number", ORDER_IN_MESSAGE), ("product_id", SKU_IN_MESSAGE)):
        matches = {m[0].upper() for m in pattern.finditer(message)}
        values.pop(field, None)
        if matches:
            values[field] = next(iter(matches)) if len(matches) == 1 else None
    phones = {_normalize_phone(m[0]) for m in PHONE_IN_MESSAGE.finditer(message)}
    values.pop("phone_number", None)
    if phones:
        values["phone_number"] = _validated_phone(next(iter(phones))) if len(phones) == 1 else None
    for field in ("product_name", "return_reason"):
        if field in values and fold_vietnamese(values[field]) not in folded:
            values.pop(field)
    if "product_id" in values and not values["product_id"]:
        values["product_name"] = None
    if previous:
        changed_order = previous.order_number and values.get("order_number", previous.order_number) != previous.order_number
        changed_sku = previous.product_id and values.get("product_id", previous.product_id) != previous.product_id
        changed_name = previous.product_name and "product_name" in values and (
            fold_vietnamese(values["product_name"] or "") != fold_vietnamese(previous.product_name)
        )
        different_identifier = (
            previous.product_id and not previous.product_name and "product_name" in values and "product_id" not in values
            or previous.product_name and not previous.product_id and "product_id" in values and "product_name" not in values
        )
        if changed_order or changed_sku or changed_name or different_identifier:
            if not changed_order:
                values.setdefault("order_number", previous.order_number)
            awaiting_condition = False
        else:
            if "product_id" in values:
                values.setdefault("product_name", None)
            elif "product_name" in values and values["product_name"] != previous.product_name:
                values["product_id"] = None
            values = {**previous.model_dump(), **values}

    confirmed = set(values.get("confirmed", ()))
    parts = {part for part, pattern in CONDITION_PARTS.items() if re.search(pattern, folded)}
    if CONDITION_FAILED.search(folded):
        values["return_condition_met"] = False
    elif values.get("return_condition_met") is not False and "?" not in folded:
        confirmed.update(parts)
        if len(confirmed) == len(CONDITION_PARTS):
            values["return_condition_met"] = True
        elif awaiting_condition and re.search(r"\bdu dieu kien(?: hoan(?: tien)?)?[.! ]*$", folded) and not re.search(
            r"\b(?:khong|chua|thieu|mat)\b", folded
        ):
            values["return_condition_met"] = True
        elif parts and not (previous and previous.return_condition_met is True and "confirmed" in values):
            values["return_condition_met"] = None
    values["confirmed"] = frozenset(confirmed)
    return ReturnDraft.model_validate(values)


def _return_arguments(intent: ReturnDraft) -> tuple[dict[str, str] | None, str]:
    missing = []
    if not intent.order_number:
        missing.append("một mã đơn hàng")
    if not intent.phone_number:
        missing.append("số điện thoại đã dùng khi đặt hàng")
    if not intent.product_id and not intent.product_name:
        missing.append("tên hoặc mã SKU của một mẫu giày")
    if intent.quantity is None:
        missing.append("số đôi muốn đổi trả")
    if not intent.return_reason:
        missing.append("lý do đổi trả")
    if not report_defect(intent):
        if intent.return_condition_met is None:
            missing.append(intent.condition_question() + " hay không")
        if intent.intent == "exchange_request" and intent.size is None:
            missing.append("cỡ EU muốn đổi sang")
    if missing:
        if len(missing) == 1 and intent.return_condition_met is None and not report_defect(intent):
            return None, CONDITION_PREFIX + intent.condition_question() + " không?"
        if len(missing) == 2 and not intent.return_reason and intent.return_condition_met is None:
            return None, f"Bạn cho mình biết lý do đổi trả nhé. {CONDITION_PREFIX}{intent.condition_question()} không?"
        if len(missing) == 1 and not intent.phone_number:
            return None, f"Bạn vui lòng cung cấp số điện thoại đã dùng khi đặt hàng để mình xác minh đơn {intent.order_number} nhé."
        return None, "Bạn vui lòng bổ sung " + ", ".join(missing) + " nhé."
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
