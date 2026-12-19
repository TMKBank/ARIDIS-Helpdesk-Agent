from unittest.mock import Mock

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from src.rag import hybrid
from src.rag.retriever import PolicyPassage, retrieve_policy, policy_ranking


def test_rrf_combines_both_rankings_with_stable_ties():
    assert hybrid.reciprocal_rank_fusion([2, 3, 1], [3, 1, 4]) == [3, 1, 2, 4]
    assert hybrid.reciprocal_rank_fusion([3, 2], [2, 3]) == [3, 2]


def test_hybrid_keeps_three_original_passages_and_reuses_corpus_embeddings(monkeypatch, tmp_path):
    passages = [
        PolicyPassage(citation_id=f"[faq#{index + 1}]", heading=f"Đoạn {index}", text="Câu tiếng Việt nguyên văn.")
        for index in range(7)
    ]
    monkeypatch.setattr(hybrid, "load_policy_passages", lambda _: passages)
    lexical = Mock(return_value=[4, 2, 1, 3, 5, 6])
    monkeypatch.setattr(hybrid, "lexical_ranking", lexical)
    vectors = np.array([[6 - i, i + 1] for i in range(7)])
    encode = Mock(side_effect=lambda prefix, texts: vectors if prefix == "passage" else np.array([[1, 0]]))
    ranker = hybrid.HybridRanker(encode)
    scores = cosine_similarity([[1, 0]], vectors)[0]
    dense = sorted(range(7), key=scores.__getitem__, reverse=True)[:6]
    expected = [passages[index] for index in hybrid.reciprocal_rank_fusion(lexical.return_value, dense)[:3]]

    with policy_ranking(ranker):
        assert retrieve_policy("Câu hỏi", policy_dir=tmp_path) == expected
        assert retrieve_policy("Câu khác", policy_dir=tmp_path) == expected

    assert [call.args[0] for call in encode.call_args_list] == ["passage", "query", "query"]
    assert lexical.call_args.args[2] == 6
    assert retrieve_policy("Thời gian hoàn tiền")[0].citation_id == "[refund#1]"
