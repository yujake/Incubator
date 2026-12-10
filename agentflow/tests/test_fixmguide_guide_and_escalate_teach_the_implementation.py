# -*- coding: utf-8 -*-
"""判据：`conductor.guide` 的「发没发」可判 + C/L 的 escalate 教法与实现一致（FIXMGUIDE）。

## 审计出处（要复算的原始读数）

- `temp/audit-mad/REPORT.md` §1.2 的 M13 / §1.7 第 2 条：`conductor.guide` 在没有发送方时
  返回 `ok=true`、`chain_text=""`、`delivered_to=[]`、`refused="no_identity"`、空 `note`
  —— 模型据此认为"已经发出去了"。
- `temp/audit-cross/REPORT.md` 的 C-K4 / C-P2 / L-P5：C 与 L 的提示词教「用
  `conductor.escalate` 向 M 请求」，而收件人是运行期解析出的父，成功即本趟以
  `stop_reason=escalated` 收工（`conductor_tools.py:1807-1808`）；C 的父可能是
  M / B / D / F / G / L，L 的父正常是 B。

## 这一份守什么

| 判据 | 守的那件事 |
|---|---|
| a | 无发送方 ⇒ 返回值让模型能判"没发出去"。选了做法 (b)：`ok=true` 说"这趟调用跑完了"、`delivered=false` + `note` 里逐字「没发出去」说"正文一步没动"。不选 (a)：`unknown`（没查成）不许折成失败（三态纪律，`status` 仍逐字保留三档）；不选 (c)：身份是运行期挂的，不是参数，调用口判不了 |
| b | 反真空：把可判读数摘回审计实测的旧形态（`ok=true`、空链、空 `note`）⇒ a 的判读函数判"不可判" |
| c | 有发送方 ⇒ 照旧 `ok`、`delivered=true`、`chain_text` 非空（不许误伤） |
| d | C 的渲染面里 escalate 的说明与实现一致（收件人=父、不是 M、成功即本趟收工、父可能是谁） |
| e | L 的渲染面同上 |
| f | 反真空：把共用段改回"向 M 请求" ⇒ d/e（同一个判读函数、同一条渲染路径）必红 |

零模型调用：提示词是纯函数；guide / escalate 只走台账、名册与会话事件，不调模型。
"""
from __future__ import annotations

import os
import re
from collections.abc import Mapping
from typing import Any

import pytest

from agentflow import agent_prompts as AP
from agentflow import leanscope as LS
from agentflow import secretary as SEC
from agentflow import shared_policy as SP
from agentflow.conductor import Conductor, LocalBackend, calling_as
from agentflow.store import Store
from agentflow.tools import ToolRegistry, build_registry

SID = "fixmguide"

#: 强调符号与空白：判断"读到的意思"，不判排版（与本仓其它提示词判据同一口径）。
_EMPHASIS = re.compile(r"[\s*`]+")


def _flat(text: str) -> str:
    return _EMPHASIS.sub("", str(text))


# ---------------------------------------------------------------- 工作区

