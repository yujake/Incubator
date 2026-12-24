# demo — a real run, exported file by file

Two **real-machine runs** produced by the `agentflow` system (product source: [`agentflow/`](../agentflow/README-PRODUCT.md)).
Each case directory is a complete export of a real workspace:

- `my-research-6` — export of `projects/my-research-7` (the folder name `my-research-6` is kept for continuity with earlier links and commands).
- `triangle` — export of `projects/triangle`, the **triangle run of 2026-12-23** (replaces the 2026-12-20 O7 export; see below).

**Who reads it**: someone who wants to see what the system actually produces — and to open the same
web UI the operators used — before installing anything.

| dir | problem | paper | closing gate | spend / wall clock |
|---|---|---|---|---|
| [`my-research-6`](../demo/my-research-6/) | Short directed cycles in orientations of regular graphs: the threshold for `p(G)=3`; exact `g(n)` (main theorem proved from the corrected, V-signed statement `stmt:000402`) | `my-research-6/out/package/main.pdf` · 10 pages · `MAPPING.json` **10 rows** | **7 pass + 1 na** (`literature_pending`) · `can_close=true` · **exit 0** | **$7.62** of $20 · **15 h 39 min** total (initial run + 收口 + 完美化) |
| [`triangle`](../demo/triangle/) | **Global triangle orientations**, connected bridgeless k-regular graphs: the threshold `k=n/2` (both ordinary and strong variants); 10-page paper, 12-row MAPPING, 7 pass + 1 na (`load_bearing`), `can_close=true`, exit 0; 74 statements (34 active / 40 abandoned), 11 experiments (8 active / 3 voided); see the triangle section below |

The paper's main theorem is **Theorem 3.5 (`thm:main`)** backed by `stmt:000402` (a Theorem, not a
conjecture), grade `pre_theorem`, proof written out in 15 steps in the paper. It has two V-signed
proof paths: proof#1 `manuscripts/F/f-proof-000018.md` (proof sha `da9f0463…`, V 3/3 成立) and
proof#2 the B carrier `manuscripts/B/b-proof-000109.md` (proof sha `a7bddb8f…`, V 3/3 成立); the
MAPPING `thm:main` row points to proof#2. The old statement `stmt:000368` was explicitly abandoned (`math_error`,
`defect_ref = verifications/000368.jsonl#v-000011`): its `(ii)` left `f(n,k)` undefined when
`𝒢(n,k)=∅` — a definition-level gap, not a false theorem. The corrected statement adds the missing
`𝒢(n,k)≠∅` hypothesis / `f=0 when empty` convention.

The run closed the way the gate is meant to close: no cell failed, no `unknown`, `can_close=true`,
exit `0`, retirement clean, programs stopped, conductor says done. `literature_pending` is `na`
(there are no pending literature candidates; `na` is not counted in the gate's denominator and is
**not** a pass).

## Open the web UI for the demo

There is nothing special to install or launch: it is the normal command, with **the workspace root set
to the case directory inside `demo/`** (not to `demo/` itself). Run these from the **repository root**:

```bash
# choose a free port and print the URL as one JSON line
python -m agentflow --root ./demo/my-research-6 serve web --port 0 --json
# let the tool pick a port and open the browser
python -m agentflow --root ./demo/my-research-6 serve web --open
# the same command for triangle
python -m agentflow --root ./demo/triangle serve web --port 0 --json
```

The case opens on the same pages the operators used. The flag `--root` is what pins it; without it
the CLI reads the current directory.

## What is in the case

