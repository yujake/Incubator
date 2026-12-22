# demo — a real run, exported file by file

Two **real-machine runs** produced by the `agentflow` system (product source: [`agentflow/`](../agentflow/README-PRODUCT.md)).
Each case directory is a complete export of a real workspace:

- `my-research-6` — export of `projects/my-research-7` (the folder name `my-research-6` is kept for continuity with earlier links and commands).
- `orientation-7` — export of `projects/orientation-7`, the post-upgrade run of 2026-12-20.

**Who reads it**: someone who wants to see what the system actually produces — and to open the same
web UI the operators used — before installing anything.

| dir | problem | paper | closing gate | spend / wall clock |
|---|---|---|---|---|
| [`my-research-6`](my-research-6/) | Short directed cycles in orientations of regular graphs: the threshold for `p(G)=3`; exact `g(n)` (main theorem proved from the corrected, V-signed statement `stmt:000402`) | `my-research-6/out/package/main.pdf` · 10 pages · `MAPPING.json` **10 rows** | **7 pass + 1 na** (`literature_pending`) · `can_close=true` · **exit 0** | **$7.62** of $20 · **15 h 39 min** total (initial run + 收口 + 完美化) |
| [`orientation-7`](orientation-7/) | Four extremal thresholds for triangle orientations of regular graphs: strong/weak thresholds and minimal feasible degrees; 12-row MAPPING incl. the `3|n` strong threshold `stmt:000027` | `orientation-7/out/package/main.pdf` · 15 pages · `MAPPING.json` **12 rows** | **6 pass + 2 na** (`load_bearing`, `literature_pending`) · `can_close=true` · **exit 0** | **$3.22** of $30 · **2 h 27 min** (one operator-guided run, 14:42–17:09) |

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

## Post-upgrade demo: orientation-7 (2026-12-20)

This is the **demo produced after the inheritance / evidence-chain upgrade**. `projects/orientation-7` is a
fresh workspace re-inherited from `orientation-3` on 2026-12-20 14:41 with the repaired inheritance code:
28 statements were inherited with `reviewed` true, all 24 current proofs were V-signed and their
`reviewed_by_proof` / `reviewed_sha_by_proof` keys aligned to the current `proof_no`; no old paper, drafts,
notes or old H findings were carried over. The paper was then rewritten from that ledger and closed the
same afternoon.

**Build provenance (stated precisely).** The run itself executed on prompt version **p400**. Later in the
same session the V-review `proof_no` interface was completely retired (tools/spec/`AgentV.verify_proof`
no longer accept or emit it; sign identity is `artifact_sha` + `statement_id` + manuscript path; `proof_no`
is used only by the ledger) and the prompt surface was refrozen at **p401** — commits `c906ccd4`,
`58714866`, `a437e41f`. Those later commits are **not retroactively applied** to this exported workspace;
this is the real run as executed. The post-upgrade parts it does demonstrate are the fresh clean
inheritance, the mapping/evidence-cell fixes, and the closing gate on a real run.

### What is in the case

