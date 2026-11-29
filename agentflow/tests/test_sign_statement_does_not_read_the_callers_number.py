# -*- coding: utf-8 -*-
"""`sign_statement` 不再把"调用方自报的轮数"当门槛（2026-11-22，BASELINEFIX）。

## 现场：一条活代码在按调用方的数字翻位

`src/agentflow/v_sign.py:340-351`（改前）在 `sign_statement` 的翻位那一笔里写着：

```python
within_call = int(sign_issuance.get("within_call"))
...
"streak_ok": bool(within_call >= need),
```

台账一个字节都不核。而 `sign_issuance.within_call` 是秘书从 V 那一趟连判循环里拿到的
调用方自报轮数（`agent_v/core.py` 的 `pass_no`）—— 于是"框架说这一签够不够"
这件事，在 `sign_statement` 这一支上退化成"调用方说够就够了"。

业主 2026-11-17 的裁定是「是系统计数落签」：计数只有一个来源
（`sign_counting.count_registered`：同一份正文、同一 `review_call` 内
`review_pass=1..need` 连续 clean）。生产落地那一步（`land_sign_without_ledger`）在
2026-11-17 那一批已经改成只读它；`sign_statement` 是同一口径漏下的最后一道活门。

## 为什么是"退役"而不是"删函数"

`sign_statement` 现在只服务历史直调 / 夹具：生产在册落地走
`land_sign_without_ledger`（`secretary_sign.py:527-531` 逐字写着「`sign_statement`
保留给历史直调 / 夹具（`flip=True` 那条兼容门）」）。所以函数保留，那条"自报数当门槛"
的语义退役：

- 给了 `sign_issuance.within_call` ⇒ 判定与 `streak` / `need` / `streak_ok` 全部由
  `sign_counting` 从台账现数；`within_call` 只留在 `holds["within_call_claim"]` 这一格读数里
  （`test_c` 直接量它：读数照收、判定不动）；
- 没给 `sign_issuance`（历史直调 / 夹具 / `record_verification(flip=True)`）⇒
  `consecutive_holds` 的历史兼容门，一个字没动（它数"台账尾部发生过什么"，
  与这条退役门无关；改它会把"打回之后又起转"那一档读宽）。

## 判据（先红后绿 + 反真空）

| # | 造什么 | 期望 | 改前 |
|---|---|---|---|
| a | 台账 3 行 clean，调用方自报 `within_call=1` | 翻位（`written=True`、位翻真、`streak=3`） | 红：只信 1 < 3 ⇒ 不翻 |
| b | 台账 2 行 clean，调用方自报 `within_call=999` | 不翻位（`streak=2`、理由「门槛还没到」） | 红：999 ≥ 3 ⇒ 翻位 |
| c | 直接量 `_holds_for_the_issuance`：`within_call_claim` 收下，`streak` / `counted_by` 来自台账 | 读数在、判定不在 | — |
| d | 反真空：把旧语义（`within_call >= need` 就翻位）塞回 `_holds_for_the_issuance` | b 那一幕必须变成"翻位"（于是 b 必红） | — |
| e | 静态：src 里 `sign_statement` 的调用者 | 只有 `record_verification`（兼容门）；新增生产调用点必红 | — |

a 与 b 是两个方向：旧语义既会"少报 ⇒ 该翻的不翻"（a），也会"多报 ⇒ 不该翻的翻"（b）。
只钉一个方向的话，"把调用方的数折成 `min(claim, streak)`"之类的半退让不会被量到。
"""
from __future__ import annotations

import ast
import json
import pathlib

from agentflow import evidencebits as EB
from agentflow import v_sign as V_SIGN
from agentflow import verifications as VR
from agentflow.store import Store

PROOF = ("1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
         "2. 第 1 步的 δ 只依赖 ε、不依赖点 ⇒ 按定义即一致连续。")
SHA = VR.text_sha(PROOF)
SID = "000013"
FULL = "设 f 在 [0,1] 上连续；则 f 在该区间上一致连续。"
TS = "2026-11-22T00:00:00+08:00"
SRC_DIR = pathlib.Path(__file__).resolve().parents[1] / "src" / "agentflow"


# ---------------------------------------------------------------------- 夹具

def _statement() -> dict:
    return {
        "stmt_id": SID, "origin": "own_result", "kind": "conjecture",
        "label": "一致连续", "statement_full": FULL, "statement_text": FULL,
        "proof_text": PROOF, "evidence_kind": "cross_check", "status": "active",
        "quote_verified": None, "quote_reason": "夹具：自产结果，没有外部引文",
        "created_at": TS, "created_by": "test",
        "bits": EB.bits_of(proof=True, proof_process=PROOF, kind="conjecture"),
    }


