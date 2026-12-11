# -*- coding: utf-8 -*-
"""判据（WEBUI-BATCH1，2026-11-24）：七条网页读数 + 面板文字与实际对齐。

## 这一份守什么（每条都带"改前红在哪"）

| 条 | 改前 | 判据 |
|---|---|---|
| ① `d-handoff` 进 `/api/obligations` | `families` 只有三族（真机 lp-ball-22 上 D 的待递交义务面板看不见） | `test_the_four_families_include_d_handoff` 等四条 |
| ② `within_cost_cap` 读成"没查成"时的文案 | 只有一句"没给成本上限"；预算页的 spent/total 算得出来，读的人以为该算 | `test_the_cost_cap_cell_says_it_is_a_closing_input` |
| ③ 预算 `note` 模板套错档 | 预算寄存器在盘上（`added_count=1`）而 `note` 仍说"缺的是没写" | `test_the_budget_panel_note_is_not_the_closing_refusal` |
| ④ `unattributed_reason` 空串 | `$0.37` 无人认领却没有一句为什么 | `test_unattributed_money_always_has_a_reason` |
| ⑤ `unclassified_signal` | detail 说"给族表补一条原话"（盘上其实七八族） | `test_the_unclassified_note_says_why_it_cannot_be_collected_here` |
| ⑥ `dispatched_missing_runs` 被读成"派活没跑" | 那 5 趟是没有收工行的趟；`dispatched` 不含 `notice` 板项 | `test_dispatched_counts_summons_and_says_what_it_excludes` |
| ⑦ "进程面"的 pid 是宿主进程 | 读成"A1 是独立进程" | `test_the_live_face_names_the_host_process` |
| ⑱ 台账 `events_note` 的加法 | "两数相加 = 总行数"，而总行数不在响应里、`op=info` 也没被那句故事覆盖 | `test_the_ledger_note_arithmetic_can_be_recomputed` |
| ⑲ 名册"未收口的活"的口径 | tooltip 写"status ∈ pending/running"，已收口的板项（status=pending）会被读成假积压 | `test_a_closed_notice_does_not_count_as_open_work` |
| 文字 | 面板标题/空态写死"三族" | `test_the_ui_texts_do_not_hardcode_the_family_count` 等 |

负控（反真空）在每一条里：把被测的那一格抽掉，同一个检查函数必须报出来。
"""
from __future__ import annotations

import json
import os
import pathlib

import nodejs as NODE

from agentflow import budget as B
from agentflow import closing as CL
from agentflow import obligations as OB
from agentflow import schema as S
from agentflow import sessions as SS
from agentflow.store import Store
from agentflow.webui import readers as RD

REPO = pathlib.Path(__file__).resolve().parents[1]
UI = REPO / "ui" / "src"
PANEL = UI / "components" / "Obligations.tsx"
STATE_TS = UI / "obligationsState.ts"
ACCEPTANCE_TSX = UI / "pages" / "Acceptance.tsx"


# ====================================================================== 夹具
def _task(task_id: str, key: str, *, role: str = "D", instance: str = "",
          parent: str = "", state: str = "queued", kind: str = "notice") -> dict:
    return {"task_id": task_id, "kind": kind, "role": role, "action": "notice",
            "status": "pending", "item_state": state, "item_close": "",
            "input_key": key, "instance": instance, "parent_task_id": parent,
            "started_at": "2026-11-24T19:00:00+08:00", "detail": f"{key} 的正文"}


def _ws(tmp_path: pathlib.Path, rows: list[dict]) -> pathlib.Path:
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "tasks.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows}, ensure_ascii=False),
        encoding="utf-8")
    return tmp_path


def _families(face: dict) -> dict[str, dict]:
    return {str(one["name"]): one for one in face["families"]}


