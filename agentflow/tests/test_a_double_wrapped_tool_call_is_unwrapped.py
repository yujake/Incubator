# -*- coding: utf-8 -*-
"""整个调用信封被多包一层 ⇒ 拆封执行（不是受控拒），并在结果里留 `unwrapped=true`。

## 为什么判据从「拒」改成「拆」（2026-12-02，真机读数逼出来的）

旧判据（本文件的前身 `test_a_double_wrapped_tool_call_is_refused.py`）守的是：
信封多包一层 ⇒ `ok=False` + `kind=param_error` + `how_to_fix`，工具不执行。
它的现场是 2026-11-19 的 `projects/lp-ball-10`（会话行 3419）：M 给 `conductor.closing`
的 `args` 是 `{"name": "conductor.closing", "args": {…全量实参…}}`，撞成裸 `TypeError`。
那时的修法是加一句更好的拒信。

五天后同形态复发，而且这次它不是一个孤立的笔误：真机 `projects/paper-rewrite-3`
（2026-12-02 10:10:34）一个模型回合给了 13 条 `conductor.patrol_verdict`，
每一条的 `args` 都是 `{"name": "conductor.patrol_verdict", "args": {"code": …, "verdict": …}}`
—— 那是模型把「自己在同一个回合里刚要过的那一批调用」原样重发了一遍。
拒信一条不落地被同一道闸拒掉：8 条 `param_error` 在逐条循环里累成"同一拒因 5 连"
⇒ `refusal_stopped` 判停，整趟 88 分钟 / $5.63 死在一个纯格式错误上，
而这一批本可以落地 10 条结论（13 个号里 3 个已经 done）。加拒信不是修法。

所以判据改成：内层 `name` 等于正在调的这件工具 ⇒ 取内层执行，留读数；
内层写的是另一件工具 ⇒ 仍然受控拒（"多包一层"与"包错"必须分得开，
否则拆封就成了"凡带 name 一律放行"）。

## 判据

| # | 判据 | 造的是什么现场 |
|---|---|---|
| a | 信封多包一层（内层 name = 本工具）⇒ `ok=True`、`unwrapped=True`、工具真的执行了 | 真机那一份 `args`（`fs.list`） |
| a-负控 | 同一份 `args` 直接喂给 `registry.call`（改前的分发）必须抛 `TypeError` | 证明 a 的绿灯压在这一格上 |
| b | 内层 `name` 是另一件工具 ⇒ 受控拒（`kind=param_error`），工具一个字节都没执行 | 反真空：把"包错"也算拆封 ⇒ b 红 |
| b-反真空 | 把 `unwrap_call_envelope` 打桩成不拆 ⇒ a 退回今天的 `param_error` | 证明 a 的绿灯压在那一段上 |
| c | 不是只对一件工具：`fs.list` / `fs.stat` / `conductor.board` 同样拆 | 判据在分发点，不在某件工具的壳里 |
| d | 内层 `args` 不是 mapping / 内层 `name` 不是字符串 ⇒ 不拆，仍受控拒 | 拆封的射程（只认那一种形状） |
| e | 外层多出一个键（`why` 一类自述字段）⇒ 合并进内层，冲突留在读数里 | 不静默丢参数 |
| f | 正确形状照旧执行，且结果里没有 `unwrapped` 这一格（三态：没拆 ≠ 拆了） | "没拆"不许长得像"拆了" |

"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import agent_loop as AL
from agentflow.agent_loop import AgentLoop
from agentflow.store import Store
from agentflow.tools import build_registry


# ---------------------------------------------------------------- 夹具


def _registry(tmp_path: pathlib.Path):
    (tmp_path / "data").mkdir(exist_ok=True)
    st = Store(tmp_path)
    st.init()
    return build_registry(store=st, workspace_root=tmp_path).registry


def _loop(tmp_path: pathlib.Path) -> AgentLoop:
    return AgentLoop(role="M", session_root=tmp_path, registry=_registry(tmp_path),
                     seam=None)


#: 真机那一份形状（内层是这件工具真正的实参）。
WRAPPED = {"name": "fs.list", "args": {"path": "."}}


# ============================================================ a 拆封执行


def test_a_a_double_wrapped_envelope_is_unwrapped_and_run(
        tmp_path: pathlib.Path) -> None:
    """a：信封被多包一层 ⇒ 拆封、工具真跑、留 `unwrapped=True`（改前：受控拒 + 没跑）。"""
    loop = _loop(tmp_path)
    res = loop._do_tool({"name": "fs.list", "args": dict(WRAPPED), "why": "真机形状"})

    assert res.get("ok") is True, res
    assert res.get("tool") == "fs.list", res
    assert res.get("unwrapped") is True, res
    assert res.get("unwrapped_name") == "fs.list", res
    # 工具真的执行了：`fs.list` 跑起来才会给出 entries。
    assert (res.get("data") or {}).get("entries") is not None, res
    # 受控拒那几格一格都不该出现（它不是"被拒"，是"被执行了"）。
    assert "kind" not in res and "how_to_fix" not in (res.get("meta") or {}), res


def test_a2_the_same_args_would_crash_the_old_dispatch(tmp_path: pathlib.Path) -> None:
    """a-负控：同一份 `args` 喂给改前的分发（`registry.call(name, **args)`）必须抛。

    这一条是 a 的地基：如果这一份形状压根不会崩，那"拆封"就只是顺手多做一件事，
    而不是"把一个必然失败的调用救回来"。
    """
    reg = _registry(tmp_path)
    with pytest.raises(TypeError) as caught:
        reg.call("fs.list", role="M", **WRAPPED)
    assert "multiple values" in str(caught.value), str(caught.value)


# ============================================================ b 内层换了工具 ⇒ 仍拒


def test_b_an_inner_name_of_another_tool_is_still_refused(
        tmp_path: pathlib.Path) -> None:
    """b（反真空）：内层 `name` 是另一件工具 ⇒ 不拆、受控拒、工具没执行。

    没有这一条，a 可以被"凡 `args` 里有 name/args 就一律放行"满足 —— 那是把
    「包错」当成「多包一层」，一次真的派错工具就会被静默执行到另一件工具上。
    """
    loop = _loop(tmp_path)
    res = loop._do_tool({"name": "fs.list",
                         "args": {"name": "fs.stat", "args": {"path": "."}}})

    assert res.get("ok") is False, res
    assert res.get("kind") == "param_error", res
    assert res.get("meta", {}).get("kind") == "param_error", res
    fix = str(res.get("meta", {}).get("how_to_fix") or "")
    assert fix, "受控拒必须带改法（`how_to_fix`）"
    assert "`args`" in fix and "直接" in fix, fix
    error = str(res.get("error") or "")
    assert "参数形状不对" in error and "name" in error, error
    assert "multiple values" not in error, "受控拒里不许再出现解释器那句裸异常：" + error
    # 工具没执行：结果里没有 `data` 的条目。
    assert not (res.get("data") or {}).get("entries"), res
    # 三态：没拆就一格 `unwrapped` 都不写（不许把"没拆"写成 `unwrapped=False`）。
    assert "unwrapped" not in res, res


def test_b2_without_the_unwrap_step_the_same_call_goes_back_to_param_error(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b-反真空：把拆封那一段打桩成"不拆" ⇒ a 的那条调用退回今天的 `param_error`。

    没有这一条，a 有可能只是被别的东西满足的（比如 `dispatch_arg_refusal` 哪天被删掉）。
    """
    monkeypatch.setattr(AL, "unwrap_call_envelope", lambda name, raw, args: (args, {}))
    loop = _loop(tmp_path)
    res = loop._do_tool({"name": "fs.list", "args": dict(WRAPPED)})

    assert res.get("ok") is False, res
    assert res.get("kind") == "param_error", res
    assert "unwrapped" not in res, res


