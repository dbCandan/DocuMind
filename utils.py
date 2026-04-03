"""Small reusable helpers (keep this module minimal)."""

from __future__ import annotations

import re
from datetime import datetime, timezone


def sanitize_filename(name: str, max_len: int = 80) -> str:
    """Make a string safe for use as a single path component."""

    s = re.sub(r'[<>:"/\\|?*\n\r\t]', "_", name.strip())
    s = re.sub(r"\s+", "_", s)
    s = s.strip("._") or "output"
    if len(s) > max_len:
        s = s[:max_len].rstrip("_")
    return s


def truncate_text(text: str, max_chars: int) -> str:
    """Truncate with ellipsis if needed."""

    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."


def utc_timestamp() -> str:
    """ISO-like UTC timestamp for filenames."""

    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