def _family_names_problems(names: list[str]) -> list[str]:
    """面板要看得见的四族（真身是 `obligations` 的四个前缀常量，不在这里另写一份）。

    「欠优化」不另立一族：它的唯一口径是
    `closing.statements_optimization_candidates`（收工门那一格 + 收工读数），
    不再在义务面板上开第五族（2026-11-29 业主裁定：B 稿不与命题号耦合、
    也不新造义务族）。
    """
    expected = {"b-register": OB.REGISTER_PREFIX,
                "v-resubmit": OB.RESUBMIT_PREFIX,
                "b-awake": OB.REGISTER_WAKE_PREFIX,
                "d-handoff": OB.HANDOFF_PREFIX}
    problems = [f"families[] 少了 {name}（prefix={pre}）"
                for name, pre in expected.items() if name not in names]
    extra = [name for name in names if name not in expected]
    if extra:
        problems.append(f"families[] 多出没有前缀常量的族：{extra}")
    return problems


# ====================================================================== ① d-handoff
def test_the_four_families_include_d_handoff(tmp_path: pathlib.Path) -> None:
    """正控：盘上有一条开着的 `d-handoff@000003` ⇒ 面板上看得到（role=D / key 逐字）。"""
    rows = [_task("t-1", OB.handoff_key("000003"), instance="D1"),
            _task("t-2", OB.handoff_key("000004"), state="done")]
    face = RD.obligations_face(_ws(tmp_path, rows))
    names = [str(one["name"]) for one in face["families"]]
    assert _family_names_problems(names) == [], names
    fam = _families(face)["d-handoff"]
    assert fam["role"] == "D" and fam["prefix"] == OB.HANDOFF_PREFIX, fam
    assert fam["open"] == 1 and fam["unowned"] == 0, fam
    assert fam["tri"] == RD.TRI_COMPUTED, fam
    row = next(one for one in face["rows"] if one["family"] == "d-handoff")
    assert row["key"] == "d-handoff@000003" and row["role"] == "D", row
    assert row["recipient_instance"] == "D1", row


def test_the_d_handoff_family_is_zero_not_missing_when_empty(tmp_path: pathlib.Path) -> None:
    """三态：一条 `d-handoff` 都没有 ⇒ 这一族照样列出、`open=0`（不是"缺族"）。"""
    face = RD.obligations_face(
        _ws(tmp_path, [_task("t-1", OB.register_key("000001", "a" * 64), role="B")]))
    names = [str(one["name"]) for one in face["families"]]
    assert "d-handoff" in names, names
    fam = _families(face)["d-handoff"]
    assert fam["open"] == 0 and fam["unowned"] == 0, fam
    assert fam["summoned"] == 0 and fam["tri"] == RD.TRI_COMPUTED, fam


