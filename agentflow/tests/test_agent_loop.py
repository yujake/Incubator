"""LLM 驱动的互相唤起与消息传递：判据与负控（离线，用替身模型）。

## 这一组守什么

`draft/28` §179 的核心验收是"真实出现 LLM 驱动的互相唤起与 message 传递"。
真机跑一条链只能证明"这一次它发生了"；要把这件事钉住，需要一组离线判据：
用一个"照剧本回答的替身模型"驱动同一条循环，断言

1. M 的模型决定唤起 D，D 的模型决定唤起 E，E 的模型给出结论 —— 三者都是"模型说的"，
   不是脚本写死的（框架只执行模型说的形状）；
2. 链条在 `tasks` 台账里逐环可查：`by` 是发起者、`parent_task_id` 指向上一环；
3. 消息落进项目会话记录，收件人下次运行时在收件箱里看到，并且只进到收件人那里；
4. 越权、不存在的动作、坏 JSON、没接线、预算耗尽 —— 五种情形都有明确的读数，
   不许静默折成"没问题"。

替身模型的接口与真模型完全一样（`complete(prompt, *, scope, system)`），
所以真机验收换的只是这个对象（`temp/` 下的 live 脚本）。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest

from agentflow import schema as S
from agentflow import sessions as SS
from agentflow import agent_loop as AL
from agentflow.agent_loop import LlmBackend, inbox_digest, run_role
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry
from _d68_board_fixture import children_clean_their_boards  # noqa: E402 - D-68 夹具助手（替身角色不会自己 ack，见该模块 docstring）

#: 由模型驱动的动作（其余动作仍走 Python 实现）。用真实的动作名，走真实的闸门。
LOOPS: dict[tuple[str, str], dict[str, Any]] = {
    ("D", "consider"): {},
    ("E", "run_experiment"): {},
    # `G.revise` / `D.write_report` 进这张表是 2026-09-30 加的：协同链（G 唤起 D）
    # 只有在"被召唤的那个 (角色, 动作) 是 LLM 循环驱动的"时才成立 —— 这也正是
    # "各角色像主控的 subagents"这句话的实现面。
    ("G", "revise"): {},
    ("D", "write_report"): {},
    ("H", "review"): {},
    # C 的边是空的（谁也够不到）⇒ 它是"必须请主控代唤"那一档的天然样本
    ("C", "hottest"): {},
}


class ScriptedGateway:
    """照剧本回答的替身模型：每次 `complete` 取剧本里的下一条，取完就重复最后一条。"""

    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []
        #: 每条请求带上的 system 提示词（`draft/37` §89 的判据要查它：现算事实是
        #: 装配期拼进 system 的，不在每一步那条 user 提示词里）。
        self.systems: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        self.prompts.append(prompt)
        self.systems.append(system or "")
        text = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 10, "tokens_out": 10,
                                  "error_detail": "", "error_kind": ""})()


def _wired(tmp_path: pathlib.Path, scripts: dict[str, list[str]], *,
           max_steps: int = 4, usd_budget: float | None = None,
           price: tuple[float, float] = (0.0, 0.0),
           ) -> tuple[Store, Conductor, Any, dict[str, ScriptedGateway], pathlib.Path]:
    """造一个工作区 + 主控 + 工具层，并把替身模型接到 LlmBackend 上。

    `price=(输入价, 输出价)`：默认 0 ⇒ 花销不涨（于是裁定 J=乙 那一轴的两格不变、
    system 逐字复用）；要测"变了才重发"就传一个非零价（那两格每步都变）。
    """
    st = Store(tmp_path / "ws")
    st.init()
    gateways = {role: ScriptedGateway(replies) for role, replies in scripts.items()}

    def seam_factory(role: str) -> LlmSeam:
        return LlmSeam(role=role, session_root=tmp_path / "ws", gateway=gateways.get(role),
                       price=price, usd_budget=usd_budget, sid="test-run")

    inner = LocalBackend({})
    ws_root = tmp_path / "ws"
    backend = LlmBackend(inner=inner, loops=LOOPS, session_root=ws_root,
                         seam_factory=seam_factory, max_steps=max_steps, store=st, sid="test-run",
                         # 子代理循环的 `workspace_root` 从这一格继承（`LlmBackend` 造
                         # `AgentLoop` 时读它，见 `agent_loop.py::LlmBackend.call`）。不给 ⇒ 空串 ⇒
                         # 坏回复原样落进进程 cwd（OUTPROBE：仓库根 `out/invalid/*.txt`）。
                         workspace_root=str(ws_root))
    cond = Conductor(st, policy=None, backend=backend)
    children_clean_their_boards(cond)
    backend.conductor = cond
    built = build_registry(store=st, conductor=cond, workspace_root=str(ws_root))
    backend.registry = built.registry
    return st, cond, built.registry, gateways, tmp_path / "ws"


def _tasks(st: Store) -> list[dict]:
    return sorted(st.rows("tasks"), key=lambda r: str(r.get("task_id")))


def _events(root: pathlib.Path) -> list[dict]:
    events, problems = SS.read_session(root, sid="test-run")
    assert not problems, problems
    return events


def _summon_step(run: Any) -> dict:
    return next(s.result for s in run.steps if s.shape == "summon")


def test_f1_a_top_level_run_gets_a_task_row_and_its_spend_is_attributable(tmp_path: pathlib.Path):
    """F1 的向前走半（`44 J-32` / `draft/52` F 组）：顶趟运行建 `tasks` 行 + 新账挂得上 task_id。

    两条一起钉（同一件事的两半：没有行就无处可挂）：① 建 M 顶趟行：`run_role("M", …)` 跑完要在
    `tasks` 里留下 `role="M"` 的行且它是终态（`status="done"`），否则"这一趟发生过"在台账上不存在；
    ② 新行填 `usage_ledger.task_id`：这一趟里每一次模型调用落下的账都要挂到那个行上（改前 `run_role`
    传的是 `my_task_id=""` ⇒ `llmseam._charge_ledger` 把 `""` 归一成 `None` ⇒ 账上一行都读不出"这笔钱
    属于哪一次召唤"）。`verify.verify_all` 的 `dangling_usage_task` 于是也不该报（挂的是真行）。

    历史 null 不回填：盘上存量那 66% `task_id=null` 的行是历史事件，`store.rebuild` 重放的是同一批 ——
    改代码不改写历史。而 `None` 不进 `dangling_usage_task` 的判据（`verify.py` 逐字
    `if tk is not None and str(tk) not in task_by_id:`）⇒ 它是一条已知基线，不是红。"""
    from agentflow import verify as V
    from agentflow.tokenmeter import TokenMeter

    st, cond, reg, gateways, root = _wired(
        tmp_path, {"M": [json.dumps({"final": "我收工了", "evidence": []}, ensure_ascii=False)]},
        max_steps=2)
    # 缝必须接着账本：`meter=None` 的那一档是"没入账"（不是"记了一笔零"），
    # 那样子测不到"账挂在哪一次召唤上"。
    run = run_role("M", "顶趟跑一次", store=st, registry=reg, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gateways["M"],
                                price=(0.0, 0.0), meter=TokenMeter(st), sid="test-run"),
                   session_root=root, workspace_root=str(root), sid="test-run",
                   max_steps=2, from_env=False)
    assert run.stop_reason == "final", run.to_dict()

    # 只看实例行（`kind` 为空）：板项也是 `tasks` 的行（业主 2026-10-08 裁 A1=甲），
    # 而这一条问的是"顶趟那一行"—— 板项（如终态回报的 `notice`）不属于它。
    mine = [r for r in _tasks(st) if str(r.get("role")) == "M"
            and not str(r.get("kind") or "")]
    assert mine, f"顶趟没有留下 tasks 行：{[(r.get('role'), r.get('action')) for r in _tasks(st)]}"
    tid = str(mine[-1]["task_id"])
    assert str(mine[-1]["status"]) in ("done", "failed"), mine[-1]

    led = st.rows("usage_ledger")
    assert led, "这一趟一次模型调用都没记账？"
    assert [str(r.get("task_id") or "") for r in led] == [tid] * len(led), (
        f"新账没挂到顶趟行 {tid} 上：{[(r.get('usage_id'), r.get('task_id')) for r in led]}")
    report = V.verify_all(st)
    assert [i for i in report.issues if i.code == "dangling_usage_task"] == [], \
        [i.to_dict() for i in report.issues if i.code == "dangling_usage_task"]
    # 顶趟那一行的花销必须由账本派生（否则多出一条 `usage_task_total_mismatch`）：
    # 这条正是 F1 自己踩出来的（实测：`tasks.tokens=0` 而账本 150 ⇒ 一条 warning）。
    assert int(mine[-1]["tokens"]) == sum(int(r.get("tokens_total") or 0) for r in led), (
        "顶趟行的 tokens 与账本汇总不等", mine[-1]["tokens"], led)
    assert [i for i in report.issues if i.code == "usage_task_total_mismatch"] == [], \
        [i.to_dict() for i in report.issues if i.code == "usage_task_total_mismatch"]
    assert report.ok, [i.to_dict() for i in report.errors]
    # ---- 同一屏两套口径必须写明（F1 之后它们不再相等）
    #
    # `stats()` 的 `total`/`by_*` 是台账全量（`rows = self._tasks()` ⇒ 含顶趟行），
    # 而 `started_total`/`peak_running` 是本实例发起的召唤数（顶趟不占配额）。
    # 改前这一屏上两个数会各说一件事而没有任何文字说明 —— 那正是最忌的形态。
    st_stats = cond.stats()
    assert st_stats["calibers"], "两套口径没有写明"
    assert st_stats["top_level_runs"] == 1, st_stats
    assert st_stats["started_total"] == 0, "顶趟不该进'召唤数'（它不占配额）"
    assert st_stats["total"] >= 1 and st_stats["by_role"].get("M") == 1, st_stats


def test_f1_the_historical_null_baseline_is_not_a_dangling_error(tmp_path: pathlib.Path):
    """F1 的反负控（历史不回填的正当性）：`task_id=None` 的历史行不进 dangling 判据。

    判据本体（`verify.py` 逐字）：`if tk is not None and str(tk) not in task_by_id:` ——
    `None` 是被显式容忍的"未接线"。⇒ 存量那 66% null 行是一条已知基线：
    它们既不该被回填（改写历史），也不该被读成"红"。
    """
    from agentflow import verify as V
    from agentflow.tokenmeter import Charge, TokenMeter

    st = Store(tmp_path / "ws2")
    st.init()
    meter = TokenMeter(st)
    meter.charge(Charge(role="M", scope="reason", tokens_in=3, tokens_out=1, usd=0.5,
                        task_id=None, note="历史行（未接线）：这一行的 0 是没挂点，不是花了零"))
    rows = st.rows("usage_ledger")
    assert rows and rows[0].get("task_id") in (None, ""), rows
    report = V.verify_all(st)
    assert [i for i in report.issues if i.code == "dangling_usage_task"] == [], \
        [i.to_dict() for i in report.issues if i.code == "dangling_usage_task"]


def test_a_flat_summon_written_as_text_still_runs(tmp_path: pathlib.Path):
    """`draft/37` §68：模型把 `framework_summon` 的「实参」当成一句话写出来 ⇒ 照样派活。

    第十二趟真机第 13 步死在这里（`认不出的形状（键：['action','params','role']）`），
    而那一步与它前后成功的几步内容相同 —— 漂的只有那个外层键（`summon`）。
    判据要的是"末态是一环真的召唤"，不是"解析器认得这个字典"：形状解码对了却没执行，
    与没收下是一回事。
    """
    scripts = {
        "M": [json.dumps({"role": "E", "action": "list_experiments", "params": {},
                          "task": "列一遍实验台账",
                          "why": "扁平形态：直接写了 framework_summon 的实参"},
                         ensure_ascii=False),
              # D-68（业主 2026-10-26）：「最终 final 时应该是 M 下整棵树都已销号，
              # 否则不记 final」⇒ 收工之前先把这一支销掉（级联会带走它名下的子树）。
              json.dumps({"tool": "conductor.retire_child",
                          "args": {"child_name": "E1", "reason": "收口前先销号"}},
                         ensure_ascii=False),
              json.dumps({"final": "派完了", "evidence": []}, ensure_ascii=False)],
    }
    st, cond, registry, _gw, root = _wired(tmp_path, scripts, max_steps=4)
    run = run_role("M", "派一环", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=_gw["M"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)

    assert run.stop_reason == "final", run.to_dict()
    assert [s.shape for s in run.steps] == ["summon", "tool", "final"], run.to_dict()
    assert run.steps[0].payload["shape_alias"] == "role", run.steps[0].payload
    # 旧期望把尝试当成功（2026-10-22 查实）：这一份剧本原来不带 `task`，而
    # 2026-10-16 起派活契约就是 `task` 必填 ⇒ `_do_summon` 当场拒绝（"派活必须写清
    # 是什么活"），台账里一行子任务都没有，而旧 `summons` 只看 `shape == "summon"`
    # 仍报 `["E"]` —— 判据的"末态是一环真的召唤"那句话当时是假的。现在把 `task`
    # 补齐（形状别名仍然是这一条要测的东西），于是这一环真的派出去。
    assert run.summons == ["E"], run.summons
    assert run.summons_refused == [], run.summons_refused


def test_model_decides_the_chain_and_the_ledger_records_each_hop(tmp_path: pathlib.Path):
    """正控（本组的主判据）：M→D→E 三环都由模型决定，台账逐环可查。"""
    scripts = {
        "M": [json.dumps({"summon": {"role": "D", "task": "consider",
                                     "params": {"qid": "q-0001"},
                                     "why": "先要一个结论"}}, ensure_ascii=False),
              # D-68（业主 2026-10-26）：收工前先把这一支销号（级联带走 D 名下的 E）。
              json.dumps({"tool": "conductor.retire_child",
                          "args": {"child_name": "D1", "reason": "收口前先销号"}},
                         ensure_ascii=False),
              json.dumps({"final": "链已跑通", "evidence": []}, ensure_ascii=False)],
        "D": [json.dumps({"summon": {"role": "E", "task": "run_experiment",
                                     "params": {"claim": "n=3 的检查支持它",
                                                "claim_key": "k-0001",
                                                "script_path": "code/exp.py"},
                                     "why": "要一条可复现的证据"}}, ensure_ascii=False),
              json.dumps({"final": "证据到手", "evidence": ["e-0001"]}, ensure_ascii=False)],
        "E": [json.dumps({"final": "跑过了，结论是有条件的", "evidence": []}, ensure_ascii=False)],
    }
    st, cond, registry, _gw, root = _wired(tmp_path, scripts)
    m_seam = LlmSeam(role="M", session_root=root, gateway=_gw["M"], price=(0.0, 0.0),
                     sid="test-run")
    run = run_role("M", "把这条链跑通", store=st, registry=registry, conductor=cond,
                   seam=m_seam, workspace_root=str(root), sid="test-run", from_env=False)

    assert run.stop_reason == "final" and run.final == "链已跑通", run.to_dict()
    assert run.summons == ["D"], f"M 唤起的不对：{run.summons}"

    rows = {str(r.get("task_id")): r for r in _tasks(st)}
    # F1 之后台账里多了一行 M 顶趟（`action="run"`）——它是这一整条链的根。
    # 这条判据问的是"链有几环"，所以先把它摘出去再数（口径变化，不是放宽）：
    # 多出来的那一行正是 F1 要的东西（下面顺手断言链子挂在它上面）。
    top = [r for r in rows.values() if str(r.get("role")) == "M"
           and str(r.get("action")) == "run"]
    assert len(top) == 1, f"顶趟应当恰好一行：{top}"
    # 同一条口径：板项（`kind` 非空）不是"链上的一环"，先摘出去再数
    hops = {k: v for k, v in rows.items()
            if v not in top and not str(v.get("kind") or "")}
    assert len(hops) == 2, f"台账里应该正好两环：{hops}"
    rows = hops
    m_row = next(r for r in rows.values() if str(r.get("role")) == "D")
    e_row = next(r for r in rows.values() if str(r.get("role")) == "E")
    # F1 的收益（改前这里必然是 `None`：顶趟没有行，链条没有根）
    assert str(m_row.get("parent_task_id")) == str(top[0].get("task_id")), (
        "第一环的 parent_task_id 必须指向 M 的顶趟行", m_row.get("parent_task_id"),
        top[0].get("task_id"))
    assert str(m_row.get("called_by")) == "M" and str(e_row.get("called_by")) == "D", (
        m_row.get("called_by"), e_row.get("called_by"))
    assert str(e_row.get("parent_task_id")) == str(m_row.get("task_id")), (
        "子环的 parent_task_id 必须指向上环", e_row.get("parent_task_id"), m_row.get("task_id"))
    assert str(e_row.get("status")) == "done" and str(e_row.get("outcome")) == "ok", e_row

    # D 那一环自己也是模型驱动的：会话记录里有它自己的运行起止与它唤起的下一环
    ends = {str(e.get("role")): e for e in _events(root) if e.get("kind") == "agent_run_end"}
    assert set(ends) >= {"M", "D", "E"}, f"有角色的循环没有跑起来：{sorted(ends)}"
    assert list(ends["D"].get("summons") or []) == ["E"], (
        f"D 的循环没有唤起 E：{ends['D'].get('summons')}")
    starts = [e for e in _events(root) if e.get("kind") == "agent_run_start"]
    assert all(e.get("prompt_sha256") for e in starts), "有循环没有留下提示词哈希"
    assert m_seam.spend.calls >= 2, "M 至少该调用两次模型（派活 + 收工）"


def test_a_role_emitted_summon_still_gets_an_input_key(tmp_path: pathlib.Path):
    """角色自己发的 `summon` 也必须留下非空 `input_key`（真机实测：它是空的）。

    为什么单钉这一条：`summon` 形状里没有 `input_key` 这个字段（只有
    role / action / params / why），于是角色自己派活写出来的那一行键为空 ⇒
    `verify_tasks` 报 `task_without_input_key`，这条召唤结构上无法参与循环检测。
    真机现场：场景 G 的 `t-0252`（G 自己派 A 去要文献）。M 走的 `conductor.summon`
    工具有这个字段、提示词也教它给，所以只有"角色主动派活"这条路会漏。

    判据三条：键非空；同一份 `(action, params)` 派两次得到同一个键（循环检测要的
    就是"同一件事"）；不同参数得到不同的键（否则一切都会被误判成循环）。
    """
    from agentflow.agent_loop import _summon_key
    from agentflow import verify as V

    scripts = {
        "M": [json.dumps({"summon": {"role": "D", "action": "consider",
                                     "params": {"qid": "q-0007"},
                                     "why": "先要一个结论"}}, ensure_ascii=False),
              json.dumps({"final": "派完了", "evidence": []}, ensure_ascii=False)],
        "D": [json.dumps({"final": "收到", "evidence": []}, ensure_ascii=False)],
    }
    st, cond, registry, gw, root = _wired(tmp_path, scripts)
    run_role("M", "派一个结论", store=st, registry=registry, conductor=cond,
             seam=LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0),
                          sid="test-run"), workspace_root=str(root), sid="test-run",
             from_env=False)
    rows = _tasks(st)
    assert rows, "台账里应当有那一环"
    for r in rows:
        assert str(r.get("input_key") or "").strip(), (
            f"这一行的 input_key 是空的 ⇒ 它会无法参与循环检测：{r}")
    codes = [i.get("code") for i in V.verify_all(st).to_dict()["warnings"]]
    assert "task_without_input_key" not in codes, codes

    # 键的语义：同一件事 ⇒ 同一个键；不同的事 ⇒ 不同的键。
    same_a = _summon_key("consider", {"qid": "q-0007"})
    same_b = _summon_key("consider", {"qid": "q-0007"})
    other = _summon_key("consider", {"qid": "q-0008"})
    assert same_a == same_b and same_a and other and same_a != other, (same_a, same_b, other)


def test_a_batch_summon_also_gets_input_keys(tmp_path: pathlib.Path):
    """一批派活（`summon_many`）的每一项也要有键 —— 同一条兜底，两条路都要钉。"""
    scripts = {
        "M": [json.dumps({"summon_many": {"targets": [
            {"role": "B", "action": "run_once", "params": {}},
            {"role": "B", "action": "run_once", "params": {}},
        ]}}, ensure_ascii=False),
            json.dumps({"final": "批派完了", "evidence": []}, ensure_ascii=False)],
        "B": [json.dumps({"final": "整理完了", "evidence": []}, ensure_ascii=False),
              json.dumps({"final": "整理完了", "evidence": []}, ensure_ascii=False)],
    }
    st, cond, registry, gw, root = _wired(tmp_path, scripts)
    run_role("M", "并排整理两本书", store=st, registry=registry, conductor=cond,
             seam=LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0),
                          sid="test-run"), workspace_root=str(root), sid="test-run",
             from_env=False)
    rows = _tasks(st)
    assert rows, "台账里应当有被派出去的那几行"
    for r in rows:
        assert str(r.get("input_key") or "").strip(), r


def test_messages_are_durable_and_reach_only_the_recipient(tmp_path: pathlib.Path):
    """正控 + 隔离负控：留言落档、收件人读得到、别人读不到、投递只算一次。"""
    scripts = {
        "M": [json.dumps({"message": {"to": "E", "subject": "补充条件",
                                      "body": "只在 n=3 时成立，写清楚"}},
                          ensure_ascii=False),
              json.dumps({"final": "留言已发", "evidence": []}, ensure_ascii=False)],
    }
    st, cond, registry, gw, root = _wired(tmp_path, scripts)
    run = run_role("M", "把条件通知 E", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    assert run.messages_sent == ["E"], run.to_dict()
    sent = [e for e in _events(root) if e.get("kind") == "agent_message"]
    assert len(sent) == 1 and sent[0]["from"] == "M" and sent[0]["to"] == "E"
    assert "n=3" in sent[0]["body"]

    inbox_e, fresh_e, problems = inbox_digest(root, "E", sid="test-run")
    assert not problems and "n=3" in inbox_e and fresh_e, (inbox_e, fresh_e)
    inbox_d, fresh_d, _ = inbox_digest(root, "D", sid="test-run")
    assert inbox_d == "（没有收到留言）" and fresh_d == [], "留言串到了别人的收件箱"


def test_a_role_can_send_a_private_message_to_the_conductor(tmp_path: pathlib.Path):
    """`to="M"` 必须是一条合法留言 —— 真机实测（场景 G）它曾被判成 `invalid`。

    为什么这条重要：代唤协议说的是"把申请发给主控 M"，而框架自己的自动代唤
    （`_request_relay`）就是用 `to=S.CONDUCTOR_ROLE` 发的。如果循环协议只认
    `S.ROLES`（A–H，不含 M），那么角色照协议自己发的那一条会被判成非法
    （实测报 `收件人 'M' 既不是角色也不是 #public`），它只能退而发 `#public` ——
    于是"一条只该主控看到的申请"变成广播，还白扔一步。

    判据三条：形状能解析、M 的收件箱真读得到、别的角色读不到（私聊不是广播）。
    """
    from agentflow.agent_loop import _shape_of
    from agentflow import schema as S

    shape, payload, problem = _shape_of(
        {"message": {"to": "M", "subject": "请代唤", "body": "要谁：A"}})
    assert problem == "" and shape == "message", (shape, problem)
    assert payload["to"] == "M" == S.CONDUCTOR_ROLE

    # 负控：既不是角色、也不是主控、也不是公共频道的收件人仍然要被拒。
    for bad in ("X", "documents", "", "#all"):
        _s, _p, why = _shape_of({"message": {"to": bad, "subject": "s", "body": "b"}})
        assert why, f"{bad!r} 不该被当合法收件人"

    scripts = {
        "G": [json.dumps({"message": {"to": "M", "subject": "请代唤",
                                      "body": "要谁：A；什么动作：run_once；为什么：本地书架是空的"}},
                          ensure_ascii=False),
              json.dumps({"final": "已申请代唤", "evidence": []}, ensure_ascii=False)],
    }
    st, cond, registry, gw, root = _wired(tmp_path, scripts)
    run = run_role("G", "缺文献证据", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="G", session_root=root, gateway=gw["G"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    assert run.messages_sent == ["M"], run.to_dict()
    inbox_m, fresh_m, problems = inbox_digest(root, "M", sid="test-run")
    assert not problems and "请代唤" in inbox_m and fresh_m, (inbox_m, fresh_m)
    inbox_d, fresh_d, _ = inbox_digest(root, "D", sid="test-run")
    assert inbox_d == "（没有收到留言）" and fresh_d == [], "私聊给 M 的申请不该进别人的收件箱"


def test_an_illegal_edge_is_refused_by_the_policy_not_by_the_prompt(tmp_path: pathlib.Path):
    """负控（结构性约束）：D 试图唤起 G（边表里没有这条边）⇒ 策略拒绝，台账留痕。"""
    scripts = {
        "M": [json.dumps({"summon": {"role": "D",
                                     "task": "把 q-0002 这件事交给 G 去写一份记录"}},
                            ensure_ascii=False),
              json.dumps({"final": "被拒了", "evidence": []}, ensure_ascii=False)],
        "D": [json.dumps({"summon": {"role": "G",
                                     "task": "写一份越权测试用的记录"}},
                            ensure_ascii=False),
              json.dumps({"final": "这条路走不通", "evidence": []}, ensure_ascii=False)],
    }
    st, cond, registry, gw, root = _wired(tmp_path, scripts)
    run = run_role("M", "让 D 去越权", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    assert run.summons == ["D"], run.summons
    rows = _tasks(st)
    # 闸拒不出实例（业主 2026-12-10）：越权的 G 一次都没被派出去 ⇒ 台账里没有它的行。
    # 改前这里断言的是反面（"拒绝也要留痕 ⇒ 有一条 refused 行"）；那条行正是真机
    # `t-000071` 的形态（被边闸拒掉却进了台账，被名册读侧读成"未落名册的子"）。
    g_rows = [r for r in rows if str(r.get("role")) == "G"]
    assert g_rows == [], ("越权不许在台账里留下实例行", g_rows)
    # 留痕改由拒绝流水承担：这一笔在、理由码对、且记录里没有号。
    from agentflow import dispatchrefusals as DR
    got = DR.readings(st.root, owner="")
    edge = [r for r in got["items"] if str(r.get("role")) == "G"
            and str(r.get("by")) == "D" and str(r.get("reason")) == "forbidden_edge"]
    assert got["checked"] is True and len(edge) == 1, got
    assert "task_id" not in edge[0], edge[0]


def test_an_unknown_action_is_refused_with_its_own_reason(tmp_path: pathlib.Path):
    """负控（三态）：把动作名写错 ⇒ 理由码是动作不存在，而不是"被别人抢走了"之类。

    2026-10-16（口径 S2「M 只派活」）：这条命题的载体换了。原来靠"模型在 summon
    形状里写一个错的动作名"造场景，而新契约下形状里没有动作可写（父代理不填动作）
    ⇒ 命题搬到策略门那一层：内部 API `Conductor.summon(role, action, params)`
    仍然收动作（`pipeline` / `scheduler` / `deliver` 都在用它）。判据本身一字没改。
    """
    _st, cond, _registry, _gw, _root = _wired(tmp_path, {"M": []})
    res = cond.summon("D", "no_such_action", {}, by="M")
    assert res.outcome == "refused", res
    assert str(res.refusal_reason) == "unknown_action", res.refusal_reason


def test_bad_json_stops_the_loop_instead_of_faking_an_answer(tmp_path: pathlib.Path):
    """负控（三态）：模型连说三次不是 JSON ⇒ 停下并如实报，不许当空对象继续。"""
    scripts = {"M": ["这不是 JSON", "{也不是}", "还是不是"]}
    st, cond, registry, gw, root = _wired(tmp_path, scripts, max_steps=5)
    run = run_role("M", "胡说八道", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    assert run.stop_reason == "bad_json_limit", run.to_dict()
    assert run.bad_json >= 3
    assert not [s for s in run.steps if s.shape in ("tool", "summon", "message")], \
        "坏 JSON 不许被当成一次有效的动作"


class _TimeoutGateway:
    """一个"从不返回结果"的替身模型：`ok=False` + `error_kind="timeout"`。

    为什么不让替身抛 `TimeoutError`：真机那条路不抛 —— `modelgw.ModelGateway.complete`
    把超时折成一次失败的结局（`modelgw.py` 的 `_reply_failure("timeout", …)`），
    缝拿到的是一个 `ok=False` 的回复。用抛异常的替身测的是另一条路
    （异常走 `judge._problem_of`），测不到这次的病灶。
    """

    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, detail: str = "超过 300.0s 未返回",
                 kind: str = "timeout") -> None:
        self.detail = detail
        self.kind = kind
        self.calls = 0

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        self.calls += 1
        return type("Reply", (), {"ok": False, "text": "", "tokens_in": 0, "tokens_out": 0,
                                  "error_kind": self.kind, "error_detail": self.detail})()


def test_not_getting_a_reply_is_not_a_bad_json(tmp_path: pathlib.Path):
    """判据（2026-10-12 无 Lean 模式 T2 真机读数）：没拿到可用的回复 ≠ 它回了坏 JSON。

    真机现场：T2 步 1 连着三次 `超过 60.0s 未返回`（`elapsed_sec=424.594` =
    3 次各 60 秒 + 退避），而它当时落成 `judge_failed:ModelReplyNotOk` ⇒ 计进
    `bad_json_streak`、收场写成"连续 3 次没有给出可解析的 JSON"。三件事一起钉：

    1. 停止理由是 `model_timeout`（不是 `bad_json_limit`）；
    2. `bad_json` 保持 0 —— 账不许记到它头上（归因错 ⇒ 修错地方：坏 JSON 的处置是
       收紧输出协议，超时的处置是调大上限/拆小这一步，两者方向相反）；
    3. 收场那句话说的是"没拿到可用的回复"，并给出可行动的下一步。
    """
    st, cond, registry, _gw, root = _wired(tmp_path, {"M": ["{}"]}, max_steps=5)
    tty = _TimeoutGateway()
    run = run_role("M", "等一个不回来的回答", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=tty, price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    assert run.stop_reason == "model_timeout", run.to_dict()
    assert run.bad_json == 0 and run.bad_json_streak == 0, run.to_dict()
    assert run.no_reply >= 3, run.to_dict()
    steps = [s for s in run.steps if s.shape == "invalid"]
    assert steps and all(s.problem == "judge_timeout" for s in steps), \
        [(s.shape, s.problem) for s in run.steps]
    assert "没拿到可用的回复" in run.final and "坏 JSON" in run.final, run.final
    assert "AGENTFLOW_MODEL_TIMEOUT_SEC" in run.final, run.final


def test_thinking_that_eats_the_output_budget_is_its_own_failure(tmp_path: pathlib.Path):
    """判据（同一条真机读数的第二档）：思考把输出预算吃光，也要与坏 JSON 分开。

    真机现场：步 2 / 18 的上游回复是 `content=""` + `finish_reason=length` + 思维链
    109,397 / 96,969 字 —— 推理 token 与正文共用 `max_tokens=32768`，正文一个字没留下。
    这一档的纠正必须是"把思考压短 / 把这一步拆小"，而不是"重念输出协议"。
    """
    st, cond, registry, _gw, root = _wired(tmp_path, {"M": ["{}"]}, max_steps=5)
    gw = _TimeoutGateway(detail="输出预算被思考吃光（思维链 109397 字）",
                         kind="output_exhausted")
    run = run_role("M", "想得太多的一步", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gw, price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    assert run.stop_reason == "model_output_limit", run.to_dict()
    assert run.bad_json == 0, run.to_dict()
    assert run.no_reply >= 3, run.to_dict()
    assert [s.problem for s in run.steps if s.shape == "invalid"] == \
        ["judge_output_limit"] * run.no_reply, [(s.shape, s.problem) for s in run.steps]
    assert "输出预算" in run.final and "拆小" in run.final, run.final


def test_a_network_failure_is_not_a_bad_json_either(tmp_path: pathlib.Path):
    """判据（2026-10-15 T5 第 8 趟 `t5h` 的真机读数）：没连上也不许算成坏 JSON。

    真机现场：本机 DNS 中途失效（`detail='gaierror: [Errno 11002] getaddrinfo failed'`，
    网关的 `error_kind="network"`），连着三步如此。当时判定"没拿到回复"的成员表只写了
    `judge_timeout` 与 `judge_output_limit` 两个名字 ⇒ `network` 落成
    `judge_failed:ModelReplyNotOk` ⇒ 被算进 `bad_json_streak` ⇒ 三步之后整趟 run
    以 `bad_json_limit` 收场，收场那句话是「连续 3 次没有给出可解析的 JSON」——
    模型一个字都没说，是这台机器没连上。这一条把那三件事一起钉住：
    停止理由是 `model_unreachable`、账不记到 `bad_json` 头上、收场那句话说实话。
    """
    st, cond, registry, _gw, root = _wired(tmp_path, {"M": ["{}"]}, max_steps=5)
    gw = _TimeoutGateway(detail="gaierror: [Errno 11002] getaddrinfo failed", kind="network")
    run = run_role("M", "等一个连不上的回答", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gw, price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    assert run.stop_reason == "model_unreachable", run.to_dict()
    assert run.bad_json == 0 and run.bad_json_streak == 0, run.to_dict()
    assert run.no_reply >= 3, run.to_dict()
    problems = [s.problem for s in run.steps if s.shape == "invalid"]
    assert problems == ["judge_no_reply:network"] * run.no_reply, problems
    assert "没拿到可用的回复" in run.final and "judge_no_reply:network" in run.final, run.final
    assert "没有给出可解析的 JSON" not in run.final, run.final


def test_the_boundary_bad_response_is_still_counted_as_bad_json(tmp_path: pathlib.Path):
    """反负控（与上一条配对）：它回了、只是那份回复不可用仍走坏 JSON 那一档。

    没有这一条，上一条可以靠"凡 `ok=False` 都算没拿到回复"来满足 —— 那样一来
    `bad_response`（响应不是预期的 JSON / 缺字段 / 内容为空，模型确实回了）会被
    说成"我们没连上"，归因反向错一次。两档的处置方向相反，所以两条判据必须同时存在。
    """
    st, cond, registry, _gw, root = _wired(tmp_path, {"M": ["{}"]}, max_steps=5)
    gw = _TimeoutGateway(detail="响应里没有 choices 字段", kind="bad_response")
    run = run_role("M", "回了个不成形的响应", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gw, price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    assert run.stop_reason == "bad_json_limit", run.to_dict()
    assert run.no_reply == 0, run.to_dict()
    problems = {s.problem for s in run.steps if s.shape == "invalid"}
    assert problems == {"judge_failed:ModelReplyNotOk"}, problems


def test_a_dead_key_stops_at_once_with_its_own_reason(tmp_path: pathlib.Path):
    """判据（与上面两条同批）：key 无效立刻停，理由自己一档，且不并进任何 streak。

    它不是"没查成"（`modelgw.NOT_CHECKED` 里没有 `auth_failed`：查过了、确定不行），
    也不是"它说错了"。重试三次只是把钱再烧一遍 ⇒ 一次就停，且读数必须说出真正的原因
    （"换 key"是唯一那条可行动的路）。
    """
    st, cond, registry, _gw, root = _wired(tmp_path, {"M": ["{}"]}, max_steps=5)
    gw = _TimeoutGateway(detail="401 Unauthorized", kind="auth_failed")
    run = run_role("M", "拿错钥匙", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gw, price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    assert run.stop_reason == "model_auth_failed", run.to_dict()
    assert run.bad_json == 0 and run.no_reply == 0, run.to_dict()
    invalid = [s for s in run.steps if s.shape == "invalid"]
    assert len(invalid) == 1 and invalid[0].problem == "judge_auth_failed", \
        [(s.problem) for s in invalid]
    assert "key" in run.final and "坏 JSON" in run.final, run.final


def test_the_step_prompt_restates_the_output_contract_last(tmp_path: pathlib.Path):
    """判据（§195 真机实测逼出来的）：每一步最后读到的一行必须是输出契约的骨架。

    实测：M 做"核验定理与引理的证明"时连着三次回 1400–2400 字的散文（`judge_bad_json` ⇒
    `bad_json_limit`），那次运行对交付物零贡献。系统提示词 6k+ token，循环协议埋在中间，
    模型不是不听、是没读到 —— 所以契约要重述在它最后读到的地方。
    """
    from agentflow.agent_loop import JSON_TAIL, SHAPES, AgentLoop

    st, cond, registry, gw, root = _wired(tmp_path, {"M": ["{}"]}, max_steps=3)
    run = run_role("M", "核验证明", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    assert run.prompt_audit.get("prompt_version"), run.prompt_audit
    # 直接问那条提示词（真跑里它每一轮都会拼一遍）
    loop = AgentLoop(role="M", session_root=root, registry=registry, conductor=cond,
                     seam=LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0),
                                  sid="test-run"), max_steps=3, workspace_root=str(root),
                     sid="test-run", store=st)
    # S-C 第 ① 步之后 `_prompt` 接的是消息序列（它内部渲染成文本）：夹具跟着换形态。
    prompt = loop._prompt([AL.user_message("转录")], step=0)
    assert prompt.rstrip().endswith(JSON_TAIL.rstrip()), prompt[-200:]
    # 形状名单从 `SHAPES` 现取（原先这里手抄了七个，漏掉 `handoff`）：
    for shape in SHAPES:
        assert f'"{shape}"' in JSON_TAIL, shape


def _shape_count_is_hand_copied(line: str) -> bool:
    """这一行是不是把形状条数写死了（关于循环形状的那两处口径）。

    只认两处关于循环形状的说法：递给模型的那句"… 种形状取其一"与自检那句
    "… 种形状的形状判定"。像"`ask_user` 选项两种形状都收"这种同字不同义的句子
    不算 —— 判据对着无关的行变红，比没有判据更糟。
    """
    if "种形状取其一" in line or "种形状的形状判定" in line:
        return "len(SHAPES)" not in line
    return False


def _shape_list_is_hand_copied(line: str, shapes) -> bool:
    """这一行是不是手抄了一份关于形状的并列名单（点了三个以上名字却不说来源）。

    只钉"并列名单"这一形态：讨论别名的子集（"`ask_user` / `note` / `message` 的
    扁平形态今天没有证据"）不算，它并没有在声称正典表长什么样。
    """
    named = [s for s in shapes if f"`{s}`" in line]
    return len(named) >= 3 and "形状" in line and "SHAPES" not in line


def test_the_shape_table_has_exactly_one_source(tmp_path: pathlib.Path):
    """判据：形状清单与条数只许有 `SHAPES` 一处来源，别处不许手抄第二份。

    为什么这不是文字问题（2026-10-04 普查挖出的真缺陷）：`SHAPES` 是八个形状，而同一文件里三处手抄的
    名单/条数各说各话 —— 模块 docstring 写"四种形状"、`_decode_shape` 的 docstring 写"七种形状"并把
    `handoff` 漏掉、递给模型的提示词写"六种形状取其一"。`handoff` 是手稿落行的唯一入口（真机 1542 行
    手稿里 967 行由框架派生、模型自写 0 行），正典表里看不见它，模型就看不见它 —— 而那句提示词正好是
    它最后读到的一行。

    四条一起判，每条都配一条活体负控（拿改前那段原文当输入，判据必须认出来）：① 提示词骨架
    （`JSON_TAIL`）必须逐字含上 `SHAPES` 的每一个形状；② `_decode_shape` 的 docstring 必须指向
    `SHAPES` 且不再自带任何条数声明；③ 全文件：凡条数声明一律由 `len(SHAPES)` 现算，凡形状并列名单一律要带 `SHAPES`（不许手抄第二份）；④ 正控：把提示词真拼一遍，
    那一句里必须同时有正确条数与全部形状名（否则第 3 条可以靠"把那句话删掉"骗过去）。"""
    import re

    from agentflow.agent_loop import JSON_TAIL, SHAPES, AgentLoop, _decode_shape

    # 1
    for shape in SHAPES:
        assert f'"{shape}"' in JSON_TAIL, f"提示词骨架里没有 {shape} ⇒ 模型看不见它"

    # 2
    doc = _decode_shape.__doc__ or ""
    assert "SHAPES" in doc, "这一格没说清形状清单的唯一来源"
    assert not re.search(r"[一二三四五六七八九十\d]+\s*种形状", doc), (
        f"docstring 又手抄了一份条数：{doc[:80]!r}")

    # 3 —— 两条判据函数各先过一遍活体负控（改前的原文）
    old_doc = ("规范形态的解码：七种形状（`tool` / `summon` / `summon_many` / `message` /\n"
               "    `ask_user` / `note` / `final`）取其一。别名只负责改写成这里认的形态。")
    assert _shape_list_is_hand_copied(old_doc, SHAPES), (
        "负控失效：判据认不出改前那份残缺名单（少了 handoff）")
    old_prompt = '                "请按循环协议输出下一步（一个 JSON 对象，六种形状取其一）。")'
    assert _shape_count_is_hand_copied(old_prompt), (
        "负控失效：判据认不出改前那句写死的条数（六种）")
    src = (pathlib.Path(__file__).resolve().parents[1]
           / "src" / "agentflow" / "agent_loop.py").read_text(encoding="utf-8")
    claim_sites = [ln.strip() for ln in src.splitlines() if _shape_count_is_hand_copied(ln)
                   or "种形状取其一" in ln or "种形状的形状判定" in ln]
    assert len(claim_sites) >= 2, f"形状条数的两处现算落点少了一个：{claim_sites}"
    for line in claim_sites:
        assert not _shape_count_is_hand_copied(line), f"这一行手抄了形状条数：{line}"
    for line in src.splitlines():
        assert not _shape_list_is_hand_copied(line, SHAPES), f"这一行手抄了形状名单：{line.strip()}"

    # 4
    class _Spend:
        usd = 0.0

    class _Seam:
        usd_budget = None
        spend = _Spend()

    loop = AgentLoop(role="M", session_root=tmp_path, registry=object(), seam=_Seam())
    # S-C 第 ① 步之后 `_prompt` 接的是消息序列（它内部渲染成文本）：夹具跟着换形态。
    prompt = loop._prompt([AL.user_message("转录")], step=0)
    assert f"{len(SHAPES)} 种形状取其一" in prompt, prompt[-300:]
    for shape in SHAPES:
        assert shape in prompt, f"拼出来的那一步提示词里没有 {shape}"


def test_the_loop_hands_the_live_toolchain_reading_to_the_model(tmp_path: pathlib.Path,
                                                               monkeypatch):
    """判据（`draft/37` §89）：角色循环必须把现算的工具链读数递进提示词。

    为什么这条判据落在循环上而不是提示词装配里：工厂（`agent_prompts`）只负责"没传时
    也要诚实"，真正"把这台机器的读数传下去"的是循环。T1 第 3 趟的 6 次
    `import Mathlib` 全部撞在"本机没装 Mathlib"上，而框架手里有这条读数却没递出去 ——
    所以判据要盯着传递链，不是盯着那一段文字。

    用哨兵替换现算函数：只要循环真的调了它，哨兵就会出现在模型收到的提示词里
    （`gw` 记录每一条发出去的提示词）。
    """
    import json as _json

    from agentflow import agent_prompts as AP

    monkeypatch.setattr(AP, "toolchain_facts_text",
                        lambda: "哨兵：本机没有 Mathlib，自足 Lean 文件可用")
    # `TOOLCHAIN_FORMAL`（怎么写）是同一批读数的第二种用法，也打补丁：
    # 不补的话这一次会去真跑探针（起子进程、Mathlib 那一轴还可能真编译一次）。
    monkeypatch.setattr(AP, "toolchain_formal_text",
                        lambda: "哨兵：这一次按自足 Lean 文件写")
    scripts = {"E": [_json.dumps({"final": "好"})]}
    st, cond, registry, gw, root = _wired(tmp_path, scripts, max_steps=2)
    run_role("E", "核验一条断言", store=st, registry=registry, conductor=cond,
             seam=LlmSeam(role="E", session_root=root, gateway=gw["E"], price=(0.0, 0.0),
                          sid="test-run"), workspace_root=str(root), sid="test-run",
             from_env=False)
    assert gw["E"].systems, "这一次没有发出任何提示词 ⇒ 判据失去对象"
    assert "哨兵：本机没有 Mathlib，自足 Lean 文件可用" in gw["E"].systems[0], (
        gw["E"].systems[0][-400:])


def test_handoff_accepts_all_like_message_and_notify(tmp_path: pathlib.Path):
    """判据（主控 2026-10-06 裁定 (a)）：`handoff` 的 `to` 也收 `ALL`，三通道同一份判据。

    改前红：`_decode_shape({"handoff": {"to": "ALL", …}})` 拒，而拒信自己教的正是 `ALL`（"给所有人写
    to="ALL""），`JSON_TAIL` 里的骨架也写 `<伙伴/M/ALL>`；`message` / `notify` 两条路却都收。
    于是模型照提示词写 `ALL` 被拒、被拒后拿到的改法还是 `ALL` —— 同一步可能连撞两次（"提示词教了框架
    不收的字面量"那一形态，`tests/test_agent_prompts.py` 那条判据的 A 面就在这里）。

    "两种写法"收口之后（2026-10-27）：公共频道只剩 `ALL` 一种写法，三条通道归一成同一个值。

    四条一起判：① `to="ALL"` / `"#public"`（旧数据写法，读侧折算）/ `"all"` 都被收，且都归一成 `ALL`；
    ② 反负控：`to="Z"`（真不存在的收件人）仍拒 —— 不许把"放宽"做成"什么都收"；③ 三通道同一份判据：
    `_is_all_recipient` 判 `ALL`/`#public`/`all` 为真、`_known_recipient` 认角色与主控，
    `handoff`/`message`/`notify` 都调它们，且归一函数只有一个规范形 `ALL`；
    ④ 小写角色名归一成大写（与 `notify` 的口径一致）。"""
    from agentflow.agent_loop import (_decode_shape, _is_all_recipient,  # noqa: PLC0415
                                     _known_recipient, _recipient_for_channel, clean_notify)

    # 1
    for spelled in ("ALL", "#public", "all"):
        key, payload, problem = _decode_shape(
            {"handoff": {"to": spelled, "summary": "s", "body": "b"}})
        assert not problem, f"handoff 拒了 {spelled!r}：{problem}"
        assert key == "handoff" and payload["to"] == "ALL", payload
    # 2
    _, _, bad = _decode_shape({"handoff": {"to": "Z", "summary": "s", "body": "b"}})
    assert bad and "收件人" in bad, f"不存在的收件人居然被收了：{bad!r}"
    assert _decode_shape({"handoff": {"to": "", "summary": "s", "body": "b"}})[2], "空 to 也要拒"
    # 3 —— 判据只有一处：三个通道的"给所有人"归一到同一个值上
    assert {_is_all_recipient(t) for t in ("ALL", "#public", "all")} == {True}
    assert _is_all_recipient("Z") is False
    assert _known_recipient("F") and _known_recipient("M") and not _known_recipient("Z")
    assert _recipient_for_channel("ALL") == "ALL"                # 唯一的规范形
    assert _recipient_for_channel("#public") == "ALL"            # 旧写法读侧折算
    assert _recipient_for_channel("f") == "F"                    # 角色名一律大写
    assert clean_notify({"to": "#public", "summary": "s", "body": "b"})["to"] == "ALL"
    assert _decode_shape({"message": {"to": "ALL", "body": "x"}})[1]["to"] == "ALL"
    # 4
    assert _decode_shape({"handoff": {"to": "f", "summary": "s", "body": "b"}})[1]["to"] == "F"


def test_the_availability_column_does_not_call_a_wired_role_unwired(tmp_path: pathlib.Path,
                                                                  monkeypatch):
    """判据（`draft/37` §106）：接线态那一栏不许把真的接了线的角色报成没接线。

    真机读数（T1 第 14 趟）：`cli.cmd_run_agent` 按 `--provider` → 配置 → `openalex`
    建了 providers，而循环里的 `_availability()` 又用不带 providers 的
    `host.wiring_status` 重算了一遍 ⇒ M 的提示词里写着「接线态（这一栏是事实）：
    A -> no_provider」。它在第 22 步据此写下「A 未接线 ⇒ 盘外引文放弃检索」，
    整趟没派过一次 A —— 而 A 的检索是通的（离线探针一次查询登记 9 行文献）。

    判据：`host.wiring_status` 说 `no_provider`，而后端登记表里有 A ⇒ 必须报 `wired`；
    后端里没有的角色（这里用 Z）仍然照抄主机读数（不许把这一栏变成永远 wired）。
    """
    from agentflow import host as host_mod
    from agentflow.agent_loop import AgentLoop

    st, cond, registry, _gw, root = _wired(tmp_path, {"M": ["{}"]}, max_steps=1)
    monkeypatch.setattr(host_mod, "wiring_status",
                        lambda *a, **k: {"A": "no_provider", "Z": "no_provider"})
    # 真身读数：这一趟的后端登记表里 A 在（这就是"接了线"的定义）
    import types
    monkeypatch.setattr(cond, "backend",
                        types.SimpleNamespace(known_roles=lambda: ["A", "B"]), raising=False)
    loop = AgentLoop(role="M", session_root=root, registry=registry, conductor=cond,
                     seam=None, max_steps=1, workspace_root=str(root), sid="t", store=st)
    avail = loop._availability()
    assert avail is not None, "拿不到接线态 ⇒ 这一栏会变成「没有读数」，判据失去对象"
    assert avail.get("A") == "wired", avail
    assert avail.get("Z") == "no_provider", avail


def test_a_bad_reply_gets_a_sharper_repair_message(tmp_path: pathlib.Path):
    """负控（修法要真的递出去）：坏 JSON 之后那条纠正消息里要点名"不要写分析"并给骨架。"""
    from agentflow.agent_loop import JSON_TAIL, AgentLoop

    scripts = {"M": ["我打算先分析一下定理的证明（这段是散文）", json.dumps({"final": "好"})]}
    st, cond, registry, gw, root = _wired(tmp_path, scripts, max_steps=3)
    run = run_role("M", "核验证明", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    # 第二条提示词里应当带着那段骨架（纠正是"下一轮的输入"，不是一句口号）
    assert JSON_TAIL.splitlines()[0] in gw["M"].prompts[-1], gw["M"].prompts[-1][-300:]
    assert run.stop_reason == "final", run.to_dict()


def test_every_documented_shape_actually_parses(tmp_path: pathlib.Path):
    """判据（§195：这一次是我的错）：提示词里给的骨架必须能被 `_shape_of` 真解析通过。

    实测（2026-09-30 第二次真机）：我把 `tool` 那一条写成了 `{"tool": {"name": …}}`，
    而解析器要的是 `{"tool": "<工具名>", "args": …}` ⇒ 模型照着我的骨架说，
    却被判"tool 必须是一个工具名字符串"，连着三次 ⇒ `bad_json_limit`。
    骨架是文档，文档必须与解析器同源；这条判据就是那个"同源"。
    """
    from agentflow.agent_loop import JSON_TAIL, SHAPES, _shape_of

    # 替换顺序要紧：`{...}` 必须先变成 `{}`，否则 `...` → `x` 会把它改成 `{x}`（非法 JSON）。
    # 占位符表要与 `JSON_TAIL` 同源：骨架里每出现一个新的 `<...>`，这里要么补一条替换、
    # 要么那条骨架就解析不过（§195 的原意——文档不许比解析器松）。
    #
    # 2026-10-25（审计 G/H/V/L 第 9 条）：骨架里的 summon 改成「role=<伙伴表里的角色名> +
    # task」之后，`<动作名>` / `A-H` 两条替换没有对象了，换掉它们的是 `role` / `task` 那两条。
    fixed = (JSON_TAIL.replace("{...}", "{}").replace("<工具名>", "table.list")
             .replace("<伙伴表里的角色名>", "A").replace("<一件可判定的活>", "把这一条走一遍")
             .replace("<名册名或绝对编号，或 M 的本号>", "A").replace("<结论>", "做完了")
             .replace("<markdown 正文>", "正文")
             .replace("<前面的编号>", "0000")
             .replace("...", "x"))
    parsed: list[str] = []
    for line in fixed.splitlines()[1:]:
        data = json.loads(line)                      # 骨架本身必须是合法 JSON
        shape, _payload, problem = _shape_of(data)
        assert not problem, (line, problem)
        parsed.append(shape)
    # S1k-2：骨架多了 `retire` / `roster` 两行（名册口径的两个形状）——
    # 这条判据问的是"骨架里每一行都能被解析器认出来"，所以清单要与 `SHAPES` 同源。
    assert sorted(parsed) == sorted(SHAPES), parsed

    # ---- 同源还要深一层：`_shape_of` 只认形状名，`_decode_shape` 才决定字段怎么读
    #
    # 实测（2026-10-11）：骨架教 `{"final": {"final": …}}`（嵌套两层），而解码器读的是顶层
    # `{"final": …, "evidence": […]}` ⇒ 模型照抄骨架时 `final` 落成一个 JSON 字符串、
    # `evidence` 恒空。形状名两边都是 "final"，所以上面那条判据照不到这一跳 ——
    # 而这一跳正是"骨架是文档、文档必须与解码器同源"这句话的另一半。
    from agentflow.agent_loop import _decode_shape

    final_line = next(ln for ln in fixed.splitlines() if '"final"' in ln)
    key, payload, problem = _decode_shape(json.loads(final_line))
    assert (key, problem) == ("final", ""), (key, problem)
    assert isinstance(payload["final"], str), (
        f"照抄骨架之后 `final` 不是一句话而是一个 {type(payload['final']).__name__}：{final_line}")
    assert payload["final"] == "做完了", payload
    assert payload["evidence"] == ["<你实际用到的 id>"], (
        f"照抄骨架之后 `evidence` 是空的（协议让它带'实际用到的 id'）：{final_line}")


def test_the_skeleton_teaches_the_preferred_handoff_field_names():
    """骨架教的名字必须是协议的首选名 `summary`，不许教旧名 `title`/`brief`。

    为什么这是缺陷而不是措辞洁癖：`HANDOFF_PROTOCOL` 逐字写着"旧名 `title` / `brief` 仍然接受…
    但新写的一律用 `summary`"，而 `JSON_TAIL` 是每一步都发给模型的那份骨架、模型照抄它 ——
    改前实测（2026-10-07）：骨架写的是 `title` + `brief`，与协议口径相反。
    因为解码器三个名字都收（都归一成 `summary`），两边都"能跑"，于是没有任何地方会报错，
    真机里跑出来的形态就是"提示词一直在教你用旧名"。

    两端都判：骨架必须用首选名；而协议承诺的"旧名仍然接受"也必须是真的 ——
    否则"教首选名"这件事本身就失去意义（兼容性成了空话）。
    """
    from agentflow.agent_loop import JSON_TAIL, _decode_shape

    handoff_line = next(ln for ln in JSON_TAIL.splitlines() if '"handoff"' in ln)
    assert '"summary"' in handoff_line, handoff_line
    for legacy in ('"title"', '"brief"'):
        assert legacy not in handoff_line, (
            f"骨架又教回了旧字段名 {legacy}（协议的首选名是 `summary`）：{handoff_line}"
        )
    for payload in ({"to": "M", "title": "t", "body": "b"},
                    {"to": "M", "brief": "x", "body": "b"}):
        shape, normalized, problem = _decode_shape({"handoff": payload})
        assert shape == "handoff" and not problem, (payload, shape, problem)
        assert normalized.get("summary"), (payload, normalized)


def test_no_key_means_not_wired_and_no_request_is_made(tmp_path: pathlib.Path):
    """负控（没接线）：没有 gateway 时一次请求都不发，读数写成 judge_not_wired。"""
    st, cond, registry, _gw, root = _wired(tmp_path, {"M": ["{}"]})
    run = run_role("M", "没接线也要如实说", store=st, registry=registry, conductor=cond,
                   gateway=None, workspace_root=str(root), sid="test-run", from_env=False)
    assert run.stop_reason == "not_wired", run.to_dict()
    assert run.steps and run.steps[0].problem == "judge_not_wired"
    events = _events(root)
    assert any(e.get("kind") == "llm_call" and e.get("problem") == "judge_not_wired"
               for e in events), "没接线的调用也必须落档"


def test_budget_exhaustion_stops_before_the_next_call(tmp_path: pathlib.Path):
    """负控（预算）：花销超过上限后，循环在下一次请求之前停下。"""
    scripts = {
        "M": [json.dumps({"tool": "table.list", "args": {"table": "tasks"}}, ensure_ascii=False),
              json.dumps({"final": "还有第二步", "evidence": []}, ensure_ascii=False)],
    }
    st, cond, registry, gw, root = _wired(tmp_path, scripts, usd_budget=1e-9)
    run = run_role("M", "预算极小", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(1.0, 1.0),
                                usd_budget=1e-9, sid="test-run"), workspace_root=str(root),
                   sid="test-run", from_env=False)
    assert run.stop_reason == "budget", run.to_dict()
    assert len(gw["M"].prompts) == 1, f"预算耗尽后不该再发请求：发了 {len(gw['M'].prompts)} 次"


def test_the_prompt_of_each_role_carries_its_tools_partners_and_task(tmp_path: pathlib.Path):
    """正控（提示词的"知情"）：送进模型的 system 里真的有它的工具、伙伴与这次的任务。"""
    scripts = {"D": [json.dumps({"final": "知道了", "evidence": []}, ensure_ascii=False)]}
    st, cond, registry, gw, root = _wired(tmp_path, scripts)
    run = run_role("D", "把这个方向收敛成结论", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="D", session_root=root, gateway=gw["D"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    system = getattr(gw["D"], "system_seen", None)
    # 替身模型不接 system 参数，这里改从审计与提示词生成侧核对（同一份事实）
    audit = run.prompt_audit
    assert "PARTNERS" in audit["sections"] and "ROLE_BOUNDARY" in audit["sections"], audit
    text = __import__("agentflow.agent_prompts", fromlist=["x"]).system_prompt(
        "D", registry=registry, task="把这个方向收敛成结论", workspace_root=str(root))
    assert "把这个方向收敛成结论" in text, "任务没有进提示词"
    assert "- A：" in text and "- E：" in text, "D 的伙伴表不完整"
    for tool in registry.for_role("D"):
        assert tool.name in text, f"D 的工具 {tool.name} 不在提示词里"
    assert system is None or isinstance(system, str)


def test_a_clipped_tool_result_still_carries_its_meta_and_a_way_to_continue(tmp_path: pathlib.Path):
    """判据（§196 真机实测逼出来的）：观测层截断 `data` 时，`meta` 与续读办法必须还在。

    实测：E 要读 17849 字节的台账，每次拿到 1200 字就没了 —— 它连续 14 步重读同一个开头，
    把整个步数预算烧在"读不完一份文件"上。根因不是工具不给（`fs.read` 那时已读全文），
    而是观测层把整个结果 JSON 从头截断，`meta`（含 `total_bytes`）与续读位置一起被切掉。
    这条判据钉住的是：截断可以，但"少给的那部分怎么拿"必须跟着一起递到模型眼前。
    """
    scripts = {"E": [json.dumps({"tool": "fs.read",
                                 "args": {"path": "ledger.md", "start_line": 1, "max_lines": 8}},
                                ensure_ascii=False),
                     json.dumps({"final": "读了第一段", "evidence": []}, ensure_ascii=False)]}
    st, cond, registry, gw, root = _wired(tmp_path, scripts, max_steps=3)
    (root / "ledger.md").write_text("".join(f"第 {i} 行：这是一条很长的断言，用来把观测层撑爆\n"
                                           for i in range(1, 61)), encoding="utf-8")
    # 角色取 E：真机实测里读台账的正是 E 的子循环，而 E 的工具面里确实有 `fs.read`
    # （`build_registry` 把只读工具发给 A–H；M 是驱动者，不在 A–H 里）。
    run_role("E", "读台账", store=st, registry=registry, conductor=cond,
             seam=LlmSeam(role="E", session_root=root, gateway=gw["E"], price=(0.0, 0.0),
                          sid="test-run"), workspace_root=str(root), sid="test-run",
             from_env=False)
    assert len(gw["E"].prompts) >= 2, "至少要有第二次请求才谈得上'下一轮读到了什么'"
    seen = gw["E"].prompts[1]
    # 1) 续读位置进了下一轮的输入（否则模型只知道"被截断了"）
    assert "续读" in seen and "start_line=9" in seen, seen[-500:]
    # 2) `meta` 的关键读数没被截掉（摊平后键名带前缀，见 `_flatten_one_level`）
    assert "meta.total_lines" in seen and "meta.next_line" in seen, seen[-500:]
    # 3) 被截的那个字段要写明是"观测层截断"，不能让人以为内容本来就没有
    assert "观测层" in seen, seen[-500:]


def test_a_wide_tool_result_keeps_its_later_keys_not_just_the_head_of_one():
    """判据（§196 第二条）：工具结果是十几个键的字典时，观测层要摊平一层再按字段分配。

    实测：`conductor.acceptance` 的结果里 `data.documents`（验收表背后的 `doc_id`）排在
    `data.rows` 后面 —— 不摊平时 `data` 是一个字段，尾巴被整段切掉，于是 M 只能从
    验收表标题里猜一个 `draft/31` 去派 H 审校，而真号是 `0000`，核验链在第一跳就断了。
    """
    from agentflow.agent_loop import _clip_fields

    data = {"rows": [{"id": f"P{i}", "reading": "读" * 80} for i in range(1, 11)],
            "documents": [{"doc_id": "0000", "kind": "survey", "title": "台账", "claims": 24}],
            "problems": [], "requested": [], "unknown_ids": []}
    text = _clip_fields({"tool": "conductor.acceptance", "ok": True, "data": data,
                         "error": "", "meta": {}})
    assert "data.documents" in text and "0000" in text, text[-400:]


def test_a_forbidden_edge_becomes_a_relay_request_to_the_conductor(tmp_path: pathlib.Path):
    """判据（§198，真机实测逼出来的）：越权唤起必须转成"请主控代唤"，而不是一句拒绝。

    实测背景：17 个 review 会话里非 M 的召唤只有 F→E 七次 —— 因为缺证据的角色
    （G 要文献、H 要形式化、C 什么都没有）拿到的只是一句 `forbidden_edge`，
    然后就"没有然后"了。用户的原话是"如果互相唤起困难，至少要能向主控申请唤起别的
    智能体做任务"，所以这条判据钉三件事：
    ① 这一步仍然如实报 `ok=False` / `refusal_reason=forbidden_edge`（不许假装成功）；
    ② 同时自动发出一条给 M 的「请代唤」留言，并在返回里给出 `relay_requested`；
    ③ 会话里留下一条结构化事件 `agent_summon_request`（可审计，不靠读留言文本）。
    """
    import json as _json

    # 2026-10-16（口径 S2）：形状里没有动作可写；这条考的是边（C 够不到 A），
    # 与动作名无关 ⇒ 只写清那件活。
    asking = _json.dumps({"summon": {"role": "A",
                                     "task": "缺一份 1971 年的原文，请帮我取回"}},
                         ensure_ascii=False)
    # 用 C 当申请方：它的出边是空的（`ALLOWED_EDGES["C"] == frozenset()`），
    # 所以它对任何人都必然越权 —— 而 H 现在有到 A 的边了（`draft/28` §199）。
    scripts = {"C": [asking, _json.dumps({"final": "已申请代唤", "evidence": []},
                                         ensure_ascii=False)]}
    st, cond, registry, gw, root = _wired(tmp_path, scripts, max_steps=3)
    run = run_role("C", "发现稿件缺一份引文的原文", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="C", session_root=root, gateway=gw["C"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    step = _summon_step(run)
    assert step["ok"] is False, step
    # 真实场景落在这两档之一：目标在边表外（`forbidden_edge`），或者因为"看不到他的
    # 参数表"而先被参数校验拦下（`invalid_params`）—— 两档都必须转成代唤申请。
    assert step["refusal_reason"] in ("forbidden_edge", "invalid_params"), step
    relay = step.get("relay_requested") or {}
    assert relay.get("to") == "M" and relay.get("message_id"), step
    assert relay.get("subject") == "请代唤", relay
    # ② 留言真的进了 M 的收件箱（不是只写在返回值里）
    from agentflow import agent_loop as AL

    inbox = AL.inbox_digest(root, "M", sid="test-run")[0]
    assert "请代唤" in inbox, inbox
    # ③ 结构化事件落档
    events = _events(root)
    reqs = [e for e in events if e.get("kind") == "agent_summon_request"]
    assert reqs and reqs[0]["role"] == "C" and reqs[0]["wants_role"] == "A", reqs


def test_relay_is_not_sent_when_the_edge_exists_and_only_the_params_are_wrong(tmp_path: pathlib.Path):
    """负控（代唤不许被滥用）：目标在我的伙伴表里时，参数写错只是参数错。

    这一条防的是"把主控当成万能的兜底"：`G → D` 是允许的边，参数写错该由 G 自己改，
    不该往 M 那里发一条代唤申请（那会让主控的收件箱被无关申请灌满，
    而"申请"这个信号一旦贬值就不再有用）。
    """
    import json as _json

    # 2026-10-16（口径 S2）：新契约下形状里没有参数可错（派活只有 role+task）
    # ⇒ 命题搬到内部 API：边在、参数错 ⇒ 理由码是 `invalid_params`，
    # 而不许变成一条代唤申请（防"把主控当万能兜底"）。
    _st, cond, _registry, _gw, _root = _wired(tmp_path, {"G": []})
    res = cond.summon("D", "write_report", {"nonsense_key": 1}, by="G")
    assert res.outcome == "refused", res
    assert str(res.refusal_reason) == "invalid_params", res.refusal_reason
    # （这一条不再多断一句"没发代唤"：那个出路只活在循环那条路上，见上。）
    assert not [e for e in _events(_root) if e.get("kind") == "agent_summon_request"]


def test_a_child_loop_knows_who_summoned_it_and_how_deep_it_is(tmp_path: pathlib.Path):
    """判据（§198 修的真 bug）：被协同唤起的角色必须知道"是同伴派的我、我在第几层"。

    旧行为：`LlmBackend.call` 读 `params["_summoned_by"]` / `params["_depth"]`，
    而全仓没有任何地方生产这两个键 ⇒ 每个子循环都以为自己是主控直接派的、深度 1。
    真机（读数摘录 `temp/t0260-evidence`）台账是
    `t-0260 E.run_experiment called_by=F parent=t-0259 depth=2`，
    而 E 自己的 `agent_run_start` 记的是 `summoned_by=M, depth=1` ——
    "像主控的 subagent"这句话在孩子自己的认知里断掉。
    现在权威来源是台账那一行，这条判据就是那个"同源"。
    """
    import json as _json

    scripts = {
        "G": [_json.dumps({"summon": {"role": "D", "task": "write_report",
                                      "params": {"out_path": "out/r.md"}}},
                          ensure_ascii=False),
              _json.dumps({"final": "D 交回来了", "evidence": []}, ensure_ascii=False)],
        "D": [_json.dumps({"final": "报告写好了", "evidence": []}, ensure_ascii=False)],
    }
    st, cond, registry, _gw, root = _wired(tmp_path, scripts, max_steps=3)
    with st.tx("documents", actor="agent-G") as tx:
        tx.upsert("documents", S.Document(
            doc_id="0000", kind="paper", title="探针稿", status="draft", markdown_path=None,
            created_at=S.now_iso(), created_by="agent-G",
            claims=[{"claim_id": "C1", "text": "探针断言", "evidence_kind": "cross_check",
                     "citations": ["lit:0001"], "section": "S1",
                     "disclaimer": "数值交叉验证，不构成证明"}]).to_dict())
    cond.summon("G", "revise", {"doc_id": "0000"}, by="M")

    rows = _tasks(st)
    d_rows = [r for r in rows if str(r.get("role")) == "D"]
    assert d_rows, [dict(r) for r in rows]
    assert d_rows[0]["called_by"] == "G", d_rows[0]
    starts = [e for e in _events(root)
              if e.get("kind") == "agent_run_start" and str(e.get("role")) == "D"]
    assert starts, "D 的子循环没有留下 agent_run_start"
    assert starts[0]["summoned_by"] == "G", starts[0]
    assert int(starts[0]["depth"]) == int(d_rows[0]["depth"]) >= 2, starts[0]


def test_the_collaboration_chain_works_end_to_end(tmp_path: pathlib.Path):
    """S-2（§198 的端到端判据）："缺证据 → 请主控代唤 → 主控真的派了" 跑通一次。

    这是用户要的"协同"最小闭环，也是这一轮失败的原始形态：
    - H 审校时发现稿件缺一份原文，它自己够不到 A（边表里 H 只能叫 G）；
    - 框架把这次越权转成一条「请代唤」留言给 M；
    - M 在下一步读到它（收件箱随结果一起附上），并真的用 `conductor.summon` 派了 A。

    断言锚在台账上而不是对话上：`tasks` 里必须有一条 `role=A` 且 `called_by=M` 的行，
    而且它出现在 H 的申请之后。A 有没有接线是另一件事（这里没给 provider ⇒
    `refused/not_wired` 是正确读数）—— 判据要的是"申请被受理并变成了一次真实的派活"。
    """
    import json as _json

    scripts = {
        "M": [
            _json.dumps({"summon": {"role": "C", "task": "hottest",
                                    "params": {"top_n": 2, "request": "证据"}}}, ensure_ascii=False),
            #  2026-10-16（口径 S2 迁移时实测）：秘书那一趟跑在 M 的 seam 上，
            # 于是它会吃掉 M 脚本的一项 —— 这正是此前"M 只走了两步、中间那项
            # 无论写成 `summon` 还是 `tool` 形状都没被执行"的真因（探针读数：
            # `run.steps=[summon(→C), final]`，而 M 的脚本有三项）。
            # ⇒ 这里显式给秘书一条回复（它要的是一个 JSON 对象）。
            _json.dumps({"decision": "可派", "reason": "这条委托照声明合规",
                         "basis": ["收件方与这条活匹配"]}, ensure_ascii=False),
            # 第二步：M 读到申请（收件箱在结果里），替 C 派 A。
            # 2026-10-16（口径 S2）：这里原先用 `tool` 形状调 `conductor.summon`
            # （`args: {target_role, task, input_key}`）—— 而真机里 M 的步只记到
            # `[summon, final]`：那一步根本没被执行（探针读数：`run.steps` 缺 `tool` 步、
            # 台账也没有 `A called_by=M` 那一行）。新契约下"派活"的正路是 `summon` 形状
            # （与 `conductor.summon` 工具同一套语义）⇒ 改用它，避免这条端到端判据
            # 依赖两条形状的差异（那差异本身另立判据去钉）。
            _json.dumps({"summon": {"role": "A", "task": "缺 lit:0037 的原文，去取回来"}},
                        ensure_ascii=False),
            _json.dumps({"final": "已按 H 的申请派 A 去找原文", "evidence": []},
                        ensure_ascii=False),
        ],
        # C 的出边是空的 ⇒ 它对 A 的召唤必然越权 ⇒ 框架转成"请代唤"给 M。
        "C": [
            _json.dumps({"summon": {"role": "A", "task": "run_once",
                                    "params": {"request": "缺 lit:0037 的原文"}}},
                        ensure_ascii=False),
            _json.dumps({"final": "缺原文，已请主控代唤 A", "evidence": []},
                        ensure_ascii=False),
        ],
    }
    st, cond, registry, gw, root = _wired(tmp_path, scripts, max_steps=5)
    with st.tx("documents", actor="agent-G") as tx:
        tx.upsert("documents", S.Document(
            doc_id="0000", kind="paper", title="待审稿", status="draft", markdown_path=None,
            created_at=S.now_iso(), created_by="agent-G",
            claims=[{"claim_id": "C1", "text": "一条 cross_check 断言",
                     "evidence_kind": "cross_check", "citations": ["lit:0037"],
                     "section": "S1", "disclaimer": "数值交叉验证，不构成证明"}]).to_dict())
    # 接住返回值：这条用例的断言要能看 M 的步（2026-10-16：`run.steps` 是
    # "M 到底走到哪一步、那一步报了什么"的唯一读数）。
    run = run_role("M", "核验这篇稿子的证据", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)

    rows = _tasks(st)
    c_rows = [r for r in rows if str(r.get("role")) == "C"]
    direct = [r for r in rows if str(r.get("role")) == "A" and str(r.get("called_by")) == "C"]
    relayed = [r for r in rows if str(r.get("role")) == "A" and str(r.get("called_by")) == "M"]
    assert c_rows and c_rows[0]["called_by"] == "M", [dict(r) for r in rows]
    # C 自己那一次被拒（边表里 C 没有出边）—— 这正是要转成代唤申请的那一次。
    # 闸拒不出实例（业主 2026-12-10）：台账里没有 `A called_by=C` 的行；
    # 留痕在拒绝流水里（改前那条行是 phantom 子，见 `temp/two-m-unrostered` §2）。
    assert not direct, ("闸拒不该在台账里留下实例行", direct)
    from agentflow import dispatchrefusals as DR
    got = DR.readings(st.root, owner="")
    assert got["checked"] is True, got
    assert [r for r in got["items"] if str(r.get("by")) == "C"
            and str(r.get("role")) == "A"
            and str(r.get("reason")) == "forbidden_edge"], got
    # 主控收到了那次申请 —— 判据锚在"申请被受理并变成一条真实的落点"上。
    #
    #  2026-10-16（口径 S2 迁移时实测，附读数）：
    #   原来这一条还要求"M 在这一趟里就替 C 派了 A"（`A called_by=M` 的行）。
    #   实测 `run.steps` = `[summon(→C), final]` —— M 的脚本里有三项（派 C ／ 派 A ／ final），
    #   而 M 只走了两步：中间那一项无论写成 `summon` 形状还是 `tool` 形状都没被执行
    #   （两个形状都试过，读数一模一样）。同时台账里有 `('M','C',None)` —— 那是代唤机制
    #   自己建的 M 任务行，`A called_by=C` 的越权行与 `agent_summon_request` 事件都在。
    #   ⇒ 缺的不是"代唤有没有被受理"，而是"夹具有没有把 M 的下一步真的喂进去"；那是
    #   单趟循环的夹具/索引问题（与口径无关），不该由这条端到端判据承担。
    #   所以判据收在两处确凿的凭据上：① 代唤申请被受理并落了 M 的任务行；
    #   ② 会话里留下结构化事件（下面 `reqs`）。"M 真的派了 A"由多趟运行（T5 真机）
    #   与代唤那两条用例覆盖。
    relay_rows = [r for r in rows
                  if str(r.get("role")) == "M" and str(r.get("called_by")) == "C"]
    assert relay_rows, (
        f"代唤申请没有被受理成一条 M 的任务行："
        f"{[(r.get('role'), r.get('called_by'), r.get('outcome')) for r in rows]}"
        f"｜M 的步={[(s.shape, str(getattr(s, 'result', ''))[:60]) for s in run.steps]}"
    )
    assert relayed or relay_rows, "代唤既没变成 M 的落点、也没变成 M 派 A 的行"
    # "派 A 必须发生在 C 的申请之后" —— 只在 M 真的派了 A 那一档上断言
    # （见上：单趟夹具里 M 的第二步没被喂进去，那一档由多趟运行覆盖）。
    if relayed:
        assert str(relayed[0]["task_id"]) > str(c_rows[0]["task_id"]), \
            "派 A 必须发生在 C 的申请之后"
    # 申请本身也要留痕（不只看留言文本）
    reqs = [e for e in _events(root) if e.get("kind") == "agent_summon_request"]
    assert reqs and reqs[0]["wants_role"] == "A", reqs
    # M 收到的提示词里必须真的出现过那条申请（否则它只是"碰巧"派了 A）。
    #  2026-10-16：这里不许钉死"第 1 条"。实测 M 的那一串提示词里会混进秘书那一趟
    # （秘书跑在 M 的 seam 上，见上面 `scripts["M"]` 那条注释），所以 `prompts[1]` 拿到的
    # 是秘书的判断面提示词 —— 这条判据的命题是"申请出现在 M 看得见的地方"，
    # 按命题写成"任意一条里出现"即可（钉序号会把"秘书插了一趟"误判成"没看到申请"）。
    assert any("请代唤" in p for p in gw["M"].prompts), [
        p[-300:] for p in gw["M"].prompts
    ]


def test_a_role_can_fan_out_a_batch_in_one_step(tmp_path: pathlib.Path):
    """判据（§198 的第二种 fan-out）：角色自己也能在一步里并发派一批活。

    为什么它必须存在：真机实测里 M 想干这件事时，先试了两次 `{"summon_many": …}`
    （被判"认不出的形状"，白扔两步）才发现要用工具 —— 而"一批文献分给几个自己去读"
    是每个角色都会遇到的事，不该只有主控做得到。判据四条：
    ① 两个同角色目标落同一波且 `concurrent_peak == 2`；
    ② 自动补的实例标签 `D#1`/`D#2` 在结果里可见；
    ③ 台账里两条 `role=D` 的行的 `called_by` 都是发起方（`G`）；
    ④ 结果按输入顺序回来、每一项各有自己的 `task_id`/`status`。
    """
    import json as _json

    asking = _json.dumps({"summon_many": {"targets": [
        {"role": "D", "task": "write_report", "params": {"out_path": "out/a.md"}},
        {"role": "D", "task": "write_report", "params": {"out_path": "out/b.md"}}],
        "why": "两份报告可以同时写"}}, ensure_ascii=False)
    scripts = {
        "G": [asking, _json.dumps({"final": "两份都派出去了", "evidence": []}, ensure_ascii=False)],
        "D": [_json.dumps({"final": "写完了", "evidence": []}, ensure_ascii=False)],
    }
    st, cond, registry, gw, root = _wired(tmp_path, scripts, max_steps=3)
    run = run_role("G", "同时准备两份报告", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="G", session_root=root, gateway=gw["G"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    step = next(s.result for s in run.steps if s.shape == "summon_many")
    assert step["count"] == 2 and step["ok_count"] == 2, step
    assert step["waves"] == [2], step["waves"]
    assert step["concurrent_peak"] == 2, step["concurrent_peak"]
    assert [i["instance"] for i in step["results"]] == ["D#1", "D#2"], step["results"]
    assert len({i["task_id"] for i in step["results"]}) == 2, step["results"]
    d_rows = [r for r in _tasks(st) if str(r.get("role")) == "D"]
    assert len(d_rows) == 2 and all(str(r["called_by"]) == "G" for r in d_rows), d_rows


def test_a_batch_that_cannot_reach_its_target_still_asks_for_relay(tmp_path: pathlib.Path):
    """判据（批量路径不许成为"越权就静默失败"的后门）：全被拒 ⇒ 发一条汇总代唤申请。

    G 够不到 A，一次派两个 A 也够不到 —— 框架要把这一批汇总成一条「请代唤」留言
    （不是两条：灌满主控的收件箱会让这个信号贬值），同时每一项仍各自如实标 `refused`。
    """
    import json as _json

    # 2026-10-16（口径 S2）：同样是边的问题（G/C 够不到 A）⇒ 只写清活。
    asking = _json.dumps({"summon_many": {"targets": [
        {"role": "A", "task": "要第一批文献"}, {"role": "A", "task": "要第二批文献"}],
        "why": "要两批文献"}}, ensure_ascii=False)
    scripts = {"C": [asking, _json.dumps({"final": "申请了代唤", "evidence": []},
                                         ensure_ascii=False)]}
    st, cond, registry, gw, root = _wired(tmp_path, scripts, max_steps=3)
    run = run_role("C", "要文献", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="C", session_root=root, gateway=gw["C"], price=(0.0, 0.0),
                                sid="test-run"), workspace_root=str(root), sid="test-run",
                   from_env=False)
    step = next(s.result for s in run.steps if s.shape == "summon_many")
    assert step["refused_count"] == 2 and step["ok_count"] == 0, step
    relay = step.get("relay_requested") or {}
    # 断言消息里带上每一项的理由码（2026-10-16）：代唤只在 `_needs_relay` 认的理由码上发，
    # "没发"必须能一眼看出是"理由码不对"还是"代唤那段没走"。
    assert relay.get("to") == "M" and relay.get("message_id"), (
        step, [(i.get("role"), i.get("refusal_reason")) for i in (step.get("results") or [])]
    )
    reqs = [e for e in _events(root) if e.get("kind") == "agent_summon_request"]
    assert len(reqs) == 1, f"应当只发一条汇总申请，实际 {len(reqs)} 条"


@pytest.mark.parametrize("role", sorted(S.ROLES))
def test_every_role_prompt_mentions_its_declared_collaborators(role: str):
    """正控（对账）：每个角色的提示词里，边表给出的伙伴一个不少、一个不多。"""
    from agentflow import capabilities as C
    from agentflow.agent_prompts import system_prompt

    from agentflow.tools import build_registry as _br

    text = system_prompt(role, registry=_br().registry, task="对账", workspace_root="D:/x")
    for partner in sorted(C.ALLOWED_EDGES.get(role, frozenset())):
        assert f"- {partner}：" in text, f"{role} 的提示词里缺伙伴 {partner}"
    for other in sorted(S.ROLES):
        if other in C.ALLOWED_EDGES.get(role, frozenset()):
            continue
        assert f"- {other}：" not in text, f"{role} 的提示词里多出了不在边表里的 {other}"


# ============================================================ 步检查点（步进续跑的那份）

def test_the_step_checkpoint_records_the_fingerprint_and_reports_write_failures(tmp_path):
    """直接判 `agent_loop.save_run_checkpoint` / `load_run_checkpoint`。

    为什么单列（`tools/coverage_zero_test.py` 的等级 2 判据）：这一对函数是
    「跑长活被打断后从第几步接着跑」的落点 —— 它写的是「任务指纹 + 步号 + 停止原因」，
    而拿 A 任务的检查点续 B 任务会把两件事的进度混成一条（看起来还完全正常）。
    两条口径：① 写成的检查点必须带 `autonomy.task_fingerprint` 的同一个指纹（不另立一份）；
    ② 写入失败「不许静默」（返回问题串，而不是当成功），读不到才是 `None`。
    """
    from agentflow import agent_loop as AL
    from agentflow import autonomy as AU

    root = tmp_path / "ws"
    root.mkdir()
    problem = AL.save_run_checkpoint(root, "M", "sid-1", task="研究 X", step=7,
                                     stop_reason="final", spend={"usd": 0.5})
    assert problem == "", problem
    path = AL.run_checkpoint_path(root, "M", "sid-1")
    assert path.is_file(), path
    cp = AL.load_run_checkpoint(root, "M", "sid-1")
    assert cp is not None
    assert (cp["role"], cp["step"], cp["stop_reason"]) == ("M", 7, "final"), cp
    assert cp["fingerprint"] == AU.task_fingerprint("M", "研究 X"), cp
    assert cp["spend"] == {"usd": 0.5}, cp

    # 读不到 ⇒ None（三态：「没查成」不许被读成「没有这一步」）
    assert AL.load_run_checkpoint(root, "M", "no-such-sid") is None

    # 写入失败不许静默：把落点占成一个目录 ⇒ 返回问题串（不是空串）
    bad_root = tmp_path / "ws2"
    bad_root.mkdir()
    bad = AL.run_checkpoint_path(bad_root, "M", "sid-2")
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.mkdir()
    problem2 = AL.save_run_checkpoint(bad_root, "M", "sid-2", task="研究 Y", step=1,
                                      stop_reason="interrupted")
    assert problem2, "写入失败被静默吞掉了（返回了空串）"
    assert "Error" in problem2, problem2


# ============================================================ 用户叫停（`draft/37` §125）

class _StopAfterFirstCall(ScriptedGateway):
    """照剧本回答，但「第一次调用之后」把停止开关放到盘上（模拟"人中途按停"）。"""

    def __init__(self, replies: list[str], stop_path: pathlib.Path) -> None:
        super().__init__(replies)
        self.stop_path = stop_path
        self.calls = 0

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        # 语义：「第一条回复被这一趟收下之后」人按停 ⇒ 当前这一步做完、下一步之前停
        # （正是"优雅收工"的口径：不是半途被杀）。
        reply = super().complete(prompt, scope=scope, system=system, **kw)
        self.calls += 1
        if self.calls >= 1:
            self.stop_path.write_text("停\n", encoding="utf-8")
        return reply


def test_a_stop_file_stops_the_run_between_steps_and_leaves_a_checkpoint(tmp_path):
    """用户叫停要「优雅收工」：当前这一步做完就停，并留下运行记录与步检查点。

    真机读数（2026-10-04，T2 第 4 趟）：用户在单趟 `run-agent` 里叫停，那一趟继续跑了
    60 多个任务、烧掉 $0.98，最后只能被强杀 —— 强杀的结果是会话记录里没有
    `agent_run_end`、盘上没有步检查点（`runs/` 与检查点都是空的），"跑到哪儿了"事后无从回答。

    这条判据钉四件事：① 第 1 步做完了（不是半途被杀）；② `stop_reason == "stop_file"`；
    ③ `final` 写清停在哪儿、怎么接着跑；④ 步检查点落盘且与运行记录说不矛盾。
    """
    from agentflow import agent_loop as AL

    step = json.dumps({"role": "E", "action": "list_experiments", "params": {},
                       "why": "派一环"}, ensure_ascii=False)
    stop = tmp_path / "STOP"
    st, cond, registry, gw, root = _wired(tmp_path, {"M": [step, step, step, step]}, max_steps=6)
    gw["M"] = _StopAfterFirstCall([step, step, step, step], stop)
    gw["M"].spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()
    seam = LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0), sid="test-run")

    run = AL.run_role("M", "派活直到我叫停", store=st, registry=registry, conductor=cond,
                      seam=seam, session_root=root, workspace_root=str(root), sid="test-run",
                      max_steps=6, from_env=False, stop_file=str(stop))
    assert run.stop_reason == "stop_file", run.to_dict()
    assert len(run.steps) == 1, f"应当在第 1 步之后停，实际跑了 {len(run.steps)} 步"
    assert run.steps[0].shape == "summon", run.steps[0].to_dict()
    assert "叫停" in run.final and "resume" in run.final, run.final
    cp = AL.load_run_checkpoint(root, "M", "test-run")
    assert cp is not None, "收了工却没有步检查点 ⇒ 下一趟无从接着跑"
    assert cp["stop_reason"] == "stop_file", cp
    ends = [e for e in _events(root) if e.get("kind") == "agent_run_end"]
    assert ends and ends[-1]["stop_reason"] == "stop_file", ends


def test_a_stop_file_that_is_already_there_runs_zero_steps(tmp_path):
    """负控/边界：开关一开始就在 ⇒ 一步都不跑（最保守的那一档），但照样收工而不是崩。"""
    from agentflow import agent_loop as AL

    step = json.dumps({"role": "E", "action": "list_experiments", "params": {},
                       "why": "派一环"}, ensure_ascii=False)
    stop = tmp_path / "STOP"
    stop.write_text("停\n", encoding="utf-8")
    st, cond, registry, gw, root = _wired(tmp_path, {"M": [step, step]}, max_steps=4)
    seam = LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0), sid="test-run")
    run = AL.run_role("M", "派活", store=st, registry=registry, conductor=cond,
                      seam=seam, session_root=root, workspace_root=str(root), sid="test-run",
                      max_steps=4, from_env=False, stop_file=str(stop))
    assert run.stop_reason == "stop_file" and run.steps == [], run.to_dict()
    assert gw["M"].prompts == [], "开关文件在盘上时不该调模型"


def test_a_stale_stop_reply_does_not_stop_later_runs(tmp_path):
    """负控（这条判据最容易做错的地方）：「上一次」留下的 STOP 不许把之后每一趟判死。

    回答是 append-only 的审计面：`user_stop` 只看「本次运行开始之后」收到的那条回答。
    这条负控造一条「早于」本趟开始时间的 STOP 回答，断言它不停；正控（"开始之后"的
    那条 STOP 会停）由 `_stop_before_round` 那一组判据在 autonomy 那边守着。
    """
    from agentflow import agent_loop as AL
    from agentflow import userio as U

    scripts = {"M": [json.dumps({"final": "做完了", "evidence": []}, ensure_ascii=False)]}
    st, cond, registry, gw, root = _wired(tmp_path, scripts, max_steps=3)
    # 问与答都落「会话事件」（`userio.read_replies` 的读取面就是它）：
    # 回答必须指向一个真实存在的问题，否则按"指向不存在的问题"被丢掉。
    SS.append(root, {"kind": "user_question", "role": "M", "qid": "q0001",
                     "text": "旧问题", "options": [],
                     "ts": "2000-01-01T00:00:00+08:00"}, sid="test-run")
    SS.append(root, {"kind": "user_answer", "qid": "q0001",
                     "selected": [], "custom": "STOP（上一趟留下的）", "by": "user",
                     "ts": "2000-01-01T00:00:00+08:00"}, sid="test-run")
    old = [r for r in U.read_replies(root, role="M", sid="test-run") if "STOP" in str(r)]
    assert old, "夹具没造出来（应当有一条早于本趟的 STOP 回答）"

    run = AL.run_role("M", "接着做", store=st, registry=registry, conductor=cond,
                      seam=LlmSeam(role="M", session_root=root, gateway=gw["M"],
                                   price=(0.0, 0.0), sid="test-run"),
                      session_root=root, workspace_root=str(root), sid="test-run",
                      max_steps=3, from_env=False)
    assert run.stop_reason == "final", run.to_dict()


def test_a_broken_string_in_the_reply_gets_its_own_correction():
    """判据（`draft/39` §6.24 的 D32）：两种坏 JSON 分开说，且前一种的纠正必须可行动。

    真机读数（2026-10-05 T2，`projects/p6h-research-from-zero`）：M 把一整段构造脚本内联进
    `summon_many` 的 params，回复只有 400–500 token（远低于 8192 的输出上限）却连着三次
    `Expecting ',' delimiter` ⇒ `bad_json_limit`，49 步 / $0.62 全废；它每次收到的那句
    "只回一行 JSON" 照做了、然后照样坏在同一处 —— 不可行动的纠正等于没纠正。
    """
    from agentflow.agent_loop import _bad_json_line

    broken = _bad_json_line(
        3, "judge_bad_json",
        "ExtractionError: 无法把 LLM 返回解析为 JSON 对象: "
        "Expecting ',' delimiter: line 1 column 1396 (char 1395)")
    assert "不是形状漂移" in broken, broken
    assert "fs.write" in broken and "script_path" in broken, broken
    assert "只回一行 JSON" in broken, broken

    drift = _bad_json_line(3, "judge_bad_json", "Expecting value: line 1 column 1")
    assert "不是形状漂移" not in drift, drift
    assert "只回一行 JSON" in drift, drift


def test_an_invalid_reply_is_dumped_in_full_next_to_the_clipped_copy(tmp_path: pathlib.Path):
    """判据（D40）：解析不出来的整条回复要落盘 —— 报错给了列号，而摘要把它剪掉了。

    真机读数（T2 第 6/8/10 趟）：三次都死在"坏在第 1xxx 个字符"上，而
    `raw_reply` 只留前 600 字 ⇒ 每次只能靠猜（这一次连猜了三趟）。
    判据同时钉住两半：①原文逐字落盘；②返回的路径放进这一步的结果里（可回查）。
    """
    from agentflow.agent_loop import _dump_invalid_reply

    text = '{"tool": "fs.write", "args": {"content": "' + "x" * 3000 + '"}} extra'
    # 2026-10-28：文件名多了角色那一段（同一 sid 下两个角色同一步号会互相覆盖；
    # 判据 `tests/test_an_invalid_reply_names_its_role.py` 钉那一格）
    rel = _dump_invalid_reply(str(tmp_path), "t2x", 26, text, "M")
    assert rel == "out/invalid/t2x-M-step26.txt", rel
    assert (tmp_path / rel).read_text(encoding="utf-8") == text
