# -*- coding: utf-8 -*-
"""WEBFIX3：AUDIT 剩下六条（F6 / F8 / F10 / F11 / F12 / F13）的判据。

## 这一份守什么

`temp/webui-audit/AUDIT-REPORT.md` 的 F6/F8/F10/F11/F12/F13 六条，逐条一条正控
（真文件 / 真端点）+ 一条负控（把关键那一句或那个参数改坏 ⇒ 必须报出来）。

| 判据 | 它钉的是 |
|---|---|
| ① `test_f6_*` | 只读档的文案与实现一致：`/api/` 七条写端点里六条 403、`cache/warm` 的试算档 200（行为由 `test_cache_warm_button_is_honest.py` 的 b 条钉，这里钉文案） |
| ② `test_f8_*` | 根在 `serve()` 钉死这件事有 API 读数（`machine.serving`），且页面没有假的切换 affordance（负控：塞一个按钮进去必须被抓到） |
| ③ `test_f10_*` | `unreadable` 那一档的 `reason` 带「为什么恒这样」与「怎么修」；负控：只写「索引不在盘上」那半句必须被判缺 |
| ④ `test_f11_*` | `GET /api/actions` 真的读得到台账（最新在前 / 分页 / `has_more` / 三态）；负控：`limit=0` 与非法值必须 400 |
| ⑤ `test_f12_*` | 摘要档每栏最多 `SUMMARY_ROWS` 行、`rows_total` 是真实总数、字段一个不删；负控：`limit=abc` 必须 400 |
| ⑥ `test_f13_*` | 答完之后页面明示「回答已记录」+ 给「继续」按钮（且只在那一趟没在跑时才给）；负控：改前那种「答完什么都不说」的源码必须红 |

## 为什么不把 F10 / F6 的 patch 直接落

`webui/server.py` 与 `cli.py` 这一批由别的路独占（三线并行）。本路的 patch 在
`temp/webfix3/patches/`，落法见那份报告；本文件的 F10 判据钉的是真身
`readers.run_index_reason`（patch 只是把它接进端点）。
"""
from __future__ import annotations

import http.client
import json
import pathlib
import threading
from contextlib import contextmanager
from typing import Any, Iterator

import pytest

from agentflow.store import Store
from agentflow.webui import readers as R

REPO = pathlib.Path(__file__).resolve().parents[1]
UI_SRC = REPO / "ui" / "src"


