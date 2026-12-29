"""
Prepare the laws for searching: cut them into chunks, and keep the full-text
table and the vector database in step with them.

    python -m app.features.laws.index

Chunk ids are made from their content, so only new text is embedded and
only outdated text is deleted. Restart the backend afterwards.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path

from langchain_chroma import Chroma
from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document

from app.features.laws import store
from app.features.laws.sync import PDF_DIR
from app.features.rag.chunker import chunk_documents
from app.features.rag.embeddings import ingestion_device, load_vectorstore
from app.features.rag.parser import enrich_metadata, parse_legal_sections

logger = logging.getLogger(__name__)

VECTOR_DIR = store.DEFAULT_PATH.parents[1] / "vector_db" / "laws"
CHUNK_SIZE = 1500

# Short, stable names for the Acts the search code refers to, by (year, number).
KNOWN_ACTS = {
    ("2023", "45"): "bns_2023",
    ("2023", "46"): "bnss_2023",
    ("2023", "47"): "bsa_2023",
    ("1872", "9"): "contract_act",
    ("1882", "4"): "transfer_of_property_act",
    ("2000", "21"): "information_technology_act",
}

# Laws that come from PDFs.
PDF_TITLES = {
    "constitution_of_india": "The Constitution of India",
    "ipc_1860": "The Indian Penal Code, 1860",
    "crpc_1973": "The Code of Criminal Procedure, 1973",
    "evidence_act_1872": "The Indian Evidence Act, 1872",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    act TEXT NOT NULL, act_title TEXT NOT NULL,
    section TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL,
    part INTEGER NOT NULL,         -- order within the section
    url TEXT, page INTEGER
);
CREATE INDEX IF NOT EXISTS chunks_by_section ON chunks (act, section, part);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5 (
    title, act_title, text, content = 'chunks', tokenize = 'porter unicode61'
);
"""


def act_key(title: str, year: str, number: str) -> str:
    known = KNOWN_ACTS.get((year, number))
    return known or re.sub(r"[^a-z0-9]+", "_", title.lower().removeprefix("the ")).strip("_")


def provision(act: str, section: str) -> str:
    """How to cite it: "Article 21", "Section 103" or "Seventh Schedule"."""

    if not section[:1].isdigit():
        return section

    return f"{'Article' if act == 'constitution_of_india' else 'Section'} {section}"


def heading(chunk: dict) -> str:
    """What a chunk is about; embedded with it, since the text rarely says."""

    title = f": {chunk['title']}" if chunk["title"] else ""
    return f"{chunk['act_title']}, {provision(chunk['act'], chunk['section'])}{title}"


def _finish(chunk: dict) -> dict:
    content = "\x1f".join(str(chunk[k]) for k in ("act", "section", "title", "part", "text"))
    return {"id": hashlib.sha256(content.encode()).hexdigest()[:24], **chunk}


def api_chunks(db: sqlite3.Connection) -> Iterator[dict]:
    rows = db.execute(
        """
        SELECT s.*, a.title AS act_title, a.year, a.number AS act_number, a.handle AS act_handle
        FROM sections s JOIN acts a ON a.act_id = s.act_id AND a.removed_at IS NULL
        WHERE s.removed_at IS NULL AND s.text != '' AND s.number != ''
        ORDER BY s.act_id, s.position, s.number
        """
    )
    seen: set[str] = set()

    for row in rows:
        if row["uuid"] in seen:
            continue
        seen.add(row["uuid"])

        parts = chunk_documents(
            [Document(page_content=row["text"], metadata={"section": row["number"]})],
            chunk_size=CHUNK_SIZE,
        )

        for part, document in enumerate(parts):
            yield _finish({
                "act": act_key(row["act_title"], row["year"], row["act_number"]),
                "act_title": row["act_title"],
                "section": row["number"].upper(),
                "title": row["title"].rstrip(". "),
                "text": document.page_content,
                "part": part,
                "url": f"https://indiacode.gov.in/handle/{row['handle']}",
                "page": None,
            })


def in_order(documents: list[Document]) -> list[Document]:
    """Fix what the PDF parser took for a section but is not.

    Section numbers only go up through an Act, so the rising sequence with the
    most text is the Act itself. Whatever comes before it is the table of
    contents, and whatever interrupts it is a footnote ("2. Subs. by Act 26 of
    1955"), which goes back to the section it interrupted.
    """

    def order(document: Document) -> tuple[int, str]:
        match = re.match(r"(\d+)(.*)", str(document.metadata["section"]))
        return (int(match[1]), match[2]) if match else (0, "")

    keys = [order(d) for d in documents]
    # Enough to tell a section from a contents entry, without letting one long
    # footnote outweigh several short sections.
    best = [min(len(d.page_content), 300) for d in documents]
    previous: list[int | None] = [None] * len(documents)

    for i in range(len(documents)):
        before = max((j for j in range(i) if keys[j] < keys[i]), key=best.__getitem__, default=None)

        if before is not None:
            best[i] += best[before]
            previous[i] = before

    kept = set()
    at = max(range(len(documents)), key=best.__getitem__, default=None)

    while at is not None:
        kept.add(at)
        at = previous[at]

    output: list[Document] = []

    for i, document in enumerate(documents):
        if i in kept:
            output.append(document)
        elif output:
            section = output[-1].metadata["section"]
            number, digits = str(document.metadata["section"]), re.match(r"\d+", section)

            # "1145." is footnote mark 1 and section 145, if 144 came before.
            if digits and number[1:] == str(int(digits[0]) + 1):
                section = number[1:]

            output.append(
                Document(
                    page_content=document.page_content,
                    metadata={**document.metadata, "section": section},
                )
            )

    return output


