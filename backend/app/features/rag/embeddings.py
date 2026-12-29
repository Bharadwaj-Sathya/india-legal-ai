from __future__ import annotations

from pathlib import Path

import torch
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings


# ============================================================
# CONFIGURATION
# ============================================================

DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

DEFAULT_COLLECTION = "legal_documents"


# ============================================================
# EMBEDDINGS
# ============================================================

def create_embeddings(
    model: str = DEFAULT_MODEL,
    device: str | None = None,
) -> HuggingFaceEmbeddings:
    """
    Create a local Hugging Face embedding model.

    No OpenAI API key is required.
    """
    return HuggingFaceEmbeddings(
        model_name=model,
        model_kwargs={"device": device} if device else {},
    )


def ingestion_device() -> str:
    """
    Use the GPU only when it has room. The answer model usually fills it,
    and embedding thousands of chunks beside it runs out of memory.
    """

    if torch.cuda.is_available():
        free_bytes, _ = torch.cuda.mem_get_info()

        if free_bytes > 1.5 * 1024**3:
            return "cuda"

    return "cpu"


# ============================================================
# CREATE VECTOR STORE
# ============================================================

def create_vectorstore(
    documents: list[Document],
    persist_directory: str | Path,
    model: str = DEFAULT_MODEL,
    collection_name: str = DEFAULT_COLLECTION,
) -> Chroma:
    """
    Create a Chroma vector database from documents.

    Embeddings are generated locally.
    """

    embeddings = create_embeddings(model, device=ingestion_device())

    vectorstore = Chroma.from_documents(
        documents=documents,
        embedding=embeddings,
        persist_directory=str(persist_directory),
        collection_name=collection_name,
    )

    return vectorstore


# ============================================================
# LOAD VECTOR STORE
# ============================================================

def load_vectorstore(
    persist_directory: str | Path,
    model: str = DEFAULT_MODEL,
    collection_name: str = DEFAULT_COLLECTION,
    device: str = "cpu",
) -> Chroma:
    """
    Load an existing Chroma vector database.

    Questions are embedded on the CPU: it takes milliseconds, and leaves
    the GPU memory to the answer model.
    """

    embeddings = create_embeddings(model, device=device)

    vectorstore = Chroma(
        persist_directory=str(persist_directory),
        embedding_function=embeddings,
        collection_name=collection_name,
    )

    return vectorstore