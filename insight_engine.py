"""Task-specific retrieval and LLM calls for document intelligence outputs."""

from __future__ import annotations

import json
import re
from typing import Callable

from llm_client import LLMClient
from models import AppConfig, Chunk, InsightResult
from retriever import retrieve
from utils import truncate_text

# Max characters per chunk excerpt sent to the LLM (after retrieval)
_MAX_CHUNK_CHARS = 6000

# Task name -> retrieval query(ies) to pull relevant sections (English keywords match thesis PDFs)
INSIGHT_RETRIEVAL_QUERIES: dict[str, str] = {
    "executive_summary": (
        "abstract introduction conclusion summary contributions overview thesis aims"
    ),
    "key_contributions": (
        "contribution novel original contribution main contribution results discussion"
    ),
    "methodology_snapshot": (
        "methodology methods experimental design data collection analysis procedure "
        "participants materials measures evaluation"
    ),
    "research_problem": (
        "problem research question motivation background aims objectives gap hypothesis"
    ),
    "main_findings": (
        "results findings discussion key results experiment outcome performance analysis"
    ),
    "future_work": (
        "future work limitations future research directions open problems next steps"
    ),
    "paper_abstract": (
        "abstract introduction conclusion contribution methodology results implications"
    ),
    "three_slide_presentation_brief": (
        "introduction contribution results conclusion summary key findings motivation"
    ),
    "thesis_opportunity_map": (
        "contribution methodology results discussion implications application future "
        "novel problem significance impact"
    ),
}


def _trim_chunks(chunks: list[Chunk]) -> list[Chunk]:
    out: list[Chunk] = []
    for ch in chunks:
        t = truncate_text(ch.text, _MAX_CHUNK_CHARS)
        if t != ch.text:
            out.append(ch.model_copy(update={"text": t}))
        else:
            out.append(ch)
    return out


def _run_task(
    task_name: str,
    config: AppConfig,
    client: LLMClient,
    all_chunks: list[Chunk],
    instructions: str,
) -> InsightResult:
    q = INSIGHT_RETRIEVAL_QUERIES.get(
        task_name,
        "introduction methodology results discussion conclusion abstract",
    )
    results = retrieve(q, all_chunks, config.top_k_retrieval)
    picked = _trim_chunks([r.chunk for r in results])
    text = client.generate_insight(task_name, picked, instructions)
    return InsightResult(task_name=task_name, content=text)


def executive_summary(config: AppConfig, client: LLMClient, chunks: list[Chunk]) -> InsightResult:
    return _run_task(
        "executive_summary",
        config,
        client,
        chunks,
        "Yönetici özeti yaz (yaklaşık 200–350 kelime): amaç, kapsam, yöntem özü, ana sonuçlar ve "
        "önem. Netlik için alt başlıklar veya madde işaretleri kullanabilirsin. Çıktı Türkçe olsun.",
    )


def key_contributions(config: AppConfig, client: LLMClient, chunks: list[Chunk]) -> InsightResult:
    return _run_task(
        "key_contributions",
        config,
        client,
        chunks,
        "4–7 ana katkıyı kısa madde işaretleriyle listele. Her madde: bir cümle iddia + tezden "
        "kısa destek (uydurma metrik yok). Çıktı Türkçe olsun.",
    )


def methodology_snapshot(config: AppConfig, client: LLMClient, chunks: list[Chunk]) -> InsightResult:
    return _run_task(
        "methodology_snapshot",
        config,
        client,
        chunks,
        "Yöntem özeti ver: tasarım, veri/araçlar, işlem ve değerlendirme. Kısa etiketli paragraflar "
        "kullan. Çıktı Türkçe olsun.",
    )


def research_problem(config: AppConfig, client: LLMClient, chunks: list[Chunk]) -> InsightResult:
    return _run_task(
        "research_problem",
        config,
        client,
        chunks,
        "Araştırma problemini net yaz: boşluk, sorular/amaçlar ve neden önemli. Bağlam bunu "
        "açıkça vermiyorsa neyin belirsiz olduğunu söyle. Çıktı Türkçe olsun.",
    )


