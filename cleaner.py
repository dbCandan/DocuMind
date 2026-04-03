"""Normalize and lightly clean Markdown after PDF extraction."""

from __future__ import annotations

import re


def clean_markdown(markdown: str) -> str:
    """
    Improve Markdown for chunking and LLM use without stripping academic meaning.

    - Collapses excessive blank lines
    - Normalizes heading ``#`` spacing
    - Strips trailing whitespace per line
    - Removes obvious repeated form-feed style noise
    """

    text = markdown.replace("\r\n", "\n").replace("\r", "\n")

    # Page-break / form-feed noise sometimes appears in extractions
    text = text.replace("\f", "\n")

    lines = text.split("\n")
    cleaned_lines: list[str] = []
    for line in lines:
        line = line.rstrip()
        # Normalize ATX headings: ensure single space after hashes
        if re.match(r"^#{1,6}\s*", line):
            m = re.match(r"^(#{1,6})\s*(.*)$", line)
            if m:
                hashes, rest = m.group(1), m.group(2).lstrip()
                line = f"{hashes} {rest}" if rest else hashes
        cleaned_lines.append(line)

    text = "\n".join(cleaned_lines)

    # Collapse 3+ newlines to 2
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()
