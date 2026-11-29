# -*- coding: utf-8 -*-
"""B / E / F 提示词面的四条修法与反真空（2026-11-28，fixbeftext）。

## 这一组守什么

| # | 判据 | 反真空 / 负控 |
|---|---|---|
| a | E 的 `method` 三档在 policy / 手册 / 动作面三处逐字一致，且与工具 enum 现算相等 | 把 policy 改回 `numeric / exhaustive / formal` ⇒ a 红 |
| b | 反真空：同 a 的判据函数对"被改回去的那一版"必须报 | —— |
| c | E 的穷举证据在模型面上只有一种参数写法：`run_script_experiment` 与 `run_experiment` 的 `params` 逐键相等，且真的把穷举三格转发过去 | 回到"3 个必填"⇒ c 红 |
| d | B 的 OCR 示例路径 == `locallib.library_landing_name` 现算的 `<6位号>/<名>`；旧扁平名仍是 `legacy_layout` | 把示例改回 `<扁平名>` ⇒ 文本断言红；旧路径负控红 |
| e | `B.run` 能被注入（`own.run`）并真跑一次 `AgentB.run` | 从 `_KNOWN_UNMATCHED_ACTIONS` 删掉 `B.run` ⇒ e 红 |
| f | F 的 `## 依赖` 只剩一处权威表述，定义那一段是指针 | 把旧 L91 那句塞回去 ⇒ f 红 |
| g | 反真空：同 f 的判据函数对"塞回旧句"的文本必须报 | —— |
| h | F 的 `salvaged` 口径与闸一致（plan 级必填），并明写"不要用 `不再需要` 绕过" | 把 h 的改动撤回 ⇒ h 红 |
| i | 反真空：同 h 的判据函数对"撤回去的那一版"必须报 | —— |
| j | 本路自己的改动净增 ≤ 0（逐条 old/new 加总；整份总字数见报告 §4，含并行路的浮动） | 净额为正 ⇒ j 红 |

## 口径

- 全部零模型调用；Lean 档显式钉成「关」（与审计 `prompt_prod_*.txt` 同档），退出时还原成套件的「开」（R9）。
- 渲染走生产同一条路：`AP.system_prompt(role, registry=…, workspace_root=…)`；段文本再过一遍
  `AP._apply_no_lean_variant`（与 `system_prompt` 的收口一致）。
- 不碰版本五件套：这里只读渲染文本，不写 `PROMPT_VERSION` / digest / golden。
"""
from __future__ import annotations

import os
import pathlib
import re
import tempfile

import pytest

from agentflow import agent_prompts as AP
from agentflow import capabilities as C
from agentflow import locallib
from agentflow import settings as SET
from agentflow import statementabandon as SA
from agentflow.agent_b import AgentB
from agentflow.agent_e import AgentE
from agentflow.agent_f import PlanError
from agentflow.agent_f import AgentF
from agentflow.agent_loop import LlmBackend
from agentflow.conductor import LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.promptkit import Scope
from agentflow.store import Store, StoreError
from agentflow.tools import build_registry

ROLES = ("B", "E", "F")


# ---------------------------------------------------------------- 渲染夹具

@pytest.fixture()
def prompts(monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path):
    """按生产同一条路渲染 B/E/F（Lean 关），返回 `(texts, sections, registry, ws)`。"""
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "0")
    AP.reset_toolchain_readings()
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    reg = build_registry(store=st, workspace_root=ws,
                         roles=("A", "B", "C", "D", "E", "F", "G", "H", "L", "M", "V"),
                         strict=True).registry
    texts: dict[str, str] = {}
    sections: dict[str, dict[str, str]] = {}
    for role in ROLES:
        asm = AP.role_prompt_registry(
            role, registry=reg, workspace_root=str(ws)).assemble(Scope(role=role))
        sections[role] = {
            sec.name: AP._apply_no_lean_variant(sec.render(asm.scope))
            for sec in asm.sections
        }
        texts[role] = AP.system_prompt(role, registry=reg, workspace_root=str(ws))
    try:
        yield texts, sections, reg, ws
    finally:
        monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "1")
        AP.reset_toolchain_readings()


# ---------------------------------------------------------------- a / b：E 的三处枚举

def _tool_enum(reg) -> list[str]:
    return list(reg.get("verify.run_experiment").params["properties"]["method"]["enum"])


