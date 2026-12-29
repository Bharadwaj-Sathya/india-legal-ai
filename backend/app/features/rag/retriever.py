"""
Find the provisions that answer a question.

Current law comes first: the IPC, CrPC and Evidence Act were replaced on
1 July 2024, so they are only searched when the question asks for them.
"""

from __future__ import annotations

import logging
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document

from app.features.rag.query_analyzer import (
    ACT_PATTERNS,
    REPLACED_BY,
    REPLACED_SECTIONS,
    SHORT_NAMES,
    analyze_query,
)

logger = logging.getLogger(__name__)


# ============================================================
# TOPICS
# ============================================================

# Common questions and the provisions that answer them. Section numbers
# only mean something within an Act, so priorities are stored per Act.
# The first topic whose pattern matches the user's question is used.
TOPICS: dict[str, dict] = {
    "arrest": {
        "pattern": r"\barrest|\bdetain|\bdetention|\bcustody",
        "sections": {
            "bnss_2023": {
                "47": 15, "48": 13, "58": 12, "38": 11, "57": 8, "53": 7, "35": 4,
            },
            "crpc_1973": {
                "50": 15, "50A": 13, "57": 12, "56": 8, "54": 7, "41": 4,
            },
            "constitution_of_india": {"22": 14},
        },
    },
    "bail": {
        "pattern": r"\bbail",
        "sections": {
            "bnss_2023": {"478": 10, "480": 10, "482": 9, "483": 8, "479": 7},
            "crpc_1973": {"436": 10, "437": 10, "438": 9, "439": 8, "436A": 7},
        },
    },
    "murder": {
        "pattern": r"(?<!attempt to )(?<!attempted )\bmurder|\bhomicide",
        "sections": {
            "bns_2023": {"103": 12, "101": 11, "105": 7, "100": 7},
            "ipc_1860": {"302": 12, "300": 11, "304": 7, "299": 7},
        },
    },
    "cheating": {
        "pattern": r"\bcheat",
        "sections": {
            "bns_2023": {"318": 12, "319": 8},
            "ipc_1860": {"420": 12, "415": 11, "417": 8, "416": 6},
        },
    },
    "theft": {
        "pattern": r"(?<!identity )\btheft|\bsteal|\bstolen",
        "sections": {
            "bns_2023": {"303": 12, "305": 7, "304": 6, "306": 5, "307": 5},
            "ipc_1860": {"379": 12, "378": 11, "380": 7, "381": 5, "382": 5},
        },
    },
}


def detect_topic(query: str) -> dict | None:
    for topic in TOPICS.values():
        if re.search(topic["pattern"], query, re.IGNORECASE):
            return topic

    return None


# ============================================================
# INDEX
# ============================================================

STOP_WORDS = frozenset(
    "a an the of in to is are be by or and for on at as it its if i my me do "
    "does how what who when can any such with from that this has have was "
    "under which not shall may am someone there act law section".split()
)

# Everyday questions are mostly about these. Without a small advantage they
# drown among 800 other Acts with similar wording (railways, cantonments...).
MAIN_ACTS = frozenset({
    "constitution_of_india", "bns_2023", "bnss_2023", "bsa_2023",
    "contract_act", "transfer_of_property_act", "information_technology_act",
})
MAIN_ACT_WEIGHT = 1.25

# For a section whose whole title is in the question: "Kidnapping" answers
# "punishment for kidnapping" better than "Kidnapping for ransom" does.
TITLE_BONUS = 0.01

COLUMNS = "id, act, act_title, section, title, text, part, url, page"


def _document(row: sqlite3.Row) -> Document:
    metadata = {key: row[key] for key in row.keys() if key != "text"}
    return Document(page_content=row["text"], metadata=metadata)


def _act_of(document: Document) -> str:
    return document.metadata["act"]


def _section_of(document: Document) -> str:
    return document.metadata["section"]


def _title_pattern(title: str) -> re.Pattern[str]:
    """"The Hindu Marriage Act, 1955" is recognised as "hindu marriage act"."""

    name = re.sub(r"^the\s+|,?\s*\d{4}\W*$", "", title.strip(), flags=re.IGNORECASE)
    words = re.findall(r"\w+", name)

    return re.compile(r"\b" + r"\W+".join(map(re.escape, words)) + r"\b", re.IGNORECASE)


def _words(text: str) -> set[str]:
    """Significant words, without plural endings."""

    words = set(re.findall(r"\w+", text.lower())) - STOP_WORDS
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words}


