"""
Build the vector database from the PDFs in app/data.

Command line (run from backend/):

    python -m app.features.rag.ingestion app/vector_db/new_db
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document

from app.features.rag.chunker import chunk_documents
from app.features.rag.embeddings import create_vectorstore
from app.features.rag.parser import enrich_metadata, parse_legal_sections

logger = logging.getLogger(__name__)

APP_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = APP_DIR / "data"


def load_chunks(data_dir: Path = DATA_DIR) -> tuple[list[Document], dict[str, int]]:
    """Parse every PDF under data_dir into chunks, plus counts for reporting."""

    pdf_files = sorted(data_dir.rglob("*.pdf"))
    sections: list[Document] = []
    pages_total = 0

    for pdf_path in pdf_files:
        pages = enrich_metadata(
            documents=PyPDFLoader(str(pdf_path)).load(),
            category=pdf_path.parent.name,
            act_name=pdf_path.stem,
            source_file=pdf_path.name,
        )
        parsed = parse_legal_sections(pages)
        logger.info("%s: %d pages, %d sections", pdf_path.name, len(pages), len(parsed))

        pages_total += len(pages)
        sections.extend(parsed)

    chunks = chunk_documents(sections, chunk_size=1600, chunk_overlap=150)

    return chunks, {
        "pdf_files": len(pdf_files),
        "pages": pages_total,
        "parsed_documents": len(sections),
        "chunks": len(chunks),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) != 2:
        sys.exit("Usage: python -m app.features.rag.ingestion <new database folder>")

    target = Path(sys.argv[1])

    # Chroma appends, so building into an existing database would duplicate it.
    if target.exists():
        sys.exit(f"{target} already exists; choose a new folder.")

    new_chunks, counts = load_chunks()
    create_vectorstore(documents=new_chunks, persist_directory=target)
    print(counts)
