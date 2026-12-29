"""
Client for India Code (indiacode.gov.in), the Government of India's official
database of laws. It runs DSpace, which has a public JSON API.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

API = "https://indiacode.gov.in/server/api"
HEADERS = {"User-Agent": "legal-corpus-updater/1.0", "Accept": "application/json"}
PAGE_SIZE = 100  # the most the server returns
PAUSE_SECONDS = 0.3  # be polite: one request at a time, with a gap

# Collections inside the CENTRAL community. State laws are elsewhere, and
# include old local copies of central Acts, so never search the whole site.
ACTS = "69a0c1fb-7b22-4481-b16a-1dc59b5d02e6"
SECTIONS = "9a5b5f4a-4ccf-4cef-9820-0d33f8a6707f"


def _open(url: str, accept: str = "application/json"):
    request = urllib.request.Request(url, headers={**HEADERS, "Accept": accept})

    for attempt in range(5):
        try:
            return urllib.request.urlopen(request, timeout=60)
        except urllib.error.HTTPError as error:
            if error.code < 500 and error.code != 429:
                raise
            reason: Exception = error
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            reason = error

        wait = 2 ** (attempt + 1)
        logger.warning("%s; retrying in %ds", reason, wait)
        time.sleep(wait)

    raise RuntimeError(f"India Code did not answer: {url}") from reason


def get(path: str, **params: Any) -> dict[str, Any]:
    url = path if path.startswith("http") else API + path

    if params:
        url += "?" + urllib.parse.urlencode(params)

    time.sleep(PAUSE_SECONDS)

    with _open(url) as response:
        return json.load(response)


def _page(collection: str, query: str, page: int) -> tuple[int, int, list[dict]]:
    result = get(
        "/discover/search/objects",
        scope=collection,
        query=query,
        dsoType="item",
        size=PAGE_SIZE,
        page=page,
        sort="dc.date.accessioned,ASC",
    )["_embedded"]["searchResult"]

    items = [
        entry["_embedded"]["indexableObject"]
        for entry in result.get("_embedded", {}).get("objects", [])
    ]

    return result["page"]["totalElements"], result["page"]["totalPages"], items


def count(collection: str) -> int:
    return _page(collection, "*:*", 0)[0]


def items(collection: str, since: str | None = None) -> Iterator[dict]:
    """Every item, or those modified since an ISO timestamp."""

    query = f"lastModified:[{since} TO *]" if since else "*:*"
    page, pages = 0, 1

    while page < pages:
        total, pages, found = _page(collection, query, page)

        if page % 20 == 0:
            logger.info("%d of %d records", page * PAGE_SIZE, total)

        yield from found
        page += 1


def field(item: dict, name: str) -> str:
    values = item["metadata"].get(name)
    return (values[0]["value"] or "").strip() if values else ""


def item_by_handle(handle: str) -> dict:
    return get("/pid/find", id=f"hdl:{handle}")


def original_files(item: dict) -> list[dict]:
    bundles = get(item["_links"]["bundles"]["href"], embed="bitstreams")

    return [
        file
        for bundle in bundles["_embedded"]["bundles"]
        if bundle["name"] == "ORIGINAL"
        for file in bundle["_embedded"]["bitstreams"]["_embedded"]["bitstreams"]
    ]


def download(file: dict, target: Path) -> str:
    """Save a file if it is a whole PDF, and return the MD5 of its content.

    The published checksum is only compared, not enforced: India Code has
    replaced files, such as the 2026 Constitution, without updating it.
    """

    with _open(file["_links"]["content"]["href"], accept="*/*") as response:
        content = response.read()

    if not content.startswith(b"%PDF"):
        raise ValueError(f"{file['name']} is not a PDF")

    if b"%%EOF" not in content[-2048:]:
        raise ValueError(f"{file['name']} is incomplete")

    md5 = hashlib.md5(content).hexdigest()

    if md5 != file["checkSum"]["value"]:
        logger.info("%s does not match its published checksum", file["name"])

    partial = target.with_suffix(".part")
    partial.write_bytes(content)
    partial.replace(target)

    return md5


class _TextExtractor(HTMLParser):
    BREAKS = {"br", "p", "hr", "div", "center", "tr", "li", "table"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self.BREAKS:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("p", "center", "div", "tr"):
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        # Line ends inside the HTML source are only spaces.
        self.parts.append(" ".join(data.split("\n")))


def html_to_text(html: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(html)
    extractor.close()

    lines = (" ".join(line.split()) for line in "".join(extractor.parts).split("\n"))

    return "\n".join(line for line in lines if line)
