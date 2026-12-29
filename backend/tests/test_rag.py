"""Tests for parsing, query analysis and retrieval. No Ollama or vector DB needed."""

from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

from app.features.rag import retriever
from app.features.rag.generator import build_messages, stream_answer
from app.features.rag.parser import extract_section_heading, is_footnote, parse_legal_sections
from app.features.rag.query_analyzer import analyze_query, normalize_act


class FakeLLM:
    def __init__(self, content):
        self.content = content

    def invoke(self, prompt):
        return SimpleNamespace(content=self.content)


class FakeStore:
    """Supports the Chroma filters the retriever uses."""

    def __init__(self, documents):
        self.documents = documents

    def _matches(self, metadata, where):
        if not where:
            return True
        if "$and" in where:
            return all(self._matches(metadata, w) for w in where["$and"])
        return all(
            metadata.get(key) in value["$in"] if isinstance(value, dict) else metadata.get(key) == value
            for key, value in where.items()
        )

    def get(self, where):
        found = [d for d in self.documents if self._matches(d.metadata, where)]
        return {
            "documents": [d.page_content for d in found],
            "metadatas": [d.metadata for d in found],
        }

    def similarity_search(self, query, k, filter=None):
        return [d for d in self.documents if self._matches(d.metadata, filter)][:k]


def make_store(*sections):
    return FakeStore([
        Document(page_content=text, metadata={"act": act, "section": section, "chunk_id": i})
        for i, (act, section, text) in enumerate(sections)
    ])


@pytest.fixture
def no_llm(monkeypatch):
    """Analyze queries as if the model returned nothing useful."""
    monkeypatch.setattr(retriever, "analyze_query", lambda q: analyze_query(q, FakeLLM("{}")))


def found(documents):
    return [(d.metadata["act"], d.metadata["section"]) for d in documents]


# ── Parser ──────────────────────────────────────────────────

@pytest.mark.parametrize("line, section", [
    ("57.Whoever abets the commission of an offence", "57"),
    ("1.(1) This Act may be called the Bharatiya Nyaya Sanhita, 2023.", "1"),
    ("420. Cheating and dishonestly inducing delivery", "420"),
    ("50A. Obligation of person making arrest", "50A"),
])
def test_section_headings(line, section):
    assert extract_section_heading(line)[0] == section


@pytest.mark.parametrize("line", ["20.7.1994 is the date", "2.50 rupees", "21)] as may be mentioned in the order"])
def test_numbers_are_not_headings(line):
    assert extract_section_heading(line) is None


@pytest.mark.parametrize("line, expected", [
    ("3. Subs. by s. 33, ibid., for s. 68.", True),
    ("2. S. 60A and 60B ins. by s. 23, ibid.", True),
    ("3. The word “Hindu” omitted by s. 3, ibid.", True),
    ("2. Repeal of Acts.", False),
    ("5. The State shall protect every citizen.", False),
])
def test_footnotes(line, expected):
    assert is_footnote(line) is expected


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
def test_acts_and_section_come_from_the_query(query, acts, section):
    result = analyze_query(query, FakeLLM("{}"))
    assert (result["acts"], result["section"]) == (acts, section)


@pytest.mark.parametrize("value, expected", [
    ("indian_evidence_act", "evidence_act_1872"),
    ("bnss", "bnss_2023"),
    ("ipc_1860", "ipc_1860"),
    ("consumer_protection_act", None),
    (None, None),
])
def test_model_act_names_are_mapped_to_stored_ones(value, expected):
    assert normalize_act(value) == expected


def test_bad_model_output_falls_back_to_the_query():
    result = analyze_query("What is theft?", FakeLLM("not json"))
    assert result["search_query"] == "What is theft?"


def test_section_invented_by_the_model_is_ignored():
    assert analyze_query("What is theft?", FakeLLM('{"section": "999"}'))["section"] is None


# ── Retrieval ───────────────────────────────────────────────

def test_named_act_limits_results(no_llm):
    store = make_store(("ipc_1860", "103", "ipc text"), ("bns_2023", "103", "bns text"))
    assert found(retriever.retrieve(store, "Section 103 of BNS")) == [("bns_2023", "103")]


def test_same_section_number_in_two_acts_is_kept(no_llm):
    store = make_store(("ipc_1860", "103", "a"), ("bns_2023", "103", "b"))
    assert len(retriever.retrieve(store, "private defence of property")) == 2


def test_comparison_returns_both_acts(no_llm):
    store = make_store(("ipc_1860", "1", "a"), ("ipc_1860", "2", "b"), ("bns_2023", "1", "c"))
    results = found(retriever.retrieve(store, "Compare IPC and BNS", k=2))
    assert {act for act, _ in results} == {"ipc_1860", "bns_2023"}


def test_key_provisions_are_found_beyond_semantic_results(no_llm):
    filler = [("contract_act", str(i), "filler") for i in range(60)]
    store = make_store(*filler, ("bnss_2023", "47", "grounds"), ("crpc_1973", "50", "grounds"))
    results = found(retriever.retrieve(store, "What are my rights if I am arrested?"))
    assert {("bnss_2023", "47"), ("crpc_1973", "50")} <= set(results[:2])


def test_contents_entry_is_dropped_when_the_section_text_exists(no_llm):
    store = make_store(("ipc_1860", "420", "420. Cheating."), ("ipc_1860", "420", "420. Cheating.\nWhoever cheats"))
    results = retriever.retrieve(store, "Section 420 IPC")
    assert [d.page_content for d in results] == ["420. Cheating.\nWhoever cheats"]


def test_filter_from_the_caller_wins(no_llm):
    store = make_store(("ipc_1860", "302", "a"), ("bns_2023", "302", "b"))
    results = retriever.retrieve(store, "Section 302 IPC", filter={"act": "bns_2023"})
    assert found(results) == [("bns_2023", "302")]


# ── Answer prompt ───────────────────────────────────────────

def test_sources_are_labelled_with_readable_act_names():
    documents = make_store(
        ("bns_2023", "103", "murder text"), ("constitution_of_india", "21", "life text")
    ).documents
    prompt = build_messages("a question", documents)[1][1]
    assert "Section 103, Bharatiya Nyaya Sanhita, 2023 (BNS)\nmurder text" in prompt
    assert "Article 21, Constitution of India\nlife text" in prompt


def test_no_sources_never_reaches_the_model():
    assert "could not find" in "".join(stream_answer("a question", [], llm=None))
