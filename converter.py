"""PDF to Markdown conversion using MarkItDown."""

from __future__ import annotations

from pathlib import Path

from markitdown import MarkItDown


class ConversionError(Exception):
    """Raised when PDF conversion fails or yields unusable output."""


def convert_pdf_to_markdown(
    pdf_path: Path,
    output_dir: Path,
    *,
    save_sidecar: bool = True,
) -> str:
    """
    Convert a thesis PDF to Markdown via MarkItDown, optionally saving raw output.

    Args:
        pdf_path: Path to the PDF file.
        output_dir: Directory for saved markdown sidecar.
        save_sidecar: If True, write ``{stem}_raw.md`` under output_dir.

    Returns:
        The Markdown string.

    Raises:
        ConversionError: On missing file, empty output, or converter failure.
    """

    pdf_path = pdf_path.resolve()
    if not pdf_path.is_file():
        raise ConversionError(f"PDF not found: {pdf_path}")

    try:
        md = MarkItDown()
        result = md.convert(str(pdf_path))
    except Exception as exc:
        raise ConversionError(f"MarkItDown conversion failed: {exc}") from exc

    text = (result.markdown or "").strip()
    if not text:
        raise ConversionError(
            "MarkItDown returned empty markdown. The PDF may be image-only or corrupted."
        )

    if save_sidecar:
        output_dir.mkdir(parents=True, exist_ok=True)
        sidecar = output_dir / f"{pdf_path.stem}_raw.md"
        sidecar.write_text(text, encoding="utf-8")

    return text
