"""Tests for parsing, query analysis and retrieval. No Ollama or vector DB needed."""

import sqlite3
from collections import Counter

import pytest
from langchain_core.documents import Document

from app.features.laws.index import update_chunks
from app.features.rag.generator import build_messages, old_law_note, stream_answer
from app.features.rag.parser import extract_section_heading, is_footnote, parse_legal_sections
from app.features.rag.query_analyzer import analyze_query
from app.features.rag.retriever import LegalIndex, detect_topic, retrieve


ACT_TITLES = {
    "bns_2023": "The Bharatiya Nyaya Sanhita, 2023",
    "bnss_2023": "The Bharatiya Nagarik Suraksha Sanhita, 2023",
    "ipc_1860": "The Indian Penal Code, 1860",
    "crpc_1973": "The Code of Criminal Procedure, 1973",
    "evidence_act_1872": "The Indian Evidence Act, 1872",
    "contract_act": "The Indian Contract Act, 1872",
    "constitution_of_india": "The Constitution of India",
}


class FakeVectors:
    """Returns every allowed chunk in order, with the Chroma filters we use."""

    def __init__(self, chunks):
        self.chunks = chunks

    def similarity_search(self, query, k, filter):
        (operator, acts), = filter["act"].items()
        allowed = [c for c in self.chunks if (c["act"] in acts) == (operator == "$in")]
        return [Document(id=c["id"], page_content="", metadata={}) for c in allowed][:k]


def make_chunks(*sections):
    parts = Counter()
    chunks = []

    for i, (act, section, text, *title) in enumerate(sections):
        chunks.append({
            "id": f"c{i}", "act": act, "act_title": ACT_TITLES.get(act, act), "section": section,
            "title": title[0] if title else "", "text": text, "part": parts[act, section],
            "url": None, "page": None,
        })
        parts[act, section] += 1

    return chunks


@pytest.fixture
def make_index(tmp_path):
    def make(*sections):
        chunks = make_chunks(*sections)
        db = sqlite3.connect(tmp_path / "laws.db")
        update_chunks(db, iter(chunks))
        db.close()
        return LegalIndex(tmp_path / "laws.db", FakeVectors(chunks))

    return make


def documents(*sections):
    return [
        Document(page_content=c["text"], metadata={k: v for k, v in c.items() if k != "text"})
        for c in make_chunks(*sections)
    ]


def found(documents):
    return [(d.metadata["act"], d.metadata["section"]) for d in documents]


# ── Parser ──────────────────────────────────────────────────

@pytest.mark.parametrize("line, section", [
    ("57.Whoever abets the commission of an offence", "57"),
    ("1.(1) This Act may be called the Bharatiya Nyaya Sanhita, 2023.", "1"),
    ("420. Cheating and dishonestly inducing delivery", "420"),
    ("50A. Obligation of person making arrest", "50A"),
    ("1[106. Duration of certain leases", "106"),
    ("368. 1[Power of Parliament to amend the Constitution", "368"),
    ("\uf02a\uf02a1[370. Temporary provisions", "370"),
    ("'*[21A. The State  shall provide free and compulsory", "21A"),
])
def test_section_headings(line, section):
    assert extract_section_heading(line)[0] == section


@pytest.mark.parametrize("line", ["20.7.1994 is the date", "2.50 rupees", "21)] as may be mentioned in the order", "1Cl. of the Bill"])
def test_numbers_are_not_headings(line):
    assert extract_section_heading(line) is None


@pytest.mark.parametrize("line, expected", [
    ("3. Subs. by s. 33, ibid., for s. 68.", True),
    ("2. S. 60A and 60B ins. by s. 23, ibid.", True),
    ("3. The word “Hindu” omitted by s. 3, ibid.", True),
    ("9. Cf. the Code of Civil Procedure, 1908, s. 2.", True),
    ("1. See now the Indian Succession Act, 1925.", True),
    ("2. Repeal of Acts.", False),
    ("5. The State shall protect every citizen.", False),
])
def test_footnotes(line, expected):
    assert is_footnote(line) is expected


def test_citation_number_does_not_take_over_the_next_section():
    page = Document(page_content="(1981) SCC (Cr)\n354.\n300. Murder\nCulpable homicide.", metadata={"page": 1})
    assert [d.metadata["section"] for d in parse_legal_sections([page])] == ["300"]


