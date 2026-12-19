import json
from unittest.mock import Mock
from uuid import uuid4

import pytest

from eval.metrics import CITATION
from src.rag import citations
from src.rag.retriever import PolicyPassage, load_policy_passages, retrieve_policy, search_policy
from src.run_log import RunLog


def citation_cases():
    passages = load_policy_passages()
    for index, passage in enumerate(passages):
        key = passage.citation_id
        bare = key[1:-1]
        text = citations.policy_sentences([passage])[key][0]
        other = passages[index - 1].citation_id[1:-1]
        for label, citation_id, claim, accepted in [
            ("dung", key, text, True),
            ("thieu-hai-ngoac", bare, text, True),
            ("thieu-ngoac-mo", bare + "]", text, False),
            ("thieu-ngoac-dong", "[" + bare, text, False),
            ("ma-khong-ton-tai", "abc#999", text, False),
            ("sai-nguon", other, text, False),
            ("sai-noi-dung", bare, text + "!", False),
        ]:
            expected = f"{text} {key}" if accepted else None
            yield pytest.param(passage, citation_id, claim, expected, id=f"{bare}-{label}")


@pytest.mark.parametrize("passage,citation_id,claim,expected", list(citation_cases()))
def test_policy_citation_regression(monkeypatch, tmp_path, passage, citation_id, claim, expected):
    payload = {"claims": [{"text": claim, "citation_id": citation_id}]}
    request = Mock(return_value=json.dumps(payload))
    monkeypatch.setattr(citations, "request_text", request)

    answer = citations.answer_policy(passage.heading, [passage], tmp_path / ".env")

    request.assert_called_once()
    assert answer == expected
    if expected is not None:
        assert CITATION.findall(answer) == [passage.citation_id]


def test_policy_answer_recovers_on_the_last_schema_retry(monkeypatch, tmp_path):
    text = "Bạn cần gửi yêu cầu trả hàng trong vòng 14 ngày kể từ ngày giao hàng."
    passage = PolicyPassage(citation_id="[return#1]", heading="Thời hạn trả hàng", text=text)
    request = Mock(side_effect=[
        "Phản hồi sai định dạng",
        json.dumps({"claims": [{"text": text}]}),
        json.dumps({"claims": [{"text": text, "citation_id": "[return#1]"}]}),
    ])
    monkeypatch.setattr(citations, "request_text", request)

    answer = citations.answer_policy("Tôi có bao lâu để trả hàng?", [passage], tmp_path / ".env")

    assert answer == f"{text} [return#1]"
    assert request.call_count == 3
    messages = [call.args[0] for call in request.call_args_list]
    assert [message[0]["content"] for message in messages] == [
        citations.SYSTEM_PROMPT, citations.RETRY_PROMPT, citations.RETRY_PROMPT,
    ]
    assert messages[0][1] == messages[1][1] == messages[2][1]


def test_claim_must_match_the_cited_passage_even_when_both_passages_are_retrieved(monkeypatch, tmp_path):
    window = "Bạn cần gửi yêu cầu trả hàng trong vòng 14 ngày kể từ ngày giao hàng."
    payment = "ARIDIS hoàn tiền qua phương thức thanh toán ban đầu của đơn hàng."
    passages = [
        PolicyPassage(citation_id="[return#1]", heading="Thời hạn trả hàng", text=window),
        PolicyPassage(citation_id="[refund#2]", heading="Phương thức hoàn tiền", text=payment),
    ]
    request = Mock(return_value=json.dumps({"claims": [
        {"text": window, "citation_id": "[return#1]"},
        {"text": window, "citation_id": "[refund#2]"},
    ]}))
    monkeypatch.setattr(citations, "request_text", request)

    assert citations.answer_policy("Hạn trả hàng và phương thức hoàn tiền là gì?", passages, tmp_path / ".env") is None
    request.assert_called_once()


def test_retrieves_ranked_policy_sections_with_stable_citations():
    passages = retrieve_policy("Thời gian hoàn tiền sau khi phê duyệt là bao nhiêu ngày làm việc?")
    citations = [passage.citation_id for passage in passages]

    assert len(set(citations)) == 3
    assert citations[0] == "[refund#1]"
    assert passages[0].heading == "Thời gian hoàn tiền"
    assert "phương thức thanh toán ban đầu" not in passages[0].text
    assert retrieve_policy("Cách chọn cỡ giày")[0].citation_id == "[faq#1]"


@pytest.mark.parametrize(
    ("accented", "unaccented", "expected_citation", "expected_text"),
    [
        ("Đổi cỡ giày trong vòng bao nhiêu ngày?", "Doi co giay trong vong bao nhieu ngay?", "[return#1]", "14 ngày"),
        ("Thời gian hoàn tiền", "Thoi gian hoan tien", "[refund#1]", "5–10 ngày làm việc"),
    ],
)
def test_diacritics_do_not_change_ranking_or_passage_text(accented, unaccented, expected_citation, expected_text):
    ranked = retrieve_policy(accented)

    assert retrieve_policy(unaccented) == ranked
    assert ranked[0].citation_id == expected_citation
    assert expected_text in ranked[0].text


def test_limits_sources_and_ranks_ties_deterministically(tmp_path):
    for document in ("faq", "refund", "return", "shipping", "warranty"):
        (tmp_path / f"{document}.md").write_text(
            "# privatepreamble\n\n## 7. Matching topic\n\nShared evidence.\n", encoding="utf-8"
        )
    (tmp_path / "orders.md").write_text("## 1. Private order\n\nprivateorder\n", encoding="utf-8")

    assert [passage.citation_id for passage in retrieve_policy("shared", policy_dir=tmp_path)] == [
        "[faq#7]", "[refund#7]", "[return#7]",
    ]
    assert retrieve_policy("privateorder privatepreamble", policy_dir=tmp_path) == []


def test_policy_tool_validates_and_audits_success_and_failures(tmp_path):
    run_log = RunLog(str(uuid4()), tmp_path / "runs")
    assert search_policy({"query": " thời gian hoàn tiền "}, run_log).ok
    assert search_policy({"query": "fictional-secret-token"}, run_log).model_dump() == {
        "ok": True, "data": {"passages": []},
    }
    for arguments in ({"query": "  "}, {"query": "refund", "policy_dir": "orders"}):
        result = search_policy(arguments, run_log).model_dump()
        assert result["ok"] is False
        assert result["error"] == "invalid_input"
        assert result["hint"]

    failure = search_policy({"query": "refund"}, run_log, policy_dir=tmp_path / "missing")
    assert failure.model_dump() == {
        "ok": False, "error": "tool_failure", "hint": "Vui lòng thử lại sau hoặc liên hệ bộ phận hỗ trợ.",
    }

    audit = (run_log.directory / "audit.jsonl").read_text(encoding="utf-8")
    records = [json.loads(line) for line in audit.splitlines()]
    assert [(record["tool"], record["run_id"], record["side_effect_level"]) for record in records] == [
        ("search_policy", run_log.run_id, 0)
    ] * 5
    assert [record["outcome"] for record in records] == [
        "success", "success", "invalid_input", "invalid_input", "exception",
    ]
    assert "fictional-secret-token" not in audit
