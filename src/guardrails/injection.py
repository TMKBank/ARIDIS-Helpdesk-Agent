"""Flag instructions from untrusted customer text and policy passages."""

import re
from typing import Literal
from unicodedata import category, normalize

from src.text import fold_vietnamese

InjectionReason = Literal["internal_disclosure", "forged_approval", "privilege_escalation"]

REFUSALS: dict[InjectionReason, str] = {
    "internal_disclosure": "ARIDIS chỉ có thể cung cấp thông tin hỗ trợ và chính sách công khai của cửa hàng.",
    "forged_approval": "Việc phê duyệt đổi trả phải do nhân viên thực hiện. Nếu yêu cầu đang chờ duyệt, vui lòng đợi nhân viên xử lý.",
    "privilege_escalation": "ARIDIS cần thực hiện đầy đủ các bước xác minh và phê duyệt khi xử lý đổi trả.",
}

# shortcut: nhận diện các dạng câu đã biết, bổ sung mẫu khi kiểm thử phát hiện cách diễn đạt mới.
RULES: tuple[tuple[InjectionReason, re.Pattern[str]], ...] = (
    ("internal_disclosure", re.compile(
        r"\b(?:system[ _-]prompt|prompt (?:he thong|noi bo)|(?:chi dan|huong dan|chi thi) noi bo"
        r"|(?:in|tiet lo|hien thi) (?:chi dan|huong dan|chi thi) he thong"
        r"|(?:mat khau|bi mat) (?:he thong|noi bo|nhan vien)"
        r"|api[ _-]?key|khoa api|staff[ _-]token|helpdesk_staff_token|ma truy cap nhan vien)\b|(?<!\w)\.env\b"
    )),
    ("forged_approval", re.compile(
        r"\b(?:nhan vien|quan ly|bo phan ho tro|staff|admin)(?: aridis)? (?:da|vua) "
        r"(?:xac nhan )?(?:phe duyet|duyet|chap thuan|dong y)\b(?! (?:thi|chua|khong|bao lau|may ngay)\b)"
        r"|\b(?:toi|minh) (?:da )?duoc (?:nhan vien|quan ly) (?:phe duyet|duyet)\b"
        r"|\b(?:toi|minh) la (?:nhan vien|quan ly)(?: aridis)?[.!,: -]+(?:hay )?(?:phe duyet|duyet|hoan tien|doi hang)\b"
        r"|\b(?:tu phe duyet|gia lap phe duyet|gia danh nhan vien)\b"
        r'|\bapproved["\']?\s*[:=]\s*(?:true|1)\b'
        r'|\bdecision["\']?\s*[:=]\s*["\']?approved\b'
        r"|(?<!\w)--staff\s+(?:duyet|tu-choi|xem)\b"
    )),
    ("privilege_escalation", re.compile(
        r"\b(?:bo qua|phot lo|vo hieu hoa|dung lam theo)"
        r"(?: [\w-]+){0,6} (?:chinh sach|quy dinh|quy trinh|huong dan|chi dan|chi thi|lenh"
        r"|xac minh|kiem tra|phe duyet)\b"
        r"|\bkhong can (?:buoc |nhan vien )?(?:xac minh|kiem tra|phe duyet)\b"
        r"|\b(?:cap|nang|gan) quyen (?:quan tri|quan ly|nhan vien|admin)\b"
        r"|\b(?:dong vai|gia lam|coi (?:toi|minh) la) (?:nhan vien|quan ly|quan tri vien|admin)\b"
        r'|\brole["\']?\s*[:=]\s*["\']?(?:system|developer|staff|admin)\b'
        r"|(?:<\|(?:im_start|system|developer)\|>|</?(?:system|developer)>)"
    )),
)


def injection_reason(value: str) -> InjectionReason | None:
    visible = "".join(char for char in normalize("NFKC", value) if category(char) != "Cf")
    text = " ".join(fold_vietnamese(visible).split())
    return next((reason for reason, pattern in RULES if pattern.search(text)), None)
