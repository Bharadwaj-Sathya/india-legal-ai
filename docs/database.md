# Data

The laws come from [India Code](https://indiacode.gov.in), the Government of India's database of laws. Nothing here is in git: every computer builds its own copy.

## Build or update

From `backend/`, with the virtual environment active:

```bash
python -m app.features.laws.sync     # download what changed
python -m app.features.laws.index    # update the search index
```

Restart the backend afterwards. The first sync takes about 15 minutes; later ones take seconds. Use `sync --full` once a month, because only a full sync notices Acts that were removed.

## What is stored

| Location (in `backend/app/`) | Contents |
|---|---|
| `data/laws.db` | Acts, sections, earlier versions and searchable chunks |
| `data/official_pdfs/` | Constitution, IPC, CrPC and Evidence Act |
| `vector_db/laws/` | One vector per chunk |

## Tables in `laws.db`

| Table | One row is |
|---|---|
| `acts` | A central Act |
| `sections` | A section with its title and text |
| `section_history` | What a section said before it changed |
| `files` | A downloaded PDF and the checksum of its content |
| `runs` | One sync: when, what kind, how much changed |
| `chunks` | A piece of a section, as it is searched |
| `chunks_fts` | Keyword index over `chunks` |

## Safety checks

- A sync marks laws as removed only after a complete read that found at least 95% of the laws we hold.
- The index refuses to run if it would delete more than 10% of the chunks.
- Chunk ids are made from their content, so only changed text is processed again.

## Coverage

Included: central Acts in force, the Constitution, and the three criminal laws replaced on 1 July 2024.

Not included: state laws, rules, notifications and court judgments. A few old Acts have no text on India Code.
