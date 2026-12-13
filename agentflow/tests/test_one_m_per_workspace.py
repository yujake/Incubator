# -*- coding: utf-8 -*-
"""判据：一个工作区只有一个 M —— 再起一趟是给它派任务，不是新造一个 M。

## 这一份守什么（业主 2026-12-11，逐字）

> 「为什么再起一趟时新搞了个 M？一个工作区只有一个 M，不能起一趟就一个 M，就是向
>   那个唯一的 M 发消息罢了。起一趟和插话其实都差不多，都是给 M 派任务。」

| 判据 | 钉的是 | 改坏之后的样子 |
|---|---|---|
| a | 同一个工作区里 `start` 两次：台账里始终只有一条顶趟 M 行；第二趟用的是同一个 `task_id`、上一趟进了 `runs[]`、`started_at` 换了；第二句话真的到了那个 M（`agent_run_start.task_id` 是同一个号） | 每起一趟多一行 M，实例码（顶层 = 台账号）跟着换 ⇒ 模型读到的是"另一个 M" |
| b | 两条入口同一条投递路径：M 在跑时 `start` 投进它名下（板项 `parent_task_id` 就是那个号），M 收工后再 `start` 仍然落回同一行 | 两条入口各拿一个号，"起一趟"与"插话"是两个人 |
| c | 反真空：把"复用已有 M"摘掉（`claim_top_level_run` 换回 `open_top_level_run`）⇒ a 的"只有一行"必须翻面 | a 恒真（不管有没有复用都绿），于是它什么都没钉住 |

## 为什么 a 用真 `start` + 假模型缝

`start` 真跑会调模型、花钱。这一组只问"这句话交到了哪一行手里"，所以把
`cli._agent_seam_factory` 换成一个一步收工的剧本（与
`tests/test_cli_speaks_to_conductor.py` 同一份替身）：它照样写台账、写会话事件，
而判据读的正是那两处。
"""
from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest
import nodejs as NODE

from agentflow import cli
from agentflow import projects as P
from agentflow import sessions as SS
from agentflow import startup as SU
from agentflow import userio as U
from agentflow.conductor import Conductor
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tokenmeter import TokenMeter
from agentflow.webui import readers as R

#: 交付包根（`agentflow/`）与「在飞」页 / 循环渲染口径。
REPO = Path(__file__).resolve().parents[1]
LIVE_TSX = REPO / "ui" / "src" / "pages" / "Live.tsx"
LIVE_LOOPS_TS = REPO / "ui" / "src" / "liveLoops.ts"

#: 两句话（判据在台账与会话两处找它们的原文）。
FIRST = "第一趟：把工作区里那篇论文的引文核一遍"
SECOND = "第二趟：接着核，把没核完的那几节补上"


class _ScriptedGateway:
    """照剧本回答的替身模型（与真模型同接口；`price=(0.0, 0.0)` ⇒ 不花钱）。"""

    spec = type("_Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw) -> object:
        self.prompts.append(prompt)
        text = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return type("_Reply", (), {"ok": True, "text": text, "tokens_in": 5,
                                   "tokens_out": 5, "error_detail": "",
                                   "error_kind": ""})()


def _fake_seam_factory(role: str, *, root: Path, sid: str | None,
                       usd_budget: float | None, store: object = None) -> LlmSeam:
    """离线假模型缝：M 一步收工（不召唤任何人），所以这一趟只写工作区与台账。"""
    gw = _ScriptedGateway([json.dumps({"final": "交付：完成", "evidence": []},
                                      ensure_ascii=False)])
    return LlmSeam(role=role, session_root=root, gateway=gw, price=(0.0, 0.0),
                   sid=sid, usd_budget=usd_budget,
                   meter=(TokenMeter(store) if store is not None else None))


def _run(argv: list[str]) -> tuple[int, str, str]:
    """跑一次 `cli.main`，收回 `(退出码, stdout, stderr)`（argparse 的 SystemExit 也接住）。"""
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv)
    except SystemExit as exc:
        code = int(exc.code or 0)
    return int(code or 0), out.getvalue(), err.getvalue()


def _start(ws: Path, task: str, sid: str) -> tuple[int, str, str]:
    """在同一工作区里说一句话（`start --task`）。"""
    return _run(["--root", str(ws), "start", "--task", task,
                 "--sid", sid, "--max-steps", "2"])