| path | what it is |
|---|---|
| `out/package/main.tex` · `main.pdf` | the paper (thm:main + 15-step proof; Appendices A/B) — 10 pages |
| `out/package/MAPPING.json` | paper theorem ↔ ledger statement ↔ proof manuscript ↔ body sha ↔ V verdict (10 rows: 5 theorem-like + 3 definitions + …) |
| `out/package/mapping-appendix.tex` · `proof-manuscripts.tex` | rendered appendix tables (only one renderer; do not edit by hand) |
| `out/package/COMPILE-RECEIPT.json` | `tex_sha256`, `pdf_sha256`, `pdf_fresh=true`, `pages=10`, `exit_codes=[0,0]` |
| `out/report/STATUS-20261217-1524.md` | latest status report (readings at 15:24) |
| `out/report/h-review-ledger.jsonl` | H's 28 review rounds (verdicts pinned to `main.tex` sha) |
| `out/vsigns/` · `verifications/` | V signatures and verification ledgers (incl. `000402`'s 3/3 成立) |
| `manuscripts/` | all proof manuscripts (F, B, E, G …) |
| `data/` | ledger snapshots (`statements` 403, `experiments` 120, `literature` 21, `relations` 378, `dependencies` 94, `documents` 1, `review_findings` 28 …) + `events.jsonl` |
| `sessions/` · `runs/` | step traces and per-run params/results |
| `out/clock/` | timer/program bookkeeping (see "Data repairs" below) |

## How the paper was reviewed

- H (reviewer) reviewed the paper against the byte sha of `out/package/main.tex`.
  `documents.000000` is `status=accepted`, `review_rounds=28`, `review_verdict=成立`,
  `reviewed_paper_sha256=f24375cc00be0b9ebed7858df0cffd17f4c33ee50c1bc977ff38519f141dda3e` (= current
  `main.tex`).
- H's round 27 did **not** accept the first corrected draft: it raised two *format* warnings
  (the even/odd statements were in `remark` environments while labels/prose/sections called them
  Theorem/Corollary). G fixed the environments, labels, prose and `documents` claims, recompiled; H's
  round 28 accepted the current version (sha `f24375cc…`).
- `data/review_findings.json`: 28 findings — 21 fixed, 5 wontfix (with reasons), 2 superseded; 0 open.
- The old round-26 accepted version was a conservative downgrade (main theorem printed as a
  conjecture; 8 pages, 9 mapping rows). After `stmt:000402` was registered (V 3/3 成立 on the
  corrected proof) the paper was rewritten to restore the theorem; that is the version now delivered.

## Where this workspace came from

`my-research-7` is a **fresh workspace inherited from `my-research-6`** (the earlier export): the
inheritance copied the cited literature, statements and manuscripts (402 statements, 120 experiments,
1 Lean file, 0 tasks, 0 documents at baseline) and left the old workspace's pathologies behind. The
run started 2026-12-17 00:01 and ended its first pass at 08:58 with the H-accepted **downgraded**
8-page paper and two closing blockers (`acceptance` blocked_pending_fix; `v_sign_obligations` 签而无行),
`run-agent` exit 5.

Then there was a 收口 / 完美化 phase (operator fixes + focused M/G/H sessions, ending 15:44):

1. `obligations.resubmit_cleared` now recognises an explicitly abandoned statement, so the fix items
   expired after abandonment are not re-opened as `closed_without_evidence` (acceptance passes).
2. B's carrier-swap guard refuses to point a proof path at a manuscript already recorded under another
   path when the proof-text sha differs (the old 000368/V-sign mismatch); a brand-new second-proof
   path is still allowed.
3. `secretary_merge` + `register_statement`: a *reformulated* statement judged "same" as an abandoned
   row is a new row (owner rule: 改述后的命题是另一条命题，旧行先 abandoned/refuted、另立一行). This
   registered `stmt:000402` (pre_theorem, V 3/3 成立) and cleared `v_sign_obligations`; closing read
   pass at 10:33.
4. G rewrote `main.tex` around `stmt:000402` (abstract, `thm:main`, 15-step proof, `rem:even`,
   `rem:odd`, claims, MAPPING/appendix, PDF); H reviewed (rounds 27–28) and accepted the current
   `sha f24375cc…`; closing re-read pass at 15:44.

## Data repairs (disclosed)

Two pieces of workspace bookkeeping were repaired by the operator **after all agents were stopped**,
so the gate could read the workspace; both are backed up under `temp/`:

- `out/clock/state.json`: one fired timer row `tm-000374` had `triggered_by="target_event,cap"`
  (two triggers concatenated; the enum accepts one) → set to `target_event` (it says `woke_reason=event`,
  `event_seq=5`). Backup: `temp/myres7_clock_state_before_repair.json`.
- `data/tasks.json`: three stale `notice` rows (`t-000309`, `t-000333`, `t-000336`) left `seen/queued`
  by the stopped 完美化 sessions → marked `done`/`acked`. Backup: `temp/myres7_tasks_before_ack.json`.

## Evidence strength (read this before quoting a paper)

- The main theorem's proof is a **text proof**, reviewed and V-signed 3/3 (`pre_theorem`), not a
  Lean-checked theorem. Lean 4.7 was used for **Lemma 3.2** (`stmt:000165`, formal experiment
  `exp:500000`, `theorem` grade) and the exhaustive certificate `stmt:000166` is the same tier; the
  main theorem itself is not machine-checked.
- `literature_pending` is `na`; the gate is **7 pass + 1 na**, not 8/8.
- The perfect closure is the endpoint of one initial run **plus** 收口 and 完美化 sessions, not a
  single uninterrupted run; $7.62 / 15h39m covers all of them. The original run alone was $5.56 / 8h57m
  and exited 5.
- The V-signed corrected manuscripts are proof#1 `manuscripts/F/f-proof-000018.md` (proof sha
  `da9f0463…`, V 3/3 成立) and proof#2 B carrier `manuscripts/B/b-proof-000109.md` (proof sha
  `a7bddb8f…`, V 3/3 成立); MAPPING points to proof#2.
