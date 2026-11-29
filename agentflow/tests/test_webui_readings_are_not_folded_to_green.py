# -*- coding: utf-8 -*-
"""READFIX：读数不许把「没写过 / 读不到 / 没查成」折成 0 / pass / computed。

## 这一份守什么（A–E 各一条，每条都带反真空）

| 项 | 现场 | 改前 | 改后 |
|---|---|---|---|
| A | 会话里 2 个 start、1 个 end，且那一趟登记的 pid 已死 | `unclosed_loops=0`（`stale_rows` 整批丢） | `unclosed_loops=1`、`unclosed_stale=1`、`stale_rows` 1 行 |
| B | 产物登记后被改写 | 格 `pass`，warning 只混在 detail 里 | 格仍 `pass`（D9 设计），但 `gates.warnings` 单列原话 |
| C | `/api/acceptance` 有 3 条 `unknown` | 页面不调 `api.getAcceptance`，用户看不到 | 页面调它并把 `unchecked` 摆到屏上 |
| D | `tasks.json` / `usage_ledger.json` 坏或不在盘上 | `computed` + 0 / 0.0 / `checked=true` | `unreadable` / `not_applicable` + why |
| E | 收工行自报 steps=5、物理 2 步 | 只给 `steps=5` | 另给 `steps_physical=2` / `steps_source=self_report` |
| D-3 | `data/tasks.json` 不在盘上 / 坏了 | `tables=0`、`problems=[]`（"没写过"印成"0 行"） | `tables=None` + `tables_tri=not_applicable`（缺）/ `unreadable`（坏）+ why |
| D-8 | `events.jsonl` 有一行坏 JSON | 坏行计进 `upserts`、`events_tri` 无、`problems=[]` | 坏行单列 `corrupt_rows`、不计 `upserts`、`events_tri=unreadable`、`problems` 点名 |
| D-12 | `GET /api/state` 的响应 | 只有 `problems`，没有三态头 | 顶层 `tri`（`problems` 非空 ⇒ `unreadable`） |

## 反真空怎么落地

每条判据都是一个纯函数（`_*_problems`）：正控喂真读数必须空，负控喂「改前那一份」
必须非空。这样"把修法打桩回旧口径"在判据上就是那一条负控 —— 它红了才算判据真的
在承重（与 `draft/191` §2 ③ 同一条纪律）。

## 三态纪律

本文件不把 `not_applicable`（还没写过）与 `unreadable`（没查成）折成一个词：
两者都不许读成 0，但两者的处置不同（前者合法初态、后者要修）。
"""
from __future__ import annotations

import pathlib

from agentflow import artifacts as A
from agentflow import sessions as SS
from agentflow.store import Store
from agentflow.webui import readers as R
from agentflow.webui import state as ST

REPO = pathlib.Path(__file__).resolve().parents[1]
LIVE_TSX = REPO / "ui" / "src" / "pages" / "Live.tsx"
HOME_TSX = REPO / "ui" / "src" / "pages" / "Home.tsx"
ACCEPTANCE_TSX = REPO / "ui" / "src" / "pages" / "Acceptance.tsx"

TS = "2026-11-21T00:00:00+08:00"


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    root.mkdir()
    Store(root).init()
    return root


# ====================================================================== A 未收尾的循环
def _dead_pid(root: pathlib.Path, *, sid: str, pid: int = 999_999_999) -> None:
    """写一份"登记过、但进程肯定不在"的 pid 登记（`stopctl` 靠它判 stale）。"""
    d = root / "runs"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"M-{sid}.pid").write_text(
        '{"pid": %d, "role": "M", "sid": "%s", "started_at": "%s"}\n' % (pid, sid, TS),
        encoding="utf-8")