# ============================================================ c 不是只对一件工具


def test_c_the_unwrap_is_not_special_cased_to_one_tool(tmp_path: pathlib.Path) -> None:
    """c：`fs.list` 之外的工具同样拆封（判据在分发点，不在某一件工具的壳里）。"""
    for name in ("fs.status", "fs.list", "conductor.board"):
        got, reading = AL.unwrap_call_envelope(
            name, name, {"name": name, "args": {"path": "."}})
        assert reading.get("unwrapped") is True, (name, reading)
        assert got == {"path": "."}, (name, got)
    # 没有 `name` 键 ⇒ 不拆（不是所有 args 都被"拆"）。
    assert AL.unwrap_call_envelope("fs.list", "fs.list", {"path": "."})[1] == {}
    assert AL.unwrap_call_envelope("fs.list", "fs.list", {})[1] == {}


# ============================================================ d 拆封的射程


def test_d_only_the_envelope_shape_is_unwrapped() -> None:
    """d：内层不是 mapping / 内层 name 不是字符串 ⇒ 不拆（交给 `dispatch_arg_refusal`）。"""
    for args in ({"name": "fs.list", "args": "."},
                 {"name": "fs.list", "args": ["path", "."]},
                 {"name": "fs.list", "args": None},
                 {"name": ["fs.list"], "args": {"path": "."}},
                 {"name": 7, "args": {"path": "."}}):
        got, reading = AL.unwrap_call_envelope("fs.list", "fs.list", args)
        assert reading == {}, (args, reading)
        assert got == args, (args, got)
    # 同一份东西走分发点 ⇒ 仍是受控拒（拆不出来就不许放行）。
    assert AL.dispatch_arg_refusal("fs.list", {"name": "fs.list", "args": "."}).get("kind") \
        == "param_error"


