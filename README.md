# Incubator

> **Repository: `Incubator`** (this git repository, `D:\Incubator`).
> **Product: `agentflow`** (the Python package, CLI and web app that live inside it).
> The two names are not interchangeable: "this repository" is always **Incubator**;
> "this product / package / command" is always **agentflow**.

[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](agentflow/pyproject.toml)
[![Version](https://img.shields.io/badge/version-1.0.0-informational)](agentflow/pyproject.toml)
[![Status](https://img.shields.io/badge/status-pre--acceptance-orange)](#project-status-and-limitations)
[![Tests](https://img.shields.io/badge/tests-local%20dev%20gate-lightgrey)](agentflow/DEVELOPMENT.md)
[![License](https://img.shields.io/badge/license-Proprietary-red)](#license-and-citation)

**Incubator is the repository of a research project; its product is `agentflow`, an autonomous
multi-agent framework for mathematical research.** A conductor dispatches specialist roles —
retrieval, statement registration, relation analysis, research loops, numerical experiments,
attack steps, manuscript writing, review, proof verification and Lean formalization — and every
claim lands on an append-only ledger with evidence, cost and an audit trail you can re-derive.

**Current status (honest):** working and judge-backed, **not feature-frozen**, and **not
production-ready**. The current real-machine acceptance evidence is the **2026-12-23 triangle run**:
it closed **7 pass + 1 `na`** (`load_bearing`), `can_close=true`, exit 0, 0 blockers, and the current
code reproduces that result. The demo cases live under [`demo/`](docs/DEMO.md): `triangle` is the
current acceptance demo; `my-research-6` is an **old-workspace demo** kept as a historical export
(closed 2026-12-17 as 7 pass + 1 `na`, before the later gates); the walkthrough PPT and `demo/README.md`
are reading aids. An earlier intermediate 2026-12-20 reading was 6 pass + 2 `na`. See
[Project status and limitations](#project-status-and-limitations) for the readings and caveats.

**How to use this README.** This file is the front door and the reading guide: it gives the short version, the real readings and the caveats; **the full mechanism, operating detail and source-level explanation live in [`agentflow/docs/`](agentflow/docs/README.md)**. Where each section's "more detail" lives:

| What you want | Start here in this README | Then read in `agentflow/docs/` |
|---|---|---|
| 10-minute orientation; why the system exists and what it does not do | Current status, *What it is*, *Why it exists* | [`WHY-AGENTFLOW.md`](agentflow/docs/WHY-AGENTFLOW.md) · [`DEMO-READING.md`](agentflow/docs/DEMO-READING.md) (Chinese, both demos, evidence-chain example, recompute commands) |
| What the system actually contains — every mechanism, not just the named ones | *What you get*, *Key ideas*, *Architecture* | [`SYSTEM-CAPABILITIES.md`](agentflow/docs/SYSTEM-CAPABILITIES.md) (13 mechanism domains, source modules, links) → [`ARCHITECTURE.md`](agentflow/docs/ARCHITECTURE.md) · [`ROSTER-AND-DISPATCH.md`](agentflow/docs/ROSTER-AND-DISPATCH.md) · [`COMMUNICATION-AND-HANDOFF.md`](agentflow/docs/COMMUNICATION-AND-HANDOFF.md) · [`CLOCKS-AND-TIMERS.md`](agentflow/docs/CLOCKS-AND-TIMERS.md) · [`MONITORING.md`](agentflow/docs/MONITORING.md) |
| Roles: what each one is for, can do, must respect and how it hands work on | *The eleven roles* | [`ROLE-GUIDE.md`](agentflow/docs/ROLE-GUIDE.md) → `ROLE-A.md` … `ROLE-M.md` (each has positioning, scenarios, discipline, collaboration and **key tool logic & implementation**) → [`ROLE-SPECS.md`](agentflow/docs/ROLE-SPECS.md) |
| "I am in this situation — what happens next?" | *One research run* | [`CHAINS.md`](agentflow/docs/CHAINS.md) → `CHAIN-RETRIEVAL.md`, `CHAIN-CONJECTURE-TO-THEOREM.md`, `CHAIN-PAPER-AND-REVIEW.md`, `CHAIN-FAULT-REPAIR.md`, `CHAIN-OPTIMIZE.md`, `CHAIN-STOP-RESUME-INHERIT.md` |
| Install, run, answer, stop, resume, read the record | *Quick start*, *Going deeper* | [`INSTALL-AND-FIRST-RUN.md`](agentflow/docs/INSTALL-AND-FIRST-RUN.md) · [`USER-GUIDE-CLI.md`](agentflow/docs/USER-GUIDE-CLI.md) · [`USER-GUIDE-WEB.md`](agentflow/docs/USER-GUIDE-WEB.md) · [`USER-TEST.md`](agentflow/docs/USER-TEST.md) |
| Ledger, events, numbering, evidence, signatures, void/retire, paper/MAPPING | *Key ideas* | [`PART-LEDGER-AND-STORE.md`](agentflow/docs/PART-LEDGER-AND-STORE.md) · [`LEDGER-MECHANICS.md`](agentflow/docs/LEDGER-MECHANICS.md) · [`MANUSCRIPT-NUMBERING.md`](agentflow/docs/MANUSCRIPT-NUMBERING.md) · [`PART-EVIDENCE-AND-SIGNS.md`](agentflow/docs/PART-EVIDENCE-AND-SIGNS.md) · [`VOID-AND-RETIRE.md`](agentflow/docs/VOID-AND-RETIRE.md) · [`PAPER-WRITING-PLAYBOOK.md`](agentflow/docs/PAPER-WRITING-PLAYBOOK.md) |
| Limits, terminology, what changed recently, design invariants | *Project status and limitations* | [`LIMITS-AND-NON-GOALS.md`](agentflow/docs/LIMITS-AND-NON-GOALS.md) · [`GLOSSARY.md`](agentflow/docs/GLOSSARY.md) · [`LATEST-DESIGN-2026-12.md`](agentflow/docs/LATEST-DESIGN-2026-12.md) · [`DESIGN-BASELINE.md`](agentflow/docs/DESIGN-BASELINE.md) · [`PROMPT-HISTORY.md`](agentflow/docs/PROMPT-HISTORY.md) |
| Contribute or change the code | *Contributing* | [`DEVELOPMENT-SPEC.md`](agentflow/docs/DEVELOPMENT-SPEC.md) · [`READING-MAP.md`](agentflow/docs/READING-MAP.md) · [`SYSTEM-COMPONENTS.md`](agentflow/docs/SYSTEM-COMPONENTS.md) · [`agentflow/DEVELOPMENT.md`](agentflow/DEVELOPMENT.md) |

The authoritative map of all 64 documents is [`agentflow/docs/INDEX.md`](agentflow/docs/INDEX.md); reading order by audience is [`agentflow/docs/README.md`](agentflow/docs/README.md). They are hand-written and grounded in the current `src/agentflow/` code (no generated dumps; no facts resting on another document or manuscript).

## Table of contents

- [How to use this README](#how-to-use-this-readme)
- [Naming: repository vs product](#naming-repository-vs-product)
- [What it is](#what-it-is)
- [What you get: four concrete outcomes](#what-you-get-four-concrete-outcomes)
- [When it fits — and when it does not](#when-it-fits--and-when-it-does-not)
- [The eleven roles, and how work moves](#the-eleven-roles-and-how-work-moves)
- [One research run, from sentence to deliverable](#one-research-run-from-sentence-to-deliverable)
- [Why it exists](#why-it-exists)
  - [How this differs from ad-hoc AI maths](#how-this-differs-from-ad-hoc-ai-maths)
- [Key ideas](#key-ideas)
  - [The eight-cell closing gate](#the-eight-cell-closing-gate)
  - [Evidence and the signature chain](#evidence-and-the-signature-chain)
  - [The ledger and write authority](#the-ledger-and-write-authority)
  - [A declarative role surface](#a-declarative-role-surface)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Going deeper](#going-deeper)
- [Repository layout](#repository-layout)
- [Documentation](#documentation)
- [Latest updates](#latest-updates)
- [Project status and limitations](#project-status-and-limitations)
- [Contributing](#contributing)
- [License and citation](#license-and-citation)
- [Acknowledgements](#acknowledgements)
- [Repository facts](#repository-facts读数判据在守)

## Naming: repository vs product

Two roots, on purpose. The git root is this directory (`D:\Incubator`, GitHub
`yujake/Incubator`); the product root is [`agentflow/`](agentflow/README-PRODUCT.md), where
`pyproject.toml` lives.

| Layer | Name | Where it appears |
|---|---|---|
| [`agentflow/docs/README.md`](agentflow/docs/README.md) | **the order to read in**: newcomer / run it / change code / design / limits / glossary — one hop from here |
| Repository | **Incubator** | git root, GitHub repo name, `.git`, `git clone https://github.com/yujake/Incubator.git`, `README.md`, `AGENTS.md` |
| Product / Python package / CLI | **agentflow** | `agentflow/`, `pyproject.toml` (`name = "agentflow"`), `python -m agentflow`, `pip install -e agentflow`, `agentflow --help` |
| Python import | `agentflow` | `import agentflow`, `from agentflow import cli` |
| Web app | agentflow web UI | `python -m agentflow web`, served from `agentflow/src/agentflow/web/static/` |

Rules of thumb: if the sentence is about **the checkout, the repo, git or this file**, write
**Incubator**; if it is about **the package, a command, a module or an import**, write
**agentflow**. "Incubator" is never an import name, and "agentflow" never names the repository.
Commands below that say "run in `agentflow/`" mean that product directory.

The documents and the prompts use Chinese for many domain terms; this README keeps the English
name and gives the Chinese one so the two vocabularies can be matched:

| English (used here) | Chinese (used in docs and prompts) |
|---|---|
| ledger | 台账 |
| closing gate | 收工门（八格） |
| evidence grade / evidence kind | 证据等级 / 证据档位 |
| signature | 签 |
| summon / dispatch | 派活 |
| statement | 命题 |
| pending candidate | 待入库候选 |
| protected zone (FC-27) | 禁改区 |
| tri-state (0 / 1 / 2) | 三态 |
| local dev gate | 本机开发门 |

## What it is

`agentflow` turns one sentence of research intent into a traceable research record. Rather than
letting a single model answer in one pass, it assigns the work to fixed roles with **disjoint
authority** and makes every step land on an append-only ledger.

- **Eleven roles.** Ten specialists plus a conductor: **A** literature retrieval, **B** statement
  ledger, **C** relation analysis (read-only), **D** research loop, **E** numerical experiments,
  **F** multi-round attack, **G** manuscript writing, **H** review (read-only), **V** proof
  verification (read-only), **L** Lean formalization, and **M**, the conductor. **68 actions**
  are declared across them, **57** of which are summonable.
- **Sixteen ledger tables.** `statements` (concept rows included), `relations`, `literature` and
  `lit_candidates`, `conjectures`, `research_questions`, `attack_plans`, `experiments`,
  `documents`, `dependencies`, `review_findings`, `analysis_reports`, `search_requests` /
  `reprocess_requests`, `tasks` and `usage_ledger` — each a JSON snapshot, plus one append-only
  `data/events.jsonl` from which every snapshot can be rebuilt. A seventeenth table,
  `eval_results`, was retired on 2026-11-22 — it never had a writer.
- **A hard closing gate.** Eight cells are computed from the ledger (never typed by hand); each
  reports one of five states — `pass` / `fail` / `unknown` / `na` / `blocked_pending_fix` — and
  the gate reduces them to a tri-state verdict (`pass` / `fail` / `unknown`) with exit codes
  `0` / `1` / `2`. `blocked_pending_fix` is a checked, definite blocker (a defect obligation is
  still open), not a "could not check".
- **Startup self-heal.** A run started through `start`, `--resume`, `run-agent`, or the web run
  surface first sweeps six classes of stale state on the board (S1–S4 clear dead-parent work items,
  terminal ownership, defects without a fix obligation, and pending signatures with an empty
  carrier; S5 opens proof items for unsigned concepts; S6 resumes optimisation items) and writes
  the reading into the opening facts; `--no-selfheal` turns it off.
- **Evidence, not adjectives.** A five-bit model (`numeric`, `proof`, `reviewed`, `formal`,
  `audited`) mechanically derives each statement's grade; a row that says "theorem" must be
  readable in the table that owns proofs.
- **A persistent workspace.** A workspace is a plain directory: tables, event log, sessions,
  manuscripts, artifacts and signatures survive across runs, processes and instances.
- **A local web surface.** `python -m agentflow --root <ws> serve web` serves a dashboard over the same
  ledger (read-only by default; `--allow-writes` enables the POST surface; the older `web` name still
  works). Its built frontend is committed, so Node is not needed to view it.

It can also drive a single role as a chat-like loop, but its main strength is research mode: a
persistent workspace where many roles work across many turns and sessions while keeping a record
of what was claimed, what was checked, what was refused, and what it cost.

### Five ways to run it

| Form | Command (run in `agentflow/`) | Roles | Typical use |
|---|---|---|---|
| Multi-role research | `python -m agentflow --root <ws> start --task "…"` (`--mode research`, or `auto`) | conductor **M** (summons A/B/C/D/E/G/H); **V** is summoned by B/E/F; **L** only by B and only with Lean on | the main path: long research, cross-session |
| Single-role loop | `python -m agentflow --root <ws> start --mode role --role B --task "…"` | exactly one role | debugging a role, re-running one step |
| Topic pipeline | `python -m agentflow --root <ws> start --mode topic --task "…"` | retrieval → extraction → topic run (`runflow.run_topic`) | a small one-shot job |
| Read-only web | `python -m agentflow --root <ws> serve web` (old `web` / `start --watch` still work) | none (no model calls) | watch sessions, ledger and board |
| Offline self-check | `python -m agentflow --root <ws> doctor` (or `init` → `submit` → `run-a --provider fixture`) | none | check this machine and the record path without a model |

> The old offline demo is **retired**（已退场）: `agentflow demo`, the library entry point
> `agentflow.demo`, its artifacts and fixtures were removed wholesale on 2026-11-22
> (owner ruling DEMORETIRE). `cli demo` is the **old path**（旧路径）: the name remains
> parseable, but it exits `2` with a pointer and the library has no replacement implementation.
> See [Project status and limitations](#project-status-and-limitations).
>
> The two **current** demos are `demo/my-research-6` and `demo/triangle` (see [`demo/README.md`](demo/README.md)).
> `agentflow serve demo` is still a retired pointer; the offline retrieval provider (`--provider fixture`)
> is a separate mechanism and still works.


## What you get: four concrete outcomes

The reference deck [`agentflow_系统功能与核心优势_对比实证.pdf`](agentflow_系统功能与核心优势_对比实证.pdf) describes four improvements over ad-hoc "vibe mathing". Here is what those mean in the actual product, and what is *not* promised.

### 1. A clean, replayable workspace

A run does not leave a pile of chat transcripts and half-named files. Each role has a fixed landing point; record-bearing files are tied to numbered ledger rows and/or `ARTIFACTS.jsonl` entries (the artifact ledger can have unregistered entries that `artifacts` reports as `unowned`, so coverage is a reading, not a promise): `data/` holds the 16 ledger tables plus `events.jsonl`; `manuscripts/<role>/` holds manuscripts; `out/package/` holds the paper sources, PDF, `MAPPING.json` and compile receipt; `out/vsigns/` holds signatures bound to a body sha; `sessions/` and `runs/` hold the complete event and process traces. Manuscript numbers are issued by the system (role prefix + kind + six digits), so two roles never collide. The triangle export in this repository, for example, is a complete workspace of 1,875 files and 222 directories (about 320 MiB), including all `TASK-*` instructions, prior sessions and runs. `python -m agentflow --root <ws> status` / `verify` / `artifacts` read the same record the roles wrote.

### 2. Independent review instead of self-review

The model that writes a proof or a paper is not the one that signs or accepts it. **V** verifies a proof manuscript line by line against its statement and dependencies; a proof is signed only after 3/3 consecutive `成立` verdicts (E's exhaustive experiments have their own V-reviewed path). **H** reads only the paper, and every round's findings are tied to the sha256 of the `main.tex` it reviewed. **C** runs deterministic analyses (proof chains, definition coverage) without an LLM. A proof grade is computed from evidence bits, not typed in by the author: a V-signed text proof reaches `pre_theorem`; `theorem` needs an additional machine check (Lean or an exhaustion certificate). Author, signer and reviewer are separate roles with separate ledgers, so the author cannot issue their own signature; the remaining failure mode is a human or process mistake, which the refusal gates and the audit trail try to make visible rather than impossible.

### 3. A logical chain you can follow backwards

From a sentence in the paper back to an object on disk: a theorem in `main.tex` → its row in `MAPPING.json` (with `stmt` id, proof manuscript, file and body sha) → the `statements` ledger row → its dependencies and evidence rows → the proof manuscript and its signature (`out/vsigns/<sha>.json`) → the V verification ledger → the paper appendix rendered by `papermapping`. The appendix tables are rendered from the ledger, not transcribed by hand; definition rows state the file where the definition lives; MAPPING and appendix are checked for agreement (`mapping_paper_mismatch` refuses a drift). The `MAPPING.json` records its `lean_enabled` generation mode so the Markdown rendering does not drift when a reader uses a different Lean switch. Claims-to-evidence links and quote spans are themselves checked; a broken link produces a named refusal rather than a silent "looks fine".

### 4. Automated orchestration with hard stops

M is the only dispatcher: it reads the task, splits work, summons roles over a fixed permission graph, monitors clocks/boards and decides when to call the closing gate. Startup self-heal (S1–S6) resumes interrupted work, restores continuation items, and refuses to leave half-written responsibilities behind; pending signs are registered and consumed; the closing gate computes eight cells from the ledger (not from the model's opinion), and the final verdict is a mechanical `can_close` that requires `m_says_done`, clean retirement, stopped programs and no fail/unknown cell. Exit `2` means "could not check" — never a soft pass. The human sets direction, budget and acceptance, answers questions, and can stop or continue; the operator does not have to re-issue every next step.

**What this does not give you.** It is not a one-click autonomous paper machine, and it does not replace Lean with its own proof checker: **Lean is an optional, default-off capability — using it off is a supported mode, not a defect.** In both real runs the main theorems are V-signed *text* proofs (`pre_theorem`), a legitimate evidence grade; the 2026-12-17 run enabled Lean 4.7 to machine-check one lemma only, and triangle did not use Lean for the main claims. The real runs took 15 h 39 min and about 21 h 20 min, including operator-guided close rounds and repair rounds; both required human decisions. It is a workbench for auditable research, not a replacement for mathematical judgement.

## When it fits — and when it does not

**Good fit**

- You want to run a long, multi-step mathematical investigation where the record matters: which claim came from which proof, which proof was signed, what a reviewer objected to, and what was spent.
- You want to inspect or extend the orchestration machinery: roles, write authority, evidence grades, closing gates, self-heal, inheritance, paper assembly.
- You can provide a model API key and a budget, run on the reference platform (Windows 10/11; Python 3.11+), and read Python code when something needs changing.
- You want concrete worked examples: the `demo/` folder contains two complete real workspaces and the slides `PAPER-WALKTHROUGH.pptx`.

**Poor fit**

- One-off questions or quick literature summaries: a single chat turn is cheaper and faster.
- Lean-first formalisation projects: agentflow treats Lean as an optional checker for `L`-authored lemmas; it is not a proof-assistant workflow.
- Hands-off "give me a publishable paper" use: the demos show the system can produce a reviewed 10-page paper and a complete evidence trail, but also that an operator guided closures and repairs. Treat the outputs as drafts to audit, not as camera-ready truth.
- Production or multi-tenant service: local single-user workspace, JSON ledgers, no database, no authentication beyond local token/CSRF, and a small write surface. See [Project status and limitations](#project-status-and-limitations).

## The eleven roles, and how work moves

There are ten specialist roles (A–H, V, L) plus the conductor **M**. A role may only summon along the arrows derived from `src/agentflow/specs/*.py` (`capabilities.ALLOWED_EDGES`); "responsible for" and "allowed to write" are different axes: writes go through declared tools and write sets.

| Role | What it is for | Typical outputs | May summon |
|---|---|---|---|
| **M** | Conductor: reads the task, dispatches work, watches time/board, calls the closing gate | `conductor.*` calls, task rows, delivery/closing record; **M cannot be summoned** | A, B, C, D, E, G, H |
| **A** | Literature retrieval: finds papers, downloads, extracts text, registers candidates | `library/`, `literature` / `search_requests` rows | B |
| **B** | Registration and manuscript custody: ingests signed proof manuscripts, writes statement rows, owns the signed-proof path and continuation | `statements` rows, `manuscripts/B/`, `b-*` records | C, D, H, L, V |
| **C** | Deterministic analysis: proof-chain and definition/coverage reports, no LLM | `analysis_reports` rows, `manuscripts/C/` | — (no outgoing edge) |
| **D** | Research lead: reads literature, finds gaps, writes research drafts, definitions, conjectures and attack plans | `research_questions`, `conjectures`, `definitions`, `attack_plans`, `manuscripts/D/` | A, B, C, E, F |
| **E** | Experiments: numeric searches and exhaustive certificates with reproducible programs and reports | `experiments` rows, `code/exp/`, `manuscripts/E/` | B, D, V |
| **F** | Proof construction: turns a problem into checkable steps, writes proof manuscripts and responds to V | `manuscripts/F/`, proof bodies, V response cycles | A, C, D, E, V |
| **G** | Paper writing: assembles the paper package, MAPPING, appendix, compile receipt | `out/package/main.tex`, `main.pdf`, `MAPPING.json`, `COMPILE-RECEIPT.json` | C, D, H |
| **H** | Paper review: reads only the paper, records findings tied to the reviewed sha and a verdict | `review_findings`, `out/report/<doc>-review.md` | A, E |
| **V** | Verification/signing: verifies proof manuscripts line by line and issues signatures; does not write proofs | `out/vsigns/`, verification ledger rows | — (no outgoing edge) |
| **L** | Lean formalisation: writes machine-checkable lemmas (only when Lean is enabled and only B may summon it) | `code/formal/`, formal experiments | C |

Structural consequences: **M cannot be summoned**; **C and V have no outgoing edges**, so a read-only conclusion cannot start work; **B is the only hub** (four incoming, five outgoing edges); **L exists only in Lean-on mode and only B may summon it**; **G seeks H**, not the other way round. Responsibility can move between instances of the same family, but never silently: a claim is adopted through `manuscripts.adopt_claim` or becomes an orphan with an obligation.

## One research run, from sentence to deliverable

1. **Frame.** You initialise a workspace (`init`) or let `start` do it, give a sentence-level task and a budget. `--dry-run` prints mode, model, budget, Lean switch, what would be summoned and written — zero bytes, zero calls.
2. **Conductor.** M receives the task, checks the workspace/opening facts (startup self-heal S1–S6 unless `--no-selfheal`), checks budget/wall clock, and decides the next dispatch or a question to you.
3. **Research loop.** In a typical run A fills the literature shelf, D defines the problem and proposes conjectures/definitions, E runs numerical/exhaustive experiments, F writes proofs, B registers statements only from signed proofs, V checks and signs, C analyses chains and coverage, and H reviews G's paper. Not every role runs in every project; a project may stay in a single-role or topic mode.
4. **Paper.** G writes `main.tex`, builds the MAPPING, renders the appendix from the ledger, compiles with `pdflatex`, and records a `COMPILE-RECEIPT.json` (`tex_sha256`, `pdf_sha256`, pages). H's findings are tied to the reviewed hash; G responds by revising and re-submitting.
5. **Close.** M calls `conductor.closing(goal_met=False)` to read the eight cells, then `conductor.closing(goal_met=True)` when it judges the work done. The gate combines the computed cells with delivery/retirement/program-stop readings; `can_close` is the authoritative "deliverable" answer and maps to exit `0`/`1`/`2`.
6. **Read and re-derive.** `status`, `stats gates`, `closing --no-index`, `verify`, `artifacts`, `evidence`, `tools` and the web UI read the same record. `out/report/STATUS-*.md` is a snapshot, not a second source of truth.

**Where the human is in the loop.** In the two exported runs the operator set the task and often the direction, answered questions, sometimes interjected, and called or approved closure after repair rounds; the system did not run unattended from sentence to paper. The machinery is built so your attention is spent on direction and acceptance, not on re-issuing each next step — but today it still needs that attention, and the honest record shows where it was needed.


## Why it exists

A single model answering a research question in one pass has three problems this project refuses
to paper over:

1. **No separation of authority.** The same model that retrieves a paper also decides whether it
   supports a claim, writes the manuscript, and declares the work done. Mistakes have no place to
   show up.
2. **No auditable evidence.** "Proved" in prose is indistinguishable from "plausible". A claim
   that is not tied to a checker's verbatim output, a quote from the source, or a reviewer's
   signed verdict cannot be re-derived later.
3. **No honest reading of "done".** Most agents stop when they run out of ideas and call it
   completion. Here "done" is a mechanical verdict: eight cells, computed from the ledger, with a
   separate "could not check" state so that "not checked" never reads as "passed".

The design answers are, in order: **disjoint role authority**, an **evidence and signature
chain**, and a **closing gate** whose cells are computed rather than asserted.


### How this differs from ad-hoc AI maths

The reference deck ([`agentflow_系统功能与核心优势_对比实证.pdf`](agentflow_系统功能与核心优势_对比实证.pdf)) motivates the project with three recurring failures in ad-hoc "vibe mathing": the same agent writes a proof, reviews it and declares it fixed; files, versions and review comments lose their identity; and the user ends up as the last validator, noticing the same problems over and over. The deck's appendix (A1–A7) reproduces concrete old-method workspaces where these failed — for example, review notes that only polish wording while old proofs still contain gap steps, and papers whose claims rest on undefined objects.

agentflow responds with mechanisms rather than slogans:

| Failure mode | What the system does instead |
|---|---|
| Author = reviewer | Roles are disjoint: F writes proofs, V signs them line by line; G writes the paper, H reads only the paper; author/signer/reviewer ledgers are separate. C gives deterministic chain/coverage readings. |
| Version and file chaos | Numbered landing points, append-only ledgers, body-sha-bound signatures, review findings tied to the reviewed paper sha, `MAPPING.json` and rendered appendices from the same rows. |
| User as last validator | Mechanical gates: evidence grades from five bits, named refusals, eight-cell closing gate with `na`/`unknown` kept distinct, and explicit delivery/retirement/program-stop conditions. The user's role shifts toward direction and acceptance. |
| "Done" declared by the model | `conductor.closing` computes the verdict; `can_close` is the authoritative deliverable answer; exit `2` (could not check) is never treated as success. |
| Research drifting into unexplored breadth without closure | M's dispatch/board/obligations plus S-4 and p411: pending is not a debt to clear, only duplicate labour may be abandoned, open directions and unfinished proofs must be advanced or honestly handed over. |

**The honest part.** This is not a controlled benchmark showing agentflow writes better papers than a strong single agent. The evidence here is two complete real-machine exports with full traces, a local judge suite that checks *refusals and invariants* (not the mathematical truth of every step beyond V/H), and the before/after case studies in the reference deck. Both real runs took many hours, needed operator guidance, and required repair rounds; the main theorems are V-signed text proofs, not Lean-checked theorems. The claim is narrower and defensible: **the process can keep authority, evidence and "done" honest, and it leaves a trail you can audit**.


## Key ideas

### The eight-cell closing gate

"Can this be delivered?" is not a judgement call. `closing.DEFAULT_CHECKS` defines eight cells;
each is computed from the ledger and reports one of five states — `pass`, `fail`, `unknown`,
`na`, `blocked_pending_fix` — and `na` is **not** a pass (it is not in the pass count, nor in
the denominator). `blocked_pending_fix` covers a cell with a checked, open defect-fix obligation
(it names the obligation and the next step; it is counted with `fail`, never with `unknown`).

| # | Cell | What it asks |
|---:|---|---|
| 1 | `contradictions` | no unresolved contradiction (disputed/refuted dependencies, disputed statements, unresolved reviews) |
| 2 | `load_bearing` | every load-bearing claim is backed, or has been honestly downgraded |
| 3 | `delivery` | the run's `final` names the user as recipient with delivery/read readings, and the delivery body lands at an existing landing point (`final`, a `documents` row, the paper package, or the optional report path) |
| 4 | `user_pending` | no question is still waiting on a human answer |
| 5 | `substance` | at least one substantive table is non-empty (tasks and usage do not count) |
| 6 | `acceptance` | every machine-checkable row of `out/package/ACCEPTANCE-TARGETS.json` holds |
| 7 | `artifact_ledger` | `ARTIFACTS.jsonl` agrees with what is on disk |
| 8 | `literature_pending` | the pending-literature table has no `pending` rows and was cleared |

The verdict is one function (`closing.closing_verdict`): `pass` means no `fail` and no `unknown`
cell, at least one `pass`, the conductor says done, retirement is complete, programs are stopped,
and there is no blocker. A `blocked_pending_fix` cell blocks delivery with exit code `1` (the
obligation is open); it is **not** an `unknown`. Exit code `0` = deliverable, `1` = blocked,
`2` = **could not check**. The `2` is the important one: it is not a soft `0`; and a run's final
gate only counts a `conductor.closing` call made in the current process/continuation — the
reading is in-memory and is cleared by `--resume`.

### Evidence and the signature chain

Strength is a grade, not a slogan. Each statement carries five bits; the grade is derived
mechanically and may not be self-reported:

```text
conjecture        no evidence
strong_conjecture numeric evidence bit verified (ordinary numerical experiment)
pre_theorem       proof bit AND V-reviewed bit (a text proof, not machine-checkable)
theorem           proof bit AND a machine-checkable credential (Lean formalization or an exhaustion certificate — same tier); derive_grade does NOT require the V-reviewed bit for theorem
```

The chain from a sentence in a manuscript back to an object on disk is:

```text
claim (documents.claims)
  → dependency rows (statements / experiments / literature, with page_range and quote)
  → evidence rows (proof_text, result + code_hash + exit_code)
  → quote verification (quote_verified / quote_span; three-state, not a boolean)
  → V signature (verifications/… + out/vsigns/<sha>.json; F/B need 3/3 consecutive passes, E's exhaustion path 1/1)
  → manuscript sign block (nine cells; its sha must equal the current body's sha)
  → closing gate (eight computed cells)
  → acceptance table (ACCEPTANCE-TARGETS.json, row by row)
```

Every link points at a real object. Break one, and the downstream "theorem" stops being true —
the framework has named refusals for exactly those breaks (`proof_without_v_sign`,
`quote_not_found`, `sign_count_short`). An E exhaustion report does not self-certify a V
signature: the write side records `signer_required="V"` and `review_state="pending_review"`, the
real backing is read from V's verification ledger, and an unsigned report opens a `v-review@`
obligation whose live debt is a closing-gate blocker.

Experiments are the numeric end of the same chain. Role E runs them through one entry point with
three computational methods (`numeric`, `symbolic`, `exhaustive_search`; E has no `formal`
path); each run records its method, its result (`supports` / `refutes` / `inconclusive`), its code
path and hash, the checker's real output and its real exit code. A `formal` experiment row
(`method=formal`) is L's; it needs a Lean source file and may claim `proof` only when the checker
says so. A refutation is a first-class result, not a failure.

### The ledger and write authority

Every table is a JSON snapshot `{"schema_version": 2, "rows": [...]}`; every write also appends
to `data/events.jsonl`. Writes are transactional and take a per-table file lock, so concurrent
roles cannot interleave a partial row. `Store.rebuild()` replays the event log into the
snapshots, which is why a damaged snapshot is recoverable and an audit can be re-run.

Every step is also an event in `sessions/<sid>.jsonl`. Two things follow: a run can be
**continued** from its checkpoint — or rebuilt from the transcript when a killed run wrote no
checkpoint — and a finished run can be **inspected** after the fact (which role did what, with
which arguments, and what came back). A human can interject mid-run; interjections are delivered
at the next step boundary and recorded as events, so "was it received" is a readable fact.

Authority is enforced in three places, not one:

- **Generic write path.** `store.direct_write_refusal` refuses ordinary `table.create/update`
  on `statements`, `dependencies`, `conjectures`, `documents` and `lit_candidates`; their legal
  writers are code paths (B's registration, E/F/B's conjecture ledger, G/H's manuscripts, A's
  candidate desk).
- **Tool surface.** Read-only roles (C, H, V) structurally receive no write tools; the few
  ledger-writing proxies they do have are registered one by one with a written reason
  (`tools/base.py`'s `READONLY_CALL_EXCEPTIONS`).
- **Declaration.** The action table, its edges and its write sets are all derived from one
  per-role declaration (next section).

### A declarative role surface

A role is declared once in `src/agentflow/specs/<role>.py`: its actions, its edges (who may
summon it, whom it may summon), its write sets, and its notes. From that single declaration the
framework derives the capability table, the allowed-edge matrix, the write sets, and the
non-summonable set — so "who may do what" has exactly one definition. `capabilities.py` holds
the authoritative tables; `assert_capabilities()` cross-checks the two layers with eight
assertions.

Structural facts that follow, and that the judges pin:

- **M cannot be summoned.**
- **C and V have no outgoing edges** — a read-only conclusion cannot issue requests.
- **B is the only hub** (four inbound, five outbound edges).
- **L exists only when Lean is enabled**, and only B may summon it.
- **Responsibility moves, but never silently.** A manuscript's write claim held by a finished
  instance is handed to a live instance of the same family; only when none exists is it marked
  orphaned and an obligation opened. A live instance adopts a manuscript through
  `manuscripts.adopt_claim` (B/E/F, same family only, no live holder), and only when its task
  really needs to continue or ingest that manuscript.

## Architecture

Eight layers, each with a real implementation and its own judges: **data** (`schema.py`,
`store.py`, `data/`) · **declaration** (`specs/*.py`, `capabilities.py`, `agentspec.py`) ·
**tools** (`tools/*.py`, `tools/base.py`) · **roles** (`agent_a` … `agent_v`) · **loop**
(`agent_loop.py`, `llmseam.py`, `modelgw.py`) · **orchestration** (`conductor.py`, `host.py`,
`cli.py`, `runflow.py`) · **quality** (`closing.py`, `verify.py`, `wellformed/`, `scripts/`) ·
**user-facing** (`cli.py`, `src/agentflow/webui/`, `ui/`).

The main trunk, in one picture:

```mermaid
flowchart LR
  U["User: one sentence task"] --> CLI["cli.py start"]
  CLI --> ST["Store(root)<br/>16 tables + events.jsonl"]
  CLI --> HOST["host.wired_llm_conductor"]
  HOST --> M["Conductor M (AgentLoop.run)"]
  M -->|conductor.summon / summon_many| T["tasks rows + roster"]
  T --> SUB["sub-role AgentLoop.run"]
  SUB -->|deterministic handlers| ST
  SUB --> OUT["manuscripts/ · work/ · out/ · verifications/"]
  M -->|before final: must ask once| GATE["closing gate<br/>8 cells → verdict"]
  GATE --> M
  M --> END["agent_run_end + runs/*.json + exit code"]
```

The full, implementation-linked architecture — every layer, all eleven role cards, all
sixteen tables, the run lifecycle, the gate's five cell states, and the evidence/signature
chain — is in **[`agentflow/docs/SYSTEM-INTRO.md`](agentflow/docs/SYSTEM-INTRO.md)**. It is a
map, not a spec: code and judges outrank it.

**Authority order** (highest first): code and judges → `agentflow/docs/INDEX.md` → the specs it
lists → design rationale → history.

## Requirements

| Requirement | Detail |
|---|---|
| **Python** | **3.11 or newer** (`requires-python = ">=3.11"`; the code uses `X \| None` annotations and dataclass features) |
| **OS** | Windows 10/11 is the reference platform (this repository was developed and measured there). The core is standard-library Python and is expected to work on Linux/macOS, but only Windows is exercised by the shipped gates |
| **Runtime packages** | exactly two: `filelock>=3.12` and `PyYAML>=6.0` (see [`requirements.txt`](requirements.txt)) |
| **Model provider** | required only for live model calls. Offline paths (`init`, `doctor`, `status`, `verify`, `--dry-run`, fixture retrieval) need none. With no key configured, a model run exits `2` and says so |
| **Node.js** | **only to rebuild the frontend** (`pnpm -C agentflow/ui build`). Not needed to run `python -m agentflow web`: the built artifacts are committed |
| **Lean 4** | **optional**, for formal verification only. Default off; when absent, formal conclusions are `unknown` and no row may claim `proof` |
| **Disk / network** | no database server and no web framework; the ledger is JSON plus an append-only event log |

`requirements.txt` is a mirror of `pyproject.toml`'s runtime dependencies; `requirements-dev.txt`
adds the test runner. See [Installation](#installation) and [Repository facts](#repository-facts读数判据在守)
for the commands that re-derive these numbers.

## Installation

Two supported ways. Both are run from the **repository root** (`D:\Incubator`).

### A. Editable install (recommended)

```powershell
python -m pip install -U pip setuptools wheel
python -m pip install -r requirements.txt
python -m pip install -e agentflow
```

`pip install -e agentflow` also installs `filelock` and `PyYAML` from
`agentflow/pyproject.toml`, so the `-r requirements.txt` line is a convenience for tooling that
expects it, not a second source of truth. It registers the console script `agentflow`, which is
the same entry as `python -m agentflow`.

Verify:

```powershell
agentflow --version        # agentflow 1.0.0
agentflow --help           # four verb groups + the legacy note
```

### B. Source tree, no install

```powershell
$env:PYTHONPATH = "agentflow/src"
python -m agentflow --version
```

This is the same code path; only the console-script shim is missing. Use it in CI or when you
cannot install into the environment.

### Optional extras and the dev gate

```powershell
python -m pip install -r requirements-dev.txt     # pytest for the local dev gate
python -m pip install -e "agentflow[pdf]"         # PDF text extraction (role A/B paths)
python -m pip install -e "agentflow[ocr]"         # scanned PDFs; pulls torch (heavy)
python -m pip install -e "agentflow[browser]"     # Playwright, only for browser end-to-end tests
```

The frontend build is independent of pip: `pnpm -C agentflow/ui install && pnpm -C agentflow/ui build`.

## Quick start

The offline commands below were re-verified on this checkout on 2026-12-24 (the real non-dry-run
`start` in step 3 needs a model budget and was not re-run here; its `--dry-run` form was). Exit codes
and key output are listed with each step. A **workspace is any directory** — use a scratch one, not
the repository. `--root` is the global switch that names it and must come **before** the
subcommand; omitted, it is the current directory.

### 1. Initialize a workspace

```powershell
python -m agentflow --root D:\scratch\ws init
```

`[init] 已初始化: D:\scratch\ws\data` · exit `0`. Creates the workspace skeleton: `data/` with one
empty JSON snapshot per table (16), `events.jsonl`, `counters.json` and lock metadata, plus the
workspace marker and a generated-by-init README — 23 files/entries (25 paths recursively, including
the two parent directories) on 2026-12-24; nothing else is required to start.

### 2. Preview what a run would do

```powershell
python -m agentflow --root D:\scratch\ws start --task "研究一个有限群的问题" --dry-run
```

exit `0`. Prints the plan (mode, model, budget, Lean switch, what would be summoned and written)
and **creates no directory, writes no byte, calls no model** — re-verified on a scratch workspace:
the workspace snapshot before and after was byte-identical. Without `--mode`, `start` uses `auto`
(no `--project` → the task goes to M in the current workspace, i.e. the research conductor path);
`--mode project` would plan a project workspace path without creating it.

### 3. Start the run for real

Drop `--dry-run` from the same command; it initializes the workspace on the way if needed and
spends against `--budget-usd`:

```powershell
python -m agentflow --root D:\scratch\ws start --task "研究一个有限群的问题" --budget-usd 5
```

This needs a configured model provider. It is the unified entry point; see
[Going deeper](#going-deeper) for its four questions (what / where / how much / Lean).

### 4. Start a research run

The one-role-loop spelling of the same research path. Run it **from inside the workspace**
(`cd D:\scratch\ws`); a bare run uses the current directory as its root:

```powershell
python -m agentflow run-agent M `
  --task "研究这个问题：<your research question>。交付研究手稿与说明。" `
  --budget-usd 5 `
  --provider crossref,doaj,europepmc,openalex
```

That is the same execution body as `start` (the four older entry names are aliases of it, with
their flags and defaults unchanged). It needs a model key; with none configured it exits `2` and
prints a plain "no model is wired" message — not a traceback, and not `0`. Exit codes are part of
the contract: `0` final, `1` abnormal, `2` never started or usage error, `3` waiting for a user,
`4` stopped normally mid-way, `5` stopped normally without a final.

### 5. Read the record

```powershell
python -m agentflow --root D:\scratch\ws status     # table row counts          → exit 0
python -m agentflow --root D:\scratch\ws verify     # invariant audit           → exit 0, "错误 0 / 警告 0"
python -m agentflow --root D:\scratch\ws closing --no-index   # closing gate   → exit 2 on an empty workspace
```

`closing` exits `2` on an empty workspace on purpose: eight cells have nothing to judge, so the
reading is "could not check", not "passed". A populated workspace returns `0` (deliverable),
`1` (blocked) or `2` (not checked). `--no-index` keeps the check read-only.

### 6. Open the web UI

```powershell
python -m agentflow --root D:\scratch\ws serve web                 # read-only; prints a URL, Ctrl-C to stop
python -m agentflow --root D:\scratch\ws serve web --allow-writes  # enables the POST write surface
python -m agentflow --root D:\scratch\ws serve web --port 8765 --json  # JSON line: {"url": ..., "root": ...}
```

The older spellings `agentflow --root <ws> web ...` and `agentflow --root <ws> start --watch` are still
accepted and mean the same thing. For the exported demos, run from the repository root:

```powershell
python -m agentflow --root ./demo/triangle serve web --port 0
python -m agentflow --root ./demo/my-research-6 serve web --port 0
```

`--port 0` picks a free port and prints the URL. Omitting `--port` makes the tool try ports from 8700
and print the chosen URL; it does **not** open a browser by itself — add `--open` for that. Read-only
is the default; write routes return `403` without
`--allow-writes`. `--root` must point at the case directory (not `demo/` itself). See
[`demo/README.md`](demo/README.md) for both cases and the walkthrough.

Verified: with `--port 8765 --json` the server printed
`{"url": "http://127.0.0.1:8765/", "root": …}` and `GET /` returned HTTP `200`. Read-only is the
default; write endpoints return `403` unless `--allow-writes` is given. Without an explicit
`--root`, this mode serves the nearest initialized workspace it finds from the current directory;
passing `--root` pins it.

### Configure a model provider

Live runs call a model; offline commands (`init`, `doctor`, `status`, `verify`, `closing --no-index`, `--dry-run`, and `--provider fixture`) do not. The gateway reads its key and endpoint from environment variables (or from the ignored local `settings.json`):

```powershell
$env:AGENTFLOW_MODEL_API_KEY = "<your key>"
$env:AGENTFLOW_MODEL_BASE_URL = "https://api.deepseek.com/v1"   # optional; this is the default
$env:AGENTFLOW_MODEL_NAME = "deepseek-flash"                    # optional; default model
python -m agentflow doctor      # reports whether a key/model is wired; exit 0/1/2
```

`--model` overrides only the model name for a run; key and base URL come from the environment. `doctor` exits `1` when the machine has a real gap (for example Lean off) and `2` when it could not check — both are distinct from "everything present". For the full CLI surface, see [`agentflow/docs/USER-GUIDE-CLI.md`](agentflow/docs/USER-GUIDE-CLI.md).

## Going deeper

- **CLI manual** — [`agentflow/docs/USER-GUIDE-CLI.md`](agentflow/docs/USER-GUIDE-CLI.md):
  install, `init`, the four `start` modes, `--dry-run` / `--json`, progress (`status`,
  `stats gates`, `closing`), interjection / answering / stopping, resuming, common errors and the
  tri-state readings. Every command in it was actually run.
- **Web manual** — [`agentflow/docs/USER-GUIDE-WEB.md`](agentflow/docs/USER-GUIDE-WEB.md):
  read-only vs `--allow-writes`, ports and the `--root` trap, the nine pages and what each shows,
  the POST endpoints and CSRF, and the 403/400/409/404 `kind` values with fixes.
- **`start` in one place** — what to do / where / how much / Lean on or off, including
  `--mode auto|research|role|topic|project|cold|warm`, `--lean on|off|auto`,
  `--allow-foreign-entries`, and the `--json` plan keys. Start at
  [`agentflow/docs/USER-GUIDE-CLI.md`](agentflow/docs/USER-GUIDE-CLI.md) §2.
- **Budget, stop and resume** — `--budget-usd` caps a run and charges every model call to the
  usage ledger; `stop` is graceful, `stop --force` kills the registered process tree,
  `stop --status` reports the switch and live processes, and `--resume` continues a run from its
  checkpoint (or from the session transcript when no checkpoint was written). See
  [`agentflow/docs/USER-GUIDE-CLI.md`](agentflow/docs/USER-GUIDE-CLI.md) §4–§5.
- **Lean matrix** — [`agentflow/docs/LEAN-MODES.md`](agentflow/docs/LEAN-MODES.md): what each
  role may do in each Lean mode, what is refused, and the evidence ceiling without a checker.
- **The authoritative table of command names** — `python -m agentflow --help` (four verb groups)
  and `python -m agentflow --help-legacy` (the full old-name mapping).

### Workspace layout

A workspace is a plain directory; paths inside it are relative to its root and the framework
does not write outside it.

```text
<ws>/
  data/          ledger snapshots (one JSON per table) + events.jsonl
  source/        inputs (papers, drafts) — read only
  reference/     user-supplied references and the seed drop zone (not the shelf)
  code/          experiment scripts and Lean sources produced by the roles
  library/       the registered shelf — flat files, only what `literature` rows point at
  manuscripts/   manuscript bodies, one directory per role: <role>/<kind>-<no>.md
  work/          drafts, one directory per role: <role>/<kind>-<no>.md
                 plus handoffs.jsonl — the handoff ledger (not a manuscript)
  verifications/ V's ledgers (in-register and pending)
  out/           package/, report/, exp-logs/, vsigns/, roster/, sysguard/
  runs/          per-run params/results, checkpoints, stop switch
  sessions/      one append-only event log per session
  notes/         per-role notes (not handed off)
```

`source/` is **input** (never modified), `out/` is **output**, `data/` is the **record**,
`sessions/` is the **trace**, and `runs/` is the **control plane** (pid registrations, the stop
switch, stop history). `python -m agentflow --root <ws> status` is the cheapest way to see it.

Layouts written before 2026-11-22 are **no longer read**: `reports/`, `documents/`, and
`manuscripts/handoffs.jsonl` report "old layout (unsupported)" instead of being silently accepted.
`out/experiments/` is a current landing point; `out/paper/` is the old acceptance landing (now
`out/package/ACCEPTANCE-TARGETS.json`); `library/<6-digit-id>/<name>` is current, while the old
`library/<4-digit-id>/<name>` and flat names are read as legacy. Read pre-2026-11-22 workspaces with
the code of their era — the current code refuses the removed layouts and does not migrate them.

### Troubleshooting

- **`lean_disabled` on a machine that has Lean** — the setting and the CLI flag are separate;
  set `toolchain.lean_enabled` in settings or `AGENTFLOW_LEAN_ENABLED=1`.
- **A run exits at once** — check `stop --status`; a leftover stop switch makes every new run
  finish at step zero (`stop --clear` removes it).
- **`--resume` cannot find a checkpoint** — it falls back to the session transcript; if that is
  empty too, the run never produced a step.
- **`verify` exits non-zero** — the message names the table and the row; most findings are
  dangling references or a claim whose evidence is stronger than its backing.
- **A role cannot call a tool it "should" have** — the call-time authority check is
  authoritative; `tools --role <R>` prints the surface that role actually receives.
- More: [`agentflow/docs/USER-GUIDE-CLI.md`](agentflow/docs/USER-GUIDE-CLI.md) §6 (common
  errors and the tri-state readings).

### CLI at a glance

The parser exposes **30 subcommands**; `build_parser()` is the source of truth. The top-level
help prints four verb groups (`incubate` / `inspect` / `run` / `serve`) plus a short "old names
still work" note, and `agentflow --help-legacy` prints the full 30-row mapping.

```text
incubate   init start stop status answer inbox submit interject
inspect    status-report stats evidence artifacts analyze tools cache budget doctor verify
run        topic pipeline run-a run-b run-agent repair rebuild project closing reconcile-orphans
serve      web demo
```

The group names are not subcommands: `agentflow inspect stats` is folded back to
`agentflow stats` before parsing, so every old name keeps its flags, defaults, output and exit
code. `rebuild`, `demo` and `repair` without one of its named repair flags are **controlled
retirements**: still parseable, but they exit `2` with a replacement pointer — not silence, and
not `0`. The live repair entry points (`--backfill-grades`, `--fix-pending-carrier`,
`--fix-tier-not-applicable`, `--selfheal`, …) are dry-run by default. The library implementations
that remain (`Store.rebuild()`) are untouched; the offline demo was removed outright on
2026-11-22.

## Repository layout

```text
Incubator/                        # git root — this repository
├── README.md                     # this file (the authoritative user-facing README)
├── AGENTS.md                     # how coding agents work here (R1–R10)
├── requirements.txt              # runtime deps, mirrored from pyproject
├── requirements-dev.txt          # dev-only deps (pytest); local dev gate
├── agentflow/                    # the product root (pyproject.toml lives here)
│   ├── src/agentflow/            # the package
│   │   ├── schema.py store.py    # data layer: table contracts, transactions, events, locks
│   │   ├── specs/                # one declaration per role (actions / edges / write sets)
│   │   ├── tools/                # the model-visible tool surface
│   │   ├── tools/*_tools.py      # **19** 个 `*_tools.py`（工具层按角色装配，见 `python -m agentflow tools`）
│   │   ├── agent_a … agent_v/, agent_l/ # per-role deterministic implementations
│   │   ├── agent_loop.py         # the ReAct loop; llmseam / modelgw / modelclient
│   │   ├── conductor.py host.py  # orchestration, roster, dispatch
│   │   ├── closing.py verify.py  # the closing gate and the invariant audit
│   │   ├── wellformed/           # malformed-artifact judges (16 kinds)
│   │   ├── web/                  # committed `static/` frontend build + web generators
│   │   ├── webui/                # web server, readers, writes, SSE
│   │   └── .noai-paths           # FC-27 protected zones (see agentflow/AGENTS.md)
│   ├── docs/                     # concise code-grounded docs — mapped by docs/INDEX.md
│   ├── scripts/                  # long-lived gates: noai_gate, lint_rules, release_check…
│   ├── tools/                    # release orchestration and one-off probes
│   ├── tests/                    # LOCAL DEV GATE — not shipped with the repository
│   ├── seed/                     # literature seed package (files only; never writes the ledger)
│   ├── ui/                       # Preact + Vite frontend project (Node/pnpm, build-time only)
│   └── data/                     # empty default-workspace ledger (committed)
├── docs/                         # demo/evidence docs: DEMO.md, TRIANGLE-CLOSE-NOTES.md, triangle-audit/
├── demo/                         # my-research-6/, triangle/, PAPER-WALKTHROUGH.pptx, README.md
├── agentflow_系统功能与核心优势_对比实证.pdf  # reference deck: capabilities, real-run evidence, old-method case studies
├── draft/                        # owner rulings and work orders — LOCAL, not committed
├── projects/                     # real-machine run data — LOCAL, not committed
├── test/ · temp/ · _env/         # local test inputs, scratch probes, optional Lean toolchain
└── .gitattributes .gitignore
```

`draft/`, `projects/`, `test/`, `temp/` and `_env/` are git-ignored: a fresh clone will not have
them. If you cite them, say "local, not committed". `agentflow/tests/` is likewise a **local dev
gate**: it is not part of the delivery surface (owner ruling 2026-11-21), so a clean clone has no
`tests/` and a clean clone cannot reproduce the judge claims — the shipped gates (closing,
`verify`, lint, FC-27 gate) still run.

## Documentation

`agentflow/docs/INDEX.md` is the authoritative map of the documentation collection. As of 2026-12-24 the docs under `agentflow/docs/` are **concise, hand-written summaries grounded in the current source code** — not generated dumps, not a second specification. Code and the local judge suite outrank every document; when a reading in a doc disagrees with the code, recompute it.

| Start here | What it gives you |
|---|---|
| [`agentflow/docs/WHY-AGENTFLOW.md`](agentflow/docs/WHY-AGENTFLOW.md) | Chinese overview: three failure modes, four concrete outcomes (mechanism / on-disk evidence / limits), goals vs implemented, where the human steps in, costs and a 10-minute route |
| [`agentflow/docs/DEMO-READING.md`](agentflow/docs/DEMO-READING.md) | Chinese reading guide to both exported demos: what each proved, the evidence-chain example, how to open the web UI read-only, how to recompute closing, and how to read the older `my-research-6` export as an archived old-workspace demo (not a current acceptance case) |
| [`agentflow/docs/CHAINS.md`](agentflow/docs/CHAINS.md) | Scenario-based chains (retrieval, conjecture→theorem, paper→review, fault→repair, optimisation, stop/resume/inherit): what happens, who acts, which rows/gates |
| [`agentflow/docs/LATEST-DESIGN-2026-12.md`](agentflow/docs/LATEST-DESIGN-2026-12.md) | What changed in the system from 2026-12-19 to 2026-12-24 (p410/S-4, p411, D-1/D-4, F5/F7/F8, definition provenance, MAPPING/Lean mode, block/pending-sign protections, self-heal/optimization/inheritance, paper write gates, proof_no retirement) — each with its user-visible effect and source location |
| [`agentflow/docs/SYSTEM-INTRO.md`](agentflow/docs/SYSTEM-INTRO.md) | Current overview: eight layers, all eleven roles, 16 tables and file contracts, one run's lifecycle, the eight-cell gate, evidence/signature chain, boundaries |
| [`agentflow/docs/SYSTEM-CAPABILITIES.md`](agentflow/docs/SYSTEM-CAPABILITIES.md) | System mechanism map (Chinese, code-grounded): 13 mechanism domains — runtime, roster/dispatch, communication/handoff, ledger/events/numbering, prompts/cache/model/cost, tools, evidence/signatures, paper/MAPPING, experiments/Lean, self-heal/optimisation/inheritance, stop/void/retire, monitoring, CLI/Web/guards — each with source modules and links to deep reads |
| [`agentflow/docs/ARCHITECTURE.md`](agentflow/docs/ARCHITECTURE.md) · [`ROSTER-AND-DISPATCH.md`](agentflow/docs/ROSTER-AND-DISPATCH.md) · [`COMMUNICATION-AND-HANDOFF.md`](agentflow/docs/COMMUNICATION-AND-HANDOFF.md) · [`CLOCKS-AND-TIMERS.md`](agentflow/docs/CLOCKS-AND-TIMERS.md) · [`MONITORING.md`](agentflow/docs/MONITORING.md) | Deep mechanism docs: agent loop/host/process model; roster files, dispatch/preflight/policy/waves and D-1/D-4/p411; inbox/mailbox/tasks/obligations/handoffs; clock tools and wakeups; patrol/monitor turns/health |
| [`agentflow/docs/LEDGER-MECHANICS.md`](agentflow/docs/LEDGER-MECHANICS.md) · [`MANUSCRIPT-NUMBERING.md`](agentflow/docs/MANUSCRIPT-NUMBERING.md) · [`VOID-AND-RETIRE.md`](agentflow/docs/VOID-AND-RETIRE.md) | Deep mechanism docs: Store/Tx/locks/atomic writes/events/rebuild; manuscript and program numbering; void/abandon/refute/retire/stop semantics |
| [`agentflow/docs/ROLE-SPECS.md`](agentflow/docs/ROLE-SPECS.md) | Normative role surface: duties, actions, edges, write sets, key invariants; the per-role pages `ROLE-*.md` and `CHAIN-*.md` expand it |
| [`agentflow/docs/USER-GUIDE-CLI.md`](agentflow/docs/USER-GUIDE-CLI.md) · [`USER-GUIDE-WEB.md`](agentflow/docs/USER-GUIDE-WEB.md) | How to install, start, monitor, answer, stop, resume and read the record; the local web UI, its pages, endpoints and status codes |
| [`agentflow/docs/DESIGN-BASELINE.md`](agentflow/docs/DESIGN-BASELINE.md) · [`DEVELOPMENT-SPEC.md`](agentflow/docs/DEVELOPMENT-SPEC.md) | Current design invariants and the rules for changing the code; the six hard disciplines, Definition of Done, forbidden patterns, FC-27 protected zones |
| [`agentflow/docs/LIMITS-AND-NON-GOALS.md`](agentflow/docs/LIMITS-AND-NON-GOALS.md) · [`GLOSSARY.md`](agentflow/docs/GLOSSARY.md) | What the system does not do, known limits and non-goals; one-line definitions of its vocabulary |
| [`agentflow/docs/README.md`](agentflow/docs/README.md) · [`INDEX.md`](agentflow/docs/INDEX.md) | Reading order and authority map for the whole `agentflow/docs/` collection |

| Demo and evidence | What it is |
|---|---|
| [`demo/README.md`](demo/README.md) | Both exported workspaces at a glance (my-research-6, triangle), what each run did, and the web-UI commands (`serve web --port 0 --json`; add `--open` for a browser) |
| [`docs/DEMO.md`](docs/DEMO.md) | Full demo guide: per-case description, review history, disclosed repairs, evidence strength, re-derive commands |
| [`docs/TRIANGLE-CLOSE-NOTES.md`](docs/TRIANGLE-CLOSE-NOTES.md) · [`docs/triangle-audit/`](docs/triangle-audit/) | Triangle close notes, repair-round audit and final report |
| [`agentflow_系统功能与核心优势_对比实证.pdf`](agentflow_系统功能与核心优势_对比实证.pdf) | Reference deck: the four design advantages, evidence from the real runs, and the old-method workspaces that motivate them |
| `demo/PAPER-WALKTHROUGH.pptx` | Slide walkthrough of the work |

## Latest updates

- **2026-12-24 — documentation re-aligned with the code.** `agentflow/docs/` was rewritten as concise, hand-written, code-grounded documents (no script-generated docs; no claims resting on other docs or manuscripts). New: [`LATEST-DESIGN-2026-12.md`](agentflow/docs/LATEST-DESIGN-2026-12.md), a user-facing `demo/README.md`, and the repo-root `docs/` collection. Root README expanded with outcomes, fit, role authority, run lifecycle, model setup and honest limits, and now acts as a reading guide to the detailed docs. The final collection has **64 docs**: the role pages gained key tool logic and implementation, the old role-group chains were replaced by seven scenario chains, and nine deep mechanism docs were added (architecture, roster/dispatch, communication/handoff, clocks/timers, monitoring, manuscript numbering, void/retire, ledger mechanics, system capabilities). Final collect **16,502**; fresh full B2 (8 shards): **exit 0, 16,408 passed, 0 failed, 0 errors, 94 skipped** (see the triangle bullet below for the run details).
- **2026-12-23 — The triangle run's final close, and the latest design batch.** Session `triangle-repair13` (15:26 → 16:01, exit 0) re-rendered the appendix after the p411 note shortening (`mapping_paper_mismatch` cleared), recompiled the paper to 10 pages / 253,786 B / sha `40a010ac…`, refreshed `ACCEPTANCE.md` from live ledger readings, passed H round 8 (`成立`, 15:41:06) and closed with `can_close=true`, 7 pass + 1 `na` (`load_bearing`), `failed=[]`. Same day: **p411** M teaching (pending is not a debt; do not abandon real research; only duplicate labour may be dropped; compute is ample — spawn subagents), **p410/S-4** independent necessity judgement for `no_longer_needed` (`abandonnecessity.py`), **D-1/D-4** dispatch rules, **F5/F7/F8** closing-fidelity and evidence-supersession fixes, definition provenance (definitions must be active ledger concepts; G asks D when one is missing), MAPPING definition rows with `File=main.tex`, `lean_enabled` recorded so `MAPPING.md` no longer drifts with the reader's Lean mode, block/pending-sign/signed-proof protections, and the demo cleanup (`demo/` now holds `my-research-6/`, `triangle/`, `PAPER-WALKTHROUGH.pptx`, `README.md`).
- **2026-12-22 — self-heal S5/S6, optimization and inheritance hardening.** Continuation items for optimization are restored and bound to the right B task; a signed statement cannot be quietly abandoned without a legitimate basis; inheritance preserves source numbering with collision audits, re-reads current `proof_no` from manuscripts, and does not let an old fault poison an inherited signature; `review.verify_fixes` records the positive review axis even when status is unchanged; V signatures stop carrying `proof_no` (the ledger owns numbering); paper write-time gates check definition order, unused lemmas, repeated steps and ledger meta-talk.
- **2026-12-20/21 — definition coverage and paper gates.** G's definition-coverage check requires every definition to come from an active ledger concept, and asks D to produce a missing one (`definitioncoverage`, `papermapping`); inheritance gained a source-number-preserving mode; `conductor.ack` records stop-notice edges; monitoring turns admit `conductor.patrol`; `G→H` review loops and paper structure checks matured.
- **2026-12-17/18 — my-research-6 (old-workspace demo) closed and documented.** The 2026-12-17 run closed 7 pass + 1 `na` (`literature_pending`) with a 10-page V-signed paper; its export (`demo/my-research-6`) and the reference deck record the evidence and the disclosed operator repairs. Docs were aligned to the then-current system.
- **2026-12-14 — self-heal, responsibility chain, honest exhaustion signs.** Startup self-heal by default (S1–S4 at that time; S5–S6 were added on 2026-12-22) with a printed reading and `--no-selfheal` as the only off switch; write claims move to a live same-family instance or open an orphan obligation (`manuscripts.adopt_claim`); an E exhaustion report no longer writes `signed_by="V"` but `signer_required="V"` + `review_state="pending_review"` with V's real ledger as backing; the gate gains `blocked_pending_fix`; wake-ups are not automatically monitor turns; prompt version p377.
- **2026-11-22 — offline demo retired (DEMORETIRE).** The old fake/demo pipeline (`agentflow.demo`, its artifacts and fixtures) was removed; `agentflow demo` / `serve demo` still parses but exits `2` with a replacement pointer. Offline retrieval (`--provider fixture`) survives. This is unrelated to the two *real* exported workspaces now under `demo/`.
- **2026-11-21/22 — seed corpus, strict prompt alignment, docs cleanup.** Verified historical downloads became a seed package (`agentflow/seed/`); prompts were aligned to the tool surface and judges; the design rationale docs were archived and the docs index/authority map introduced.

## Project status and limitations

**Working, judge-backed, and not feature-frozen.** The research loop runs end to end on a real
machine, and the local suite is judge-style — it asserts what the framework refuses, not only
what it produces. The following are stated rather than hidden:

- **Real-machine acceptance is the triangle run (2026-12-23; current code reproduces `pass`).** It
  closed **7 pass + 1 `na`** (`load_bearing`), `can_close=true`, exit 0, 0 blockers (details in its
  section below). The table also includes `demo/my-research-6`, an **old-workspace demo** kept as a
  historical export — its closing reading at the time (2026-12-17) was **7 pass + 1 `na`**
  (`literature_pending` — not counted, not a pass), `can_close=true`, exit 0. It is **not** current
  acceptance evidence and its current-code re-run is **not a blocker** (see the note below):

  | run | closing gate | spend / wall clock | paper | ledger |
  |---|---|---|---|---|
  | `demo/my-research-6` (workspace `my-research-7`) | 7 pass + 1 na · can_close · exit 0 | $7.62 of $20 · 15 h 39 min total (initial run + 收口 + 完美化) | `out/package/main.pdf` · 10 pages · `MAPPING.json` 10 rows | 403 statements · 120 experiments · 378 relations · 94 dependencies |
| `demo/triangle` (workspace `projects/triangle`) — **triangle demo, final repair close (2026-12-23)** | 7 pass + 1 na · can_close · exit 0 | $17.90 task usd sum · ≈21 h 20 min total (initial run + five close rounds + repair rounds; operator-stopped runs included) | `out/package/main.pdf` · 10 pages · 253,786 B · `MAPPING.json` 12 rows | 74 statements (34 active / 40 abandoned) · 11 experiments (8 active / 3 voided) · 44 dependencies · 1235 tasks |

  The paper is *Short Directed Cycles in Orientations of Regular Graphs: the Threshold for
  p(G)=3*. The main theorem (`thm:main`, Theorem 3.5) is restored from the **corrected** statement
  `stmt:000402` (grade `pre_theorem`, proof written out in 15 steps). It has two V-signed proof
  paths: proof#1 `manuscripts/F/f-proof-000018.md` (proof sha `da9f0463…`, V 3/3 成立) and proof#2
  the B carrier `manuscripts/B/b-proof-000109.md` (proof sha `a7bddb8f…`, V 3/3 成立); MAPPING's
  `thm:main` row points to proof#2. The
  old statement `stmt:000368` was abandoned (`math_error`, `defect_ref` `v-000011`): its `(ii)` left
  `f(n,k)` undefined when `𝒢(n,k)=∅` — a definition-level gap, not a false theorem. The corrected
  statement adds the missing `𝒢(n,k)≠∅` hypothesis / `f=0 when empty` convention, and the theorem is
  proved in full.
  H's review loop ran **28 rounds** (findings: 21 fixed / 5 wontfix / 2 superseded; 0 open); the
  accepted version is pinned to the byte sha of `main.tex`
  (`f24375cc00be0b9ebed7858df0cffd17f4c33ee50c1bc977ff38519f141dda3e`). **Reading the older demo (not a
  blocker).** `my-research-6` is an **old-workspace demo** kept for the historical record and the
  walkthrough. Do not run today's `closing` on it as an acceptance test: today's gates are stricter
  (no internal `stmt:` ids in the body, appendix must match `MAPPING.json`, definitions must resolve),
  so the old export reports `fail (exit 1), 6/8 pass` (`acceptance_unmet`, `mapping_paper_mismatch`,
  `mapping_definition_uncovered`). That is a **generation difference of an old demo** — it is not a
  current blocker, not a system defect and not an acceptance failure; the acceptance evidence is the
  triangle export, which reproduces `pass (exit 0), 7/8 pass + 1 na` under today's code. **What the
  archived reading still says:** the gate is **7 pass + 1 na**, not 8/8 — `literature_pending` has no
  candidates to judge; the main theorem's proof is a **text proof** (`pre_theorem`, V 3/3) — a
  legitimate evidence grade, not a defect; Lean is optional and default-off, and this run enabled
  Lean 4.7 only to machine-check Lemma 3.2 (`stmt:000165`, formal experiment `exp:500000`); the
  exhaustive certificate `stmt:000166` is the same tier as Lean. The perfect closure is the endpoint of one initial run
  (00:01–08:58, H 26 accepted a conservative 8-page downgrade, `run-agent` exit 5) plus 收口/完美化
  sessions, not a single uninterrupted run; the spend/wall clock above covers all of them. Two
  bookkeeping repairs (one malformed timer row in `out/clock/state.json`, three stale notices acked
  after agents stopped) are disclosed in [`docs/DEMO.md`](docs/DEMO.md#data-repairs-disclosed).
  Two further residuals are stated, not hidden: `documents.000000` is `accepted` at round 28, while
  the later `out/report/000000-review.md` (round 29, 15:39) is `rejected` by the G10 format gate
  (8 historical findings lack a `line` field; pass 11 / fail 1 / na 3); and MAPPING's historical
  `thm:2kgtn` row carries an evidence-sha mismatch (its evidence sha `1e704d9e…` belongs to
  `b-proof-000038`; the clean chain is `statements 000204 #p4 → d8082496…`). `000402` also has no
  refreshed `proof_chain` report, and the old `000061` self-loop dependency remains.
- **Triangle demo (2026-12-23, final repair close) — `demo/triangle`, workspace `projects/triangle`.**
  Fresh (non-inherited) workspace; the 10-page paper *Global triangle orientations of connected
  bridgeless k-regular graphs: the threshold k=n/2* proves the threshold (upper bound
  `stmt:000064→000065→000066→000067`; lower bound `stmt:000068`; ordinary and strong variants). The
  authoritative close is session **`triangle-repair13`** (2026-12-23 16:00:50, exit 0), after
  `triangle-repair12`, the first repair close `triangle-repair11` and the earlier close rounds; H
  **round 8** judged `成立` (15:41:06) against `main.tex` sha `06bc77f2…`, `documents.000002` accepted;
  PDF 10 pages / **253,786 B** / sha `40a010ac47c5abe9da9900dca33069976936445bee515955b1303937f8ae288f`;
  `main.tex` 39,941 B sha `06bc77f2…`; MAPPING **12 rows**, rows + `path_order` in C 000009 paper order,
  **7 definition rows `file=main.tex`**, top-level `lean_enabled: true`; MAPPING.md 7856 B, appendix
  5,672 B (short EN note 588 chars). Closing: **7 pass + 1 na** (`load_bearing` has no `grade=theorem`
  body assertion), `can_close=true`, `m_says_done=true`, `machine_pass=false` (the `na` rule; `overrode`
  names it), `failed=[]`, `unknowns=[]`, `blocker_count=0`, mapping `state=pass/problems=[]`, H
  obligations closed, v-sign gate pass (`open_owed=0`, `sign_without_row=0`, `voided_after_sign=0`),
  `delivery_risk` ok/complete, retire clean, programs stopped, exit 0. Spend **$17.90** task usd sum;
  wall **≈21 h 20 min**; tasks 1235 (1233 done / 2 cancelled); ACCEPTANCE 8,480 B refreshed at 15:59:29
  (P3/P4/P6/P9/P11/欠账 from live ledger; old rejected snapshot replaced by H round 8 `成立`).
  **Repaired in the repair rounds:** MAPPING `def:oriented` → new V-signed active `stmt:000071`,
  `def:regular` → `stmt:000072` (old `000002`/`000053` stay abandoned and unmapped); `stmt:000001`
  reopened active with the pending sign on `F/f-proof-000006.md` bound to it; block items
  `t-000294`/`t-000349`/`t-000350` closed; new theorem `stmt:000073` (exp:000009 signed 成立) is
  `c000007`; canonical proofs for `stmt:000064..000068` are clean new F manuscripts (`F000009/14/13/12/16`)
  `proof_no=1`; H round-5 findings 000004/000005/000006 fixed. Framework root fixes: block-residue handoff
  closure, pending-sign/same-body registration, definition-provenance gate, D-1/D-4 dispatch, S-4
  independent `no_longer_needed` necessity judgement (`abandonnecessity.py`, three new refusal codes,
  prompt **p410**), F5/F7 closing-text fidelity, F8 experiment replacement chain; **F6 affects only old
  workspaces and was deliberately not repaired** per the user's decision. **Follow-up fixes:** (1) the
  concept/definition `File` column was blank in the appendix → definition rows now get the stating tex
  file (`main.tex`) from `mapping_cells`/`write_mapping`, legacy blanks fall back to `main.tex`, note
  updated; real-machine repair12 filled all 7 defs; H round 7 `成立`; (2) `MAPPING.md` drifted only by
  the reader's Lean mode → `MAPPING.json` records `lean_enabled`, `mapping_reading`/`sync_markdown` use the
  recorded mode (legacy payloads accept either placeholder), both env pass; a hand-edit still trips
  `md_drifted`; (3) **M prompt p411**: M must not recklessly abandon real research to shrink pending —
  pending 多不是坏读数; 不可轻举妄动；不得终止真研究; 能放弃/撤销的只有重复劳动; 算力充足，不要害怕多开子
  智能体; old “边角/旧证据/凑数项优先放弃” removed; new test `test_m_prompt_protects_real_research.py`;
  (4) repair13 maintenance: after the p411 short-English-note cap fix the appendix had to be re-rendered
  (`mapping_paper_mismatch` cleared, appendix 5,672 B), PDF recompiled to 253,786 B / `40a010ac…`, H
  round 8 `成立`, ACCEPTANCE stale rows refreshed from live ledger. **Historical test readings**: on
  2026-12-23 the suite collected 16,693 tests and the full B2 run `b2-20261223-143939` (HEAD `22a2c7b0`)
  was 16,676 passed / 17 skipped / 0 failed / 8 shards rc=0. After the 2026-12-24 documentation and
  test-tooling rewrite the suite collects **16,502 tests** (16,532 total, 30 deselected); two old
  reading-map line-count tests were retired and some local-fixture inheritance tests are collected but
  skipped on this machine. **Fresh full B2 after the rewrite** (run `b2-20261224-190947`, 8 shards,
  expected 16,502): **exit 0 全绿** — observed=expected=16,502; **16,408 passed, 0 failed, 0 errors,
  94 skipped**; 8/8 shards `rc=0/ran`; tree pre==post==post2, run on HEAD `b6880a78` + the docs/tests
  diff (only this README result text was added after the run). The 94 skips include tests that require
  the local, uncommitted `projects/` fixtures (`ode-cdc-p346`, `paper-rewrite-2|3`) absent on this
  machine, plus existing environment skips — **skipped is not a pass**. The two runs' demo workspaces
  are unchanged by the docs work. **Caveats that do not go away:** `machine_pass=false` is the `na` rule,
  not a pass; `statements_unsigned=2` (000065/000068, `unreadable` class, non-blocking) plus
  `unsigned_manuscripts=4`; `signed_unregistered` old snapshot no longer cited (current
  `sign_without_statement` reading); 4 synthetic pending-attack conjectures; F6 old-workspace residual;
  and **FC-27 human review remains required** — the 2026-12-23 repair round touched **8 protected
  files** (`agent_loop.py`, `closing.py`, `conductor.py`, `secretary_statement_meta.py`, `specs/b.py`,
  `specs/b_sign_policy.py`, `specs/m.py`, `tools/verify_tools.py`) needing **2 reviewers**; a green B2
  does not replace it. Full per-defect evidence, re-derive command and residuals:
  [`docs/DEMO.md`](docs/DEMO.md#triangle-demo-triangle-2026-12-23-final-repair-close),
  [`docs/triangle-audit/REPAIR-ROUND-20261223.md`](docs/triangle-audit/REPAIR-ROUND-20261223.md),
  [`docs/triangle-audit/FINAL-REPORT-REPAIR-ROUND.md`](docs/triangle-audit/FINAL-REPORT-REPAIR-ROUND.md) and
  [`docs/TRIANGLE-CLOSE-NOTES.md`](docs/TRIANGLE-CLOSE-NOTES.md). Demo layout: `demo/` now contains only
  `my-research-6/`, `triangle/`, `PAPER-WALKTHROUGH.pptx` and `README.md`; triangle docs/audit moved to `docs/`.
- **Lean is optional and off by default — off is a supported mode, not a defect.** Without a usable
  toolchain, formal experiments are refused in a controlled way (`lean_disabled` and `no_backend` are
  different fixes), and no row may claim formal `proof`; text proofs reach `pre_theorem` (a V
  line-by-line signature, a legitimate grade). An exhaustion certificate is the same tier as Lean, so
  Lean being off does not block that path either.
- **`tests/` is not shipped.** It is a local development gate. A fresh clone has no `tests/`;
  `import agentflow`, `agentflow --version` and product runs do not need it. Release-gate steps
  that need it record `unknown` with a reason — never `pass`.
- **The offline demo is retired.** `agentflow demo`, `agentflow.demo`, its artifacts and its
  fixtures were removed on 2026-11-22 (DEMORETIRE). The command name remains but exits `2` with a
  pointer. Offline retrieval still works via `--provider fixture`, with the candidate list at
  `<workspace>/fixtures/candidates.json` (the repository no longer ships one).
- **Two defaults that bite.** `--root` defaults to the **current working directory** (so a bare
  `agentflow status` in an empty directory creates and reads *that* directory, and `--help` prints
  the absolute default). `--projects-dir` is a separate axis whose default is the
  repository-level `projects/` directory, **not** `<root>/projects` — that only applies when you
  pass `--root`.
- **Retired commands are controlled retirements.** `rebuild`, `demo`, and `repair` without one
  of its named repair flags stay in the parser but exit `2` with a replacement pointer — not
  silence, and not `0`. Named repair paths (`--backfill-grades`, `--fix-pending-carrier`,
  `--fix-tier-not-applicable`, `--selfheal`, …) are live and dry-run by default.
- **`cache_tools` is not wired** into the conductor's tool surface (`cache.status` / `cache.warm`
  are CLI and web only); `agentflow/docs/KNOWN-UNWIRED.md` is the single register.
- **A number in prose is a reading, not a spec.** Re-derive it with the commands in
  [Repository facts](#repository-facts读数判据在守) before trusting it.

## Contributing

This repository is a research project with a strict change discipline; read the rules before
touching anything.

- **[`AGENTS.md`](AGENTS.md) — how a coding agent works here (R1–R10).** Evidence before repair;
  probes and one-off scripts go under `temp/`; one topic per commit; gates are the floor, not the
  goal. Rule R1 is the important one: for a real run, a full test suite, or any unexpected
  behaviour, gather **on-disk evidence first** (event stream, run params/results, task ledger,
  table snapshots with hashes), locate the incident, then fix. Do not start from a hypothesis.
- **[`agentflow/AGENTS.md`](agentflow/AGENTS.md) — FC-27 protected zones (its only subject).**
  Some paths are human-only because their failure is irreversible even when every test is green
  (permissions/audit, evaluation semantics, provenance keys, schema migration, release scripts,
  the verifier bridge). A change there must be **written by a human, or line-by-line reviewed by
  a human, and approved by 2 reviewers** (`scripts/noai_gate.py` enforces the gate and exits
  `1` on a hit; `0` clean, `2` could not check). The manifest is duplicated in `agentflow/.noai-paths`
  and the two copies must stay identical.
- **[`agentflow/DEVELOPMENT.md`](agentflow/DEVELOPMENT.md)** — the entry pointer: read
  `DEVELOPMENT-SPEC.md` §4 (six hard rules), §8 (forbidden patterns P1–P18) and §5 (Definition of
  Done) before changing code.
- **Local gates** (on a checkout that keeps `tests/`; run from `agentflow/`, which puts `src/` on the package path):
  `cd agentflow` → `python -m pytest -q`, `python scripts/lint_rules.py`,
  `python scripts/noai_gate.py --git --since <ref>`, `python tools/repo_survey.py --root .`.
  The repository-size guard may go down but never up (baseline 72 / 95 / 2).

Pull requests should say which judge pins the change, and whether it touched an FC-27 zone. If it
did, list the two reviewers. Do not commit with `git add -A`; stage only what the topic owns.

## License and citation

**License: Proprietary — all rights reserved.** The full terms are in the repository's
[`LICENSE`](LICENSE) file (owner's choice; no open-source license is granted). The package
metadata says `license = { text = "Proprietary" }` (`agentflow/pyproject.toml`), and the
`demo/` exports are covered by the same terms. Do not copy, modify, redistribute or use the
code without the copyright holder's written permission.

**Citation:** no `CITATION.cff` exists yet. If you need to cite this work, cite the repository
(`Incubator`, `https://github.com/yujake/Incubator`) and name the release/commit you used, and
say which `PROMPT_VERSION` the run used when reporting research output.

## Acknowledgements

This project builds on ideas from evidence-graded claim ledgers, append-only event sourcing,
three-state exit-code discipline, and the Lean theorem prover. It uses
[`filelock`](https://pypi.org/project/filelock/) and [`PyYAML`](https://pypi.org/project/PyYAML/)
at runtime; the optional extras credit PyMuPDF, pdfminer.six, PyPDF2, easyocr and Playwright. The
frontend is Preact + Vite. None of these projects endorse this one.

## Repository facts（读数，判据在守）

This section is the set of readings a machine checks. Every number here has a judge behind it;
change a number without changing the source and a test goes red. **Readings, not specifications.**

```text
agentflow/.noai-paths            禁改区清单（**71** 条 glob / **68** 条唯一路径，**7** 个分组；2026-11-21 tests/golden 四条随 tests 不入 git 一并摘除）
agentflow/src/agentflow/tools/   **19** 个 `*_tools.py`（18 个已装模块；Lean 关时 17 个，见 `python -m agentflow tools`）
```

- **16 tables** — `len(schema.TABLES)`; a seventeenth, `eval_results`, is retired (`schema.RETIRED_TABLES`, no writer).
- **11 roles** = ten specialists (A–H, V, L) + conductor M — `len(schema.ROLES)`, `schema.CONDUCTOR_ROLE`.
- **68 actions / 57 summonable** — `sum(len(v) for v in capabilities.CAPABILITIES.values())` and
  `sum(len(capabilities.actions_for(r)) for r in capabilities.ALLOWED_EDGES["M"])`.
- **8 closing-gate cells** — `len(closing.DEFAULT_CHECKS)`. The five cell states are `pass` /
  `fail` / `unknown` / `na` / `blocked_pending_fix`; `na` is not a pass, and
  `blocked_pending_fix` counts with `fail` (exit 1), not with `unknown`.
- **30 subcommands** — `len(next(a for a in build_parser()._actions if getattr(a, "choices", None)).choices)`.
- **129 / 126 tool items** — the full declared count with Lean on (129; 18 modules) and the
  union of the per-role faces with Lean off (126; 17 modules — `formal.*` and L are absent).
- **12 lint rules, `R001–R012`** — `scripts/lint_rules.py` (`R004`/`R006` are retired and
  registered in `RETIRED_RULES`). The three `--json` writers (`scripts/lint_rules.py`,
  `tools/release_all.py`, `tools/run_each_test_file.py`) all write with `newline=""`, so their
  output is pure LF on this platform: **CR=0**, platform-independent.
- **Repository-size guard 72 / 95 / 2** — files over 800 lines / source `def`s over 200 lines
  / duplicate docstring segments, from `python tools/repo_survey.py --root .`. Baseline is
  72 / 95 / 2: it may go down, never up.
- **Version 1.0.0 / `PROMPT_VERSION` p411** — `agentflow/pyproject.toml` and
  `agentflow.agent_prompts.PROMPT_VERSION`. Prompt digests and `PROMPT_VERSION` move together.

Recompute (from `agentflow/`, with `$env:PYTHONPATH = "src"` or after an editable install):

```powershell
python -c "import sys;sys.path.insert(0,'src');from agentflow import schema as s;print(len(s.ROLES),len(s.TABLES))"
python -c "import sys;sys.path.insert(0,'src');from agentflow import capabilities as c;print(sum(len(v) for v in c.CAPABILITIES.values()),sum(len(c.actions_for(r)) for r in c.ALLOWED_EDGES['M']))"
python -c "import sys;sys.path.insert(0,'src');from agentflow import closing as C;print(len(C.DEFAULT_CHECKS))"
python -c "import sys;sys.path.insert(0,'src');from agentflow import agent_prompts as A;print(A.PROMPT_VERSION)"
python -m agentflow --help
python tools/repo_survey.py --root .
python scripts/lint_rules.py
```

Run those three from `agentflow/` (they import the package from `src/`); from the repository root the
same commands are `python agentflow/tools/repo_survey.py --root agentflow` etc. — the short forms above
assume `cd agentflow`.