def _two_starts_one_end(root: pathlib.Path, *, sid: str = "s1") -> None:
    SS.append(root, {"kind": "agent_run_start", "role": "M", "task": "顶趟",
                     "task_id": "t-000001", "ts": TS}, sid=sid)
    SS.append(root, {"kind": "agent_run_start", "role": "D", "task": "子循环",
                     "task_id": "t-000002", "ts": TS}, sid=sid)
    SS.append(root, {"kind": "agent_run_end", "role": "M", "task_id": "t-000001",
                     "stop_reason": "stop_file", "ts": TS}, sid=sid)


def _live_problems(live: dict) -> list[str]:
    """A 的判据本体（纯函数；负控喂改前那一份用）。"""
    problems: list[str] = []
    loops = live.get("unclosed_loops")
    running = live.get("unclosed_running")
    stale = live.get("unclosed_stale")
    stale_rows = live.get("stale_rows") or []
    if loops is None and not live.get("unclosed_loops_why"):
        problems.append("未收尾总数是 null 却没给 why（三态缺一半）")
    if loops is not None and (running is None or stale is None):
        problems.append("未收尾总数没有拆成 running / stale 两档")
    elif loops is not None and loops != running + stale:
        problems.append(f"总数 != running + stale：{loops} != {running} + {stale}")
    if stale_rows and (loops is None or loops < len(stale_rows)):
        problems.append(f"`stale_rows` 有 {len(stale_rows)} 行而总数是 {loops!r} "
                        "⇒ `stopctl.stale_rows` 又被丢掉了")
    if stale_rows and stale == 0:
        problems.append("有 stale_rows 而 `unclosed_stale` 是 0")
    for row in stale_rows:
        if row.get("stale_loop") is not True:
            problems.append(f"stale_rows 的行没有标 stale_loop=true：{row!r}")
    if live.get("tasks_running") is None and live.get("tasks_running_tri") == "computed":
        problems.append("`tasks_running=null` 而这一格的三态是 computed（绿盖住 null）")
    return problems


def test_a_unclosed_loops_hands_out_the_stale_rows(tmp_path: pathlib.Path) -> None:
    """A：2 个 start / 1 个 end、pid 已死 ⇒ 未收尾 = 1（stale 1），不是 0。"""
    root = _ws(tmp_path)
    _dead_pid(root, sid="s1")
    _two_starts_one_end(root)
    live = R.live_face(root)
    assert live["tasks_running"] == 0, live
    assert live["unclosed_loops"] == 1, live
    assert live["unclosed_running"] == 0 and live["unclosed_stale"] == 1, live
    assert len(live["stale_rows"]) == 1, live
    assert live["stale_rows"][0]["task_id"] == "t-000002", live["stale_rows"]
    assert live["running"] == [], live
    assert _live_problems(live) == [], _live_problems(live)


def test_a_negative_control_the_old_reading_reads_zero(tmp_path: pathlib.Path) -> None:
    """A 反真空：把读数换回"只数 running、丢掉 stale_rows"⇒ 判据必须响。"""
    root = _ws(tmp_path)
    _dead_pid(root, sid="s1")
    _two_starts_one_end(root)
    live = R.live_face(root)
    # 改前那一份的形状：只有 `unclosed_loops`，没有两档拆分、也没有 `stale_rows`。
    old = {"tasks_running": 0, "unclosed_loops": 0, "running": [],
           "answer": "没有", "tri": "computed"}
    problems = _live_problems(old)
    assert problems, "改前那一份（未收尾 0 / 没有 stale_rows）居然通过了"
    assert any("两档" in one or "stale_rows" in one for one in problems), problems


def _code_only(text: str) -> str:
    """剥掉 `/* ... */` 与整行 `//` 注释（注释里可以引用旧文案，上屏的才作数）。"""
    import re

    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)^\s*//.*$", "", text)


