# -*- coding: utf-8 -*-
"""FIXSUMMON：`conductor.summon` 的参数名只有一套；M 关于 C 的教法只有一套。

## 现场（`temp/audit-surface/REPORT.md` S2 / S3，2026-12-01 复现）

① M 的成文政策教它 `conductor.summon(role="C")`，而工具面声明的是
`target_role`；生产分发点是 `registry.call(name, role=..., **args)` ⇒ 照教法发一次
就撞 `TypeError: ... got multiple values for keyword argument 'role'`，结果里没有
`kind` / `meta` / 怎么改（只有一行 `TypeError: ...`）。同一份提示词的另一处
（`agent_skills.py` 的「两个最容易猜错的键名」）却写着正确答案 `target_role`。

② M 的同一份政策里两处相反：一处要 C 登记 `kind=proof_chain` 的
`analysis_reports` 报告，另一处写「C 的产物是返回值本身、不落台账」与
「M 不要直接派 C 要结论」⇒ 真机那一趟 C 一次没被派（`tasks` 734 行里 C 0 行、
`analysis_reports` 0 行），R8 要的那一行因此不出现。

## 判据（a–g）

| # | 判据 | 反真空 |
|---|---|---|
| a | 照渲染面教法里的 `conductor.summon(...)` 写法发一次 ⇒ 真派出去、不抛 TypeError | f：把参数名改回 `role` ⇒ a 红 |
| b | 用保留参数名（`role` / `name`）调 ⇒ 受控拒（`kind=param_error` + `how_to_fix` 正路），不是裸 TypeError | 同一份 args 直接喂分发点必抛（改前形态） |
| c | 渲染面里关于 C 的教法只有一套：能派 C、产物落 `analysis_reports`、`proof_chain` 是五档之一 | c2：把旧的反向句塞回去 ⇒ 红；e：删掉「派 C」那一条 ⇒ 红 |
| d | 最小工作区真跑 M→C ⇒ C 有任务、`analysis_reports` 有 `proof_chain` 行、M 的 `conductor.state` 读得到它 | 见 e（派不出去 ⇒ 三者都缺） |
| g | C 的产物读不到 ⇒ `state=unreadable` / `checked=false`（unknown），不折成「没派」 | 三分：absent / present / unreadable 互不相等 |
"""
from __future__ import annotations

import dataclasses
import json
import pathlib
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import papermapping as PM
from agentflow import schema as S
from agentflow.agent_loop import AgentLoop, LlmBackend, run_role
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.specs import m as MSPEC
from agentflow.store import Store
from agentflow.tools import build_registry

#: 教法里的逐字锚点（模型面那一句；R6：一般化的习惯，不带任务名）。
ANCHOR = "证明链要 C 核一遍"

#: 旧口径的两句相反教法（再出现就是"两套教法"）。
CONTRADICTIONS = ("C 的产物是返回值本身、不落台账", "M 不要直接派 C")


# ============================================================ 教法判据本体


def _policy_items() -> tuple[str, ...]:
    """M 的 policy 正文（每次现读 `SPEC.brief.policy`；反真空要能把它换掉）。"""
    return tuple(str(x) for x in (MSPEC.SPEC.brief.policy or ()))


def _anchor_items(items=None) -> list[str]:
    src = _policy_items() if items is None else tuple(items)
    return [x for x in src if ANCHOR in x]


_CALL_RE = re.compile(r"conductor\.summon\(([^)]*)\)")
_ARG_RE = re.compile(r'([a-z_][a-z0-9_]*)="([^"]*)"')


def _documented_summon_args(text: str) -> dict[str, str]:
    """从教法正文里读出 `conductor.summon(...)` 那一行示例的实参名。"""
    match = _CALL_RE.search(text)
    assert match is not None, f"教法里没有 `conductor.summon(...)` 的示例行：{text[:200]}"
    return dict(_ARG_RE.findall(match.group(1)))


