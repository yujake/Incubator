# demo — two real-machine runs of `agentflow`

This folder contains two **complete exported workspaces** from real runs of the `agentflow` system
(product source: [`../agentflow/`](../agentflow/README-PRODUCT.md)). Each case is a real project
directory — ledgers, manuscripts, verification signatures, review reports, paper sources, PDF, and the
full session/run traces — not a hand-written mock.

| directory | what the run is about | paper | closing gate | spend / wall clock |
|---|---|---|---|---|
| [`my-research-6/`](my-research-6/) | Short directed cycles in orientations of regular graphs: the threshold for `p(G)=3`, and exact `g(n)` | 10 pages · `MAPPING.json` 10 rows | **7 pass + 1 na** (`literature_pending`) · `can_close=true` · exit 0 | $7.62 of $20 · 15 h 39 min (initial run + 收口 + 完美化) |
| [`triangle/`](triangle/) | Global triangle orientations of connected bridgeless k-regular graphs: the threshold `k=n/2`, ordinary and strong variants | 10 pages · 253,786 B · `MAPPING.json` 12 rows | **7 pass + 1 na** (`load_bearing`) · `can_close=true` · `failed=[]` · exit 0 | $17.90 · ≈21 h 20 min (initial run + five close rounds + repair rounds) |

`PAPER-WALKTHROUGH.pptx` is a short slide walkthrough of the work. The complete, per-case description
(what is in the workspace, what was reviewed, disclosed repairs, residuals, re-derive commands) lives in
[`../docs/DEMO.md`](../docs/DEMO.md); the triangle repair trail is in
[`../docs/TRIANGLE-CLOSE-NOTES.md`](../docs/TRIANGLE-CLOSE-NOTES.md) and
[`../docs/triangle-audit/`](../docs/triangle-audit/).

## 1. `my-research-6/` — short directed cycles in regular graph orientations

- **Export of**: `projects/my-research-7` (the folder name `my-research-6` is kept for continuity with
  earlier links/commands). It is a fresh workspace inherited from the earlier `my-research-6`.
- **Problem**: for orientations of regular graphs, when does `p(G)=3` hold (short directed cycles), and
  what is the exact threshold function `g(n)`?
- **What the run did**: the 2026-12-17 real run started at 00:01, produced an initial H-accepted paper by
  08:58 (a conservative 8-page downgrade), then went through operator-guided 收口/完美化 sessions until
  15:44. In the final paper the main theorem is **Theorem 3.5 (`thm:main`)** backed by the corrected,
  V-signed statement **`stmt:000402`** (grade `pre_theorem`, 15-step written proof, two V-signed proof
  paths). The old `stmt:000368` was explicitly abandoned as `math_error` (its `(ii)` left `f(n,k)`
  undefined when the class is empty); the corrected statement adds the missing hypothesis/convention.
  H reviewed **28 rounds** (21 fixed / 5 wontfix / 2 superseded findings, 0 open); the accepted paper is
  pinned to `main.tex` sha `f24375cc…`.
- **Final state**: 10-page PDF (`out/package/main.pdf`), `MAPPING.json` 10 rows; ledger has 403
  statements, 120 experiments, 378 relations, 94 dependencies; **7 pass + 1 na** (`literature_pending` —
  no pending literature candidates), `can_close=true`, exit 0; H accepted (`documents.000000`).
- **Evidence notes**: the main proof is a **text proof**, reviewed and V-signed 3/3 (`pre_theorem`), not
  Lean-checked; Lean 4.7 machine-checked only Lemma 3.2 (`stmt:000165`, formal experiment `exp:500000`),
  and the exhaustion certificate (`stmt:000166`) is the same tier. The perfect closure is the endpoint of
  the initial run plus 收口/完美化 sessions, not one uninterrupted run. Two bookkeeping repairs made by
  the operator after agents stopped are disclosed in `docs/DEMO.md`.
- **Current-code caveat (2026-12-24)**: the `7 pass + 1 na`, `can_close=true`, exit 0 above is the
  **historical close** of 2026-12-17. Re-running `closing` on this exported workspace with today's code
  returns **fail (exit 1), 6/8 pass** (`acceptance_unmet`, `mapping_paper_mismatch`,
  `mapping_definition_uncovered`), because later gates are stricter; see `docs/DEMO.md` and the root README.
  The triangle export does reproduce pass with today's code.
- **Start here**: `out/package/main.pdf`, `out/package/MAPPING.json`, `out/report/000000-review.md`,
  `sessions/` and `runs/`.

## 2. `triangle/` — global triangle orientations, threshold k = n/2

- **Export of**: `projects/triangle` — the 2026-12-23 triangle run (a fresh, non-inherited workspace);
  this directory replaces the earlier 2026-12-20 `orientation-7` export and is byte-identical to the
  final `projects/triangle`.
- **Problem**: for a connected bridgeless k-regular graph `G` on `n` vertices, determine the threshold for
  a global triangle orientation (every vertex lies on a directed 3-cycle), both ordinary and strongly
  connected variants. Answer: **`k = n/2`**. The upper bound runs
  `stmt:000064 → 000065 → 000066 → 000067`; the lower bound is the three-family construction
  `stmt:000068`.
