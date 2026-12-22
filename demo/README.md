# demo — a real run, exported file by file

Two **real-machine runs** produced by the `agentflow` system (product source: [`agentflow/`](../agentflow/README-PRODUCT.md)).
Each case directory is a complete export of a real workspace:

- `my-research-6` — export of `projects/my-research-7` (the folder name `my-research-6` is kept for continuity with earlier links and commands).
- `orientation-7` — export of `projects/triangle`, the **triangle run of 2026-12-23** (replaces the 2026-12-20 O7 export; see below).

**Who reads it**: someone who wants to see what the system actually produces — and to open the same
web UI the operators used — before installing anything.

| dir | problem | paper | closing gate | spend / wall clock |
|---|---|---|---|---|
| [`my-research-6`](my-research-6/) | Short directed cycles in orientations of regular graphs: the threshold for `p(G)=3`; exact `g(n)` (main theorem proved from the corrected, V-signed statement `stmt:000402`) | `my-research-6/out/package/main.pdf` · 10 pages · `MAPPING.json` **10 rows** | **7 pass + 1 na** (`literature_pending`) · `can_close=true` · **exit 0** | **$7.62** of $20 · **15 h 39 min** total (initial run + 收口 + 完美化) |
| [`orientation-7`](orientation-7/) | **Global triangle orientations**, connected bridgeless k-regular graphs: the threshold `k=n/2` (both ordinary and strong variants); 10-page paper, 12-row MAPPING; 7 pass + 1 na (load_bearing), can_close, exit 0; 71 statements (30 active / 41 abandoned), 10 experiments (7 active / 3 voided); see the triangle section below |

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
python -m agentflow --root ./demo/my-research-6 serve --port 0
# same case, let the tool choose and open the browser
python -m agentflow --root ./demo/my-research-6 serve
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

Expect `收工结论：pass（exit 0）`, `八格 7/8 pass`, `retire=干净`, `programs=已停`.
`m_says_done` comes from `--goal-met`; without it the gate reads `unknown`. The exported directory
carries `data/`, `sessions/`, `verifications/` and `out/`, so every number above is recomputable
from the directory itself.

## Triangle demo: orientation-7 (2026-12-23)

This is the **latest real-machine export**: `projects/triangle`, copied file-by-file into this directory.
It is a **fresh workspace** (not inherited): the 10-page paper
*Global triangle orientations of connected bridgeless k-regular graphs: the threshold k=n/2*
was produced from scratch, reviewed by H, and then brought to a normal close by operator-guided close
rounds. The old 2026-12-20 O7 export remains in git history before this replacement.

| | |
|---|---|
| workspace / session | `projects/triangle`; main session `triangle-close5` (04:00:51), after `triangle`, `triangle-close`, `triangle-close2..4` |
| paper | `out/package/main.pdf` — 10 pages, 253,370 B, sha `9d44ec143e03b8e6…`; `main.tex` 39,977 B, sha `a3be4f62fcac3890…`; `COMPILE-RECEIPT.json` pages=10, pdflatex |
| ledger | statements 71 (active 30 / abandoned 41) · experiments 10 (active 7 / voided 3) · literature 4 · dependencies 36 · documents 3 (2 research drafts + 1 accepted paper) · conjectures 16 · attack_plans 9 · tasks 880 (done 876 / block 3 / cancelled 1; pending 0, running 0) |
| MAPPING | `out/package/MAPPING.json` / `MAPPING.md` / `mapping-appendix.tex`: 12 rows, `path_order` 12 |
| closing | **7 pass + 1 `na`** (`load_bearing`) · `can_close=true` · `machine_pass=false` (only because of that `na`) · `failed=[]`, `unknowns=[]`, `blocker_count=0` · retire clean · programs stopped · exit 0 |
| spend / wall clock | task `usd` sum **$10.98**; wall clock **≈9 h 07 min** (2026-12-22 18:54 → 2026-12-23 04:01), initial run + five operator-guided close rounds; budgets per run $30 |

### What is in the case