def test_section_after_amendment_keeps_its_text():
    page = Document(
        page_content="8. Amendment of section 53.\nsome amending words\n9. Next section\nIts own text.",
        metadata={"page": 1},
    )
    section = next(d for d in parse_legal_sections([page]) if d.metadata["section"] == "9")
    assert "Its own text." in section.page_content


# ── Query analysis ──────────────────────────────────────────

@pytest.mark.parametrize("query, acts, section", [
    ("What is Section 103 of BNS?", ["bns_2023"], "103"),
    ("Bail procedure under BNSS", ["bnss_2023"], None),
    ("Explain Article 21", ["constitution_of_india"], "21"),
    ("Compare IPC and BNS", ["ipc_1860", "bns_2023"], None),
    ("ipc 420", ["ipc_1860"], "420"),
    ("section 50a of CrPC", ["crpc_1973"], "50A"),
    ("Is it act of god?", [], None),
])
def test_acts_and_section_come_from_the_query(make_index, query, acts, section):
    index = make_index(*[(act, "1", "text") for act in ACT_TITLES])
    assert (index.find_acts(query), analyze_query(query).section) == (acts, section)


@pytest.mark.parametrize("query, acts", [
    ("What does the Hindu Marriage Act say about divorce?", ["hma"]),
    ("punishment under POCSO", ["pocso"]),
    ("bankers books evidence act copies", ["bankers"]),
    ("Is marriage a contract?", []),
])
def test_any_act_is_found_by_title_or_short_name(make_index, monkeypatch, query, acts):
    monkeypatch.setitem(ACT_TITLES, "hma", "The Hindu Marriage Act, 1955")
    monkeypatch.setitem(ACT_TITLES, "pocso", "The Protection of Children from Sexual Offences Act, 2012")
    monkeypatch.setitem(ACT_TITLES, "bankers", "The Bankers\u2019 Books Evidence Act, 1891")
    index = make_index(*[(act, "1", "text") for act in ACT_TITLES])
    assert index.find_acts(query) == acts


def test_attempt_to_murder_is_not_treated_as_murder():
    assert detect_topic("Is attempt to murder a crime?") is None
    assert detect_topic("Punishment for murder") is not None


def test_everyday_words_are_translated():
    assert "cognizable offence" in analyze_query("How do I file an FIR?").search_text


# ── Retrieval ───────────────────────────────────────────────

def search(index, query, **options):
    return found(retrieve(index, query, **options))


def test_law_in_force_is_used_when_no_act_is_named(make_index):
    index = make_index(("ipc_1860", "302", "murder punished"), ("bns_2023", "103", "murder punished"))
    assert search(index, "punishment for murder") == [("bns_2023", "103")]


def test_old_law_is_used_when_named(make_index):
    index = make_index(("ipc_1860", "302", "murder punished"), ("bns_2023", "103", "murder punished"))
    assert search(index, "punishment for murder in IPC") == [("ipc_1860", "302")]


def test_old_section_comes_with_its_replacement(make_index):
    index = make_index(
        ("ipc_1860", "420", "cheating and inducing delivery of property"),
        ("bns_2023", "10", "public servant"),
        ("bns_2023", "318", "cheating and inducing delivery of property"),
    )
    expected = [("ipc_1860", "420"), ("bns_2023", "318")]
    assert search(index, "Section 420 IPC") == expected
    assert search(index, "What is Section 420?") == expected


def test_old_section_missing_from_our_copy_goes_to_the_new_one(make_index):
    index = make_index(("ipc_1860", "354", "assault"), ("bns_2023", "78", "follows a woman"))
    assert search(index, "Section 354D IPC") == [("bns_2023", "78")]


def test_known_replacement_beats_similar_text(make_index):
    index = make_index(
        ("ipc_1860", "302", "punishment for murder"),
        ("bns_2023", "109", "punishment for murder attempt"),
        ("bns_2023", "103", "whoever kills"),
    )
    assert search(index, "Section 302 IPC") == [("ipc_1860", "302"), ("bns_2023", "103")]


def test_definition_and_punishment_of_a_section_both_come_back(make_index):
    index = make_index(
        ("bns_2023", "303", "theft is taking dishonestly"),
        ("bns_2023", "303", "whoever commits theft shall be punished"),
        ("bns_2023", "305", "theft in a dwelling"),
    )
    results = search(index, "punishment for theft")
    assert results[:2] == [("bns_2023", "303")] * 2


