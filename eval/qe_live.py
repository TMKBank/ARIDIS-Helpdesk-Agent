"""Chạy riêng 30 lượt nghiệp vụ với TF-IDF và mở rộng truy vấn."""

import json
from hashlib import sha256
from urllib.parse import urlsplit

from dotenv import dotenv_values

from eval.qe_holdout import OUT, ROOT, rank, save
from eval.run import run_suite
from src.llm import ENV_FILE
from src.rag.query_expansion import expand_query
from src.rag.retriever import policy_ranking


def main():
    settings = dotenv_values(ENV_FILE, encoding="utf-8-sig", interpolate=False)
    url = urlsplit(settings["API_BASE_URL"])
    if (url.scheme, url.netloc, settings["HELPDESK_MODEL"]) != ("https", "api-fit.hcmus.edu.vn", "Qwen-27B"):
        raise ValueError("Máy chủ hoặc mô hình khác cấu hình đã xác nhận.")
    controls = json.loads((ROOT / "runs/baseline/frozen-inputs.json").read_bytes())["sha256"]
    controls.update(json.loads((OUT / "retrieval.json").read_bytes())["sha256"])
    changed = {}
    for name, digest in controls.items():
        current = sha256((ROOT / name).read_bytes()).hexdigest()
        if current == digest:
            continue
        if name in {"eval/run.py", "eval/recall.py", "src/rag/retriever.py"}:
            changed[name] = current
        else:
            raise ValueError(f"Tệp đã thay đổi: {name}")
    from eval.recall import measure_recall
    if measure_recall()["results"] != json.loads((ROOT / "runs/baseline/recall-at-3.json").read_bytes())["results"]:
        raise ValueError("Không tái hiện được thứ hạng gốc.")
    counts = {"searches": 0, "expanded": 0}

    def observed(query, directory):
        counts["searches"] += 1
        counts["expanded"] += int(expand_query(query) != query)
        return rank(query, directory)

    target = OUT / "live"
    with policy_ranking(observed):
        summary = run_suite(3, "baseline", target)
    path = target / "configuration.json"
    config = json.loads(path.read_bytes())
    config.update(variant="qe", retriever="TF-IDF + Query Expansion", provider_host=url.hostname,
                  changed_modules_sha256=changed,
                  qe_sha256=controls["src/rag/query_expansion.py"], **counts)
    save(path, config)
    print(summary, counts)


if __name__ == "__main__":
    main()