def _teaching_problems(items=None) -> list[str]:
    """c 的判据本体：空清单 = 渲染面关于 C 的教法只有一套（返回问题清单，不抛）。"""
    src = _policy_items() if items is None else tuple(items)
    problems: list[str] = []
    hits = _anchor_items(src)
    if len(hits) != 1:
        return [f"写着「{ANCHOR}」的条目应当恰好 1 条，实际 {len(hits)} 条"]
    text = hits[0]
    try:
        args = _documented_summon_args(text)
    except AssertionError as exc:
        problems.append(str(exc))
        args = {}
    if args.get("target_role") != "C":
        problems.append(f"教法的示例行没有把收件人写成 `target_role=\"C\"`：{args}")
    if "role" in args:
        problems.append("教法的示例行仍用分发器的保留参数名 `role`（会撞成裸 TypeError）")
    for needle in ("analysis.register_report", "analysis_reports", "proof_chain"):
        if needle not in text:
            problems.append(f"「{ANCHOR}」那一条里没有 {needle!r}")
    # C 的产物落点只有一套：五档 kind 都要在讲落点的那几条里逐字出现。
    landing = [x for x in src
               if "analysis.register_report" in x and "analysis_reports" in x]
    if not landing:
        problems.append("没有任何一条教法把 C 的报告落点说成 `analysis_reports`")
    else:
        kinds_text = "\n".join(landing)
        for kind in S.REPORT_KINDS:
            if f"`{kind}`" not in kinds_text:
                problems.append(f"讲 C 产物落点的那几条里没有 kind 档 {kind!r}")
    # 旧口径不许再出现（两处相反 ⇒ 红）。
    for item in src:
        for bad in CONTRADICTIONS:
            if bad in item:
                problems.append(f"仍有一条相反的教法：{bad!r}")
        if "C 的产物" in item and "不落台账" in item:
            problems.append(f"仍有一条说 C 的产物不落台账：{item[:60]}")
    # 「M 能直接派 C」这一句要有一处（不是只靠"派 C 的动作名"暗示）。
    if not any("M 可以直接派 C" in x for x in src):
        problems.append("没有一条教法明说「M 可以直接派 C」")
    return problems


def _assert_c(items=None) -> None:
    problems = _teaching_problems(items)
    assert not problems, "；".join(problems)


def _assert_a(items, dispatch) -> dict:
    """a 的判据本体：照教法真的发一次 `conductor.summon`，要求派出去且不是 TypeError。"""
    _assert_c(items)
    text = _anchor_items(items)[0]
    args = _documented_summon_args(text)
    args["task"] = ("把 L1…Ln → 主定理的依赖链核一遍：断在哪、哪一条承重、"
                    "有没有循环依赖")
    args.setdefault("input_key", "M.C.proof_chain")
    out = dispatch(args)
    assert not str(out.get("error") or "").startswith("TypeError"), (
        f"照教法发一次仍然撞成裸 TypeError：{out}")
    assert out.get("ok") is True, out
    data = out.get("data") or {}
    assert data.get("role") == "C", out
    return dict(data)


# ============================================================ 最小真接线


class _Scripted:
    """照剧本回答的替身模型（与 `test_d_summons_c_and_c_reports_back.py` 同款）。"""

    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None, **kw):
        self.prompts.append(prompt)
        reply = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        text = reply(prompt) if callable(reply) else str(reply)
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 10,
                                  "tokens_out": 10, "error_detail": "",
                                  "error_kind": ""})()


CHAIN_SUMMARY = "L1→L3→主定理 3 跳、无循环；承重的是 L3"
CHAIN_MARKDOWN = ("# 证明链\n\n- L1 → L3（L3 的证明第 2 步）\n"
                  "- L3 → 主定理（主定理的证明第 1 步）\n- 没有循环依赖\n")


def _c_report(_prompt: str) -> str:
    return json.dumps({"tool": "analysis.register_report",
                       "args": {"kind": "proof_chain", "summary": CHAIN_SUMMARY,
                                "markdown": CHAIN_MARKDOWN},
                       "why": "派我的人要的是证明链的读数"}, ensure_ascii=False)


def _notify_final(text: str) -> str:
    return json.dumps({"final": text, "evidence": [],
                       "notify": {"to": "M", "summary": f"收工：{text}",
                                  "body": "## 结论\n见 final。\n## 依据\n（见这一趟的步骤）\n"}},
                      ensure_ascii=False)


#: M 的第一拍就照教法（`target_role`）派 C；第二拍读 `conductor.state`。
SCRIPTS: dict[str, list] = {
    "M": [
        json.dumps({"tool": "conductor.summon",
                    "args": {"target_role": "C",
                             "task": ("把 L1→主定理的证明链核一遍：断在哪、哪一条承重、"
                                      "有没有循环依赖；用 proof_chain 读链，并用 "
                                      "analysis.register_report 登记 kind=proof_chain 的报告"),
                             "input_key": "M.C.proof_chain"},
                    "why": "成文前要 C 的链读数"}, ensure_ascii=False),
        json.dumps({"tool": "conductor.state", "args": {}, "why": "看 C 的报告"},
                   ensure_ascii=False),
        _notify_final("C 的证明链报告已登记"),
    ],
    "C": [_c_report, json.dumps({"final": "证明链报告已登记", "evidence": []},
                                ensure_ascii=False)],
}

