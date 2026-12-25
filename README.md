# Claude Skills

A collection of custom Claude Code skills.

### line-patient-interface

A workflow and tested starter for building a patient-facing interface on a LINE Official Account (Traditional Chinese). The patient sends a meal photo or text, the bot asks how much will be eaten, the server does the arithmetic, and the patient confirms before anything is saved.

- Covers webhook signatures, one-time linking codes, per-patient message order, free local photo recognition with Ollama, a low-glucose rule that runs before every other rule, and go-live with only the webhook path public
- `assets/starter/` is a single-file FastAPI + SQLite bot with 10 tests that need no LINE account or model
- Not proven: the starter itself has not been connected to a live LINE account or model. Its food rows, wording and thresholds are examples that need clinical approval. **Synthetic data only**
- Skill folder: `line-patient-interface/` (start with `SKILL.md`). Bundle: `line-patient-interface.skill`

### hospital-his-platform

A reusable, stage-gated workflow for building an in-hospital web platform that exchanges data with a HIS, distilled from `lab-report-platform` below (Traditional Chinese). It runs from requirements interview and legal check, through prototype, build and independent verification, to a trial site and a go-live checklist.

- Covers patient matching, critical values, corrected and voided reports, server-side permissions, append-only audit logs, and a replaceable HIS adapter with a simulated receiver
- Includes stage prompts, rubric / deviation-log / `CLAUDE.md` templates, and `scripts/check_deid.py`, a read-only scan for identifiers and secrets before publishing
- Not proven: no real HIS has been connected and no real patient data has been used. Re-check the regulations for every project
- Skill folder: `hospital-his-platform/` (start with `SKILL.md`). Bundle: `hospital-his-platform.skill`

### lab-report-platform

A hospital lab-report integration platform for send-out tests (Django 5.2, PostgreSQL, Docker; Traditional Chinese UI). The sending unit registers an order, the external lab returns the report as a PDF or phone photos, the clinical laboratory checks it against the original and files it to the patient, and staff search, view and export it to the HIS.
- De-identified example: hospital, logo and lab names are placeholders. **Fictional data only.** The HIS side is an export interface with a mock receiver, not a live connection.
- Safety rules enforced on the server: an upload never creates an order, nothing is filed automatically, each external lab sees only its own reports, and the audit log cannot be edited by the web app's database account.
- Also covers critical-value call-backs, corrected and voided report reminders, TOTP second factor, a two-device limit per account, a notice board, backup/restore and a Google Cloud trial script.
- Tests are named after acceptance criteria: 229 server tests, plus browser flows on desktop, phone and keyboard only.
- Folder: `lab-report-platform/` (start with its `README.md`, in Chinese)

### multimodal-research-engine

The ICMOL 2026 multimodal research engine as a Next.js app (Supabase optional), plus the workflow for extending and publishing it.
- 3D structures in the AlphaFold DB style: Mol* cartoon, atom and surface views, pLDDT colours, PAE box selection highlighted in 3D, any UniProt accession, and peptide mapping via `/structures/?acc=…&peptides=…`.
- FragPipe / TMT-Integrator page: reads `psm.tsv` and `tmt-report` in the browser, checks batch effects, compares two groups and links proteins to their 3D structure. The re-aggregation is a teaching version, not validated against official TMT-Integrator output.
- Keeps the six synthetic analysis cases and the MS3D demo from the earlier engine.
- 14 pitfalls, e.g. Mol* near-plane clipping on first load, AlphaFold DB returning 403 to the default curl user agent, and one static export serving both GitHub Pages and Vercel.
- Live: https://ckt520728.github.io/kidney-cognition-lab/icmol/
- Skill folder: `multimodal-research-engine/` (start with `SKILL.md`; app in `app/`). Bundle: `multimodal-research-engine.skill`

### medical-litigation-brief

Drafts a verified Taiwan civil-court filing (答辯狀 / 聲請鑑定狀 / 調查證據聲請) from scanned medical records. Facts come from a page-cited fact ledger built from the scans themselves; earlier AI "interpretation notes" are treated only as leads.
- Workflow: init (CLAUDE.md with source trust levels, handoffs.md) → finding unknowns (`/map-vs-territory`) → page-by-page extraction of scanned PDFs (no text layer) into `fact_ledger.md`, recording verbatim wording and 卷頁 → `/grill-me` (user-only facts, then strategy) → .docx → verification (citation cross-check, refuted-claim grep, Word COM → PDF render).
- `scripts/build_brief_template.py`: a JSON-driven python-docx builder (標楷體, caption table, 第X頁共Y頁 footer, 附表 with a repeating header row). Ships with `example_brief.json` and `render_check.ps1`.
- 24 pitfalls, e.g. AI drafts with about 8 invented medical specifics, a hospital reply letter whose "patient self-report" visit happened after the patient's death, copy-forward EMR text, "initial encounter" ICD codes that refer to old injuries, two chart numbers for one patient, and python-docx blank pages and ignored table widths.
- Skill folder: `medical-litigation-brief/` (start with `SKILL.md`). Bundle: `medical-litigation-brief.skill`
- Session wrap-up (de-identified): `2026-11-30_Medical_Litigation_Brief_Lessons_and_Pitfalls.md`

### knowledge-graph-engine

Builds a knowledge-graph engine over a personal research library that integrates with Claude and other models. It follows Anthropic's cookbook `capabilities/knowledge_graph` (structured-output NER + relation extraction → entity resolution → hub summaries → multi-hop Graph-RAG), hardened for a corpus of about 1,000 papers.

- Ontology gate (`Literal` enums for types and predicates), an immutable SQLite raw store with an LLM cache, and a graph derived on load. Edge weight = the number of distinct supporting documents, after duplicate-document detection (shingle Jaccard + body-sample guard).
- Two-stage entity resolution: normalization + unambiguous-acronym linking, then LLM clustering inside rapidfuzz candidate blocks. It never joins two full names through a shared acronym. Curated merge rules encode domain decisions, and every claim carries an acute / chronic `timescale`, so contradictions are compared like-for-like.
- Queries: fuzzy search, k-hop neighbors, multi-hop paths, Cypher-like patterns (`(INTERVENTION)-[INCREASES|IMPROVES]->(BIOMARKER)-[PREDICTS]->(*)`), an evidence matrix, contradictions, Louvain communities, and Graph-RAG answers with cited edges and gaps (seed-aware context ranking).
- Integrations: CLI, FastAPI REST (`/docs`), an MCP server (10 tools) for Claude Code / Desktop, vis-network HTML, and GraphML / JSON / Cypher (Neo4j) export.
- Model-agnostic: headless `claude -p --json-schema` on the Claude login (no API key), the Anthropic API, Ollama, or any OpenAI-compatible endpoint.
- Reference build: physical activity × neurocognitive aging (EEG/MEG/ERP, neuroimaging). 1,010 docs ingested and 168 duplicates found; a 294-chunk pilot (US$1.61) gave 1,957 entities, 3,853 claims and 30 contradictions. 6 offline tests.
- 27 measured pitfalls, e.g. duplicate PDFs inflating evidence counts, Elsevier copyright pages as dedup false positives, the "Exhaustive exercise (EE)" vs "Enriched environment (EE)" acronym over-merge, `--max-chunks 3` missing results sections, hub edges crowding Graph-RAG context, and mcp 2.x renaming `FastMCP`.
- Skill folder: `knowledge-graph-engine/` (start with `SKILL.md`; 36 pitfalls in `references/pitfalls.md`; package in `scripts/`)
- Bundle: `knowledge-graph-engine.skill`
- Session wrap-up: `2026-11-27_Knowledge_Graph_Engine_Lessons_and_Pitfalls.md`

### patient-care-network

Builds a hospital patient care network as a local, intranet-first clinical decision-support system. It has three tiers:
- **Patient edge:** LINE messaging with meal photos, voice meals, CGM and proactive outreach.
- **In-hospital server:** FastAPI + SQLite with deterministic risk calculators, care-gap rules, a three-ring RAG / LLM-Wiki and a guardrail.
- **Desktop agentic AI:** Claude Desktop, Cursor or OpenCode over MCP. It can read and stage, but never commit.