| path | what it is |
|---|---|
| `out/package/main.tex` · `main.pdf` | *Four Extremal Thresholds for Triangle Orientations of Regular Graphs* — 15 pages, `main.tex` 57,977 B, sha `f7defc8e4b14e6ce…`; `COMPILE-RECEIPT.json` pages=15, receipt consistent |
| `out/package/MAPPING.json` · `MAPPING.md` · `mapping-appendix.tex` | 12 rows, `state=pass`, 0 problems; `reviewed` all signed, `v_signature` non-empty; pointers include `stmt:000000#p18`, `stmt:000001#p54`, `stmt:000012#p11`, `stmt:000013#p6`, `stmt:000027#p2`; appendix File column all `main.tex` |
| `out/package/ACCEPTANCE-TARGETS.json` · `ACCEPTANCE.md` | research-chain acceptance table (na rows carry reasons) |
| `out/report/ASSET-BASIS.json` | entry asset basis used by the conductor |
| `data/` | `statements` 28 (27 active + `000004` abandoned; 17 theorem, 4 lemma, 1 proposition, 2 conjecture, 4 concept), `experiments` 24, `literature` 16, `dependencies` 20, `relations` 0, `documents` 1, `review_findings` 5 (all fixed, **0 open**) |
| `out/vsigns/` | 84 active signs, all recomputable (`credentials_reading` 84/84, unbacked 0) |
| `out/evidence-disposition/withdrawn-inherited-vsigns/` | 5 inherited old signs that the O7 closing marked `withdrawn` (later root-cause work shows false-positive carrier pairing; see caveats), preserved byte-for-byte with `manifest.json` (not deleted) |
| `verifications/` · `manuscripts/` | V review ledgers and proof manuscripts (F/B/E families) |
| `sessions/` · `runs/` · `out/tasks/` | full event traces, per-run checkpoints, task outcomes |
| `data/tasks.json` | 210 rows: 208 done; **2 historical residual rows** — `t-000008` (B, running row from closing's sweep; root fixed in `d201f58b`) and `t-000189` (F, pending handover notice for orphan `f-proof-000017`; root fixed in `26eeddd1`) |

### Gate and review

- `conductor.closing` (17:08): **pass, exit 0**, `can_close=true`, **6 pass + 2 na** (`load_bearing` — no
  `grade=theorem` paper claim; `literature_pending`), blockers **0**, retire clean, programs stopped.
- H reviewed `main.tex` to `accepted / 成立 / round 5`, `reviewed_sha256 = f7defc8e4b14e6ce…` = current
  `main.tex`; `documents.000000` claims 12, open findings 0.
- `M` final at 17:09:27 (`stop_reason=final`), run job exit 0. Spend **$3.2171 of $30**; wall clock
  **2 h 27 min** (14:42:17–17:09:27). Operator interjections guided the run to convergence (the user is
  part of the loop); this is not a claim of a fully autonomous uninterrupted run.

### Evidence strength and disclosed residuals (read before quoting)

- The gate is **6 pass + 2 na**, not 8/8. Warnings left in the readings: `needs_rejudge_tier` for
  `000013/000020/000022/000027`, `tier_text_drift` for 9 optimized statements, `high_tier_without_ladder`
  for `000024(T3)`, historical `v_sign_obligations_delivery_risk` entries, and 7 statements classified as
  unsigned/abandoned-unclear — none is a closing blocker.
- **Content acceptance**: `triage_branch_recorded` did not pass — the delivery wording says “按用户” while
  this section has no recorded question/answer. Re-deriving without `--acceptance-sid` records that as an
  input-gap warning and exits 0 (the run's closing); adding `--acceptance-sid orientation-7` surfaces it
  as a **review_acceptance blocker (exit 1)**. Don't hide this when citing the demo.
- **000004** (`K3-factor` concept) was explicitly abandoned; its `fix-defect` / `v-resubmit` obligations
  (`t-000072`/`t-000071`) were voided at 16:48:54.
- **000005**: the old `t-000002` obligation (from V `v-000020`, 11:50) was auto-completed at 15:33:13 when
  V signed the canonical `p5` sha `6e16a84a` as 成立. A parallel F manuscript chain (`t-000076` → F
  `t-000188` → V `t-000198`) kept iterating on the superseded `f-proof-000017` until the operator
  interjected at 17:03; it was stopped/cancelled at 17:05 and did not affect the paper. **Follow-up root
  fix `3e5d90dc`**: when an obligation closes by evidence, pending wait timers tied to it (its `reason`
  names the item, or `wait_for` targets its `seen_by` subtree) are cancelled and the `seen_by` F's current
  round is interrupted (non-recursive; unrelated timers untouched).
- **Withdrawn inherited signs (historical artifact; root corrected after the run)**: O7 inherited all 79
  historical signs from O3; closing marked 5 of them `withdrawn` as `sign_then_fault` (`statement_id=None`,
  none a current proof sha), then quarantined them in `out/evidence-disposition/withdrawn-inherited-vsigns/`
  with a manifest, leaving `sign_then_fault` blockers 0 and 84/84 active signs recompute. **Later root-cause
  work corrected the diagnosis**: those 5 were not genuine sign_then_fault — O3's sign was on
  `b-proof-000037` and later fault `v-000035` was on a *different* manuscript `b-proof-000039` (same body
  sha); O3's own pairing said `different`. O7 inheritance remapped the signed manuscript to
  `b-proof-000028` and blanked the uninherited fault's manuscript pointer (`inherit_source_path` kept);
  old `v_carrier.pairing` treated a blank pointer as `unknown` and paired by sha. Fix `9036cfe1` treats an
  `inherit_reading=manuscript_not_inherited` fault (with source path) as a different carrier; future runs
  do not withdraw these. The O7 export remains exactly as run (quarantine is explicit, not data repair).
- **Residual task rows (historical artifact; roots fixed after the run)**: `t-000008` (B running) — root
  corrected: `b-proof-000046.md` *is* inherited (stmt `000019`, slot 3, reviewed true, sha `9cbffeb9…`);
  sweep's label `000046#p1` made `registration_gap` check slot 1 → false gap, and closing's
  `reconcile` used `wake=True`, spawning a B after the retire roster was computed. Fixes `d201f58b`
  (read the real manuscript slot; closing reconcile sweeps with `wake=False`) prevent this. `t-000189`
  (F pending) — `_open_orphan_obligation` put the notice under top-run M, whom `_item_authority` forbids
  from voiding top-owned items; fix `26eeddd1` makes it role-addressed (`parent=None`), so M can void
  with the three-tier evidence. Both rows remain in this export, not hand-edited away.
- **No data repairs were applied to O7's closing path** other than the explicit sign quarantine above.
  Earlier mapping failures were resolved by regenerating `doc.write_mapping` + appendix after B's last
  proof optimization (16:25) and recompiling; `md_drifted` was a probe-tier false alarm (the workspace
  must be read with Lean ON, as the run used Lean ON).
- The old 000005 fix chain, tier obligations and handover notices are disclosed here instead of being
  silently erased; see the session trace and [root README](../README.md#project-status-and-limitations).
- **Follow-up code fixes are not retroactive**: commits `9036cfe1` (carrier pairing), `d201f58b`
  (proof-slot + closing wake), `3e5d90dc` (timer cancel + seen_by interrupt; cleanup later moved out
  of `conductor.py` into `fixreap.py` so net diff of `conductor.py` is zero), `26eeddd1` (orphan
  notice ownership) and `04e3cefc` (ledger-definition coverage gate + F→D dispatcher fallback) were
  made after the O7 export and are covered by regression tests. **G's definitions**: O7's 12-row
  MAPPING was all theorem/lemma and `sec:def` was all prose (zero `definition` environments); 3 of
  the 4 ledger concepts (`000006/7/8`) were never cited by any proof, while `000004 K3-factor` was
  cited by the proof behind `stmt:000027#p2` but is abandoned. `c58b6598` enforces: every
  definition must come from an active ledger `concept/definition` row; definition rows pointing to
  missing/non-concept/abandoned rows are rejected; referenced active concepts need a `definition`
  row; a Definitions section written as prose (0 `\begin{definition}` environments) is rejected.
  When definitions are missing, the refusal tells G not to invent them: G must `conductor.summon`
  D to produce active ledger definitions (D can send F/B), then write `definition` environments +
  rows. **V fix-defect routing** is fixed in `04e3cefc`
  (M cannot summon F directly; F wake now falls back to summoning/notifying D, `M→D→F`). Remaining
  operational gap, stated honestly: M `patrol` refusal in a monitored turn was **not changed** —
  `agent_loop.py` is in the FC-27 auth-audit protected list and needs a human edit + 2 reviewers.
  Noai gate (`--git --since 4b94adda`) is clean for these commits. See the O7 final report's
  root-cause correction section and the G definitions root-cause report.

### Re-derive the gate

```bash
# from the repository root; O7 ran with Lean ON (the mapping placeholders depend on the tier)
AGENTFLOW_LEAN_ENABLED=1 python -m agentflow --root ./demo/orientation-7 closing \
  --project-dir . --sid orientation-7 --cap-usd 30 \
  --goal "从继承的在册 28 条 statements 重新成文四极值论文并交付论文包" --goal-met --no-index
```

On a throwaway copy this prints `收工结论：pass（exit 0）`, `八格 6/8 pass`, `na=['load_bearing',
'literature_pending']`, `retire=干净`, blockers 0. Do **not** add `--acceptance-sid orientation-7` unless
you want the content-acceptance `triage_branch_recorded` blocker described above. Prefer running the
re-derivation on a copy: `closing` is mostly read-only, but its obligation reconcile can settle or open
bookkeeping rows.

[`PAPER-WALKTHROUGH.pptx`](PAPER-WALKTHROUGH.pptx) explains the paper in Chinese with pictures and
small examples (prepared for the earlier round-10 export; the mathematics is the same).