LOOPS: dict[tuple[str, str], dict] = {("M", ""): {}, ("C", ""): {}}


def _world(root: pathlib.Path):
    """最小真接线：store + M/C 各跑真循环 + 真工具面。"""
    st = Store(root)
    st.init()
    gateways = {role: _Scripted(replies) for role, replies in SCRIPTS.items()}
    backend = LlmBackend(
        inner=LocalBackend({}), loops=LOOPS, session_root=st.root,
        seam_factory=lambda role: LlmSeam(role=role, session_root=st.root,
                                          gateway=gateways[role],
                                          price=(0.0, 0.0), sid="t"),
        max_steps=6, store=st, sid="t")
    cond = Conductor(st, policy=None, backend=backend)
    backend.conductor = cond
    built = build_registry(store=st, conductor=cond, workspace_root=str(st.root))
    backend.registry = built.registry
    return st, cond, built.registry, gateways


def _run_m(st, cond, registry, gateways) -> object:
    return run_role("M", "把研究整理成论文并收工", store=st, registry=registry,
                    conductor=cond,
                    seam=LlmSeam(role="M", session_root=st.root, gateway=gateways["M"],
                                 price=(0.0, 0.0), sid="t"),
                    workspace_root=str(st.root), sid="t", from_env=False, max_steps=6)


def _state_data(root: pathlib.Path) -> dict:
    """M 的读数面：真调 `conductor.state`（真工具体）。"""
    st = Store(root)
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    reg = build_registry(store=st, conductor=cond, workspace_root=str(root)).registry
    res = reg.call("conductor.state", {}, role="M")
    assert res.ok, res
    return dict(res.data)


# ============================================================ a 照教法真的发


def test_a_the_documented_call_dispatches_c_without_a_typeerror(
        tmp_path: pathlib.Path) -> None:
    """a：照渲染面教法的写法发一次 ⇒ 真派出去、返回里有 role=C（不是裸 TypeError）。"""
    st, cond, registry, _gateways = _world(tmp_path / "ws")
    loop = AgentLoop(role="M", session_root=st.root, registry=registry, seam=None)

    def dispatch(args: dict) -> dict:
        return loop._do_tool({"name": "conductor.summon", "args": args,
                              "why": "照教法发一次"})

    data = _assert_a(_policy_items(), dispatch)
    # 真派出去：台账里有 C 的行，父是 M。
    c_rows = [dict(r) for r in st.rows("tasks") if str(r.get("role") or "") == "C"]
    assert len(c_rows) == 1, [dict(r) for r in st.rows("tasks")]
    assert str(c_rows[0].get("called_by") or "") == "M", c_rows[0]
    assert data.get("task_id") == c_rows[0].get("task_id"), (data, c_rows[0])


# ============================================================ b 保留参数名受控拒


