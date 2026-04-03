"""Environment-driven configuration loader."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from models import AppConfig

# Directory containing config.py (project root when installed as flat modules)
_PROJECT_DIR = Path(__file__).resolve().parent


def normalize_llm_base_url(url: str) -> str:
    """
    Ensure OpenAI-compatible base URL ends with /v1.

    Many UIs show ``http://host:1234`` without the path; the Python client needs ``/v1``.
    """

    u = url.strip().rstrip("/")
    if not u.endswith("/v1"):
        return f"{u}/v1"
    return u


def _parse_optional_positive_int(raw: str | None) -> int | None:
    """Parse LLM_MAX_TOKENS: empty or non-positive (e.g. -1) means omit (server default)."""

    if raw is None:
        return None
    s = raw.strip()
    if not s:
        return None
    try:
        v = int(s)
    except ValueError:
        return None
    return v if v > 0 else None


def load_config() -> AppConfig:
    """Load AppConfig from environment variables with sensible defaults."""

    # Load `.env` from the project folder first so settings apply even if cwd is elsewhere
    load_dotenv(_PROJECT_DIR / ".env")
    load_dotenv()

    api_key = os.environ.get("LLM_API_KEY")
    if api_key is None:
        api_key = "local"
    api_key = api_key.strip()
    if not api_key:
        api_key = "local"

    temp_raw = os.environ.get("LLM_TEMPERATURE")
    temperature = 0.25
    if temp_raw is not None and temp_raw.strip():
        try:
            temperature = float(temp_raw.strip())
        except ValueError:
            pass

    timeout_raw = os.environ.get("LLM_TIMEOUT")
    timeout = 300.0
    if timeout_raw is not None and timeout_raw.strip():
        try:
            timeout = float(timeout_raw.strip())
        except ValueError:
            pass
    if timeout <= 0:
        timeout = 300.0

    raw_url = os.environ.get("LLM_BASE_URL", "http://localhost:1234/v1")
    base_url = normalize_llm_base_url(raw_url)

    trust_env = os.environ.get("LLM_HTTP_TRUST_ENV", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )

    return AppConfig(
        llm_base_url=base_url,
        llm_api_key=api_key,
        llm_model=os.environ.get("LLM_MODEL", "qwen/qwen2.5-coder-14b"),
        llm_temperature=temperature,
        llm_timeout_seconds=timeout,
        llm_max_tokens=_parse_optional_positive_int(os.environ.get("LLM_MAX_TOKENS")),
        llm_http_trust_env=trust_env,
        output_dir=os.environ.get("OUTPUT_DIR", "outputs"),
        top_k_retrieval=int(os.environ.get("TOP_K_RETRIEVAL", "3")),
    )


def project_dir() -> Path:
    """Absolute path to the DocuMind project root (folder containing config.py)."""

    return _PROJECT_DIR
