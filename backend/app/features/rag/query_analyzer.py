"""
Read the Act, section number and topic of a question.

This is plain pattern matching on purpose. A language model was used here
before: it added about 3.6 seconds to every question and did not find
noticeably more of the right sections.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


# Keys are the "act" values stored in the vector database, which come from
# the PDF file names in app/data.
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

# Short names people use -> how the Act's title starts (without "The").
SHORT_NAMES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(pattern, re.IGNORECASE), title)
    for pattern, title in [
        (r"\bpocso\b", "protection of children from sexual offences"),
        (r"\brti\b", "right to information"),
        (r"\bndps\b", "narcotic drugs and psychotropic"),
        (r"\bpmla\b", "prevention of money-laundering"),
        (r"\buapa\b", "unlawful activities (prevention)"),
        (r"\bdpdp\b", "digital personal data protection"),
        (r"\brera\b", "real estate (regulation"),
        (r"\bcgst\b|\bgst\b", "central goods and services tax"),
        (r"\bcpc\b", "code of civil procedure"),
        (r"\bibc\b", "insolvency and bankruptcy"),
        (r"\bfema\b", "foreign exchange management"),
        (r"\bposh\b", "sexual harassment of women at workplace"),
        (r"\b(?-i:NI)\s+act\b|\bcheques?\b", "negotiable instruments"),
        (r"\b(?-i:MV)\s+act\b", "motor vehicles"),
        (r"\bjj\s+act\b", "juvenile justice"),
        (r"\bsc\W{0,3}st\s+act\b", "scheduled castes and the scheduled tribes (prevention"),
    ]
]

# Old Act -> the Act that replaced it on 1 July 2024.
REPLACED_BY = {
    "ipc_1860": "bns_2023",
    "crpc_1973": "bnss_2023",
    "evidence_act_1872": "bsa_2023",
}

# Well-known sections and where they went. Text similarity finds most others,
# but confuses close neighbours such as murder and attempt to murder.
REPLACED_SECTIONS: dict[str, dict[str, str]] = {
    "ipc_1860": {
        "34": "3", "96": "34", "100": "38", "120B": "61", "124A": "152",
        "141": "189", "147": "191", "153A": "196", "186": "221", "188": "223",
        "191": "227", "193": "229", "201": "238", "295A": "299", "299": "100",
        "300": "101", "302": "103", "304": "105", "304A": "106", "304B": "80",
        "306": "108", "307": "109", "323": "115", "325": "117", "326": "118",
        "326A": "124", "354": "74", "354A": "75", "354B": "76", "354C": "77",
        "354D": "78", "363": "137", "375": "63", "376": "64", "378": "303",
        "379": "303", "380": "305", "383": "308", "384": "308", "390": "309",
        "392": "309", "395": "310", "405": "316", "406": "316", "415": "318",
        "417": "318", "419": "319", "420": "318", "463": "336", "465": "336",
        "494": "82", "498A": "85", "499": "356", "500": "356", "503": "351",
        "506": "351", "509": "79", "511": "62",
    },
    "crpc_1973": {
        "41": "35", "50": "47", "57": "58", "125": "144", "144": "163",
        "154": "173", "161": "180", "164": "183", "167": "187", "173": "193",
        "436": "478", "437": "480", "438": "482", "439": "483", "482": "528",
    },
    "evidence_act_1872": {
        "25": "23", "27": "23", "32": "26", "45": "39", "65B": "63", "101": "104",
    },
}

# Everyday words -> the words the Acts use for the same thing.
GLOSSARY: list[tuple[re.Pattern[str], str]] = [
    (re.compile(pattern, re.IGNORECASE), words)
    for pattern, words in [
        (r"\bfir\b|police complaint",
         "information relating to the commission of a cognizable offence given "
         "to an officer in charge of a police station"),
        (r"anticipatory bail",
         "direction for grant of bail to person who has reason to believe he may "
         "be arrested on accusation of a non-bailable offence"),
        (r"\b(?:stole|stolen|steal\w*|robbed)\b",
         "theft takes dishonestly movable property out of possession"),
        (r"\b(?:scam\w*|cheated|fraud)\b",
         "cheating deceiving fraudulently dishonestly induces deliver property"),
        (r"\bminor\b.*\b(?:contract|agreement)|\b(?:contract|agreement).*\bminor\b",
         "competent to contract age of majority"),
        (r"\belectronic|\bwhatsapp|\bdigital evidence|\bscreenshot",
         "admissibility of electronic records computer output conditions certificate"),
        (r"burden of proof",
         "burden of proof lies on person who asserts facts must prove"),
        (r"dying declaration",
         "statement made by a person as to the cause of his death"),
        (r"\bdrunk\w*\b.*\bdriv|\bdriv\w*\b.*\bdrunk",
         "driving motor vehicle by a drunken person or under the influence of drugs"),
        (r"\bdriv\w*\b.*\blicen[cs]e",
         "drives a motor vehicle in contravention of section 3 or section 4"),
        (r"\bconsumer (?:complaint|court|forum)|\bdefective product",
         "consumer protection manner in which complaint shall be made District Commission"),
        (r"\bbigamy\b|\bsecond (?:marriage|wife|husband)|\btwo wives",
         "marrying again during lifetime of husband or wife"),
        (r"\bdowry\b(?!.*\bdeath)",
         "penalty for giving or taking dowry"),
        (r"\b(?:lease|rent\w*|tenant|landlord|evict\w*)\b",
         "lease of immovable property lessor lessee notice termination"),
        (r"identity theft",
         "fraudulently dishonestly use electronic signature password unique "
         "identification feature of any other person"),
        (r"\b(?:self.?defen[cs]e|defend (?:myself|yourself|himself|herself|oneself))",
         "right of private defence of the body and property"),
        (r"\battempt(?:ed)?(?: to)? murder",
         "does any act with such intention or knowledge that if he by that act "
         "caused death he would be guilty of murder"),
        (r"\bbigamy|\bsecond marriage",
         "having a husband or wife living marries in any case in which such marriage is void"),
        (r"\binsan\w*|\bmental\w* ill\w*",
         "act of a person of unsound mind incapable of knowing the nature of the act"),
        (r"\bbrib\w*", "bribery gratification electoral right"),
        (r"\bright to education",
         "free and compulsory education children age six to fourteen years"),
    ]
]


@dataclass(frozen=True)
class QueryAnalysis:
    section: str | None   # section or article number, e.g. 420 or 50A
    search_text: str      # the question plus the law's own words for it


def find_section(text: str) -> str | None:
    match = re.search(
        r"\b(?:sections?|sec\.?|s\.|articles?|art\.?)\s*(\d+[A-Za-z]{0,2})\b"
        r"|\b(?:ipc|crpc|bnss?|bsa)\s+(\d+[A-Za-z]{0,2})\b"
        r"|\b(\d+[A-Za-z]{0,2})\s+(?:ipc|crpc|bnss?|bsa)\b",
        text,
        flags=re.IGNORECASE,
    )

    if match:
        return next(group for group in match.groups() if group).upper()

    return None


def analyze_query(query: str) -> QueryAnalysis:
    extra = [words for pattern, words in GLOSSARY if pattern.search(query)]

    return QueryAnalysis(
        section=find_section(query),
        search_text=" ".join([query, *extra]),
    )