# ============================================================ e 外层多出来的键


def test_e_extra_outer_keys_are_merged_not_dropped() -> None:
    """e：外层多出一个键 ⇒ 合并进内层；与外层同名的冲突留在读数里（不静默丢）。"""
    got, reading = AL.unwrap_call_envelope(
        "fs.list", "fs.list", {"name": "fs.list", "args": {"path": "."}, "why": "自述"})
    assert got == {"path": ".", "why": "自述"}, got
    assert reading.get("unwrapped_extra") == ["why"], reading

    got, reading = AL.unwrap_call_envelope(
        "fs.list", "fs.list",
        {"name": "fs.list", "args": {"path": ".", "why": "内层"}, "why": "外层"})
    assert got == {"path": ".", "why": "内层"}, "内层是模型真正要交给工具的那一份"
    assert reading.get("unwrapped_conflicts") == ["why"], reading


# ============================================================ f 正确形状照旧


def test_f_the_correct_shape_still_runs_and_carries_no_unwrapped_reading(
        tmp_path: pathlib.Path) -> None:
    """f：外层形状不变 ⇒ 照旧执行，且结果里没有 `unwrapped`（三态：没拆 ≠ 拆了）。"""
    loop = _loop(tmp_path)
    res = loop._do_tool({"name": "fs.list", "args": {"path": "."}})
    assert res.get("ok") is True, res
    assert (res.get("data") or {}).get("entries") is not None, res
    assert "unwrapped" not in res, res


def test_the_reading_is_a_bool_and_not_a_truthy_string() -> None:
    """读数的类型本身也是判据：`unwrapped` 必须是 `True`，不是 "true" / 1。"""
    _got, reading = AL.unwrap_call_envelope(
        "fs.list", "fs.list", {"name": "fs.list", "args": {"path": "."}})
    assert reading.get("unwrapped") is True, reading
    assert isinstance(reading.get("unwrapped_name"), str), reading
    assert isinstance(reading.get("unwrapped_extra"), list), reading
