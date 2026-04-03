"""Structured data models for DocuMind."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AppConfig(BaseModel):
    """Runtime configuration loaded from environment variables."""

    llm_base_url: str = Field(default="http://localhost:1234/v1")
    llm_api_key: str = Field(default="local")
    llm_model: str = Field(default="qwen/qwen2.5-coder-14b")
    llm_temperature: float = Field(default=0.25, ge=0.0, le=2.0)
    llm_timeout_seconds: float = Field(default=300.0, gt=0)
    llm_max_tokens: int | None = Field(
        default=None,
        description="If set and positive, passed to the API; omit for server default.",
    )
    llm_http_trust_env: bool = Field(
        default=False,
        description="If True, httpx uses HTTP_PROXY/HTTPS_PROXY (can break LAN localhost).",
    )
    output_dir: str = Field(default="outputs")
    top_k_retrieval: int = Field(default=3, ge=1, le=50)


class Chunk(BaseModel):
    """A section-aware segment of document text."""

    chunk_id: str
    section_title: str
    source_file: str
    order_index: int
    text: str
    subsection: str | None = None
    heading_path: str | None = None


class RetrievalResult(BaseModel):
    """A ranked chunk with relevance metadata."""

    chunk: Chunk
    score: float
    match_reason: str | None = None


class InsightResult(BaseModel):
    """Output from an insight or Q&A generation step."""

    task_name: str
    content: str
    structured: dict[str, Any] | None = None
    raw_llm_output: str | None = None