- Hard rules:
  - no LLM arithmetic, no doses, no imputation;
  - MCP reads and stages only;
  - auto-send only for hard-coded safety text and physician-approved templates on consented schedules;
  - a guardrail check before anything is staged.
- Covers the architecture, build order, clinical engines (KFRE, FIB-4, WATCH-DM, SCORE2-Diabetes, CGM rules, AGP, five-dimensional care), the MCP surface (tools, prompts, `wiki://`, MCP Apps `ui://` panels), and Claude Desktop setup on Windows (Microsoft Store config path).
- Care-team roles (physician, diabetes educator nurse, dietitian, admin): a dietitian monitoring workflow (confidence-routed meal review queue, meal ↔ CGM response, AGP, read-only agent tools) and personal, role-scoped MCP tokens enforced by a `RoleGate` middleware.
- Clip-and-paste HIS ingress for hospitals without an interface: a deterministic parser (no LLM) turns copied report text into import CSV with source lines, unit conversions and warnings, reviewed and committed through the existing import.
- Includes `scripts/score2_diabetes.py` (standalone, `--selftest` pins the 8.4 % worked example), `scripts/mcp_stdio_bridge.py` (stdio ↔ streamable-HTTP, re-initialises after a server restart) and `scripts/his_paste_parser.py` (standalone HIS paste parser → fields or import CSV, `--selftest`).
- Team sharing and IT handover: a LAN demo recipe, a Tailscale remote-demo recipe (machine share, Private-profile firewall rule), a 13-section deployment-guide outline (Docker override, HTTPS, firewall, accounts, desktop-AI rollout, backups, pre-launch checklist) and the repo gaps to fix first.
- 55 measured pitfalls, e.g. MCP HTTP 421 from DNS-rebinding protection, SQLite on Google Drive at 60 ms per connection, guardrail number-grounding false passes, stale dashboard JS from Chrome's heuristic cache, Python `\b` with CJK text, partial imports hiding older lab values.
- Reference build: Smart Diabetes Care Network 0.3 (`ckt520728/2026-open-code`, `projects/smart-dm-care`), 63 tests, mobile-checked dashboard.
- Skill folder: `patient-care-network/` (start with `SKILL.md`; pitfalls in `references/pitfalls.md`)
- Bundle: `patient-care-network.skill`
- Session wrap-up: `2026-11-17_Smart_Diabetes_Care_Network_Lessons_and_Pitfalls.md`

### stat-sim-explainer

Builds a single-file interactive HTML page that teaches statistics or causal-inference concepts with live, seeded Monte Carlo simulations and theme-aware SVG charts. Each concept is a card: a plain explanation and a formula beside a simulation with sliders that move the method from "works" to "fails".