class LegalIndex:
    """Searches the laws by meaning (Chroma), by keyword and by section (SQLite)."""

    def __init__(self, database: Path, vectorstore: Chroma):
        self.database = database
        self.vectorstore = vectorstore

        with self._connect() as db:
            self.acts: dict[str, str] = {
                row["act"]: row["act_title"]
                for row in db.execute("SELECT act, MAX(act_title) AS act_title FROM chunks GROUP BY act")
            }

        self._names = [(act, _title_pattern(title)) for act, title in self.acts.items()]
        self._names += [(act, p) for act, p in ACT_PATTERNS.items() if act in self.acts]

        for pattern, title_start in SHORT_NAMES:
            self._names += [
                (act, pattern)
                for act, title in self.acts.items()
                if title.lower().removeprefix("the ").startswith(title_start)
            ][:1]

    def _connect(self) -> sqlite3.Connection:
        # One connection per call: requests run in different threads.
        db = sqlite3.connect(f"file:{self.database}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        return db

    def _select(self, where: str, values: list) -> list[Document]:
        db = self._connect()
        try:
            return [_document(r) for r in db.execute(f"SELECT {COLUMNS} FROM chunks {where}", values)]
        finally:
            db.close()

    def find_acts(self, query: str) -> list[str]:
        """Acts named in the question, in order."""

        spans = [
            (match.start(), match.end(), act)
            for act, pattern in self._names
            if (match := pattern.search(query))
        ]

        # "Bankers Books Evidence Act" is not also the Evidence Act.
        outermost = [
            (start, act)
            for start, end, act in spans
            if not any(
                s <= start and end <= e and (e - s) > (end - start) for s, e, _ in spans
            )
        ]

        return list(dict.fromkeys(act for _, act in sorted(outermost)))

    def section(self, act: str, section: str) -> list[Document]:
        return self._select("WHERE act = ? AND section = ? ORDER BY part", [act, section])

    def _by_keyword(self, text: str, acts: list[str] | None) -> list[str]:
        words = {w for w in re.findall(r"\w+", text.lower()) if w not in STOP_WORDS}

        if not words:
            return []

        chosen = acts if acts else list(REPLACED_BY)
        condition = "IN" if acts else "NOT IN"
        db = self._connect()

        try:
            rows = db.execute(
                f"""
                SELECT c.id FROM chunks_fts JOIN chunks c ON c.rowid = chunks_fts.rowid
                WHERE chunks_fts MATCH ? AND c.act {condition} ({", ".join("?" * len(chosen))})
                ORDER BY bm25(chunks_fts, 4.0, 1.0, 1.0) LIMIT 60
                """,
                [" OR ".join(f'"{w}"' for w in sorted(words)), *chosen],
            )
            return [row["id"] for row in rows]
        finally:
            db.close()

    def _by_meaning(self, text: str, acts: list[str] | None) -> list[str]:
        where = {"act": {"$in": acts}} if acts else {"act": {"$nin": list(REPLACED_BY)}}
        found = self.vectorstore.similarity_search(text, k=60, filter=where)

        return [document.id for document in found if document.id]

    def search(
        self,
        text: str,
        acts: list[str] | None,
        k: int,
        topic: dict | None = None,
    ) -> list[Document]:
        """The k best sections, within the given Acts or all law in force.

        A long section is stored in several chunks, for example the definition
        in one and the punishment in another. The two best sections bring up
        to three of their matching chunks, the others only their best one. The
        opening is always included, since the main rule is usually there.
        """

        # Reciprocal rank fusion: high in either list is good, both is best.
        scores: dict[str, float] = defaultdict(float)

        for ranking in (self._by_meaning(text, acts), self._by_keyword(text, acts)):
            for rank, chunk_id in enumerate(ranking):
                scores[chunk_id] += 1 / (20 + rank)

        found = {
            document.metadata["id"]: document
            for document in self._select(f"WHERE id IN ({', '.join('?' * len(scores))})", list(scores))
        }

        if not acts:
            for chunk_id, document in found.items():
                if _act_of(document) in MAIN_ACTS:
                    scores[chunk_id] *= MAIN_ACT_WEIGHT

        asked = _words(text)

        for chunk_id, document in found.items():
            title = _words(document.metadata["title"]) - {"punishment", "definition", "defined"}

            if title and title <= asked:
                scores[chunk_id] += TITLE_BONUS

        # Best first within each section.
        matches: dict[tuple[str, str], list[Document]] = defaultdict(list)
        section_scores: dict[tuple[str, str], float] = {}

        for chunk_id in sorted(found, key=lambda i: -scores[i]):
            document = found[chunk_id]
            key = (_act_of(document), _section_of(document))
            matches[key].append(document)
            section_scores.setdefault(key, scores[chunk_id])

        for act, priorities in (topic["sections"] if topic else {}).items():
            if act not in acts if acts else act in REPLACED_BY:
                continue

            for section, priority in priorities.items():
                key = (act, section)

                if key not in matches:
                    if not (chunks := self.section(act, section)):
                        continue
                    matches[key] = chunks[:1]

                section_scores[key] = section_scores.get(key, 0) + priority * 0.01

        best = sorted(section_scores, key=lambda key: -section_scores[key])[:k]
        output: list[Document] = []

        for position, key in enumerate(best):
            chunks = matches[key][: 3 if position < 2 else 1]

            if all(d.metadata["part"] != 0 for d in chunks):
                chunks = self.section(*key)[:1] + chunks

            output.extend(sorted(chunks, key=lambda d: d.metadata["part"]))

        return output


# ============================================================
# MAIN RETRIEVER
# ============================================================

def _interleave(groups: list[list[Document]], k: int) -> list[Document]:
    output: list[Document] = []

    for position in range(max((len(g) for g in groups), default=0)):
        output.extend(g[position] for g in groups if position < len(g))

    return output[:k]


def retrieve(
    index: LegalIndex,
    query: str,
    k: int = 4,
    act: str | None = None,
) -> list[Document]:
    """
    Provisions relevant to a question, best first.

    An Act chosen by the caller, or Acts named in the question, limit the
    search. Otherwise only the law in force is searched.
    """

    analysis = analyze_query(query)
    acts = [act] if act else index.find_acts(query)
    section = analysis.section
    topic = detect_topic(query)

    logger.info("Query analysis: acts=%s section=%s", acts, section)

    if section:
        documents = _find_section(index, section, acts, k, only=bool(act))

        if documents:
            return documents

    if len(acts) > 1:
        return _interleave(
            [index.search(analysis.search_text, [a], k, topic) for a in acts], k
        )

    return index.search(analysis.search_text, acts or None, k, topic)


def _key_chunks(chunks: list[Document], limit: int) -> list[Document]:
    """Shorten a long section, keeping its opening and its punishments, which
    often come last, after pages of illustrations."""

    def priority(position: int) -> int:
        if position == 0:
            return 0
        return 1 if "punished with" in chunks[position].page_content else 2

    kept = sorted(range(len(chunks)), key=priority)[:limit]

    return [chunks[position] for position in sorted(kept)]


def _find_section(
    index: LegalIndex,
    section: str,
    acts: list[str],
    k: int,
    only: bool,
) -> list[Document]:
    """One numbered section, plus its counterpart in the Act that replaced it
    or in the other Acts named."""

    if acts:
        # The same number is a different law in another Act, so use the first
        # Act that has it and match the others on its text.
        source = next((a for a in acts if index.section(a, section)), None)
    else:
        # A bare number usually means the penal code, new or old.
        source = next(
            (a for a in ("ipc_1860", "bns_2023", *index.acts) if index.section(a, section)),
            None,
        )

    if source is None:
        # Our copy of the old Act may predate the section: go to the new one.
        for old in acts:
            if known := REPLACED_SECTIONS.get(old, {}).get(section):
                return _key_chunks(index.section(REPLACED_BY[old], known), k)

        return []

    found = index.section(source, section)

    if only:
        return _key_chunks(found, k)

    alone = source not in REPLACED_BY and len(acts) < 2
    groups = [_key_chunks(found, k if alone else 2)]
    others = [a for a in acts if a != source]

    if not acts and source == "ipc_1860" and index.section("bns_2023", section):
        groups.append(index.section("bns_2023", section)[:1])

    if not others and source in REPLACED_BY:
        others = [REPLACED_BY[source]]

    text = found[0].page_content[:600]

    for other in others:
        known = REPLACED_SECTIONS.get(source, {}).get(section)

        if known and other == REPLACED_BY[source] and index.section(other, known):
            groups.append(_key_chunks(index.section(other, known), 2))
            continue

        groups.append(index.search(text, [other], 1))

    return _interleave(groups, k)
