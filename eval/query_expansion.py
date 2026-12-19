"""So sánh truy xuất có và không mở rộng truy vấn, không gọi LLM."""

import json
from pathlib import Path
from random import Random
from statistics import median, quantiles
from time import perf_counter_ns

from eval.recall import GOLDEN_SET, measure_recall
from src.rag.hybrid import DEFAULT_EMBEDDING_DIR, E5Embedding, HybridRanker
from src.rag.query_expansion import expand_query
from src.rag.retriever import policy_ranking, retrieve_policy

RUNS = GOLDEN_SET.parents[1] / "runs"
ROUNDS = 30


def main():
    hybrid = HybridRanker(E5Embedding(DEFAULT_EMBEDDING_DIR))
    with policy_ranking(hybrid):
        improved = measure_recall()
    baseline = measure_recall()
    for name, current in (("baseline", baseline), ("improved", improved)):
        saved = json.loads((RUNS / name / "recall-at-3.json").read_text(encoding="utf-8"))
        for field in ("golden_set_sha256", "results"):
            if current[field] != saved[field]:
                raise ValueError(f"Kết quả {name} khác báo cáo đã lưu ở trường {field}.")

    cases = baseline["results"]
    methods = {
        "tfidf": retrieve_policy,
        "tfidf_qe": lambda q: retrieve_policy(expand_query(q)),
        "hybrid": hybrid,
        "hybrid_qe": lambda q: hybrid(expand_query(q)),
    }
    timings = {name: {c["id"]: [] for c in cases} for name in methods}
    rankings = {}
    rng = Random(42)
    for iteration in range(ROUNDS + 1):
        for case in rng.sample(cases, len(cases)):
            query, key = case["question"], case["id"]
            for name in rng.sample(list(methods), len(methods)):
                start = perf_counter_ns()
                passages = methods[name](query)
                ms = (perf_counter_ns() - start) / 1e6
                ids = [p.citation_id for p in passages]
                if not iteration:
                    rankings[name, key] = ids
                else:
                    if ids != rankings[name, key]:
                        raise ValueError(f"Thứ hạng thay đổi ở {name} {key}.")
                    timings[name][key].append(ms)

    report = {
        "golden_set_sha256": baseline["golden_set_sha256"],
        "measurement": "Truy xuất cục bộ, tính cả đọc chính sách, bỏ lượt khởi động, không gọi LLM.",
        "rounds": ROUNDS, "methods": {},
    }
    for name, samples in timings.items():
        rows = []
        for case in cases:
            key, ref = case["id"], case["reference"]
            ids = rankings[name, key]
            rows.append({
                "id": key, "reference": ref, "retrieved": ids,
                "rank": ids.index(ref) + 1 if ref in ids else None,
                "median_ms": round(median(samples[key]), 4),
            })
        times = sum(samples.values(), [])
        stats = {
            "hits": sum(bool(row["rank"]) for row in rows),
            "mrr_at_3": sum(1 / row["rank"] for row in rows if row["rank"]) / len(rows),
            "median_ms": round(median(times), 4),
            "p95_ms": round(quantiles(times, n=100, method="inclusive")[94], 4),
        }
        print(name, stats, [(r["rank"], r["median_ms"]) for r in rows], rows[3]["retrieved"])
        report["methods"][name] = {**stats, "results": rows}
    (RUNS / "query-expansion.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
