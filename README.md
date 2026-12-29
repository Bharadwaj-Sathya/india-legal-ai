# 🇮🇳 Indian Legal AI

**Ask about Indian law in plain words, and get an answer with the sections it comes from.**

It covers 831 central laws from [India Code](https://indiacode.gov.in), the Government of India's database of laws. Everything runs on your own computer, so your questions never leave it.

> ⚠️ This project is for learning and information. It is not legal advice. The AI can make mistakes, so check important matters with the official text or a lawyer.

## Screenshots

**Home**

![Home page with the question box and example questions](docs/screenshots/home.webp)

**Chat:** answers in simple words, with the law they come from

![Chat answer about cheating, with its sources](docs/screenshots/chat.webp)

**Browse Laws:** every central Act, searchable by name

![List of central laws](docs/screenshots/browse.webp)

**Compare Laws:** old and new sections side by side

![IPC Section 302 beside BNS Section 103](docs/screenshots/compare.webp)

## What it does

- **Chat:** explains the law simply and shows every section it used, so you can check the answer.
- **Browse Laws:** read any of the 831 laws section by section, with a link to India Code or the page of the official PDF.
- **Compare Laws:** see the old criminal laws beside the ones that replaced them on 1 July 2024 (IPC → BNS, CrPC → BNSS, Evidence Act → BSA).
- **Stays up to date:** one command downloads only what changed on India Code.

## How it works

```text
Your question
   │
   ▼
Find the law ──► a section is named?  look it up directly
   │             otherwise            search by meaning and by keyword
   ▼
Write the answer, using only the sections found (gemma4, through Ollama)
   │
   ▼
Answer with its sources
```

| Part | Built with |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Backend | Python, FastAPI, LangChain |
| Laws and keyword search | SQLite |
| Search by meaning | Chroma, all-MiniLM-L6-v2 |
| Answers | Ollama, gemma4:12b |

## Run it

You need Python 3 (tested with 3.14), Node.js with [pnpm](https://pnpm.io), and [Ollama](https://ollama.com). The AI model is an 8 GB download. A graphics card is strongly recommended: with 6 GB of graphics memory, a full answer takes about 20 seconds.

**1. Get the code and the AI model**

```bash
git clone https://github.com/Bharadwaj-Sathya/india-legal-ai.git
cd india-legal-ai
ollama pull gemma4:12b
```

**2. Set up the backend**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

**3. Download the laws and build the search index** (the download takes about 15 minutes the first time)

```bash
python -m app.features.laws.sync
python -m app.features.laws.index
```

**4. Start the backend**

```bash
uvicorn app.main:app --port 8000
```

**5. Start the frontend**, in a second terminal

```bash
cd frontend
pnpm install
pnpm dev
```

Open http://localhost:5173.

### Update the laws

Run the two commands from step 3 again, then restart the backend. This takes seconds when little has changed. Once a month use `python -m app.features.laws.sync --full`, because only a full sync notices laws that were removed.

### Run the tests

```bash
# in backend/, with the virtual environment active
pip install -r requirements-dev.txt
python -m pytest

# in frontend/
pnpm exec vitest run
pnpm lint
```

## Folders

```text
backend/app/features/laws     download, index and read the laws
backend/app/features/rag      understand the question, search, write the answer
backend/app/features/routes   the API
backend/app/notebooks         the whole process, step by step
backend/tests                 tests
frontend/src/pages            home, chat, browse, law and compare pages
docs                          architecture, data and search in more detail
```

More detail: [architecture and API](docs/architecture.md), [data](docs/database.md), [how a question is answered](docs/rag.md).

## Limits

- State laws, rules, notifications and court judgments are not included.
- Compare Laws covers the 79 most used old sections, not all of them.
- The Constitution, IPC, CrPC and Evidence Act are read from PDFs, so small spacing mistakes can appear in their text.

**Not built yet:** accounts, saved answers, history, attaching a file, and the search box in the header. The recent questions on the home page are examples. The Docker files do not work yet.

## Author

**Bharadwaj Sathya**, AI / ML Engineer

## Licence

[MIT](LICENSE)
