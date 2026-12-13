# -*- coding: utf-8 -*-
"""判据：`reviewed_by*` 的第一等身份是（稿路径, 正文 sha），不是只有 sha。

## 病态现场（真机 18 行 V 台账里 7 行指错稿）

- 000069 / 000032：`reviewed_by` 指的是 F 副本那一签，而这一条命题登记的稿是
  B 洗出来的另一份（同一段正文、另一个文件）；
- 000094 / 000095：签盖在 E 的穷举报告 `out/experiments/<号>/exhaustion.md` 上，
  而登记稿是 `e-proof-…`；
- 根因（`agentflow/temp/pin-reviewed-by/REPORT.md`）：唯一写点
  `vsigns._apply_review_to_bits` 的键集只有"证明号 + 正文 sha"，上游三条认签路各
  丢一次路径（`_claim_pending_sign` 没有 path 形参、`_reading_with_credential` 的
  目标稿可以由签自己填、`bind_pending_claim` 按 sha 反查）。

## 这一份钉什么

| # | 判据 | 钉住的东西 |
|---|---|---|
| a | 签盖在另一份稿上（同一段正文、另一个路径）⇒ 第 3 位不写；同一份稿 ⇒ 写，且位上记着那条路径 | 写点 `_apply_review_to_bits` 的写前核 + `reviewed_by.manuscript` |
| a2 | 新建登记（pending 档）：pending 行的载体与这一笔要登记的稿不是同一个路径 ⇒ 不认领 | `_claim_pending_sign` 拿到了路径并用了它 |
| b | 同裸号不同族（`f-proof-000005` vs `e-num-000005`）⇒ 不许互认 | 稿身份 =（族, 稿号） |
| c | pending 清账时路径不符 ⇒ 不认领，台账一个字节不动 | `bind_pending_claim` 的路径核 |
| d | 反真空：把写前的核 / 族比较 / 路径核分别摘掉 ⇒ a / b / c 当场红 | 三条绿各自来自那一行判据 |

全部 tmp 工作区，不读写 `projects/`。
"""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import evidencebits as EB  # noqa: E402
from agentflow import verifications as VR  # noqa: E402
from agentflow import vsigns as VS  # noqa: E402
from agentflow.agent_b import register_statement as RS  # noqa: E402

BODY = "1. 由定义直接得到。\n2. 由 1 得结论。"
OTHER = "1. 另一段正文（不同的 sha）。\n2. 结论。"
SID = "000069"
SIGNED_REL = "manuscripts/F/f-proof-000001.md"
ASKED_REL = "manuscripts/B/b-proof-000014.md"
TS = "2026-12-09T09:00:00+08:00"
CALL = "call-identity"
OK = {"verdict": "成立", "why": "逐步核过，没有缺陷"}
CLEAN = {"checked": True, "axis": "clean", "decision": "没问题",
         "reason": "夹具：秘书判 clean"}


# ------------------------------------------------------------------ 夹具

def _manuscript(root: pathlib.Path, rel: str, body: str) -> str:
    text = ("# 证明手稿（夹具）\n\n## 命题\n\n夹具命题。\n\n"
            f"## 证明\n\n{body}\n\n## 依赖\n\n"
            "| 引用 | 命题号 | 用在哪一步 |\n|---|---|---|\n")
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return VS._sign_sha(VS.manuscript_proof_body(text))