def _action_enum() -> list[str]:
    spec = next(s for s in C.CAPABILITIES["E"] if s.action == "run_experiment")
    return list(spec.params["properties"]["method"]["enum"])


def _enum_problems(policy: str, skills: str, action: str,
                   want: str) -> list[str]:
    """a 的判据本体：三处都要逐字有 `want`，且都不许再出现旧三档。"""
    out: list[str] = []
    for label, text in (("policy", policy), ("手册", skills), ("动作面", action)):
        if want not in text:
            out.append(f"{label} 里没有 `{want}`")
        if "numeric / exhaustive / formal" in text:
            out.append(f"{label} 仍写着旧三档 numeric / exhaustive / formal")
    return out


def test_a_e_method_enum_is_identical_in_policy_manual_and_action_face(prompts) -> None:
    """a：三处逐字一致，且与工具 enum 现算相等（不是手抄一份常量）。"""
    _texts, sections, reg, _ws = prompts
    tool = _tool_enum(reg)
    want = " / ".join(tool)
    sec = sections["E"]
    got = _enum_problems(sec["ROLE_POLICY"], sec["SKILLS_INDEX"],
                         sec["OUTPUT_CONTRACT"], want)
    assert got == [], "；".join(got)
    assert _action_enum() == tool, (_action_enum(), tool)
    assert want == "numeric / symbolic / exhaustive_search", want
    # 手法层的受控拒绝还在：动作面/工具面都没有广告 formal，模型按 policy 写不会两次撞墙。
    assert "formal" not in tool and "formal" not in _action_enum()


def test_b_reverting_the_policy_triplet_turns_a_red() -> None:
    """b（反真空）：把 policy 改回旧三档 ⇒ 同一个判据函数必须报。

    policy 仍保留 `numeric` / `exhaustive` 两个词，所以"只查 numeric 在不在"的判据
    在这里不会红 —— 这正是要防的真空绿。
    """
    want = "numeric / symbolic / exhaustive_search"
    old_policy = "`experiments.method` 取 numeric / exhaustive / formal，只有穷举才给"
    problems = _enum_problems(old_policy, f"手册 {want}", f"动作面 {want}", want)
    assert problems, "policy 改回旧三档，a 却没有红 ⇒ a 没在量『逐字一致』"
    assert any("旧三档" in p for p in problems), problems


# ---------------------------------------------------------------- c：E 的别名不是弱入口

def _alias_problems(alias_params, main_params, output_text: str) -> list[str]:
    """c 的判据本体：别名参数面必须与主入口逐键相等，且不许再写成弱入口。"""
    out: list[str] = []
    if dict(alias_params) != dict(main_params):
        out.append("run_script_experiment 的参数面与 run_experiment 不同")
    if list(alias_params.get("required") or []) != list(main_params.get("required") or []):
        out.append("两个动作的必填集不同")
    if "便捷封装" in output_text:
        out.append("动作面仍把别名写成『便捷封装（脚本路径必填）』")
    if "别名" not in output_text or "同一份" not in output_text:
        out.append("动作面没有说清『它是别名、参数面同一份』")
    return out