| path | what it is |
|---|---|
| `out/package/main.tex` · `main.pdf` | the paper: threshold `k=n/2` for global triangle orientations (upper bound via `stmt:000064→000065→000066→000067`; lower bound via the three-family construction `stmt:000068`; both ordinary and strong-connectivity variants); 10 pages |
| `out/package/MAPPING.json` / `MAPPING.md` / `mapping-appendix.tex` | 12-row paper ↔ ledger ↔ proof-manuscript ↔ V-sign map (`path_order` 12) |
| `out/package/ACCEPTANCE.md` / `ACCEPTANCE-TARGETS.json` | acceptance table written at 00:2x (P1–P13) — **historical snapshot; see caveats** |
| `out/package/COMPILE-RECEIPT.json` | `tex_sha256=a3be4f62fcac3890…`, `pdf_sha256=9d44ec143e03b8e6…`, pages=10, pdflatex |
| `out/package/source-quotes.md` · `LIT.md` · `ai-disclosure.tex` | quotation/literature/disclosure appendix inputs |
| `out/report/000002-review.md` · `h-review-ledger.jsonl` | H's review report and 3-round ledger (round 3: `成立`, `findings=[]`) |
| `out/report/STATUS-20261223-0400.md` · `STATUS-*.md` | status snapshots through the final close; `m-verdicts.jsonl` holds M's `goal_met` verdicts |
| `out/vsigns/` · `verifications/` | V signatures and ledgers (e.g. `stmt:000064..000068`; exhaustion reports exp:000008/000009 signed 成立) |
| `out/experiments/000008` · `000009` | exhaustive-search reports for the `n≤7` validation and the signed main paths |
| `manuscripts/` | all proof manuscripts (F/B/E/G) incl. `F/f-proof-000000..000005`, `B/b-proof-*`, `G` paper drafts |
| `data/` | JSON ledger snapshots (statements, experiments, tasks, documents, dependencies, relations, review findings, …) + `events.jsonl` |
| `sessions/` · `runs/` | full step traces and per-run records for the initial run and `triangle-close`, `close2`, `close3`, `close4`, `close5` |
| `out/clock/` · `work/` | timer/program bookkeeping, handoffs, research notes |

### Gate and review

The normal close is the final `conductor.closing(goal_met=True)` in session `triangle-close5`:

- `can_close=true`, `closable=true`, `m_says_done=true`, `failed=[]`, `unknowns=[]`, `blocker_count=0`;
- eight cells: `acceptance`, `artifact_ledger`, `contradictions`, `delivery`, `literature_pending`,
  `substance`, `user_pending` = **pass**; `load_bearing` = **na** (`not_applicable`); `retire` clean;
  programs stopped; `statements_unsigned` count 0; `v_sign_obligations` open_owed 0 / sign_without_row 0
  (2 `voided_after_sign` are listed in `delivery_risk`);
- **`machine_pass=false` is expected here** because `machine_pass` is the eight-cell axis and one cell is
  `na`; `na` is neither pass nor fail and is excluded from the denominator. The authoritative close is
  `can_close=true` with `failed=[]`, exactly as in the earlier two demos (which also had `na` cells).
- H reviewed the paper **3 rounds**; round 3 (00:15:51) is `成立` with `findings=[]` against current
  `main.tex` sha `a3be4f62…`; the accepted paper row is `documents.000002`.

### Evidence strength and disclosed residuals (read before quoting)

- **7 pass + 1 na, not 8/8**: `load_bearing=not_applicable` means the paper declares no `grade=theorem`
  body assertion for that cell ("the three tables have rows, but no `grade=theorem` prose assertion"); this
  is not a pass and is not counted as one. All main proofs are V-signed text proofs (`pre_theorem`);
  `exp:000008`/`000009` are exhaustive-search proofs with V signatures (成立).
- **Definition provenance gap (important).** MAPPING references `stmt:000002` (`def:oriented`) and
  `stmt:000053` (`def:regular`), but both were left **abandoned and unsigned** during earlier repair work;
  M 收尾时未擅自恢复（`table.update` 的 abandoned 不可逆），论文/MAPPING 未改动。The paper's prose defines
  the notions and the proofs are signed, but if signed ledger definitions are required for these two rows,
  the next run should open new active statements and obtain V signatures (user/next-run decision). This
  is an openly known delivery gap, not something the closing gate hides.