def _stage(root: pathlib.Path, *, signed_rel: str) -> tuple[str, str]:
    """两份稿（同一段正文）+ 一本 3/3 的在册台账 + 一份签文件。

    签文件里 `artifact_path` 是 `signed_rel`（V 实际盖的那一份）；返回
    `(正文 sha, 台账锚点)`。台账锚点行也记 `manuscript=signed_rel`。
    """
    sha = _manuscript(root, signed_rel, BODY)
    _manuscript(root, ASKED_REL, BODY)
    (root / "verifications").mkdir(parents=True, exist_ok=True)
    rows = [{"verification_id": f"v-{n:06d}", "statement_id": SID, "stmt_id": SID,
             "proof_no": 1, "proof_sha256": sha, "verdict": "成立",
             "secretary_judge": dict(CLEAN), "findings": [],
             "defect_step": None, "unresolved_errors": 0, "at": TS,
             "review_call": CALL, "review_pass": n, "manuscript": signed_rel}
            for n in (1, 2, 3)]
    ledger = f"verifications/{SID}.jsonl"
    (root / ledger).write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8")
    passes = [{"verification_id": r["verification_id"], "at": r["at"],
               "proof_sha256": sha, "review_call": CALL,
               "review_pass": r["review_pass"]} for r in rows]
    got = VS.issue(root, artifact_sha=sha, streak=len(rows), need=len(rows),
                   artifact_path=signed_rel,
                   ledger=f"{ledger}#{rows[-1]['verification_id']}",
                   statement_id=SID, proof_no=1, passes=passes, at=TS,
                   by="secretary:B")
    assert got.get("written") is True or got.get("idempotent") is True, got
    return sha, f"{ledger}#{rows[-1]['verification_id']}"


def _bits(sha: str) -> dict:
    return EB.bits_of(origin="own_result", proof=True, proof_process=BODY,
                      kind="conjecture")


def _per_path_row(root: pathlib.Path, ask: str) -> None:
    """命题行：`manuscripts["1"]` 记着这一条命题登记的那一份稿。"""
    (root / "data").mkdir(parents=True, exist_ok=True)
    row = {"stmt_id": SID, "kind": "conjecture", "status": "active",
           "label": "夹具", "statement_full": "夹具命题。", "proof_text": BODY,
           "manuscripts": {"1": ask}}
    (root / "data" / "statements.json").write_text(
        json.dumps({"schema_version": 2, "rows": [row]}, ensure_ascii=False,
                   indent=2) + "\n",
        encoding="utf-8")


# ================================================================== a 写位不写
def test_a_a_sign_on_another_copy_does_not_write_the_bit(tmp_path) -> None:
    """a：签盖的是另一份稿（正文 sha 相同）⇒ 第 3 位不写。"""
    root = tmp_path / "ws"
    sha, ledger = _stage(root, signed_rel=SIGNED_REL)
    _per_path_row(root, ASKED_REL)
    bits = _bits(sha)

    got_bits, reading = VS.bits_after_sign(
        bits, root=root, proof_text=BODY, statement_id=SID, proof_no=1,
        kind="conjecture", store=None, manuscript_path=ASKED_REL)

    assert reading.get("applied") is not True, reading
    assert dict(got_bits.get("evidence") or {}).get("reviewed_by") in (None, {}), (
        "签盖在别条命题的稿上，第 3 位却写进去了", got_bits.get("evidence"))
    assert bool(got_bits.get("reviewed")) is False, got_bits

    # 写点自己也得挡（不靠 `sign_reading` 那一层的结论）：直接喂两个不同的稿路径。
    new, gate = VS._apply_review_to_bits(
        bits, verification_id="v-000003", evidence=ledger, findings=[],
        verdict="成立", proof_no=1, sha=sha, kind="conjecture",
        manuscript_path=ASKED_REL, sign_manuscript_path=SIGNED_REL)
    assert gate.get("applied") is False, gate
    assert gate.get("code") == VS.SIGN_MANUSCRIPT_MISMATCH, gate
    assert SIGNED_REL in str(gate.get("why") or "") and ASKED_REL in str(
        gate.get("why") or ""), gate
    assert dict(new.get("evidence") or {}).get("reviewed_by") in (None, {}), new


def test_a_negative_control_the_same_copy_still_writes_and_records_the_path(
        tmp_path) -> None:
    """a 的负控：路径与 sha 都对得上 ⇒ 写，且 `reviewed_by.manuscript` 记那条路径。"""
    root = tmp_path / "ws"
    sha, ledger = _stage(root, signed_rel=ASKED_REL)
    _per_path_row(root, ASKED_REL)
    bits = _bits(sha)

    got_bits, reading = VS.bits_after_sign(
        bits, root=root, proof_text=BODY, statement_id=SID, proof_no=1,
        kind="conjecture", store=None, manuscript_path=ASKED_REL)

    assert reading.get("applied") is True, reading
    assert bool(got_bits.get("reviewed")) is True, got_bits
    by = dict(dict(got_bits.get("evidence") or {}).get("reviewed_by") or {})
    assert by.get("manuscript") == ASKED_REL, by
    assert by.get("manuscript_checked") is True, by
    assert str(by.get("proof_sha256") or "") == sha, by
    assert ledger in str(by.get("evidence") or ""), by