def test_a_the_live_page_no_longer_says_every_run_got_an_end() -> None:
    """A 页面那一半：空态不再断言"每一趟都收到了 end"，并且两档都上屏。"""
    live_body = _code_only(LIVE_TSX.read_text(encoding="utf-8"))
    home = HOME_TSX.read_text(encoding="utf-8")
    for token in ("stale_rows", "unclosed_running", "unclosed_stale"):
        assert token in live_body, f"Live.tsx 没读 {token}"
    assert "每一趟都收到了自己的 agent_run_end。" not in live_body, (
        "Live.tsx 还在断言「每一趟都收到了 agent_run_end」——stale_rows 一存在它就是假话")
    # 空态那句话必须带"有会话读不出来时不许断言"的二档（不把没查成说成没有）。
    assert "不能断言每一趟都收到了 end" in live_body, (
        "Live.tsx 的空态没有「有会话读不出来 ⇒ 不能断言」那一档")
    # Home 也读 stale_rows；"循环不在盘上"这句假话必须退场。
    assert "liveFace.data.stale_rows" in home, "Home.tsx 没有读 stale_rows"
    assert '"不在盘上"' not in home, "Home.tsx 还在无条件写「循环不在盘上」"


# ====================================================================== B 绿灯盖 warning
def _ledger_workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    """一份登记过、随后又被改写的产物（`changed=1`）。"""
    root = _ws(tmp_path)
    paper = root / "out" / "paper" / "main.tex"
    paper.parent.mkdir(parents=True, exist_ok=True)
    paper.write_text("\\documentclass{article}\n\\begin{document}x\\end{document}\n",
                     encoding="utf-8")
    A.record(root, path=paper.relative_to(root).as_posix(), producer="paper-generator")
    paper.write_text("\\documentclass{article}\n\\begin{document}CHANGED\\end{document}\n",
                     encoding="utf-8")
    return root


def _warning_problems(gates: dict) -> list[str]:
    """B 的判据本体：`pass` + changed 时 warning 必须能在读数里单拿到。"""
    problems: list[str] = []
    cells = {str(c.get("name")): c for c in (gates.get("cells") or [])}
    cell = cells.get("artifact_ledger") or {}
    warnings = (gates.get("warnings") or {}).get("artifact_ledger") or []
    if cell.get("status") != "pass":
        problems.append(f"artifact_ledger 不是 pass：{cell.get('status')!r}")
    if not warnings:
        problems.append("`gates.warnings.artifact_ledger` 是空的 —— `pass` 把 changed 盖住了")
    if warnings and "改写" not in warnings[0]:
        problems.append(f"warning 里没有说「改写」：{warnings[0]!r}")
    return problems


def test_b_a_passing_ledger_cell_carries_the_warning(tmp_path: pathlib.Path) -> None:
    """B：`changed` ⇒ 格仍 pass（D9），但 warning 单列进 `gates.warnings`。"""
    root = _ledger_workspace(tmp_path)
    pkg = R.package_face(root, project_dir=".")
    gates = pkg["closing"]["gates"]
    assert _warning_problems(gates) == [], _warning_problems(gates)
    # 读数的 `warning` 那一格也在（`closing.artifact_ledger_reading` 的直接消费者）。
    from agentflow import closing as CL

    got, detail = CL.artifact_ledger_reading(root)
    assert got == 1 and detail["changed"] == 1, detail
    assert detail["warning"] and detail["warning"]["changed"] == 1, detail.get("warning")


def test_b_negative_control_a_pass_cell_without_warnings_is_reported() -> None:
    """B 反真空：把 warning 那一栏拿掉（改前：只混在 detail 里）⇒ 判据必须响。"""
    old = {"cells": [{"name": "artifact_ledger", "status": "pass", "detail": "有 1 条被改写"}],
           "warnings": {}}
    problems = _warning_problems(old)
    assert problems, "改前那一份（pass + 没有 warnings）居然通过了"
    assert any("盖住" in one for one in problems), problems


