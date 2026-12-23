# TRIANGLE close notes — audit disposition and open items (2026-12-23)

This note accompanies the `demo/orientation-7` export (workspace `projects/triangle`, session
`triangle-close5`, normal close 2026-12-23 04:00:51). It records what the operator-guided close changed,
what the four audit lanes found, and what is deliberately left for the user. The full working reports
and reproducible probes are in the checkout under `temp/pptrework/` (`audit-lane1-prompt.md`,
`audit-lane2-ownership.md`, `audit-lane3-dispatch.md`, `audit-lane4-repair.md`, `audit-synthesis.md`,
`rc-triangle-close-errors.md`).

## 1. What the close fixed (verified on the real machine and by tests)

- **Block-state evidence closing (root blocker).** Graceful stops flipped unfinished work items to
  `item_state=block`, which has no outgoing edge in the normal state machine. `obligations.reconcile`
  could not close them even when the evidence was complete (13 `v_sign_obligations` stayed open),
  while M's `ack` was refused (`obligation_needs_evidence`), `void_items` refused M-owned top-row
  items, and `wake_blocked` skipped an in-flight owner. `conductor._set_item` now allows
  `block → done` **only** for `by_evidence=True` framework closes; role-side `ack`/`void` and
  `item_move("block","done")` are unchanged. The first closing after this fix reconciled 46 blocked
  items (block 49→3), and the final run cleared the rest through the normal paths.
- **Work-void evidence for expired sign/register obligations.** `t-000719`/`t-000784` (signed F proofs
  whose target `stmt:000001` was abandoned `no_longer_needed`) were voided by M with the
  `[不再需要] withdrawn=stmt:... :: ...` three-tier work evidence. `closing` now reads that evidence:
  only when the named statements are genuinely abandoned with a parseable abandon marker does the
  item move to the existing `voided_after_sign` bucket (delivery risk, not a hard blocker); if the
  sign predates the abandonment it still lands in the hard `sign_after_abandon` bucket.
- **Responsibility face / old-instance adoption.** E can adopt an old `e-proof`/`e-num` manuscript and
  then read/update/void its `experiments` row; B/F can adopt same-family old drafts. The responsibility
  face is granted only by a real adoption record (chain `adopt`/`adopted_from` pointing at the old
  owner); it never lets the adopter rewrite `owner_*` cells (`row_owner_readonly`), and the row-scope
  read narrowing was restored. An automated script rewrite by the adopter voids superseded rows via
  the same responsibility check.
- **Prompt↔implementation alignment.** Five abandon tiers everywhere (four old tiers + new
  `no_longer_needed`, with `basis`/`why` required as implemented); B/E/F can adopt old same-family
  work; M's closing skill now teaches full-board triage, `board_open_count` only counts ledger board
  items (synthetic attack/search counts are separate; search items capped at 20), and the
  `[不再需要]` work-void evidence format; old `row_not_yours` vs `claim_not_yours` wording fixed;
  word-debt caps (M_policy, M_prompt, D_prompt/D_abandon_item, E prompt shrink) were kept without
  raising any cap, by compressing old duplicated text.
- **Tool/contract/freeze bookkeeping.** `conductor.board` default limit 200 and its pending note;
  `manuscripts.adopt_claim` / `verify.void_experiment` ability segments fit the 100-char budget;
  contract baseline amendments recorded per field; prompt version bumped p405→p407; prompt digests,
  agent/tool snapshots, F literal freeze, prompt-cache warm (both Lean tiers, real runs, default
  $0.10 cap), ROLE-GUIDE/SYSTEM docs, READING-MAP counts, repo-survey baseline and frozen pins were
  regenerated/updated through their documented paths.
- **Withdrawn before release:** the self-added `repair --supersede-exhaustion` maintenance command was
  removed entirely after the audit found self-supersession, fail-open guards and citation-protection
  defects. It is not part of the product or this export. The probe evidence remains in the audit
  report for anyone who later wants to design a hardened version.