def _top_rows(ws: Path) -> list[dict]:
    """台账里所有顶趟 M 行（同形于 `Conductor.open_top_level_run` 写的那一行）。"""
    return [dict(r) for r in Store(ws).rows("tasks")
            if str(r.get("role") or "") == "M"
            and not str(r.get("parent_task_id") or "")
            and str(r.get("action") or "") == "run"
            and str(r.get("called_by") or "") == "user"]


def _stub_run_spec(monkeypatch: pytest.MonkeyPatch, calls: list[str]) -> None:
    """把"起一趟"换成一次记账：b 那一档只问"投没投"，不跑模型。"""

    def _fake(spec, args):
        calls.append(str(spec.task))
        return 0

    monkeypatch.setattr(cli, "_run_spec", _fake)


# ============================================================ a 再起一趟：同一个 M
def test_a_a_second_start_continues_the_same_m(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a：同一个工作区 `start` 两次 ⇒ 台账里始终只有一条顶趟 M 行。"""
    monkeypatch.setattr(cli, "_agent_seam_factory", _fake_seam_factory)
    ws = tmp_path / "ws"

    code, out, err = _start(ws, FIRST, "s-one")
    assert code == 0, (code, out[-1200:], err[-1200:])
    first = _top_rows(ws)
    assert len(first) == 1, f"第一趟就有 {len(first)} 条顶趟 M 行：{first}"
    mid = str(first[0].get("task_id") or "")
    first_started = str(first[0].get("started_at") or "")
    assert str(first[0].get("status") or "") == "done", first[0]
    runs_first = list(first[0].get("runs") or [])
    assert len(runs_first) == 1, f"第一趟的收口读数没有进 runs[]：{runs_first}"
    assert str(runs_first[0].get("started_at") or "") == first_started, runs_first[0]

    code, out, err = _start(ws, SECOND, "s-two")
    assert code == 0, (code, out[-1200:], err[-1200:])
    both = _top_rows(ws)
    assert len(both) == 1, (
        "再起一趟又新搞了一个 M（台账里出现了第二条顶趟 M 行）："
        f"{[r.get('task_id') for r in both]}")
    assert str(both[0].get("task_id") or "") == mid, (
        f"第二趟换了台账号：{mid} → {both[0].get('task_id')}")
    assert str(both[0].get("started_at") or "") != first_started, (
        "第二趟没有换 `started_at` ⇒ `(task_id, started_at)` 认不出这是新的一趟")
    runs = list(both[0].get("runs") or [])
    assert len(runs) == 2, (
        f"同一行只该有两段（第一趟 + 第二趟）收口读数，实际 {len(runs)} 段：{runs}")
    assert sorted(str(x.get("started_at") or "") for x in runs) == sorted(
        [first_started, str(both[0].get("started_at") or "")]), runs
    assert {str(x.get("status") or "") for x in runs} == {"done"}, runs

    # 第二句话真的到了那个 M：会话里这一趟的 task_id 就是同一个号。
    events, _problem = SS.read_session(ws, sid="s-two")
    starts = [e for e in events if e.get("kind") == "agent_run_start"
              and e.get("role") == "M"]
    assert starts, f"第二趟没有 agent_run_start：{events}"
    assert str(starts[0].get("task") or "") == SECOND, starts[0]
    assert str(starts[0].get("task_id") or "") == mid, (
        f"第二趟报的是另一个台账号：{starts[0].get('task_id')}（那个 M 是 {mid}）")
    assert str(starts[0].get("run_started_at") or "") == str(both[0].get("started_at") or ""), \
        starts[0]


# ============================================================ b 两条入口同一条投递
def test_b_the_two_entries_target_the_same_m(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：M 在跑 ⇒ `start` 投进它名下；M 收工后 ⇒ 仍然落回同一行。"""
    ws = tmp_path / "ws"
    P.ensure_initialized(ws)

    # ---- 第一趟：走真 `start`，M 一步收工（台账里留下那个唯一的 M）。
    monkeypatch.setattr(cli, "_agent_seam_factory", _fake_seam_factory)
    code, out, err = _start(ws, FIRST, "s-b-one")
    assert code == 0, (code, out[-1200:], err[-1200:])
    tops = _top_rows(ws)
    assert len(tops) == 1, tops
    mid = str(tops[0].get("task_id") or "")

    # ---- 让它"正在跑"（判据只要"有收件箱"这一格成立，不跑第二个进程）。
    with Store(ws).tx("tasks", actor="user", note="judge:running") as tx:
        row = dict(tops[0])
        row["status"] = "running"
        row["ended_at"] = None
        tx.upsert("tasks", row, note="judge:running")

    # ---- 第二条入口：M 在跑时 `start` = 投进它名下（不另起一趟）。
    started: list[str] = []
    _stub_run_spec(monkeypatch, started)
    code, out, err = _start(ws, SECOND, "s-b-two")
    assert code == 0, (code, out[-1200:], err[-1200:])
    assert started == [], f"M 在跑却又起了一趟：{started}"
    events, _problem = SS.read_session(ws, sid="s-b-two")
    inter = [e for e in events if e.get("kind") == "agent_interjection"]
    assert len(inter) == 1 and inter[0].get("body") == SECOND, inter
    inbox = [dict(r) for r in Store(ws).rows("tasks")
             if str(r.get("kind") or "") == "message"
             and str(r.get("parent_task_id") or "") == mid]
    assert inbox, f"插话没投进那个 M（{mid}）名下"
    assert str(inbox[0].get("called_by") or "") == U.USER, inbox[0]
    # 投递没有制造第二个 M。
    assert len(_top_rows(ws)) == 1, (
        f"投递之后多出了顶趟 M 行：{[r.get('task_id') for r in _top_rows(ws)]}")

    # ---- 那条 M 收工，再 `start`（走"起一趟"那一支）：还是同一个号。
    with Store(ws).tx("tasks", actor="user", note="judge:done") as tx:
        row = dict(next(r for r in Store(ws).rows("tasks")
                        if str(r.get("task_id") or "") == mid))
        row["status"] = "done"
        row["ended_at"] = "2026-12-11T10:00:00+08:00"
        tx.upsert("tasks", row, note="judge:done")
    monkeypatch.setattr(cli, "_agent_seam_factory", _fake_seam_factory)
    code, out, err = _start(ws, SECOND, "s-b-three")
    assert code == 0, (code, out[-1200:], err[-1200:])
    after = _top_rows(ws)
    assert len(after) == 1 and str(after[0].get("task_id") or "") == mid, (
        f"两条入口没有落到同一行：{[r.get('task_id') for r in after]}（那个 M 是 {mid}）")


# ============================================================ c 反真空
def test_c_without_the_reuse_the_second_start_makes_a_second_m(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c 反真空：把"复用已有 M"摘掉 ⇒ a 的"只有一行"当场翻面。

    摘的是判据本体（`claim_top_level_run` 换回 `open_top_level_run` = 改前的行为），
    不是 a 的断言：同一份夹具、同两条命令，这次必须真的多出一个 M。
    """
    monkeypatch.setattr(cli, "_agent_seam_factory", _fake_seam_factory)
    monkeypatch.setattr(Conductor, "claim_top_level_run", Conductor.open_top_level_run)
    ws = tmp_path / "ws"

    code, out, err = _start(ws, FIRST, "s-c-one")
    assert code == 0, (code, out[-1200:], err[-1200:])
    code, out, err = _start(ws, SECOND, "s-c-two")
    assert code == 0, (code, out[-1200:], err[-1200:])
    tops = _top_rows(ws)
    assert len(tops) == 2, (
        "摘掉复用之后仍然只有一条顶趟 M 行 ⇒ a 的绿不是由复用决定的："
        f"{[r.get('task_id') for r in tops]}")


# ============================================================ 读口本身
def test_the_reader_picks_the_earliest_row_and_names_the_duplicates(
        tmp_path: Path) -> None:
    """`unique_top_level_run`：多行时取最早那趟当"唯一那个"，其余进 duplicates。

    真机 `projects/my-research-2` 就是这一形（t-000001 15:52 / t-000008 19:37）：
    处置是"保留历史、不再新建"，所以读口必须点得出"谁是那个 M、谁是多出来的"。
    """
    ws = tmp_path / "ws"
    P.ensure_initialized(ws)
    cond = Conductor(Store(ws))
    early = cond.open_top_level_run("M", "第一趟")
    late = cond.open_top_level_run("M", "第二趟")
    got = cond.unique_top_level_run("M")
    assert got["checked"] is True, got
    assert got["count"] == 2, got
    assert got["task_id"] == early, got
    assert got["duplicates"] == [late], got


# ============================================================ 「在飞」页的只读标注
def _two_top_runs(ws: Path) -> tuple[str, str]:
    """一个工作区两条顶趟 M + 各自一条未收尾的循环记录（读口/页面同一份夹具）。"""
    P.ensure_initialized(ws)
    cond = Conductor(Store(ws))
    early = str(cond.open_top_level_run("M", "第一趟"))
    late = str(cond.open_top_level_run("M", "第二趟"))
    SS.append(ws, {"kind": "agent_run_start", "role": "M",
                   "task": "第一趟", "task_id": early}, sid="s-one")
    SS.append(ws, {"kind": "agent_run_start", "role": "M",
                   "task": "第二趟", "task_id": late}, sid="s-two")
    return early, late


def test_live_face_names_the_unique_m_and_the_duplicate(tmp_path: Path) -> None:
    """② 后端：`live_face` 把「那个 M」的出生号与 duplicates 逐字给页面。

    真机 my-research-2 读出 `duplicates=["t-000008"]`；这一格只读，不回写、不合并。
    """
    ws = tmp_path / "ws"
    early, late = _two_top_runs(ws)
    face = R.live_face(ws)
    assert face["m_unique_checked"] is True, face["m_unique_reason"]
    assert face["m_unique_code"] == early, face
    assert face["m_unique_duplicates"] == [late], face
    # 两条顶趟都在「未收尾的循环」表里 —— 标注才有落点。
    rows = {str(r.get("task_id") or "") for r in face["running"]}
    assert {early, late} <= rows, face["running"]
    # 唯一读口就是 conductor.unique_top_level_run：同一个工作区再读一次仍是它。
    assert Conductor(Store(ws)).unique_top_level_run("M")["duplicates"] == [late]


#: 把 `liveLoops.duplicateMTopLevelMark` 真跑一遍的转轮（不碰 DOM / preact）。
_DUP_MARK_JS = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [modulePath, payloadPath] = process.argv.slice(2);
const mod = await import(pathToFileURL(modulePath).href);
const payload = JSON.parse(readFileSync(payloadPath, "utf8"));
const out = payload.cases.map((one) => {
  const got = mod.duplicateMTopLevelMark(one.row, one.reading);
  return got === null ? null : { text: got.text, title: got.title };
});
process.stdout.write(JSON.stringify(out));
"""


def _render_dup_marks(cases: list[dict], tmp: Path) -> list[dict | None]:
    """把标注纯函数真跑一遍；返回每个 case 的 `{text,title}` / `null`。"""
    module = NODE.transpile(LIVE_LOOPS_TS, tmp / "liveLoops.mjs")
    payload = tmp / "dup-cases.json"
    payload.write_text(json.dumps({"cases": cases}, ensure_ascii=False), encoding="utf-8")
    runner = NODE.write_module(tmp / "dup-runner.mjs", _DUP_MARK_JS)
    got = NODE.run_json(runner, str(module), str(payload), what="跑「历史重复的 M」标注失败")
    return list(got)


def _dup_mark_problems(marks: list[dict | None], early: str, late: str,
                       roster_name: str = "M2") -> list[str]:
    """② 的判据本体（纯函数：正控与反真空共用同一份检查）。

    - 非唯一那条有标注；
    - 标注里是出生号 `early`，且不是名册名、不是重复行自己的号；
    - 为什么保留那句里同时有 append-only / 不回写 / 不影响 / 本工作区只认 <code>；
    - 唯一那条、只有一个 M、台账读不成这三档都不得出现标注。
    """
    problems: list[str] = []
    if len(marks) != 4:
        return [f"标注只跑出 {len(marks)} 个 case（要 4 个）"]
    dup = marks[0]
    if dup is None:
        problems.append("非唯一那条没有标注")
    else:
        text = str(dup.get("text") or "")
        title = str(dup.get("title") or "")
        if "历史重复的 M" not in text:
            problems.append(f"标注里没有「历史重复的 M」：{text!r}")
        if early not in text:
            problems.append(f"标注里没有出生号 {early}：{text!r}")
        if roster_name in text + title:
            problems.append(f"标注里出现了名册名 {roster_name}：{text!r} / {title!r}")
        if late in text.split("只认")[0]:
            problems.append(f"把重复行自己的号当成了「只认」的那一个：{text!r}")
        for needle in ("append-only", "不回写", "不影响", f"本工作区只认 {early}"):
            if needle not in title:
                problems.append(f"保留理由里少了 {needle!r}：{title!r}")
    if marks[1] is not None:
        problems.append(f"那个唯一的 M 自己被标成重复：{marks[1]}")
    if marks[2] is not None:
        problems.append(f"只有一个 M 时仍出现了标注：{marks[2]}")
    if marks[3] is not None:
        problems.append(f"台账读不成时把「没查成」画成了「没有重复」：{marks[3]}")
    return problems


def test_the_duplicate_mark_uses_the_birth_code_not_the_roster_name(tmp_path: Path) -> None:
    """② 正控：非唯一那条带标注与 why；标注里是出生号（不是名册名 / 不是任务原文）。

    `code` 取 `unique_top_level_run()` 的 `task_id`：顶层发起时它就是这个 M 的实例级
    绝对编码（`identity._instance_code_fields`：出生号 = 本趟台账号）。名册名只在
    名册树里作展示，不进这一句。
    """
    ws = tmp_path / "ws"
    early, late = _two_top_runs(ws)
    face = R.live_face(ws)
    reading = {"checked": face["m_unique_checked"], "code": face["m_unique_code"],
               "duplicates": face["m_unique_duplicates"], "reason": ""}
    cases = [
        {"row": {"task_id": late}, "reading": reading},
        {"row": {"task_id": early}, "reading": reading},
        {"row": {"task_id": early}, "reading": dict(reading, duplicates=[])},
        {"row": {"task_id": late}, "reading": {"checked": False, "code": "",
                                               "duplicates": [], "reason": "读不成"}},
    ]
    got = _render_dup_marks(cases, tmp_path)
    problems = _dup_mark_problems(got, early, late)
    assert problems == [], "\n".join(problems)
    # 接线：页面的「这一行是什么」真的走这两个纯函数。
    live = LIVE_TSX.read_text(encoding="utf-8")
    assert "duplicateMTopLevelMark(" in live, "Live.tsx 没有接「历史重复的 M」标注"
    assert "loopStateMark(" in live, "Live.tsx 的循环行没有走短词 + 悬停"
    assert "m_unique_duplicates" in live, "Live.tsx 没有读后端的 duplicates 读数"


def test_the_duplicate_mark_is_not_vacuous(tmp_path: Path) -> None:
    """② 反真空：把「标注」改成恒返回固定文案（丢掉出生号）⇒ 上面那条必红。"""
    early, late = "t-000001", "t-000002"
    reading = {"checked": True, "code": early, "duplicates": [late], "reason": ""}
    cases = [
        {"row": {"task_id": late}, "reading": reading},
        {"row": {"task_id": early}, "reading": reading},
        {"row": {"task_id": early}, "reading": dict(reading, duplicates=[])},
        {"row": {"task_id": late}, "reading": {"checked": False, "code": "",
                                               "duplicates": [], "reason": "读不成"}},
    ]
    assert _dup_mark_problems(_render_dup_marks(cases, tmp_path), early, late) == []

    text = LIVE_LOOPS_TS.read_text(encoding="utf-8")
    doctored = text.replace(
        "  if (!reading.duplicates.includes(row.task_id)) {\n    return null;\n  }",
        "  return { text: \"历史重复的 M\", title: \"\" };", 1)
    assert doctored != text, "反真空打桩点不在盘上（判据自己过期了）"
    path = tmp_path / "liveLoops.stub.ts"
    path.write_text(doctored, encoding="utf-8")
    stub_module = NODE.transpile(path, tmp_path / "liveLoops.stub.mjs")
    payload = tmp_path / "dup-stub-cases.json"
    payload.write_text(json.dumps({"cases": cases}, ensure_ascii=False), encoding="utf-8")
    runner = NODE.write_module(tmp_path / "dup-stub-runner.mjs", _DUP_MARK_JS)
    got = NODE.run_json(runner, str(stub_module), str(payload),
                        what="跑打桩后的「历史重复的 M」标注失败")
    problems = _dup_mark_problems(list(got), early, late)
    assert problems, "把标注打桩成不含出生号的固定文案之后，检查居然还是绿的"
    assert any("出生号" in p for p in problems), problems