# ====================================================================== 夹具
@contextmanager
def _server(root: pathlib.Path) -> Iterator[str]:
    """起一个真服务（判据走 HTTP：端点没登记进 ROUTES 这类缺陷只有走 HTTP 才看得见）。"""
    from agentflow import webui as W

    srv = W.serve(root, host="127.0.0.1", port=0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"{srv.server_address[0]}:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5.0)


def _get(base: str, path: str) -> tuple[int, Any]:
    conn = http.client.HTTPConnection(base, timeout=60)
    try:
        conn.request("GET", path, headers={"Accept": "application/json"})
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except ValueError:
            body = raw
        return resp.status, body
    finally:
        conn.close()


def _ws(tmp: pathlib.Path) -> pathlib.Path:
    """一个空但初始化过的工作区（表都在、0 行）。"""
    root = tmp / "ws"
    root.mkdir()
    Store(root).init()
    return root


def _ui_text(rel: str) -> str:
    path = UI_SRC / rel
    assert path.is_file(), f"{rel} 不在盘上（判据失去对象）"
    return path.read_text(encoding="utf-8")


# ====================================================================== ① F6 文案
#: 只读档那句文案里必须点名的三件事：试算档 / 那个参数 / 它回 200（不写盘）。
_F6_WORDS = ("试算", "dry_run", "200")


def _f6_problems(text: str) -> list[str]:
    """只读档的文案是不是把「六条 403 + 试算例外」说全了（F6）。

    判定口径：要同时出现「试算 / dry_run / 200」三样，也要出现 403（常态那一半），
    并且不许再出现「写端点一律 403」这种与实现相反的绝对句 —— 那句正是本批要修的。
    """
    problems: list[str] = []
    flat = "".join(text.split())
    if "七条写端点一律403" in flat:
        problems.append("文案还在说「七条写端点一律 403」（cache/warm 的试算档回 200，与实现相反）")
    if "写端点一律403" in flat and "试算" not in flat:
        problems.append("文案还在说「写端点一律 403」且没提试算例外")
    missing = [w for w in _F6_WORDS if w not in text]
    if missing:
        problems.append(f"只读档那段文案没把试算例外说全，缺 {missing}")
    if "403" not in text:
        problems.append("文案没写「其余都 403」这一半（只说了例外、没说常态）")
    return problems


def test_f6_the_read_only_wording_matches_the_implementation() -> None:
    """① 正控：说明页那份文案与实现一致。

    行为那一半由既有判据钉着（`tests/test_cache_warm_button_is_honest.py` 的 b 条：
    无 `--allow-writes` + `dry_run=1` ⇒ 200 且只给计划）—— 这里不重复那个实验，
    只钉「文案有没有跟上」。
    """
    help_src = _ui_text("pages/Help.tsx")
    assert _f6_problems(help_src) == [], _f6_problems(help_src)
    # 缓存面板的读数（`/api/cache` 的 writes_reason）也点名了试算不写盘这件事。
    cache_src = (REPO / "src" / "agentflow" / "webui" / "cacheface.py").read_text(encoding="utf-8")
    assert "试算" in cache_src and "不写盘" in cache_src, "缓存面板的文案里没说清试算不写盘"


def test_f6_negative_control_catches_the_old_absolute_claim() -> None:
    """① 负控：改前那句「七条写端点一律 403」必须被判红。"""
    old = "缺省只读，不开这一档时写端点一律 403"
    problems = _f6_problems(old)
    assert problems, "改前那句居然通过了"
    assert any("试算" in p or "403" in p for p in problems), problems
    # 只说了例外、没说「其余 403」也要红（只写一半同样是漂移）。
    half = "试算 dry_run 回 200"
    assert _f6_problems(half), "只说了一半却没红"


# ====================================================================== ② F8 根钉死
#: 假切换 affordance 的形态：一段「像按钮 / 下拉 / 链接」的代码 + 切换工作区的字。
_FAKE_SWITCH = ("切换工作区", "换工作区", "switchWorkspace", "workspace-select", "change-root")


def _fake_switch_problems(src: str) -> list[str]:
    """页面里有「切换工作区」的控件吗（F8 的裁定：没有入口就不许造一个）。

    只认「这句话落在可点元素里面」这一种形态（`<button>` / `<select>` / `<a>` 里，
    或同一行带 `onClick`）—— 纯说明文字（「要换工作区请重启服务」）不算，那正是
    本批要写的那句话。逐行扫：开标签记下来、闭标签清掉，于是「顶栏那句说明」
    不会因为隔壁 nav 有 `<a>` 就被误判。
    """
    problems: list[str] = []
    inside = False
    for line in src.splitlines():
        opened = any(tag in line for tag in ("<button", "<select", "<a "))
        closed = any(tag in line for tag in ("</button>", "</select>", "</a>"))
        in_element = inside or opened or closed
        if opened and not closed:
            inside = True
        if closed:
            inside = False
        hit = next((n for n in _FAKE_SWITCH if n in line), "")
        if hit and (in_element or "onClick" in line):
            problems.append(f"页面里出现了可点的「切换工作区」控件（{hit}）：{line.strip()[:80]}")
    return problems


def test_f8_the_root_is_pinned_and_the_page_has_no_fake_switch(tmp_path: pathlib.Path) -> None:
    """② 正控：`machine.serving` 把「钉死」这件事说清，页面没有任何切换控件。"""
    root = _ws(tmp_path)
    got = R.machine_face(root)["serving"]
    assert got["pinned"] is True, got
    assert got["pinned_by"] == "serve()", got
    assert got["switch_in_page"] is False, got
    assert got["root"] == str(pathlib.Path(root).resolve()), got
    for word in ("--root", "重启"):
        assert word in got["switch_how"], (word, got["switch_how"])
    # 页面那一半：`ui/src` 里没有可点的「切换工作区」控件（整棵树扫，不是只看一页）。
    bad: list[str] = []
    for path in sorted(UI_SRC.rglob("*.ts*")):
        bad.extend(f"{path.relative_to(UI_SRC)}: {p}"
                   for p in _fake_switch_problems(path.read_text(encoding="utf-8")))
    assert bad == [], bad
    # 与「没有入口」配套的那句说明书必须在：根在启动时钉死、要换就重启并换 --root。
    main_src = _ui_text("main.tsx")
    assert "--root" in main_src and "钉死" in main_src, (
        "顶栏没写「根在启动时钉死、换要重启并换 --root」")


def test_f8_negative_control_catches_a_fake_switch_control() -> None:
    """② 负控：塞一个「点了没反应」的切换按钮 ⇒ 同一套扫描必须抓到它。"""
    fake = '<button type="button" onClick={switchWorkspace}>切换工作区</button>'
    assert _fake_switch_problems(fake), "假按钮居然通过了"
    # 说明文字（不可点）不许被误判 —— 否则真页面里那句「要换请重启」会被当成缺陷。
    assert _fake_switch_problems("要换工作区请重启服务，并换 --root") == []


# ====================================================================== ③ F10 run-index
def test_f10_the_unreadable_reason_says_why_and_how(tmp_path: pathlib.Path) -> None:
    """③ 正控：`unreadable` 那一档的 `reason` 既有「为什么恒这样」，也有「怎么修」。"""
    doc = {"tri": "unreadable", "reason": "索引不在盘上（还没建）：x/index/run-index.json"}
    got = R.run_index_reason(tmp_path, doc)
    assert got.startswith("索引不在盘上"), got   # 原有那半句一个字不改（既有判据按子串断言）
    for word in ("为什么", "怎么修", "rebuild-run-index", "/api/run-digest", "常态"):
        assert word in got, (word, got)
    assert R.RUN_INDEX_REBUILD_CMD.split()[0] == "agentflow", R.RUN_INDEX_REBUILD_CMD
    # 没会话那一档说的是另一句话（不是「索引不在盘上」那一段）。
    na = R.run_index_reason(tmp_path, {"tri": "not_applicable", "reason": ""})
    assert "一场会话都没有" in na and "rebuild-run-index" not in na, na
    assert not na.startswith("——"), na


def test_f10_negative_control_catches_a_bare_reason() -> None:
    """③ 负控：只写「索引不在盘上」那半句（改前形态）必须被判缺「怎么修」。"""
    bare = "索引不在盘上（还没建）：x/index/run-index.json"
    missing = [w for w in ("为什么", "怎么修", "rebuild-run-index") if w not in bare]
    assert missing, "改前那句被当成完整理由了"


# ====================================================================== ④ F11 操作历史
def _write_actions(root: pathlib.Path, rows: list[dict[str, Any]]) -> pathlib.Path:
    path = root / "web-actions.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return path


def _action_row(at: str, endpoint: str, ok: bool) -> dict[str, Any]:
    return {"at": at, "kind": "web_action", "endpoint": endpoint, "source": "127.0.0.1",
            "params": {"body": "x"}, "params_sha256": "0" * 64,
            "result": "ok" if ok else "拒绝",
            "tri": "computed" if ok else "not_applicable", "ok": ok,
            "http": 200 if ok else 403}


def test_f11_the_operations_ledger_has_a_reader(tmp_path: pathlib.Path) -> None:
    """④ 正控：`/api/actions` 读得到那本台账（最新在前、分页、三态）。"""
    root = _ws(tmp_path)
    _write_actions(root, [_action_row(f"2026-11-21T22:2{i}:00+08:00", "/api/task", i % 2 == 0)
                          for i in range(5)])
    with _server(root) as base:
        code, page1 = _get(base, "/api/actions?limit=2")
        assert code == 200, (code, page1)
        assert page1["tri"] == "computed", page1
        assert page1["total"] == 5, page1
        assert page1["order"] == "newest_first", page1
        assert [r["at"][14:16] for r in page1["rows"]] == ["24", "23"], page1["rows"]
        assert page1["has_more"] is True, page1
        code, page2 = _get(base, "/api/actions?limit=2&offset=2")
        assert code == 200, (code, page2)
        assert [r["at"][14:16] for r in page2["rows"]] == ["22", "21"], page2["rows"]
        code, page3 = _get(base, "/api/actions?limit=2&offset=4")
        assert code == 200 and page3["rows"] and page3["has_more"] is False, page3
        # 行里那十个键一个不少（写侧 `audit.record_action` 的形状）。
        assert set(page1["rows"][0]) == {
            "at", "kind", "endpoint", "source", "params", "params_sha256",
            "result", "tri", "ok", "http"}, sorted(page1["rows"][0])
    # 台账不在盘上 ⇒ `not_applicable` + 0 行 + 理由逐字写「还没建」。
    # 它不许折成 `computed` + 0 行 + 空 reason（那会把「文件没建」读成「0 条动作」）。
    empty = tmp_path / "empty"
    empty.mkdir()
    Store(empty).init()
    with _server(empty) as base2:
        code, got = _get(base2, "/api/actions")
    assert code == 200 and got["tri"] == "not_applicable" and got["total"] == 0, got
    assert "还没建" in got["reason"], got
    assert got["path"].endswith("web-actions.jsonl"), got
    # 反真空：文件在、但是空文件 ⇒ `computed` + 理由说「在盘上、一行都没有」，
    # 与「还没建」不是同一档（两条理由不许互相顶替）。
    (empty / "web-actions.jsonl").write_text("", encoding="utf-8")
    with _server(empty) as base2:
        _code2, got2 = _get(base2, "/api/actions")
    assert got2["tri"] == "computed" and got2["total"] == 0, got2
    assert "空文件" in got2["reason"], got2
    assert got2["tri"] != got["tri"] and got2["reason"] != got["reason"], (got, got2)
    # 路由表里必须有它。
    from agentflow.webui import routes

    assert "/api/actions" in routes.patterns(), routes.patterns()


def test_f11_negative_control_bad_pagination_is_400(tmp_path: pathlib.Path) -> None:
    """④ 负控：`limit=0` / 非整数 / 负数 ⇒ 400（不许静默回一页空的）。"""
    root = _ws(tmp_path)
    with _server(root) as base:
        for query in ("limit=0", "limit=abc", "offset=-1", "offset=x"):
            code, got = _get(base, f"/api/actions?{query}")
            assert code == 400, (query, code, got)
            assert got.get("ok") is False, (query, got)
            assert "不合法" in str(got.get("reason")), (query, got)


# ====================================================================== ⑤ F12 分页
def test_f12_summary_caps_rows_and_projection_names_what_it_dropped(
        tmp_path: pathlib.Path) -> None:
    """⑤ 正控：摘要档每栏 ≤ `SUMMARY_ROWS` 行、`rows_total` 是真总数；
    compact 档省字段但把「省了哪些 / 截了哪些」写成机器读数，`?full=1` 全字段齐全。"""
    out = {"statements": [{"i": i} for i in range(50)],
           "relations": [{"i": i} for i in range(3)]}
    R.page_columns(out, ("statements", "relations"), limit=R.SUMMARY_ROWS, offset=0)
    assert len(out["statements"]) == R.SUMMARY_ROWS == 20, len(out["statements"])
    assert len(out["relations"]) == 3, "没到上限的栏不该被切"
    assert out["rows_total"] == {"statements": 50, "relations": 3}, out["rows_total"]
    assert out["rows_mode"] == "page" and out["rows_offset"] == 0, out
    # 偏移：从第 20 行起接着给。
    out2 = {"statements": [{"i": i} for i in range(50)]}
    R.page_columns(out2, ("statements",), limit=20, offset=20)
    assert [r["i"] for r in out2["statements"]] == list(range(20, 40)), out2["statements"]
    # 全量档（缺省）行为不变：一行都不切、`rows_mode="full"`。
    full = {"statements": [{"i": i} for i in range(50)]}
    R.page_columns(full, ("statements",))
    assert len(full["statements"]) == 50 and full["rows_mode"] == "full", full

    # 端点那一半：顶层键集合（compact vs full）必须完全一致 —— 变的只是行里的字段，
    # 而「省了哪些 / 截了哪些」由 `rows_omitted` / `rows_clipped` / `rows_nested` 点名。
    root = _ws(tmp_path)
    with _server(root) as base:
        code_compact, got_compact = _get(base, "/api/evidence")
        code_sum, got_sum = _get(base, "/api/evidence?summary=1")
        code_full, got_full = _get(base, "/api/evidence?full=1")
        code_art, got_art = _get(base, "/api/artifacts?summary=1")
        code_art_full, got_art_full = _get(base, "/api/artifacts?full=1")
    assert (code_compact == code_sum == code_full == code_art == code_art_full == 200), (
        code_compact, code_sum, code_full, code_art, code_art_full)
    assert set(got_compact) == set(got_sum) == set(got_full), (
        sorted(set(got_compact) ^ set(got_sum)), sorted(set(got_sum) ^ set(got_full)))
    assert got_sum["rows_mode"] == "page" and got_sum["rows_limit"] == R.SUMMARY_ROWS, got_sum
    assert got_compact["rows_mode"] == "full" and got_compact["rows_limit"] == 0, got_compact
    assert got_compact["rows_fields"] == "compact", got_compact["rows_fields"]
    assert got_full["rows_fields"] == "full" and got_full["rows_omitted"] == {}, got_full
    assert got_full["rows_clipped"] == {} and got_full["rows_nested"] == {}, got_full
    for key in ("statements", "conjectures", "experiments", "documents",
                "review_findings", "relations", "verifications", "secretary"):
        assert key in got_sum and key in got_full, key
        assert len(got_sum[key]) <= R.SUMMARY_ROWS, (key, len(got_sum[key]))
    # compact 真的省了东西：有命题行时 `quote_reason` 在省略名单里，`full=1` 带回来。
    if got_compact["statements"]:
        assert "quote_reason" in got_compact["rows_omitted"].get("statements", []), (
            got_compact["rows_omitted"])
        assert any("quote_reason" in row for row in got_full["statements"]), (
            "full=1 没把 quote_reason 带回来")
    # 截断不静默：行上有 `<字段>_truncated` 与 `<字段>_chars` 两格。
    if got_compact["rows_clipped"]:
        for col, fields in got_compact["rows_clipped"].items():
            for field in fields:
                assert any(f"{field}_truncated" in row and f"{field}_chars" in row
                           for row in got_compact[col]), (col, field, got_compact[col][:1])
    # 产物面同一口径（它走 facecache：compact / full / 行窗口是三组键，不许互相命中）。
    assert got_art["rows_mode"] == "page" and got_art["rows_fields"] == "compact", got_art
    assert got_art_full["rows_fields"] == "full", got_art_full
    for key in ("ledger", "ledger_verify", "handoffs", "checks", "secretary",
                "products", "experiment_spots", "code_exp", "tasks"):
        assert key in got_art, key
        assert len(got_art[key]) <= R.SUMMARY_ROWS, (key, len(got_art[key]))


def test_f12_negative_control_bad_paging_is_400(tmp_path: pathlib.Path) -> None:
    """⑤ 负控：`limit=abc` / `offset=-1` ⇒ 400（两个面各一遍）。"""
    root = _ws(tmp_path)
    with _server(root) as base:
        for path in ("/api/evidence?limit=abc", "/api/evidence?offset=-1",
                     "/api/artifacts?limit=abc", "/api/artifacts?offset=-1"):
            code, got = _get(base, path)
            assert code == 400, (path, code, got)
            assert "不合法" in str(got.get("reason")), (path, got)


# ====================================================================== ⑥ F13 答完
_F13_WORDS = ("回答已记录", "继续", "resume", "answeredRunning")


def _f13_problems(text: str) -> list[str]:
    """答完之后页面有没有把「它不会自己动」说出口、并给一个「继续」（F13）。"""
    problems: list[str] = []
    missing = [w for w in _F13_WORDS if w not in text]
    if missing:
        problems.append(f"Home.tsx 缺这几样（答完之后那一格）：{missing}")
    if "postRun(" not in text or "resume: true" not in text:
        problems.append("「继续」没有真的走 POST /api/run + resume")
    return problems


def test_f13_answering_says_it_and_offers_continue() -> None:
    """⑥ 正控：Home 页答完之后明示「回答已记录」，并给一个「继续（接着干）」。"""
    src = _ui_text("pages/Home.tsx")
    assert _f13_problems(src) == [], _f13_problems(src)
    # 反真空：那一格按「刚答的那一条自己的会话」取读数（不是当前选中的那一段）。
    assert "answered.sid" in src, "没有按「刚答的那一条自己的会话」取读数"
    # 只有在「那一段没在跑」时才给按钮：`answeredRunning` 必须在三元里分档。
    assert "answeredRunning ?" in src, "没有按「这一段在不在跑」分档"


def test_f13_negative_control_catches_the_old_silent_flow() -> None:
    """⑥ 负控：改前那种「答完只刷一下、什么都不说」的源码必须被判红。"""
    old = ("postAnswer({ qid: firstQ.qid, sid: firstQ.sid, custom: body, selected: [] })"
           ".then((got) => { done(faceOfOutcome(got)); })")
    problems = _f13_problems(old)
    assert problems, "改前那段居然通过了"
    assert any("缺这几样" in p for p in problems), problems


# ====================================================================== 判据自己的反真空
def test_the_criteria_are_not_vacuous() -> None:
    """反真空：六条判据的对象都在盘上 / 都能被读到（否则上面六条全是空话）。"""
    for rel in ("pages/Help.tsx", "pages/Home.tsx", "pages/Machine.tsx", "main.tsx"):
        assert (UI_SRC / rel).is_file(), rel
    assert 0 < R.SUMMARY_ROWS < 100, R.SUMMARY_ROWS
    assert R.ACTIONS_PAGE_DEFAULT > 0, R.ACTIONS_PAGE_DEFAULT
    # 负控函数各自真的会报（喂一个明显的坏输入）。
    assert _f6_problems("写端点一律 403") != []
    assert _fake_switch_problems("<button onClick={x}>切换工作区</button>") != []
    assert _f13_problems("") != []
    with pytest.raises(AssertionError):
        _ui_text("pages/NoSuchPage.tsx")
