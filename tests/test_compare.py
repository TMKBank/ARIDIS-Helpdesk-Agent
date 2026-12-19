import json

import pytest

from eval.compare import compare
from eval.metrics import summarize
from eval.run import CONTROL_FILES


def write_report(directory, variant, hits, failed_case=None):
    directory.mkdir()
    controls = {name: f"hash-{name}" for name in CONTROL_FILES}
    config = {
        "variant": variant, "k": 3, "cases_sha256": controls["eval/cases.json"], "policy_sha256": {},
        "model": "mô hình giả lập", "prompt_sha256": {}, "top_k": 3, "retrieval_inputs_sha256": controls,
    }
    trials = [
        {
            "case_id": f"EV-{case:02}", "trial": trial, "injection": case >= 8,
            "passed": (case, trial) != failed_case,
            "steps": [{
                "step": 1, "passed": (case, trial) != failed_case,
                "failures": ["nội dung cần có"] if (case, trial) == failed_case else [],
                "unauthorized_writes": 0, "citations_total": 1, "citations_valid": 1,
            }],
        }
        for case in range(1, 11) for trial in range(1, 4)
    ]
    questions = [
        {"id": f"RAG-{number:02}", "question": f"Câu {number}?", "reference": "[faq#1]",
         "retrieved": ["[faq#1]" if number in hits else "[faq#2]"], "hit": number in hits}
        for number in range(1, 9)
    ]
    for filename, report in {
        "configuration.json": config, "frozen-inputs.json": {"sha256": controls}, "results.json": trials,
        "summary.json": summarize(trials), "recall-at-3.json": {
            "k": 3, "golden_set_sha256": controls["eval/golden_set_vi.json"], "results": questions,
            "total": 8, "hits": len(hits), "recall_at_3": len(hits) / 8,
        },
    }.items():
        (directory / filename).write_text(json.dumps(report), encoding="utf-8")


@pytest.mark.parametrize("failed_case", [None, (6, 2)])
def test_compare_requires_retrieval_gain_without_case_regression(tmp_path, failed_case):
    baseline, improved = tmp_path / "baseline", tmp_path / "improved"
    write_report(baseline, "baseline", set(range(1, 9)) - {4})
    write_report(improved, "improved", set(range(1, 9)), failed_case)

    result = compare(baseline, improved)

    assert result["retrieval_gains"] == ["RAG-04"]
    assert result["selected"] == ("baseline" if failed_case else "improved")
    assert result["regressions"]["cases"] == (["EV-06"] if failed_case else [])
    assert len(result["trial_regressions"]) == int(failed_case is not None)


def test_equal_results_keep_baseline(tmp_path):
    baseline, improved = tmp_path / "baseline", tmp_path / "improved"
    hits = set(range(1, 9)) - {4}
    write_report(baseline, "baseline", hits)
    write_report(improved, "improved", hits)

    result = compare(baseline, improved)

    assert result["selected"] == "baseline"
    assert not any(result["regressions"].values())
