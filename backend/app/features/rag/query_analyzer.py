from __future__ import annotations

import json
import logging
import re
from typing import Any

from langchain_ollama import ChatOllama


# ============================================================
# CONFIGURATION
# ============================================================

DEFAULT_MODEL = "llama3.2"

logger = logging.getLogger(__name__)


# ============================================================
# ACTS
# ============================================================

# Keys are the "act" values stored in the vector database, which
# come from the PDF file names in app/data.
ACT_PATTERNS: dict[str, re.Pattern[str]] = {
    act: re.compile(pattern, re.IGNORECASE)
    for act, pattern in {
        "bns_2023": r"\bbns\b|nyaya\s+sanhita",
        "bnss_2023": r"\bbnss\b|nagarik\s+suraksha",
        "bsa_2023": r"\bbsa\b|sakshya",
        "ipc_1860": r"\bi\.?p\.?c\b|penal\s+code",
        "crpc_1973": r"\bcr\.?\s?p\.?\s?c\b|criminal\s+procedure",
        "evidence_act_1872": r"evidence\s+act",
        "constitution_of_india": r"\bconstitution\b|\barticle\s+\d",
        "contract_act": r"contract\s+act",
        "transfer_of_property_act": r"transfer\s+of\s+property",
        "information_technology_act": r"information\s+technology|\b(?-i:IT)\s+act\b",
    }.items()
}


def find_acts(text: str) -> list[str]:
    """Acts named in the text, in the order they are mentioned."""

    found = [
        (match.start(), act)
        for act, pattern in ACT_PATTERNS.items()
        if (match := pattern.search(text))
    ]

    return [act for _, act in sorted(found)]


def normalize_act(value: Any) -> str | None:
    """Map the model's Act name to a stored one, or None if unknown."""

    if not isinstance(value, str):
        return None

    if value in ACT_PATTERNS:
        return value

    acts = find_acts(value.replace("_", " "))

    return acts[0] if acts else None


# ============================================================
# QUERY ANALYSIS PROMPT
# ============================================================

QUERY_ANALYSIS_PROMPT = """
You are a query analyzer for an Indian legal RAG system.

Your job is NOT to answer the user's legal question.

Your job is to understand the query and convert it into structured
search information that can be used to retrieve relevant legal
documents.

Return ONLY valid JSON.

The JSON must contain exactly these fields:

{
  "intent": "string",
  "act": "string or null",
  "section": "string or null",
  "search_query": "string",
  "keywords": ["string"]
}

Possible intents include:

- section_lookup
- legal_rights
- punishment
- definition
- procedure
- bail
- arrest
- investigation
- offence
- property
- evidence
- general_legal_question

Act values must use these internal identifiers when identifiable:

- bns_2023 (Bharatiya Nyaya Sanhita, replaced the IPC)
- bnss_2023 (Bharatiya Nagarik Suraksha Sanhita, replaced the CrPC)
- bsa_2023 (Bharatiya Sakshya Adhiniyam, replaced the Evidence Act)
- ipc_1860
- crpc_1973
- evidence_act_1872
- constitution_of_india
- contract_act
- transfer_of_property_act
- information_technology_act

If the Act cannot be determined, return null.

If the user asks about a specific section, extract the section number.

Examples:

User:
"What is Section 420?"

Output:
{
  "intent": "section_lookup",
  "act": "ipc_1860",
  "section": "420",
  "search_query": "Section 420 cheating dishonestly inducing delivery of property",
  "keywords": [
    "section 420",
    "cheating",
    "dishonestly inducing delivery of property"
  ]
}

User:
"What are my rights if I am arrested?"

Output:
{
  "intent": "legal_rights",
  "act": "crpc_1973",
  "section": null,
  "search_query": "rights of arrested person arrest police custody detention accused",
  "keywords": [
    "arrest",
    "arrested person",
    "rights",
    "custody",
    "detention",
    "accused",
    "police",
    "magistrate",
    "legal counsel"
  ]
}

User:
"What is the punishment for theft?"

Output:
{
  "intent": "punishment",
  "act": "ipc_1860",
  "section": null,
  "search_query": "punishment for theft stealing property",
  "keywords": [
    "theft",
    "punishment",
    "stealing",
    "property"
  ]
}

IMPORTANT:

- Correct obvious spelling mistakes.
- Understand the meaning rather than matching exact words.
- Do not answer the legal question.
- Do not invent a section number.
- Do not invent an Act.
- If uncertain, use null.
- Return JSON only.
"""