# ================================================================== a2 pending 档
def _pending(root: pathlib.Path, *, carrier: str, proof_text: str = BODY) -> None:
    VR.record_pending_sign(
        root, proof_text=proof_text, verdict=dict(OK), object_path=carrier,
        secretary_judge=dict(CLEAN), review_call=CALL, review_pass=1, at=TS, manuscript="", legacy_inline=True)


def test_a2_a_pending_carrier_that_is_not_the_registered_copy_is_not_claimed(
        tmp_path) -> None:
    """a2：新建登记时，pending 行的载体与这一笔要登记的稿不是同一个路径 ⇒ 不认领。"""
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    _manuscript(root, SIGNED_REL, BODY)
    _manuscript(root, ASKED_REL, BODY)
    _pending(root, carrier=SIGNED_REL)
    bits = _bits(VR.text_sha(BODY))

    got_bits, reading = VS.bits_after_sign(
        bits, root=root, proof_text=BODY, statement_id="", proof_no=1,
        kind="conjecture", store=None, manuscript_path=ASKED_REL)

    assert reading.get("applied") is not True, reading
    assert bool(got_bits.get("reviewed")) is False, got_bits
    assert SIGNED_REL in str(reading.get("why") or ""), reading
    # 负控：载体就是这一笔要登记的那一份 ⇒ 认领，位上记那条路径。
    root2 = tmp_path / "ws2"
    root2.mkdir(parents=True, exist_ok=True)
    _manuscript(root2, ASKED_REL, BODY)
    _pending(root2, carrier=ASKED_REL)
    got2, reading2 = VS.bits_after_sign(
        _bits(VR.text_sha(BODY)), root=root2, proof_text=BODY, statement_id="",
        proof_no=1, kind="conjecture", store=None, manuscript_path=ASKED_REL)
    assert reading2.get("applied") is True, reading2
    by2 = dict(dict(got2.get("evidence") or {}).get("reviewed_by") or {})
    assert by2.get("manuscript") == ASKED_REL, by2


# ================================================================== b 稿身份（族, 号）
def test_b_the_same_bare_number_in_another_family_is_not_this_rows_manuscript() -> None:
    """b：`f-proof-000005` 与 `e-num-000005` 的裸号相同 ⇒ 不许互认。"""
    other = RS._manuscript_is_own(
        manuscript_path="manuscripts/F/f-proof-000005.md",
        stmt_id_now="000065", row_manuscript_id="000005",
        row_manuscript_family="e-num")
    assert other is False, "别族同号的稿被认成自己的（裸号比较回来了）"
    same = RS._manuscript_is_own(
        manuscript_path="manuscripts/F/f-proof-000005.md",
        stmt_id_now="000065", row_manuscript_id="000005",
        row_manuscript_family="f-proof")
    assert same is True, "同族同号的反面：这一份本来就是自己的稿"
    # 反向（b-proof 与 f-proof 同号）同样互不认。
    assert RS._manuscript_is_own(
        manuscript_path="manuscripts/B/b-proof-000005.md",
        stmt_id_now="000005", row_manuscript_id="000005",
        row_manuscript_family="f-proof") is False
    # 行上记着的逐路径稿就是它 ⇒ 逐字命中最强（比（族, 号）更硬）。
    assert RS._manuscript_is_own(
        manuscript_path="manuscripts/B/b-proof-000005.md",
        stmt_id_now="000005", row_manuscript_id="000005",
        row_manuscript_family="f-proof",
        row_manuscripts=["manuscripts/B/b-proof-000005.md"]) is True


# ================================================================== c pending 清账
def _pending_file(root: pathlib.Path, carrier: str) -> tuple[str, str, str]:
    """落一行 pending 台账，返回 `(相对台账, verification_id, 正文 sha)`。"""
    _pending(root, carrier=carrier)
    sha = VR.text_sha(BODY)
    path = VR.pending_ledger_path(root, VR.pending_ledger_key(
        {"proof_sha256": sha, "object_path": carrier}))
    rows, problems = VR.JF.read_jsonl(path)
    assert problems == [], problems
    rel = path.relative_to(root).as_posix()
    return rel, str(rows[-1]["verification_id"]), sha


