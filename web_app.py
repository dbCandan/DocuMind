"""
DocuMind web arayüzü — sohbet tabanlı etkileşim.

Çalıştırma: uvicorn web_app:app --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cleaner import clean_markdown
from chunker import chunk_markdown
from config import load_config, project_dir
from converter import ConversionError, convert_pdf_to_markdown
from insight_engine import INSIGHT_GENERATORS
from llm_client import LLMClient, LLMServiceError
from models import Chunk
from retriever import retrieve
from session_suggestions import suggest_for_session

# Çalışma dizini proje kökü olsun (outputs, .env göreli yolları doğru çalışsın)
os.chdir(project_dir())

_STATIC = project_dir() / "static"

# Oturum: bellek içi (tek kullanıcı / yerel demo için yeterli)
_sessions: dict[str, "SessionState"] = {}
_llm_client: LLMClient | None = None


@dataclass
class SessionState:
    chunks: list[Chunk]
    source_name: str
    source_stem: str


def _get_llm() -> LLMClient:
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient(load_config())
    return _llm_client


def _get_cfg():
    return load_config()


app = FastAPI(title="DocuMind", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatBody(BaseModel):
    session_id: str = Field(min_length=8)
    message: str = Field(min_length=1, max_length=16000)


class InsightBody(BaseModel):
    session_id: str = Field(min_length=8)
    task: str = Field(min_length=1)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "product": "DocuMind"}


def _live_reload_env_on() -> bool:
    return os.environ.get("DOCUMIND_LIVE_RELOAD") == "1"


def _dev_watch_filter(_change, path: str) -> bool:
    """Yerel geliştirme: yalnız izlenmesi gereken dosyalar (gürültüyü kes)."""

    p = Path(path)
    parts = set(p.parts)
    if "__pycache__" in parts or ".git" in parts:
        return False
    if "venv" in parts or ".venv" in parts:
        return False
    if "outputs" in parts:
        return False
    root = project_dir().resolve()
    try:
        p.resolve().relative_to(root)
    except ValueError:
        return False
    suff = p.suffix.lower()
    if suff in {".py", ".html", ".css", ".js", ".json", ".md"}:
        return True
    return "static" in p.parts


@app.get("/api/dev")
def dev_status() -> dict[str, bool]:
    """Tarayıcı canlı yenileme (run_web ile DOCUMIND_LIVE_RELOAD=1)."""

    if not _live_reload_env_on():
        return {"live_reload": False}
    try:
        import watchfiles  # noqa: F401
    except ImportError:
        return {"live_reload": False}
    return {"live_reload": True}


@app.get("/api/dev/live-reload")
async def live_reload_stream() -> StreamingResponse:
    """SSE: proje dosyası değişince istemciye sinyal (sayfa yenilenir)."""

    if not _live_reload_env_on():
        raise HTTPException(404, "Canlı yenileme kapalı.")

    try:
        from watchfiles import awatch
    except ImportError as exc:
        raise HTTPException(503, "watchfiles yüklü değil.") from exc

    root = str(project_dir())

    async def event_gen():
        yield b": connected\n\n"
        try:
            async for _changes in awatch(root, watch_filter=_dev_watch_filter):
                await asyncio.sleep(0.35)
                yield b"data: " + json.dumps({"reload": True}).encode("utf-8") + b"\n\n"
        except asyncio.CancelledError:
            raise

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/session")
async def create_session(file: UploadFile = File(...)) -> dict:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Yalnızca PDF dosyası yükleyin.")

    cfg = _get_cfg()
    out_dir = Path(cfg.output_dir)
    upload_dir = out_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    sid = uuid.uuid4().hex
    safe = "".join(c for c in (file.filename or "thesis") if c.isalnum() or c in "._- ")[:120]
    dest = upload_dir / f"{sid}_{safe}"
    if not dest.suffix.lower() == ".pdf":
        dest = dest.with_suffix(".pdf")

    data = await file.read()
    if len(data) > 80 * 1024 * 1024:
        raise HTTPException(413, "Dosya çok büyük (en fazla ~80 MB).")

    dest.write_bytes(data)

    try:
        md = convert_pdf_to_markdown(dest, out_dir, save_sidecar=True)
        cleaned = clean_markdown(md)
        chunks = chunk_markdown(cleaned, source_file=dest.name)
    except ConversionError as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(500, f"Dönüştürme hatası: {exc}") from exc

    _sessions[sid] = SessionState(
        chunks=chunks,
        source_name=dest.name,
        source_stem=dest.stem,
    )

    sugg = suggest_for_session(_get_llm(), chunks)

    return {
        "session_id": sid,
        "filename": file.filename,
        "chunk_count": len(chunks),
        "message": "Belge işlendi. Sorularınızı yazabilirsiniz.",
        "suggested_questions": sugg["suggested_questions"],
        "insight_order": sugg["insight_order"],
    }


@app.post("/api/chat")
def chat(body: ChatBody) -> dict:
    st = _sessions.get(body.session_id)
    if not st:
        raise HTTPException(404, "Oturum bulunamadı. Önce PDF yükleyin.")

    cfg = _get_cfg()
    try:
        results = retrieve(body.message.strip(), st.chunks, cfg.top_k_retrieval)
        titles = []
        for r in results:
            t = r.chunk.section_title
            if r.chunk.subsection:
                t = f"{t} ({r.chunk.subsection})"
            titles.append(t)
        answer = _get_llm().answer_question(body.message, [r.chunk for r in results])
    except LLMServiceError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, f"LLM hatası: {exc}") from exc

    return {"answer": answer, "sections": titles}


@app.post("/api/insight")
def insight(body: InsightBody) -> dict:
    st = _sessions.get(body.session_id)
    if not st:
        raise HTTPException(404, "Oturum bulunamadı. Önce PDF yükleyin.")

    task = body.task.strip()
    if task not in INSIGHT_GENERATORS:
        raise HTTPException(400, f"Bilinmeyen görev: {task}")

    cfg = _get_cfg()
    try:
        gen = INSIGHT_GENERATORS[task]
        result = gen(cfg, _get_llm(), st.chunks)
    except LLMServiceError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, f"LLM hatası: {exc}") from exc

    return {"task": task, "content": result.content, "structured": result.structured}


if _STATIC.is_dir():
    app.mount("/static", StaticFiles(directory=str(_STATIC)), name="static")


@app.get("/")
def index() -> FileResponse:
    index_path = _STATIC / "index.html"
    if not index_path.is_file():
        raise HTTPException(
            500,
            "static/index.html bulunamadı. Proje kökünde static klasörünü kontrol edin.",
        )
    return FileResponse(index_path)