SCHEDULE_HEADING = re.compile(
    r"^\W*\d*\W*(?:THE )?((?:[A-Z]+(?:ST|ND|RD|TH) )?SCHEDULE|APPENDIX(?: [IVX]+)?)\b"
)


def split_schedules(pages: list[Document]) -> tuple[list[Document], list[Document]]:
    """Separate the numbered sections from the schedules after them, whose
    entries have numbers of their own: entry 21 of a list is not Article 21."""

    body: list[Document] = []
    schedules: list[Document] = []
    name = None

    for number, page in enumerate(pages):
        lines: list[str] = []

        def close() -> None:
            if text := "\n".join(lines).strip():
                metadata = {**page.metadata, **({"section": name} if name else {})}
                (schedules if name else body).append(
                    Document(page_content=text, metadata=metadata)
                )
            lines.clear()

        for line in page.page_content.split("\n"):
            # The same headings are in the contents, near the front. An
            # appendix can hold schedules of its own.
            match = SCHEDULE_HEADING.match(line.strip()) if number >= len(pages) / 2 else None

            if match and ("APPENDIX" in match[1] or "Appendix" not in (name or "")):
                close()
                name = re.sub(r"[A-Z]{4,}", lambda word: word[0].capitalize(), match[1])

            lines.append(line)

        close()

    return body, schedules


def pdf_chunks(folder: Path = PDF_DIR) -> Iterator[dict]:
    for act, act_title in PDF_TITLES.items():
        path = folder / f"{act}.pdf"

        if not path.exists():
            logger.warning("%s is missing; run app.features.laws.sync first", path.name)
            continue

        pages = enrich_metadata(PyPDFLoader(str(path)).load(), "pdf", act, path.name)
        body, schedules = split_schedules(pages)
        documents = chunk_documents(
            in_order(parse_legal_sections(body)) + schedules, chunk_size=CHUNK_SIZE
        )
        parts: dict[str, int] = {}

        for document in documents:
            section = str(document.metadata["section"])
            text = document.page_content

            part = parts[section] = parts.get(section, -1) + 1
            yield _finish({
                "act": act,
                "act_title": act_title,
                "section": section,
                "title": "",
                "text": text,
                "part": part,
                "url": None,
                "page": document.metadata.get("page"),
            })


def update_chunks(db: sqlite3.Connection, chunks: Iterator[dict]) -> tuple[int, int]:
    """Make the chunks table and its full-text index match the given chunks."""

    db.executescript(SCHEMA)
    wanted = {chunk["id"]: chunk for chunk in chunks}
    present = {row[0] for row in db.execute("SELECT id FROM chunks")}

    if len(wanted) < len(present) * 0.9:
        raise RuntimeError(
            f"Only {len(wanted)} chunks were made but {len(present)} exist; "
            "refusing to delete that many. Check the sync."
        )

    stale = present - wanted.keys()
    db.executemany("DELETE FROM chunks WHERE id = ?", [(i,) for i in stale])
    db.executemany(
        "INSERT INTO chunks VALUES (:id, :act, :act_title, :section, :title, :text, :part, :url, :page) "
        "ON CONFLICT (id) DO UPDATE SET act_title = excluded.act_title, url = excluded.url, page = excluded.page",
        wanted.values(),
    )
    db.execute("INSERT INTO chunks_fts (chunks_fts) VALUES ('rebuild')")
    db.commit()

    return len(wanted.keys() - present), len(stale)


def update_vectors(db: sqlite3.Connection, vectorstore: Chroma, batch: int = 2000) -> int:
    """Embed the chunks that have no vector yet and drop outdated vectors."""

    present = set(vectorstore.get(include=[])["ids"])
    rows = db.execute("SELECT * FROM chunks").fetchall()
    missing = [dict(row) for row in rows if row["id"] not in present]
    stale = list(present - {row["id"] for row in rows})

    for start in range(0, len(missing), batch):
        group = missing[start : start + batch]
        vectorstore.add_texts(
            texts=[f"{heading(chunk)}\n{chunk['text']}" for chunk in group],
            metadatas=[{"act": chunk["act"]} for chunk in group],
            ids=[chunk["id"] for chunk in group],
        )
        logger.info("Embedded %d of %d", start + len(group), len(missing))

    for start in range(0, len(stale), batch):
        vectorstore.delete(ids=stale[start : start + batch])

    return len(missing)


def build(path: Path = store.DEFAULT_PATH, vector_dir: Path = VECTOR_DIR) -> dict:
    db = store.connect(path)

    def all_chunks() -> Iterator[dict]:
        yield from api_chunks(db)
        yield from pdf_chunks()

    added, removed = update_chunks(db, all_chunks())
    logger.info("Chunks: %d added, %d removed", added, removed)

    embedded = update_vectors(db, load_vectorstore(vector_dir, device=ingestion_device()))
    db.close()

    return {"added": added, "removed": removed, "embedded": embedded}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    argparse.ArgumentParser(description="Update the search index").parse_args()
    print(build())