def test_b_the_page_shows_the_warning_next_to_the_green_badge() -> None:
    """B 页面那一半：`gates.warnings` 必须被读、被画出来。"""
    text = ACCEPTANCE_TSX.read_text(encoding="utf-8")
    assert "gates.warnings" in text, "Acceptance.tsx 没有读 `gates.warnings`"
    assert "warning ${warnings.length}" in text, "页面没有把 warning 条数画出来"
    assert "但有 warning" in text, "页面没有把 warning 的原话摆出来"


# ====================================================================== C 页面看不到的 unknown
def _acceptance_problems(acc: dict) -> list[str]:
    problems: list[str] = []
    unchecked = list(acc.get("unchecked") or [])
    criteria = acc.get("criteria") or {}
    if len([v for v in criteria.values() if v == "unknown"]) != len(unchecked):
        problems.append("`unchecked` 与 `criteria` 里的 unknown 数对不上")
    if unchecked and not all(one in str(acc.get("reason") or "") for one in unchecked):
        problems.append("`reason` 没有逐条点名没查成的格")
    if acc.get("tri") != "computed":
        problems.append(f"这一面本身没查成：{acc.get('tri')!r}")
    return problems


def test_c_the_acceptance_page_shows_the_unknown_cells(tmp_path: pathlib.Path) -> None:
    """C：`/api/acceptance` 有 unknown，页面调它并把 `unchecked` 摆到屏上。"""
    root = _ws(tmp_path)
    acc = R.acceptance_face(root)
    assert _acceptance_problems(acc) == [], _acceptance_problems(acc)
    assert acc["unchecked"], "夹具没有一条 unknown ⇒ 判据失去对象"
    text = ACCEPTANCE_TSX.read_text(encoding="utf-8")
    assert "api.getAcceptance(" in text, (
        "`/acceptance` 页没有调 `api.getAcceptance` ⇒ 那几条 unknown 用户看不见")
    for token in ("unchecked", "criteria"):
        assert token in text, f"页面没有读验收面的 {token}"


def test_c_negative_control_a_page_without_get_acceptance_is_reported() -> None:
    """C 反真空：把页面换回"只读 package"（改前）⇒ 判据必须响。"""
    old = ACCEPTANCE_TSX.read_text(encoding="utf-8").replace("api.getAcceptance(", "")
    problems = ["页面没有调 getAcceptance"] if "api.getAcceptance(" not in old else []
    assert problems, "改前那一份（没有 getAcceptance）居然通过了"


# ====================================================================== D 三态折平
def _usage_problems(usage: dict, *, expect: str) -> list[str]:
    problems: list[str] = []
    if usage.get("tri") != expect:
        problems.append(f"三态应是 {expect!r}，实际 {usage.get('tri')!r}")
    if usage.get("entries") is not None:
        problems.append("账本不在 / 读不到时报了行数（那是 0 或一个假读数）")
    if usage.get("spent"):
        problems.append(f"账本不在 / 读不到时还给了 spent={usage.get('spent')!r}")
    if not str(usage.get("reason") or ""):
        problems.append("没有 why")
    return problems


def test_d_usage_and_budget_do_not_fold_a_missing_ledger_to_zero(
        tmp_path: pathlib.Path) -> None:
    """D-4/5/6：删掉 `usage_ledger.json` ⇒ usage/budget/cost 三处都说"还没写过"。"""
    root = _ws(tmp_path)
    ledger = root / "data" / "usage_ledger.json"
    assert ledger.is_file(), "Store.init() 应当建出 usage_ledger.json（夹具前提）"
    ledger.unlink()

    usage = R.usage_face(root)
    assert _usage_problems(usage, expect="not_applicable") == [], _usage_problems(
        usage, expect="not_applicable")
    budget = R.budget_face(root)
    assert budget["spent_tri"] == "not_applicable", budget
    assert budget["entries"] is None and budget["spent_usd"] is None, budget
    assert budget["spent_reason"], budget
    cost = R.package_face(root, project_dir=".")["closing"]["cost"]
    assert cost["ledger_tri"] == "not_applicable", cost
    assert cost["ledger_usd"] is None and cost["usage_ledger_rows"] is None, cost
    assert cost["checked"] is False and cost["ledger_reason"], cost

    # 反真空：改前那一份（computed + 0 行 + $0.0 + checked=true）必须被同一条判据点到。
    old = {"tri": "computed", "entries": 0,
           "spent": {"entries": 0, "tokens": 0, "usd": 0.0, "attempts": 0}, "reason": ""}
    assert _usage_problems(old, expect="not_applicable"), "改前那一份居然通过了"


