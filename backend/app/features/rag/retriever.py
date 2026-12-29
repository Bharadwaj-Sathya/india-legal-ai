from __future__ import annotations

import logging
import re
from typing import Any

from langchain_chroma import Chroma
from langchain_core.documents import Document

from app.features.rag.query_analyzer import analyze_query

logger = logging.getLogger(__name__)


# ============================================================
# TOPICS
# ============================================================

# Common questions and the provisions that answer them. Section numbers
# only mean something within an Act, so priorities are stored per Act.
# The first topic whose pattern matches the user's question is used.
TOPICS: dict[str, dict[str, Any]] = {
    "arrest": {
        "pattern": r"\barrest|\bdetain|\bdetention|\bcustody",
        "keywords": ["arrest", "grounds of arrest", "magistrate", "custody"],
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
        "keywords": ["bail", "bond", "sureties", "non-bailable"],
        "sections": {
            "bnss_2023": {"478": 10, "480": 10, "482": 9, "483": 8, "479": 7},
            "crpc_1973": {"436": 10, "437": 10, "438": 9, "439": 8, "436A": 7},
        },
    },
    "murder": {
        "pattern": r"\bmurder|\bhomicide",
        "keywords": ["murder", "culpable homicide", "death"],
        "sections": {
            "bns_2023": {"103": 12, "101": 11, "105": 7, "100": 7},
            "ipc_1860": {"302": 12, "300": 11, "304": 7, "299": 7},
        },
    },
    "cheating": {
        "pattern": r"\bcheat",
        "keywords": ["cheating", "dishonestly", "deceiving"],
        "sections": {
            "bns_2023": {"318": 12, "319": 8},
            "ipc_1860": {"420": 12, "415": 11, "417": 8, "416": 6},
        },
    },
    "theft": {
        "pattern": r"\btheft|\bsteal|\bstolen",
        "keywords": ["theft", "dishonestly", "movable property"],
        "sections": {
            "bns_2023": {"303": 12, "305": 7, "304": 6, "306": 5, "307": 5},
            "ipc_1860": {"379": 12, "378": 11, "380": 7, "381": 5, "382": 5},
        },
    },
}


def detect_topic(query: str) -> dict[str, Any] | None:
    for topic in TOPICS.values():
        if re.search(topic["pattern"], query, re.IGNORECASE):
            return topic

    return None


# ============================================================
# EXACT SEARCH
# ============================================================

def _act_of(document: Document) -> str:
    return str(document.metadata.get("act", ""))


def _section_of(document: Document) -> str:
    return str(document.metadata.get("section", ""))


def _get(vectorstore: Chroma, where: dict[str, Any]) -> list[Document]:
    results = vectorstore.get(where=where)

    documents = [
        Document(page_content=content, metadata=metadata or {})
        for content, metadata in zip(results["documents"], results["metadatas"])
    ]

    documents.sort(key=lambda d: d.metadata.get("chunk_id", 0))

    # A section also appears in the table of contents as a bare title.
    # Drop those when the real text is there too.
    has_text = {
        (_act_of(d), _section_of(d)) for d in documents if not _is_title_only(d)
    }

    return [
        d
        for d in documents
        if not _is_title_only(d) or (_act_of(d), _section_of(d)) not in has_text
    ]


def _is_title_only(document: Document) -> bool:
    return len(document.page_content) < 200 and "\n" not in document.page_content.strip()


def section_search(
    vectorstore: Chroma,
    section: str,
    k: int = 5,
    act: str | None = None,
) -> list[Document]:
    """Documents of one exact section, optionally within one Act."""

    where: dict[str, Any] = {"section": section}

    if act:
        where = {"$and": [where, {"act": act}]}

    documents = _get(vectorstore, where)

    if act:
        return documents[:k]

    # The same number exists in many Acts: show some of each.
    by_act: dict[str, list[Document]] = {}

    for document in documents:
        by_act.setdefault(_act_of(document), []).append(document)

    return _interleave(list(by_act.values()), k)


# ============================================================
# RANKING
# ============================================================