def test_b_reserved_parameter_names_are_refused_with_a_way_out(
        tmp_path: pathlib.Path) -> None:
    """b：`role` / `name` 写进 args ⇒ 受控拒 + `how_to_fix` 正路，不是裸 TypeError。"""
    st = Store(tmp_path / "ws")
    st.init()
    reg = build_registry(store=st, workspace_root=str(st.root)).registry
    loop = AgentLoop(role="M", session_root=st.root, registry=reg, seam=None)

    role_args = {"role": "C", "task": "把 L1…Ln → 主定理的依赖链核一遍"}
    out = loop._do_tool({"name": "conductor.summon", "args": role_args, "why": "照旧教法"})
    assert out.get("ok") is False, out
    assert out.get("kind") == "param_error", out
    assert (out.get("meta") or {}).get("kind") == "param_error", out
    fix = str((out.get("meta") or {}).get("how_to_fix") or "")
    assert "target_role" in fix, fix
    error = str(out.get("error") or "")
    assert not error.startswith("TypeError"), error
    assert "role" in error, error
    # 工具没执行：没有 data、台账里没有留下任何 C 行。
    assert not out.get("data"), out
    assert not [r for r in st.rows("tasks") if str(r.get("role") or "") == "C"]

    # `name` 那一档照旧受控拒（不许因为扩了 `role` 就把它放松）。
    #
    # 2026-12-02 重钉（ENVELOPE）：完整的「整只信封再包一层」形状
    # （`args = {"name": <工具名>, "args": {…真参数…}}`）已由 `unwrap_call_envelope`
    # 拆封执行（判据在 `tests/test_the_same_refusal_cannot_loop.py` 一族），不再落到
    # 保留名拒信上。所以这里给的是只剩一个裸 `name` 键的形状（模型抄了外层
    # 却漏了内层 `args`）：它不是完整信封、拆不了，分发点照样会撞名，必须受控拒。
    name_args = {"name": "conductor.summon", "target_role": "C", "task": "x"}
    out2 = loop._do_tool({"name": "conductor.summon", "args": dict(name_args)})
    assert out2.get("ok") is False and out2.get("kind") == "param_error", out2
    assert "`args`" in str((out2.get("meta") or {}).get("how_to_fix") or ""), out2

    # 反真空：同一份 args 直接喂分发点（改前的形态）必抛 TypeError ——
    # 受控拒不是"分发点本来就不崩"，而是这一层先把会崩的键挡下。
    with pytest.raises(TypeError) as caught:
        reg.call("conductor.summon", role="M", **role_args)
    assert "multiple values" in str(caught.value), str(caught.value)


# ============================================================ c 教法只有一套


def test_c_the_rendered_face_has_one_teaching_about_c() -> None:
    """c：渲染面里能派 C / 产物落 analysis_reports / proof_chain 是一档，且没有相反的句子。"""
    _assert_c()
    prompt = AP.system_prompt("M", registry=build_registry().registry,
                              task="把研究整理成论文", workspace_root="D:/x")
    assert ANCHOR in prompt, "这一条没有进 M 的渲染面（写在 policy 里不算）"
    for bad in CONTRADICTIONS:
        assert bad not in prompt, f"渲染面里仍有相反的教法：{bad}"
    args = _documented_summon_args(_anchor_items()[0])
    assert args.get("target_role") == "C" and "role" not in args, args


def test_c2_putting_the_old_opposite_teaching_back_turns_c_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """c2（反真空）：把旧的反向句塞回 policy ⇒ c 必须红；恢复 ⇒ 又绿。"""
    live = MSPEC.SPEC
    old = ("调查这一类任务：验收表里加一行 `c_analysis_runs`"
           "（**C 的产物是返回值本身、不落台账**）；M 不要直接派 C 要结论。")
    broken = dataclasses.replace(
        live, brief=dataclasses.replace(
            live.brief, policy=tuple(live.brief.policy or ()) + (old,)))
    monkeypatch.setattr(MSPEC, "SPEC", broken, raising=True)
    with pytest.raises(AssertionError) as exc:
        _assert_c()
    assert "不落台账" in str(exc.value) or "不要直接派 C" in str(exc.value), str(exc.value)
    monkeypatch.setattr(MSPEC, "SPEC", live, raising=True)
    _assert_c()


# ============================================================ d 最小工作区真跑


def test_d_a_real_m_c_run_dispatches_c_lands_the_report_and_m_reads_it(
        tmp_path: pathlib.Path) -> None:
    """d：真跑 M→C ⇒ C 有任务、`analysis_reports` 有 proof_chain 行、M 的读数看得见。"""
    st, cond, registry, gateways = _world(tmp_path / "ws")
    run = _run_m(st, cond, registry, gateways)
    assert run.stop_reason == "final", run.to_dict()

    tasks = [dict(r) for r in st.rows("tasks")]
    c_rows = [r for r in tasks if str(r.get("role") or "") == "C"]
    assert len(c_rows) == 1, tasks
    assert str(c_rows[0].get("called_by") or "") == "M", c_rows[0]
    assert str(c_rows[0].get("status") or "") not in ("", "pending"), c_rows[0]

    reading = PM.proof_chain_report_reading(st.root)
    assert reading["checked"] is True, reading
    assert reading["state"] == "present" and reading["proof_chain"] == 1, (
        f"`analysis_reports` 里没有 proof_chain 报告 ⇒ C 没被派（或派了没产出）：{reading}")
    row = next((r for r in st.rows("analysis_reports")
                if str(r.get("report_id") or "") == reading["report_ids"][0]), {})
    assert str(row.get("kind") or "") == "proof_chain", row
    assert str(row.get("summary") or "") == CHAIN_SUMMARY, row

    # M 自己的读数：它的 `conductor.state` 那一步里看得见同一份报告。
    state_steps = [s for s in run.steps
                   if s.shape == "tool"
                   and str((s.payload or {}).get("name") or "") == "conductor.state"]
    assert state_steps, [s.to_dict() for s in run.steps]
    got = dict(((state_steps[-1].result or {}).get("data") or {}).get("proof_chain_report") or {})
    assert got.get("checked") is True, got
    assert got.get("state") == "present", got
    assert got.get("report_ids") == reading["report_ids"], got
    assert any("proof_chain_report" in p for p in gateways["M"].prompts), \
        "M 的下一步提示词里看不见这条读数"


