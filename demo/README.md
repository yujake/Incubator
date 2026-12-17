# demo — a real run, exported file by file

One **real-machine run** produced by the `agentflow` system (product source: [`agentflow/`](../agentflow/README-PRODUCT.md)).
The case directory is a complete export of the workspace `projects/my-research-7` (the folder name
`my-research-6` is kept for continuity with earlier links and commands).

**Who reads it**: someone who wants to see what the system actually produces — and to open the same
web UI the operators used — before installing anything.

| dir | problem | paper | closing gate | spend / wall clock |
|---|---|---|---|---|
| [`my-research-6`](my-research-6/) | Short directed cycles in orientations of regular graphs: the threshold for `p(G)=3`; exact `g(n)` (main theorem proved from the corrected, V-signed statement `stmt:000402`) | `my-research-6/out/package/main.pdf` · 10 pages · `MAPPING.json` **10 rows** | **7 pass + 1 na** (`literature_pending`) · `can_close=true` · **exit 0** | **$7.62** of $20 · **15 h 39 min** total (initial run + 收口 + 完美化) |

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

[`PAPER-WALKTHROUGH.pptx`](PAPER-WALKTHROUGH.pptx) explains the paper in Chinese with pictures and
small examples (prepared for the earlier round-10 export; the mathematics is the same).
