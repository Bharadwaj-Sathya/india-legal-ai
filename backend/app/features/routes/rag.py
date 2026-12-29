from __future__ import annotations

import json
import logging
import threading
from collections.abc import Iterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from langchain_core.documents import Document
from pydantic import BaseModel, Field

from app.features.laws import store
from app.features.laws.index import VECTOR_DIR
from app.features.rag.embeddings import load_vectorstore
from app.features.rag.generator import (
    create_llm,
    generate_answer,
    stream_answer,
    warm_up_llm,
)
from app.features.rag.retriever import LegalIndex, retrieve

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rag", tags=["Legal RAG"])


# ============================================================
# REQUEST / RESPONSE MODELS
# ============================================================

class RAGQuery(BaseModel):
    query: str = Field(..., min_length=2, max_length=2000, description="Legal question")
    k: int = Field(default=4, ge=1, le=8, description="Number of sections to use")
    act: str | None = Field(default=None, description="Limit to one Act, e.g. bns_2023")


class SourceDocument(BaseModel):
    content: str
    act: str
    section: str
    title: str | None = None
    page: int | None = None
    url: str | None = None


class RAGResponse(BaseModel):
    query: str
    answer: str
    sources: list[SourceDocument]


def to_source(document: Document) -> SourceDocument:
    metadata = document.metadata

    return SourceDocument(
        content=document.page_content,
        act=metadata["act_title"],
        section=metadata["section"],
        title=metadata["title"] or None,
        page=metadata["page"],
        url=metadata["url"],
    )


# ============================================================
# SHARED RESOURCES
# ============================================================

_index: LegalIndex | None = None
_llm = None
_lock = threading.Lock()


def get_index() -> LegalIndex:
    """Open the search index once, on first use."""

    global _index

    with _lock:
        if _index is None:
            if not VECTOR_DIR.exists():
                raise RuntimeError(
                    "The laws are not indexed yet. Run app.features.laws.sync, "
                    "then app.features.laws.index."
                )

            _index = LegalIndex(store.DEFAULT_PATH, load_vectorstore(VECTOR_DIR))

        return _index


def get_llm():
    global _llm

    if _llm is None:
        _llm = create_llm()

    return _llm


def warm_up() -> None:
    """Load everything at startup so the first question is not slow."""

    try:
        get_index().search("warm up", None, 1)
        warm_up_llm(get_llm())
        logger.info("Search index and answer model are ready")
    except Exception:
        logger.exception("Warm-up failed; will retry on the first question")


def find_sources(request: RAGQuery) -> list[Document]:
    try:
        return retrieve(get_index(), request.query, k=request.k, act=request.act)
    except Exception as exc:
        logger.exception("Search failed")
        raise HTTPException(status_code=500, detail="The search failed.") from exc


# ============================================================
# ROUTES
# ============================================================

@router.get("/health")
def rag_health():
    return {
        "status": "ok",
        "laws_database": store.DEFAULT_PATH.exists(),
        "vector_database": VECTOR_DIR.exists(),
    }


@router.post("/query", response_model=RAGResponse)
def query_legal_rag(request: RAGQuery):
    documents = find_sources(request)

    try:
        answer = generate_answer(request.query, documents, get_llm())
    except Exception as exc:
        logger.exception("Answer failed")
        raise HTTPException(status_code=500, detail="The answer could not be written.") from exc

    return RAGResponse(
        query=request.query, answer=answer, sources=[to_source(d) for d in documents]
    )


def _event(name: str, data) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/query/stream")
def query_legal_rag_stream(request: RAGQuery):
    """Server-sent events: sources, then tokens, then done (or error)."""

    documents = find_sources(request)

    def events() -> Iterator[str]:
        yield _event("sources", [to_source(d).model_dump() for d in documents])

        try:
            for token in stream_answer(request.query, documents, get_llm()):
                yield _event("token", token)
        except Exception:
            logger.exception("Answer failed")
            yield _event("error", "The answer could not be written. Is Ollama running?")
            return

        yield _event("done", {})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