- **2 delivery-risk items (not blockers)**: F proofs `manuscripts/F/f-proof-000006.md` and `…000007.md`
  carry `成立` V signatures, but the proposition they prove (`stmt:000001`) was later abandoned
  (`no_longer_needed`); their `b-register@` obligations `t-000719`/`t-000784` were voided with
  `[不再需要] withdrawn=stmt:000001,stmt:000006,stmt:000007` evidence and appear as `voided_after_sign`
  (sign before abandonment). They are **not** registered into any statement and are not used by the
  paper/MAPPING.
- **3 residual `block` board items** (not counted as blockers; left for a human): `t-000294`
  (`d-handoff@000007`; its experiment `exp:000004` was voided `no_longer_needed`), `t-000349`/`t-000350`
  (old clock timer notices `tm-000007`/`tm-000012`). They were flipped to `block` by graceful stops;
  `ack` is refused (`state_error`), `void_items` refuses M-owned top-row items, and `wake_blocked`
  skips because the owner `t-000001` is in flight. `closing` records them in `verdict_conflicts`.
- **5 synthetic pending-attack items** (`pending_attack_count=5`; conjectures 000007/000010/000013/000014/
  000015 registered but without an attack plan) are ledger stock, not board items and not blockers;
  `board_open_count` does not include them. `targeted_only=7` optimization candidates (unoptimized
  statements count 7) are also readings, not blockers.
- **41 abandoned statements / 3 voided experiments.** Besides the earlier abandoned rows, the close rounds
  abandoned low-value/obsolete concepts and unsigned old rows by `no_longer_needed` (B's `no_longer_needed`
  abandon, E's `no_longer_needed` experiment void). `exp:000004`/`000006` were voided by E (replaced by
  `exp:000009`/`000008`, `load_bearing` suspect cleared); `exp:000007` was voided at stop settlement
  (`run_failed`: no exit code). The paper and MAPPING were not changed by these close rounds.
- **`ACCEPTANCE.md` is a historical snapshot.** It was written at 00:2x before the close rounds and still
  prints old counts (e.g. `statements_unsigned 4`, `conjectures 12`, `attack_plans 5`). The final live
  readings in `conductor.closing` are authoritative: `statements_unsigned 0`, 30 active / 41 abandoned
  statements, 16 conjectures, 9 attack plans, 10 experiments (7 active / 3 voided), pending 0, running 0.
  The paper text/PDF/MAPPING were deliberately left untouched by the close rounds.
- **Build provenance / audit.** The run executed on prompt version **p407** during the close rounds
  (earlier sessions used the then-current prompt versions); the exported workspace includes all sessions,
  so the exact history is inspectable. Four read-only audit lanes during the close found and fixed
  framework defects in adoption/responsibility scope, dispatch-policy false positives, block-state
  evidence closing, prompt/implementation alignment and tool contracts; the high-risk self-added
  `repair --supersede-exhaustion` was withdrawn before release. **FC-27 human review is still required**
  for the 15 protected files touched by those fixes (`noai_gate` reports `requires_human`, 2 reviewers);
  a green B2 test run does not replace it. See [`TRIANGLE-CLOSE-NOTES.md`](TRIANGLE-CLOSE-NOTES.md) for
  the per-lane audit disposition and the items left for user approval.
- **Old-instance adoption in this run**: E adopted the old E proof and voided its experiments rows under
  `no_longer_needed`; B adopted old B drafts where needed and abandoned 4 unsigned old statements under
  `no_longer_needed`; the row-scope rules for the responsibility face were fixed and covered by tests.
- The one broad **block-state evidence closing** fix allows framework `close_item_by_evidence` to move
  `block → done`; role-side `ack`/`void` and the normal transition graph were not widened.

### Re-derive the gate

```bash
# from the repository root; the close ran with Lean ON
AGENTFLOW_LEAN_ENABLED=1 python -m agentflow --root ./demo/orientation-7 closing \
  --project-dir . --sid triangle-close5 --cap-usd 30 \
  --goal "从零完成全局三角定向阈值论文并正常收工" --goal-met --no-index
```

Expect `收工结论：pass（exit 0）`, **7/8 pass + `load_bearing=na`**, `failed=[]`, `can_close=true`,
`machine_pass=false` (by the `na` rule), `retire=干净`, `programs=已停`. `--goal-met` is M's own
`m_says_done` judgement; omitting it makes the verdict `unknown` rather than a pass. `ACCEPTANCE.md`
remains a historical 00:2x snapshot as disclosed above.