def _vrow(*, vid: str = "v-000003", pass_no: int = 3, axis: str = "clean") -> dict:
    """一行台账（同一趟 `review_call`、`review_pass` 由夹具定、轴由 `axis` 定）。"""
    return {
        "verification_id": vid, "stmt_id": SID, "statement_id": SID,
        "verdict": "成立" if axis == "clean" else "有毛病",
        "defect_step": None, "findings": [],
        "unresolved_errors": 0, "proof_sha256": SHA, "proof_chars": len(PROOF),
        "proof_no": 1, "at": TS, "verifier": "agent-V",
        "review_call": "call-1", "review_pass": pass_no,
        "secretary_judge": {"checked": True, "axis": axis, "decision": "夹具"},
    }


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", _statement())
    return st


def _write_ledger(st: Store, axes: list[str]) -> pathlib.Path:
    """按 `axes` 落一趟送审的台账（`review_pass` 从 1 起、同一 `review_call=call-1`）。"""
    path = VR.verification_ledger_path(st.root, SID)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(_vrow(vid=f"v-{n:06d}", pass_no=n, axis=axis),
                        ensure_ascii=False)
             for n, axis in enumerate(axes, 1)]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return path


def _issuance(within_call, *, need: int = 3) -> dict:
    """秘书那句"发不发"的决定：`within_call` 是被量的那个自报读数。"""
    return {"checked": True, "issue": True, "issued": True, "need": need,
            "within_call": within_call, "review_call": "call-1", "decision": "签发"}


def _sign(st: Store, *, within_call, need: int = 3) -> dict:
    return VR.sign_statement(
        st, row=_vrow(), proof_text=PROOF, proof_no=1, append_ledger=False,
        sign_issuance=_issuance(within_call, need=need), by="secretary:B")


def _latest(st: Store) -> dict:
    return dict(next(r for r in st.rows("statements")
                     if str(r.get("stmt_id") or "") == SID))


# ====================================================================== a 少报
def test_a_three_clean_rows_flip_even_when_the_caller_reports_one(tmp_path):
    """台账三转齐 ⇒ 翻位。调用方只报 1 轮不改变结论（旧语义会因此不翻）。"""
    st = _ws(tmp_path)
    _write_ledger(st, ["clean", "clean", "clean"])

    got = _sign(st, within_call=1)

    assert got["written"] is True, got
    assert got["streak"] == 3 and got["need"] == 3, got
    assert got["streak_ok"] is True, got
    latest = _latest(st)
    assert EB.bits_from_row(latest)["reviewed"] is True, latest.get("bits")
    assert EB.reviewed_by_proof(latest).get(1) is True, latest.get("bits")


# ====================================================================== b 多报
def test_b_a_fault_in_the_middle_holds_even_when_the_caller_reports_three(tmp_path):
    """台账中间转判了 fault ⇒ 连续数断在那里、不翻位。调用方报 3 轮也不改变结论。

    为什么这一场要造"3 行、中间一行 fault"而不是"2 行 clean"：签文件那一侧还有一道
    `passes`/`need` 格式闸，只有 2 行时旧语义会被它挡住 —— 那样 b 就不是在量"自报门槛"，
    而是在量另一道闸。这一场两边都满足签文件的形状（3 行 1..3），结论只由连续数定。
    """
    st = _ws(tmp_path)
    _write_ledger(st, ["clean", "fault", "clean"])

    got = _sign(st, within_call=3)

    assert got["written"] is False, got
    # 2026-11-28：fault 是终止符 ⇒ 连续数归零（不是"停在 1"），不发签并打回。
    assert got["streak"] == 0 and got["streak_ok"] is False, got
    assert "门槛还没到" in str(got.get("reason") or ""), got.get("reason")
    assert "fault 立即终止" in str(got.get("reason") or ""), got.get("reason")
    latest = _latest(st)
    assert EB.bits_from_row(latest)["reviewed"] is False, latest.get("bits")
    assert EB.reviewed_by_proof(latest).get(1) is not True, latest.get("bits")


# ====================================================================== c 读数
def test_c_the_claim_is_kept_as_a_reading_only(tmp_path):
    """`within_call` 只进读数：`within_call_claim` 收下它，`streak` / `counted_by` 来自台账。"""
    st = _ws(tmp_path)
    _write_ledger(st, ["clean", "clean"])
    row = _vrow()

    over = V_SIGN._holds_for_the_issuance(
        st.root, row, proof_no=1, sign_issuance=_issuance(999))
    assert over["within_call_claim"] == 999, over
    assert over["streak"] == 2 and over["streak_ok"] is False, over
    assert over["need"] == 3, over
    assert over["counted_by"] == "sign_counting", over

    # 另一侧：台账三转齐，调用方报 0 轮 ⇒ 读数收下 0，判定仍是"够"。
    _write_ledger(st, ["clean", "clean", "clean"])
    under = V_SIGN._holds_for_the_issuance(
        st.root, row, proof_no=1, sign_issuance=_issuance(0))
    assert under["within_call_claim"] == 0, under
    assert under["streak"] == 3 and under["streak_ok"] is True, under


