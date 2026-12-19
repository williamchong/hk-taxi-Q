# Decisions

Every standing decision, keyed by the `Q` or task ID the code cites — never by date. `PROGRESS.md`
holds live state and chronology lives in git; these files hold why things are the way they are.

One record is one file here, named by the IDs in its heading (`Q316.md`, `Q2_Q3_Q5.md`; a prime
is a `p`). **Open the record a citation names; do not read the directory through.**
[`../DECISIONS.md`](../DECISIONS.md) is the index, one line per record, written by
`tools/decisions_index.py` — search it by subject (`grep -i tram docs/DECISIONS.md`).

## How to write a record

- A new file, `# <IDs in backticks> — <the claim>` on its first line, then run
  `tools/decisions_index.py`. `test_decision_citations.py` fails on a stale index.
- A one-line `**Status.**` directly under the heading.
- No dates, unless the date is the fact (a licence term, a data vintage, a cited user approval).
- No narration. State what is true and what is refused; relate records with
  `**Superseded by**` / `**See.**`.
- One claim per record. It grows only by carrying another distinct ⚠️.
- Do not restate a spec another doc owns (`ART_DESIGN.md` the palette, `ARCHITECTURE.md` the
  contract). Give claim, reason, evidence, link.
- Keep the deciding number. A refusal without its measurement gets re-proposed.
