from __future__ import annotations

import os
from typing import Iterator

from langchain_core.documents import Document
from langchain_ollama import ChatOllama

from app.features.laws.index import provision
from app.features.rag.query_analyzer import REPLACED_BY


# Override with LLM_MODEL in .env. Smaller models such as llama3.2 are much
# faster but invent legal text more often.
DEFAULT_MODEL = "gemma4:12b"

NO_RESULTS = "I could not find relevant information in the available legal documents."

SYSTEM_PROMPT = """
You explain Indian law to ordinary people, using only the numbered sources in the user's message.

Rules:
- Every statement must come from a source. Never add anything from memory, even if you are sure of it.
- Only mention a section or article that is the heading of a source. Never say what any other section contains.
- Keep it short: under 150 words for most questions.
- Keep the source's exact numbers, punishments, time limits and conditions. If a section has several sub-sections, cover each one that matters to the question.
- Ignore sources that do not help answer the question.
- If the sources do not answer the question, reply only: "The available legal documents do not answer this question." and name what they do cover in one sentence.
- The IPC, CrPC and Evidence Act were replaced by the BNS, BNSS and BSA on 1 July 2024. When you use one of the old Acts, call it the old law.

Write in Markdown:
1. Start with a direct answer in one or two sentences.
2. Then one bullet per section you used. Begin it with the source's section and Act in bold, then explain in your own simple words what that source says.
Stop there. Do not add a summary, a sources list or a note.
""".strip()


# Current Act -> what to call the law it replaced.
OLD_LAW = {
    "bns_2023": "Indian Penal Code (IPC)",
    "bnss_2023": "Code of Criminal Procedure (CrPC)",
    "bsa_2023": "Indian Evidence Act",
}


def old_law_note(documents: list[Document], answer: str) -> str:
    """Fixed text, not written by the model, for answers from the new Acts."""

    acts = {str(d.metadata.get("act")) for d in documents}
    first = str(documents[0].metadata.get("act"))

    if (
        first not in OLD_LAW
        or acts & {"ipc_1860", "crpc_1973", "evidence_act_1872"}
        or "do not answer this question" in answer
    ):
        return ""

    return (
        "\n\n> This is the law in force since 1 July 2024. For offences or cases "
        f"from before that date, the {OLD_LAW[first]} may still apply. "
        "Name it in your question to see it."
    )


def create_llm(model: str | None = None) -> ChatOllama:
    return ChatOllama(
        model=model or os.getenv("LLM_MODEL") or DEFAULT_MODEL,
        temperature=0,
        num_ctx=8192,
        reasoning=False,
        keep_alive="30m",
    )


def format_sources(documents: list[Document]) -> str:
    formatted = []

    for index, document in enumerate(documents, start=1):
        metadata = document.metadata
        name = provision(metadata["act"], metadata["section"])
        title = f" ({metadata['title']})" if metadata["title"] else ""

        formatted.append(
            f"[Source {index}] {name}{title}, {metadata['act_title']}\n"
            f"{document.page_content.strip()}"
        )

    return "\n\n".join(formatted)


def _both_laws_reminder(documents: list[Document]) -> str:
    """Without this the model explains only the old section it was asked about."""

    labels: dict[str, dict[str, None]] = {}

    for document in documents:
        metadata = document.metadata
        labels.setdefault(metadata["act"], {})[
            f"{provision(metadata['act'], metadata['section'])}, {metadata['act_title']}"
        ] = None

    old = [label for act in labels if act in REPLACED_BY for label in labels[act]]
    new = [label for act in labels if act in REPLACED_BY.values() for label in labels[act]]

    if not old or not new:
        return ""

    return (
        f"\n\nExplain both the law in force ({'; '.join(new)}) and "
        f"the old law ({'; '.join(old)}), and say what changed. "
        "Give the law in force first."
    )


def build_messages(query: str, documents: list[Document]) -> list[tuple[str, str]]:
    return [
        ("system", SYSTEM_PROMPT),
        (
            "human",
            f"Sources:\n\n{format_sources(documents)}\n\n"
            f"Question: {query}{_both_laws_reminder(documents)}",
        ),
    ]


def stream_answer(
    query: str,
    documents: list[Document],
    llm: ChatOllama,
) -> Iterator[str]:
    if not documents:
        yield NO_RESULTS
        return

    answer = ""

    for chunk in llm.stream(build_messages(query, documents)):
        if chunk.content:
            answer += str(chunk.content)
            yield str(chunk.content)

    if note := old_law_note(documents, answer):
        yield note


def warm_up_llm(llm: ChatOllama) -> None:
    """Load the model and let it process the system prompt in advance."""

    llm.model_copy(update={"num_predict": 1}).invoke([("system", SYSTEM_PROMPT), ("human", "Hello")])


def generate_answer(
    query: str,
    documents: list[Document],
    llm: ChatOllama,
) -> str:
    return "".join(stream_answer(query, documents, llm)).strip()
