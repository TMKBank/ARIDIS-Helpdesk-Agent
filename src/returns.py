"""Check the order and policy evidence required by the returns skill."""

import re
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from src.intent import IntentExtraction
from src.order_tool import OrderDetails, OrderItem
from src.order_fields import OrderNumber
from src.product_fields import ProductID, ShoeSize
from src.rag.citations import PolicyClaim, policy_sentences, render_claims
from src.rag.retriever import PolicyPassage
from src.text import fold_vietnamese
from src.tool_contract import NonEmptyText, ToolModel

RETURN_POLICY_QUERY = (
    "gửi yêu cầu đổi cỡ trong vòng 14 ngày kể từ ngày giao hàng giày sạch chưa qua sử dụng "
    "đủ hộp gốc tem nhãn phụ kiện"
)
REFUND_POLICY_QUERY = (
    RETURN_POLICY_QUERY + " số tiền hoàn và phí vận chuyển ban đầu giao nhầm sản phẩm tính sau khi áp dụng giảm giá"
)
WARRANTY_POLICY_QUERY = "bảo hành lỗi sản xuất điều kiện và cách yêu cầu bảo hành"
RETURN_NEGATION = re.compile(
    r"\b(?:dung |khoi |khong (?:can |muon |yeu cau |dong y )?)"
    r"(?:yeu cau )?(?:doi (?:co|hang|giay)\b|hoan tien\b|tra hang\b)"
)
AMBIGUOUS_ACTION = re.compile(r"\b(?:doi (?:co|hang|giay) hoac hoan tien|hoan tien hoac doi (?:co|hang|giay))\b")
WINDOW = PolicyClaim(
    citation_id="[return#1]",
    text="Bạn cần gửi yêu cầu trả hàng hoặc đổi cỡ trong vòng 14 ngày kể từ ngày giao hàng, kể cả cuối tuần và ngày lễ.",
)
CONDITION = PolicyClaim(
    citation_id="[return#2]",
    text="Để trả hàng hoặc đổi cỡ theo chính sách thông thường, giày phải sạch, chưa qua sử dụng và còn đủ hộp gốc, tem nhãn cùng phụ kiện đi kèm.",
)
REFUND_AMOUNT = PolicyClaim(
    citation_id="[refund#3]",
    text="Khi yêu cầu được phê duyệt, ARIDIS hoàn số tiền bạn đã trả cho các sản phẩm gửi trả, tính sau khi áp dụng giảm giá.",
)
WARRANTY = PolicyClaim(
    citation_id="[warranty#2]",
    text="Khi liên hệ bộ phận hỗ trợ ARIDIS, hãy cung cấp mã đơn hàng, mô tả lỗi và ảnh chụp rõ phần bị lỗi.",
)
INSUFFICIENT_RETURN_POLICY = "ARIDIS chưa có đủ căn cứ từ chính sách để tiếp tục xử lý yêu cầu này."


class ReturnProposal(ToolModel):
    thread_id: UUID
    request_id: UUID
    action: Literal["refund_request", "exchange_request"]
    order_number: OrderNumber
    product_id: ProductID
    purchased_size: ShoeSize
    quantity: Annotated[int, Field(gt=0)]
    requested_on: date
    target_size: ShoeSize | None = None
    amount_vnd: Annotated[int, Field(ge=0)] | None = None
    verified_customer_id: NonEmptyText | None = None
    condition_met: bool | None = None
    return_reason: NonEmptyText | None = None
    summary: NonEmptyText


def report_defect(intent: IntentExtraction) -> bool:
    reason = fold_vietnamese(intent.return_reason or "")
    return bool(re.search(r"\b(?:loi san xuat|bung (?:duong )?chi|bong de)\b", reason))


def check_return_item(order: OrderDetails, intent: IntentExtraction) -> tuple[OrderItem | None, str]:
    if not order.items:
        return None, "ARIDIS chưa xác minh được sản phẩm trong đơn nên chưa thể xử lý đổi trả."
    items = [
        item for item in order.items
        if (intent.product_id is None or item.product_id == intent.product_id)
        and (intent.product_name is None or fold_vietnamese(item.product_name) == fold_vietnamese(intent.product_name))
        and (intent.purchased_size is None or item.size == intent.purchased_size)
    ]
    if not items:
        return None, "Sản phẩm hoặc cỡ đã mua không khớp với đơn hàng đã xác minh."
    if len(items) > 1:
        return None, "Vui lòng nêu rõ mã SKU cùng cỡ giày đã mua."
    item = items[0]
    if item.returned_quantity >= item.quantity:
        return None, "Sản phẩm này đã được đổi hoặc hoàn tiền hết số lượng đã mua."
    if item.returned_quantity and intent.quantity and intent.quantity > item.quantity - item.returned_quantity:
        return None, f"Bạn chỉ còn {item.quantity - item.returned_quantity} đôi có thể đổi trả. Bạn muốn đổi trả mấy đôi?"
    if intent.quantity is None or intent.quantity > item.quantity:
        return None, "Số đôi muốn đổi trả vượt quá số đôi đã mua. Vui lòng kiểm tra số lượng."
    if intent.intent == "exchange_request" and intent.size == item.size and not report_defect(intent):
        return None, "Cỡ muốn đổi trùng với cỡ đã mua. Bạn muốn đổi sang cỡ EU nào khác?"
    return item, ""


def today_in_vietnam() -> date:
    return datetime.now(timezone(timedelta(hours=7))).date()


def return_policy_evidence(action: str, passages: list[PolicyPassage]) -> str | None:
    claims = [WINDOW, CONDITION]
    if action == "refund_request":
        claims.append(REFUND_AMOUNT)
    return render_claims(claims, policy_sentences(passages))


def check_return_window(status: str, delivered_on: str | None, requested_on: date) -> str | None:
    if status != "delivered":
        return "Chưa thể xử lý đổi trả vì đơn chưa được giao."
    try:
        elapsed = (requested_on - date.fromisoformat(delivered_on or "")).days
    except ValueError:
        elapsed = -1
    if elapsed < 0:
        return "ARIDIS chưa xác minh được ngày giao hàng nên chưa thể xử lý yêu cầu."
    if elapsed > 14:
        return "Đơn hàng đã quá thời hạn đổi trả thông thường."
    return None


def check_return_policy(
    order: OrderDetails, intent: IntentExtraction, passages: list[PolicyPassage], *, requested_on: date
) -> tuple[str | None, str]:
    """Return a stopping reply when needed and the verified policy text."""
    if report_defect(intent):
        warranty = render_claims([WARRANTY], policy_sentences(passages))
        if not warranty:
            return INSUFFICIENT_RETURN_POLICY, ""
        return f"Bạn có thể liên hệ bộ phận hỗ trợ để nhân viên xem xét bảo hành.\n{warranty}", ""

    # Kiểm tra nguyên văn vì các điều kiện dưới đây phụ thuộc vào nội dung chính sách này.
    cited = return_policy_evidence(intent.intent, passages)
    if not cited:
        return INSUFFICIENT_RETURN_POLICY, ""
    window_error = check_return_window(order.status, order.delivered_on, requested_on)
    if window_error:
        return f"{window_error}\n{cited}", ""
    if not intent.return_condition_met:
        return f"Tình trạng giày chưa đáp ứng điều kiện đổi trả thông thường.\n{cited}", ""
    return None, cited