- **What the run did**: the initial run and five close rounds produced the 10-page paper; a later repair
  round fixed three real defects plus user-confirmed new defects and closed the workspace normally:
  - MAPPING's load-bearing definitions now point to new V-signed active concepts `stmt:000071`
    (oriented graph) and `stmt:000072` (regular graph) instead of abandoned `000002`/`000053`;
  - `stmt:000001` was reopened active and the pending sign on `F/f-proof-000006.md` was bound to it
    (signed-then-abandoned delivery risk cleared); residual block items `t-000294`/`t-000349`/`t-000350`
    were closed; new theorem `stmt:000073` (exhaustive experiment `exp:000009`, V-signed) is `c000007`;
  - canonical proofs for `stmt:000064..000068` are clean new F manuscripts (`F000009/14/13/12/16`,
    `proof_no=1`); MAPPING rows and `path_order` follow C report 000009 paper order;
  - H round-5 findings 000004/000005/000006 fixed (two proof-opening meta sentences removed,
    `def:sct` rewritten with unused macros removed, two natural `\ref`s added, ACCEPTANCE refreshed);
  - framework root fixes shipped: block-residue handoff closure, pending-sign/same-body registration,
    definition-provenance gate, D-1/D-4 dispatch, S-4 independent `no_longer_needed` necessity judgement
    (new `abandonnecessity.py`; prompt **p410 → p411**), F5/F7 closing-text fidelity, F8 experiment
    replacement chain; **F6 affects only old workspaces and was deliberately not repaired** per the user;
  - follow-ups: concept/definition rows now carry `File = main.tex` in the appendix;
    `MAPPING.json` records `lean_enabled` so `MAPPING.md` no longer drifts with the reader's Lean switch;
    M prompt **p411** tells M not to recklessly abandon real research to reduce pending, only duplicate
    labour may be dropped, and compute is ample so it should not fear spawning more subagents; and
    repair13 refreshed the appendix/PDF/ACCEPTANCE after those changes.
- **Final state (session `triangle-repair13`, 2026-12-23 16:01:41, exit 0)**: **10-page PDF, 253,786 B,
  sha `40a010ac47c5abe9da9900dca33069976936445bee515955b1303937f8ae288f`**; `main.tex` 39,941 B sha
  `06bc77f2…`; `MAPPING.json` 12 rows (7 definitions + 5 proofs), 7 definition rows `File=main.tex`;
  H **round 8 `成立`** (15:41:06) on main.tex sha `06bc77f2…`; `documents.000002` accepted; closing
  **7 pass + 1 na** (`load_bearing`), `can_close=true`, `failed=[]`, `unknowns=[]`, `machine_pass=false`
  (only because the `na` cell is not a pass), exit 0. Ledger: 74 statements (34 active / 40 abandoned),
  11 experiments (8 active / 3 voided), 44 dependencies, tasks 1235 (1233 done / 2 cancelled).
- **Evidence notes / residuals**: the main claims are V-signed text proofs (`pre_theorem`), not
  `grade=theorem` machine assertions — hence `load_bearing=na`; the exhaustive searches `exp:000008` and
  `exp:000009` carry V signatures. At the final closing: `statements_unsigned=2` (000065 and 000068,
  `unreadable` class, non-blocking) and `unsigned_manuscripts=4`; F6 old-workspace residual remains;
  **FC-27 human review is still required** for 8 protected files (2 reviewers) — a green B2 does not
  replace it. Full B2: **16,693 tests, exit 0 全绿** (`b2-20261223-143939`, HEAD `22a2c7b0`); afterwards
  only docs/demo export and paths changed.
- **Start here**: `out/package/main.pdf`, `out/package/MAPPING.json`, `out/package/ACCEPTANCE.md`,
  `out/report/000002-review.md`, `out/report/STATUS-20261223-1601.md`, `sessions/triangle-repair13.jsonl`
  and `docs/triangle-audit/REPAIR-ROUND-20261223.md`.

## Open the web UI for either demo

Nothing special to install or launch: it is the normal `agentflow` web command, with **the workspace root
set to the case directory inside `demo/`** (not to `demo/` itself). Run from the repository root
(`D:\Incubator`):

```bash
# pick a free port and print the URL as one JSON line (paste it into your browser)
python -m agentflow --root ./demo/my-research-6 serve web --port 0 --json
python -m agentflow --root ./demo/triangle serve web --port 0 --json

# or let the tool choose a port and open the browser for you
python -m agentflow --root ./demo/my-research-6 serve web --open
python -m agentflow --root ./demo/triangle serve web --open
```

On Windows PowerShell the same commands work with backslashes, e.g.:

```powershell
python -m agentflow --root .\demo\triangle serve web --port 0 --json
```

`--root` pins which exported workspace the UI opens; without it the CLI uses the current directory. Add
`--json` for one machine-readable line, `--open` to launch a browser (a plain `serve web` only prints the
URL). The
cases open on the same pages the operators used (project status, paper, ledger, review, run traces).
If you start the command from another directory, give an absolute path after `--root` instead.

## Other files

- `PAPER-WALKTHROUGH.pptx` — slide walkthrough of the work.
- `../docs/DEMO.md` — full demo guide (both cases, reviews, disclosed repairs, evidence strength,
  re-derive commands).
- `../docs/TRIANGLE-CLOSE-NOTES.md` and `../docs/triangle-audit/` — triangle close/audit trail
  (including `REPAIR-ROUND-20261223.md` and `FINAL-REPORT-REPAIR-ROUND.md`).
