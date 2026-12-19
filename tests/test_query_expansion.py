import pytest

from src.rag.query_expansion import expand_query


@pytest.mark.parametrize("query", [
    "Tiền hoàn có về thẻ của tôi không?",
    "Hoan tien vao tai khoan nao?",
    "Mình nhận tiền hoàn qua ví điện tử được không?",
])
def test_expand_payment_method_once(query):
    expanded = expand_query(query)
    assert expanded == query + " phương thức thanh toán"
    assert expand_query(expanded) == expanded


@pytest.mark.parametrize("query", [
    "Hoàn tiền thế nào?",
    "Co the hoan tien khong?",
    "Mình có thể nhận tiền hoàn sau mấy ngày?",
    "Tôi thanh toán bằng thẻ được không?",
    "Chon co giay the nao?",
])
def test_leave_other_questions_unchanged(query):
    assert expand_query(query) == query
