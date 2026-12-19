"""Measure and save policy retrieval Recall@3 on the golden set."""

import json
from hashlib import sha256
from pathlib import Path

from src.rag.retriever import retrieve_policy

GOLDEN_SET = Path(__file__).with_name("golden_set_vi.json")
REPORT = Path(__file__).resolve().parents[1] / "runs" / "hd-v08-recall-vi.json"
K = 3


def measure_recall(retriever: str = "TF-IDF + cosine similarity") -> dict[str, object]:
    source = GOLDEN_SET.read_bytes()
    questions = json.loads(source)
    results = []
    for case in questions:
        passages = retrieve_policy(case["question"])[:K]
        retrieved = [passage.citation_id for passage in passages]
        results.append({**case, "retrieved": retrieved, "hit": case["reference"] in retrieved})

    hits = sum(result["hit"] for result in results)
    total = len(results)
    return {
        "golden_set": GOLDEN_SET.name,
        "golden_set_sha256": sha256(source).hexdigest(),
        "retriever": retriever,
        "k": K,
        "hits": hits,
        "total": total,
        "recall_at_3": hits / total,
        "results": results,
    }


def main() -> None:
    report = measure_recall()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Recall@3: {report['recall_at_3']:.1%} ({report['hits']}/{report['total']})")
    print(f"Đã lưu báo cáo tại {REPORT}")


if __name__ == "__main__":
    main()
