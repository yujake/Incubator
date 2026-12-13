# -*- coding: utf-8 -*-
"""RECONFIX2 判据：need 分档不写死 3 · 签的正文要回指那一行。

## 两条真缺陷（SYSCOMP-2 §5.5 / §5.4）

| # | 改前 | 后果 |
|---|---|---|
| ① `scripts/recon_b.py` 写死 `passes==3` / `need==3` | E 的合法穷举签是 `need=1` / `passes=1`（`v_vocab.EXHAUSTION_SIGN_STREAK_NEED`，业主 2026-11-17）⇒ 真签被读成不合格 |
| ② `vsigns.sign_reading` 只比 `statement_id` | 真机 `lp-ball-15` 第 4 份签（`2f77…`）的号指向 `kind="concept"` 的 `000003`，`2f77…` 不在任何 statements 行的 `proof_sha256` 里，却仍报 `signed` |

## 判据（先红后绿 + 反真空）

| # | 造什么 | 期望 |
|---|---|---|
| a | E 签（`written_by=secretary:E`，need=1，passes=1） | recon 判合格 |
| b | E 签（签没点名角色；台账行是机械会审 `review_scope=single_round`） | 从证据链反推 E ⇒ 合格 |
| c | F 签（need=3，passes=3） | 合格（正控：没有把 F 的档改宽） |
| d | F 签（need=2，passes=2） | 不合格（不是合格；"不写死"≠"看签自己说几就几"） |
| e | 反真空①：把 `tier_need` 打桩回旧口径（恒 3） | a 必红 |
| f | 概念行 + 签的正文不在这行里（`lp-ball-15` 形态） | `state=sign_does_not_back_the_row`，不是 `signed` |
| g | 正控：这一行持有这份正文 | `signed`，`body_backing.state=matched` |
| h | 核不了：没有 store | `signed` 不变，`body_backing.state=unchecked`（三态不折平） |
| i | 反真空②：把正文回指打桩成恒 matched | f 必红（又变回 `signed`） |
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import vsigns as VS  # noqa: E402
from agentflow.store import Store  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]
RECON_PATH = REPO / "scripts" / "recon_b.py"
AT = ("2026-11-21T10:00:00+08:00", "2026-11-21T10:01:00+08:00",
      "2026-11-21T10:02:00+08:00", "2026-11-21T10:03:00+08:00")
CALL = "c0ffee1"
BODY = "1. 由定义直接得到。\n2. 由 1 与假设 n >= 3 得结论。"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load_recon():
    spec = importlib.util.spec_from_file_location("reconfix2_recon_b", RECON_PATH)
    assert spec and spec.loader, f"加载不了 {RECON_PATH} ⇒ 判据失去对象（不是通过）"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_json(path: pathlib.Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8")


# ====================================================================== ① recon：need 分档

def _recon_ws(tmp_path: pathlib.Path, name: str, *, role: str | None,
              passes: int, need: int, mechanical: bool, written_by: str = "",
              counted_by: str = "") -> pathlib.Path:
    """一个最小工作区：`out/vsigns/` + pending 台账 + statements（空）。"""
    root = tmp_path / name
    body = f"夹具正文 {name}：1. 由定义直接得到。\n2. 由 1 得结论。"
    artifact = _sha(body)
    object_sha = _sha(f"object:{name}")
    ledger = f"verifications/pending/{object_sha}.jsonl"
    tickets: list[dict] = []
    rows: list[dict] = []
    for i in range(1, passes + 1):
        vid = f"u-{i:06d}"
        tickets.append({"verification_id": vid, "at": AT[i - 1],
                        "proof_sha256": artifact, "review_call": CALL,
                        "review_pass": i, "round": i, "verdict": "成立",
                        "axis": "clean", "object_sha256": object_sha,
                        "object_path": "out/experiments/x/exhaustion.md"})
        judge: dict[str, object] = {"checked": True, "axis": "clean"}
        if mechanical:
            judge["source"] = "exhaustion_report"
        rows.append({"verification_id": vid, "proof_sha256": artifact,
                     "object_sha256": object_sha,
                     "object_path": "out/experiments/x/exhaustion.md",
                     "review_call": CALL, "review_pass": i, "round": i,
                     "verdict": "成立", "at": AT[i - 1],
                     "secretary_judge": judge,
                     "review_scope": "single_round" if mechanical else ""})
    who = written_by or (f"secretary:{role}" if role else "")
    sign = {"schema": "vsign/1", "artifact_sha": artifact,
            "artifact_path": f"manuscripts/F/{name}-proof.md",
            "ledger": f"{ledger}#{tickets[-1]['verification_id']}",
            "statement_id": "", "verdict": "成立", "streak": need, "need": need,
            "count": need, "legacy": False,
            "counted_by": (counted_by or ("legacy:single_round_review" if mechanical
                                          else "sign_counting")),
            "passes": tickets, "objections": [], "at": AT[-1],
            "written_by": who,
            "envelope": {"kind": "v-sign-issued",
                         "to": (f"secretary:{role}" if role else ""),
                         "at": AT[-1], "issued_by": "agent-V-V1"}}
    _write_json(root / "out" / "vsigns" / f"{artifact}.json", sign)
    _write_json(root / "out" / "vsigns" / "issued.json",
                {"signs": [{"artifact_sha": artifact, "at": AT[-1]}]})
    _write_jsonl(root / ledger, rows)
    _write_json(root / "data" / "statements.json", {"rows": []})
    return root


def _item4(root: pathlib.Path, mod) -> dict:
    ctx = {"root": root, "T": lambda name: [] if name == "statements" else []}
    return mod.item4_signs(ctx)


def test_a_e_need1_sign_is_valid(tmp_path):
    """① a：E 的合法穷举签（need=1 / passes=1）⇒ 合格（改前判「passes=1（要 3）」）。"""
    mod = _load_recon()
    root = _recon_ws(tmp_path, "e_need1", role="E", passes=1, need=1, mechanical=True)
    item = _item4(root, mod)
    rec = item["metrics"]["signs"][0]
    assert rec["problems"] == [], rec["problems"]
    assert item["metrics"]["valid"] == 1 and item["metrics"]["invalid"] == 0
    assert (rec["role"], rec["need"]) == ("E", 1), rec
    assert "EXHAUSTION_SIGN_STREAK_NEED" in rec["need_const"], rec


def test_b_e_need1_is_read_from_the_ledger_when_the_sign_names_no_role(tmp_path):
    """① b：签没点名角色、`counted_by` 也是新口径 ⇒ 从台账行的机械会审标记反推 E。"""
    mod = _load_recon()
    root = _recon_ws(tmp_path, "e_anon", role=None, passes=1, need=1, mechanical=True,
                     written_by="sign_statement(direct)", counted_by="sign_counting")
    item = _item4(root, mod)
    rec = item["metrics"]["signs"][0]
    assert rec["problems"] == [], rec["problems"]
    assert (rec["role"], rec["need"]) == ("E", 1), rec
    assert "review_scope=single_round" in rec["need_source"], rec["need_source"]


def test_c_f_need3_sign_is_still_valid(tmp_path):
    """① c：F 的正控没被改宽 —— need=3 / passes=3 照样合格。"""
    mod = _load_recon()
    root = _recon_ws(tmp_path, "f_need3", role="F", passes=3, need=3, mechanical=False)
    item = _item4(root, mod)
    rec = item["metrics"]["signs"][0]
    assert rec["problems"] == [], rec["problems"]
    assert (rec["role"], rec["need"]) == ("F", 3), rec


def test_d_f_passes2_is_invalid(tmp_path):
    """① d：「不写死 3」不等于「签说几就是几」：F 两票仍判不合格。"""
    mod = _load_recon()
    root = _recon_ws(tmp_path, "f_passes2", role="F", passes=2, need=2, mechanical=False)
    item = _item4(root, mod)
    rec = item["metrics"]["signs"][0]
    assert item["metrics"]["invalid"] == 1 and item["metrics"]["valid"] == 0
    text = "；".join(rec["problems"])
    assert "passes=2（F 档要 3）" in text and "need=2（F 档要 3）" in text, text


def test_e_anti_vacuum_old_hardcoded_three_kills_the_e_sign(tmp_path, monkeypatch):
    """① e 反真空：把 need 读法打桩回旧口径（恒 3）⇒ a 必红。"""
    mod = _load_recon()
    monkeypatch.setattr(mod, "tier_need", lambda _role: 3)
    root = _recon_ws(tmp_path, "e_need1", role="E", passes=1, need=1, mechanical=True)
    item = _item4(root, mod)
    rec = item["metrics"]["signs"][0]
    assert item["metrics"]["invalid"] == 1, (
        "打桩回旧口径（need 恒 3）之后 E 签仍然合格 ⇒ 合格不是 need 分档给的")
    assert "passes=1（E 档要 3）" in "；".join(rec["problems"]), rec["problems"]


# ====================================================================== ② sign_reading：正文回指

def _ledger_row(vid: str, sha: str, sid: str, pass_no: int) -> dict:
    # `manuscript`：V 审的是哪一份稿（2026-11-11 之后签侧身份的另一半）。
    # 2026-12-09 起认签的唯一键是（稿路径, 正文 sha），目标稿由「调用方点名 /
    # 这一行记录 / 台账锚点行这一格」三处来 —— 夹具不许留给"签自己填"。
    return {"verification_id": vid, "statement_id": sid, "stmt_id": sid,
            "manuscript": "manuscripts/F/f-proof-000003.md",
            "proof_no": 1, "proof_sha256": sha, "verdict": "成立",
            "secretary_judge": {"checked": True, "axis": "clean"},
            "findings": [], "defect_step": None, "unresolved_errors": 0,
            "at": AT[pass_no - 1], "review_call": CALL, "review_pass": pass_no}


def _armed_ws(tmp_path: pathlib.Path, *, row: dict,
              sign_statement_id: str | None = None) -> tuple[pathlib.Path, Store]:
    """一个有签文件 + 3 行台账 + 一条 statements 行的工作区（`lp-ball-15` 第 4 份签的形状）。"""
    root = tmp_path / "ws"
    sha = _sha(BODY)
    sid = str(row["stmt_id"])
    _write_jsonl(root / "verifications" / f"{sid}.jsonl",
                 [_ledger_row(f"v-{n:06d}", sha, sid, n) for n in (1, 2, 3)])
    _write_json(root / "data" / "statements.json", {"schema_version": 2, "rows": [row]})
    sign = {"schema": "vsign/1", "artifact_sha": sha,
            "artifact_path": "manuscripts/F/f-proof-000003.md",
            "ledger": f"verifications/{sid}.jsonl#v-000003",
            "statement_id": (sid if sign_statement_id is None else sign_statement_id),
            "verdict": "成立",
            "streak": 3, "need": 3, "count": 3, "legacy": False,
            "counted_by": "sign_counting",
            "passes": [{"verification_id": f"v-{n:06d}", "at": AT[n - 1],
                        "proof_sha256": sha, "review_call": CALL, "review_pass": n}
                       for n in (1, 2, 3)],
            "objections": [], "at": AT[-1], "written_by": "secretary:F"}
    _write_json(root / "out" / "vsigns" / f"{sha}.json", sign)
    _write_json(root / "out" / "vsigns" / "issued.json",
                {"signs": [{"artifact_sha": sha, "at": AT[-1]}]})
    return root, Store(root)


def test_f_a_sign_whose_body_does_not_back_the_row_is_not_signed(tmp_path):
    """② f：概念行 + 签的正文不在这行里（`lp-ball-15` 2f77… 形态）⇒ 不是 signed。"""
    root, st = _armed_ws(tmp_path, row={
        "stmt_id": "000003", "kind": "concept", "status": "active",
        "statement_full": "环境不参与等级链。", "proof_text": ""})
    got = VS.sign_reading(root, statement_id="000003", proof_text=BODY,
                          proof_no=1, store=st)
    assert got["state"] == "sign_does_not_back_the_row", got
    assert got["state"] != "signed"
    backing = dict((got.get("credential") or {}).get("body_backing") or {})
    assert backing.get("state") == "mismatched", backing
    assert backing.get("enforced") is True, backing
    assert backing.get("row_kind") == "concept", backing
    assert "不背这一行" in str(got.get("why") or ""), got["why"]


def test_g_the_same_body_on_the_row_is_still_signed(tmp_path):
    """② g 正控：这一行真的持有这份正文 ⇒ `signed`，`body_backing=matched`。"""
    sha = _sha(BODY)
    root, st = _armed_ws(tmp_path, row={
        "stmt_id": "000003", "kind": "theorem", "status": "active",
        "statement_full": "夹具命题。", "proof_text": BODY,
        "proof_sha256": sha})
    got = VS.sign_reading(root, statement_id="000003", proof_text=BODY,
                          proof_no=1, store=st)
    assert got["state"] == "signed", got
    backing = dict((got.get("credential") or {}).get("body_backing") or {})
    assert backing.get("state") == "matched", backing
    assert sha in (backing.get("row_shas") or []), backing


def test_h_without_a_store_the_body_check_is_unchecked_not_mismatched(tmp_path):
    """② h：核不了（没有 store）⇒ 原结论不变，读数记 `unchecked`（三态不折平）。"""
    sha = _sha(BODY)
    root, _st = _armed_ws(tmp_path, row={
        "stmt_id": "000003", "kind": "theorem", "status": "active",
        "statement_full": "夹具命题。", "proof_text": BODY,
        "proof_sha256": sha})
    got = VS.sign_reading(root, statement_id="000003", proof_text=BODY, proof_no=1)
    assert got["state"] == "signed", got
    backing = dict((got.get("credential") or {}).get("body_backing") or {})
    assert backing.get("state") == "unchecked", backing
    assert backing.get("checked") is False, backing


def test_j_an_unregistered_sign_survives_the_registration_order(tmp_path):
    """② j 正控（真机回归）：未在册签先认签、行上的正文后落 ⇒ 不许读成「对不上」。

    `statement_id=""` 的签身份是正文 sha、不是某一行的地址；它出现在行还没有正文时，
    是收录顺序（B 先认签、再落正文），不是「这一行不持有这份正文」。
    """
    root, st = _armed_ws(tmp_path, sign_statement_id="", row={
        "stmt_id": "000003", "kind": "conjecture", "status": "active",
        "statement_full": "夹具命题。", "proof_text": ""})
    got = VS.sign_reading(root, statement_id="000003", proof_text=BODY,
                          proof_no=1, store=st)
    assert got["state"] == "signed", got
    backing = dict((got.get("credential") or {}).get("body_backing") or {})
    assert backing.get("state") == "unchecked", backing
    assert "未在册签" in str(backing.get("why") or ""), backing


def test_k_another_body_on_the_row_is_a_reading_not_a_veto(tmp_path):
    """② k：行上现在装着另一份正文 ⇒ 读数 `mismatched`，但不据此否签。

    B 替换正文那一笔先认新签、再写正文（`_bits_after_canonical_write`），行上此时
    还是旧正文 —— 把它当"对不上"会判死替换/收录两条正路（同日真机回归）。
    """
    root, st = _armed_ws(tmp_path, row={
        "stmt_id": "000003", "kind": "theorem", "status": "active",
        "statement_full": "夹具命题。", "proof_text": "另一份正文：\n1. 不是签的那一份。"})
    got = VS.sign_reading(root, statement_id="000003", proof_text=BODY,
                          proof_no=1, store=st)
    assert got["state"] == "signed", got
    backing = dict((got.get("credential") or {}).get("body_backing") or {})
    assert backing.get("state") == "mismatched", backing
    assert backing.get("enforced") is False, backing
    assert len(backing.get("row_shas") or []) == 1, backing


def test_i_anti_vacuum_stubbing_the_body_check_signed_again(tmp_path, monkeypatch):
    """② i 反真空：把正文回指打桩成恒 matched ⇒ f 必红（又变回 signed）。"""
    monkeypatch.setattr(VS, "_row_body_reading", lambda *_a, **_k: {
        "checked": True, "state": "matched", "row_found": True, "row_kind": "",
        "row_shas": [], "artifact_sha": "", "why": "打桩"})
    root, st = _armed_ws(tmp_path, row={
        "stmt_id": "000003", "kind": "concept", "status": "active",
        "statement_full": "环境不参与等级链。", "proof_text": ""})
    got = VS.sign_reading(root, statement_id="000003", proof_text=BODY,
                          proof_no=1, store=st)
    assert got["state"] == "signed", (
        "打桩之后仍不是 signed ⇒ f 的红不是正文回指核对给的")