def test_c_settling_a_pending_sign_on_another_copy_is_refused(tmp_path) -> None:
    """c：清账时路径不符 ⇒ 不认领，台账行一个字节不动。"""
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    rel, vid, sha = _pending_file(root, SIGNED_REL)
    before = (root / rel).read_bytes()
    claim = {"ledger": f"{rel}#{vid}", "verification_id": vid,
             "proof_sha256": sha, "object_sha256": ""}

    got = VS.bind_pending_claim(root, claim=claim, statement_id="000069",
                                manuscript_path=ASKED_REL)

    assert got.get("checked") is True, got
    assert got.get("bound") is False, got
    assert got.get("code") == VS.SIGN_MANUSCRIPT_MISMATCH, got
    assert (root / rel).read_bytes() == before, "路径不符却把台账行改了"

    # 负控：同一路径 ⇒ 认领，行上回写 `statement_id`。
    ok = VS.bind_pending_claim(root, claim=claim, statement_id="000069",
                               manuscript_path=SIGNED_REL)
    assert ok.get("bound") is True, ok
    rows, problems = VR.JF.read_jsonl(root / rel)
    assert problems == [], problems
    assert str(rows[-1].get("statement_id") or "") == "000069", rows[-1]


# ================================================================== d 反真空
def test_d1_without_the_write_time_check_a_is_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d-1：把写前的核打成"永远匹配" ⇒ a 的「第 3 位不写」变成写了。"""
    root = tmp_path / "ws"
    sha, ledger = _stage(root, signed_rel=SIGNED_REL)
    _per_path_row(root, ASKED_REL)
    bits = _bits(sha)
    monkeypatch.setattr(VS, "sign_manuscript_matches", lambda *_a, **_kw: {
        "checked": True, "matched": True, "path_matched": True,
        "sha_matched": True, "sign_path": SIGNED_REL, "effective_path": SIGNED_REL,
        "ledger_path": SIGNED_REL, "target_path": ASKED_REL, "target_sha": sha,
        "code": "", "why": "桩：永远匹配"})

    _new, gate = VS._apply_review_to_bits(
        bits, verification_id="v-000003", evidence=ledger, findings=[],
        verdict="成立", proof_no=1, sha=sha, kind="conjecture",
        manuscript_path=ASKED_REL, sign_manuscript_path=SIGNED_REL)
    assert gate.get("applied") is True, (
        "写前核摘掉之后 a 还是红的 ⇒ a 的绿不来自那一行判据", gate)
    _b2, reading = VS.bits_after_sign(
        bits, root=root, proof_text=BODY, statement_id=SID, proof_no=1,
        kind="conjecture", store=None, manuscript_path=ASKED_REL)
    assert reading.get("applied") is True, reading


def test_d2_without_the_family_comparison_b_is_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """d-2：把族比较摘掉（族读成空串）⇒ b 的「别族同号不互认」当场红。"""
    monkeypatch.setattr(VS, "manuscript_family_of", lambda _path: "")
    assert RS._manuscript_is_own(
        manuscript_path="manuscripts/F/f-proof-000005.md",
        stmt_id_now="000065", row_manuscript_id="000005",
        row_manuscript_family="e-num") is True, (
        "族比较摘掉之后 b 还是红的 ⇒ b 的绿不来自成对比")


def test_d3_without_the_path_check_c_is_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d-3：把载体路径读成空串（清账那一格跳过）⇒ c 的「不认领」变成认领了。"""
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    rel, vid, sha = _pending_file(root, SIGNED_REL)
    monkeypatch.setattr(VS, "_pending_carrier_path", lambda _row: "")
    claim = {"ledger": f"{rel}#{vid}", "verification_id": vid,
             "proof_sha256": sha, "object_sha256": ""}

    got = VS.bind_pending_claim(root, claim=claim, statement_id="000069",
                                manuscript_path=ASKED_REL)

    assert got.get("bound") is True, (
        "路径核摘掉之后 c 还是红的 ⇒ c 的绿不来自那一行判据", got)