- **Residual review/ledger facts (not hidden)**: `documents.000000` is `accepted` at round 28, but
  the later `out/report/000000-review.md` (round 29, 15:39) is `rejected` by the G10 format gate
  (8 historical findings have `line=null`; pass 11 / fail 1 / na 3). MAPPING's historical
  `thm:2kgtn` row has an evidence-sha mismatch (`1e704d9e…` belongs to `b-proof-000038`; the clean
  chain is `statements 000204 #p4 → d8082496…`). `000402` has no refreshed `proof_chain` report,
  and the old `000061` self-loop dependency remains.

## Re-derive the gate

```bash
# from the repository root (all relative paths)
python -m agentflow --root ./demo/my-research-6 closing \
  --project-dir . --sid 2026-12-17 --cap-usd 20 \
  --goal "成文交付" --goal-met --no-index
```

**Important (2026-12-24): this exported my-research-6 workspace no longer reproduces pass under the current
code.** Run read-only with the acceptance session:

```bash
python -m agentflow --root ./demo/my-research-6 closing --sid 2026-12-17 --acceptance-sid 2026-12-17 \
  --project-dir . --cap-usd 20 --goal "成文交付" --goal-met --no-index
```

Current result: `收工结论：fail（exit 1）`, `八格 6/8 pass`, blockers `acceptance_unmet` (internal `stmt:`
ids in the paper body), `mapping_paper_mismatch`, `mapping_definition_uncovered` (`stmt:000184`). The
2026-12-17 close reading was `pass（exit 0）`, `八格 7/8 pass` (with `literature_pending=na`), `retire=干净`,
`programs=已停`; later gates are stricter. The triangle export **does** reproduce pass with the current
code (`--sid triangle-repair13 --acceptance-sid triangle-repair13`). See `docs/README`-root demo guide and
the `my-research-6` caveat in the root README.
`m_says_done` comes from `--goal-met`; without it the gate reads `unknown`. The exported directory
carries `data/`, `sessions/`, `verifications/` and `out/`, so every number above is recomputable
from the directory itself.

## Triangle demo: triangle (2026-12-23, **final repair close**)

This is the **final real-machine export** of `projects/triangle`, copied file-by-file after the repair round.
The final closing session is **`triangle-repair13`** (15:26:33 → 16:01:41, exit 0), after `triangle-repair12`
(13:23:34 → 13:35:02), the first repair close `triangle-repair11` (11:28:27 → 11:33:52) and the earlier close
session `triangle-close5`; repair sessions `triangle-repair1` … `triangle-repair13` remain in `sessions/` as
history (several were operator-stopped while converging; they are not deleted or rewritten). The old
2026-12-20 O7 export remains in git history before this replacement.

