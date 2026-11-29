# -*- coding: utf-8 -*-
"""判据 · 台账资产读数（业主 2026-11-28 裁定：M 按「命题台账的资产情况」判能不能成文）。

## 这一条钉什么

裁定逐字：

> 「究竟最后写什么由 M 判断，M 有责任根据命题台账的资产情况设定研究方向派人研究，
> 直至认为资产足够再派 G 成文」

于是框架欠 M 一条读数（不是闸）：逐条命题行的 `kind` / 有无稿 / 有无签 / 等级，
加上「论文计划要写什么」的对照。这一条判据钉四件事：

1. 逐条给全：签住的、有稿无签的、没有稿的那三种行，四样资产各是什么；
2. 对照给全：计划点名而台账里没有行的，报一条 `plan_item_without_ledger_row`；
3. 不给结论：返回里不许出现 `ready` / `sufficient` / `can_write` 这类替 M 下判断的键
   （`basis.sufficient` 是 M 自己写的那一格，抄录它不算我们下结论）；
4. 三态（反真空）：`statements` / 签台账 / 论文计划任一处读不到 ⇒ `checked=false`
   且 `gaps` 里有一条对应的码 —— 把「读不到」折成「没有缺口」必须红。

第 4 条的反真空用两条负控钉：① 把读数改回「折平」的形态喂给同一条判据 ⇒ 判据红；
② 把 `ledgerassets` 的签索引读数换成一个「读坏了却报 checked=True」的替身 ⇒ 判据红（端到端）。

## 为什么挂在 `conductor.state` 上

M 每一趟的第一次调用就是它（开工一屏）。读数在 `ledger_assets` 那一格里，与墙钟 / 预算
同一条"还能不能安排下一段活"的理由；本判据既调模块本体（细读），也调一次 `conductor.state`
（钉接线：那一格必须真的出现）。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import ledgerassets as LA
from agentflow.conductor import Conductor
from agentflow.store import Store
from agentflow.tools import build_registry

from _credential_fixture import issue_credential
from conftest import seed_statement_row

PROOF = "第一步，把方程改写成一个不动点问题；第二步，压缩映射给出唯一解。"
MANUSCRIPT = "manuscripts/F/f-proof-000000.md"
UNSIGNED_MANUSCRIPT = "manuscripts/F/f-proof-000001.md"


# ---------------------------------------------------------------- 夹具
def _ms_text(proof: str) -> str:
    return ("# 稿 000000\n\n## 命题\n\n设 X 是 Banach 空间。\n\n"
            f"## 证明\n\n{proof}\n\n## 依赖\n\n（空）\n")


class _Backend:
    """主控派活的执行体替身（与 `test_roster_registration_covers_every_path` 同一形状）。

    真机上这一段由 `LlmBackend` 跑循环；本判据判的是"派活真的落了台账行没有"，
    子代理跑成什么样不在射程内 —— 所以只回一个结果，不替换任何被测的那一段。
    """

    def call(self, role: str, action: str, params: object, *, token: object,
             instance: str = "", task_id: str = "") -> object:
        return {"outcome": "ok", "detail": "跑完了", "payload": {"ok": True}}


def _ws(tmp_path: pathlib.Path) -> dict:
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    # ① 签住的那一条（稿 + 真签文件，签的正文 sha 与稿里 `## 证明` 那一节逐字一致）
    signed = seed_statement_row(
        st, proof_text=PROOF, statement_full="定理 A：解映射连续", kind="theorem",
        label="定理 A", origin="own_result",
        line_range={"start": None, "end": None, "label": MANUSCRIPT})
    for rel, text in ((MANUSCRIPT, _ms_text(PROOF)),
                      (UNSIGNED_MANUSCRIPT, _ms_text("另一份稿，没有送审。"))):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    got = issue_credential(root, proof_text=PROOF,
                           statement_id=str(signed["stmt_id"]),
                           manuscript=MANUSCRIPT, artifact_path=MANUSCRIPT)
    assert got.get("written") is True or got.get("idempotent") is True, got
    # ② 有稿、没签的那一条
    unsigned = seed_statement_row(
        st, proof_text="另一份稿的正文", statement_full="定理 B：还没签",
        kind="theorem", label="定理 B", origin="own_result",
        line_range={"start": None, "end": None, "label": UNSIGNED_MANUSCRIPT})
    # ③ 连稿路径都没有的那一条（自产）
    bare = seed_statement_row(
        st, statement_full="定理 C：只在台账里", kind="theorem", label="定理 C",
        origin="own_result")
    return {"root": root, "store": st, "signed": signed, "unsigned": unsigned,
            "bare": bare}


def _write_basis(root: pathlib.Path, payload: dict) -> None:
    path = root / LA.ASSET_BASIS_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _three_state_problems(reading: dict) -> list[str]:
    """三态判据（纯函数：正控与负控喂同一条）。

    「读不到」必须在 `checked` 与 `gaps` 两处同时看得见：只看 `checked` 的话，
    一份把 `gaps` 折成空表的读数仍然能让「没有缺口」看起来成立。另外两条自洽性
    用来抓「折平」：`plan.checked=true` 却没有来源 ⇒ 那是「查过了、要写 0 条」的假象。
    """
    bad: list[str] = []
    if reading.get("statements", {}).get("checked") is False:
        if reading.get("checked") is not False:
            bad.append("statements 读不出来，但顶层 checked 仍是 True")
        if not any(g.get("code") == "ledger_unreadable"
                   for g in reading.get("gaps") or []):
            bad.append("statements 读不出来，但 gaps 里没有 ledger_unreadable")
    if reading.get("sign_index", {}).get("checked") is False:
        if reading.get("checked") is not False:
            bad.append("签台账没查成，但顶层 checked 仍是 True")
        if not any(g.get("code") == "sign_index_unreadable"
                   for g in reading.get("gaps") or []):
            bad.append("签台账没查成，但 gaps 里没有 sign_index_unreadable")
        if any(row.get("has_sign") is False and row.get("manuscripts")
               for row in reading.get("statements", {}).get("rows") or []):
            bad.append("签台账没查成，却有「有稿」的行被读成 has_sign=False"
                       "（「没查成」折成了「没有签」）")
    plan = reading.get("plan") or {}
    if plan.get("checked") is False:
        if not any(g.get("code") == "plan_unreadable"
                   for g in reading.get("gaps") or []):
            bad.append("论文计划读不到，但 gaps 里没有 plan_unreadable")
    elif plan.get("checked") is True and not str(plan.get("source") or ""):
        bad.append("plan.checked=True 却没有来源（source 空）⇒ 折平成了「计划里没有条目」")
    return bad


# ---------------------------------------------------------------- a：逐条 + 对照 + 三态
def test_a_the_reading_gives_each_statement_and_the_plan_gap(tmp_path: pathlib.Path) -> None:
    """a：逐条四样资产 + 计划对照 + 三态（本用例是全绿的那一侧）。"""
    env = _ws(tmp_path)
    _write_basis(env["root"], {
        "goal": "把两条定理写成论文",
        "scope": "本趟不写第三条",
        "sufficient": True,
        "why": "两条承重结果都有稿有签",
        "writes": [
            {"item": "定理 A", "ledger_id": f"stmt:{env['signed']['stmt_id']}",
             "assets": "有稿有签"},
            {"item": "定理 B", "ledger_id": f"stmt:{env['unsigned']['stmt_id']}",
             "assets": "有稿没签"},
            {"item": "定理 D", "ledger_id": "stmt:999999", "assets": "还没有这行"},
        ],
    })
    got = LA.ledger_assets(env["store"], str(env["root"]))

    assert got["checked"] is True, got
    assert _three_state_problems(got) == [], _three_state_problems(got)

    rows = {r["stmt_id"]: r for r in got["statements"]["rows"]}
    signed = rows[str(env["signed"]["stmt_id"])]
    assert signed["kind"] == "theorem"           # kind
    assert signed["has_manuscript"] is True      # 有无稿
    assert signed["manuscripts"] == [MANUSCRIPT]
    assert signed["has_sign"] is True            # 有无签（按（稿路径, 正文 sha）认）
    assert signed["in_plan"] is True             # 计划对照
    assert signed["sign_where"].startswith("out/vsigns/"), signed
    assert signed["grade"] == "", signed          # 等级：这一行还没落 bits.grade
    unsigned = rows[str(env["unsigned"]["stmt_id"])]
    assert unsigned["has_manuscript"] is True and unsigned["has_sign"] is False, unsigned
    bare = rows[str(env["bare"]["stmt_id"])]
    assert bare["has_manuscript"] is False and bare["has_sign"] is False, bare

    codes = [g["code"] for g in got["gaps"]]
    # 计划点名而台账里没有那一行 ⇒ 一条缺口（这一条正是真机 T2 的形态）
    want = [g for g in got["gaps"] if g["code"] == "plan_item_without_ledger_row"]
    assert [g["want"] for g in want] == ["stmt:999999"], want
    # 自产 + 无稿、自产 + 有稿无签，各一条
    assert "statement_without_manuscript" in codes, codes
    assert "manuscript_without_sign" in codes, codes
    assert got["plan"]["source"] == "asset_basis", got["plan"]
    assert got["counts"]["plan_wanted"] == 3, got["counts"]


def test_a_the_reading_never_carries_a_verdict_of_its_own(tmp_path: pathlib.Path) -> None:
    """a（续）：不许替 M 判「够不够」—— 返回里没有那一类键。

    `basis.sufficient` 是 M 自己写的那一格（抄录自述），本判据只禁框架自己算出来的结论键。
    """
    env = _ws(tmp_path)
    got = LA.ledger_assets(env["store"], str(env["root"]))
    banned = {"ready", "sufficient", "can_write", "enough", "verdict", "go"}
    assert not (banned & set(got)), sorted(banned & set(got))
    assert not (banned & set(got.get("plan") or {})), sorted(banned & set(got.get("plan") or {}))
    assert not (banned & set(got.get("counts") or {})), sorted(banned & set(got.get("counts") or {}))
    assert "由 M 判" in str(got.get("note") or ""), got.get("note")


def test_a_the_reading_is_wired_into_conductor_state(tmp_path: pathlib.Path) -> None:
    """a（续）：读数出现在 M 的读数面上（`conductor.state` 的 `ledger_assets`）。

    只调模块本体不够：接线断了的话 M 在真机上永远看不到这一屏，而模块自己的判据照样全绿。
    """
    from agentflow.tools.conductor_tools import conductor_state

    env = _ws(tmp_path)
    cond = Conductor(env["store"], policy=None, backend=_Backend())
    got = conductor_state(lambda: cond)
    data = dict(getattr(got, "data", {}) or {})
    assert "ledger_assets" in data, sorted(data)
    assets = dict(data["ledger_assets"])
    assert assets["checked"] is True, assets
    assert assets["statements"]["total"] >= 3, assets["statements"]
    assert set(assets) >= {"checked", "why", "statements", "plan", "basis",
                           "sign_index", "gaps", "counts", "dispatches"}, sorted(assets)


# ---------------------------------------------------------------- 三态的反真空
def test_the_unreadable_ledger_is_not_folded_into_no_gap(tmp_path: pathlib.Path) -> None:
    """三态之一：`statements` 读不出来 ⇒ checked=false + `ledger_unreadable`。

    这一条是「读不到不许折成没有缺口」的正控；负控见下面两条。
    """
    env = _ws(tmp_path)

    class _Broken:
        root = str(env["root"])

        def rows(self, name: str) -> list:
            if name == "statements":
                raise OSError("表目录读不出来")
            return env["store"].rows(name)

    got = LA.ledger_assets(_Broken(), str(env["root"]))
    assert got["statements"]["checked"] is False, got["statements"]
    assert got["checked"] is False, got["checked"]
    assert any(g["code"] == "ledger_unreadable" for g in got["gaps"]), got["gaps"]
    assert _three_state_problems(got) == [], _three_state_problems(got)

    # 负控①（折平）：把同一份读数改回「查过了、没有缺口」的形态 ⇒ 同一条判据必须红
    folded = {**got, "checked": True, "gaps": []}
    assert _three_state_problems(folded), "把「读不到」折成「没有缺口」竟然没红 ⇒ 这条判据是橡皮图章"


def test_a_broken_sign_index_is_null_not_false(tmp_path: pathlib.Path,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """三态之二：签台账读不出来 ⇒ 逐条 `has_sign=null`（不是 false）＋一条缺口；折叠必红。"""
    env = _ws(tmp_path)
    from agentflow import vsigns as VS

    def _boom(*_a: object, **_k: object) -> object:
        raise OSError("签目录读不出来")

    monkeypatch.setattr(VS, "signed_table", _boom)
    got = LA.ledger_assets(env["store"], str(env["root"]))

    def _signed_rows_are_null(reading: dict) -> None:
        """正控那条断言本身（抽成函数：负控要拿它去对「折平」的那一份读数）。"""
        with_ms = [r for r in reading["statements"]["rows"] if r["manuscripts"]]
        assert with_ms, reading["statements"]["rows"]
        assert {r["has_sign"] for r in with_ms} == {None}, with_ms

    assert got["sign_index"]["checked"] is False, got["sign_index"]
    assert got["checked"] is False
    _signed_rows_are_null(got)
    assert {r["has_sign"] for r in got["statements"]["rows"]
            if not r["manuscripts"]} == {False}, got["statements"]["rows"]
    assert any(g["code"] == "sign_index_unreadable" for g in got["gaps"]), got["gaps"]
    assert _three_state_problems(got) == [], _three_state_problems(got)

    # 负控②（端到端折平）：把 `ledgerassets` 的签索引实现换成「读坏了却报 checked=True」
    # 的替身 ⇒ 上面那条正控必须红。它证明判据绑在实现的返回值上，不是绑在一个常量上。
    monkeypatch.setattr(LA, "_sign_index",
                        lambda _root: {"checked": True, "by_sha": {}, "by_path": {},
                                       "problems": [], "why": ""})
    folded = LA.ledger_assets(env["store"], str(env["root"]))
    assert folded["sign_index"]["checked"] is True
    assert not any(g["code"] == "sign_index_unreadable" for g in folded["gaps"])
    with pytest.raises(AssertionError):
        _signed_rows_are_null(folded)


def test_the_missing_plan_is_not_folded_into_no_gap(tmp_path: pathlib.Path) -> None:
    """三态之三：两处计划都没有 ⇒ `plan.checked=false` + `plan_unreadable`。

    真机现场正是这一档：派 G 的那一刻 `out/report/ASSET-BASIS.json` 不存在、
    `out/package/MAPPING.json` 也还不存在（G 一个字都没写）⇒ 这一屏当时该说的是
    「读不到论文计划」，而不是「没有缺口」。
    """
    env = _ws(tmp_path)
    got = LA.ledger_assets(env["store"], str(env["root"]))
    assert got["plan"]["checked"] is False, got["plan"]
    assert got["plan"]["wanted"] == [], got["plan"]["wanted"]
    assert "读不到论文计划" in str(got["plan"]["why"]), got["plan"]["why"]
    assert any(g["code"] == "plan_unreadable" for g in got["gaps"]), got["gaps"]
    assert _three_state_problems(got) == [], _three_state_problems(got)

    # 负控③（折平）：把计划那一格改回「查过了、要写 0 条」⇒ 判据必须红。
    # 折平之后的形态是「`checked=true` 却没有任何来源」—— 判据的自洽那一条抓的就是它。
    folded = {**got, "plan": {**got["plan"], "checked": True},
              "gaps": [g for g in got["gaps"] if g["code"] != "plan_unreadable"]}
    assert _three_state_problems(folded), "把「计划读不到」折成「计划里没有条目」竟然没红"


def test_the_basis_is_m_is_own_record_and_reads_back(tmp_path: pathlib.Path) -> None:
    """`out/report/ASSET-BASIS.json` 是 M 自己写的那一格：读回来逐字是它写的。"""
    env = _ws(tmp_path)
    _write_basis(env["root"], {
        "goal": "写论文", "scope": "只写 A", "sufficient": False,
        "why": "B 还没签", "writes": [{"item": "定理 A", "ledger_id": "stmt:000000",
                                       "assets": "有稿有签"}]})
    got = LA.ledger_assets(env["store"], str(env["root"]))
    basis = got["basis"]
    assert basis["present"] is True and basis["checked"] is True, basis
    assert basis["sufficient"] is False, basis          # 抄 M 的自述，不改写
    assert basis["scope"] == "只写 A"
    assert basis["writes"][0]["item"] == "定理 A"
    assert got["plan"]["checked"] is True, got["plan"]

    # 解析不了 ≠ 没写：坏 JSON 必须落 checked=false 并说清是哪一份
    (env["root"] / LA.ASSET_BASIS_REL).write_text("{不是 JSON", encoding="utf-8")
    broken = LA.ledger_assets(env["store"], str(env["root"]))
    assert broken["basis"]["present"] is True and broken["basis"]["checked"] is False, broken["basis"]
    assert "读不出来" in broken["basis"]["why"], broken["basis"]["why"]
