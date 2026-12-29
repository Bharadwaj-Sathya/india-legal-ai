"""
Read the laws as a book: the list of laws, the contents of one, and the text
of a section. Search is in rag/retriever.py.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from app.features.laws import store
from app.features.laws.index import PDF_TITLES, act_key
from app.features.rag.query_analyzer import REPLACED_BY, REPLACED_SECTIONS

# Short name -> how the title starts, without "The".
SHORT_NAMES = {
    "BNS": "bharatiya nyaya sanhita",
    "BNSS": "bharatiya nagarik suraksha",
    "BSA": "bharatiya sakshya",
    "IPC": "indian penal code",
    "CrPC": "code of criminal procedure",
    "CPC": "code of civil procedure",
    "POCSO": "protection of children from sexual",
    "RTI": "right to information",
    "NDPS": "narcotic drugs and psychotropic",
    "PMLA": "prevention of money-laundering",
    "UAPA": "unlawful activities (prevention)",
    "RERA": "real estate (regulation",
    "GST": "central goods and services tax",
    "IBC": "insolvency and bankruptcy",
    "FEMA": "foreign exchange management",
    "POSH": "sexual harassment of women at workplace",
    "DPDP": "digital personal data protection",
    "IT Act": "information technology",
}

# New section -> the old one, for each new Act.
REPLACES = {
    REPLACED_BY[old]: {new: (old, number) for number, new in pairs.items()}
    for old, pairs in REPLACED_SECTIONS.items()
}


def _connect(path: Path) -> closing[sqlite3.Connection]:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return closing(db)


def _short_name(title: str) -> str | None:
    name = title.lower().removeprefix("the ")
    return next((short for short, start in SHORT_NAMES.items() if name.startswith(start)), None)


@lru_cache(maxsize=1)
def laws(path: Path = store.DEFAULT_PATH) -> dict[str, dict]:
    """Every law we hold, by key. Read once: restart after updating the laws."""

    with _connect(path) as db:
        records = {
            act_key(row["title"], row["year"], row["number"]): row
            for row in db.execute("SELECT * FROM acts WHERE removed_at IS NULL")
        }
        rows = db.execute(
            "SELECT act, MAX(act_title) AS title, COUNT(DISTINCT section) AS sections "
            "FROM chunks GROUP BY act"
        ).fetchall()

    found = {}

    for row in rows:
        record = records.get(row["act"])
        found[row["act"]] = {
            "id": row["act"],
            "title": row["title"],
            "short_name": _short_name(row["title"]),
            "sections": row["sections"],
            "in_force_from": (record["in_force_from"] or None) if record else None,
            "ministry": (record["ministry"] or None) if record else None,
            "url": f"https://indiacode.gov.in/handle/{record['handle']}" if record else None,
            "replaced_by": REPLACED_BY.get(row["act"]),
            "record": record["act_id"] if record else None,
        }

    return dict(sorted(found.items(), key=lambda item: item[1]["title"].lower().removeprefix("the ")))


def _order(number: str) -> tuple[int, int, str]:
    """Sections by number, then the schedules in their printed order."""

    match = re.match(r"(\d+)(.*)", number)
    return (0, int(match[1]), match[2]) if match else (1, 0, "")


def _title_in(text: str) -> str:
    """The title a PDF prints before the text: "25. Confession to police.--No..."."""

    start = re.match(r"\W*(?:\d{1,2}\W*\[)?\W*\d+[A-Z]*\s*\.\s*(?:\d*\[)?", text)
    rest = text[start.end():] if start else ""

    # "[Definition of Queen.] Rep. by the A.O. 1950."
    gone = re.match(r"\[?([^\]—–]{3,220}?)[.\s]*\]?[.\s]*(?:[—–]+\s*)?(Rep\.|Repealed|Omitted)", rest)
    # "Fundamental duties.—It shall be the duty"; a few have no full stop
    dash = re.match(r"(.{3,260}?)\s*[.”][\s.\]”]*[—–]", rest, re.DOTALL) or re.match(r"(.{3,220}?)[\s\]]*[—–]", rest, re.DOTALL)

    if gone:
        title = f"{gone[1].strip(' .[]')} ({'omitted' if gone[2] == 'Omitted' else 'repealed'})"
    else:
        title = dash[1] if dash else rest.split("\n")[0][:120]

    return re.sub(r"\s+", " ", title).replace(" -", "-").strip(" .[]")


@lru_cache(maxsize=32)
def contents(act: str, path: Path = store.DEFAULT_PATH) -> list[dict]:
    """The sections of a law, in order."""

    law = laws(path)[act]

    with _connect(path) as db:
        if act in PDF_TITLES:
            rows = db.execute(
                "SELECT section, text FROM chunks WHERE act = ? AND part = 0 ORDER BY page", [act]
            ).fetchall()
            rows.sort(key=lambda row: _order(row["section"]))
            return [{"number": row["section"], "title": _title_in(row["text"])} for row in rows]

        rows = db.execute(
            "SELECT number, title FROM sections WHERE act_id = ? AND removed_at IS NULL AND text != '' "
            "ORDER BY position IS NULL, position",
            [law["record"]],
        )
        found = {row["number"].upper(): row["title"].rstrip(". ") for row in rows if row["number"]}
        return [{"number": number, "title": title} for number, title in found.items()]


def join_parts(parts: list[str]) -> str:
    """Undo the chunking: neighbouring chunks repeat a little text."""

    text = parts[0]

    for part in parts[1:]:
        repeated = next((n for n in range(min(300, len(part)), 9, -1) if text.endswith(part[:n])), 0)
        text += part[repeated:] if repeated else "\n" + part

    return text


def tidy_pdf(text: str) -> str:
    """Drop page headers and footers, and join lines that were only broken to fit the page."""

    text = re.sub(r"\n?[ \t]*IndiaCode[ \t]*(?:\n[ \t]*\d+[ \t]*(?=\n|$))?", "", text)
    text = re.sub(r"\n[ \t]*\d*[ \t]*THE CONSTITUTION OF INDIA[ \t]*(?:\n?[ \t]*\(Part[^)\n]*\))?[^\n]*", "", text)
    # The end of a footnote whose start was removed: "(w.e.f. 14-1-2019)."
    text = re.sub(r"(?<=[a-z:;.,—])\s*\n[ \t]*(?:\(C\.O\. \d+\),?[ \t]*)?\(w\.e\.f\.[^)\n]*\)[.,]*[ \t]*(?=\n|$)", "", text)
    starts_line = r"\(Articles?\b|List [IVX]+\s*[—–-]|\(\w{1,4}\)|\d+[A-Z]*\.|\d*\[|Explanation|Illustration|Provided|Exception|[A-Z]{4,}"
    return re.sub(rf"(?<![.:;—–])[ \t]*\n(?!\s*(?:{starts_line}))[ \t]*(?=\S)", " ", text).strip()


def section(act: str, number: str, path: Path = store.DEFAULT_PATH) -> dict | None:
    """One section with its full text, its neighbours and its old or new version."""

    law = laws(path).get(act)
    entries = contents(act, path) if law else []
    place = next((i for i, entry in enumerate(entries) if entry["number"] == number.upper() or entry["number"] == number), None)

    if place is None:
        return None

    number = entries[place]["number"]
    footnote, url, page = "", None, None

    with _connect(path) as db:
        if act in PDF_TITLES:
            rows = db.execute(
                "SELECT text, page FROM chunks WHERE act = ? AND section = ? ORDER BY part", [act, number]
            ).fetchall()
            text, page = tidy_pdf(join_parts([row["text"] for row in rows])), rows[0]["page"]
        else:
            rows = db.execute(
                "SELECT text, footnote, handle FROM sections WHERE act_id = ? AND UPPER(number) = ? "
                "AND removed_at IS NULL AND text != ''",
                [law["record"], number],
            ).fetchall()
            text = "\n\n".join(row["text"] for row in rows)
            footnote = "\n".join(row["footnote"] for row in rows if row["footnote"])
            url = f"https://indiacode.gov.in/handle/{rows[0]['handle']}"

    return {
        "act": act,
        "act_title": law["title"],
        **entries[place],
        "text": text,
        "footnote": footnote,
        "url": url,
        "page": page,
        "previous": entries[place - 1]["number"] if place else None,
        "next": entries[place + 1]["number"] if place + 1 < len(entries) else None,
        "counterpart": _counterpart(act, number, path),
    }


def _counterpart(act: str, number: str, path: Path) -> dict | None:
    """The section that replaced this one, or the one it replaced."""

    if new := REPLACED_SECTIONS.get(act, {}).get(number):
        other, number, relation = REPLACED_BY[act], new, "replaced_by"
    elif old := REPLACES.get(act, {}).get(number):
        (other, number), relation = old, "replaces"
    else:
        return None

    return {"relation": relation, "act": other, "act_title": laws(path)[other]["title"], "number": number}


def comparisons(path: Path = store.DEFAULT_PATH) -> list[dict]:
    """Old sections whose replacement we have checked, for each replaced law."""

    output = []

    for old, pairs in REPLACED_SECTIONS.items():
        titles = {
            act: {entry["number"]: entry["title"] for entry in contents(act, path)}
            for act in (old, REPLACED_BY[old])
        }
        output.append({
            "old": {key: laws(path)[old][key] for key in ("id", "title", "short_name")},
            "new": {key: laws(path)[REPLACED_BY[old]][key] for key in ("id", "title", "short_name")},
            "pairs": [
                {"old": number, "new": new, "title": titles[old].get(number) or titles[REPLACED_BY[old]].get(new, "")}
                for number, new in sorted(pairs.items(), key=lambda pair: _order(pair[0]))
            ],
        })

    return output