# ====================================================================== d 反真空
def test_d_restoring_the_old_gate_makes_b_red(tmp_path, monkeypatch):
    """反真空：把旧语义（`within_call >= need` 就翻位）塞回 ⇒ b 那一幕必翻位。

    这就是 b 的"有牙"证明：若有人把 `_holds_for_the_issuance` 改回只信调用方的数，
    b（`written is False`）当场红，a（`written is True`）当场红 —— 两个方向都量得到。
    打桩的是判定那一格（唯一的判据实现），不是把 `sign_statement` 整个换掉：
    换掉的话，被证的只是"夹具会翻位"，与这道门无关。
    """
    def _old_semantics(root, row, *, proof_no, sign_issuance):
        issuance = dict(sign_issuance or {})
        claim = int(issuance.get("within_call") or 0)
        need = int(issuance.get("need") or VR.SIGN_STREAK_NEED)
        return {
            "checked": True, "streak": claim, "need": need,
            "streak_ok": bool(claim >= need),
            "sha": str(row.get("proof_sha256") or ""),
            "review_call": str(issuance.get("review_call") or ""),
            "legacy_rows": 0,
        }

    monkeypatch.setattr(V_SIGN, "_holds_for_the_issuance", _old_semantics)
    # 2026-11-28：还有第二道闸（`vsigns.issue` 的 `sign_counting.count_ledger_file`）。
    # 反真空要量的是"把判定改回旧语义"：两道闸一起改回去，才等于改前的形状；
    # 只改第一道时 b 仍然不翻位（第二道闸接住了 fault）—— 那是纵深防御，不是 b 空转。
    from agentflow import sign_counting as _SC

    def _old_count(path, *, anchor_vid, proof_sha256, need):
        return {"checked": True, "ok": True, "count": int(need), "need": int(need),
                "passes": [], "legacy": True, "counted_by": "fixture:old_semantics",
                "review_call": "", "legacy_rows": 0, "replayed": 0,
                "terminated": "", "why": "夹具：旧语义（只信调用方）"}

    monkeypatch.setattr(_SC, "count_ledger_file", _old_count)

    # b 那一幕（中间一行 fault + 自报 3）在旧语义下会翻位 ⇒ b 要红。
    st_b = _ws(tmp_path / "old_b")
    _write_ledger(st_b, ["clean", "fault", "clean"])
    got_b = _sign(st_b, within_call=3)
    assert got_b["written"] is True, (
        "把旧语义塞回之后 b 那一幕仍然不翻位 ⇒ b 量不到旧语义（反真空失效）："
        + str(got_b.get("reason") or got_b))
    assert EB.bits_from_row(_latest(st_b))["reviewed"] is True

    # a 那一幕（台账 3 转 + 自报 1）在旧语义下不翻位 ⇒ a 要红。
    st_a = _ws(tmp_path / "old_a")
    _write_ledger(st_a, ["clean", "clean", "clean"])
    got_a = _sign(st_a, within_call=1)
    assert got_a["written"] is False, (
        "把旧语义塞回之后 a 那一幕仍然翻位 ⇒ a 量不到旧语义（反真空失效）")


# ====================================================================== e 不新增调用
def test_e_src_has_no_new_caller_of_the_historical_write_path():
    """静态（AST）：src 里 `sign_statement` 的调用者只有 `record_verification` 那条兼容门。

    这条对应"退役"的第二半（受控退场）：函数留着给历史直调 / 夹具，但不许再长出一个
    生产调用点。新增调用点必须同时回答"为什么不走生产落地那一步
    （`land_sign_without_ledger`）"，而不是悄悄多一个写 `statements` 的口。
    """
    def _enclosing(tree: ast.AST, line: int) -> str:
        """把行号归到最内层那个函数（嵌套定义取行号更大的那个）。"""
        best = ("", -1)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if node.lineno <= line <= (node.end_lineno or node.lineno):
                if node.lineno > best[1]:
                    best = (node.name, node.lineno)
        return best[0]

    found: set[tuple[str, str]] = set()
    for path in sorted(SRC_DIR.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = ""
            if isinstance(func, ast.Attribute):
                name = func.attr
            elif isinstance(func, ast.Name):
                name = func.id
            if name != "sign_statement":
                continue
            found.add((path.name, _enclosing(tree, node.lineno)))

    expected = {("v_ledger_write.py", "record_verification")}
    assert found == expected, (
        "`sign_statement` 的调用面变了："
        f"{sorted(found)}（期望只有 {sorted(expected)} 那条兼容门）"
        " ⇒ 生产落地那一步是 `land_sign_without_ledger`，新调用点必须走它")
