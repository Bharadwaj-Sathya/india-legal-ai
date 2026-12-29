"""Tests for reading laws page by page."""

import pytest

from app.features.laws import index, library, store


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "laws.db"
    db = store.connect(path)
    db.execute(
        "INSERT INTO acts (uuid, act_id, title, number, year, handle, modified, hash) "
        "VALUES ('a', 'BNS', 'The Bharatiya Nyaya Sanhita, 2023', '45', '2023', '1/1', '', '')"
    )
    for position, (number, text) in enumerate([("317", "Stolen."), ("318", "Cheating."), ("318A", "")]):
        db.execute(
            "INSERT INTO sections VALUES (?, 'BNS', ?, ?, ?, 'Note', ?, 0, '1/2', '', '', NULL)",
            [number, number, f"Title {number}.", text, position],
        )

    def pdf(section, text, part=0, page=1):
        return index._finish({
            "act": "ipc_1860", "act_title": "The Indian Penal Code, 1860", "section": section,
            "title": "", "text": text, "part": part, "url": None, "page": page,
        })

    index.update_chunks(db, iter([
        *index.api_chunks(db),
        pdf("420", "420. Cheating and dishonestly inducing\ndelivery.—Whoever cheats and thereby induces", page=9),
        pdf("420", "and thereby induces the person deceived.", part=1, page=9),
        pdf("99", "99. Acts against which there is no right.––There is", page=3),
        pdf("Schedule", "SCHEDULE\nForms", page=2),
    ]))
    db.close()
    library.laws.cache_clear()
    library.contents.cache_clear()
    yield path
    library.laws.cache_clear()
    library.contents.cache_clear()


def test_laws_are_listed_by_name(path):
    assert [(law["id"], law["short_name"], law["sections"]) for law in library.laws(path).values()] == [
        ("bns_2023", "BNS", 2), ("ipc_1860", "IPC", 3),
    ]


def test_contents_are_in_order_with_titles(path):
    assert library.contents("bns_2023", path) == [
        {"number": "317", "title": "Title 317"}, {"number": "318", "title": "Title 318"},
    ]
    assert library.contents("ipc_1860", path) == [
        {"number": "99", "title": "Acts against which there is no right"},
        {"number": "420", "title": "Cheating and dishonestly inducing delivery"},
        {"number": "Schedule", "title": ""},
    ]


def test_section_has_whole_text_neighbours_and_replacement(path):
    old = library.section("ipc_1860", "420", path)
    assert old["text"].endswith("Whoever cheats and thereby induces the person deceived.")
    assert (old["previous"], old["next"], old["page"]) == ("99", "Schedule", 9)
    assert (old["counterpart"]["relation"], old["counterpart"]["number"]) == ("replaced_by", "318")

    new = library.section("bns_2023", "318", path)
    assert (new["text"], new["footnote"], new["next"]) == ("Cheating.", "Note", None)
    assert (new["counterpart"]["act"], new["counterpart"]["number"]) == ("ipc_1860", "420")


def test_unknown_sections_are_not_found(path):
    assert library.section("bns_2023", "999", path) is None
    assert library.section("no_such_act", "1", path) is None


def test_page_breaks_are_removed_but_clauses_keep_their_lines():
    text = "Whoever\ncheats\nIndiaCode\n91\nshall:\n(a) pay; or\n(b) be\njailed."
    assert library.tidy_pdf(text) == "Whoever cheats shall:\n(a) pay; or\n(b) be jailed."


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("51A. Fundamental duties.—It shall be the duty of every citizen", "Fundamental duties"),
        ("9[4. Extension of Code to extra-territorial offences.—The provisions", "Extension of Code to extra-territorial offences"),
        ("26. Freedom to manage religious affairs .—Subject to public order", "Freedom to manage religious affairs"),
        ("13. [Definition of “Queen”.] Omitted by the A.O. 1950.", "Definition of “Queen” (omitted)"),
        ("2. [Repeal of enactments.].––Rep. by the Repealing Act, 1938", "Repeal of enactments (repealed)"),
    ],
)
def test_title_in_pdf_text(text, title):
    assert library._title_in(text) == title


def test_tidy_pdf_drops_headers_and_footnote_ends():
    text = "(d) to move freely;\n (w.e.f. 14-1-2019).\n10 THE CONSTITUTION OF INDIA\n(Part III.—Fundamental Rights)\n(e) to reside"
    assert library.tidy_pdf(text) == "(d) to move freely;\n(e) to reside"