| | |
|---|---|
| workspace / closing session | `projects/triangle`; close **`triangle-repair13`**; H review **round 8**; earlier `triangle-close5` + `triangle-repair1..12` |
| paper | `out/package/main.pdf` — 10 pages, **253,786 B**, sha `40a010ac47c5abe9da9900dca33069976936445bee515955b1303937f8ae288f`; `main.tex` 39,941 B, sha `06bc77f2cb1afb895168c63d2487341f0079572760b52a1cf0babe2a2817439e`; `COMPILE-RECEIPT.json` pages=10, pdflatex, pdf_bytes=253786 |
| ledger | statements **74** (active 34 / abandoned 40) · experiments 11 (active 8 / voided 3) · conjectures 17 · attack_plans 16 · dependencies 44 · documents 3 (2 research drafts + 1 accepted paper) · literature 4 · review_findings 7 (all fixed) · tasks 1235 (done 1233 / cancelled 2) · usage_ledger 5706 rows |
| MAPPING | `out/package/MAPPING.json` / `MAPPING.md` / `mapping-appendix.tex`: 12 rows, `path_order` 12, rows and `path_order` both in paper order (C report `analysis_reports` 000009): defs `stmt:000071` / `stmt:000072`; proofs `stmt:000064..000068` are `proof_no=1` on the clean new F proofs (`F000009`, `F000014`, `F000013`, `F000012`, `F000016`) |
| closing | **7 pass + 1 `na`** (`load_bearing`) · **`can_close=true`** · `failed=[]`, `unknowns=[]`, blocker_count=0 · `m_says_done=true` · `machine_pass=false` (only because of that `na`) · mapping pass/problems=[] · H obligations pass (3/3 closed) · v-sign gate pass (open_owed 0, sign_without_row 0, voided_after_sign 0) · `delivery_risk` state=ok/complete · retire clean · programs stopped · `review_acceptance.passed=true` · exit 0 |
| spend / wall clock | task `usd` sum **$17.90** across the workspace history (initial run + five close rounds + repair rounds); wall clock 2026-12-22 18:41 → 2026-12-23 16:02 (with operator-guided stops); final run budget $40 |

### What is in the case

| path | what it is |
|---|---|
| `out/package/main.tex` · `main.pdf` | the 10-page paper: threshold `k=n/2` for global triangle orientations (upper bound via `stmt:000064→000065→000066→000067`; lower bound via the three-family construction `stmt:000068`; ordinary and strong-connectivity variants) |
| `out/package/MAPPING.json` / `MAPPING.md` / `mapping-appendix.tex` | 12-row paper ↔ ledger ↔ proof-manuscript ↔ V-sign map (rows + `path_order` in C 000009 paper order) |
| `out/package/ACCEPTANCE.md` / `ACCEPTANCE-TARGETS.json` | acceptance table refreshed to the final receipt (`pdf_bytes=253786`, pdf sha `40a010ac…`, tex sha `06bc77f2…`, pages=10); 8,480 B at 15:59:29 — P3/P4/P6/P9/P11/欠账 refreshed from live ledger (H round 8 成立, conjectures 17, attack_plans 16, statements_unsigned 2 unreadable, unsigned_manuscripts 4) |
| `out/package/COMPILE-RECEIPT.json` | `tex_sha256=06bc77f2…`, `pdf_sha256=40a010ac…`, pages=10, pdf_bytes=253786, pdflatex |
| `out/package/source-quotes.md` · `LIT.md` · `ai-disclosure.tex` | quotation/literature/disclosure appendix inputs |
| `out/report/000002-review.md` · `h-review-ledger.jsonl` | H's review report and ledger (round 8 at 15:41:06: `成立`; all 7 findings fixed, 0 open; earlier round 7 13:30:13, round 6 11:12:25 also `成立`) |
| `out/report/STATUS-20261223-1133.md` · `STATUS-*.md` · `repair9-closing-t000001*.md` | status snapshots and M's closing readouts; `m-verdicts.jsonl` holds the `goal_met=true` verdict behind `can_close=true` |
| `out/vsigns/` · `verifications/` | V signatures and ledgers (incl. `stmt:000071/000072/000073`, new F proofs `F000009/12/13/14/16`, and exp:000008/000009 成立) |
| `out/experiments/000008` · `000009` · `000010` | exhaustive-search reports for the `n≤7` validation, the signed main paths, and the cross-check |
| `manuscripts/` | all proof manuscripts (F/B/E/G), incl. the clean new F proofs used by MAPPING |
| `data/` | JSON ledger snapshots (statements, experiments, tasks, documents, dependencies, relations, review findings, …) + `events.jsonl` |
| `sessions/` · `runs/` | full traces for the initial run, close rounds `triangle-close..5`, and repair rounds `triangle-repair1..11` |
| `TASK-REPAIR*.txt` · `out/report/repair9-closing-t000001*.md` | task briefs and M's own closing readouts for the repair rounds |

### Gate and review