def main_findings(config: AppConfig, client: LLMClient, chunks: list[Chunk]) -> InsightResult:
    return _run_task(
        "main_findings",
        config,
        client,
        chunks,
        "Ana bulguları 5–10 maddeyle özetle. Her madde dayanaklı olsun; metindeki şartları "
        "not et. Çıktı Türkçe olsun.",
    )


def future_work(config: AppConfig, client: LLMClient, chunks: list[Chunk]) -> InsightResult:
    return _run_task(
        "future_work",
        config,
        client,
        chunks,
        "Gelecek çalışmaları çıkar: sınırlılıklar, önerilen uzantılar ve açık sorunlar. Tezde "
        "zayıfsa yalnızca dikkatli, açıkça etiketlenmiş çıkarımlar üret. Çıktı Türkçe olsun.",
    )


def paper_abstract(config: AppConfig, client: LLMClient, chunks: list[Chunk]) -> InsightResult:
    return _run_task(
        "paper_abstract",
        config,
        client,
        chunks,
        "Konferans tarzı özet yaz (150–250 kelime): arka plan, yöntem, ana sonuçlar ve çıkarımlar. "
        "Alan tonuna uy. Çıktı Türkçe olsun.",
    )


def three_slide_presentation_brief(
    config: AppConfig, client: LLMClient, chunks: list[Chunk]
) -> InsightResult:
    return _run_task(
        "three_slide_presentation_brief",
        config,
        client,
        chunks,
        "3 slaytlık sunum özeti üret. Her slayt için: Başlık, 3–5 madde, Konuşmacı notları "
        "(kısa paragraf). Slaytlar: Motivasyon ve problem; Yaklaşım ve yöntem; Sonuçlar ve etki. "
        "Çıktı Türkçe olsun.",
    )


def _extract_json_object(raw: str) -> dict[str, object] | None:
    raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{[\s\S]*\}", raw)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    return None


def thesis_opportunity_map(
    config: AppConfig, client: LLMClient, chunks: list[Chunk]
) -> InsightResult:
    q = INSIGHT_RETRIEVAL_QUERIES["thesis_opportunity_map"]
    results = retrieve(q, chunks, config.top_k_retrieval)
    picked = _trim_chunks([r.chunk for r in results])

    keys = (
        "research_topic",
        "problem_addressed",
        "method_used",
        "likely_academic_contribution",
        "publication_angle",
        "presentation_angle",
        "future_research_angle",
        "productization_angle",
    )
    json_instructions = (
        "Aşağıdaki alan adlarıyla (İngilizce anahtarlar, değerler Türkçe) tek bir JSON nesnesi üret. "
        "Bilinmeyen alanlar için boş string kullan. Alanlar: "
        + ", ".join(keys)
        + ". Her değer: bağlamın izin verdiği ölçüde somut 2–4 cümle, Türkçe. "
        "Fırsatları makale, konuşma, araştırma programı veya ürün tohumu olarak çerçevele."
    )

    raw = client.generate_json_insight(
        "thesis_opportunity_map", picked, json_instructions
    )
    structured = _extract_json_object(raw)
    if structured:
        # Keep only expected keys as strings
        normalized: dict[str, object] = {}
        for k in keys:
            v = structured.get(k, "")
            normalized[k] = str(v) if v is not None else ""
        content = json.dumps(normalized, indent=2, ensure_ascii=False)
        return InsightResult(
            task_name="thesis_opportunity_map",
            content=content,
            structured=normalized,
            raw_llm_output=raw,
        )

    return InsightResult(
        task_name="thesis_opportunity_map",
        content=raw,
        structured=None,
        raw_llm_output=raw,
    )


INSIGHT_GENERATORS: dict[str, Callable[[AppConfig, LLMClient, list[Chunk]], InsightResult]] = {
    "executive_summary": executive_summary,
    "key_contributions": key_contributions,
    "methodology_snapshot": methodology_snapshot,
    "research_problem": research_problem,
    "main_findings": main_findings,
    "future_work": future_work,
    "paper_abstract": paper_abstract,
    "three_slide_presentation_brief": three_slide_presentation_brief,
    "thesis_opportunity_map": thesis_opportunity_map,
}