def _agent_row(cond: Conductor, *, parent: str, role: str, key: str) -> str:
    """造一条代理行（与 `summon` 建的那种同形）。"""
    prow = cond._task(parent) or {}
    return cond._write_new_row({
        "task_id": "", "role": role, "action": "run_once", "called_by": "M",
        "parent_task_id": parent, "depth": int(prow.get("depth") or 1) + 1,
        "input_key": key, "status": "running", "outcome": None,
        "refusal_reason": None, "instance": "", "detail": f"{role} 的活（{key}）",
        "error": None, "started_at": "2026-11-28T00:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note=f"start:{role}.run_once")


def _env(tmp_path) -> dict[str, Any]:
    """M → D → C 三行 + 真装配（guide 用它；C 的父是 D）。"""
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    reg = build_registry(store=st, conductor=cond).registry
    top = cond.open_top_level_run("M", "fixmguide 判据的顶趟")
    d = _agent_row(cond, parent=top, role="D", key="fix@d")
    c = _agent_row(cond, parent=d, role="C", key="fix@c")
    return {"ws": ws, "st": st, "cond": cond, "reg": reg, "top": top, "d": d, "c": c}


def _guide_without_sender(env: dict[str, Any]):
    """顶趟身份仍在（role=M），但这一趟没有台账号（`my_task_id=""`）⇒ 无发送方。"""
    with calling_as("", "M", session_root=str(env["ws"]), sid=SID):
        return env["reg"].call("conductor.guide", role="M",
                               to="D1", text="先补验收表 P12 再交")


# ---------------------------------------------------------------- a/b 的判读函数

def _delivery_reading(payload: object) -> str:
    """从一次 guide 的返回里读出「到底发没发」：`sent` / `not_sent` / `undecidable`。

    判的是可判性，不是某个键名：正向要有凭据（`delivered=true` 且链尾与链文本都在），
    负向要有明说的那半句（`delivered=false` 且可见文本里逐字「没发出去」）。两条都不成立
    ⇒ `undecidable`（审计实测的旧形态：`ok=true` + 空链 + 空 note 正落这一档）。
    """
    if not isinstance(payload, Mapping):
        return "undecidable"
    flag = payload.get("delivered")
    status = str(payload.get("status") or "")
    visible = f"{payload.get('note') or ''} {payload.get('error') or ''}"
    if flag is True and status == "delivered":
        return "sent" if (payload.get("chain_text") and payload.get("delivered_to")) \
            else "undecidable"
    if flag is False:
        return "not_sent" if "没发出去" in visible else "undecidable"
    return "undecidable"


#: 审计实测的改前返回（`temp/audit-mad/` 的 `behavior.json`：M conductor.guide 那一条）。
_LEGACY_PAYLOAD: dict[str, Any] = {
    "checked": False, "ok": True, "status": "unknown", "to": "D1", "chain": [],
    "chain_text": "", "names": [], "roles": [], "to_role": "", "delivered_to": [],
    "hops": [], "item_id": "", "relay_id": "", "refused": "no_identity",
    "error": "这一趟没有台账号（`calling_as` 没挂上）⇒ 不知道是谁在发，"
             "也就拼不出从它到目标的那条链（没查成，不是「链不存在」）",
    "skipped": [], "text": "先补验收表 P12 再交", "note": "",
}


# ============================================================ a)
def test_a_a_guide_without_a_sender_lets_the_model_read_not_sent(tmp_path) -> None:
    """a：无发送方 ⇒ 模型只看返回值就能判"没发出去"。"""
    res = _guide_without_sender(_env(tmp_path))
    data = dict(res.data or {})
    # 做法 (b)：调用本身跑完了（ok=true），但正文一步没动（delivered=false）。
    assert res.ok is True, res.to_dict()
    assert data.get("ok") is True, data
    assert data.get("delivered") is False, data
    assert data.get("status") in ("unknown", "refused"), data
    assert data.get("chain_text") == "" and data.get("delivered_to") == [], data
    assert "没发出去" in str(data.get("note") or ""), data
    assert _delivery_reading(data) == "not_sent", data

    # 模型看到的那一格（`agent_loop._do_tool` 的形状，`agent_loop.py:14250`）：
    # `ok` 与 `delivered` 是两件事，可见文本里逐字写着"没发出去"。
    model = {"tool": "conductor.guide", "ok": res.ok, "data": res.data,
             "error": res.error or "", "meta": dict(res.meta or {})}
    assert model["ok"] is True and model["data"]["delivered"] is False, model
    assert "没发出去" in model["data"]["note"], model


# ============================================================ b)
def test_b_the_old_ok_true_empty_chain_reads_as_undecidable(tmp_path) -> None:
    """b（反真空）：把这条改回"ok=true 且无任何可判读数" ⇒ a 的判读函数判不可判。"""
    # ① 审计实测的旧返回原样：ok=true、空链、空 note、没有任何"发没发"的可判读数。
    assert _delivery_reading(_LEGACY_PAYLOAD) == "undecidable", _LEGACY_PAYLOAD
    # ② 真返回值上把可判读数摘掉（只摘这两样，其余一个字节不动）⇒ 也判不可判。
    data = dict(_guide_without_sender(_env(tmp_path)).data or {})
    data.pop("delivered", None)
    data["note"] = ""
    assert _delivery_reading(data) == "undecidable", data
    # ③ 只留 delivered、没有那句可见文本 ⇒ 仍判不可判（两句都是承重的）。
    data = dict(_guide_without_sender(_env(tmp_path)).data or {})
    data["note"] = ""
    data["error"] = ""
    assert _delivery_reading(data) == "undecidable", data


# ============================================================ c)
def test_c_a_guide_with_a_sender_still_delivers_and_keeps_the_chain(tmp_path) -> None:
    """c：有发送方 ⇒ 照旧 ok、delivered=true、chain_text 非空（不许误伤）。"""
    env = _env(tmp_path)
    got = SEC.for_role("M", root=env["ws"], store=env["st"]).roster_add(
        owner=env["top"], role="D", task_id=env["d"], brief="D 那一件")
    assert got["problem"] == "", got
    got = SEC.for_role("D", root=env["ws"], store=env["st"]).roster_add(
        owner=env["d"], role="C", task_id=env["c"], brief="C 那一件")
    assert got["problem"] == "", got
    with calling_as(env["top"], "M", session_root=str(env["ws"]), sid=SID):
        res = env["reg"].call("conductor.guide", role="M",
                              to=f'{env["d"]}->{env["c"]}', text="走一遍")
    data = dict(res.data or {})
    assert res.ok is True, res.to_dict()
    assert data.get("delivered") is True, data
    assert data.get("status") == "delivered", data
    assert data.get("chain_text") == f'{env["top"]}->{env["d"]}->{env["c"]}', data
    assert data.get("delivered_to") == [env["c"]], data
    assert "没发出去" not in str(data.get("note") or ""), data
    assert _delivery_reading(data) == "sent", data


# ============================================================ d/e) 渲染面
_TEACH_NEEDLES: dict[str, tuple[str, ...]] = {
    # 「收件人是父、不是 M」「成功即本趟收工」「父可能是谁」三件事逐条钉。
    "C": ("conductor.escalate", "你的直接父", "收件人是这一趟的召唤者", "不是 M",
          "stop_reason=escalated", "问一句再回来",
          "C 的父可能是 B / D / F / G / L"),
    "L": ("conductor.escalate", "你的直接父", "收件人是这一趟的召唤者", "不是 M",
          "stop_reason=escalated", "问一句再回来", "L 的父正常是 B"),
}


def _teach_problems(text: str, role: str) -> list[str]:
    """渲染面里 escalate 的说明与实现一致吗（空清单 = 一致）。"""
    flat = _flat(text)
    problems = [f"读不到「{needle}」" for needle in _TEACH_NEEDLES[role]
                if _flat(needle) not in flat]
    if _flat("向 M 请求") in flat:
        problems.append("还在教「向 M 请求」—— escalate 的收件人是运行期解析出的父，不是 M")
    # `trace.children` 的工具行（`tools/trace_tools.py` 的 scenario）也在渲染面里：
    # 它同样必须说"交给父"，不能把上行说成"交给主控"。
    if _flat("要更深就把请求交给主控") in flat:
        problems.append("`trace.children` 的工具行还在教「要更深就把请求交给主控」")
    return problems


@pytest.fixture(scope="module")
def registry() -> ToolRegistry:
    return build_registry().registry


@pytest.fixture(autouse=True)
def _lean_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """R9：进 ⇒ 钉住 L 存在的那一档；断 ⇒ 断言真的生效；出 ⇒ monkeypatch 还原。

    2026-12-10（全量 `b2-20261210-223029` 的顺序红）：只 `setenv` 不够 ——
    提示词层那几个读数是 `lru_cache` 的，前一条用例若把缓存留在关档（`_lean_switch`
    里是 `(False, "env")`），这一条渲染出来的仍是关档那一份，共用的 `children`
    条目会被 `shared_policy.NO_LEAN_REPLACEMENTS` 换成不提 L 的写法，于是 c/d 两条
    判据读到的是"没教 escalate"的假红（单跑本文件 7 passed，同一进程里跟在
    `test_b_four_duties_one_authority.py` 之后 2 failed）。所以"断"这一步必须
    连缓存一起断：清掉读数缓存之后 `_lean_switch()` 才是按钉住的那一档现算的。
    """
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")
    assert os.environ.get("AGENTFLOW_LEAN_ENABLED") == "1", "R9：环境没钉住"
    AP.reset_toolchain_readings()
    assert AP._lean_switch()[0] is True, "R9：读数缓存没跟上钉住的那一档（还是关档）"
    assert LS.lean_on() is True, "L 必须在场（这一条判据要渲染 L 的提示词）"


def _prompt(role: str, registry: ToolRegistry) -> str:
    """真的渲染一遍这个角色的提示词（纯函数，零模型调用）。"""
    return AP.system_prompt(role, registry=registry, task="把这条链路走一遍",
                            workspace_root="D:/x",
                            toolchain_facts="- （判据夹具）",
                            toolchain_formal="- （判据夹具）")


@pytest.mark.parametrize("role", ("C", "L"))
def test_d_e_the_rendered_prompt_teaches_escalate_like_the_implementation(
        role: str, registry: ToolRegistry) -> None:
    """d/e：C 与 L 的渲染面里，escalate 的说明与实现一致。"""
    problems = _teach_problems(_prompt(role, registry), role)
    assert problems == [], f"{role} 的渲染面：\n  - " + "\n  - ".join(problems)
    # 同一句也在声明层（渲染面来自 `ROLE_BRIEFS[role].policy` 的共用段）——
    # 只核渲染面的话，"从别段碰巧读到"分不出来。
    policy = "\n".join(str(item) for item in AP.ROLE_BRIEFS[role].policy)
    problems = _teach_problems(policy, role)
    assert problems == [], f"specs/{role.lower()}.py 的 policy：\n  - " + "\n  - ".join(problems)


#: 审计实测的改前那一句（§C-1 / §L-1 逐字；只用于反真空，不进产品面）。
_OLD_TEACH = (
    "**你能监控自己的直接下级，但只看得见一层**：`trace.children`（不传参数就是看你这一趟名下）"
    "逐个给子任务的状态、被拒次数与类目（`subtask_refusals`）、最近几步（`recent_steps`）、"
    "产出是否真落盘（`products`）、最近一次交接（`last_handoff`）；传 `depth` 大于 1 也只给一层。"
    "要看更深（例如你想看「下级的下级的下级」）就用 `conductor.escalate` 向 M 请求 —— "
    "M 的指导**沿绝对编号链逐级由秘书转发**，**内容只有链尾（你）看得到**，"
    "中间各跳只转发、不读内容；你看到的是指导，不是原始全树数据。"
)


@pytest.mark.parametrize("role", ("C", "L"))
def test_f_reverting_that_sentence_to_ask_M_turns_d_e_red(
        role: str, registry: ToolRegistry, monkeypatch: pytest.MonkeyPatch) -> None:
    """f（反真空）：把共用段改回"向 M 请求" ⇒ d/e 必红。"""
    real = SP.text_of

    def bad(prefix: str) -> str:
        return _OLD_TEACH if "直接下级" in str(prefix) else real(prefix)

    monkeypatch.setattr(SP, "text_of", bad)
    text = _prompt(role, registry)
    assert _flat("向 M 请求") in _flat(text), (
        "反真空没有对象：打桩之后渲染面里读不到旧那一句 ⇒ f 证明不了它在读共用段")
    problems = _teach_problems(text, role)
    assert problems, (
        f"把共用段改回「向 M 请求」之后 {role} 的 d/e 还是绿的 ⇒ 它没在读那一段")
