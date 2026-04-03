"""Keyword and section-title based retrieval (no embeddings)."""

from __future__ import annotations

import re
from typing import Iterable

from models import Chunk, RetrievalResult

# Light English stopwords to reduce noise in overlap scoring
_STOPWORDS = frozenset(
    """
    a an the and or but if in on at to for of as is was are were been be
    it its this that these those with from by not no yes so than then into
    about over after before between both each few more most other some such
    what which who whom whose will would could should may might must can
    do does did doing done have has had having
    """.split()
)


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[A-Za-z0-9]+", text.lower())
    return {w for w in words if w not in _STOPWORDS and len(w) > 1}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def _section_boost(query_toks: set[str], chunk: Chunk) -> float:
    title = f"{chunk.section_title} {chunk.heading_path or ''}"
    path = chunk.heading_path or ""
    title_toks = _tokens(title) | _tokens(path)
    if not title_toks:
        return 0.0
    # Overlap between query and section title (weighted)
    inter = len(query_toks & title_toks)
    if inter == 0:
        return 0.0
    return min(1.0, 0.15 + 0.1 * inter)


def _score_chunk(query: str, chunk: Chunk) -> tuple[float, str]:
    q_toks = _tokens(query)
    c_toks = _tokens(chunk.text + " " + chunk.section_title)
    jac = _jaccard(q_toks, c_toks)
    boost = _section_boost(q_toks, chunk)
    # Normalize: primary signal is Jaccard on content; add bounded title boost
    score = min(1.0, jac + boost)
    reason_parts = []
    if jac > 0:
        reason_parts.append(f"keyword_overlap≈{jac:.2f}")
    if boost > 0:
        reason_parts.append("section_title_match")
    reason = "; ".join(reason_parts) if reason_parts else "weak_match"
    return score, reason


def retrieve(
    query: str,
    chunks: Iterable[Chunk],
    top_k: int,
) -> list[RetrievalResult]:
    """
    Rank chunks by keyword overlap with query plus section-title relevance.

    Returns up to ``top_k`` results sorted by descending score.
    """

    chunk_list = list(chunks)
    ranked: list[RetrievalResult] = []
    for ch in chunk_list:
        score, reason = _score_chunk(query, ch)
        ranked.append(
            RetrievalResult(chunk=ch, score=score, match_reason=reason)
        )

    ranked.sort(key=lambda r: (-r.score, r.chunk.order_index))
    top = ranked[:top_k]
    if top and max(r.score for r in top) < 1e-6 and top_k > 0:
        # Fallback: early-document chunks often contain abstract / intro context
        chunk_list.sort(key=lambda c: c.order_index)
        return [
            RetrievalResult(
                chunk=ch,
                score=0.0,
                match_reason="fallback_early_sections",
            )
            for ch in chunk_list[:top_k]
        ]
    return top
