"""Đánh giá riêng quy tắc mở rộng truy vấn đã chốt."""

import json
from hashlib import sha256
from pathlib import Path

from src.rag.query_expansion import expand_query
from src.rag.retriever import TOP_K, lexical_ranking, load_policy_passages

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs/qe-holdout"


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def rank(query, policy_dir):
    passages = load_policy_passages(policy_dir)
    texts = [f"{p.heading}\n{p.text}" for p in passages]
    return [passages[i] for i in lexical_ranking(expand_query(query), texts, TOP_K)]


def main():
    from src.rag.retriever import DEFAULT_POLICY_DIR, retrieve_policy

    frozen = {
        "eval/qe_holdout.json": "c8688c5b1b84432fb9c69434494753656d35eb3eb15c56179e81ceda5bc8b484",
        "src/rag/query_expansion.py": "dcec768394825e4e745605204328b7e7cb093c4bd1098722c59366571a6eaf1d",
    }
    for name, digest in frozen.items():
        if sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Tệp đã thay đổi: {name}")
    rows = []
    for key, ref, q in json.loads((ROOT / "eval/qe_holdout.json").read_bytes()):
        row = dict(id=key, reference=ref, question=q, expanded=expand_query(q) != q)
        for method, passages in (("baseline", retrieve_policy(q)), ("qe", rank(q, DEFAULT_POLICY_DIR))):
            ids = [p.citation_id for p in passages]
            row[method] = ids
            row[method + "_rank"] = ids.index(ref) + 1 if ref in ids else None
        rows.append(row)
        print(key, row["expanded"], row["baseline_rank"], row["qe_rank"])
    summary = {}
    for group in ("A", "B", ""):
        subset = [r for r in rows if r["id"].startswith(group)]
        stats = dict(total=len(subset), expanded=sum(r["expanded"] for r in subset))
        for method in ("baseline", "qe"):
            ranks = [r[method + "_rank"] for r in subset]
            stats[method] = dict(hits=sum(bool(i) for i in ranks), top1=ranks.count(1),
                                 mrr3=sum(1/i for i in ranks if i)/len(ranks))
        summary[group or "all"] = stats
    print(summary)
    OUT.mkdir(exist_ok=True)
    save(OUT / "retrieval.json", dict(sha256=frozen, summary=summary, results=rows))


if __name__ == "__main__":
    main()