def keyword_score(document: Document, keywords: list[str]) -> float:
    """Keyword matches, worth more in the section title. Capped so that a
    long keyword list cannot outweigh everything else."""

    content = document.page_content.lower()
    title = str(document.metadata.get("section_title", "")).lower()

    score = 0.0

    for keyword in {k.lower().strip() for k in keywords}:
        if not keyword:
            continue
        if keyword in title:
            score += 2.0
        if keyword in content:
            score += 0.5

    return min(score, 6.0)


def _interleave(groups: list[list[Document]], k: int) -> list[Document]:
    output: list[Document] = []

    for position in range(max((len(g) for g in groups), default=0)):
        output.extend(g[position] for g in groups if position < len(g))

    return output[:k]


def _ranked_search(
    vectorstore: Chroma,
    search_query: str,
    k: int,
    act: str | None,
    likely_act: str | None,
    topic: dict[str, Any] | None,
    keywords: list[str],
) -> list[Document]:
    """Semantic search plus the topic's key provisions, reranked, with one
    result per section of each Act."""

    candidates = vectorstore.similarity_search(
        search_query,
        k=max(k * 10, 40),
        filter={"act": act} if act else None,
    )

    ranks = {d.metadata.get("chunk_id"): i for i, d in enumerate(candidates)}
    priorities: dict[str, dict[str, int]] = topic["sections"] if topic else {}

    for topic_act, sections in priorities.items():
        if act and topic_act != act:
            continue

        found = _get(
            vectorstore,
            {"$and": [{"act": topic_act}, {"section": {"$in": list(sections)}}]},
        )
        candidates.extend(
            d for d in found if d.metadata.get("chunk_id") not in ranks
        )

    def score(document: Document) -> float:
        rank = ranks.get(document.metadata.get("chunk_id"), len(ranks))
        document_act = _act_of(document)

        total = 6.0 / (1 + rank / 5)
        total += keyword_score(document, keywords)
        total += priorities.get(document_act, {}).get(_section_of(document), 0)

        if likely_act and document_act == likely_act:
            total += 2.0
        if _is_title_only(document):
            total -= 5.0

        return total

    seen: set[tuple[str, str]] = set()
    output: list[Document] = []

    for document in sorted(candidates, key=score, reverse=True):
        key = (_act_of(document), _section_of(document))

        if key in seen:
            continue

        seen.add(key)
        output.append(document)

    return output[:k]


# ============================================================
# MAIN RETRIEVER
# ============================================================

def retrieve(
    vectorstore: Chroma,
    query: str,
    k: int = 5,
    filter: dict[str, Any] | None = None,
) -> list[Document]:
    """
    Retrieve the provisions most relevant to a legal question.

    Acts chosen by the caller or named in the question limit the search.
    The model's own guess at the Act only nudges the ranking, because a
    wrong guess would otherwise hide the right answer.
    """

    analysis = analyze_query(query)

    acts: list[str] = (
        [filter["act"]] if filter and "act" in filter else analysis["acts"]
    )
    likely_act = analysis["act"]
    section = analysis["section"]
    topic = detect_topic(query)
    keywords = analysis["keywords"] + (topic["keywords"] if topic else [])

    logger.info(
        "Query analysis: acts=%s likely_act=%s section=%s", acts, likely_act, section
    )

    def ranked(search_query: str, act: str | None) -> list[Document]:
        return _ranked_search(
            vectorstore, search_query, k, act, likely_act, topic, keywords
        )

    # Several Acts named: take results from each of them in turn.
    if len(acts) > 1:
        search_query = analysis["search_query"]
        exact: dict[str, list[Document]] = {}

        # The same number is a different law in another Act, so use the
        # first Act that has it and match the others on its text.
        if section:
            for act in acts:
                if found := section_search(vectorstore, section, k, act):
                    exact[act] = found
                    search_query = found[0].page_content[:600]
                    break

        return _interleave(
            [exact.get(act) or ranked(search_query, act) for act in acts], k
        )

    act = acts[0] if acts else None

    if section:
        documents = section_search(vectorstore, section, k, act or likely_act)

        if not documents and not act:
            documents = section_search(vectorstore, section, k)

        if documents:
            return documents

    return ranked(analysis["search_query"], act)