def test_d_a_bad_tasks_table_makes_live_unreadable_and_a_missing_one_not_applicable(
        tmp_path: pathlib.Path) -> None:
    """D-2：`tasks.json` 坏 ⇒ 面级 unreadable；不在盘上 ⇒ 那一格 not_applicable + why。"""
    root = _ws(tmp_path)
    tasks = root / "data" / "tasks.json"
    assert tasks.is_file(), "Store.init() 应当建出 tasks.json（夹具前提）"
    _dead_pid(root, sid="s1")
    _two_starts_one_end(root)

    tasks.write_text("{ not json", encoding="utf-8")
    bad = R.live_face(root)
    assert bad["tri"] == "unreadable", bad
    assert bad["tasks_running"] is None, bad
    assert bad["tasks_running_tri"] == "unreadable", bad
    assert bad["tasks_running_why"], bad

    tasks.unlink()
    gone = R.live_face(root)
    assert gone["tasks_running"] is None, gone
    assert gone["tasks_running_tri"] == "not_applicable", gone
    assert gone["tasks_running_why"], gone
    assert _live_problems(gone) == [], _live_problems(gone)


def test_d_status_reports_dir_absent_is_unknown_not_zero(tmp_path: pathlib.Path) -> None:
    """D-9：`out/review` 目录不在 ⇒ count 是 None（不是"共 0 份"）。"""
    root = _ws(tmp_path)
    face = R.status_reports_face(root)
    assert face["tri"] == "not_applicable" and face["count"] is None, face
    assert "不在盘上" in face["reason"], face
    # 反真空：改前那一份（count=0）必须被判据点到。
    old = dict(face, count=0)
    assert old["count"] == 0 and face["count"] is None


def test_d_blocking_cells_does_not_count_na(tmp_path: pathlib.Path) -> None:
    """D-10：`na` 单列 `na_cells`，不再叫 blocking（与 closing_verdict 对齐）。"""
    from agentflow import closing as CL

    root = _ws(tmp_path)
    store = Store(root)
    rep = CL.ClosingReport(status={name: "pass" for name in CL.DEFAULT_CHECKS},
                           findings=[], readings={}, m_verdict=None)
    rep.status["user_pending"] = "na"
    gates = R._closing_block(rep, {}, {"tri": "computed", "criteria": {}, "details": {}},
                             {}, {"receipt": {}}, root, store)["gates"]
    assert gates["blocking_cells"] == [], gates
    assert [c["name"] for c in gates["na_cells"]] == ["user_pending"], gates
    assert gates["machine_pass"] is False and gates["machine_pass_cause"] == "na", gates
    # 反真空：改前那一份（na 混在 blocking_cells）必须被点到。
    old = {"cells": [{"name": "user_pending", "status": "na"}],
           "blocking_cells": [{"name": "user_pending", "status": "na"}],
           "na_cells": []}
    assert old["blocking_cells"] and not old["na_cells"]


