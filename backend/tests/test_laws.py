"""Tests for the India Code sync. They never touch the network."""

import hashlib
import io

import pytest
from langchain_core.documents import Document

from app.features.laws import india_code, index, store, sync


def record(uuid, number="1", text="Some law.", modified="2026-01-01T00:00:00Z", **extra):
    fields = {
        "dc.identifier.act_id": "ACT",
        "dc.identifier.section_number": number,
        "dc.identifier.section_page_note": text,
        "dc.title": f"Title {number}",
        "dc.identifier.repealed": "false",
        **extra,
    }
    return {
        "uuid": uuid,
        "handle": f"1/{uuid}",
        "lastModified": modified,
        "metadata": {name: [{"value": value}] for name, value in fields.items()},
    }


@pytest.fixture
def site(monkeypatch):
    """A fake India Code; change `site.records` to change what it publishes."""

    class Site:
        records: list = []
        published: int | None = None
        since: list = []

    def items(collection, since=None):
        Site.since.append(since)
        return iter(Site.records)

    monkeypatch.setattr(india_code, "items", items)
    monkeypatch.setattr(
        india_code, "count", lambda c: len(Site.records) if Site.published is None else Site.published
    )
    return Site


@pytest.fixture
def db(tmp_path):
    return store.connect(tmp_path / "laws.db")


def run(db, since=None, now="now"):
    return dict(sync.sync_table(db, "sections", since, now))


def test_html_becomes_readable_text():
    html = "<span>(<i>1</i>) Whoever&nbsp;steals</span><br/><p>shall be\npunished &amp; fined.</p>"
    assert india_code.html_to_text(html) == "(1) Whoever steals\nshall be punished & fined."


def test_unchanged_records_are_left_alone_even_if_touched(site, db):
    site.records = [record("a")]
    assert run(db) == {"added": 1, "removed": 0}
    site.records = [record("a", modified="2026-02-02T00:00:00Z")]
    assert run(db) == {"same": 1, "removed": 0}


def test_changed_text_is_updated_and_the_old_text_kept(site, db):
    site.records = [record("a", text="Three years.")]
    run(db)
    site.records = [record("a", text="Five years.")]
    assert run(db, since="x", now="later") == {"changed": 1}
    assert db.execute("SELECT text FROM sections").fetchone()[0] == "Five years."
    assert tuple(db.execute("SELECT text, replaced_at FROM section_history").fetchone()) == ("Three years.", "later")


def test_full_run_flags_removed_sections(site, db):
    site.records = [record(str(i), str(i)) for i in range(40)]
    run(db)
    site.records = site.records[1:]
    assert run(db)["removed"] == 1
    assert db.execute("SELECT number FROM sections WHERE removed_at IS NOT NULL").fetchone()[0] == "0"


def test_broken_site_does_not_remove_everything(site, db):
    site.records = [record(str(i), str(i)) for i in range(40)]
    run(db)
    site.records = site.records[:5]
    assert "removed" not in run(db)


def test_incomplete_read_does_not_remove_anything(site, db):
    site.records = [record(str(i), str(i)) for i in range(40)]
    run(db)
    site.records, site.published = site.records[1:], 40
    assert "removed" not in run(db)


def test_partial_run_never_removes(site, db):
    site.records = [record("a"), record("b")]
    run(db)
    site.records = [record("a")]
    assert "removed" not in run(db, since="x")


def test_second_run_asks_only_for_changes(site, tmp_path, monkeypatch):
    monkeypatch.setattr(sync, "sync_pdfs", lambda db, now: sync.Counter())
    site.records, site.since = [record("a")], []
    sync.sync(tmp_path / "laws.db")
    assert site.since == [None, None]
    site.since = []
    sync.sync(tmp_path / "laws.db")
    assert all(site.since)


@pytest.mark.parametrize("content, message", [
    (b"<html>error</html>", "not a PDF"),
    (b"%PDF-1.7 cut", "incomplete"),
])
def test_bad_downloads_are_rejected(tmp_path, monkeypatch, content, message):
    monkeypatch.setattr(india_code, "_open", lambda *a, **k: io.BytesIO(content))
    file = {
        "name": "a.pdf",
        "checkSum": {"value": hashlib.md5(content).hexdigest()},
        "_links": {"content": {"href": "x"}},
    }
    with pytest.raises(ValueError, match=message):
        india_code.download(file, tmp_path / "a.pdf")
    assert not list(tmp_path.iterdir())


