"""
Bring the local copy of the laws up to date with India Code.

    python -m app.features.laws.sync           only what changed since last time
    python -m app.features.laws.sync --full    everything; also finds removals

The first run is always full and takes about 15 minutes.
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.features.laws import india_code, store

logger = logging.getLogger(__name__)

PDF_DIR = store.DEFAULT_PATH.parent / "official_pdfs"

# Laws India Code publishes only as a PDF: the Constitution, and the Acts
# replaced in 2024 that still apply to older cases.
PDF_LAWS = {
    "constitution_of_india": None,  # the newest edition, looked up each time
    "ipc_1860": "123456789/488475",
    # The central record is a scan of the 1973 original; this one, under Delhi,
    # has every amendment up to 2018.
    "crpc_1973": "123456789/551215",
    "evidence_act_1872": "123456789/488783",
}
CONSTITUTION = "d5475e8d-1998-4ac8-8694-82f941074bb7"

# A full run that finds far fewer records than we hold means the site is
# broken, not that Parliament repealed half the statute book.
MIN_SHARE_OF_KNOWN = 0.95


def act_row(item: dict) -> dict:
    get = lambda name: india_code.field(item, name)  # noqa: E731

    return {
        "uuid": item["uuid"],
        "act_id": get("dc.identifier.act_id"),
        "title": get("dc.title").rstrip(". "),
        "number": get("dc.identifier.act_number"),
        "year": get("dc.date.act_year"),
        "enacted": get("dc.date.enact_date"),
        "in_force_from": get("dc.date.enforcement_date"),
        "ministry": get("dc.identifier.ministry_name"),
        "handle": item["handle"],
        "modified": item["lastModified"],
    }


def section_row(item: dict) -> dict:
    get = lambda name: india_code.field(item, name)  # noqa: E731
    position = get("dc.identifier.order_number")

    return {
        "uuid": item["uuid"],
        "act_id": get("dc.identifier.act_id"),
        "number": get("dc.identifier.section_number").rstrip(". "),
        "title": india_code.html_to_text(get("dc.title")),
        "text": india_code.html_to_text(get("dc.identifier.section_page_note")),
        "footnote": india_code.html_to_text(get("dc.identifier.section_footnote")),
        "position": int(position) if position.isdigit() else None,
        "repealed": int(get("dc.identifier.repealed") == "true"),
        "handle": item["handle"],
        "modified": item["lastModified"],
    }


TABLES = {
    "acts": (india_code.ACTS, act_row),
    "sections": (india_code.SECTIONS, section_row),
}


def sync_table(
    db: sqlite3.Connection, table: str, since: str | None, now: str
) -> Counter:
    collection, to_row = TABLES[table]
    results: Counter = Counter()
    seen: set[str] = set()

    for item in india_code.items(collection, since):
        if item["uuid"] in seen:
            continue

        seen.add(item["uuid"])
        results[store.save(db, table, to_row(item), now)] += 1

        # Keep progress, so an interrupted run does not start from nothing.
        if len(seen) % 1000 == 0:
            db.commit()

    published = india_code.count(collection)

    if since is None:
        known = db.execute(
            f"SELECT COUNT(*) FROM {table} WHERE removed_at IS NULL"
        ).fetchone()[0]

        # Records can shift between pages while reading, so only treat the
        # missing ones as removed when the read was complete.
        if len(seen) == published and len(seen) >= known * MIN_SHARE_OF_KNOWN:
            results["removed"] = store.mark_removed(db, table, seen, now)
        else:
            logger.warning(
                "%s: read %d of %d published, %d known; not marking removals",
                table, len(seen), published, known,
            )

    db.commit()
    held = db.execute(f"SELECT COUNT(*) FROM {table} WHERE removed_at IS NULL").fetchone()[0]

    if held != published:
        logger.warning(
            "%s: we hold %d but %d are published; run with --full", table, held, published
        )

    logger.info("%s: %s", table, dict(results))
    return results


def sync_pdfs(db: sqlite3.Connection, now: str) -> Counter:
    """Download every PDF each time: the site's own record of a file does not
    always change when the file does. One bad PDF does not stop the others."""

    results: Counter = Counter()
    PDF_DIR.mkdir(parents=True, exist_ok=True)

    for name, handle in PDF_LAWS.items():
        try:
            item = india_code.item_by_handle(handle) if handle else _latest_constitution()
            md5 = india_code.download(
                india_code.original_files(item)[0], PDF_DIR / f"{name}.pdf"
            )
        except Exception:
            logger.exception("%s: could not be updated; keeping the copy we have", name)
            results["failed"] += 1
            continue

        old = db.execute("SELECT md5 FROM files WHERE name = ?", [name]).fetchone()

        if old and old["md5"] == md5:
            results["same"] += 1
            continue

        db.execute(
            "INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?)", [name, md5, item["handle"], now]
        )
        db.commit()
        results["changed" if old else "added"] += 1
        logger.info("New copy of %s (%s)", name, item["name"])

    return results


def _latest_constitution() -> dict:
    """The newest "Constitution of India in English <year>"."""

    editions = [
        item
        for item in india_code.items(CONSTITUTION)
        if item["name"].startswith("The Constitution of India in English")
    ]

    if not editions:
        raise RuntimeError("No English Constitution found on India Code")

    return max(editions, key=lambda item: item["name"])


def sync(path: Path = store.DEFAULT_PATH, full: bool = False) -> Counter:
    db = store.connect(path)
    started = datetime.now(timezone.utc)
    now = started.isoformat()

    last = db.execute(
        "SELECT MAX(started_at) FROM runs WHERE finished_at IS NOT NULL"
    ).fetchone()[0]
    since = None

    if last and not full:
        # Overlap by a day in case the clocks or their search index lag.
        overlap = datetime.fromisoformat(last) - timedelta(days=1)
        since = overlap.strftime("%Y-%m-%dT%H:%M:%SZ")

    total: Counter = Counter()

    for table in TABLES:
        total += sync_table(db, table, since, now)

    total += sync_pdfs(db, now)

    db.execute(
        "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?)",
        [
            now,
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "changes" if since else "full",
            total["added"], total["changed"], total["removed"],
        ],
    )
    db.commit()
    db.close()

    return total


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    parser = argparse.ArgumentParser(description="Update the local copy of the laws")
    parser.add_argument("--full", action="store_true", help="read everything again")
    outcome = sync(full=parser.parse_args().full)
    print(dict(outcome))
    raise SystemExit(1 if outcome["failed"] else 0)