# ============================================================ e 反真空：删掉派 C


def test_e_anti_vacuum_deleting_the_dispatch_c_teaching_turns_c_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """e：把「派一次 C」那条教法删掉 ⇒ c 必须红；放回 ⇒ 又绿。"""
    live = MSPEC.SPEC
    trimmed = dataclasses.replace(
        live, brief=dataclasses.replace(
            live.brief,
            policy=tuple(x for x in (live.brief.policy or ()) if ANCHOR not in x)))
    monkeypatch.setattr(MSPEC, "SPEC", trimmed, raising=True)
    with pytest.raises(AssertionError) as exc:
        _assert_c()
    assert ANCHOR in str(exc.value), str(exc.value)
    monkeypatch.setattr(MSPEC, "SPEC", live, raising=True)
    _assert_c()


# ============================================================ f 反真空：改回 role


def test_f_anti_vacuum_changing_the_parameter_name_back_to_role_turns_a_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """f：把教法的参数名改回 `role` ⇒ a 的判据本体必须红（正路是 `target_role`）。"""
    live = MSPEC.SPEC
    items = list(live.brief.policy or ())
    index = next(i for i, x in enumerate(items) if ANCHOR in x)
    items[index] = str(items[index]).replace('target_role="C"', 'role="C"')
    broken = dataclasses.replace(
        live, brief=dataclasses.replace(live.brief, policy=tuple(items)))
    monkeypatch.setattr(MSPEC, "SPEC", broken, raising=True)

    def _must_not_be_reached(_args: dict) -> dict:  # pragma: no cover - 断言先红
        raise AssertionError("判据本体已经放过 role 写法，走到了真派活这一步")

    with pytest.raises(AssertionError) as exc:
        _assert_a(_policy_items(), _must_not_be_reached)
    assert "target_role" in str(exc.value) or "role" in str(exc.value), str(exc.value)
    monkeypatch.setattr(MSPEC, "SPEC", live, raising=True)
    _assert_c()


# ============================================================ g 三态：读不到是 unknown


def test_g_an_unreadable_chain_report_is_unknown_not_absent(
        tmp_path: pathlib.Path) -> None:
    """g：`data/analysis_reports.json` 读不成 ⇒ `unreadable`/`checked=false`，不折成没派。"""
    root = tmp_path / "ws"
    st = Store(root)
    st.init()

    absent = _state_data(root)["proof_chain_report"]
    assert absent["checked"] is True and absent["state"] == "absent", absent

    (root / "data" / "analysis_reports.json").write_text("{broken", encoding="utf-8")
    unreadable = _state_data(root)["proof_chain_report"]
    assert unreadable["checked"] is False, unreadable
    assert unreadable["state"] == "unreadable", unreadable
    assert unreadable["state"] != "absent", "读不成被折成了「没派」"
    assert "没查成" in str(unreadable.get("why") or ""), unreadable

    # present：同一份读口在真有一行时必须说 present（三态互不相等）。
    payload = {"schema_version": S.SCHEMA_VERSION,
               "rows": [{"report_id": "000000", "kind": "proof_chain",
                         "summary": "L1→L2 一跳", "request": "", "params": {},
                         "payload": {}, "markdown_path": "", "created_at": "",
                         "created_by": "agent-C"}]}
    (root / "data" / "analysis_reports.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    present = _state_data(root)["proof_chain_report"]
    assert present["checked"] is True and present["state"] == "present", present
    assert present["report_ids"] == ["000000"], present
    assert len({absent["state"], unreadable["state"], present["state"]}) == 3
