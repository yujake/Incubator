# demo — a real run, exported file by file

One **real-machine run** produced by the `agentflow` system (product source: [`agentflow/`](../agentflow/README-PRODUCT.md)).

The case directory is a complete export of one run: the paper (LaTeX + PDF), the compile receipt,
the mapping table, the acceptance table, the closing report, the manuscripts, the ledger snapshots,
the session/step traces, and the code behind every number.

**Who reads it**: someone who wants to see what the system actually produces — and to open the same
web UI the operators used — before installing anything.

| dir | problem | paper | closing gate | spend / wall clock |
|---|---|---|---|---|
| [`my-research-6`](my-research-6/) | Short directed cycles in orientations of regular graphs: the threshold for `p(G)=3`; exact `g(n)` (the paper determines `g(n)` for all `n` and `f(n,k)` when `k>n/2`) | `my-research-6/out/package/main.tex` · `main.pdf` (242,998 B) | eight cells: 6 pass + 2 `na`; `can_close=true`, exit `0` | $2.41 USD of a $20 cap / 4 h 07 min |

The run closed the way the gate is meant to close: no cell failed, `can_close=true`, an exit of `0`,
and the conductor's final message delivered. `load_bearing` and `literature_pending` are `na`
(there is no machine-checked claim and no pending literature — `na` is not counted in the gate's
denominator).

## Open the web UI for the demo

There is nothing special to install or launch: it is the normal command, with **the workspace root set
to the case directory inside `demo/`** (not to `demo/` itself).

Run these from the **repository root** (the folder that contains `demo/` and `agentflow/`);
every path below is relative, so the case can be moved or renamed without editing a command.

```bash
# pick a free port and print the URL as one JSON line
python -m agentflow --root ./demo/my-research-6 web --port 0 --json --allow-writes

# same case, let the tool choose and open the browser
python -m agentflow --root ./demo/my-research-6 web --open

# from inside the demo folder itself (no path needed)
cd demo/my-research-6
python -m agentflow --root . web --port 0 --json --allow-writes
```

On Linux/macOS the same commands work (`./demo/my-research-6`). The workspace itself stores only
relative paths, so moving or renaming the folder does not change any of its readings — see
"Re-derive the gate" below.

Notes:

- `--allow-writes` turns on the write surfaces (start a run, interject, answer, stop, edit settings).
  Omit it for a read-only UI: every panel still renders.
- `--port 0` asks the OS for a free port and prints the exact URL.
- **Do not use `demo/` as the root** — the case is an independent workspace with its own `data/`,
  `sessions/`, `out/`, …; `demo/` is only the container.
- To read the artifacts you need no server at all: `out/package/main.pdf` is the paper,
  `out/report/STATUS-20261216-0331.md` is the closing status report, and `out/package/MAPPING.json`
  links every theorem in the paper to its ledger row, proof manuscript, body sha, and verifier
  verdict.
- `PAPER-WALKTHROUGH.pptx` (in this folder, not inside the workspace) is a slide deck that explains
  the paper: what problem it solves, the main results, and — with pictures and small examples rather
  than formulas — why the proof works.

## What is in the case

```
out/package/main.tex | main.pdf        the paper (theorems with proofs; Appendix A holds the mapping table)
out/package/MAPPING.json               paper theorem ↔ ledger statement ↔ proof manuscript ↔ body sha ↔ V verdict
out/package/mapping-appendix.tex       Appendix A, rendered from MAPPING.json (only one renderer)
out/package/ACCEPTANCE-TARGETS.json    machine-checkable acceptance targets (one row per claim)
out/package/COMPILE-RECEIPT.json       tex_sha256 of the source that produced the PDF (byte-exact)
out/package/LIT.md                     the literature actually cited
out/report/STATUS-20261216-0331.md     the closing status report (the eight gate cells, readings, counts)
out/report/000000-review.md            the reviewer's report on the paper
out/report/h-review-ledger.jsonl       the reviewer's round-by-round verdicts (sha-pinned)
manuscripts/<role>/…                   proofs and research notes, numbered per role
work/<role>/…                          drafts and experiment notes (e.g. e-num-000002.md)
data/                                  ledger snapshots (statements, experiments, literature, tasks …) + events.jsonl
sessions/ · runs/ · out/steps/         step-by-step traces (who did what, when, at what cost)
verifications/ · out/vsigns/           per-statement verdicts and the signed envelopes
code/                                  scripts that produced every number in the paper
library/                               registered shelf: one directory per literature entry
```

## How the paper was reviewed

The reviewer role (H) reads `out/package/main.tex` itself. Each verdict is pinned to the **byte sha
of the paper body**: if the authoring role (G) edits the paper afterwards, the verdict goes stale and
the paper counts as unreviewed until a new review lands.

