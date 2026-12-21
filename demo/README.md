# demo — real runs, exported file by file

Two **real-machine runs** produced by the `agentflow` system (product source: [`agentflow/`](../agentflow/README-PRODUCT.md)).
Each case directory is a complete export of a real workspace:

- `my-research-6` — export of `projects/my-research-7` (the folder name is kept for continuity with earlier links and commands; see git history `4b94adda^` and prior revisions of this README for its long-form notes).
- `orientation-7` — **now the export of `projects/orientation-9`** (the 2026-12-21/22 run described below). The directory name is kept because existing links/commands point at `demo/orientation-7`; its contents are O9, not the earlier O7 run. The old O7 export is preserved in the repository history (`4b94adda`) and in the operator backup `temp/pptrework/demo-orientation-7.pre-o9/`.

| dir | problem | paper | closing gate | spend / wall clock |
|---|---|---|---|---|
| [`my-research-6`](my-research-6/) | Short directed cycles in orientations of regular graphs (earlier export) | see its own files/history | earlier run | — |
| [`orientation-7`](orientation-7/) | **Four Extremal Problems for Triangle Orientations and $K_3$-Factors of Regular Graphs** (O9) | 12 pages; `out/package/main.pdf` | **7 pass + 1 na; blocker = `review_verdict`; M `final_refused` exit 5** | **$5.977 / $30**; **8 h 02 min** (17:24:53 → 01:26:53, two legs) |

There is nothing special to install or launch: it is the normal command, with **the workspace root set
to the case directory inside `demo/`** (not to `demo/` itself). Run these from the repository root:

```powershell
python -m agentflow --root ./demo/orientation-7 serve --port 0
```

`serve` opens the same Web UI the operator used. The exported workspace is a **stopped snapshot**:
no live agent process, no running experiment; `sessions/`, `runs/` and `out/` carry the traces.

## What is in `demo/orientation-7` (O9 export)

| path | what it is |
|---|---|
| `out/package/main.tex` · `main.pdf` | *Four Extremal Problems for Triangle Orientations and $K_3$-Factors of Regular Graphs* — 12 pages, 18 `\bibitem`s; `main.tex` 7,995 B, sha256 `c331c137c53931b8…`; `COMPILE-RECEIPT.json` pages=12, tex sha = current, pdf sha `6f2c24b6d21740e0…` |
| `out/package/MAPPING.json` · `MAPPING.md` · `mapping-appendix.tex` | 23 rows; the MAPPING/附录 is the only home of ledger references (`stmt:` / `exp:` / `rel:` / `lit:`), per the 2026-12-21 口径 |
| `out/package/ACCEPTANCE-TARGETS.json` · `ACCEPTANCE.md` | research-chain acceptance table (na rows carry reasons) |
| `data/` | `statements` 93 (18 theorem / 4 lemma / 68 concept / 3 proposition; 90 active, 3 abandoned), `experiments` 28, `literature` 18, `dependencies` 46, `relations` 69, `conjectures` 7, `documents` 2, `review_findings` 17 (14 fixed, 3 wontfix, 0 open) |
| `out/vsigns/` · `verifications/` · `manuscripts/` | V signs, review ledgers and proof manuscripts (F/B/E families) |
| `sessions/` · `runs/` · `out/tasks/` | full event traces, per-run params/results/checkpoints; `data/tasks.json` has 504 rows (0 running; 73 pending at stop) |
| `index/run-index.json` | post-stop derived run index (`agentflow project --workspace … rebuild-run-index`), same as the O7 export convention |

## Where O9 came from

- `TASK.txt` (user-revised, 526 bytes, sha256 `f130199ead056f12…`): the four extremal thresholds
  `T_强/T_弱/K_min^强/K_min^弱`; core assets listed; missing definitions to be authored.
- Fresh workspace inherited from `orientation-7` with `--preserve-ids` on repaired inheritance code:
  25 statements (17 theorem / 4 lemma / 1 proposition / 3 concept), no paper/documents/findings,
  0 tasks, no `out/package`; old high proof-number aliases were fixed before this export.
- Run legs: first leg 17:24:53 → 22:57:07 (stopped to load the MAPPING-only and orphan-lifecycle fixes);
  resumed 22:59 on prompt p403 / the fixed code → stopped 01:26:53. Total wall clock 8 h 02 min.
- Spend $5.977 of $30. All TASK/work is from the real run; no hand edits to the paper or data were made
  while exporting. The only post-stop operations are: forced-stop backlog reconciliation, `rebuild-run-index`,
  and this copy (1,122 files byte-identical to the source; runtime `code/exp/__pycache__` excluded).

## Gate, review, and the honest caveats

- `conductor.closing` at 01:25:42: **7/8 pass + 1 na** (`load_bearing`), `m_says_done=true`,
  `retire=干净`, `programs=已停`; **blocker = `review_verdict`**; `can_close=false`.
- H round 16 (`t-000501`, board `t-000502`): verdict **成立 / accepted** on `main.tex`
  sha `c331c137c53931b8…`; `review_findings`: 14 fixed, 3 wontfix, **0 open**.
- **Why M still ended `final_refused` (exit 5):** `data/documents.json` `doc:000000` has
  `status=accepted`, `review_rounds=16`, but its `review_verdict` field remained the previous-round
  string `有毛病` (`reviewed_at` 00:00:40). Both write paths G/H tried to correct that field were refused
  by structural gates; M reported it truthfully in its final instead of claiming a clean close.
  This export keeps the real state (the stale field is not hand-fixed).
- Residuals kept as-is: 73 pending tasks at stop (M 53 `selfheal:concept-proof@…` for inherited concepts,
  B 8, D 3, A 4, C 5; 11 of them pending `manuscript-orphan@…` notices); 3 wontfix findings are the old
  `% Ledger anchors` / `Ledger rows` comment-or-row issues (000002/000012/000014); `documents.open_problems`
  still lists two old items (V signature for `stmt:000012`; dependency edges for `stmt:000024/000026`).
- The paper itself is **not** a clean accepted delivery of record: it is the latest real run, with
  H round-16 accepted text, a stale documents field, and the residuals above disclosed.