## 2. Defects found by the audit and already fixed (small, evidence + test)

| lane | finding | disposition |
|---|---|---|
| ownership | `table_tools._rows` indent regression made E/G `table.list/count/search` bypass row narrowing | fixed; K11 tests green |
| ownership | auto-void of superseded rows ignored the adopter responsibility face | fixed; regression asserted |
| ownership | adopter could rewrite `owner_*` cells via `table.update` (permanent takeover) | fixed: `row_owner_readonly`; helper extracted to keep `table_update` 200 lines |
| dispatch | `_NON_NAMING_KEYS` missed real keys (`question_id`, `experiment_ids`, …); `problem_key` was an accidental bypass; bare `=`/`conj-` boundaries | fixed; D-3 `problem_key` naming is red again |
| prompt | old "四档" statements / wrong refusal code (`row_not_yours` for B/F drafts) / `board_open_count` overclaim / F-plan basis wording | fixed; anchors and probes updated to five tiers |
| repair | old `--supersede-exhaustion` defects (self-supersede, wrong citation field, fail-open, no tests) | command withdrawn (not current defects) |
| freeze/mechanics | stale golden snapshots, F literals, prompt digests, warm cache, ROLE-GUIDE, READING-MAP, repo-survey >200-line function, lint R009, contract amendments | all repaired through documented paths; B2 result below |

## 3. Open items — need the user's decision / human action (not silently changed)

1. **FC-27 human approval.** The close fixes touch 15 FC-27 protected files (auth-audit / eval-criteria / prover-bridge / schema-migration)
   (`agent_loop.py`, `closing.py`, `conductor.py`, `schema.py`, `secretary_statement_meta.py`, `specs/{b,b_sign_policy,d,e,f,m}.py`, `tools/{conductor_tools,manuscript_tools,table_tools,verify_tools}.py`).
   The repo gate reports `requires_human` with `required_approvals=2`; owner approval of this batch is
   not the same as the two-reviewer gate sign-off. A green B2 run does not replace human review.
2. **Bare six-digit ids in dispatch policy (D-1).** Conjecture, statement and experiment tables share
   the `000000` number range, so natural-language probes that merely mention a statement/experiment
   number (e.g. `（experiments 表 000001…` or `000004 = …`) can still be mistaken for a named
   conjecture. The safe policy fix (require conjecture context or exclude known statement/experiment
   numbers) changes the rule's scope; it was not made unilaterally. Two of four real-machine replay
   cases remain exposed.
3. **`summon_many` dispatch-policy blind spots (D-4).** The offline dispatch ledger drops
   `shape=summon_many` entries, and the runtime policy check only inspects `targets[]`; top-level
   `notify.body` / `why` mentions are not read. Expanding the detection surface is a new rule design.
4. **`no_longer_needed` semantic gate (S-4).** The code currently requires a non-empty `basis` for
   every `kind`; it does not semantically judge whether a `theorem` really is "no longer needed".
   Whether to restrict this tier to concepts/low-value statements or add an independent approval step
   is a policy decision.
5. **Voided experiment rows in some closing readings (F6, medium; old workspaces only).**
   `closing.numeric_citation_reading` → `run_evidence_reading`, `claims_supported_by_their_evidence`
   and `load_bearing._has_t3` do not consistently exclude `voided` experiments. Old workspaces
   `sylow-3`, `lp-ball-12`, `lp-ball-4` are affected; this triangle paper does not cite experiments, so
   its gate is unaffected. A uniform exclusion belongs in FC-27-protected `closing.py`;
   left for approval because it changes historical readings.
6. **Residual board items and delivery facts** (see demo README): 3 `block` items left for a human
   (t-000294, t-000349, t-000350); 2 `delivery_risk` items (signed F proofs whose statement was later
   abandoned `no_longer_needed`); 5 synthetic pending-attack conjectures; 7 targeted-only optimization
   candidates; 41 abandoned statements / 3 voided experiments; the two MAPPING definition rows
   (`stmt:000002`, `stmt:000053`) that point at abandoned, unsigned concepts — to be re-created and
   V-signed in a next run if signed ledger definitions are required.
