# -*- coding: utf-8 -*-
"""判据：`sign_does_not_back_the_row` 在收工读数里是独立一档（READOUT-FIX）。

## 现场（`temp/b5/REPORT.md` §5 上报的那一条）

`vsigns.sign_reading` 的第六档 `SIGN_DOES_NOT_BACK_ROW` 说的是"凭据复算通过、
`statement_id` 也对得上，但这一行结构上不可能持有这份正文"（概念行 + 非 b-proof 稿，
现场 `projects/lp-ball-15` 的第 4 份签 `2f77…`）。`closing._unsigned_rows_reading` 改前
把它丢进最后那个 `else: cls = "never_submitted"` —— 于是任何读这个 `class` 的出口
（`by_class` / `unsigned_manuscripts[].class` / Web 验收页 C 块的 warning 原话）都会把它
说成"一次都没送过 V"，而事实是"送过、签也在、协议地址也对，只是签不背书这一行"。

## 四条判据

| # | 造什么 | 期望 |
|---|---|---|
| a | 真夹具（签文件在 + 概念行 + `f-proof` 族）的 `sign_reading`，原样喂进收工读数 | `class=sign_does_not_back_the_row`，单列 `sign_does_not_back_the_row` / `_count`，不叫 `never_submitted`；改前实测是 `by_class={"never_submitted": 1}` |
| b | 正控：同形行、没有签文件 | `never_submitted` 照旧（这一档没有放宽），独立档计数 0 |
| c | 反真空：把解码表打桩回"这一档并进 never_submitted" | a 必红（独立档没了） |
| d | 概念行本身 | 收工读数扫不到它（`scanned=0`）—— 所以这一档今天到不了 `rows`；不据此声称一个不存在的活路径 |
| e | Web 面 | `readers._closing_unsigned_signs` 只数不判（`checked=False` ⇒ `count=None`），页面 C 块有黄档与那句话 |

## 为什么 a 要"喂"而不是直接端到端

改前的 `_unsigned_rows_reading` 在 `sign_reading` 之前就把概念行 `continue` 掉了
（`kind == "concept"`），而这一档只在概念行上成立（`_row_body_reading` 的 `enforced`
只对 `row_kind == "concept"` 为真）—— 两条叠起来，这一档今天到不了收工读数（判据 d
把这条实况钉住）。所以 a 判的是解码这一层：同一个 `state` 到得了这一层时，它算哪一档。
改前的 catch-all `else` 把它说成 `never_submitted`，这条判据就是那个误读的负控。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
from types import SimpleNamespace

from agentflow import closing as CL
from agentflow import vsigns as VS
from agentflow.webui import readers as RD
from agentflow.store import Store

AT = ("2026-11-21T10:00:00+08:00", "2026-11-21T10:05:00+08:00",
      "2026-11-21T10:10:00+08:00")
CALL = "c0ffee1"
#: `lp-ball-15` 那一份签的正文（探针里逐字用过同一段）。
BODY = ("设 K 是中心对称凸体。取任意方向的截面，其体积不超过过中心的同向截面；"
        "于是最大截面必在过中心的平面上取到。")
#: 签盖的稿族 = f-proof（概念行不可能持有的那一族）。
MANUSCRIPT = "manuscripts/F/f-proof-000003.md"
SID = "000003"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write_json(path: pathlib.Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def _write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8")


def _ledger_row(n: int, sha: str) -> dict:
    # `manuscript`：V 审的是哪一份稿。2026-12-09 起认签的唯一键是（稿路径, 正文 sha），
    # 目标稿由「调用方点名 / 这一行记录 / 台账锚点行这一格」三处来 —— 夹具不许
    # 留给"签自己填"（那一支已删），所以台账行要把这一格写出来。
    return {"verification_id": f"v-{n:06d}", "statement_id": SID, "stmt_id": SID,
            "manuscript": MANUSCRIPT,
            "proof_no": 1, "proof_sha256": sha, "verdict": "成立",
            "secretary_judge": {"checked": True, "axis": "clean"},
            "findings": [], "defect_step": None, "unresolved_errors": 0,
            "at": AT[n - 1], "review_call": CALL, "review_pass": n}


def _statement(row_kind: str, *, proof: str = "") -> dict:
    return {"stmt_id": SID, "kind": row_kind, "status": "active",
            "origin": "own_result", "quote_reason": "夹具：自产命题，没有引文要核",
            "label": "夹具命题", "statement_full": "夹具命题的陈述。",
            "proof_text": proof, "created_at": AT[0], "created_by": "test"}


def _armed_ws(tmp_path: pathlib.Path) -> tuple[pathlib.Path, Store]:
    """真夹具：3 行台账 + satisfies need 的签文件 + 一条 statements 行。

    形状逐字取 `tests/test_reconfix2_need_and_body.py::_armed_ws`（`lp-ball-15` 的
    第 4 份签）：签文件 `statement_id` 指向本行、`artifact_path` 是 f-proof 族、
    而行是概念行且没有正文指纹。
    """
    root = tmp_path / "ws"
    sha = _sha(BODY)
    _write_jsonl(root / "verifications" / f"{SID}.jsonl",
                 [_ledger_row(n, sha) for n in (1, 2, 3)])
    _write_json(root / "data" / "statements.json",
                {"schema_version": 2, "rows": [_statement("concept")]})
    _write_json(root / "out" / "vsigns" / f"{sha}.json", {
        "schema": "vsign/1", "artifact_sha": sha, "artifact_path": MANUSCRIPT,
        "ledger": f"verifications/{SID}.jsonl#v-000003", "statement_id": SID,
        "verdict": "成立", "streak": 3, "need": 3, "count": 3, "legacy": False,
        "counted_by": "sign_counting",
        "passes": [{"verification_id": f"v-{n:06d}", "at": AT[n - 1],
                    "proof_sha256": sha, "review_call": CALL, "review_pass": n}
                   for n in (1, 2, 3)],
        "objections": [], "at": AT[-1], "written_by": "secretary:F"})
    _write_json(root / "out" / "vsigns" / "issued.json",
                {"signs": [{"artifact_sha": sha, "at": AT[-1]}]})
    return root, Store(root)


def _add_proof_row(store: Store, sid: str, *, proof: str) -> None:
    """再落一条非概念行：收工读数会扫它，于是它会去问 `sign_reading`。"""
    with store.tx("statements", actor="test") as tx:
        tx.upsert("statements", {
            "stmt_id": sid, "kind": "theorem", "status": "active",
            "origin": "own_result", "quote_reason": "夹具：自产命题，没有引文要核",
            "label": "被扫的那一行", "statement_full": "夹具命题的陈述。",
            "proof_text": proof, "created_at": AT[0], "created_by": "test"})


def _reading(store: Store) -> dict:
    return CL.statements_unsigned_reading(store, now="2026-11-21T12:00:00+08:00")


# ------------------------------------------------------------------ a 独立一档
def test_a_the_sixth_state_is_its_own_class_not_never_submitted(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """a：第六档到得了收工读数时，必须是独立一档（改前归 `never_submitted`）。"""
    root, store = _armed_ws(tmp_path)
    real = VS.sign_reading(root, statement_id=SID, proof_text=BODY, proof_no=1,
                           store=store)
    assert real["state"] == VS.SIGN_DOES_NOT_BACK_ROW, real
    assert real["checked"] is True, real
    backing = dict((real.get("credential") or {}).get("body_backing") or {})
    assert backing.get("enforced") is True and backing.get("row_kind") == "concept", backing
    # 收工读数扫的是非概念行（判据 d 钉住概念行不被扫），所以这里把上面那份真实读数
    # 原样喂进解码那一层：判的就是「到得了之后它算哪一档」。
    _add_proof_row(store, "000004", proof=BODY)
    monkeypatch.setattr(VS, "sign_reading", lambda *_a, **_k: real)
    got = _reading(store)
    assert got["checked"] is True, got
    assert got["scanned"] == 1, got                     # 反真空：这一行真的被扫到了
    assert got["by_class"] == {VS.SIGN_DOES_NOT_BACK_ROW: 1}, got["by_class"]
    assert "never_submitted" not in got["by_class"], got["by_class"]
    assert got["count"] == 1, got                        # 仍欠一个能背书这一行的签
    assert got["sign_does_not_back_the_row_count"] == 1, got
    one = got["sign_does_not_back_the_row"][0]
    assert one["stmt_id"] == "000004", one
    assert one["class"] == VS.SIGN_DOES_NOT_BACK_ROW, one
    assert one["proofs"][0]["class"] == VS.SIGN_DOES_NOT_BACK_ROW, one["proofs"]
    assert "不背这一行" in one["why"], one["why"]
    assert VS.SIGN_DOES_NOT_BACK_ROW in got["reason"], got["reason"]
    # 它不与那两档混算：不是"已签未收录"，也不是"引文占位"
    assert got["pending_filing_count"] == 0, got
    assert got["cited_placeholder_count"] == 0, got


# ------------------------------------------------------------------ b 正控：真没送过
def test_b_without_a_sign_file_it_is_still_never_submitted(tmp_path: pathlib.Path) -> None:
    """b（正控）：没有签文件 ⇒ `never_submitted` 一个字不改；独立档计数 0。"""
    store = Store(tmp_path / "ws")
    store.init()
    _add_proof_row(store, "000009", proof=BODY)
    got = _reading(store)
    assert got["checked"] is True, got
    assert got["scanned"] == 1, got
    assert got["count"] == 1, got
    assert got["by_class"] == {"never_submitted": 1}, got["by_class"]
    assert got["sign_does_not_back_the_row_count"] == 0, got
    assert got["sign_does_not_back_the_row"] == [], got


# ------------------------------------------------------------------ c 反真空
def test_c_folding_it_back_into_never_submitted_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """c（反真空）：把解码表打桩回"这一档并进 never_submitted" ⇒ a 必须红。"""
    root, store = _armed_ws(tmp_path)
    real = VS.sign_reading(root, statement_id=SID, proof_text=BODY, proof_no=1,
                           store=store)
    assert real["state"] == VS.SIGN_DOES_NOT_BACK_ROW, real
    _add_proof_row(store, "000004", proof=BODY)
    monkeypatch.setattr(VS, "sign_reading", lambda *_a, **_k: real)
    original = CL._unsigned_class_of_state

    def _folded(state, ev, **kw):
        # 改前那一条 catch-all：不认识的 state 一律说"没送过"。
        if str(state) == VS.SIGN_DOES_NOT_BACK_ROW:
            return "never_submitted"
        return original(state, ev, **kw)

    monkeypatch.setattr(CL, "_unsigned_class_of_state", _folded)
    got = _reading(store)
    assert got["by_class"] == {"never_submitted": 1}, got["by_class"]
    assert got["sign_does_not_back_the_row_count"] == 0, got
    assert got["rows"][0]["class"] == "never_submitted", got["rows"][0]
    # a 的核心断言在这一档下必须不成立（否则 a 判的不是这条分支）
    assert got["by_class"] != {VS.SIGN_DOES_NOT_BACK_ROW: 1}, got["by_class"]


# ------------------------------------------------------------------ d 扫不到概念行
def test_d_the_concept_row_is_not_scanned_by_this_reading(tmp_path: pathlib.Path) -> None:
    """d（现场实况，不许美化）：概念行在 `sign_reading` 之前就被跳过 ⇒ `scanned=0`。

    这一条不是"通过"，是把 a 的前提写清楚：今天这一档到不了 `rows`。若哪天
    改动让它到得了，这条会红 —— 那时 a 的"喂"就该换成端到端，也说明真有活路径了。
    """
    root, store = _armed_ws(tmp_path)
    real = VS.sign_reading(root, statement_id=SID, proof_text=BODY, proof_no=1,
                           store=store)
    assert real["state"] == VS.SIGN_DOES_NOT_BACK_ROW, real
    got = _reading(store)
    assert got["checked"] is True, got
    assert got["scanned"] == 0, got
    assert got["count"] == 0 and got["rows"] == [], got
    assert got["by_class"] == {}, got["by_class"]


# ------------------------------------------------------------------ e Web 面
def _rep(readings: dict) -> SimpleNamespace:
    return SimpleNamespace(readings=readings)


def test_e_the_web_c_block_counts_it_without_judging_again() -> None:
    """e：C 块的投影只数不收工报告里的读数，三态不折平（没查成 ⇒ None）。"""
    rep = _rep({"statements_unsigned": {
        "checked": True,
        "by_class": {VS.SIGN_DOES_NOT_BACK_ROW: 2},
        "sign_does_not_back_the_row": [
            {"stmt_id": "000003", "class": VS.SIGN_DOES_NOT_BACK_ROW},
            {"stmt_id": "000007", "class": VS.SIGN_DOES_NOT_BACK_ROW}],
        "sign_does_not_back_the_row_count": 2}})
    got = RD._closing_unsigned_signs(rep)
    assert got["checked"] is True, got
    assert got["count"] == 2, got
    assert got["stmt_ids"] == ["000003", "000007"], got
    assert got["class"] == VS.SIGN_DOES_NOT_BACK_ROW, got
    # 没查成不是 0
    unread = RD._closing_unsigned_signs(_rep({"statements_unsigned": {
        "checked": False, "reason": "夹具：这一格没查成"}}))
    assert unread["checked"] is False, unread
    assert unread["count"] is None, unread
    assert unread["stmt_ids"] == [], unread


def test_e_the_acceptance_page_shows_a_yellow_readout_and_the_sentence() -> None:
    """e：页面 C 块有黄档 + 那句「签在、判决地址对得上、但签不背书这一行」。"""
    page = (pathlib.Path(__file__).resolve().parents[1]
            / "ui" / "src" / "pages" / "Acceptance.tsx").read_text(encoding="utf-8")
    assert "closing.unsigned_signs" in page, "C 块没读这一档"
    assert "签不背书这一行" in page, page[:400]
    assert "badge-pending" in page, "黄档徽标不见了"
    assert "不并进「没送过 V」" in page, page[:400]
