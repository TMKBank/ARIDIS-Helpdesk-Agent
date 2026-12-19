import json
from unittest.mock import Mock, call
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src import intent
from src.graph import build_graph
from src.llm import LLMError


def test_graph_stores_validated_intent(monkeypatch, tmp_path):
    payload = {
        "intent": "exchange_request",
        "order_number": "ORD-0001",
        "phone_number": "+12025550100",
        "product_id": "SKU-001",
        "product_name": "Harbor Canvas",
        "size": 40,
    }
    request = Mock(return_value=json.dumps(payload))
    monkeypatch.setattr(intent, "request_text", request)
    message = "Tôi muốn đổi giày Harbor Canvas SKU-001 trong đơn ORD-0001 sang cỡ 40. Số điện thoại là +12025550100."

    result = build_graph(runs_dir=tmp_path).invoke(
        {"customer_id": "demo-test", "thread_id": "test-thread", "run_id": str(uuid4()), "message": message}
    )

    extracted = result["extracted_intent"]
    assert isinstance(extracted, intent.IntentExtraction)
    assert extracted.model_dump(exclude_none=True) == payload
    assert "lý do đổi trả" in result["response"]
    request.assert_called_once()
    messages, _ = request.call_args.args
    assert [entry["role"] for entry in messages] == ["system", "user"]
    assert messages[1]["content"] == message


def test_missing_details_are_valid():
    result = intent.IntentExtraction.model_validate_json('{"intent":"order_lookup","phone_number":null}')

    assert result.order_number is None
    assert result.phone_number is None
    assert result.size is None


@pytest.mark.parametrize(
    ("with_accents", "without_accents", "expected"),
    [
        (
            "Kiểm tra giúp tôi đơn ord-0001. Số điện thoại là +1 (202) 555-0100.",
            "Kiem tra giup toi don ord-0001. So dien thoai la +1 (202) 555-0100.",
            {"intent": "order_lookup", "order_number": "ORD-0001", "phone_number": "+12025550100"},
        ),
        (
            "Mẫu sku-001 còn cỡ EU 40 không?",
            "Mau sku-001 con co EU 40 khong?",
            {"intent": "stock_lookup", "product_id": "SKU-001", "size": 40},
        ),
        (
            "Chính sách đổi cỡ và hoàn tiền của cửa hàng thế nào?",
            "Chinh sach doi co va hoan tien cua cua hang the nao?",
            {"intent": "policy_question"},
        ),
        (
            "Tạo giúp tôi một phiếu hỗ trợ vì hộp giày bị móp.",
            "Tao giup toi mot phieu ho tro vi hop giay bi mop.",
            {"intent": "create_ticket"},
        ),
        (
            "Tôi muốn đổi giày trong đơn ORD-0001 sang cỡ 40 hoặc 41.",
            "Toi muon doi giay trong don ORD-0001 sang co 40 hoac 41.",
            {"intent": "exchange_request", "order_number": "ORD-0001"},
        ),
        (
            "Vui lòng hoàn tiền cho đơn ORD-0001.",
            "Vui long hoan tien cho don ORD-0001.",
            {"intent": "refund_request", "order_number": "ORD-0001"},
        ),
        (
            "Đừng tạo phiếu hỗ trợ cho tôi.",
            "Dung tao phieu ho tro cho toi.",
            {"intent": "unknown"},
        ),
    ],
    ids=[
        "order_lookup", "stock_lookup", "policy_question", "create_ticket",
        "exchange_request", "refund_request", "unknown",
    ],
)
@pytest.mark.parametrize("accented", [True, False], ids=["accented", "unaccented"])
def test_vietnamese_intent_prompt_and_retry(monkeypatch, with_accents, without_accents, expected, accented):
    message = with_accents if accented else without_accents
    request = Mock(side_effect=["JSON lỗi", json.dumps(expected)])
    monkeypatch.setattr(intent, "request_text", request)

    result = intent.extract_intent(message)

    assert result.model_dump(exclude_none=True) == expected
    user_message = {"role": "user", "content": message}
    assert request.call_args_list == [
        call([{"role": "system", "content": intent.SYSTEM_PROMPT}, user_message], intent.ENV_FILE),
        call([{"role": "system", "content": intent.RETRY_PROMPT}, user_message], intent.ENV_FILE),
    ]
    assert "tiếng Việt có dấu và không dấu" in intent.SYSTEM_PROMPT
    assert "Phản hồi trước không hợp lệ." in intent.RETRY_PROMPT


@pytest.mark.parametrize(
    "content",
    [
        None,
        "invalid JSON",
        "{}",
        '{"intent":"approve_refund"}',
        '{"intent":"order_lookup","order_number":"1234"}',
        '{"intent":"order_lookup","phone_number":12025550100}',
        '{"intent":"order_lookup","phone_number":"+123"}',
        '{"intent":"stock_lookup","product_id":"INVALID"}',
        '{"intent":"stock_lookup","product_name":" "}',
        '{"intent":"stock_lookup","size":"40"}',
        '{"intent":"stock_lookup","size":0}',
        '{"intent":"refund_request","approved":true}',
    ],
)
def test_extractor_rejects_invalid_model_output(monkeypatch, content):
    request = Mock(return_value=content)
    monkeypatch.setattr(intent, "request_text", request)

    with pytest.raises(ValidationError):
        intent.extract_intent("Fictional customer request")

    assert request.call_count == 3


@pytest.mark.parametrize("failures", [1, 2])
def test_extractor_recovers_after_schema_failure(monkeypatch, failures):
    invalid_replies = ["mock-private-output", '{"intent":"stock_lookup","size":"40"}']
    request = Mock(side_effect=[*invalid_replies[:failures], '{"intent":"stock_lookup","size":40}'])
    monkeypatch.setattr(intent, "request_text", request)
    message = "Do you have size 40?"

    result = intent.extract_intent(message)

    assert result.intent == "stock_lookup"
    assert result.size == 40
    assert request.call_count == failures + 1
    for call in request.call_args_list[1:]:
        messages, _ = call.args
        assert messages[-1] == {"role": "user", "content": message}
        assert messages[0]["content"] != request.call_args_list[0].args[0][0]["content"]
        assert all(reply not in str(messages) for reply in invalid_replies)


@pytest.mark.parametrize("prior_replies", [[], ["invalid JSON"]])
def test_extractor_stops_on_provider_error(monkeypatch, prior_replies):
    error = LLMError("The LLM provider could not be reached.")
    request = Mock(side_effect=[*prior_replies, error])
    monkeypatch.setattr(intent, "request_text", request)

    with pytest.raises(LLMError) as raised:
        intent.extract_intent("Fictional customer request")

    assert raised.value is error
    assert request.call_count == len(prior_replies) + 1