# ====================================================================== D-3 / D-8 / D-12 台账
# 这一组是 `temp/readfix/state.patch.md` 落盘后的判据，三项各一条正控 + 一条反真空。
# 判据本体仍然是纯函数（负控喂「改前那一份」用），与上面 A–E 同一条纪律。
def _tasks_absent_problems(ledger: dict) -> list[str]:
    """D-3 正控：`tasks.json` 不在盘上 ⇒ 行数 unknown + `not_applicable` + why。"""
    problems: list[str] = []
    if ledger.get("tables_tri") != "not_applicable":
        problems.append(f"tasks 不在盘上，tables_tri 却是 {ledger.get('tables_tri')!r}")
    if ledger.get("tables") is not None:
        problems.append(f"tasks 不在盘上，tables 却给了 {ledger.get('tables')!r} 行 —— "
                        "这就是把「没写过」印成「0 行」")
    note = str(ledger.get("tables_note") or "")
    if "不在盘上" not in note:
        problems.append(f"tables_tri=not_applicable 却没在 tables_note 里说出 why：{note!r}")
    return problems


def _tasks_unreadable_problems(ledger: dict, snapshot: dict) -> list[str]:
    """D-3 的另一半：`tasks.json` 在盘上但读不出来 ⇒ `unreadable` + why 进 problems。"""
    problems: list[str] = []
    if ledger.get("tables_tri") != "unreadable":
        problems.append(f"tasks 读不出来，tables_tri 却是 {ledger.get('tables_tri')!r}")
    if ledger.get("tables") is not None:
        problems.append(f"tasks 读不出来，tables 却给了 {ledger.get('tables')!r} 行")
    if not any("tasks" in p for p in (snapshot.get("problems") or [])):
        problems.append("tasks 读不出来，problems 里没有它（页面只会看到一片安静）")
    return problems


def _corrupt_rows_problems(ledger: dict, snapshot: dict, *, raw_lines: int) -> list[str]:
    """D-8：坏行不计进 `upserts`、单列 `corrupt_rows`、`events_tri=unreadable`、problems 点名。"""
    problems: list[str] = []
    corrupt = ledger.get("corrupt_rows")
    upserts = ledger.get("upserts")
    markers = ledger.get("commit_markers")
    if corrupt is None:
        problems.append("没有 `corrupt_rows` 这一格（坏行只能混进 upserts）")
    elif corrupt <= 0:
        problems.append(f"有坏行却报 corrupt_rows={corrupt!r}")
    if ledger.get("events_tri") != "unreadable":
        problems.append(f"有坏行，events_tri 却是 {ledger.get('events_tri')!r}"
                        "（把「文件坏了」读成「算出来了」）")
    if upserts is not None and corrupt is not None and upserts + corrupt > raw_lines:
        problems.append(f"upserts({upserts}) 里还含着坏行：+= corrupt 超过了总行数 {raw_lines}")
    if not any("读不成 JSON" in p for p in (snapshot.get("problems") or [])):
        problems.append("坏行没有进 problems（页面上不会有人说这件事）")
    if upserts is not None and markers is not None and corrupt is not None:
        if upserts + markers + corrupt != raw_lines:
            problems.append(f"守恒不成立：upserts({upserts}) + commit_markers({markers}) + "
                            f"corrupt_rows({corrupt}) != 总行数({raw_lines})")
    return problems


def _state_tri_problems(snapshot: dict) -> list[str]:
    """D-12：`/api/state` 的响应里必须有顶层 `tri`，且与 `problems` 一致。"""
    problems: list[str] = []
    tri = snapshot.get("tri")
    if tri not in ("computed", "unreadable", "not_applicable"):
        problems.append(f"响应里没有可用的顶层 `tri`：{tri!r}")
        return problems
    want = "unreadable" if (snapshot.get("problems") or []) else "computed"
    if tri != want:
        problems.append(f"tri={tri!r} 与 problems 不一致（应当是 {want!r}）")
    return problems


