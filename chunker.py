"""Section-aware Markdown chunking."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from models import Chunk

# If a section body exceeds this, split further on paragraph boundaries.
MAX_SECTION_CHARS = 3800


_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)


def _stable_chunk_id(source: str, order_index: int, text_snippet: str) -> str:
    h = hashlib.sha256(
        f"{source}|{order_index}|{text_snippet[:200]}".encode("utf-8")
    ).hexdigest()[:12]
    return f"{Path(source).stem}_{order_index}_{h}"


def _split_oversized_paragraph(para: str, max_len: int) -> list[str]:
    """Split a single huge paragraph so chunk sizes stay bounded."""

    para = para.strip()
    if len(para) <= max_len:
        return [para]
    out: list[str] = []
    start = 0
    while start < len(para):
        out.append(para[start : start + max_len].strip())
        start += max_len
    return [p for p in out if p]


def _split_paragraphs(body: str) -> list[str]:
    parts = re.split(r"\n\s*\n+", body.strip())
    flat: list[str] = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        flat.extend(_split_oversized_paragraph(p, MAX_SECTION_CHARS))
    return flat


def _chunk_large_section(
    section_title: str,
    heading_path: str | None,
    body: str,
    source_file: str,
    start_order: int,
) -> tuple[list[Chunk], int]:
    """Split an oversized section body into paragraph-based sub-chunks."""

    paragraphs = _split_paragraphs(body)
    if not paragraphs:
        return [], start_order

    chunks: list[Chunk] = []
    buf: list[str] = []
    buf_len = 0
    part_idx = 0
    order = start_order

    def flush() -> None:
        nonlocal buf, buf_len, part_idx, order
        if not buf:
            return
        combined = "\n\n".join(buf)
        subsection = f"Part {part_idx + 1}" if len(paragraphs) > 1 else None
        cid = _stable_chunk_id(source_file, order, combined)
        chunks.append(
            Chunk(
                chunk_id=cid,
                section_title=section_title,
                source_file=source_file,
                order_index=order,
                text=combined,
                subsection=subsection,
                heading_path=heading_path,
            )
        )
        part_idx += 1
        order += 1
        buf = []
        buf_len = 0

    for para in paragraphs:
        plen = len(para) + 2
        if buf and buf_len + plen > MAX_SECTION_CHARS:
            flush()
        buf.append(para)
        buf_len += plen

    flush()
    return chunks, order


def chunk_markdown(markdown: str, source_file: str) -> list[Chunk]:
    """
    Split markdown by headings first; subdivide large sections by paragraphs.

    A document with no headings is treated as a single implicit section.
    """

    text = markdown.strip()
    if not text:
        return []

    # Find heading positions and levels
    matches = list(_HEADING_RE.finditer(text))
    if not matches:
        chunks, _ = _chunk_large_section(
            section_title="Document",
            heading_path=None,
            body=text,
            source_file=source_file,
            start_order=0,
        )
        return chunks

    chunks: list[Chunk] = []
    order = 0

    # Preamble before first heading
    first_start = matches[0].start()
    if first_start > 0:
        preamble = text[:first_start].strip()
        if preamble:
            sub_chunks, order = _chunk_large_section(
                section_title="Preamble",
                heading_path="Preamble",
                body=preamble,
                source_file=source_file,
                start_order=order,
            )
            chunks.extend(sub_chunks)

    for i, m in enumerate(matches):
        level = len(m.group(1))
        title = m.group(2).strip()
        body_start = m.end()
        body_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[body_start:body_end].strip()
        heading_path = title

        if len(body) <= MAX_SECTION_CHARS:
            combined = f"{'#' * level} {title}\n\n{body}".strip() if body else f"{'#' * level} {title}"
            cid = _stable_chunk_id(source_file, order, combined)
            chunks.append(
                Chunk(
                    chunk_id=cid,
                    section_title=title,
                    source_file=source_file,
                    order_index=order,
                    text=combined,
                    subsection=None,
                    heading_path=heading_path,
                )
            )
            order += 1
        else:
            sub_chunks, order = _chunk_large_section(
                section_title=title,
                heading_path=heading_path,
                body=body,
                source_file=source_file,
                start_order=order,
            )
            chunks.extend(sub_chunks)

    return chunks
