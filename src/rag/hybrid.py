"""Truy xuất kết hợp TF-IDF và embedding E5 chạy cục bộ."""

from hashlib import file_digest
from pathlib import Path

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from src.rag.retriever import DEFAULT_POLICY_DIR, TOP_K, PolicyPassage, lexical_ranking, load_policy_passages
from src.text import fold_vietnamese

MODEL_REPO = "Xenova/multilingual-e5-small"
MODEL_REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
MODEL_HASHES = {
    "model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}
DEFAULT_EMBEDDING_DIR = Path(__file__).resolve().parents[2] / ".local" / "multilingual-e5-small"
CANDIDATES = 6
RRF_K = 60
RETRIEVER = "TF-IDF + multilingual-e5-small + RRF"


def reciprocal_rank_fusion(lexical: list[int], dense: list[int]) -> list[int]:
    scores: dict[int, float] = {}
    for ranking in (lexical, dense):
        for rank, position in enumerate(ranking, 1):
            scores[position] = scores.get(position, 0.0) + 1 / (RRF_K + rank)
    # Thứ tự chèn giữ thứ hạng từ khóa trước khi hai điểm RRF bằng nhau.
    return sorted(scores, key=scores.__getitem__, reverse=True)


class E5Embedding:
    def __init__(self, directory: Path):
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError:
            raise ValueError("Cài đặt requirements-hybrid.txt để chạy truy xuất kết hợp.") from None
        for filename, expected in MODEL_HASHES.items():
            path = directory / filename
            if not path.is_file():
                raise ValueError(f"Thiếu tệp mô hình embedding {filename} trong {directory}.")
            with path.open("rb") as stream:
                if file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(f"Tệp mô hình {filename} không khớp SHA-256 đã công bố.")
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        self.tokenizer.enable_truncation(max_length=512)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            str(directory / "model_quantized.onnx"), sess_options=options, providers=["CPUExecutionProvider"],
        )

    def __call__(self, prefix: str, texts: list[str]) -> np.ndarray:
        encoded = self.tokenizer.encode_batch([f"{prefix}: {fold_vietnamese(text)}" for text in texts])
        inputs = {
            "input_ids": np.asarray([item.ids for item in encoded], dtype=np.int64),
            "attention_mask": np.asarray([item.attention_mask for item in encoded], dtype=np.int64),
            "token_type_ids": np.asarray([item.type_ids for item in encoded], dtype=np.int64),
        }
        hidden = self.session.run(["last_hidden_state"], {field.name: inputs[field.name] for field in self.session.get_inputs()})[0]
        mask = inputs["attention_mask"][..., None]
        return (hidden * mask).sum(axis=1) / mask.sum(axis=1)


class HybridRanker:
    def __init__(self, encode):
        self.encode = encode
        self._corpus: tuple[list[str], np.ndarray] | None = None

    def __call__(self, query: str, policy_dir: Path = DEFAULT_POLICY_DIR) -> list[PolicyPassage]:
        passages = load_policy_passages(policy_dir)
        texts = [f"{passage.heading}\n{passage.text}" for passage in passages]
        if self._corpus is None or self._corpus[0] != texts:
            self._corpus = texts, self.encode("passage", texts)
        scores = cosine_similarity(self.encode("query", [query]), self._corpus[1])[0]
        dense = sorted(range(len(texts)), key=scores.__getitem__, reverse=True)[:CANDIDATES]
        lexical = lexical_ranking(query, texts, CANDIDATES)
        return [passages[position] for position in reciprocal_rank_fusion(lexical, dense)[:TOP_K]]
