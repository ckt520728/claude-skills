---
name: medical-litigation-brief
description: Draft a verified court filing (Taiwan civil 答辯狀 / 聲請鑑定狀 / 調查證據聲請) from scanned medical records, the court-file page numbers (卷頁), earlier briefs and AI "interpretation notes". Every fact goes into a page-cited fact ledger read from the scans themselves; AI reference drafts count only as leads; strategy is settled in a grilling session; the output is a court-format .docx (標楷體, caption table, 附表 timeline) that is checked by citation cross-check and a Word→PDF render. Use for nursing-home / medical-malpractice / injury-causation disputes, "write the next 答辯狀", "turn these medical records into a court brief", "request a 醫審會 appraisal", or when prior AI-drafted legal documents need fact-checking against the original records.
---

# Medical-litigation brief from scanned records

**Core rule:** the scanned record is the territory, and every summary, including earlier AI drafts and even official hospital reply letters, is a map. A filing may contain only facts that are in a **page-cited ledger** made by reading the scans. In the reference build, AI drafts held about 8 confident but false medical "facts", and the hospital's own reply letter rested on an impossible premise. Both came to light only by reading every page.

You are not the lawyer. Produce a draft for the attorney of record, mark every unverified fact as a bracketed placeholder, and list what they must confirm.

## Workflow

### 0. Init (once per case folder)
- `CLAUDE.md`: parties and roles, case number, 股別, a file map with **trust levels** (Original = source; References = unverified), citation convention (`鈞院卷NNN頁`), privacy rule, and the skill chain below.
- `handoffs.md`: running log of status, decisions, open unknowns and next step. Update it at the end of every phase.
- Keep all case data local. Never send names, ID numbers or record text to external services or public repos.

### 1. Finding unknowns (`/map-vs-territory`, optional `/blindspot-pass`)
Read the earlier brief(s) and every reference draft. Turn each factual claim into a row tagged **verify / needs source / decision**. Mark claims that would *hurt* the client if asserted. Example: "history of repeated falls" makes a fall foreseeable and supports a duty-of-care breach. These go straight to grilling.

### 2. Source extraction → `work/fact_ledger.md`
- Scanned PDFs usually have **no text layer** (check with pypdf: 0 chars). Read them with the Read tool in ≤20-page chunks (`pages: "1-20"`), and read **all** pages: the decisive facts were on pages no draft cited (a death record, a copied-forward clinic note).
- One row per fact: date, finding, **verbatim original wording** (keep the English medical text), PDF page, and the **卷頁** (the hand-numbered court-file page in the corner).
- Finish with a "Reference-draft claims: status" table: confirmed / refuted / uncertain. Template: `references/fact-ledger-template.md`.
- Cross-check documents against each other. The highest-yield checks are in `references/pitfalls.md` §A.

### 3. Grilling (`/grill-me` → `grilling`)
Use AskUserQuestion. Put a recommended option first. Separate **facts only the user knows** (e.g. the date the resident left the facility, what the complaint claims) from **strategy decisions** (lead argument, which weak arguments to drop, appraisal body, follow-up 函詢, filing date). Record every answer in `handoffs.md`. Unknown facts become placeholders like `〔確切日期：114年○月○日，待補〕`, never guesses.

### 4. Draft the .docx
- Structure and phrasing: `references/brief-structure-zh-TW.md` (follow the previous brief's caption and tone exactly).
- Generator: `scripts/build_brief_template.py` (python-docx, 標楷體 14pt, exact 26pt line spacing, A4, 2.5 cm margins, "第 X 頁，共 Y 頁" footer, a caption table with fixed widths, and a 附表 with a repeating header row plus cantSplit). Copy it into the case `work/` folder and replace the content blocks.
- Each factual sentence ends with `（鈞院卷NNN頁）`. Quote the record verbatim, then give the Chinese meaning in parentheses.
- Ask about uncertain medical causation as **鑑定事項** (民事訴訟法第340條, 衛福部醫事審議委員會), not as asserted fact. Use 函詢 for document-origin questions.

### 5. Verify
1. Citation cross-check: extract the docx text, list every cited 卷頁, and diff the list against the ledger. Watch for regex misses on `、`, `至` and `-` ranges, and confirm each miss by hand.
2. Grep for refuted claim strings from the ledger's status table. Expect zero hits.
3. Render: Word COM → PDF (`scripts/render_check.ps1`), then a PyMuPDF contact sheet. Check for blank pages, caption wrapping and table splits.
4. Update `handoffs.md` with the output path, the rebuild command and the **"for the lawyer before filing"** checklist.

## Deliverables
- `Output/<狀名>_<被告>vs<原告>.docx`
- `work/fact_ledger.md`, `work/build_brief.py`, `handoffs.md`, `CLAUDE.md`

## References
- `references/pitfalls.md`: measured pitfalls (medical-record reading, legal drafting, tooling)
- `references/fact-ledger-template.md`
- `references/brief-structure-zh-TW.md`
- `scripts/build_brief_template.py`, `scripts/render_check.ps1`