- G dispatches H (the producing role sends its own paper to review), just as a proof manuscript is
  sent to the verifier (V) by its author — the conductor does not do that on its behalf.
- This run took **10 review rounds**. Each round recorded a verdict in
  `out/report/h-review-ledger.jsonl`; the findings are in `data/review_findings.json`
  (18 rows: 12 fixed, 5 superseded, 1 `wontfix`).
- The closing acceptance of the paper is `documents.000000`: `status=accepted`, `review_rounds=10`,
  `review_verdict=成立` (holds), and `reviewed_paper_sha256` equals the sha of the current
  `main.tex` — the delivered version is the reviewed version.
- G revised the paper between rounds (the sha changed), re-rendered the mapping appendix through its
  one writer, and re-submitted to H after each change.

## What is in the export (in full)

The case is a **complete copy** of the run's workspace — nothing was cherry-picked:

- `data/`, `sessions/`, `runs/`, `out/` (every subdirectory), `manuscripts/`, `work/`,
  `verifications/`, `notes/`, `reference/`, plus the workspace-root files (`RELIABLE-REFERENCES.json`,
  `ARTIFACTS.jsonl`, `AGENT-PROFILES.md`, `budget.json`, …).
- `library/` and toolchain caches (`.miktex/`, `__pycache__/`, `.locks/`) are included as-is too, so the
  directory can be opened and inspected without re-fetching anything. If this repository is ever made
  public, revisit `library/` first: it holds third-party PDFs.
- `demo/** -text` in the root `.gitattributes` keeps every byte as-is on checkout, so
  `COMPILE-RECEIPT.json:tex_sha256` still matches `main.tex` after a clone.

Verification: the export was checked file by file against the source workspace — same file count
(911), same sizes, same byte total (97.7 MB) — and the same sha256 for the paper, the PDF, the mapping
table, the compile receipt, the closing report, and the ledger snapshots.

## Where this workspace came from

`my-research-6` is a **fresh workspace inherited from `my-research-4`** (`init --inherit-from`): the
inheritance copies the cited literature, statements and manuscripts, and — by the current rule — only
those exhaustive-proof experiment rows whose backing by a verifier signature is real. Of 178
experiment rows in the source, 119 were inherited; the 59 proof rows without a genuine verifier
signature were left behind (34 had a "defective" verdict and 25 had never been reviewed). That is why
this run starts with no unreviewed proof claims blocking it.

The run produced the paper in this workspace from the inherited ledger:

- **402 statements** (376 concepts, 17 theorems, 7 lemmas, 1 corollary, 1 example), **119
  experiments**, **378 relations**, **87 dependencies**;
- **1 paper document** (`documents.000000`), 11 rows in the mapping table;
- **$2.41** spent of a $20 budget, wall clock **2026-12-15 23:24 → 2026-12-16 03:31** (Asia/Shanghai).

## Evidence strength (read this before quoting a paper)

- No Lean toolchain was attached to this run, so nothing is machine-checked. The claims are at most
  `proof_review` (a proof read line by line by the verifier role) or `cross_check` (numerical
  cross-validation); the paper states its own levels.
- Every one of the 3 corollary/proposition/lemma environments in the paper states what it follows
  from (a `\ref` to an earlier environment, or "first given here"); the ledger/environment pair was
  checked by the mapping gate (`mapping.env_basis`: 3 targets, 0 problematic).
- The closing gate's `load_bearing` cell is `na` because the paper has **no theorem-grade claim**
  (nothing was formalised and no claim was raised to the top evidence level); this is recorded, not
  hidden.
- The exhaustive-search experiments that were inherited are exactly the ones carrying a verifier
  signature; the rest stayed in the source workspace.

## Re-derive the gate

```bash
# from the repository root (all relative paths)
python -m agentflow --root ./demo/my-research-6 closing \
  --project-dir . --sid 2026-12-15 --cap-usd 20 \
  --goal "成文交付" --goal-met --no-index
```

`--project-dir` is resolved against `--root`, so `.` means "the same workspace".
The two goal flags are the conductor's own judgement (`m_says_done`); without them the gate
correctly reads `unknown`. The recorded closing run at 2026-12-16 03:31 is in
`out/report/STATUS-20261216-0331.md`.

**Relocatable.** Every path used to locate files inside the workspace is relative to the workspace
root (`data/*.json`, `out/package/*`, `manuscripts/*`, `verifications/*`, …). The only absolute
strings that remain are historical records — `sessions/`, `runs/`, `out/steps/`, task texts, the
`inherit_origin` / source-workspace provenance fields, clock bookkeeping and compile logs — and
nothing reads them back to find a file. Checked by renaming the whole folder to a different path and
re-running `closing` (pass, exit 0), `verify`, `stats`, `repair --selfheal --dry-run` and `doctor`:
same readings as in place.