def test_pdfs_are_compared_by_content_and_one_failure_does_not_stop_the_rest(db, tmp_path, monkeypatch):
    content = {"a": b"%PDF one %%EOF", "b": b"<html>error</html>"}
    monkeypatch.setattr(sync, "PDF_DIR", tmp_path / "pdfs")
    monkeypatch.setattr(sync, "PDF_LAWS", {"broken": "b", "good": "a"})
    monkeypatch.setattr(india_code, "item_by_handle", lambda h: {"handle": h, "name": h})
    monkeypatch.setattr(india_code, "original_files", lambda item: [{
        "name": item["name"],
        "checkSum": {"value": "never updated"},
        "_links": {"content": {"href": item["handle"]}},
    }])
    monkeypatch.setattr(india_code, "_open", lambda url, accept: io.BytesIO(content[url]))

    assert sync.sync_pdfs(db, "1") == {"failed": 1, "added": 1}
    assert sync.sync_pdfs(db, "2") == {"failed": 1, "same": 1}
    content["a"] = b"%PDF two %%EOF"
    assert sync.sync_pdfs(db, "3") == {"failed": 1, "changed": 1}


def test_newest_constitution_is_chosen(site):
    site.records = [
        {"name": "The Constitution of India in English 2024"},
        {"name": "The Constitution of India in English 2026"},
        {"name": "The Constitution of India in Tamil"},
    ]
    assert sync._latest_constitution()["name"].endswith("2026")


# ── Search index ────────────────────────────────────────────

class FakeVectors:
    def __init__(self):
        self.ids = {}

    def get(self, include):
        return {"ids": list(self.ids)}

    def add_texts(self, texts, metadatas, ids):
        self.ids.update(zip(ids, texts))

    def delete(self, ids):
        for i in ids:
            del self.ids[i]


def chunk(section, text):
    return index._finish({
        "act": "a", "act_title": "The A Act", "section": section, "title": "T",
        "text": text, "part": 0, "url": None, "page": None,
    })


def test_only_changed_chunks_are_embedded_again(db):
    vectors = FakeVectors()
    chunks = [chunk(str(i), "old") for i in range(20)]
    assert index.update_chunks(db, iter(chunks)) == (20, 0)
    assert index.update_vectors(db, vectors) == 20

    chunks[3] = chunk("3", "amended")
    assert index.update_chunks(db, iter(chunks)) == (1, 1)
    assert index.update_vectors(db, vectors) == 1
    assert set(vectors.ids) == {c["id"] for c in chunks}
    matches = db.execute("SELECT COUNT(*) FROM chunks_fts WHERE chunks_fts MATCH 'amended'")
    assert matches.fetchone()[0] == 1


def test_index_refuses_to_lose_most_of_the_law(db):
    index.update_chunks(db, iter([chunk(str(i), "x") for i in range(20)]))
    with pytest.raises(RuntimeError):
        index.update_chunks(db, iter([chunk("1", "x")]))
    assert db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 20


def test_contents_are_dropped_and_footnotes_returned_to_their_section():
    def part(section, page, text):
        return Document(page_content=text, metadata={"section": section, "page": page})

    kept = index.in_order([
        part("1", 1, "1. Title."), part("8", 1, "8. Gender."), part("12A", 1, "12A."),
        part("1", 2, "1. Title. This Act may be called..."), part("8", 2, "8. Gender. He means she."),
        part("2", 2, "2. Subs. by Act 5"), part("1950", 2, "1950. A year"),
        part("12", 3, "12. Courts. There shall be..."), part("12A", 3, "12A. Appeals. A person may..."),
    ])
    glued = index.in_order([part("144", 1, "144. Oral"), part("1145", 1, "1145. Cross"), part("146", 1, "146. Q"), part("147", 1, "147. W")])
    assert [d.metadata["section"] for d in glued] == ["144", "145", "146", "147"]
    assert [(d.metadata["section"], d.page_content[:5]) for d in kept] == [
        ("1", "1. Ti"), ("8", "8. Ge"), ("8", "2. Su"), ("8", "1950."), ("12", "12. C"), ("12A", "12A. "),
    ]


def test_schedule_entries_are_not_mistaken_for_sections():
    text = [
        "SEVENTH SCHEDULE\n", "21. Protection of life.\n",
        "395. Repeals.\n1[SEVENTH SCHEDULE\n21. Piracies.", "22. Railways.\nAPPENDIX I\nTHE FIRST SCHEDULE\n1. Land.",
    ]
    pages = [Document(page_content=t, metadata={"page": i}) for i, t in enumerate(text)]
    body, schedules = index.split_schedules(pages)
    assert [d.page_content for d in body] == ["SEVENTH SCHEDULE", "21. Protection of life.", "395. Repeals."]
    assert [(d.metadata["section"], d.metadata["page"]) for d in schedules] == [
        ("Seventh Schedule", 2), ("Seventh Schedule", 3), ("Appendix I", 3),
    ]
    assert index.provision("constitution_of_india", "Seventh Schedule") == "Seventh Schedule"
    assert index.provision("constitution_of_india", "21") == "Article 21"