- Includes a working template (seeded RNG, stats helpers, solver, histogram / dot-interval / line chart helpers), a headless node harness (`scripts/test_sims.mjs`), verified simulation recipes and 14 measured pitfalls.
- Worked example: covariates in causal inference (blocking, rerandomization, Lin 2013 vs ANCOVA reproducing the paper's Table 1, covariate-adjusted FRT, PS/IPW/AIPW, DAG collider/mediator/M-bias, DML, E-value, Rosenbaum Γ), with every claim checked numerically.
- Tested on Windows with node 26. The R snippets in the source notes were run and fixed in R 4.6.2 (see the skill's `references/pitfalls.md` #5–6).
- Skill folder: `stat-sim-explainer/` (start with `SKILL.md`; pitfalls in `references/pitfalls.md`)
- Bundle: `stat-sim-explainer.skill`
- Session wrap-up: `2026-11-11_Stat_Sim_Explainer_Lessons_and_Pitfalls.md`

### agentic-platform-bridge

Connect one agent workflow to Claude, ChatGPT (GPT-6 Astra) and Gemini (Gemini 4 Argon) through the subscription logins you already have, with no API keys. ChatGPT runs through the Codex CLI, Gemini through the Gemini CLI, and Claude through the Claude Agent SDK. Each CLI is a stateless subprocess, so a planner, an executor and an independent auditor can sit on three vendors.

- Includes a stdlib-only script (`scripts/cli_bridge.py`: `--status` and `ask()`), a provider-type pattern for an existing LLM layer, and 24 measured pitfalls.
- Tested on Windows: ChatGPT (`gpt-6-astra`) works through the Codex login at US$0 per call, with 8 offline tests for the provider type. Gemini 4 Argon returned HTTP 429 (free-tier quota 0), so the Gemini subscription is **not** confirmed. A subscription call has no cost, so a budget limit does not bind it.
- Skill folder: `agentic-platform-bridge/` (start with `SKILL.md`; pitfalls in `references/pitfalls.md`)
- Bundle: `agentic-platform-bridge.skill`
- Session wrap-up: `2026-11-09_Agentic_Platform_Bridge_Lessons_and_Pitfalls.md`
### jev-autoresearch-rsi

A custom autoresearch agent built on the Jev-Engineering two-phase workflow. A high-tier planner writes the plan, parallel medium-tier executors carry it out, and a high-tier auditor checks the result, preferably on a different provider. A failed audit sends the work back for a replan. The agent:
- collects real evidence from PubMed, arXiv, ClinicalTrials.gov, a Gemini Notebook / NotebookLM notebook and local PDFs
- writes an English paper with APA 7 citations, a 15-slide PPTX, an interactive HTML deck and a zh-TW blog post
- merges every run into an Obsidian "Second Brain" wiki, then measures and improves that wiki (KB RSI). A change is kept only if it measurably helps, and every decision goes into a SHA-256 ledger.

It extends `rsi-knowledge-dashboard` with:
- **Model tiers across providers:** `claude:claude-opus-5-5`, `openai:gpt-6-astra`, `openai:gpt-6.1-sol@high` / `@medium` (the suffix sets reasoning effort) and `gemini:gemini-4-argon` / `gemini-3.8-flash`. Model ids are read from each provider and never guessed; a paid model without a price is refused.
- **A Jev graph** with a live view in the dashboard, plus `graph.md` / `checks.md` / `progress.md` per run.
- **Wiki and RSI panels:** a wiki browser, a concept map, gaps, fitness and the RSI ledger.
- **A house-style blog publisher** with a staging guide and an approval gate before any push.
- **A Robin layer** (Ghareeb et al., 2026, *Nature*), on by default. Finch is not included (no dataset input). See `references/robin-layer.md`.
  - Crow/Falcon split with a code-measured hallucination guard (≤ 2 %, one respawn)
  - counterbalanced pairwise Bradley-Terry-Luce hypothesis tournament
  - opt-in parallel trajectories with a consensus filter
  - ReAct cascade guard, claim ledger and QC

Tested on Windows. The full demo run (Opus planner, Sonnet executor, gpt-6-astra auditor, 2 loops) completed for US$1.46: every source answered LIVE, there were 0 citation problems, and 36 wiki pages were created. 207 offline tests pass (after the Robin upgrade on 2026-11-09), both in the original project and in a freshly scaffolded one with blank config. `AGENTS.md` maps the workflow to Codex, Gemini CLI, Antigravity and OpenCode. `gemini-4-argon` was not live-tested (HTTP 429, quota). macOS and Linux have not been run yet.

- Skill folder: `jev-autoresearch-rsi/` (start with `SKILL.md`; pitfalls in `references/pitfalls.md`)
- Bundle: `jev-autoresearch-rsi.skill`
- Session wrap-up: `2026-11-08_Jev_Autoresearch_RSI_Lessons_and_Pitfalls.md`

### gemini-notebook-mcp-lazypack

A guided setup that connects Claude Code or Cursor to Google's remote Gemini Notebook MCP server on Windows, macOS or Linux. It checks `gcloud`, enables the API, walks through creating your own OAuth client, signs in, tests the connection and registers the server. Claude Code gets a fresh token each time it connects, so no token is stored in its config.

Not yet tested end to end against Google's live server. It has passed offline tests and a Windows dry run; see its README for details.

- Folder: `gemini-notebook-mcp-lazypack/`

### rsi-knowledge-dashboard

Builds a local web dashboard where one button runs a real recursive self-improvement research loop on a scientific topic, then produces an academic paper, HTML and PowerPoint decks, a blog post and an infographic. Each pass collects evidence, writes, checks with code, repairs, and is critiqued by a reviewer who sends it back for more evidence.

It was distilled from auditing a dashboard whose "verified" labels were hard-coded and whose "research" was template text. The rules it enforces:
- **The model writes; code decides what counts as verified.** The page shows only what actually happened in a run, including sources that failed.
- **Citations cannot be invented.** The model cites collected sources by key, and code builds the reference list.
- **Every figure must appear in the source cited beside it.** A DOI must exist and be registered to the right title, because real DOIs can belong to unrelated papers.
- **No fake success.** No sample papers on failure, no mock text, and no settings that do nothing.
- **Learned rules are kept only on measured evidence**, and every decision is recorded in a tamper-evident ledger.
- **Runs never overwrite earlier results**, and spending limits and local-only access are enforced by the server.

It runs on Claude or any OpenAI-compatible endpoint, in English or Traditional Chinese. A scaffold script creates a new project, with offline tests and a real-browser smoke test. Tested on Windows with Claude live; `references/platform-adapters.md` lists what has not been tested yet, including macOS, Linux and live non-Claude providers.

- Skill folder: `rsi-knowledge-dashboard/`
- Bundle: `rsi-knowledge-dashboard.skill`

### cognitive_task_pilot_skill

Simulate, quality-check and analyse a cognitive-psychology task battery before and while running real participants. First built for the 2026 Attention & Memory battery (35 tasks). Version 2.1 was checked against that project's 350 simulated sessions and its real task modules.

- **Simulate:** headless virtual participants with trial-level noise and a separate random stream per participant and task.
- **Check each new participant:** timeouts, anticipations, dropped frames, tab switches and chance-level accuracy are computed from the trials, so every task is covered. The report lists exclusion candidates and what was not checked.
- **Analyse the group:** one session per participant per cohort, Holm correction, and a declared design per hypothesis (`one_sample`, `between`, `proportion`, `estimate`). N < 2 or zero variance is reported as not estimable, and a missing primary DV is never swapped for another column.
- **Plan the study:** participants × trials trade-off, or a conservative estimate from real pilot data. Simulated effect sizes are refused.
- **Check reliability:** split-half reliability of a condition difference.
- **Calibrate a measure:** large simulated samples show whether the programmed effect is recovered and whether null data stay near 5% false positives. A simulated responder that reads a missing field now fails at once.
- **Share it:** a starter website (Next.js, Supabase login and shared notes, Vercel) that shows group-level results only, with a permission test and a pre-share check. Step-by-step guide in `references/share-website.md`.

Only 5 of the 35 literature benchmarks have been checked so far; the registry marks the rest as unverified.

- Skill folder: `cognitive_task_pilot_skill/` (start with `SKILL.md`; tests in `tests/`). Bundle: `cognitive-task-pilot.skill`
- Session wrap-up and pitfalls: `2026-12-24_Cognitive_Task_Battery_Website_Lessons_and_Pitfalls.md`

### voice2txt (app)

A Typeless-like voice input app with no subscription: Traditional Chinese, English, and Chinese speech → English. It is designed in two stages:
- **Whisper** turns speech into a raw transcript on the user's computer.
- **An LLM** organizes and denoises that transcript: it removes fillers and repeats, applies explicit self-corrections, fixes misheard words and adds punctuation. In zh→en mode it also translates. Contrasts and negations ("Monday, not Tuesday") are always kept.

LLM chain: local Ollama → OpenAI `gpt-6-luna` (high) → Gemini `gemini-3.8-flash` (low) → Whisper only. A failed provider is paused for 60 s. Cloud models are opt-in, use the user's own key and receive text only, never audio. The Windows desktop app (Tkinter + faster-whisper, PyInstaller) is built and verified on fixed audio. The iPhone app (SwiftUI + WhisperKit) is written but not yet compiled.

- App folder: `voice2txt/`. Start with `voice2txt/README.md`; the user manual (Traditional Chinese) is `voice2txt/USER_MANUAL.md`.
- Evidence ledger: `voice2txt/STATUS.md` and `voice2txt/verification/`.
- Session wrap-up and pitfalls: `2026-10-18_Voice2Txt_Whisper_LLM_Lessons_and_Pitfalls.md`

### linked-seminar-deck

Builds or revises a ~30-slide interactive HTML seminar deck plus an editable PPTX, linked to the work's companion sites (a 3-D interactive site, a blog post, a code repo and demo panels). It covers:
- **Reference intake:** a reference folder (NotebookLM notes and an infographic zip), the raw case data and the earlier decks, with one use/crop/reject line per infographic.
- **A /goal prompt template** that becomes the build checklist.
- **Fetching the design skills** (`soil-deck-pipeline`, `soil-html-deck`) from this repo.
- **Building from fragments:** slides keyed by `data-key`, so removing slides doesn't break the interactive panels.
- **Two versions:** a confidential v1 and a lab-shareable v2. A leak scan of the HTML, PPTX and panels blocks the build on any hit.
- **Link wiring:** PPTX "open interactive slide" buttons point to the published deck's `#N`.
- **KaTeX** for math on the linked blog.

It was built from the 2026-11 HHSA review-deck run, where the paper under review could not be shown in the lab version.

- Skill folder: `linked-seminar-deck/`
- Scripts: `assemble_from_template.py`, `build_deck.py`, `leak_scan.py`, `pptx_link_helpers.py`; template `templates/katex_head.html`
- Pitfalls: `linked-seminar-deck/references/pitfalls.md` (18 entries, each with its check)

### research-3d-publication-pack

Turns one research topic into a full publication pack:
- a 3-D interactive website: Blender-built models plus a three.js explorer of a 3-D spectrum such as HHSA H(t, f_c, f_AM), with linked 2-D projections;
- an English review paper with BibTeX and a properly rendered DOCX (math, author-year citations, embedded figures);
- SOIL-structured English HTML and PPTX slide decks;
- a Traditional Chinese homepage blog post in the author's site style;
- staging into a GitHub Pages repo.

It runs as a Jev-engineering two-phase workflow:
- **jev-planner** (high tier) plans.
- **jev-executor-medium** does every production task: PubMed review, analysis, site, paper, decks, blog and staging.
- An independent **high-tier auditor** runs every check. No task goes to the low tier.

It was built from the 2026-10 HHSA 3-D run, where low-tier workers fabricated demo data, broke the explorer and invented author metadata. Every number must come from a file the code wrote, missed targets are reported rather than hidden, and author details come only from the user. Bundled scripts: a real-browser smoke test, a deliverables audit (privacy, stale numbers, leftover markup, missing links and CSS), a Markdown-to-DOCX converter, and a repo staging script that never copies the paper.

- Skill folder: `research-3d-publication-pack/`
- Portable artifact: `research-3d-publication-pack.skill`
- Pitfalls: `research-3d-publication-pack/references/pitfalls.md` (18 entries, each with the check that catches it)
- Session wrap-up and pitfalls: `2026-10-18_HHSA_3D_JEV_Publication_Pack_Lessons_and_Pitfalls.md`

### cognitive-test-to-samd

Takes a lab cognitive or neuropsychological test from research instrument to a
lawfully marketed Software as a Medical Device. Starts from the decision most
teams skip — whether to cross the medical-device line at all, since a
brain-training app is usually *already* lawfully outside the regulation and one
sentence of output text is the crossing. Covers the two-track wellness/clinical
split, age-stratified normative design, the five-item audit that separates
"we collected the data" from "we have admissible evidence", the intended use
statement and its load-bearing wording, and the Taiwan TFDA gate sequence
(分類分級判定 → 醫療器材商許可執照 → QMS/製造許可 → 查驗登記). The reasoning
structure transfers to FDA/MDR; swap the jurisdiction reference file.

- Skill folder: `cognitive-test-to-samd/`
- Session wrap-up and pitfalls: `2026-08-29_NeuroPlay_SaMD_Regulatory_Lessons_and_Pitfalls.md`

### hhsa-closed-loop-prototyping

Builds, audits, and validates research prototypes that combine Holo-Hilbert Spectral Analysis, EEG acquisition, AM-envelope phase detection, and two-rate closed-loop stimulation control. It preserves a strict safety boundary: synthetic, simulated, recording, and marker-only paths are the default; physical stimulation requires verified device documentation and independent safeguards.

- Skill folder: `hhsa-closed-loop-prototyping/`
- Portable artifact: `hhsa-closed-loop-prototyping.skill`
- Session wrap-up and pitfalls: `docs/2026-08-06-hhsa-closed-loop-wrap-up.md`

### hhsa-clinical-timeseries

The offline sibling of the skill above. Takes one patient's dense physiological
recording — CGM, heart rate, HRV, activity, temperature — through a validated
two-layer HHSA and out as a single-file HTML dashboard. Ingests a raw CSV, or
recovers the series from a vendor report PDF when no CSV exists. Settles the
*effective* resolution before decomposing, and tests every claim against
white-noise, AAFT-surrogate and cycle-rotation nulls before it reaches the page.

Built from a worked 13-day CGM case. The decomposition rules are not preferences:
each was a wrong answer first, measured on synthetic ground truth (plain EMD in
both layers — EEMD at 0.2·SD destroys ~75 % of layer-2 modulation energy; PCHIP
rather than cubic spline for amplitude normalisation; ω < f admissibility).

- Skill folder: `hhsa-clinical-timeseries/`
- Pitfalls with measurements: `hhsa-clinical-timeseries/references/pitfalls.md`
- Session wrap-up (繁中): `2026-08-20_CGMS_HHSA_Case_Lessons_and_Pitfalls.md`
- Band-constrained follow-up (繁中): `2026-09-04_Constrained_HHSA_and_Artifact_Publishing_Lessons_and_Pitfalls.md`
  — what happens when the physiological bands are imposed as a *hard* constraint on both the
  carrier and the modulation axis (only 20–29 % of layer-2 amplitude survives), how to compare
  two independent implementations without mistaking method choice for a bug, and the
  template-plus-build-script pattern for publishing figure-heavy pages.
- Cross-disciplinary SOIL deck follow-up (繁中): `2026-10-06_HHSA_JEV_SOIL_Deck_Lessons_and_Pitfalls.md`
  — a `python-pptx` 1.0.2 defect (hardcoded negative chart axis IDs) that let a deck fail to open
  under strict validation while every geometry check and non-validating reader stayed silent; a
  unit-mislabeled helper function that inflated HRV mode periods 3600×; and why only rendering
  through the real target program (PowerPoint via COM automation, not a conversion tool) caught
  either one.
- Runnable with zero patient data: `scripts/make_demo_data.py` plants a known
  answer that a correct pipeline run must recover.

### hhsa-python-vs-matlab

A controlled comparison of the Python implementation above against a
MATLAB-language HHSA written from the NCU / Nguyen et al. reference
specification — same simulated brain waveforms, same clinical record, five
configurations one step apart so every divergence is charged to the choice that
caused it.

Configured alike, the two codebases agree (98.4–100 % of layer-1 variance in
modes matching at |r| ≥ 0.9), so the differences are method, not bugs. The
largest single factor is one the published methods never specify — the
interpolant inside the amplitude normalisation, worth a 4.25 × 10⁶-fold
amplitude inflation. On clean synthetic signals the two decompositions agree; on
a real mode-mixed record they share no mode at all.

- Folder: `hhsa-python-vs-matlab/`
- Session wrap-up (繁中): `2026-08-21_HHSA_Python_vs_MATLAB_Lessons_and_Pitfalls.md`
- Runnable with zero patient data: the seven EEG simulations carry their own
  published ground truth; the clinical record is excluded and its figures are
  skipped with a notice.

## Skills

### Finding Unknowns series (`Thariq_finding_unknown/`)

A seven-skill series that operationalizes Thariq Shihipar's (Anthropic, Claude Code team) "map is not the territory" methodology for agentic work — the observation that once a model is capable enough, output quality is bottlenecked not by the model but by how many of your own unknowns you've cleared before and during delegation. Source: his July 2026 field guide, his podcast interview on planning/looping with Claude Code, and a cross-check against a second independent write-up of the same field guide ([bozhouDev/finding-unknowns-skills](https://github.com/bozhouDev/finding-unknowns-skills)) that surfaced a few refinements folded in below. Packaged together under `Thariq_finding_unknown/` since they form one coherent methodology rather than seven standalone skills.

- **`Thariq_finding_unknown/map-vs-territory`** — the entry point / diagnostic. Frames any prompt-vs-reality gap as one of four quadrants (known knowns / known unknowns / unknown knowns / unknown unknowns) and routes to the right technique below, or to the existing `prototype` / `grilling` skills for the quadrants they already cover. Includes a "signs it's actually working" checklist and a mid-task tension heuristic (torn between following an instruction too literally vs. treating it as vague — that tension itself flags an unresolved unknown). Use when a task feels underspecified or a previous attempt came back plausible-but-wrong.
- **`Thariq_finding_unknown/blindspot-pass`** — pre-work scan of your own prompt for undefined edges and tacit standards, calibrated to what you say you already know. Reports a list; never jumps to generating output. Goal is to teach the person to prompt better, not to decide on their behalf.
- **`Thariq_finding_unknown/reference-anchor`** — when a description would be lossy, point Claude at a concrete reference (source code, a live example, a doc — even in a different language/stack) and have it reproduce the semantics, instead of writing prose that tries to capture them.
- **`Thariq_finding_unknown/decision-first-plan`** — write the implementation plan ordered by decision volatility (data models, interfaces, user-facing behavior first; mechanical execution last), not by execution order, so a plan review doesn't turn into a skim.
- **`Thariq_finding_unknown/deviation-log`** — protocol for unattended multi-step execution: log the assumption before each step, default to conservative choices on edge cases instead of stalling, keep a reviewable trail (`implementation-notes.md`).
- **`Thariq_finding_unknown/comprehension-quiz`** — before merge/accept, Claude writes a decision report front-loading judgment calls and quizzes the human on the least-obvious ones — a knowledge-digestion gate against silent rubber-stamping.
- **`Thariq_finding_unknown/verify-with-rubric`** — for subjective/non-deterministic output (video, design, writing), grade against an explicit rubric in a context-isolated sub-agent rather than trusting the producing agent's self-assessment (self-referential bias).

**Use together as:** `map-vs-territory` diagnoses which quadrant is failing → `blindspot-pass` / `reference-anchor` (or `prototype` / `grilling`) close it before work starts → `decision-first-plan` structures the review → `deviation-log` keeps execution unattended-but-traceable → `verify-with-rubric` and `comprehension-quiz` gate acceptance.

---

### publish-lab-blog

Turns a research analysis, paper, or topic into a house-styled, self-contained **interactive** blog post and publishes it live to the `kidney-cognition-lab` site (GitHub Pages / Vercel), then mirrors to Google Drive. Complements `personal-medical-website` (which builds the site) by shipping individual posts to it.

**Use for:**
- "幫我寫一篇部落格文章" / "發佈到首頁" / "把這份分析變成網頁文章"
- Turning a paper deep-analysis into a popular-science web article with inline SVG/canvas graphics

**Covers the field-tested pipeline:** house-style extraction from a template post → self-contained post with an interactive canvas + colorful SVG figures → registration in three places (`blog/`, homepage card, `sitemap.xml`) → citation verification before publish → **push via PowerShell/GCM (not Git Bash)** → deployment verification → Drive mirror.

**Portable artifact:** `publish-lab-blog.skill`

---

### openclaw-automation

Restores and operationalizes an OpenClaw + LINE assistant on Windows when the local proxy, Cloudflare quick tunnel, or LINE webhook endpoint stops working.

**Use for:**
- OpenClaw LINE webhook outage recovery
- Cloudflare quick tunnel URL rotation after reboot
- Windows startup/daily recovery task setup
- Codex heartbeat automation stale-thread diagnosis

**Included scripts:**
- `scripts/ensure-openclaw-line.ps1` restarts proxy/tunnel, updates LINE endpoint, and runs LINE official webhook test.
- `scripts/line-webhook-proxy.mjs` exposes only `/line/webhook` locally and forwards POST requests to OpenClaw Gateway.
- `scripts/run-openclaw-line-ensure.cmd` provides a stable Windows scheduled-task/Startup wrapper.

**Portable artifact:** `openclaw-automation.skill`

---

### medicloud-word-capture

Turns Taiwan NHI MediCloud (健保醫療資訊雲端查詢系統) views into readable, searchable Word documents for history writing — fixing the "whole-screen screenshot pasted into Word, text too small and blurry" problem. Diagnoses why captures look bad (a 1920×1080 screen shrunk to ~15 cm leaves ~5 pt text), then provides: a narrow-margin Word template (portrait cover + landscape capture pages, patient/date header, source and confidentiality footer); a screenshot batch tool (fixed-pixel `--top/--bottom/--left/--right` strip, auto-trim, full-width landscape placement, prints effective px/inch); and a pasted-table reorganizer that rebuilds a MediCloud 西醫用藥紀錄 page as a **table-free** summary grouped by visit date and by drug, keeping repeated rows as `×N` with their original item numbers.

Built around hard boundaries: the clinician logs in with their own 醫事人員卡 + PIN (there is no API key for individual doctors); the session is never automated; cloud data is for treating the patient, not for research cohorts (that needs an IRB-approved request); source files are read-only and outputs refuse to overwrite; patient data never enters git.

- Folder: `medicloud-word-capture/` (`SKILL.md`, `scripts/`, `assets/` — the template holds no patient data)
- Session wrap-up (繁中, de-identified): `2026-10-19_MediCloud_Word_Capture_Lessons_and_Pitfalls.md`

---

### admission-note

Automatically generates a hospital admission note (`.docx`) from patient data provided via:
- Screenshots / images
- Word files (`.docx`)
- Excel files (`.xlsx`)

**Trigger phrases:** "admission note", "住院病歷", "入院紀錄"

**Output:** A formatted Word document with sections:
Chief Complaint, HPI, PMH, PSH, Medications, Allergies, Family History, Social History, Review of Systems, Vital Signs, Physical Examination, Labs, Imaging, Assessment & Plan.

#### Installation

```bash
# macOS/Linux
cp -r admission-note ~/.claude/skills/

# Windows
xcopy /E /I admission-note "%APPDATA%\Claude\skills\admission-note"
```

Restart Claude Code. Alternatively, use the pre-packaged `admission-note.skill` file.

---

### lecture-notes

Transforms lecture audio recordings and presentation slides (PDF/PPT) into illustrated, structured PDF/PPTX notes in Traditional Chinese, styled after 黃鍔院士 academic report format.

**Primary pipeline (NotebookLM MCP):**
1. Create a notebook via `notebooklm-mcp`
2. Upload audio + PDF slides in parallel (`wait=True`)
3. Generate a `slide_deck` artifact with a custom `focus_prompt` (繁體中文 concept maps, colour-coded nodes, key-takeaway footers)
4. Poll with `ScheduleWakeup(delaySeconds=270)` until done (~5–15 min), then download PDF and/or PPTX

**Trigger phrases:** "lecture notes", "課堂筆記", "錄音轉筆記", "上課筆記"

**Requires:** `notebooklm-mcp` MCP server connected in Claude Code (`/mcp`)

**Fallback pipeline** (if MCP unavailable) — legacy scripts in `lecture-notes/scripts/`:

```bash
uv pip install groq openai pymupdf pillow jinja2 playwright
playwright install chromium
python lecture-notes/scripts/main.py \
  --audio recording.mp3 --slides slides.pdf --output notes.pdf \
  --groq-key $GROQ_API_KEY --openai-key $OPENAI_API_KEY \
  --title "Course Title" --speaker "Speaker Name" --date "2026-04-01"
```

**Output Style:** Each section contains a bold title, a colourful concept map (parchment background, colour-coded nodes, flow arrows), and conversational lecture transcript in Traditional Chinese.

---

## soil-deck — SOIL 三合一簡報 Skill（2026-05-09 合併版）

> ⭐ **推薦入口**：把原本分開的三個 SOIL 簡報 skill 合併成單一 skill，三種模式共用前 5 顆引擎。

**用途：** 在同一個 skill 內提供三種簡報路徑，依使用者場景自動分流：
1. 純圖片 `.pptx`（image 模式）
2. 可編輯文字 `.pptx`（teaching 模式）
3. HTML 簡報（html 模式）

**Trigger：** 任一模式的觸發詞都會進入 `soil-deck`，第一步問「你要哪一種輸出格式」。

**完整文件：** [`soil-deck/SKILL.md`](soil-deck/SKILL.md)
**Mode 子檔：** [`modes/image-deck.md`](soil-deck/modes/image-deck.md) / [`modes/teaching-deck.md`](soil-deck/modes/teaching-deck.md) / [`modes/html-deck.md`](soil-deck/modes/html-deck.md)
**打包腳本：** [`scripts/pack_pptx.py`](soil-deck/scripts/pack_pptx.py)

---

## SOIL 三件套簡報 Skill（2026-05-09 原版，向後相容保留）

> ⚠️ 新使用情境建議用上方 `soil-deck` 合併版。下面這三個資料夾保留供既有自動化引用。

依李俊儀教授 SOIL 教學設計六引擎 + 林長揚 30 條簡報原則打造的三種簡報生成 Skill。圖像生成統一呼叫 OpenAI `gpt-image-2`（ChatGPT/Codex 訂閱者免另設 API key 即可使用）。

### soil-image-deck

**用途：** 純圖片 `.pptx`，每頁一張 AI 生成的全版圖。適合直播暖場、社群貼文、視覺衝擊型開場。

**輸出：** 單一 `.pptx`，每張 slide 即一張 1536×1024 滿版圖。

**Trigger：** 「做純圖片簡報」、「全圖簡報」、「每頁都是 AI 生的圖」

**附帶腳本：** [`soil-image-deck/pack_pptx.py`](soil-image-deck/pack_pptx.py)（用 python-pptx 把 PNG 打包成 pptx）

### soil-teaching-deck

**用途：** 圖 + 可編輯文字的教學簡報。適合教學現場、需後續手動微調文字。

**輸出：** `.pptx`（文字物件可雙擊修改、AI 圖嵌入為插畫）。

**Trigger：** 「做教學簡報」、「上課用的投影片」、「文字可編輯的簡報」、「用 SOIL 做簡報」

### soil-html-deck

**用途：** 自由度最高的單一 `.html` 簡報。支援 Chart.js 互動圖表、可點擊表格、影片嵌入、RWD 跨裝置。圖像 base64 內嵌、可直接分享 URL。

**輸出：** 單一 `.html`（約 1.3–1.6 MB，base64 內嵌）。

**Trigger：** 「做 HTML 簡報」、「網頁版簡報」、「互動式簡報」、「可分享連結的簡報」

### soil-deck-pipeline

**用途：** 研究素材 → 簡報的「總指揮」工作流。串接 NotebookLM MCP（匯出研讀成果）、SOIL 大綱、Codex/ChatGPT gpt-image-2 生圖，最後整合成 HTML 互動簡報 + PowerPoint。內建 Windows / PowerShell / python-pptx 踩坑解法。

**輸出：** 編排流程本身；實際 deck 由 soil-html-deck / soil-image-deck / soil-teaching-deck 產出。

**Trigger：** 「從 NotebookLM 做簡報」、「研究資料到簡報的完整流程」、「HTML 簡報跟 PowerPoint 一起做」、「製作 HTML PPT 跟 PowerPoint PPT 的工作流」

**附帶資產：** [`docs/windows-build-pitfalls.md`](soil-deck-pipeline/docs/windows-build-pitfalls.md)（10 大踩坑）、[`scripts/pptx_pil_stub.py`](soil-deck-pipeline/scripts/pptx_pil_stub.py)（PIL 壞掉時的 python-pptx stub）、[`scripts/compress_images.ps1`](soil-deck-pipeline/scripts/compress_images.ps1)、[`scripts/sync_to_pages.ps1`](soil-deck-pipeline/scripts/sync_to_pages.ps1)（一鍵發布到 GitHub Pages）

### 共同設計憲法

三個 Skill 都遵守：
1. **林長揚 30 原則**（字級 55/34/21/13、Z 字排版、強調色 1-2 種、進度條、標題 ≤10 字…）
2. **SOIL 六引擎**：概念定位 → 脈絡定位 → 頁面架構 → 認知編修 → 風格建構 → 總導演
3. **SOIL 三段式脈絡**：引起動機 → 維持注意 → 喚起行動

### 安裝

複製對應資料夾到 `~/.claude/skills/`，重啟 Claude Code 即可。例：

```bash
cp -r soil-image-deck soil-teaching-deck soil-html-deck ~/.claude/skills/
```

⚠️ **frontmatter 一律用 `description: |`（literal）而非 `>`（folded）**。詳見 [docs/2026-05-09-install-pitfalls.md](docs/2026-05-09-install-pitfalls.md)。

---

### personal-medical-website

**2026-05-10 新增**

從頭到尾只輸出單一 `index.html`，零 build 步驟，瀏覽器直接開啟。
適合臨床醫師、醫學研究者、雙專長學者建立中文個人作品集 + 知識教育網站。

**內建互動模組：**
- eGFR 計算器（CKD-EPI 2021 無種族因子）
- CKD 分期 Chart.js 水平長條圖（自定義 afterDraw marker plugin）
- 腎元 SVG 動畫（速率與 eGFR 連動）
- 大腦 SVG 互動地圖（6 腦區，點擊後資訊面板滑入）
- 認知功能雷達圖（典型老化 vs MCI 切換）
- 3 題 MCQ 測驗（即時回饋 + 解釋）
- 研究著作垂直時間軸、演講/課程 Tab 頁

**Trigger phrases：** 「幫我做個人網站」、「醫師個人頁面」、「學術作品集」、「互動式自我介紹網站」

**踩坑整理（9 個坑，見 SKILL.md）：** Edit 工具 old_string 精確匹配、圖片上傳路徑、onerror 回退鏈、Chart.js plugin 傳入方式、SVG pointer-events、AOS refresh、Chart destroy/recreate、gh 登入確認、YAML | vs >

#### 安裝

```bash
# macOS/Linux
cp -r personal-medical-website ~/.claude/skills/

# Windows
xcopy /E /I personal-medical-website "%APPDATA%\Claude\skills\personal-medical-website"
```
---

## 每日自動化八件套 Skill（2026-05-13 新增）

針對日常閱讀、寫作、會議、求職、資料分析、Email、知識管理、個人看板等場景設計的八個 Skill。設計上**不依賴外部 LLM API**——Claude Code 本身就執行所有任務,所以零 API 花費、零 token 計算、所有資料留在本地。

每個 Skill 都對應一份常見的 OpenAI API 範例,但設計上做了根本改進:強制零捏造數字、強制業務問題前置、強制使用者干預點、反 LLM 陳腐用詞清單、與其他 Skill 的協作整合點。

### research-organizer

把雜亂的研究素材(論文摘抄、會議筆記、調查資料、TXT/MD/PDF 抽出的文字)整理成結構化、可後續行動的研究筆記。固定 7 個區塊(摘要 / 核心論點 / 技術概念 / 可行動洞察 / 引用金句 / 未解問題 / 連結),空區塊整段刪掉。**節錄勝過改寫**,關鍵句直接引用標來源。

**Portable artifact:** `research-organizer.skill`

---

### article-writer

從一個題目或一份素材生出一篇可發布的長文,先產 outline 讓使用者改,再展開成完整文章。支援多平台格式(Medium / dev.to / LinkedIn / Hugo / Jekyll / Substack)。內建反 LLM 文風清單:`delve into` / `leverage` / `In conclusion` 通通禁掉。

**Portable artifact:** `article-writer.skill`

---

### meeting-minutes

把會議逐字稿、Zoom/Teams 自動轉錄、Otter.ai 匯出整理成結構化、可追蹤、可下次接續的會議紀錄。**強制規則**:每個 action item 必須有負責人 + 期限 + 完成標準。Decision vs Discussion 嚴格區分,保留決策理由。

**Portable artifact:** `meeting-minutes.skill`

---

### resume-tailor

把現有履歷根據特定 JD 做客製化調整——重新排序、調整用詞、補強關鍵字,**但絕不捏造**事實。**鐵則**:原文沒數字就不准加。寫前必跑 gap 分析,讓使用者確認哪些是「履歷沒寫但實際有」、哪些是「真的沒做過」。輸出客製履歷 + 改動清單兩份檔。

**Portable artifact:** `resume-tailor.skill`

---

### knowledge-base

個人知識庫的雙向工具:(A) 把外部素材整理成原子化、可連結、有引用的筆記寫入 Obsidian vault 或本地檔案系統;(B) 從現有知識庫查詢、跨筆記綜整、給出帶引用的答案。**走「結構化 + 連結」路線,不是 vector RAG**——Obsidian wikilinks 比 embedding 更適合個人長期知識管理。

**Portable artifact:** `knowledge-base.skill`

---

### email-assistant

處理 email 工作流——閱讀收件夾、回覆既有 thread、從零寫新信、批次分類待回覆信件。整合 Gmail MCP 讀 thread + 存草稿,**絕不主動寄出**。內建中英文反 LLM email 句型禁用清單(`I hope this email finds you well` / `祝商祺` 等)。

**Portable artifact:** `email-assistant.skill`

---

### data-analyzer

對結構化資料(CSV、Excel、JSON、Parquet、SQLite)做嚴謹的探索性分析。**鐵則:零數字捏造**——所有數字一律來自實際 pandas/numpy/scipy 計算,每個聲稱附 `(computed: ...)` 引用。強制問業務問題後才開跑分析。生成 PNG 視覺化 + Markdown 報告 + 可重跑的 Python 腳本。

**Portable artifact:** `data-analyzer.skill`

---

### dashboard-builder

為使用者建立個人化資訊看板——從既有資料來源(Gmail / Obsidian / Calendar / NotebookLM / 本地檔案)聚合成每日 briefing、每週回顧。**預設 Markdown 不是 Streamlit**(個人 dashboard 不該要求跑 server)。**鐵則:零虛擬資料**——資料來源連不上就顯示「⚠️ 連線失敗 @ 時間」,不留空也不塞假資料。

**Portable artifact:** `dashboard-builder.skill`

---

### 八個 Skill 的協作整合

```
日常閱讀     →  research-organizer    →  研究筆記
                                              ↓
寫作發布     →  article-writer         ←       │
                                              ↓
會議追蹤     →  meeting-minutes        →   決議 + actions
                                              ↓
求職應徵     →  resume-tailor                  │
                                              ↓
持久收藏     →  knowledge-base         ←  ─ ─ ┤  (樞紐)
                                              ↓
日常溝通     →  email-assistant        ←       │
                                              ↓
資訊處理     →  data-analyzer          →   報告 + 圖
                                              ↓
聚合呈現     →  dashboard-builder      ←  匯總前 7 個的輸出
```

### 共同設計原則

1. **零外部 API 依賴**:不呼叫 OpenAI / Gemini / 其他 LLM API——Claude 自己做
2. **零捏造**(資料分析的數字、履歷的成就、Email 的承諾、knowledge-base 的引用、dashboard 的數據)
3. **強制業務問題前置**:在資料分析、文章寫作、dashboard 設計時,先問「要回答什麼問題」
4. **使用者干預點**:長流程一定有暫停讓使用者改方向(outline 階段、gap 分析、triage 分類)
5. **反 LLM 陳腐用詞清單**:每個 Skill 都有對應領域的禁用詞庫
6. **協作整合**:每個 Skill 的輸出都可以是另一個 Skill 的輸入,組成完整工作流

---

## Skill 安裝工具（2026-07-07 新增）

### install-skill-pack

安裝下載回來的 Claude Code / Agent skills 集合——**兩種方式**:裝成可整組開關的 **plugin**（本機 marketplace），或攤平成 **全域 skills**（`~/.claude/skills`，短名）。跨平台(Windows / macOS / Linux)。

**Use for:**
- 「幫我把這個 skills repo 裝進 Claude Code」、「裝成 plugin」、「加進全域 skill」
- 修 `/plugin install` 失敗、處理 Windows 空格路徑

**決策原則:** 50+ 的領域大集合 → plugin(可 disable 省 context);少數通用 skill → 全域(短名、常開)。核心觀念:**「啟用」是持久的(做一次)、「呼叫」是每次的**。

**內建跨平台腳本:**
- [`scripts/make_plugin_marketplace.py`](install-skill-pack/scripts/make_plugin_marketplace.py) — 產生 `.claude-plugin/plugin.json` + `marketplace.json`(非標準 `*.plugin.json` Claude Code 不讀)
- [`scripts/install_global_skills.py`](install-skill-pack/scripts/install_global_skills.py) — 依 repo 的 plugin.json 清單把 skill 複製/symlink 到全域,自動攤平巢狀、跳過 deprecated

**收錄的踩坑:** `/plugin` 是介面內指令非 shell 指令、空格路徑用 junction(`New-Item -ItemType Junction`)/symlink 繞過、命名空間冒號兩邊不能有空格、`/plugin install` 會複製整個 repo 到 cache、Windows MAX_PATH/LFS clone 失敗、SKILL.md 的 API 範例會過時。

**Portable artifact:** `install-skill-pack.skill`

---

## 研究工作坊三件套 Skill（2026-07-21 新增）

從研究工作坊素材整合而成的三個「代理式」研究助理 Skill，各自驅動一條真實的本地流程（有 CLI/程式時用之；沒有時優雅降級到 REST API 或範本）。共同設計原則：**零數字捏造、每個聲稱都對照領域基準、來源缺失絕不硬失敗**。

### litreview-agent

一個 benchmark-aware 的文獻回顧／研究助理代理人：依實驗室準則 **與領域標準基準**篩選、排序、解讀新論文，回傳比較式 digest、Excel 比較表、視覺化，以及（可選）NotebookLM 筆記本。以本地 `litreview` CLI（PubMed + arXiv + Obsidian → 去重 → 篩選 → 綜整 → NotebookLM）為機械引擎，無 CLI 時退回開放 REST API。支援各來源查詢覆寫（MeSH vs 純文字）與「廣＋精合併」補回召回。承襲工作坊 LitPilot skill。

**Portable artifact:** `litreview-agent.skill`

---

### datapilot

CIPH 認知訓練研究的資料整理代理人：把各場地新收的受試者檔案匯入、轉換、整合成實驗室 master 格式，驗證、標記問題，產出整合表、驗證報告與整理後的看板。預設走 CIPH master schema，改參考檔即可套用到任何目標 schema。工作坊原樣收錄。

**Portable artifact:** `datapilot.skill`

---

### neuropilot

驅動 VCL 閉迴路 EEG／MDD 生物標記流程的代理人：10 階段工作流，前處理 resting-state EEG（Zapline 去線噪、濾波、壞通道內插、ASR、ICA + ICLabel、切 epoch），抽取頻譜／EMD 特徵，訓練防洩漏 ML 模型，檢驗 EEG 能否預測抗憂鬱治療反應，並對照 permutation／bootstrap／FAA-only／HDRS-only baseline。透過 `TASK3_PROJECT_ROOT` 環境變數接上本機程式碼。**僅供探索研究，非臨床建議。**

**Portable artifact:** `neuropilot.skill`


---

## Harness OS（2026-09-02 新增）

### harness-os

把長時程交付當成作業系統來跑，而不是當成一段很長的對話。狀態落盤、子任務以真正的
背景行程隔離、**動工前**寫好「完成」的契約、任何東西被宣告完成前都要通過實體驗證，
沒通過時走一條由證據驅動、帶回歸閘門的修復迴圈。

理論來源是 Lilian Weng 的
[Harness Engineering for Self-Improvement](https://lilianweng.github.io/posts/2026-07-04-harness/)（2026-07-04）；
該文的 14 篇參考文獻全部讀完，每個機制對應到哪篇論文的哪一節記在
`harness-os/references/evidence-ledger.md`。文中「harness 即 OS，應封裝複雜邏輯並
保持介面簡單」正是這裡 kernel／skill 分工的設計綱領。

它要解決的是物理層的失敗，不是智力層的：忘記進度、對同一個失敗指令重試到爆預算、
讀 PDF 讀到 context 崩掉、**宣告完成但檔案是空的或塞滿 TODO**、修好 A 弄壞 B、
一直在修症狀而不是機制。

核心機制（皆有論文出處）：

- **失敗簽名** `(verifier_cause | causal_status | mechanism)` 三元組精確分群 — Self-Harness
- **可證偽的變更聲明**：每次修改附帶預測，下一輪以實測歸因，預測沒落地就回滾 — AHE
- **held-in / held-out 升級閘門**：held-in 要進步、held-out 不准退步，兩者皆須成立 — Self-Harness
- **增量式 playbook**：只追加、不整體重寫（整體重寫會把細節磨掉） — ACE
- **踏腳石存檔**與 rollback — DGM / Meta-Harness

一個違反直覺但可行動的實證結論（AHE 消融）：增益來自 **tools / middleware /
long-term memory，不是 system prompt**。東西壞掉時，先問「缺什麼工具、什麼該自動
執行、什麼該被記住」，而不是去改指令措辭。

內含六個領域 profile（醫院系統與打卡、國科會計畫、EEG/HRV 方法開發、本機 PDF
文獻庫、學術寫作、門診認知測驗 App），以及八個現成的 `cmd:` 驗證器 — 預算與方法
對齊、段落重複與縮寫、引用可解析、語料涵蓋完整、術語一致、可重現性與資料洩漏、
試驗資料完整性、反應時間時鐘品質。

**誠實的限制**（程式碼、skill、README 三處都寫明）：這個迴圈的上限等於驗證器的
忠實度；`guard` 是絆線不是沙盒；主觀目標上絕不無監督執行。

```bash
python harness-os/scripts/harness_kernel.py selftest      # 31 checks
python harness-os/scripts/verifiers/test_verifiers.py     # 64 checks
cp -r harness-os/skills/* ~/.claude/skills/
```

純標準函式庫，Python 3.8+，Windows / macOS / Linux 皆可跑，無第三方相依。

- Plugin 資料夾：`harness-os/`
- 使用手冊（繁中）：`harness-os/USER_MANUAL.md`
- 驗證器說明：`harness-os/scripts/verifiers/README.md`
- 相對於原型改了什麼：`harness-os/references/prototype-delta.md`
- Session wrap-up and pitfalls: `2026-09-02_HarnessOS_Lessons_and_Pitfalls.md`

---

## JEV Engineering（2026-09-29 新增）

### life-os

照 **Compass**（Mike Schmitz 的系統、Daniel Agrici 的
[Obsidian 模板](https://github.com/AgriciDaniel/compass)）結構，蓋在既有 Obsidian 第二大腦上的
Life OS；GTD 五個階段裡「不需要生成文字的判斷」交給上面的 `jev-engineering`。

```
[G] 生成    -> Claude：夜間教練、週回顧、退修引導（12 則 prompt，各有 risk 屬性）
[D] 決策    -> jev-engineering（local provider）：可行動嗎／哪一類／哪個領域／多急／多耗神／歸到哪
               一則收件一次 jev.decide()，jev.gate() 依標籤設閘；信心由使用者的裁決校準
[C] 硬規則  -> 程式碼：7 日平均（附分母）、連續天數、Build Order 解鎖、80% 一致性、只追加保護
```

- **Compass 結構**放在 vault 的 `Life OS/` 底下（`00 Dashboards` … `08 Tasks`、`Meta/views/*.js`、
  `Prompts`、`Guide`），每日筆記沿用 vault 原有資料夾。不需要 Templater / Periodic Notes / Tasks：
  view 自己用模板建週記、季記、退修；Dataview 讀 Tasks 的 emoji 格式。
- **一層一層打開**：照上游 `Guide/11 Build Order`（第 1／31／61／91／121 天），且上一層一致性
  ≥ 80% 才開下一層——Python `unlock.py` 與 Obsidian `gate.js` 兩邊實作，`checks.sh` 比對常數。
- **技能是真的被用、不是被模仿**：`lifeos/jev/` 是 `jev-engineering` 的原封複本，雜湊鎖在
  `JEV_VENDOR.json`；手改複本或把舊的私人決策層加回來，建置就失敗。
- **部署不會吃掉使用者的字**：程式檔每次覆寫；設定檔、人生主題、任務總表等「種子檔」只建立一次，
  之後只在雜湊證明未被修改時才升級；退役檔同理。拋棄式 vault 測試釘住這個保證。
- **臨床邊界**：程式只在本機數「🏥 臨床」區塊有幾筆，只把兩個數字寫進 frontmatter；
  承載它們的物件結構上裝不下字串。
- 繁體中文使用手冊（14 章）：`life-os/vault-src/Guide/使用手冊.md`

```bash
cd life-os
bash scripts/checks.sh           # 70 項客觀證據（部署相關檢查需要本機 vault）
python eval/test_smoke.py        # 124 項行為測試，不需要 key、不連網
python scripts/triage.py --demo  # 用範例收件試玩 JEV 釐清，不碰任何檔案
```

**誠實的限制：** Obsidian 端（12 個 view、`nightly.js`、`capture.js`）只通過 `node --check`，尚未在
真實 app 裡驗證；決策層的 criteria 字詞是在沒有任何真實收件下寫的，靠校準保證安全、不保證準確。
路徑（`G:\我的雲端硬碟\Second Brain`）寫死在 `deploy.sh` 等處，可用 `LIFEOS_VAULT` 覆寫。

- 工作區：`life-os/`（`CLAUDE.md`、`UNKNOWNS.md`、`HANDOFFS.md` 記錄五個階段的決策與更正）
- 上游 Compass 對照：`life-os/references/compass-upstream.md`
- Session wrap-up and pitfalls: `2026-10-01_Life_OS_Compass_JEV_Lessons_and_Pitfalls.md`

### jev-engineering

把 agent loop 裡**不需要生成文字的決策**從前沿模型搬到便宜的校準決策層（System One
決策模型 / TypeSafe Jev），並用信心值控制升級。生成留在 LLM，硬規則留在程式碼：

```
[G] 生成    -> 前沿 LLM，完全不動
[D] 決策    -> System One 決策層，typed answer + 校準機率
[C] 硬規則  -> 程式碼：迴圈上限、花費上限、檔案存在、黑名單、算術、日期
```

這是**減法，不是遷移**——沒有任何 LLM 本來就擅長的工作被搬走，搬走的是它從來不該
接的那一類呼叫。之所以成立，不是因為決策層便宜，而是因為它**從不進入對話**：不載入
歷史、不產生 token、不留下需要重建的 KV cache。這是「決策層」和「換一個便宜模型」
的架構性差別，也是分層路由過去兩年失敗的原因。

理論來源是 Li et al. (2026)
*JEV-as-a-Judge: Accept When Confident, Escalate When Unsure*（CMU，語料中未附 arXiv 編號），
加四篇實作長文（@N01ennn 的 agent loop 指南、@0xCodila 的十步路線圖、@polydao 的
Claude Code hook 實作、@0xwhrrari）。所有 API 細節都對照官方文件重新驗證過——
其中兩篇長文使用的 `result.choices[...]` / `result.nouls[...]` **在文件裡並不存在**
（正確的是 `answers[...]`，所有 primitive 共用），照抄會在 runtime 拿到 `AttributeError`。
這類不一致全部記在 `jev-engineering/UNKNOWNS.md`。

涵蓋十二個 fork，每個一份 playbook：

| Fork | Playbook |
|---|---|
| 跨層跨平台 model routing | `01` + `15` |
| 任務中自我切換（含該不該切的算術） | `16` |
| 輸入護欄：注入、濫用、越界 | `02` |
| tool-call gating（8 個 capability class） | `03` |
| 收件匣 / 工單 / issue 分流 | `04` |
| reranking 與查詢感知壓縮 | `05` |
| LLM-as-judge 評估與 cascade | `06` |
| 批次標註（可續跑的 map-reduce） | `07` |
| 即時控制：遊戲、bot、機器人、交易 | `08` |
| 信心閘本身（四個出口） | `09` |
| 複合決策：DAG、投機、漏斗、集成 | `17` |
| 路由堆疊的經濟學 | `11` |

三個**被實測推翻的直覺**（都寫進程式而不是留在註解）：

- **「借一個便宜模型跑一步」不一定省錢。** 來回切換划算的條件是
  `Y×(A_out − B_out − A_in) > B_in×(X + Z)`；相鄰兩層 output 價差只有 1.7 倍時，
  KV cache 重讀費用主導，**任何 context 大小都不划算**。第一版文件寫成絕對規則，
  被自己的 demo 反駁，現在不等式寫在文件裡且以五組價格對照實作驗證。
- **router 要打敗的不是「全部用最強的」，是「先用便宜的、失敗才往上爬」。**
  後者不需要 router、不需要 registry、連一次決策呼叫都不用；能力梯度平緩時它在
  **任何** router 準確率下都勝出。`router_breakeven_accuracy()` 在動工前就給答案。
- **完成率必須和成本擺在同一張表。** 把重試當獨立事件時「全部用最弱的層」是成本
  最低的政策——而它只完成 62 % 的任務。`retry_recovery` 讓重試衰減，完成率成為欄位。

政策優先於分類器：`secrets` 這個 data class 不是路由結果而是**停止**（`PolicyStop`）；
tool gate 的 8 個 capability 裡有 4 個（對外傳輸、憑證存取、花錢、`other`）門檻設成
`1.01`——一個永遠達不到的數字，讓「一律問人」和可調門檻寫在同一張表裡。

**誠實的限制**（程式碼、SKILL.md、UNKNOWNS.md 三處都寫明）：本專案**從未呼叫過真實
API**，137 項測試全部跑在 stub 與 local provider 上；沒有任何門檻或成功率是量測來的；
`models.json` 裡 9 個模型有 7 個沒有價格、6 個沒有 `api_id`，這是刻意的——沒有價格
的模型永遠不被當成免費，`Model.callable_id` 沒填 id 就直接 raise 而不是把顯示名稱
當識別碼送出去。`UNKNOWNS.md` 用四象限記錄全部未知，並按「關掉一個要花多久」排序。

```bash
cd jev-engineering && bash .claude/checks.sh   # 結構 + registry + 137 項行為測試
python skills/jev-engineering/assets/examples/route_models.py   # registry、切換算術、政策比較
claude plugin marketplace add ./jev-engineering
```

全部離線可驗證，不需要 API key、不連網。純標準函式庫，Python 3.9+，
Windows / macOS / Linux 皆可跑，無第三方相依。

**沒有 key 也能用（2026-09-29 新增）：** `JEV_PROVIDER=local` 是一個真的決策層，不是 stub——
在本機用每個選項自己的 criteria 文字評分（~0.1ms、零成本、離線），再由
`assets/jev/calibration.py` 對照「你自己裁決過的結果」校準信心；樣本不足的信心帶一律回報
0.30 並升級給人。`life-os/` 就是跑在這個 provider 上的完整實例。

- Plugin 資料夾：`jev-engineering/`
- Skill 入口（可攜、host-agnostic）：`jev-engineering/skills/jev-engineering/SKILL.md`
- 18 份 playbook：`jev-engineering/skills/jev-engineering/references/00-17`
- 模型 registry（tier × platform，**當成資料**）：`jev-engineering/skills/jev-engineering/assets/jev/models.json`
- 行為測試（137 項，stub / local provider）：`jev-engineering/skills/jev-engineering/eval/test_smoke.py`
- 未知清單（四象限）：`jev-engineering/UNKNOWNS.md`
- Session wrap-up and pitfalls: `2026-09-29_JEV_Decision_Layer_Lessons_and_Pitfalls.md`