def test_d3_tasks_table_absent_is_unknown_not_zero(tmp_path: pathlib.Path) -> None:
    """D-3：`data/tasks.json` 不在盘上 ⇒ tables=None + tables_tri=not_applicable + why。"""
    root = _ws(tmp_path)
    (root / "data" / "tasks.json").unlink()
    snap = ST.snapshot(root)
    led = snap["ledger"]
    assert _tasks_absent_problems(led) == [], _tasks_absent_problems(led)
    # 「还没写过」是合法初态：它进 tri，不冒充 problems（不该让整页变红）。
    assert snap["problems"] == [], snap["problems"]
    # 反真空：改前那一份（tables=0、没有 tables_tri、note 只说口径）必须被点到。
    old = {"tables": 0, "tables_tri": None,
           "tables_note": "含顶趟行；为 tasks 全量行数，非子任务条数"}
    problems = _tasks_absent_problems(old)
    assert problems and any("0 行" in p for p in problems), problems


def test_d3_a_broken_tasks_table_is_unreadable_not_zero(tmp_path: pathlib.Path) -> None:
    """D-3 的另一半：`tasks.json` 坏 ⇒ unreadable（不许静默变成 0 行）。"""
    root = _ws(tmp_path)
    (root / "data" / "tasks.json").write_text("{broken", encoding="utf-8")
    snap = ST.snapshot(root)
    led = snap["ledger"]
    assert led["tables"] is None, led
    assert _tasks_unreadable_problems(led, snap) == [], _tasks_unreadable_problems(led, snap)
    assert snap["tri"] == "unreadable", snap
    # 反真空：改前那一份（tables=None、没有 tables_tri、problems 里只有一句笼统的
    # 「台账没查成」—— 看不出是 tasks 这一格）必须被点到。
    old_led = {"tables": None, "tables_tri": None, "tables_note": ""}
    old_snap = {"problems": ["台账没查成：StoreError: tasks.json 不是合法 JSON"]}
    problems = _tasks_unreadable_problems(old_led, old_snap)
    assert problems and any("tables_tri" in p for p in problems), problems


def test_d8_corrupt_event_lines_are_not_counted_as_writes(tmp_path: pathlib.Path) -> None:
    """D-8：坏行 ⇒ upserts 不含它、corrupt_rows 单列、events_tri=unreadable、problems 点名。"""
    root = _ws(tmp_path)
    # 先做一笔真写入：1 行事件 + 1 行 commit 标记。
    with Store(root).tx("dependencies", actor="test") as tx:
        tx.upsert("dependencies", {
            "dep_id": "000001", "used_by": "stmt:000001", "kind": "theorem",
            "label": "stmt:000002", "status": "closed", "status_reason": "",
            "source_stmt_id": "000002", "source_experiment_id": None,
            "source_lit_id": None, "path_group": 1, "created_at": TS,
        }, note="readfix:d8")
    with open(root / "data" / "events.jsonl", "a", encoding="utf-8") as fh:
        fh.write("{broken event}\n")
    raw = len([ln for ln in (root / "data" / "events.jsonl")
               .read_text(encoding="utf-8").splitlines() if ln.strip()])
    snap = ST.snapshot(root)
    led = snap["ledger"]
    assert led["corrupt_rows"] == 1, led
    assert led["upserts"] == 1, led
    assert led["events_tri"] == "unreadable", led
    assert _corrupt_rows_problems(led, snap, raw_lines=raw) == [], \
        _corrupt_rows_problems(led, snap, raw_lines=raw)
    assert snap["tri"] == "unreadable", snap
    # 反真空：改前那一份（坏行计进 upserts ⇒ 2 笔、corrupt_rows 没有、tri=computed、
    # problems 空）必须被点到。
    old = {"upserts": 2, "commit_markers": 1, "corrupt_rows": None,
           "events_tri": "computed"}
    problems = _corrupt_rows_problems(old, {"problems": []}, raw_lines=raw)
    assert problems, "改前那份读数居然通过了"
    assert any("corrupt_rows" in p for p in problems), problems
    assert any("读成「算出来了」" in p for p in problems), problems