def test_c_script_alias_has_the_same_param_surface_as_the_main_entry(
        prompts, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：穷举证据在模型面上只有一种参数写法 —— 别名与主入口同一份 `params`。"""
    _texts, sections, _reg, ws = prompts
    runs = {s.action: s for s in C.CAPABILITIES["E"]}
    main, alias = runs["run_experiment"], runs["run_script_experiment"]
    line = sections["E"]["OUTPUT_CONTRACT"]
    got = _alias_problems(alias.params, main.params, line)
    assert got == [], "；".join(got)
    # 反真空：把别名收回"只有三个必填、写便捷封装"那一版，同一个判据必须报。
    old = {"type": "object", "properties": {"claim": {}, "claim_key": {},
                                            "script_path": {}},
           "required": ["claim", "claim_key", "script_path"]}
    assert _alias_problems(old, main.params, "- run_script_experiment：便捷封装"), (
        "别名收回三个必填，c 却没有红")

    st = Store(ws)
    e = AgentE(st, config={}, workspace_root=ws)
    seen: dict[str, object] = {}

    def fake(self, claim, claim_key, script_path, **kw):
        seen.update({"claim": claim, "claim_key": claim_key,
                     "script_path": script_path, **kw})
        return {"ok": True, "experiment_id": "000000", "result": "supports"}

    monkeypatch.setattr(AgentE, "run_experiment", fake, raising=True)
    out = e.run_script_experiment(
        "R(3,4)=9", "ramsey-r34", "code/enum.py",
        method="exhaustive_search", exhaustive=True,
        certificate={"kind": "enumeration_bound"},
        search_bound={"space": "n<10"},
        design="按 n 递增搜", enumeration="对称性剪枝不丢解",
        search_space="n<=9")
    assert out["ok"] is True
    assert seen["method"] == "exhaustive_search", seen
    assert seen["exhaustive"] is True and seen["certificate"], seen
    assert seen["search_bound"] and seen["design"] and seen["enumeration"], seen


# ---------------------------------------------------------------- d：OCR 示例 = store 真身

def _ocr_paths(reg) -> tuple[str, str, str, str]:
    detect = reg.get("ocr.detect_text_layer")
    run = reg.get("ocr.run")
    dpath = re.search(r'path="([^"]+)"', detect.example_code).group(1)
    rpath = re.search(r'path="([^"]+)"', run.example_code).group(1)
    return detect.example, detect.example_code, run.example, run.example_code


def test_d_ocr_examples_use_the_store_layout_computed_from_the_product(prompts) -> None:
    """d：示例格式 == `locallib.library_landing_name` 的现算结果；旧写法仍受控拒。"""
    _texts, _sections, reg, ws = prompts
    detect_example, detect_code, run_example, run_code = _ocr_paths(reg)
    computed = locallib.library_landing_name("paper.pdf", "000001")
    assert computed == "000001/paper.pdf", computed
    for code, example in ((detect_code, detect_example), (run_code, run_example)):
        path = re.search(r'path="([^"]+)"', code).group(1)
        assert path == computed, f"示例路径 {path!r} != 现算 {computed!r}"
        assert "<扁平名>" not in code and "扁平名" not in example, code

    st = Store(ws)
    got = st.library_path(computed)
    assert got is not None and got.parent.name == "000001", got
    with pytest.raises(StoreError) as ei:
        st.library_path("downloads/paper.pdf")
    assert "扁平落点已退役" in str(ei.value), str(ei.value)


# ---------------------------------------------------------------- e：B.run 真能调

def _backend_with_B(ws: pathlib.Path, store: Store):
    b = AgentB(store, extractor=lambda *a, **k: None,
               extract_text=lambda *a, **k: "")
    inner = LocalBackend({"B": ("object", b)})
    inner.store = store
    base = build_registry(store=store, workspace_root=ws).registry
    backend = LlmBackend(
        inner=inner, loops={}, session_root=ws, store=store, sid="t",
        workspace_root=str(ws), registry=base,
        seam_factory=lambda role: LlmSeam(
            role=role, session_root=ws, gateway=None, price=(0.0, 0.0), sid="t"))
    return backend, base


def test_e_b_run_is_injected_and_really_runs(prompts) -> None:
    """e：`B.run` 既在"可推进的动作 11 个"里，也真的被注入并可调（真跑 `AgentB.run`）。"""
    _texts, sections, _reg, ws = prompts
    assert ("B", "run") in C.unmapped_actions(), C.unmapped_actions()
    assert "B.run" in C._KNOWN_UNMATCHED_ACTIONS
    line = next(ln for ln in sections["B"]["FACULTIES_02"].splitlines()
                if "可推进的动作" in ln)
    assert "run、" in line and "11 个" in line, line

    st = Store(ws)
    backend, base = _backend_with_B(ws, st)
    assert "run" in backend._own_actions_to_expose("B", action=""), (
        "空动作派活没有注入 B.run —— 手册说得到、工具面调不到")
    scoped = backend._registry_with_own_action(base, role="B", action="")
    assert "own.run" in scoped.names(), scoped.names()
    res = scoped.call("own.run", {"max_docs": 1}, role="B")
    assert res.ok, res.error
    assert (res.data or {}).get("skipped_reason") == "no_unprocessed_literature", res.data


# ---------------------------------------------------------------- f / g：F 的依赖面

def _dep_problems(policy: str, skills: str, full: str) -> list[str]:
    """f 的判据本体：一处权威表述（policy 的「依赖面不用你手写」）+ 其余是指针。"""
    out: list[str] = []
    authority = "依赖面不用你手写那一节"
    if authority not in policy or "只交 `cites`" not in policy:
        out.append("policy 里没有那条权威表述（依赖面不用你手写 / 只交 cites）")
    if authority not in skills or "cites" not in skills:
        out.append("手册里没有那条权威表述（依赖面不用你手写 / 写 cites）")
    for label, text in (("policy", policy), ("手册", skills)):
        if "写进 `## 依赖` 段" in text:
            out.append(f"{label} 仍教『写进 `## 依赖` 段』")
        if "写进 `## 依赖` 那一节" in text:
            out.append(f"{label} 仍教『写进 `## 依赖` 那一节』")
    # 仍然提「写进 … `## 依赖`」的段落：只许是"别手写"的否定句。
    for line in full.splitlines():
        if "写进" in line and "## 依赖" in line and "不" not in line:
            out.append(f"还有一条正面教『写进 ## 依赖』的段落：{line[:80]}")
    if "权威写法见上面" not in policy:
        out.append("定义那一段没有指回权威表述")
    return out


def test_f_f_dependency_section_has_one_authority(prompts) -> None:
    """f：`## 依赖` 只剩一处权威表述，定义那一段是指针。"""
    _texts, sections, _reg, _ws = prompts
    sec = sections["F"]
    got = _dep_problems(sec["ROLE_POLICY"], sec["SKILLS_INDEX"], _texts["F"])
    assert got == [], "；".join(got)
    # 权威段必须说清"框架按 cites 渲染"；指针段必须说"写进 cites"而不是手写。
    assert "框架按你的 `cites` 渲染" in sec["ROLE_POLICY"]
    assert "不要在正文里手写那一节" in sec["ROLE_POLICY"]


def test_g_reinserting_the_old_91_line_turns_f_red() -> None:
    """g（反真空）：把旧 L91 那句塞回手册 ⇒ 同一个判据函数必须报。"""
    old = ("- **用到的定义 / 概念也要写进依赖面**：你在正文里用到的每一条在册定义 / 概念，"
           "**就是你的依赖** —— 写进 `## 依赖` 段，**一行一个 `stmt:` 号 + 一句「用在哪一步」**；")
    problems = _dep_problems(
        "依赖面不用你手写那一节 —— 你只交 `cites`；权威写法见上面「依赖面」",
        "依赖面不用你手写那一节 —— 你只交 `cites`\n" + old, old)
    assert problems, "旧 L91 塞回去，f 却没有红 ⇒ f 没在量『只剩一处权威表述』"
    assert any("写进 `## 依赖` 段" in p for p in problems), problems


# ---------------------------------------------------------------- h / i：F 的 salvaged

def _salvaged_problems(policy: str, skills: str, action: str) -> list[str]:
    """h 的判据本体：命题级可先不指、plan 级必填、且不许换码绕过。"""
    out: list[str] = []
    if "命题级" not in policy or "可以先不指" not in policy:
        out.append("policy 没有把『可以先不指』限定成命题级")
    if "plan 级" not in policy or "不再需要" not in policy or "绕过" not in policy:
        out.append("policy 没有写清 plan 级必填 + 不许用『不再需要』绕过")
    if "命题级" not in skills or "可以先不指" not in skills:
        out.append("手册没有把『可以先不指』限定成命题级")
    if "plan 级" not in skills or "不再需要" not in skills or "绕过" not in skills:
        out.append("手册没有写清 plan 级必填 + 不许用『不再需要』绕过")
    if "plan 级必填" not in action:
        out.append("动作面没有把 `difficulty` 的 `salvaged` 标成 plan 级必填")
    return out


def test_h_f_salvaged_matches_the_plan_gate(prompts, tmp_path: pathlib.Path) -> None:
    """h：policy / 手册与闸一致（命题级可先不指、plan 级必填），并真跑一次拒信。"""
    _texts, sections, _reg, _ws = prompts
    sec = sections["F"]
    got = _salvaged_problems(sec["ROLE_POLICY"], sec["SKILLS_INDEX"],
                             sec["OUTPUT_CONTRACT"])
    assert got == [], "；".join(got)

    st = Store(tmp_path / "plan-ws")
    st.init()
    with st.tx("attack_plans", actor="test") as tx:
        pid = tx.alloc_id("plan")
        tx.upsert("attack_plans", {
            "plan_id": pid, "problem": "难题", "problem_key": "PK-CONTRACT",
            "status": "open", "rounds": 0,
            "budget": {"max_rounds": 3, "max_parallel_subgoals": 2,
                       "max_persist_attempts": 2, "max_depth": 2},
            "subgoals": [], "history": [], "best_partial": "",
            "created_by": "agent-F",
        })
    f = AgentF(st, config={"workspace_root": st.root})
    with pytest.raises(PlanError) as ei:
        f.abandon_plan(pid, reason=SA.ABANDON_KIND_DIFFICULTY,
                       basis="卡在紧性估计", difficulty="现有工具拿不到一致常数")
    msg = str(ei.value)
    assert SA.ABANDON_SALVAGED_MISSING in msg, msg
    assert "plan 级" in msg and "命题级" in msg, msg
    assert "不再需要" in msg and "绕过" in msg, msg


def test_i_reverting_h_makes_it_red() -> None:
    """i（反真空）：把 h 的改动撤回（plan 级 / 绕过 / 动作面）⇒ 同一个判据函数必须报。"""
    problems = _salvaged_problems(
        "**`difficulty`**：说清难在哪（`salvaged` 可以先不指：事后补）。",
        "**证明遇到难以逾越的困难** ⇒ `difficulty`。`salvaged` **可以先不指**。",
        "- abandon_plan：放弃一条计划（`difficulty` 要 `salvaged`）")
    assert problems, "h 的改动撤回，i 却没有红 ⇒ i 没在量『与闸对齐』"
    assert any("plan 级" in p for p in problems), problems


# ---------------------------------------------------------------- j：本路自己的字数预算

#: 本路对提示词面的逐条改动（role, old, new）。`new=""` 表示删掉 `old`；
#: `old=""` 表示只插入 `new`。判据算的是「本路自己的净额」，不是整份提示词的总字数：
#: 同一棵树上另一条提示词路在 16:1x–16:5x 仍在改共用段（`LOOP_PROTOCOL` / `PAPER_PACK` /
#: 共用 skills），整份字数会跟着它动 ±8,700 字 —— 那不是本路的读数（见报告 §4 的现场表）。
OWN_EDITS: tuple[tuple[str, str, str], ...] = (
    # B-1：OCR 例子
    ("B", "（`path` 填登记产生的扁平名）", ""),
    ("B", "（`path` 填登记产生的扁平名）", ""),
    ("B", "`<扁平名>`", "000001/paper.pdf"),
    ("B", "`<扁平名>`", "000001/paper.pdf"),
    # B 的逐字重复（为守住净额）
    ("B", "- 这一档**不收** `doc_id` / `line_range`（出处就是那条实验行），`kind` 写 `conjecture`；", ""),
    ("B", "**没有盖上这一版的签 ⇒ 替换被拒**（读数 `optimized_blocked` 给 `no_sign` / `sha_mismatch`）：先签后换，不许「先换了再补签」。同一份正文重送 V 会原样返回旧判词 —— 正文没变就别指望新签。", ""),
    # E-1 / E-2
    ("E", "取 numeric / exhaustive / formal", "只取 numeric / symbolic / exhaustive_search"),
    ("E", "跑一个实验脚本并登记一行 experiments（证据等级由凭据机械约束，不由脚本自报）",
     "跑一个实验脚本并登记一行 experiments（证据等级由凭据机械约束，不由脚本自报）；`method` 三档：numeric / symbolic / exhaustive_search"),
    ("E", "`run_experiment` 的便捷封装（脚本路径必填）",
     "`run_experiment` 的别名：参数面与它**同一份**（穷举证据也走 `method` / `exhaustive` / `certificate`）"),
    ("E", "（必填 claim、claim_key、script_path）；副作用 write_local；产出：dict",
     "（必填 claim、claim_key、script_path；可选 ?certificate、?design、?enumeration、?exhaustive、?for_question_id、?kind、?method、?params、?search_bound、?search_space、?sleep、?timeout）；副作用 write_local；产出：dict"),
    ("E", "（`method=\"numeric\"`、抽样、", "（`method` 为 numeric / symbolic / exhaustive_search 之一、抽样、"),
    ("E", "（数值实验）或 `E.run_script_experiment`（脚本）", "（数值 / 穷举 / 脚本共用这一个入口）"),
    # B 的 TB-4（policy 重复段；SKILLS_INDEX 保留完整两族表）
    ("B",
     "**E 的手稿分两族，读法不同**（业主 2026-11-08）：`manuscripts/E/e-proof-<实验号>.md` 是穷举档 —— "
     "`proof_text` 只原样收 `## 证明` 那一节的穷举论证（程序地址住实验行的 `code_path`、程序设计住 "
     "`observations[\"design\"]`，都不许再塞进 `proof_text`），没有 V 签照旧受控拒 "
     "（`proof_needs_third_party_signature`）。`manuscripts/E/e-num-<实验号>.md` 是普通数值档"
     "（`## 命题` + `## 数值结果`）—— 只从 `## 命题` 取命题、程序取 实验行的 `code_path`，"
     "`proof_text` 留空、`evidence_kind` 落 `cross_check`（等级 `strong_conjecture`），**不过 V**；"
     "`## 数值结果` 与别的节一个字都不录。这一档不收 `doc_id` / `line_range`（出处就是那条实验行），"
     "`kind` 写 `conjecture`；D 提交「有数值实验支持的强猜想」走的就是它。",
     ""),
    # F-1 / F-2
    ("F", "，依赖按四列写（依赖号 / 用途 / 位置 / 状态）", ""),
    ("F", "**用到的定义 / 概念也要写进依赖面**", ""),
    ("F", "写进 `## 依赖` 段，**一行一个 `stmt:` 号 + 一句「用在哪一步」**；", ""),
    ("F", "**引用的义务照旧**：引用了在册命题（定理 / 引理 / 猜想）一样要写进 `## 依赖` 段", ""),
    ("F", "**空表只在真的没用到任何在册定义时成立**", ""),
    ("F", "**自报的「proof 级」一律按凭据降级**（结构强制）：别指望\"我说我证了\"能算数。", ""),
    ("F", "`salvaged` 可以先不指：", "**命题级**的 `salvaged` 可以先不指："),
    ("F", "＋ `salvaged` 把旧证明", "＋ `salvaged`（**plan 级必填**）把旧证明"),
    ("F", "",
     "**plan 级 `difficulty` 仍必须给 `salvaged`**（`attack.abandon_plan` 缺 ⇒ `abandon_salvaged_missing`）；**不要用 `不再需要` 绕过**"),
    ("F", "",
     "**plan 级 `attack.abandon_plan(reason=\"difficulty\")` 仍必须给 `salvaged`**（缺 ⇒ `abandon_salvaged_missing`）；**不要用 `不再需要` 绕过**"),
)


def _norm(text: str) -> str:
    """折叠空白：提示词里一句可能跨行，`old`/`new` 的逐字比对按折叠后的形态做。"""
    return " ".join(text.split())


def _own_budget_problems(texts: dict[str, str]) -> tuple[list[str], int]:
    """本路改动的净额：new 必须在、old 必须不在；返回 (问题, 净增字数)。"""
    problems: list[str] = []
    delta = 0
    for role, old, new in OWN_EDITS:
        delta += len(new) - len(old)
        text = _norm(texts[role])
        if new and _norm(new) not in text:
            problems.append(f"{role}: 读不到本路的新句子 {new[:60]!r}")
        # 替换句里 `new` 可能包含 `old`（例如在旧句前加限定词）—— 那一档只查 new 在。
        if old and old not in new and _norm(old) in text:
            problems.append(f"{role}: 旧句子仍在 {old[:60]!r}")
    return problems, delta


def test_j_our_own_prompt_edits_do_not_grow(prompts) -> None:
    """j：本路自己的改动净增 ≤ 0（不是整份提示词的总字数 —— 那条树上有并行路在改共用段）。

    报告 §4 给整份的现场表（本路改前 213,579；当前树随另一条路上下浮动），
    这里只钉「这一改有没有让三角色的字变胖」这一件可归因的事。
    """
    texts, _sections, _reg, _ws = prompts
    problems, delta = _own_budget_problems(texts)
    assert problems == [], "；".join(problems)
    # 反真空：至少真的逐条比过；净额必须是负的（本路删的比加的多）。
    assert len(OWN_EDITS) >= 20, len(OWN_EDITS)
    assert delta <= 0, (
        f"本路自己的改动净增 {delta} 字（不是不增加）："
        f"{[(r, len(o), len(n)) for r, o, n in OWN_EDITS if len(n) > len(o)]}")
