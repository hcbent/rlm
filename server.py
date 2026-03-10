"""
FastAPI server for the context engine.

Sits between the coding agent and the model: POST /context returns optimized
context; POST /feedback records which context was used.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# Allow running from repo root without installing
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from context_engine.hook import ClaudeCodeContextHook
from context_engine.models import ContextPack


app = FastAPI(title="Context Engine", version="0.1.0")

# Global engine per repo (in production, use a keyed cache)
_engine: ClaudeCodeContextHook | None = None


class ContextRequest(BaseModel):
    query: str
    repo_path: str = "."


class ContextResponse(BaseModel):
    context: str
    token_count: int
    files_provided: list[str]


class FeedbackRequest(BaseModel):
    context_id: str | None = None  # optional session id
    response_text: str
    repo_path: str = "."


def get_engine(repo_path: str) -> ClaudeCodeContextHook:
    global _engine
    if _engine is None or str(_engine.repo_path) != str(Path(repo_path).resolve()):
        _engine = ClaudeCodeContextHook(repo_path=repo_path)
    return _engine


@app.post("/context", response_model=ContextResponse)
async def get_context(request: ContextRequest):
    """Get optimized context for a query."""
    try:
        engine = get_engine(request.repo_path)
        context_str = engine.get_context_for_query(request.query)
        pack = engine._last_pack
        return ContextResponse(
            context=context_str,
            token_count=pack.token_count,
            files_provided=pack.provided_file_paths(),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/feedback")
async def record_feedback(request: FeedbackRequest):
    """Record which context was actually used (from model response)."""
    try:
        engine = get_engine(request.repo_path)
        engine.process_response(request.response_text)
        return {"status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health():
    return {"status": "ok"}
