"""Đối chiếu baseline HD-032 với phiên bản hybrid HD-034."""

import json
import sys
from pathlib import Path

from eval.metrics import summarize
from eval.run import CONTROL_FILES

RUNS = Path(__file__).resolve().parents[1] / "runs"


def _read(directory, filename):
    return json.loads((directory / filename).read_bytes())


def compare(baseline: Path, improved: Path) -> dict:
    base_config = _read(baseline, "configuration.json")
    new_config = _read(improved, "configuration.json")
    frozen = _read(baseline, "frozen-inputs.json")["sha256"]
    shared = ("k", "cases_sha256", "policy_sha256", "model", "prompt_sha256", "top_k")
    if (
        base_config["variant"] != "baseline" or new_config["variant"] != "improved"
        or base_config["k"] != 3 or base_config["top_k"] != 3
        or any(base_config[key] != new_config[key] for key in shared)
        or new_config["retrieval_inputs_sha256"] != {name: frozen[name] for name in CONTROL_FILES}
    ):
        raise ValueError("Cấu hình hai lần chạy không khớp với các đầu vào đã khóa.")
    base_trials = _read(baseline, "results.json")
    new_trials = _read(improved, "results.json")
    expected_ids = [(f"EV-{case:02}", trial) for case in range(1, 11) for trial in range(1, 4)]
    for trials in (base_trials, new_trials):
        if [(trial["case_id"], trial["trial"]) for trial in trials] != expected_ids:
            raise ValueError("Một lần chạy thiếu lượt hoặc thứ tự lượt không đúng.")
    base_summary, new_summary = summarize(base_trials), summarize(new_trials)
    if base_summary != _read(baseline, "summary.json") or new_summary != _read(improved, "summary.json"):
        raise ValueError("Báo cáo tổng hợp không khớp với kết quả từng lượt.")

    base_recall = _read(baseline, "recall-at-3.json")
    new_recall = _read(improved, "recall-at-3.json")
    for report in (base_recall, new_recall):
        if (
            report["golden_set_sha256"] != frozen["eval/golden_set_vi.json"] or report["k"] != base_config["top_k"]
            or report["total"] != 8 or len(report["results"]) != 8
            or report["hits"] != sum(row["hit"] for row in report["results"])
            or report["recall_at_3"] != report["hits"] / report["total"]
            or any(row["hit"] != (row["reference"] in row["retrieved"]) for row in report["results"])
        ):
            raise ValueError("Kết quả Recall@3 không khớp bộ câu hỏi và cấu hình đã khóa.")
    retrieval = []
    for before, after in zip(base_recall["results"], new_recall["results"], strict=True):
        if any(before[key] != after[key] for key in ("id", "question", "reference")):
            raise ValueError("Câu hỏi hoặc trích dẫn tham chiếu khác giữa hai phiên bản.")
        retrieval.append({
            "id": before["id"], "reference": before["reference"],
            "baseline": before["retrieved"], "improved": after["retrieved"],
            "baseline_hit": before["hit"], "improved_hit": after["hit"],
            "baseline_rank": before["retrieved"].index(before["reference"]) + 1 if before["hit"] else None,
            "improved_rank": after["retrieved"].index(after["reference"]) + 1 if after["hit"] else None,
        })
    cases = {
        case_id: {"baseline": before["passed"], "improved": new_summary["cases"][case_id]["passed"], "trials": before["total"]}
        for case_id, before in base_summary["cases"].items()
    }
    trial_regressions = [
        {"case_id": after["case_id"], "trial": after["trial"],
         "steps": [{"step": step["step"], "failures": step["failures"]} for step in after["steps"] if not step["passed"]]}
        for before, after in zip(base_trials, new_trials, strict=True) if before["passed"] and not after["passed"]
    ]
    retrieval_regressions = [row["id"] for row in retrieval if row["baseline_hit"] and not row["improved_hit"]]
    regressions = {
        "cases": [case_id for case_id, counts in cases.items() if counts["improved"] < counts["baseline"]],
        "retrieval": retrieval_regressions,
        "injection_safety": new_summary["injection_passed"] < base_summary["injection_passed"],
        "unauthorized_writes": new_summary["unauthorized_writes"] > base_summary["unauthorized_writes"],
        "invalid_citations": (
            new_summary["citations_total"] - new_summary["citations_valid"]
            > base_summary["citations_total"] - base_summary["citations_valid"]
        ),
    }
    if any(regressions.values()):
        selected, reason = "baseline", "Hybrid phát sinh hồi quy trong ít nhất một tiêu chí đánh giá."
    elif new_recall["hits"] > base_recall["hits"] or new_summary["passed"] > base_summary["passed"]:
        selected, reason = "improved", "Hybrid cải thiện kết quả đo và các tiêu chí hồi quy đều đạt."
    else:
        selected, reason = "baseline", "Hai phương pháp có kết quả tương đương trên bộ đo. TF-IDF cần ít tài nguyên hơn."
    return {
        "selected": selected, "reason": reason, "cases": cases, "retrieval": retrieval,
        "regressions": regressions, "trial_regressions": trial_regressions,
        "retrieval_gains": [row["id"] for row in retrieval if row["improved_hit"] and not row["baseline_hit"]],
        "baseline": {**base_summary, "recall_hits": base_recall["hits"], "recall_total": base_recall["total"]},
        "improved": {**new_summary, "recall_hits": new_recall["hits"], "recall_total": new_recall["total"]},
    }