def test_negative_control_removing_the_family_row_hides_those_items(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把族表里 `d-handoff` 那一行摘掉 ⇒ 面板就看不见那条义务（正控必红）。"""
    rows = [_task("t-1", OB.handoff_key("000003"), instance="D1")]
    root = _ws(tmp_path, rows)

    old = RD._obligation_families

    def _three() -> tuple:
        return tuple(one for one in old() if one[0] != "d-handoff")

    monkeypatch.setattr(RD, "_obligation_families", _three)
    face = RD.obligations_face(root)
    names = [str(one["name"]) for one in face["families"]]
    assert _family_names_problems(names) != [], (
        "摘掉族表那一行之后，同一个检查函数仍说四族齐全 ⇒ 它是恒绿的")
    assert not [one for one in face["rows"] if one["family"] == "d-handoff"], face["rows"]


def test_a_failed_handoff_reading_is_not_folded_to_zero(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """三态：`d_handoff_reading` 没跑成 ⇒ 行数照给（同一块板），但带 unreadable + 理由。

    2026-12-11（读数审计 ③-5 / `1269bf6c`）：旧的单族读数入口已被
    `_obligation_digests` 取代（三族各拿唯一读数对账）—— 打桩点跟着换到新的唯一入口，
    判据本身没放宽：这一族仍是"没跑成 ≠ 0 条"。
    """
    rows = [_task("t-1", OB.handoff_key("000003"), instance="D1")]
    root = _ws(tmp_path, rows)
    monkeypatch.setattr(RD, "_obligation_digests", lambda _store, names: {
        name: {"checked": False,
               "reason": "d_handoff_reading 没跑成（构造主控失败）"}
        for name in names})
    face = RD.obligations_face(root)
    fam = _families(face)["d-handoff"]
    assert fam["open"] == 1, "没查成被折成了 0（板项行明明还在）"
    assert fam["tri"] == RD.TRI_UNREADABLE and fam["reason"], fam
    assert any("d-handoff" in one for one in face["problems"]), face["problems"]


def test_building_the_read_conductor_writes_nothing(tmp_path: pathlib.Path) -> None:
    """只读：`obligations_face` 为 `d_handoff_reading` 借的那个主控，构造/读数一个字节都不写盘。

    为什么必须钉：那个主控是本层为了读"板上的待递交"临时建的（`conductor_for`），
    用完把缓存恢复成进来那一档。构造里有 `TokenMeter` / `LocalBackend`，谁哪天顺手
    让它在初始化时落一个文件（日志、锁、目录），整个 `/api/obligations` 就不再是只读端点了。
    """
    import hashlib

    from agentflow.tools import conductor_tools as CT

    rows = [_task("t-1", OB.handoff_key("000003"), instance="D1")]
    root = _ws(tmp_path, rows)

    def _snapshot() -> dict[str, str]:
        return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(root.rglob("*")) if p.is_file()}

    before = _snapshot()
    face = RD.obligations_face(root)
    after = _snapshot()
    assert face["tri"] == RD.TRI_COMPUTED, face
    assert after == before, ("构造只读主控时写了盘："
                             f"新增 {sorted(set(after) - set(before))}、"
                             f"删了 {sorted(set(before) - set(after))}、"
                             f"改了 {sorted(k for k in before if after.get(k) != before[k])}")
    # 借完要把主控缓存恢复成进来那一档（不留一个空壳给同进程的后来者）。
    assert CT.cached_conductor(Store(root)) is None


# ====================================================================== ⑥ dispatched
def _append_run(root: pathlib.Path, sid: str, role: str, tid: str, *,
                summons: object = (), end: bool = True, usd: float = 0.0) -> None:
    SS.append(root, {"kind": "agent_run_start", "role": role, "task_id": tid,
                     "ts": "2026-11-24T19:00:00+08:00"}, sid=sid)
    if usd:
        SS.append(root, {"kind": "llm_call", "role": role, "task_id": tid, "usd": usd,
                         "ts": "2026-11-24T19:00:01+08:00"}, sid=sid)
    if end:
        event = {"kind": "agent_run_end", "role": role, "task_id": tid,
                 "stop_reason": "final", "steps": 1, "spend": {"usd": usd, "calls": 1},
                 "ts": "2026-11-24T19:00:02+08:00"}
        if summons is not None:
            # 非列表的取值要能注进盘上（负控用）：字符串原样写，别被 list() 拆成字符。
            event["summons"] = (summons if isinstance(summons, str)
                                else list(summons))  # type: ignore[arg-type]
        SS.append(root, event, sid=sid)


def test_dispatched_counts_summons_and_says_what_it_excludes(tmp_path: pathlib.Path) -> None:
    """⑥：`dispatched` 只数收工行的 `summons`；缺那一格的趟分成"未收工/没带"两档。"""
    root = tmp_path / "ws"
    root.mkdir()
    _append_run(root, "s1", "M", "t-1", summons=["V"])          # 真派出去 1 次
    _append_run(root, "s1", "A", "t-2", end=False)              # 还没收工
    _append_run(root, "s1", "B", "t-3", summons=None)           # 收工行没带 summons
    face = RD.run_digest(root)
    assert face["tri"] == RD.TRI_COMPUTED, face
    assert face["runs"] == 3 and face["unfinished"] == 1, face
    assert face["dispatched"] == 1, face
    assert face["dispatched_missing_runs"] == 2, face
    assert face["dispatched_missing_unfinished"] == 1, face
    assert face["dispatched_missing_no_summons"] == 1, face
    note = face["dispatched_note"]
    for needle in ("不含板项", "action=notice", "不是「派了 2 次活没跑」"):
        assert needle in note, (needle, note)


def test_negative_control_a_string_summons_is_a_missing_reading(tmp_path: pathlib.Path) -> None:
    """反真空：`summons` 不是数组（写坏 / 老形状）⇒ 记进"收工行没带"，不猜成 0 次。"""
    root = tmp_path / "ws"
    root.mkdir()
    _append_run(root, "s1", "M", "t-1", summons="V")            # 一个字符串，不是列表
    face = RD.run_digest(root)
    assert face["dispatched"] in (None, 0), face
    assert face["dispatched_missing_runs"] == 1, face
    assert face["dispatched_missing_no_summons"] == 1, face


# ====================================================================== ⑦ 宿主进程
def test_the_live_face_names_the_host_process(tmp_path: pathlib.Path) -> None:
    """⑦：进程面那几行共用同一个宿主 pid ⇒ 每行标 `host_process`，面级说出"共用"。"""
    root = tmp_path / "ws"
    root.mkdir()
    from agentflow import stopctl as SC

    SC.register_pid(root, "M", "s1", pid=os.getpid())
    SC.register_pid(root, "D", "s1", pid=os.getpid())
    face = RD.live_face(root)
    rows = face["live"]
    assert len(rows) == 2, rows
    assert {row["pid"] for row in rows} == {os.getpid()}, rows
    for row in rows:
        assert row["host_process"] is True, row
        assert "宿主进程" in row["pid_note"], row
    note = face["live_note"]
    assert "2 行共用 1 个宿主进程 pid" in note, note
    for needle in ("register_pid", "不代表每一行是独立进程"):
        assert needle in note, (needle, note)


def test_negative_control_no_live_rows_means_no_shared_pid_claim(tmp_path: pathlib.Path) -> None:
    """反真空：没有活进程登记 ⇒ `live_note` 是空串（不编"0 行共用"这句话）。"""
    root = tmp_path / "ws"
    root.mkdir()
    face = RD.live_face(root)
    assert face["live"] == [], face["live"]
    assert face["live_note"] == "", face["live_note"]


# ====================================================================== ③④ 预算
def _usage_ledger(root: pathlib.Path, usd: float) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "usage_ledger.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION,
                    "rows": [{"task_id": "t-1", "role": "B", "usd": usd,
                              "tokens_total": 100, "attempts": 1,
                              "scope": "reason"}]}, ensure_ascii=False),
        encoding="utf-8")


def test_the_budget_panel_note_is_not_the_closing_refusal(tmp_path: pathlib.Path) -> None:
    """③：面板 `note` 只回答钱；收工门那句"缺的是没写"原样留在 `closing_note`。"""
    root = tmp_path / "ws"
    root.mkdir()
    B.write_initial(root, 10.0)
    _usage_ledger(root, 1.5)
    face = RD.budget_face(root)
    assert face["exists"] is True and face["added_count"] == 1, face
    assert "已花 $1.500000" in face["note"] and "还剩 $8.500000" in face["note"], face["note"]
    assert "缺的是「没写」" not in face["note"], "预算面板仍在套用收工门拒信的模板"
    assert "缺的是「没写」" in face["closing_note"], face["closing_note"]
    assert "收工门口径" in face["closing_note"], face["closing_note"]


def test_unattributed_money_always_has_a_reason(tmp_path: pathlib.Path) -> None:
    """④：无人认领不是 0 时，`unattributed_reason` 把差额逐档拆开（不是空串）。"""
    root = tmp_path / "ws"
    root.mkdir()
    _append_run(root, "s1", "M", "t-1", summons=["V"], usd=0.5)   # 事件 0.5 / 自报 0.5
    _append_run(root, "s1", "D", "t-2", end=False, usd=0.2)      # 未收工：没有自报账
    face = RD.budget_face(root)
    assert face["unattributed_usd"] is not None, face
    assert abs(float(face["unattributed_usd"]) - 0.2) < 1e-9, face["unattributed_usd"]
    reason = face["unattributed_reason"]
    for needle in ("事件求和 $0.700000", "自报账合计 $0.500000", "未收工的 1 趟",
                   "$0.200000", "会话口径"):
        assert needle in reason, (needle, reason)


def test_zero_unattributed_needs_no_reason(tmp_path: pathlib.Path) -> None:
    """④的反面：每一分钱都有主（0 元）⇒ 理由为空串（0 是读数，不需要解释）。"""
    root = tmp_path / "ws"
    root.mkdir()
    _append_run(root, "s1", "M", "t-1", summons=["V"], usd=0.5)
    face = RD.budget_face(root)
    assert face["unattributed_usd"] == 0.0, face["unattributed_usd"]
    assert face["unattributed_reason"] == "", face["unattributed_reason"]


# ====================================================================== ② 成本上限
def test_the_cost_cap_cell_says_it_is_a_closing_input(tmp_path: pathlib.Path) -> None:
    """②：没给 `cap_usd` ⇒ 这一格仍是没查成，但文案说清"收工门入参、预算数不能顶"。"""
    root = tmp_path / "ws"
    root.mkdir()
    face = RD.acceptance_face(root)
    assert face["criteria"]["within_cost_cap"] == "unknown", face["criteria"]
    detail = face["details"]["within_cost_cap"]
    for needle in ("收工门入参", "--cap-usd", "没查成（不是通过）", "不是这一格的判据"):
        assert needle in detail, (needle, detail)
    assert face["cap_usd"] is None and "预算闸" in face["cap_note"], face["cap_note"]
    # 给了上限 ⇒ 这一格真的算（不再是 unknown），且注明来源是调用方。
    gave = RD.acceptance_face(root, cap_usd=5.0)
    assert gave["criteria"]["within_cost_cap"] != "unknown", gave["criteria"]
    assert gave["cap_usd"] == 5.0 and "5.000000" in gave["cap_note"], gave["cap_note"]


# ====================================================================== ⑤ 未归类
def test_the_unclassified_note_says_why_it_cannot_be_collected_here() -> None:
    """⑤：那条 detail 说清"不是一族 + 网页不另立口径 + 补在哪"，计数一个字不动。"""
    face = {"checked": True, "state": "computed", "reason": "",
            "data": {"total": 3, "sources": {"unclassified": {"tool": 15}}},
            "problems": [{"code": "unclassified_signal", "detail": "旧话"},
                         {"code": "classes_unknown", "detail": "另一条不许动"}]}
    got = RD.annotate_errors_readout(face)
    assert got["data"] == face["data"], "只该改 detail，计数与数据一个字都不该动"
    detail = got["problems"][0]["detail"]
    for needle in ("不是一族", "_TOOL_REFUSAL_FAMILIES", "网页层收", "两个出口"):
        assert needle in detail, (needle, detail)
    assert got["problems"][1] == face["problems"][1], "别的 problem 不许被改写"


# ====================================================================== ⑱ 台账那句加法
def _write_events(root: pathlib.Path, lines: list[str]) -> pathlib.Path:
    (root / "data").mkdir(parents=True, exist_ok=True)
    path = root / "data" / "events.jsonl"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _ledger_note_problems(note: str, ledger: dict) -> list[str]:
    """`events_note` 里的每个数字都要与同一个 `ledger` 对象的字段对得上。"""
    problems: list[str] = []
    rows = ledger.get("rows")
    upserts = ledger.get("upserts")
    commits = ledger.get("commit_markers")
    corrupt = ledger.get("corrupt_rows")
    if rows is None or upserts is None or commits is None or corrupt is None:
        return ["ledger 的 rows/upserts/commit_markers/corrupt_rows 缺格，加法无从对起"]
    if upserts + commits + corrupt != rows:
        problems.append(f"守恒式不成立：{upserts} + {commits} + {corrupt} != {rows}")
    if f"{upserts} + {commits} + {corrupt} = {rows}" not in note:
        problems.append(f"note 里没有可复算的加法：{upserts} + {commits} + {corrupt} = {rows}")
    if f"台账共 {rows} 行" not in note:
        problems.append(f"note 没写这次读到的总行数 {rows}")
    if "op=upsert" not in note:
        problems.append("note 没写 op=upsert 那一档")
    for op, n in (ledger.get("ops") or {}).items():
        if op in ("commit", "corrupt"):
            continue
        if f"op={op} {n} 行" not in note:
            problems.append(f"note 没写 {op} 那 {n} 行（非 marker 行被算进 upserts 的部分）")
    return problems


def test_the_ledger_note_arithmetic_can_be_recomputed(tmp_path: pathlib.Path) -> None:
    """⑱：note 的每个数字都在同一个 ledger 对象里；加法就是 `rows` 的拆分。"""
    from agentflow.webui import state as ST

    root = tmp_path / "ws"
    root.mkdir()
    _write_events(root, [
        '{"seq": 1, "op": "upsert", "table": "tasks", "row": {"task_id": "t-1"}}',
        '{"seq": 2, "op": "commit", "rows": 1}',
        '{"seq": 3, "op": "upsert", "table": "tasks", "row": {"task_id": "t-1"}}',
        '{"seq": 4, "op": "commit", "rows": 1}',
        '{"seq": 5, "op": "info", "message": "lit.close"}',
        '{"seq": 6, "op": "commit", "rows": 1}',
        "{半行（坏行）",
    ])
    problems: list[str] = []
    out = ST._read_ledger(root, problems)
    assert out["rows"] == 7, out
    assert out["upserts"] == 3 and out["commit_markers"] == 3 and out["corrupt_rows"] == 1, out
    assert out["ops"] == {"commit": 3, "corrupt": 1, "info": 1, "upsert": 2}, out["ops"]
    assert out["read_at"], out["read_at"]
    assert _ledger_note_problems(out["events_note"], out) == [], out["events_note"]
    # 与盘上同一刻的文件复算：非空行数就是 `rows`；坏行由 `read_events` 记成 op=corrupt。
    lines = [line for line in (root / "data" / "events.jsonl")
             .read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == out["rows"], (len(lines), out["rows"])
    assert out["ops"] == {"upsert": 2, "commit": 3, "info": 1, "corrupt": 1}, out["ops"]


def test_negative_control_the_old_caliber_and_the_old_note_are_both_reported() -> None:
    """⑱反真空：把 upserts 改回"总行数"、或把 note 改回旧句 ⇒ 同一个检查函数必红。"""
    good = {"rows": 7, "upserts": 3, "commit_markers": 3, "corrupt_rows": 1,
            "ops": {"upsert": 2, "info": 1, "commit": 3, "corrupt": 1}}
    note = ("台账共 7 行：非 marker 行 3 笔（op=upsert 2 行、另有 op=info 1 行）、"
            "commit 标记 3 行、坏行 1 行 ⇒ 3 + 3 + 1 = 7。")
    assert _ledger_note_problems(note, good) == []
    old_caliber = {**good, "upserts": 7}
    assert _ledger_note_problems(note, old_caliber), "把 upserts 改回总行数之后检查没响"
    old_note = ("台账写入 3 笔（其中 commit 标记 3 行）：每提交一次事务占两行"
                "（一行事件 + 一行 commit 标记），所以两数相加 = events.jsonl 的总行数")
    assert _ledger_note_problems(old_note, good), "旧 note 仍然过得了检查"


# ====================================================================== ⑲ 名册的"未收口的活"
def test_a_closed_notice_does_not_count_as_open_work() -> None:
    """⑲：板项 `status=pending` + `item_state=done` ⇒ 不算未收口（按 status 数必红）。"""
    from agentflow.webui.readers import _roster_open_count

    done_notice = {"task_id": "t-9", "kind": "notice", "status": "pending",
                   "item_state": "done", "item_close": "acked"}
    open_notice = {"task_id": "t-8", "kind": "notice", "status": "pending",
                   "item_state": "queued", "item_close": ""}
    agent_open = {"task_id": "t-1", "kind": "", "status": "running"}
    agent_done = {"task_id": "t-2", "kind": "", "status": "done"}
    assert _roster_open_count(["t-9"], agents={}, items={"t-9": done_notice}) == 0
    assert _roster_open_count(["t-8"], agents={}, items={"t-8": open_notice}) == 1
    assert _roster_open_count(["t-1", "t-2"],
                              agents={"t-1": agent_open, "t-2": agent_done}, items={}) == 1
    # 反真空：旧口径（直接数 status ∈ pending/running）会把那条已收口的通知数成 1。
    raw = sum(1 for row in (done_notice,) if str(row.get("status")) in ("pending", "running"))
    assert raw == 1, "旧口径的负控不成立：这条 notice 的 status 不是 pending"


def test_the_roster_panel_and_reader_use_the_product_caliber() -> None:
    """⑲：读侧走 `boardrows.row_is_open`；tooltip 与它同口径（不再写 status 那一套）。"""
    source = (REPO / "src" / "agentflow" / "webui" / "readers.py").read_text(encoding="utf-8")
    start = source.index("def roster_face(")
    end = source.find("\ndef ", start + 1)
    body = source[start:end if end > 0 else len(source)]
    assert "_roster_open_count(" in body, "名册读数没有走唯一口径那个函数"
    assert "row_is_open(" not in body, "roster_face 里另写了一份状态判据"
    panel = (UI / "components" / "Roster.tsx").read_text(encoding="utf-8")
    for needle in ("板项按 item_state", "代理行按 status"):
        assert needle in panel, f"Roster 的 tooltip 没写 {needle}"
    assert "status ∈ pending/running 的活有几件" not in panel, "旧口径的 tooltip 还在"
    help_tsx = (UI / "pages" / "Help.tsx").read_text(encoding="utf-8")
    assert "boardrows.row_is_open" in help_tsx, "Help 页没有把 in_flight 的口径写成产品那一句"
    assert "板项行按" in help_tsx and "代理行按" in help_tsx, "Help 页的 in_flight 仍是旧口径"


# ====================================================================== 文字与实际对齐
def _three_family_text_problems(texts: dict[str, str]) -> list[str]:
    """可见文案 + 注释里的"三族"（那一版把族数写死了，产品侧已有四族）。"""
    problems: list[str] = []
    for name, text in texts.items():
        for at, line in enumerate(text.splitlines(), 1):
            if "三族" in line:
                problems.append(f"{name}:{at} 仍写「三族」：{line.strip()}")
    return problems


def test_the_ui_texts_do_not_hardcode_the_family_count() -> None:
    """④a：`ui/src` 里任何一处（含注释）都不许再写"三族"。"""
    texts = {str(path.relative_to(UI)): path.read_text(encoding="utf-8")
             for path in UI.rglob("*")
             if path.suffix in (".ts", ".tsx")}
    assert texts, "ui/src 一份源码都没扫到（判据自己过期了）"
    problems = _three_family_text_problems(texts)
    assert problems == [], "\n".join(problems)
    # 负控：同一条扫描喂一段旧文案 ⇒ 必须报。
    assert _three_family_text_problems({"old.tsx": 'title="义务（三族）"'})


def test_the_panel_derives_the_family_list_from_the_payload() -> None:
    """④b：面板标题/空态由 payload 派生（不写死族名），四族逐个可见。"""
    source = PANEL.read_text(encoding="utf-8")
    assert "familiesTitle(ob.families)" in source, "标题没有从 families[] 派生"
    assert "emptyWord(ob.families)" in source, "空态没有从 families[] 派生"
    assert 'title="义务（' not in source, "面板标题里还留着一份写死的族名列表"
    assert "板项都收口了（读到了" not in source, "空态那句话还写死在 JSX 里"
    assert "ob.families.map" in source, "四族的计数没有一个逐族渲染"


#: 把 `obligationsState.ts` 的三个纯函数真跑一遍（不引 preact、不碰 DOM）。
_RUNNER_JS = r"""
import { pathToFileURL } from "node:url";
const mod = await import(pathToFileURL(process.argv[2]).href);
const four = [
  { name: "b-register", open: 0 },
  { name: "v-resubmit", open: 0 },
  { name: "b-awake", open: 0 },
  { name: "d-handoff", open: 1 },
];
const closed = four.map((one) => ({ ...one, open: 0 }));
const three = four.slice(0, 3);
process.stdout.write(JSON.stringify({
  titleOpen: mod.familiesTitle(four),
  titleThree: mod.familiesTitle(three),
  titleEmpty: mod.familiesTitle([]),
  emptyOpen: mod.emptyWord(four),
  emptyClosed: mod.emptyWord(closed),
  allClosedOpen: mod.allClosed(four),
  allClosedClosed: mod.allClosed(closed),
  allClosedEmpty: mod.allClosed([]),
}));
"""


def test_the_empty_word_only_claims_everything_closed_when_it_is(tmp_path: pathlib.Path) -> None:
    """④c：只有四族 open 全 0 才说"都收口了"；只有 d-handoff 开着时不许说。"""
    module = NODE.transpile(STATE_TS, tmp_path / "obligationsState.mjs")
    runner = NODE.write_module(tmp_path / "runner.mjs", _RUNNER_JS)
    got = NODE.run_json(runner, str(module), what="跑 obligationsState.ts 失败")
    assert got["allClosedOpen"] is False and got["allClosedClosed"] is True, got
    assert got["allClosedEmpty"] is False, "没有族不该被读成「全收口」"
    assert "d-handoff" in got["titleOpen"] and "d-handoff" not in got["titleThree"], got
    assert got["titleEmpty"] == "义务", got["titleEmpty"]
    assert "这 4 族的板项都收口了" in got["emptyClosed"], got["emptyClosed"]
    assert not got["emptyOpen"].startswith("这 4 族的板项都收口了"), got["emptyOpen"]
    assert "open 不是 0" in got["emptyOpen"], got["emptyOpen"]
    assert "d-handoff" in got["emptyOpen"], got["emptyOpen"]


def test_the_acceptance_page_subtitle_matches_the_blocks() -> None:
    """⑤（lead 追加）：`Acceptance.tsx` 的 A/B/C 那句与现产品一致（八格 8 条、paper 退役）。"""
    source = ACCEPTANCE_TSX.read_text(encoding="utf-8")
    subtitle = "A 证明完整吗 · B 结构合规吗 · C 能不能收工"
    assert subtitle in source, "Acceptance 页的 A/B/C 那句不见了（或改了）"
    for block in ("A 证明完整吗", "B 结构合规吗", "C 能不能收工"):
        assert f'title="{block}"' in source, f"页面少了 {block} 那一块"
    assert len(CL.DEFAULT_CHECKS) == 8, "收工门不是八格了：那一句 A/B/C 要重新核"
    assert "paper" in CL.RETIRED_CHECKS, "paper 格退役的读数不见了"