The authoritative normal close is the final `conductor.closing(goal_met=True)` in session **`triangle-repair13`**
(2026-12-23 16:00:50, `out/report/STATUS-20261223-1601.json` + `m-verdicts.jsonl`; previous closes
`triangle-repair12` 13:34:25 and `triangle-repair11` 11:32:22 remain in `sessions/` as history):

- `can_close=true`, `closable=true`, `m_says_done=true`, `failed=[]`, `unknowns=[]`, blocker_count=0;
- eight cells: `acceptance`, `artifact_ledger`, `contradictions`, `delivery`, `literature_pending`, `substance`,
  `user_pending` = **pass**; `load_bearing` = **na**; `retire` clean; programs stopped; `mapping.state=pass`
  with `problems=[]`; `h_review_obligations` gate pass (3/3 closed); v-sign gate pass with `open_owed=[]`,
  `sign_without_row=[]`, `voided_after_sign=[]`; `delivery_risk` state=ok/complete=true/named=[].
- **`machine_pass=false` is expected**: `machine_pass` is the eight-cell axis and `load_bearing` is `na`
  (the paper's main claims are `pre_theorem`/V-signed text proofs, not `grade=theorem` machine assertions).
  `na` is neither pass nor fail and is excluded from the denominator; `overrode` records this one gap.
- H reviewed **8 rounds**; round 8 (15:41:06) is `成立` against the current `main.tex` sha `06bc77f2…`;
  `documents.000002` is `accepted`, `review_verdict=成立`, `reviewed_paper_sha256=06bc77f2…`.
- **Lean-on / reader-environment caveat (fixed 2026-12-23 afternoon):** `MAPPING.json` now records
  `"lean_enabled": true` (written by `write_mapping`), and `mapping_reading` compares `MAPPING.md`
  against the render for the **recorded generation mode**, not the reader's current `AGENTFLOW_LEAN_ENABLED`.
  Legacy payloads without that key accept either of the two placeholder renderings. `sync_markdown` also
  uses the recorded mode. So the same package now reads `md_state=present` under both Lean ON and OFF
  (verified on this export); the re-derive command below can be run in either mode. This was a real
  system defect: before the fix, a Lean-off `sync_markdown` overwrote the Lean-on `MAPPING.md` (placeholders
  `（未开 Lean）` vs `（没填）`) and only the Lean-on closing saw `md_drifted` while a Lean-off probe saw pass.
  The final run itself still executed with Lean ON. Regression tests: 3 in `test_mapping_names_the_lean_artifact.py`
  (`accepts either` legacy, stored-mode both directions, hand-edit still drifts).
### What the repair round fixed (all disclosed, all on the live workspace)

1. **MAPPING load-bearing definitions** — `def:oriented` now points to the newly opened, V-signed, reviewed
   concept `stmt:000071`; `def:regular` to `stmt:000072`. The old `stmt:000002` / `stmt:000053` remain
   abandoned and are no longer mapped. New theorem `stmt:000073` (n≤10 connected bridgeless regular graph
   has a triangle orientation; exp:000009 signed 成立) is the target of `c000007`; `t-000294` was closed by
   evidence; `t-000349`/`t-000350` were closed by ack/evidence, and the board
   is clean at final close.
2. **Signed-then-abandoned / pending-sign rows** — `stmt:000001` was reopened **active** with a disclosed
   reason; the pending V-sign on `F/f-proof-000006.md` is now bound to it; F `000006`/`000007` are no
   longer voided-after-sign, and the old b-register obligations `t-000719`/`t-000784` are settled.
3. **Paper text (H findings 4/5/6)** — H round 5 found (4) two proof-opening meta sentences, (5) an
   undefined-term/Zundel `def:sct` first sentence plus unused `\Kcyc`/`\Nbd` (and unused `openproblem`),
   (6) stale `ACCEPTANCE.md` pdf_bytes. G revised `main.tex` (deleted the meta sentences, rewrote def:sct
   as suggested, removed unused macros) and added two natural `\ref`s to earlier definitions
   (`def:triangle` / `def:regular`) so `mapping_env_basis_missing` clears without re-adding meta discourse;
   recompiled (round 6: 10 pages / 253,796 B); H verified all three fixed in round 5 review and round 6 judged
   `成立`; ACCEPTANCE was refreshed to the receipt (round 7 recompiled to 10 pages / 254,085 B; repair13 recompiled to
   10 pages / 253,786 B after the short EN note; ACCEPTANCE 8,480 B with stale rows refreshed).
4. **New F proofs / pointer alignment** — the canonical proofs for `stmt:000064..000068` are the clean new
   F manuscripts (`F000009`, `F000014`, `F000013`, `F000012`, `F000016`; old `000002`/`000053` references
   are gone from the canonical `proof_text`), `proof_no=1`, and MAPPING rows + appendix are in C 000009
   paper order. `two_pointer_split`, `definition_coverage`, `order` and `env_basis` are all clean at final.
5. **Framework root fixes shipped this round** (not just data): block-residue handoff closure; pending-sign
   binding / same-body registration; definition-provenance gate for mapped definitions (`definitioncoverage`,
   `papermapping`, H mapping judge); dispatch D-1/D-4 (conjecture-context requirement; `summon_many` per-target
   rows); S-4 independent necessity judgement for `no_longer_needed` (new module `abandonnecessity.py`,
   three new refusal codes, fail-closed); F5/F7 closing-text fidelity; F8 experiment replacement chain.
   **F6 was verified to affect only old workspaces (sylow-3, lp-ball), so per the user's “旧工作区不必理会”
   it was deliberately not repaired** — it remains disclosed in the audit reports.
   Prompt version was bumped p409 → **p410** (S-4 teaching) for the repair runs, with digests/goldens/HISTORY/
   ROLE-GUIDE/warm/pins re-frozen. After the real-machine repair12 close, the user asked for explicit
   M-prompt teaching against recklessly abandoning tasks to shrink pending: prompt bumped **p410 → p411**
   (M skill pending-triage block rewritten: pending 多不是坏读数; 不可轻举妄动/不得终止真研究; 能放弃/撤销的
   只有重复劳动; 算力充足、不要害怕多开子智能体; old “边角/旧证据/凑数项优先放弃” removed; tool discipline
   kept). p411 is live from the repair13 maintenance close (15:26 → 16:01); repairs through repair12 ran on p410.
   Test count collected: 16,688 after the first repair close; 16,692 after the two follow-up system fixes;
   16,693 after the p411 teaching test.

### Follow-up system defects fixed after the first repair close (2026-12-23 afternoon, session `triangle-repair12`)

1. **Appendix `File` column empty for concept/definition rows (user: “概念类的 File 没有写”).**
   Root cause: `mapping_cells` told G `file` was “不适用（可留空）” for definition rows; the 7 definition
   rows in `MAPPING.json` therefore had `file=""`; `_appendix_file_cell` passes through `row.file` for
   definitions → the appendix printed `\texttt{}` for all 7 concept/definition rows. Fix: definition rows
   now get `file` = the tex file that states the definition (from the paper environment; normally
   `main.tex`), both from `doc.mapping_cells` and from the `write_mapping` writer default; the appendix
   renderer falls back to `main.tex` for legacy blank definition rows; the appendix note explains the
   concept-row `File` meaning. Real-machine result: all 7 definition rows
   (`def:oriented`, `def:digraph`, `def:triangle`, `def:sct`, `def:independent`, `def:orientation`,
   `def:regular`) now have `file=main.tex` in `MAPPING.json`; `mapping-appendix.tex` prints `main.tex`
   in their File cells; `MAPPING.md` 7856 B / `MAPPING.json` 8086 B; `doc.paper_compile` produced
   10 pages / **254,085 B** / sha `69b566be…` (repair12); receipt `tex_sha256=06bc77f2…` (main.tex unchanged),
   `pdf_sha256=69b566be…`, pages=10, pdf_bytes=254085; `ACCEPTANCE.md` refreshed (7,333 B); H round 7
   `成立` at 13:30:13; closing `can_close=true`, `failed=[]`, 7 pass + 1 na, exit 0. (Final repair13 values
   above: 10 pages / 253,786 B / sha `40a010ac…`; H round 8 `成立` 15:41:06; ACCEPTANCE 8,480 B.)
   Regression tests: `test_g_definition_rows_get_the_stating_tex_file` + updated appendix contract tests.
2. **`MAPPING.md` drifted only by reader Lean mode (user: “很离谱，是系统缺陷”).** See the Lean-on /
   reader-environment caveat above. Fixed in the same code commit: stored `lean_enabled` generation mode
   in `MAPPING.json`, mode-aware `sync_markdown` / `_md_reading`, legacy dual-render acceptance; verified
   `mapping_reading=pass` under both Lean ON and OFF on this export; 3 new tests. No gate criterion or
   assertion was weakened; `md_drifted` still catches a hand-edited character.

Test count after both fixes: **16,692** collected (16,688 + 4 new tests).

3. **M must not recklessly abandon real research to reduce pending (user concern, prompt p411).** The M
   skill “交差之前：全量看 pending” was rewritten: pending is active work in flight, not debt or a KPI;
   value triage only prioritises; open propositions/directions/unfinished proofs/exploratory plans must be
   kept and advanced or honestly handed over; **only duplicate labour** (duplicate derivations/manuscripts
   already covered by a signed proof or equivalent route, duplicate registrations/experiments, stale copies,
   safely mergeable duplicate board items) may be abandoned/withdrawn, with honest basis; and **compute is
   ample — do not fear spawning more subagents** (split by write-set, `summon_many` with multiple instances;
   do not serialise or under-dispatch to save budget or avoid pending growth). The old “边角概念、旧证据、
   论文未引用的旧稿、凑数项 ⇒ 优先放弃” guidance is removed. Tool discipline (`adopt_claim`, independent
   `no_longer_needed` check, `can_close`/`machine_pass`) is kept. Prompt **p411**, digests/goldens/HISTORY/
   ROLE-GUIDE/warm/pins/facts re-frozen; M_policy untouched; M_prompt caps still pass; new test
   `test_m_prompt_protects_real_research.py` guards the rendered M prompt. Repairs through repair12 ran on
   p410; the p411 teaching was live for the repair13 maintenance close.

4. **Repair13 maintenance close (p411 note shortening → re-render/recompile, stale ACCEPTANCE rows).**
   The p411 B2 fix shortened the English appendix note to 588 chars, so the already-exported workspace needed
   a re-render: `mapping_reading` reported `mapping_paper_mismatch` (appendix still had the old note), and H
   had flagged that ACCEPTANCE P11/summary still showed an old rejected snapshot (P3/P4/P6/P9 were also old).
   Repair13 (15:26:33 → 16:01:41, exit 0): G re-ran `doc.write_mapping` with the same 12 rows + path_order
   → `mapping-appendix.tex` 5,672 B (short EN note 588 chars), `mapping_paper_mismatch` cleared,
   `mapping_reading` pass under Lean ON and OFF; `doc.paper_compile` → **10 pages / 253,786 B / sha
   `40a010ac47c5abe9da9900dca33069976936445bee515955b1303937f8ae288f`**, receipt `tex_sha256=06bc77f2…`
   (main.tex unchanged), `pdf_sha256=40a010ac…`, pages=10, pdf_bytes=253786; ACCEPTANCE refreshed to
   8,480 B at 15:59:29 (P3 proof_no=1; P4 conjectures 17; P6 attack_plans 16 with 13 attacking / 2 open /
   1 abandoned, 32 history rows / 24 progress; P9 statements_unsigned 2 (000065, 000068 unreadable) +
   unsigned_manuscripts 4; P11 H round 8 `成立` 15:41:06 on main.tex sha 06bc77f2…, documents accepted,
   findings 7/7 fixed, no open; 欠账 line rewritten). H round 8 `成立` (15:41:06); M `conductor.closing(
   goal_met=True)` at 16:00:50 → **can_close=true**, `failed=[]`, `unknowns=[]`, 7 pass + 1 na, exit 0;
   tasks 1235 (done 1233 / cancelled 2), spend $17.90, wall 2026-12-22 18:41 → 2026-12-23 16:02.

### Evidence strength and disclosed residuals (read before quoting)

- **7 pass + 1 na, not 8/8**: `load_bearing=not_applicable` (no `grade=theorem` body assertion; the main
  proofs are V-signed text proofs at `pre_theorem` level; `exp:000008`/`000009` are exhaustive-search proofs
  with V signatures 成立). This is not a pass and is not counted as one.
- **`statements_unsigned = 2` in the final closing (class `unreadable`, non-blocking)**, plus 4 unsigned
  drafts; these are residual readings (M's final report lists them) and did not block `delivery`.
  `statements_abandoned = 40` (32 `no_longer_needed`, 1 `math_error`, rest other classes).
- **ACCEPTANCE stale-snapshot rows were fixed in repair13**: the old P3/P4/P6/P9/P11/欠账 snapshot (old
  rejected H round, conjectures 12, attack_plans 5, statements_unsigned 4) was replaced at 15:59:29 from
  live ledger readings (see §4 above); ACCEPTANCE 8,480 B. H had flagged the stale P11/summary as a warning
  during round 8; the refreshed file matches documents round 8 (`成立`), conjectures 17, attack_plans 16,
  statements_unsigned 2 (000065/000068 unreadable), unsigned_manuscripts 4, and H findings 7/7 fixed.
  Four synthetic `pending_attack` items (conjectures 000010/000013/000014/000015 without an attack plan;
  the 2 `open` attack_plans are separate stock) are ledger stock, not board items and not blockers.
- **`machine_pass=false`** as above; the authoritative close is `can_close=true` with `failed=[]`.
- **FC-27 human review is still required**: `scripts/noai_gate.py --git` reports **8 protected files**
  touched this round (`agent_loop.py`, `closing.py`, `conductor.py`, `secretary_statement_meta.py`,
  `specs/b.py`, `specs/b_sign_policy.py`, `specs/m.py`, `tools/verify_tools.py`; categories auth-audit,
  eval-criteria, prover-bridge) — **2 reviewers** per AGENTS.md; a green B2 test run does not replace this.
- **Build provenance**: repairs through repair12 ran on prompt **p410**; repair13 ran on **p411** (the M
  anti-reckless-abandonment teaching) with Lean ON; earlier close rounds ran p407–p409. Put
  `TASK-REPAIR*.txt`, `sessions/triangle-repair*.jsonl`, `runs/`, and `out/report/repair9-closing-t000001*.md`
  (plus STATUS-20261223-1601.* and 000002-review.md for round 8) together to reconstruct each step. See
  [`TRIANGLE-CLOSE-NOTES.md`](TRIANGLE-CLOSE-NOTES.md),
  [`triangle-audit/REPAIR-ROUND-20261223.md`](triangle-audit/REPAIR-ROUND-20261223.md) and
  [`triangle-audit/FINAL-REPORT.md`](triangle-audit/FINAL-REPORT.md) for the full evidence trail; the earlier
  audit lanes remain in `triangle-audit/audit-lane*.md` and `triangle-audit/audit-synthesis.md`.

### Re-derive the gate

```bash
# from the repository root; the close ran with Lean ON (MAPPING.md is Lean-on generated)
AGENTFLOW_LEAN_ENABLED=1 python -m agentflow --root ./demo/triangle closing \
  --project-dir . --sid triangle-repair13 --cap-usd 40 \
  --goal "triangle 最终收工：八格全过、can_close=true" --goal-met --no-index
```

Expect `收工结论：pass（exit 0）`, **7/8 pass + `load_bearing=na`**, `failed=[]`, `can_close=true`,
`machine_pass=false` (by the `na` rule), `retire=干净`, `programs=已停`, `mapping.state=pass`.
`MAPPING.json` records `lean_enabled=true`; after the reader-Lean-mode fix, `mapping_reading` passes under
both Lean ON and OFF (verified on this export), so the command can be run in either mode. The close
itself ran with Lean ON.

### Final test run

- **Final full B2 (run `b2-20261223-143939`, 14:39:39 → 15:22:27, HEAD `22a2c7b0`): exit 0 全绿** —
  observed=expected=**16,693**, passed **16,676**, failed **0**, errors 0, skipped 17, all 8 shards
  `rc=0/ran`, plan sha `04213dd3a4906ae5…`, tree `pre==post==post2`, exit=0.
- First full B2 after the repair12 export (run `b2-20261223-134626`, HEAD `fa76c85d`): 16,692 observed=
  expected, 16,691 passed, **1 failed** — `test_paper_tables_are_generated_from_the_ledger.py::
  test_a_the_single_appendix_table_is_six_columns_and_the_note_is_short`: the File clarification had
  pushed the English appendix note to 699 chars (>600 cap). Fixed by shortening the EN note to 588 chars
  (ZH 288 unchanged) in commit `ababaab8`; no cap/assertion was relaxed.
- Earlier full run `b2-20261223-122514` (HEAD `5f20d118`, 16,688) and `b2-20261223-122514`-era runs were
  exit 0 全绿; the first repair-close B2 at 16,688 remains as history. Logs: `temp/pptrework/b2_run27_final3.log`,
  `b2_run26_followup.log`, `b2_run25_final2.log`.
