# Architecture

Indian Legal AI answers questions about Indian law from the text of the law. Everything runs on one computer: no question leaves it.

```text
Browser (React, port 5173)
   │  POST /api/v1/rag/query/stream
   ▼
FastAPI backend (port 8000)
   ├── search ──► laws.db (SQLite)       exact sections and keywords
   │        └──► vector_db/laws (Chroma) meaning
   └── answer ──► Ollama (gemma4:12b)

India Code ──► sync ──► index ──► laws.db and vector_db/laws
             (run by hand or on a schedule)
```

## Where things are

| Folder | What it does |
|---|---|
| `frontend/src/pages` | Home, chat, browse, law and compare pages |
| `frontend/src/lib/ask.ts` | Sends a question and reads the streamed answer |
| `backend/app/features/laws` | Downloads the laws, builds the search index and reads laws page by page |
| `backend/app/features/rag` | Understands the question, searches, writes the answer |
| `backend/app/features/routes` | The API |
| `backend/app/notebooks/RAG.ipynb` | The whole process, step by step, with real output |

## API

| Route | Purpose |
|---|---|
| `POST /api/v1/rag/query/stream` | Answer as a stream of events |
| `POST /api/v1/rag/query` | Same answer in one JSON response |
| `GET /api/v1/rag/health` | Whether the laws and the index are present |
| `GET /api/v1/laws` | Every law |
| `GET /api/v1/laws/{act}` | One law and its list of sections |
| `GET /api/v1/laws/{act}/section?number=318` | The full text of a section, and its old or new version |
| `GET /api/v1/laws/comparisons` | Old sections with their replacements in the 2023 laws |

Body: `{"query": "What is Section 420?", "k": 4, "act": null}`. `k` is the number of sections to use (1 to 8). `act` limits the search to one Act, for example `bns_2023`.

The stream sends `sources` first, then many `token` events, then `done`. If something fails, it sends `error`.

## Settings

Copy `backend/.env.example` to `backend/.env`. `DEBUG=True` is needed on your own computer; otherwise every request is redirected to HTTPS.

## Not built yet

Accounts and sign-in, saved answers and history. Compare Laws covers the 79 most used old sections, not all of them.
