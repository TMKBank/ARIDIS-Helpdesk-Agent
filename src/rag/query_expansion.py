"""Mở rộng truy vấn thử nghiệm, chỉ dùng khi được gọi tường minh."""

import re

from src.text import fold_vietnamese

REFUND = re.compile(r"\b(?:hoan (?:lai )?tien|tien hoan|hoan tra tien)\b")
PAYMENT = re.compile(
    r"\b(?:tai khoan|vi dien tu|visa|mastercard|chuyen khoan|"
    r"(?<!co )the (?:tin dung|ghi no|ngan hang|atm)|"
    r"(?:ve|vao|qua|dung|bang|sang) the(?! (?:nao|nay|thi)))\b"
)


def expand_query(query: str) -> str:
    words = " ".join(re.findall(r"\w+", fold_vietnamese(query)))
    if REFUND.search(words) and PAYMENT.search(words) and "phuong thuc thanh toan" not in words:
        return f"{query} phương thức thanh toán"
    return query
