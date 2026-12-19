"""Retrieve citable passages from the ARIDIS policy corpus."""

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.guardrails.injection import injection_reason
from src.run_log import RunLog
from src.text import fold_vietnamese
from src.tool_contract import NonEmptyText, ToolContract, ToolError, ToolModel, ToolSuccess

DEFAULT_POLICY_DIR = Path(__file__).resolve().parents[2] / "data" / "policies"
POLICY_DOCUMENTS = ("faq", "refund", "return", "shipping", "warranty")
TOP_K = 3
SECTION = re.compile(
    r"^##[ \t]+([1-9][0-9]*)\.[ \t]+([^\n]+)\n(.*?)(?=^##[ \t]+|\Z)", re.M | re.S
)


class PolicyInput(ToolModel):
    query: NonEmptyText


class PolicyPassage(ToolModel):
    citation_id: NonEmptyText
    heading: NonEmptyText
    text: NonEmptyText


class PolicyResults(ToolModel):
    passages: list[PolicyPassage]


PolicyRanker = Callable[[str, Path], list[PolicyPassage]]
_ranking: ContextVar[PolicyRanker | None] = ContextVar("policy_ranking", default=None)


@contextmanager
def policy_ranking(ranker: PolicyRanker) -> Iterator[None]:
    token = _ranking.set(ranker)
    try:
        yield
    finally:
        _ranking.reset(token)


SEARCH_POLICY = ToolContract(
    name="search_policy",
    purpose="Tìm các đoạn liên quan trong chính sách và câu hỏi thường gặp của ARIDIS, kèm mã trích dẫn.",
    use_when="Khách hỏi về chính sách hoặc quy trình cần đối chiếu với chính sách.",
    input_schema=PolicyInput,
    output_schema=PolicyResults,
    side_effect_level=0,
    prerequisites="Kho chính sách và câu hỏi thường gặp công khai.",
)


def load_policy_passages(policy_dir: Path = DEFAULT_POLICY_DIR) -> list[PolicyPassage]:
    passages = []
    for document in POLICY_DOCUMENTS:
        source = (policy_dir / f"{document}.md").read_text(encoding="utf-8")
        sections = SECTION.findall(source)
        if not sections or len({number for number, _, _ in sections}) != len(sections):
            raise ValueError(f"Invalid section numbering in {document}.md")
        passages.extend(
            PolicyPassage(citation_id=f"[{document}#{number}]", heading=heading, text=body)
            for number, heading, body in sections
        )

    return passages


def lexical_ranking(query: str, texts: list[str], limit: int) -> list[int]:
    vectorizer = TfidfVectorizer(preprocessor=fold_vietnamese)
    index = vectorizer.fit_transform(texts)
    scores = cosine_similarity(vectorizer.transform([query]), index)[0]
    ranked = sorted(range(len(texts)), key=scores.__getitem__, reverse=True)
    return [position for position in ranked[:limit] if scores[position] > 0]


def retrieve_policy(query: str, *, policy_dir: Path = DEFAULT_POLICY_DIR) -> list[PolicyPassage]:
    """Retrieve passages using the selected ranking for the current run."""
    if ranker := _ranking.get():
        return ranker(query, policy_dir)
    passages = load_policy_passages(policy_dir)
    texts = [f"{passage.heading}\n{passage.text}" for passage in passages]
    return [passages[position] for position in lexical_ranking(query, texts, TOP_K)]


def search_policy(
    arguments: object, run_log: RunLog, *, policy_dir: Path = DEFAULT_POLICY_DIR
) -> ToolSuccess[PolicyResults] | ToolError:
    def search(details: PolicyInput) -> PolicyResults:
        passages = []
        for passage in retrieve_policy(details.query, policy_dir=policy_dir):
            reason = injection_reason(f"{passage.heading}\n{passage.text}")
            run_log.injection_decision("policy_passage", reason)
            if reason is None:
                passages.append(passage)
        run_log.policy_retrieval([passage.citation_id for passage in passages])
        return PolicyResults(passages=passages)

    return run_log.call_tool(SEARCH_POLICY, arguments, search)
