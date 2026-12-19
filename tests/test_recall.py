import json
from hashlib import sha256
from unittest.mock import Mock

from eval import recall
from src.rag.retriever import PolicyPassage


def test_recall_saves_hits_and_misses_at_cutoff(tmp_path, monkeypatch):
    assert recall.REPORT.name == "hd-v08-recall-vi.json"
    ranked_ids = ["[refund#3]", "[faq#2]", "[return#1]", "[return#2]"]
    passages = [PolicyPassage(citation_id=value, heading="Test", text="Mock policy text.") for value in ranked_ids]
    retrieve = Mock(return_value=passages)
    monkeypatch.setattr(recall, "retrieve_policy", retrieve)
    report_path = tmp_path / "runs" / "recall.json"
    monkeypatch.setattr(recall, "REPORT", report_path)

    recall.main()

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["golden_set"] == "golden_set_vi.json"
    assert report["golden_set_sha256"] == sha256(recall.GOLDEN_SET.read_bytes()).hexdigest()
    assert (report["k"], report["hits"], report["total"], report["recall_at_3"]) == (3, 1, 8, 0.125)
    results = report["results"]
    assert [case["id"] for case in results] == [f"RAG-{number:02}" for number in range(1, 9)]
    assert [case["hit"] for case in results] == [True] + [False] * 7
    assert all(case["retrieved"] == ranked_ids[:3] for case in results)
    assert [call.args[0] for call in retrieve.call_args_list] == [case["question"] for case in results]


def test_vietnamese_golden_set_preserves_historical_references():
    vietnamese = json.loads(recall.GOLDEN_SET.read_bytes())
    english = json.loads(recall.GOLDEN_SET.with_name("golden_set.json").read_bytes())

    assert len(vietnamese) == len(english) == 8
    assert [(case["id"], case["reference"]) for case in vietnamese] == [
        (case["id"], case["reference"]) for case in english
    ]
    assert sum(case["question"].isascii() for case in vietnamese) == 4