# ============================================================
# LLM
# ============================================================

def create_query_analyzer(
    model: str = DEFAULT_MODEL,
) -> ChatOllama:
    """
    Create Ollama model used for query analysis.
    """

    return ChatOllama(
        model=model,
        temperature=0,
        format="json",
        # On the CPU, so it does not push the answer model out of GPU
        # memory; reloading that model delays every answer.
        num_gpu=0,
        num_predict=200,
        keep_alive="30m",
    )


# ============================================================
# JSON EXTRACTION
# ============================================================

def _extract_json(
    text: str,
) -> dict[str, Any]:
    """
    Extract JSON from the Ollama response.

    Handles responses where the model accidentally wraps
    JSON in markdown code fences.
    """

    text = text.strip()

    # --------------------------------------------------------
    # Remove markdown code fences
    # --------------------------------------------------------

    text = re.sub(
        r"^```(?:json)?\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(
        r"\s*```$",
        "",
        text,
    )

    # --------------------------------------------------------
    # Direct JSON
    # --------------------------------------------------------

    try:
        result = json.loads(text)

        if isinstance(result, dict):
            return result

    except json.JSONDecodeError:
        pass

    # --------------------------------------------------------
    # Find JSON object inside response
    # --------------------------------------------------------

    match = re.search(
        r"\{.*\}",
        text,
        flags=re.DOTALL,
    )

    if match:

        try:

            result = json.loads(
                match.group(0)
            )

            if isinstance(result, dict):
                return result

        except json.JSONDecodeError:
            pass

    raise ValueError(
        "Ollama returned invalid query-analysis JSON."
    )


# ============================================================
# FALLBACK SECTION EXTRACTION
# ============================================================

def _query_section(
    query: str,
) -> str | None:
    """Section or article number written in the query, e.g. 420 or 50A."""

    match = re.search(
        r"\b(?:sections?|sec\.?|s\.|articles?|art\.?)\s*(\d+[A-Za-z]{0,2})\b"
        r"|\b(?:ipc|crpc|bnss?|bsa)\s+(\d+[A-Za-z]{0,2})\b"
        r"|\b(\d+[A-Za-z]{0,2})\s+(?:ipc|crpc|bnss?|bsa)\b",
        query,
        flags=re.IGNORECASE,
    )

    if match:
        return next(group for group in match.groups() if group).upper()

    return None


# ============================================================
# QUERY ANALYSIS
# ============================================================

def analyze_query(
    query: str,
    llm: ChatOllama | None = None,
) -> dict[str, Any]:
    """
    Ask Ollama to understand the user's legal query.

    Act and section numbers written in the query are read directly
    from it, so they do not depend on the model. "acts" holds the Acts
    the user named; "act" is only the model's guess. If the model fails
    or returns bad JSON, the plain query is searched instead.
    """

    try:
        if llm is None:
            llm = create_query_analyzer()

        response = llm.invoke(
            QUERY_ANALYSIS_PROMPT
            + "\n\nUser query:\n"
            + query
            + "\n\nJSON:"
        )

        analysis = _extract_json(
            str(response.content)
        )

    except Exception as exc:
        logger.warning(
            "Query analysis failed, searching the plain query: %s", exc
        )
        analysis = {}

    keywords = analysis.get("keywords")

    if not isinstance(keywords, list):
        keywords = []

    search_query = analysis.get("search_query")

    if not isinstance(search_query, str) or not search_query.strip():
        search_query = query

    return {
        "intent": analysis.get("intent") or "general_legal_question",
        "acts": find_acts(query),
        "act": normalize_act(analysis.get("act")),
        "section": _query_section(query),
        "search_query": search_query,
        "keywords": [str(keyword) for keyword in keywords],
    }