7. **Low-severity leftovers**: `suspect_self_signed_retired` info text still suggests a cleanup script
   even when `signed_by` is already empty (F5); a few old "四档" labels remain in `closing.py`
   docstrings/comments while the runtime generates five keys (F7); `replaced_by_experiment_id` is not a
   structured column (only `voided_code_to` + `void_reason` carry the replacement, F8); `ACCEPTANCE.md`
   in the package is a historical 00:2x snapshot (see demo README).

## 4. Verification and export

- Full B2 (8 shards, `-ExpectedTests 16584`, run dir `agentflow/temp/b2/runs/b2-20261223-055041`):
  **PASS** — observed 16584, passed 16567, failed 0, errors 0, skipped 17; tree `pre == post` at
  HEAD `837856ae` (41 modified files, diff 180570 B; no tracked edits during the run). `run20`/`run21`
  had exposed 10 prompt/handbook/trace failures and then 2 stale READING-MAP counts; all were fixed
  through the product/tests (not by relaxing assertions) before this green run. New test files under
  `tests/` are ignored by `.gitignore:352` and were added with `git add -f`; count includes the new
  adoption/no-longer-needed, block-evidence closing, work-void evidence and D-3 `problem_key` tests.
- `noai_gate.py --git --since HEAD~1` still asks for two human reviewers on the protected files above;
  this is disclosed, not bypassed. Historical commits in this repository also touched protected files
  without that human sign-off.
- The demo directory is an export of `projects/triangle` at the normal close; the previous
  2026-12-20 `orientation-7` export remains in git history before the replacement commit.


## 5. Commit / verification pointers

- Code/tests/docs commit: `248d2aa3` (43 files, 882 insertions / 184 deletions).
- Demo export + README/audit commit: `c1b0ec8a`; pushed to `origin master` (`837856ae..c1b0ec8a`).
- Full B2 run22: 8 shards, expected 16584, observed 16584, passed 16567, failed 0, errors 0,
  skipped 17; run dir `agentflow/temp/b2/runs/b2-20261223-055041`; tree pre == post at HEAD `837856ae`.
- Audit working reports copied alongside this note under `audit/` for the committed evidence summary
  (`audit-lane1-prompt.md`, `audit-lane2-ownership.md`, `audit-lane3-dispatch.md`,
  `audit-lane4-repair.md`, `audit-synthesis.md`, `rc-triangle-close-errors.md`, `FINAL-REPORT.md`).


---

## 6. Repair round (2026-12-23, final close `triangle-repair11`)

All items in sections 1–3 that were later accepted by the user as real defects were repaired; see
[`audit/REPAIR-ROUND-20261223.md`](triangle-audit/REPAIR-ROUND-20261223.md) for the per-defect root causes,
evidence and final state, and [`README.md`](DEMO.md) for the current gate readings. The final close is
`triangle-repair11` (exit 0, `can_close=true`, `failed=[]`, 7 pass + 1 na, `machine_pass=false`). Old
close rounds and their notes above remain as history.


## 8. Repair13 maintenance close (2026-12-23 16:01, final)

After the p411 EN-note shortening the appendix was re-rendered (`mapping_paper_mismatch` cleared), PDF recompiled to 10 pages / 253,786 B / sha `40a010ac…`; ACCEPTANCE refreshed to 8,480 B (P3/P4/P6/P9/P11/欠账 from live ledger; H round 8 `成立` 15:41:06 replaces the old rejected snapshot); closing `can_close=true`, `failed=[]`, exit 0. `demo/orientation-7` is the final byte-identical export; `demo/` now contains only `my-research-6/`, `orientation-7/`, `PAPER-WALKTHROUGH.pptx`; docs moved to `docs/`. Details: `triangle-audit/REPAIR-ROUND-20261223.md` §9.
