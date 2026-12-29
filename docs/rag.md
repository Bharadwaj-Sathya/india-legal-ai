# How a question is answered

For a walk-through with real output, open `backend/app/notebooks/RAG.ipynb`.

## 1. Understand the question

`query_analyzer.py` and `LegalIndex.find_acts` look for a section number and for Acts, by title or short name (POCSO, RTI, IPC). Everyday words are translated into the words the law uses: "drunk driving" becomes "driving by a drunken person". This uses fixed rules, not a model, so it is instant and predictable.

## 2. Search

`retriever.py` picks one of two ways:

- **A section is named** ("Section 420 IPC"): it is looked up directly. If it belongs to a replaced Act, the matching new section comes with it.
- **Otherwise**: two searches run and their rankings are merged.
  - By meaning: finds text that says the same thing in other words.
  - By keyword: finds exact legal terms.

Only law in force is searched, unless the question names an old Act. The main Acts get a small advantage, so that 800 specialised Acts do not crowd them out.

## 3. Write the answer

`generator.py` gives the model the sections found and strict rules: use only these sources, keep exact numbers and punishments, and say so if they do not answer the question. The note that older cases may fall under the old law is fixed text, not written by the model.

## Limits

- The model can still misread a section. The sources are always shown so that the answer can be checked.
- If the search misses the right section, the answer will be incomplete or say that it is not covered.
- Search quality is measured on a list of questions with known answers. Many of them were also used to tune the search, so expect somewhat lower results on new questions.

## Change the model

Set `LLM_MODEL` in `backend/.env` to any model installed in Ollama. Smaller models are faster but invented legal text more often in our tests.