def test_long_section_keeps_its_punishment(make_index):
    index = make_index(
        ("ipc_1860", "420", "cheating"),
        *[("bns_2023", "318", f"illustration {i}") for i in range(5)],
        ("bns_2023", "318", "whoever cheats shall be punished with imprisonment"),
    )
    for query in ("Section 420 IPC", "Section 318 BNS"):
        texts = [d.page_content for d in retrieve(index, query)]
        assert "illustration 0" in texts
        assert "whoever cheats shall be punished with imprisonment" in texts


def test_named_act_limits_results(make_index):
    index = make_index(("ipc_1860", "103", "ipc text"), ("bns_2023", "103", "bns text"))
    assert search(index, "Section 103 of BNS") == [("bns_2023", "103")]


def test_same_section_number_in_two_acts_is_kept(make_index):
    index = make_index(("bnss_2023", "103", "private defence"), ("bns_2023", "103", "private defence"))
    assert len(search(index, "private defence of property")) == 2


def test_comparison_returns_both_acts(make_index):
    index = make_index(("ipc_1860", "1", "a"), ("ipc_1860", "2", "b"), ("bns_2023", "1", "c"))
    assert {act for act, _ in search(index, "Compare IPC and BNS", k=2)} == {"ipc_1860", "bns_2023"}


def test_key_provisions_are_found_beyond_search_results(make_index):
    filler = [("contract_act", str(i), "filler") for i in range(70)]
    index = make_index(*filler, ("bnss_2023", "47", "grounds"))
    assert search(index, "What are my rights if I am arrested?")[0] == ("bnss_2023", "47")


def test_act_from_the_caller_wins(make_index):
    index = make_index(("ipc_1860", "302", "a"), ("bns_2023", "302", "b"))
    assert search(index, "Section 302 IPC", act="bns_2023") == [("bns_2023", "302")]


def test_opening_of_a_section_always_comes_with_it(make_index):
    index = make_index(
        ("contract_act", "1", "divorce divorce"), ("contract_act", "2", "divorce divorce"),
        ("bns_2023", "13", "the main grounds"), ("bns_2023", "13", "a wife may ask for divorce"),
    )
    index.vectorstore.chunks = [c for c in index.vectorstore.chunks if c["text"] != "the main grounds"]
    texts = [d.page_content for d in retrieve(index, "divorce")]
    assert "the main grounds" in texts and "a wife may ask for divorce" in texts


def test_section_titles_are_searched(make_index):
    index = make_index(*[("contract_act", str(i), "filler") for i in range(70)],
                       ("bns_2023", "304", "taken by force from a person", "Snatching"))
    assert ("bns_2023", "304") in search(index, "What is snatching?")


# ── Answer prompt ───────────────────────────────────────────

def test_sources_are_labelled_with_readable_act_names():
    sources = documents(
        ("bns_2023", "103", "murder text", "Murder"), ("constitution_of_india", "21", "life text")
    )
    prompt = build_messages("a question", sources)[1][1]
    assert "Section 103 (Murder), The Bharatiya Nyaya Sanhita, 2023\nmurder text" in prompt
    assert "Article 21, The Constitution of India\nlife text" in prompt


def test_model_is_told_to_explain_both_laws():
    both = documents(("ipc_1860", "420", "x"), ("bns_2023", "318", "y"))
    assert "law in force (Section 318, The Bharatiya" in build_messages("Section 420?", both)[1][1]
    assert "law in force" not in build_messages("Section 420?", both[:1])[1][1]


def test_no_sources_never_reaches_the_model():
    assert "could not find" in "".join(stream_answer("a question", [], llm=None))


@pytest.mark.parametrize("sections, answer, expected", [
    ([("bns_2023", "103", "x")], "Death or life imprisonment.", True),
    ([("bns_2023", "103", "x")], "The available legal documents do not answer this question.", False),
    ([("contract_act", "11", "x")], "Adults only.", False),
    ([("ipc_1860", "302", "x"), ("bns_2023", "103", "x")], "Both.", False),
])
def test_old_law_note(sections, answer, expected):
    assert bool(old_law_note(documents(*sections), answer)) is expected