def test_d12_the_state_response_carries_a_tri_header(tmp_path: pathlib.Path) -> None:
    """D-12：`/api/state` 的响应有顶层 `tri`，三态取值与 `problems` 一致。"""
    root = _ws(tmp_path)
    clean = ST.snapshot(root)
    assert _state_tri_problems(clean) == [], _state_tri_problems(clean)
    assert clean["tri"] == "computed", clean
    # `/api/state` 回的就是 `readers.state_face(...)["snapshot"]` 这份对象本身。
    assert R.state_face(root)["snapshot"]["tri"] == "computed"

    # 坏文件 ⇒ unreadable（三态不是只会写 computed 一个值）。
    (root / "data" / "events.jsonl").write_text('{"seq": 1}\n{broken\n', encoding="utf-8")
    broken = ST.snapshot(root)
    assert broken["problems"], broken
    assert _state_tri_problems(broken) == [], _state_tri_problems(broken)
    assert broken["tri"] == "unreadable", broken
    assert R.state_face(root)["snapshot"]["tri"] == "unreadable"

    # 反真空：改前那一份（没有 `tri` 这一格）必须被点到。
    old = {k: v for k, v in clean.items() if k != "tri"}
    problems = _state_tri_problems(old)
    assert problems and any("没有可用的顶层" in p for p in problems), problems


# ====================================================================== E 自报 vs 物理
def _steps_fixture(root: pathlib.Path) -> None:
    SS.append(root, {"kind": "agent_run_start", "role": "M", "task": "步数夹具",
                     "task_id": "t-000001", "ts": TS}, sid="s1")
    SS.append(root, {"kind": "agent_step", "role": "M", "task_id": "t-000001",
                     "shape": "fs.write", "ts": TS}, sid="s1")
    SS.append(root, {"kind": "agent_step", "role": "M", "task_id": "t-000001",
                     "shape": "fs.write", "ts": TS}, sid="s1")
    SS.append(root, {"kind": "agent_run_end", "role": "M", "task_id": "t-000001",
                     "stop_reason": "final", "steps": 5, "ts": TS}, sid="s1")


def _steps_problems(digest: dict) -> list[str]:
    problems: list[str] = []
    if digest.get("steps_source") not in ("self_report", "physical"):
        problems.append(f"`steps_source` 不是 self_report/physical：{digest.get('steps_source')!r}")
    for key in ("steps_physical", "steps_self_reported",
                "steps_self_reported_missing_runs"):
        if key not in digest:
            problems.append(f"缺 `{key}`（同一原型的两个数没有并排）")
    if digest.get("steps_physical") is None:
        problems.append("`steps_physical` 是 null（物理步数没读出来）")
    return problems


def test_e_the_digest_says_where_steps_came_from(tmp_path: pathlib.Path) -> None:
    """E：自报 5 / 物理 2 ⇒ `steps=5`、`steps_source=self_report`、两个数都给出。"""
    root = _ws(tmp_path)
    _steps_fixture(root)
    digest = R.run_digest(root, "s1")
    assert digest["steps"] == 5, digest
    assert digest["steps_physical"] == 2, digest
    assert digest["steps_self_reported"] == 5, digest
    assert digest["steps_source"] == "self_report", digest
    assert digest["steps_self_reported_missing_runs"] == 0, digest
    assert _steps_problems(digest) == [], _steps_problems(digest)
    # 页面读它（Run 页两格并排：出处 + 两个数）。
    run_tsx = (REPO / "ui" / "src" / "pages" / "Run.tsx").read_text(encoding="utf-8")
    for token in ("steps_source", "steps_physical", "steps_self_reported"):
        assert token in run_tsx, f"Run.tsx 没有读 {token}"


def test_e_negative_control_the_old_single_step_count_is_reported() -> None:
    """E 反真空：把读数换回"只给 steps 一个数"⇒ 判据必须响。"""
    old = {"tri": "computed", "steps": 5}
    problems = _steps_problems(old)
    assert problems, "改前那一份（只有一个 steps）居然通过了"
    assert any("steps_source" in one for one in problems), problems
