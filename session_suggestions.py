"""Belgeye özgü önerilen sorular ve hızlı çıktı sırası (oturum oluşturulurken)."""

from __future__ import annotations

import json
import re
from typing import Any

from insight_engine import INSIGHT_GENERATORS, INSIGHT_RETRIEVAL_QUERIES
from llm_client import LLMClient, LLMServiceError
from models import Chunk

_DEFAULT_QUESTIONS = [
    "Bu çalışmanın ana katkısı nedir?",
    "Yöntem ve veri nasıl tanımlanmış?",
    "Ana bulgular ve sonuçlar nelerdir?",
    "Araştırma problemi veya hedefler nelerdir?",
    "Sonuç ve tartışmada neler vurgulanıyor?",
    "Sınırlılıklar veya gelecek çalışma önerileri nelerdir?",
]

_INSIGHT_IDS_DEFAULT = list(INSIGHT_GENERATORS.keys())


def _outline_from_chunks(chunks: list[Chunk], max_lines: int = 40) -> str:
    seen: set[str] = set()
    lines: list[str] = []
    for ch in chunks:
        t = (ch.section_title or "").strip()
        if not t or t in seen:
            continue
        seen.add(t)
        lines.append(f"- {t}")
        if len(lines) >= max_lines:
            break
    return "\n".join(lines) if lines else "(Başlık çıkarılamadı)"


def _excerpt_from_chunks(chunks: list[Chunk], max_chars: int = 4000) -> str:
    parts: list[str] = []
    n = 0
    for ch in chunks:
        if n >= max_chars:
            break
        piece = (ch.text or "").strip()
        if not piece:
            continue
        take = piece[: max_chars - n]
        parts.append(take)
        n += len(take)
    return "\n\n".join(parts) if parts else "(Metin yok)"


def _normalize_questions(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for x in raw:
        s = str(x).strip()
        if s and len(s) < 500:
            out.append(s)
    return out[:6]


def _normalize_insight_order(raw: Any) -> list[str] | None:
    if not isinstance(raw, list):
        return None
    valid = set(_INSIGHT_IDS_DEFAULT)
    got: list[str] = []
    for x in raw:
        sid = str(x).strip()
        if sid in valid and sid not in got:
            got.append(sid)
    for sid in _INSIGHT_IDS_DEFAULT:
        if sid not in got:
            got.append(sid)
    return got if len(got) == len(_INSIGHT_IDS_DEFAULT) else None


def _heuristic_insight_order(chunks: list[Chunk]) -> list[str]:
    """Anahtar kelime örtüşmesiyle görev sırası (LLM yoksa)."""

    blob = " ".join(
        f"{c.section_title} {(c.subsection or '')} {c.text[:400]}".lower() for c in chunks[:80]
    )
    scored: list[tuple[int, str]] = []
    for tid in _INSIGHT_IDS_DEFAULT:
        q = INSIGHT_RETRIEVAL_QUERIES.get(tid, "")
        words = [w.lower() for w in q.split() if len(w) > 2]
        sc = sum(1 for w in words if w in blob)
        scored.append((sc, tid))
    scored.sort(key=lambda x: (-x[0], _INSIGHT_IDS_DEFAULT.index(x[1])))
    return [t for _, t in scored]


def _heuristic_questions(chunks: list[Chunk]) -> list[str]:
    """Bölüm başlıklarından kısa sorular (LLM yoksa)."""

    seen: set[str] = set()
    titles: list[str] = []
    for ch in chunks:
        t = (ch.section_title or "").strip()
        if not t or t in seen:
            continue
        seen.add(t)
        titles.append(t)
        if len(titles) >= 6:
            break
    if len(titles) < 3:
        return list(_DEFAULT_QUESTIONS)
    out: list[str] = []
    for i, title in enumerate(titles[:6]):
        if i == 0:
            out.append(f"“{title}” bölümünde ana konu ve vurgu nedir?")
        elif i == 1:
            out.append(f"“{title}” kısmında hangi yöntem veya yaklaşım anlatılıyor?")
        elif i == 2:
            out.append(f"“{title}” bölümündeki temel sonuç veya bulgular nelerdir?")
        else:
            out.append(f"“{title}” ile ilgili özetleyebileceğiniz başlıca noktalar nelerdir?")
    while len(out) < 6:
        out.append(_DEFAULT_QUESTIONS[len(out) % len(_DEFAULT_QUESTIONS)])
    return out[:6]


_JSON_BLOCK = re.compile(r"\{[\s\S]*\}")


def _parse_suggestions_json(text: str) -> dict[str, Any] | None:
    if not text or not text.strip():
        return None
    s = text.strip()
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass
    m = _JSON_BLOCK.search(s)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    return None


def suggest_for_session(client: LLMClient, chunks: list[Chunk]) -> dict[str, Any]:
    """
    suggested_questions: 6 Türkçe soru (belgeye göre).
    insight_order: 9 görev id'si, öncelik sırasına göre.
    """

    if not chunks:
        return {
            "suggested_questions": list(_DEFAULT_QUESTIONS),
            "insight_order": list(_INSIGHT_IDS_DEFAULT),
        }

    try:
        outline = _outline_from_chunks(chunks)
        excerpt = _excerpt_from_chunks(chunks)
        ids_csv = ", ".join(_INSIGHT_IDS_DEFAULT)

        system = (
            "Sen yardımcı bir asistansın. Yanıtın YALNIZCA geçerli bir JSON nesnesi olmalı; "
            "Markdown kod çiti, ön/arka metin veya açıklama yok."
        )
        user = f"""Aşağıda bir akademik belgenin bölüm başlıkları ve kısa metin alıntıları var.

BÖLÜM BAŞLIKLARI:
{outline}

METİN ALINTISI (kısaltılmış):
{excerpt}

Görevler:
1) Bu belgeye özgü tam 6 kısa Türkçe soru yaz. Sorular yalnızca yukarıdaki başlık veya alıntılarda muhtemelen yanıtı olan konulara odaklansın. Belgede geçmeyen şeyleri (ör. spesifik hipotez, karşılaştırma) varsayarak sorma.
2) Şu 9 görev kimliğini bu belge için en yararlı olandan en aza sırala (her biri tam bir kez):
{ids_csv}

Çıktı şeması (birebir, çift tırnaklı JSON):
{{"questions": ["...", "...", "...", "...", "...", "..."], "insight_order": ["id1", "id2", "id3", "id4", "id5", "id6", "id7", "id8", "id9"]}}

JSON dışında tek karakter yazma."""

        try:
            raw = client.complete_raw(system, user, temperature=0.15)
        except LLMServiceError:
            return _fallback(chunks)

        data = _parse_suggestions_json(raw)
        if not data:
            return _fallback(chunks)

        questions = _normalize_questions(data.get("questions"))
        order = _normalize_insight_order(data.get("insight_order"))

        if len(questions) < 6:
            hq = _heuristic_questions(chunks)
            for q in hq:
                if len(questions) >= 6:
                    break
                if q not in questions:
                    questions.append(q)
            questions = questions[:6]

        if order is None:
            order = _heuristic_insight_order(chunks)

        return {"suggested_questions": questions, "insight_order": order}
    except Exception:
        return _fallback(chunks)


def _fallback(chunks: list[Chunk]) -> dict[str, Any]:
    return {
        "suggested_questions": _heuristic_questions(chunks),
        "insight_order": _heuristic_insight_order(chunks),
    }
