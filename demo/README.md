# demo — real runs, exported file by file

Two **real-machine runs** produced by the `agentflow` system (product source: [`agentflow/`](../agentflow/README-PRODUCT.md)).
Each case directory is a complete export of a real workspace:

- `my-research-6` — export of `projects/my-research-7` (the folder name is kept for continuity; see its files and git history for the earlier case).
- `orientation-7` — **now the export of `projects/orientation-10`** (the 2026-12-22 run described below). The directory name is kept because existing links/commands point at `demo/orientation-7`; its contents are O10. The old O7 export is preserved in git history (`4b94adda`) and in the operator backup `temp/pptrework/demo-orientation-7.pre-o10/` (plus the earlier `demo-orientation-7.pre-o9/`).

| dir | problem | paper | closing gate | spend / wall clock |
|---|---|---|---|---|
| [`my-research-6`](my-research-6/) | Short directed cycles in orientations of regular graphs (earlier export) | see its own files/history | earlier run | — |
| [`orientation-7`](orientation-7/) | **Four extremal parameters for triangle orientations of regular graphs** (O10) | 16 pages; `out/package/main.pdf` | **pass, exit 0; 7 pass + 1 na (`load_bearing`); can_close=true; blockers 0; retire clean; programs stopped** | **$5.8944 / $30**; **7 h 07 min** (01:39:27 → 08:46:54) |

There is nothing special to install or launch: it is the normal command, with **the workspace root set
to the case directory inside `demo/`** (not to `demo/` itself). Run these from the repository root:

```powershell
python -m agentflow --root ./demo/orientation-7 serve --port 0
```

`serve` opens the same Web UI the operator used. The exported workspace is a **stopped snapshot**:
no live agent process, no running experiment; `sessions/`, `runs/` and `out/` carry the traces.

## What is in `demo/orientation-7` (O10 export)

| path | what it is |
|---|---|
| `out/package/main.tex` · `main.pdf` | *Four extremal parameters for triangle orientations of regular graphs* — 16 pages, 5 `\bibitem`s; `main.tex` 14,940 B, sha256 `e9af561b0525e629…`; `COMPILE-RECEIPT.json` pages=16, tex sha = current, pdf sha256 `8f8bf34545916f48…` (291,580 B), exit_codes [0,0] |
| `out/package/MAPPING.json` · `MAPPING.md` · `mapping-appendix.tex` | 25 rows, problems **0** (8 `mapping_two_pointer_split` handled in the rendering by `stmt:NNNNNN#p<canonical>` + proof_no sync; ledger untouched); MAPPING/附录 is the only home of ledger references, per the 2026-12-21 口径 |
| `out/package/ACCEPTANCE-TARGETS.json` · `ACCEPTANCE.md` | acceptance **pass**; `out/report/ASSET-BASIS.json` sufficient=true |
| `data/` | `statements` 101 (20 theorem / 4 lemma / 72 concept / 3 proposition / 1 corollary / 1 conjecture; 99 active, 1 abandoned, 1 pending_definition), `experiments` 31 (28 conclusive), `literature` 23, `dependencies` 45, `relations` 69 rows (M final counts 64 in use), `documents` 2, `review_findings` 6 (all fixed), `research_questions` 3 (all answered) |
| `out/vsigns/` · `verifications/` · `manuscripts/` | V signs, review ledgers and proof manuscripts (B/E/F families) |
| `sessions/` · `runs/` · `out/tasks/` | full event traces, per-run params/results/checkpoints; `data/tasks.json` has 305 rows (296 done, 9 pending at stop; none running) |
| `index/run-index.json` | derived run index, same convention as the earlier demo export |

## Where O10 came from (and why it replaced the O9 export)

- O9 (`projects/orientation-9`) stopped at 01:26:53 with **exit 5 `final_refused`**: H round 16 had
  accepted the paper (`0 open` findings) but `documents.review_verdict` stayed at the round-10
  negative value「有毛病」; the cause was `review_tools._set_doc_status` returning early when
  `status` was already `accepted` and the derived status was unchanged — skipping the review-axis
  write from `review.verify_fixes`. Root cause, fix and red→green regression are recorded in
  `temp/pptrework/rc-review-verdict.md`; fix commit `8b18ef43`; full B2 `16557/16557` green
  (`temp/b2/runs/b2-20261222-022123/report.md`).
- **O10 is the clean re-send after that fix**: inherited from O9 with `--preserve-ids`; triage kept
  **37 statements** (18 theorem / 4 lemma / 3 proposition / 12 concept), 28 experiments, 18 literature,
  31 dependencies, 385 files; `documents/review_findings/tasks/conjectures` were empty, no paper,
  no `manuscripts/G`, no `sessions`/`runs`. The same TASK was reused verbatim (526 B,
  sha256 `f130199ead056f12…`; all 9 referenced `stmt:` IDs present).
- O10 ran once on prompt p403 / fixed code: **01:39:27 → 08:46:54** (7 h 07 min), spend **$5.8944**.
  No hand edits to O10's paper or data during the run; post-stop operations are only
  `rebuild-run-index` and this byte-identical copy.

## Gate, review, and honest residuals

- The review-axis fix worked in the real run: `documents.000001` (kind=paper) is **accepted**,
  `review_rounds=4`, **`review_verdict=成立`**, `reviewed_at=2026-12-22T06:32:49+08:00`,
  `reviewed_paper_sha256=e9af561b0525…` = current `main.tex`. H round 1 raised 6 findings
  (2 error + 4 warning); G fixed all 6 (`6 fixed, 0 open`), recompiled, re-reviewed → accepted.
- `conductor.closing` at 08:46:07: **pass / exit 0**, `can_close=true`, `closable=true`,
  **7/8 pass + 1 na (`load_bearing` — no `grade=theorem` paper claim; not counted in the denominator)**,
  `failed=[]`, `unknowns=[]`, blocker_count=0, `m_says_done=true`, retire clean, programs stopped.
  M `stop_reason=final` at 08:46:54; wrapper exit **0**.
- **Residual readings kept as-is (reported, non-blocking):**
  - 9 pending tasks at stop: 8 B `tier@…` obligations (`t-000019`–`t-000025`, `t-000234`) and
    1 E `manuscript-orphan@manuscripts/E/e-num-000017.md` (`t-000101`); 0 running.
  - `statements_unsigned×5` (`000000`, `000012`, `000018`, `000019`, `000021`): V signs recompute on
    disk (`signed_pending_filing`, incl. 000021 够票未落签), but the sign gate for 000000/000012
    returned `sign_reading_unreadable` by path1 sha and 000019 hit `ledger_missing`
    (`verifications/000004.jsonl` absent); B tried twice and was refused → framework-side block,
    recorded as M's `cannot`; closing noted a `verdict_conflict` while machine `can_close` stayed true.
  - other non-blocking readings: `manuscript_unsigned×167`, 2/42 child outputs untreated,
    15 roster problems; `research_questions` all answered; C proof-chain checks (7 load-bearing
    statements, dependencies all closed, 0 dangling, suggestions empty).
  - structural audit `verify_all` still reports 41 errors: 29 `task_depth_discontinuous`
    (legacy task history), 9 `bits_proof_without_evidence` (concept rows whose proof process is in
    evidence, proof_text empty), 3 `statement_manuscript_missing`; closing's eight cells did not use
    these as blockers. They are disclosed rather than hand-cleaned.
- This is a **normal, machine-passing close** (exit 0, no fail/unknown cells, 0 blockers), with the
  residuals above explicitly disclosed — unlike the O9 export, which was replaced/withheld.
