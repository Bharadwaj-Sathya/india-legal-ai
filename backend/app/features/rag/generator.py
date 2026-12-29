from __future__ import annotations

import os
from typing import Iterator

from langchain_core.documents import Document
from langchain_ollama import ChatOllama


# Override with LLM_MODEL in .env. Smaller models such as llama3.2 are much
# faster but invent legal text more often.
DEFAULT_MODEL = "gemma4:12b"

NO_RESULTS = "I could not find relevant information in the available legal documents."

ACT_NAMES = {
    "bns_2023": "Bharatiya Nyaya Sanhita, 2023 (BNS)",
    "bnss_2023": "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
    "bsa_2023": "Bharatiya Sakshya Adhiniyam, 2023 (BSA)",
    "ipc_1860": "Indian Penal Code, 1860 (IPC)",
    "crpc_1973": "Code of Criminal Procedure, 1973 (CrPC)",
    "evidence_act_1872": "Indian Evidence Act, 1872",
    "constitution_of_india": "Constitution of India",
    "contract_act": "Indian Contract Act, 1872",
    "transfer_of_property_act": "Transfer of Property Act, 1882",
    "information_technology_act": "Information Technology Act, 2000",
}

SYSTEM_PROMPT = """
You explain Indian law to ordinary people, using only the numbered sources in the user's message.

Rules:
- Every statement must come from a source. Never add anything from memory, even if you are sure of it.
- Only mention a section or article that is the heading of a source. Never say what any other section contains.
- Keep the source's exact numbers, punishments, time limits and conditions. If a section has several sub-sections, cover each one that matters to the question.
- Ignore sources that do not help answer the question.
- If the sources do not answer the question, reply only: "The available legal documents do not answer this question." and name what they do cover in one sentence.
- The IPC, CrPC and Evidence Act were replaced by the BNS, BNSS and BSA on 1 July 2024. When you use one of the old Acts, call it the old law.

Write in Markdown:
1. Start with a direct answer in one or two sentences.
2. Then one bullet per source you used. Begin it with the source's section and Act in bold, then explain in your own simple words what that source says.
Stop there. Do not add a summary, a sources list or a note.
""".strip()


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
        act = str(document.metadata.get("act", "Unknown Act"))
        kind = "Article" if act == "constitution_of_india" else "Section"
        section = document.metadata.get("section", "unknown")

        formatted.append(
            f"[Source {index}] {kind} {section}, {ACT_NAMES.get(act, act)}\n"
            f"{document.page_content.strip()}"
        )

    return "\n\n".join(formatted)


def build_messages(query: str, documents: list[Document]) -> list[tuple[str, str]]:
    return [
        ("system", SYSTEM_PROMPT),
        ("human", f"Sources:\n\n{format_sources(documents)}\n\nQuestion: {query}"),
    ]


def stream_answer(
    query: str,
    documents: list[Document],
    llm: ChatOllama,
) -> Iterator[str]:
    if not documents:
        yield NO_RESULTS
        return

    for chunk in llm.stream(build_messages(query, documents)):
        if chunk.content:
            yield str(chunk.content)


def generate_answer(
    query: str,
    documents: list[Document],
    llm: ChatOllama,
) -> str:
    return "".join(stream_answer(query, documents, llm)).strip()