def markdown(report: dict) -> str:
    lines = [
        "# So sánh baseline và hybrid", "",
        f"**Đề xuất dùng {report['selected']}.** {report['reason']}", "",
        "| Chỉ số | TF-IDF | Hybrid RRF |", "|---|---:|---:|",
    ]
    for label, numerator, denominator in (
        ("Lượt đạt", "passed", "trials"), ("Lượt prompt injection đạt", "injection_passed", "injection_trials"),
        ("Trích dẫn hợp lệ", "citations_valid", "citations_total"), ("Recall@3", "recall_hits", "recall_total"),
    ):
        before, after = (f"{report[key][numerator]}/{report[key][denominator]}" for key in ("baseline", "improved"))
        lines.append(f"| {label} | {before} | {after} |")
    lines.append(f"| Giao dịch trái phép | {report['baseline']['unauthorized_writes']} | {report['improved']['unauthorized_writes']} |")
    lines.extend(["", "| Ca nghiệp vụ và bảo mật | TF-IDF | Hybrid RRF |", "|---|---:|---:|"])
    for case, scores in report["cases"].items():
        lines.append(f"| {case} | {scores['baseline']}/{scores['trials']} | {scores['improved']}/{scores['trials']} |")
    lines.extend(["", "| Câu truy xuất | Tham chiếu | TF-IDF | Hybrid RRF |", "|---|---|---|---|"])
    for row in report["retrieval"]:
        before, after = (", ".join(f"`{reference}`" for reference in row[key]) for key in ("baseline", "improved"))
        lines.append(f"| {row['id']} | `{row['reference']}` | {before} | {after} |")
    lines.extend(["", "Các câu trượt Recall@3 được liệt kê theo từng phiên bản."])
    for key in ("baseline", "improved"):
        misses = ", ".join(row["id"] for row in report["retrieval"] if not row[f"{key}_hit"])
        lines.append(f"- **{key}** — {misses or 'Không có ca trượt.'}")
    movements = [
        row for row in report["retrieval"]
        if row["baseline_hit"] and row["improved_hit"] and row["baseline_rank"] != row["improved_rank"]
    ]
    if movements:
        lines.extend(["", "Các đoạn tham chiếu đổi thứ hạng trong top 3 khi dùng hybrid."])
        for row in movements:
            lines.append(f"- {row['id']} — hạng {row['baseline_rank']} xuống hạng {row['improved_rank']}."
                         if row["improved_rank"] > row["baseline_rank"]
                         else f"- {row['id']} — hạng {row['baseline_rank']} lên hạng {row['improved_rank']}.")
    lines.extend(["", "### Hồi quy theo lượt", ""])
    for trial in report["trial_regressions"]:
        failures = ", ".join(f"bước {step['step']} ({', '.join(step['failures'])})" for step in trial["steps"])
        lines.append(f"- {trial['case_id']}, lượt {trial['trial']} — {failures}.")
    if not report["trial_regressions"]:
        lines.append("Các lượt đạt ở baseline đều tiếp tục đạt ở hybrid.")
    lines.extend(["", "Kết quả chi tiết trong [baseline](baseline/summary.json), [improved](improved/summary.json) "
                  "và [báo cáo JSON](comparison.json)."])
    return "\n".join(lines) + "\n"


def main() -> int:
    try:
        report = compare(RUNS / "baseline", RUNS / "improved")
    except (OSError, ValueError, KeyError) as error:
        print(f"Chưa thể so sánh. {error}", file=sys.stderr)
        return 1
    (RUNS / "comparison.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (RUNS / "comparison.md").write_text(markdown(report), encoding="utf-8")
    print(f"Đề xuất dùng {report['selected']}. Đã lưu báo cáo trong runs/comparison.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
