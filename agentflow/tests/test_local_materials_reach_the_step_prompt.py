# -*- coding: utf-8 -*-
"""决策 1：未收编本地材料 / E 程序目录由「每步 user 尾部现读」递给模型，system 不再有动态段。

## 为什么改（2026-12-16）

`LOCAL_MATERIALS` 曾是 system 里的动态段，但 `role_prompt_registry` 的闭包从
`facts["workspace_root"]` 取扫描根；生产路径喂进来的是 `split_facts` 之后的
`system_facts`，`workspace_root` 已被换成指路语（`promptstability.SYSTEM_PLACEHOLDERS`）
⇒ 真实工作区里 `source/paper.pdf` 明明在，system 里永远扫不到（探针
`temp/audit/prompt-efghvlm_probe_local.py`：`direct has bullet: True`、`split ... False`）。

修法：删 system 的 `LOCAL_MATERIALS` 段；在 `AgentLoop._prompt` 的每步 user 尾部用
真实 `workspace_root` + `role` 现读 `_pending_local_materials`（与 `_manuscript_block`
同形，空串不出块）。不新增 fact 键（`STEP_VOLATILE_FACTS` 15 / `OPENING_FACT_KEYS` 14
不变），也不进开场快照：收编之后「未收编材料=0」必须在下一拍消失、E 新落的程序必须在下一拍
看得见——这正是 M policy「未收编的本地材料 读数不再出现」那一句要求的活账。

## 判据（正控 + 反真空）

1. 真跑 M：工作区有 `source/x.pdf` + 空 `literature.json` ⇒ M 发出的 user 提示词首条含
   `- 未收编的本地材料` 与 `x.pdf`；system 的首条不含这个 bullet（policy 里那句
   「读数不再出现」不是读数本身）。
2. 反真空 A（位置）：同一份检查喂「把 bullet 从 user 删掉」/「把 bullet 塞回 system」的
   假提示词 ⇒ 必红；真跑里把 `workspace_reading_block` 打桩成空串 ⇒ 正控的 user 断言也红。
3. 反真空 B（旧 bug 回归）：直接 `AP.system_prompt(..., prompt_facts(...) 解包)` 与经
   `PSTAB.split_facts` 两条路都不得再出现这个 bullet —— 段已退役，不靠占位语碰运气。
4. E 的程序目录只在 user 尾部块：E 真跑的 user 首条含 `- 程序目录` 与最新程序名；
   M 的块里没有它；system 不出现 `- 程序目录`。
5. 现读：同一工作区把那份材料登记进 `literature` 之后，下一次 `_workspace_reading_block`
   不再有那条（不是开场冻死的快照）。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import agent_loop as AL
from agentflow import agent_prompts as AP
from agentflow import promptstability as PS
from agentflow.agent_loop import run_role
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry

from test_agent_loop import _wired

_BULLET = "\n- **未收编的本地材料**"
_PROGRAM_BULLET = "\n- **程序目录**"


def _m_script() -> dict[str, list[str]]:
    return {"M": [json.dumps({"final": "收工", "evidence": []}, ensure_ascii=False)]}


def _plant_source(ws: pathlib.Path, name: str = "x.pdf") -> None:
    (ws / "source").mkdir(parents=True, exist_ok=True)
    (ws / "source" / name).write_bytes(b"%PDF-1.4 probe\n")
    (ws / "data").mkdir(parents=True, exist_ok=True)
    (ws / "data" / "literature.json").write_text(
        json.dumps({"schema_version": 1, "rows": []}), encoding="utf-8")


def _problems(user_prompt: str, system_prompt: str) -> list[str]:
    """判据本体：本地材料 bullet 必须在 user、不得在 system（空列表 = 绿）。"""
    out: list[str] = []
    if _BULLET not in user_prompt:
        out.append("user 提示词里没有「未收编的本地材料」这条读数")
    if _BULLET in system_prompt:
        out.append("system 提示词里还留着「未收编的本地材料」动态段")
    return out


def test_workspace_reading_reaches_the_step_prompt_but_not_the_system(
        tmp_path: pathlib.Path) -> None:
    """正控：真跑 M，user 首条有读数，system 首条没有。"""
    st2, cond, reg, gws, ws = _wired(tmp_path, _m_script(), max_steps=2)
    _plant_source(ws)
    sid = "t-local-materials"
    run = run_role("M", "看一眼工作区里有没有没收编的材料", store=st2, registry=reg,
                   conductor=cond,
                   seam=LlmSeam(role="M", session_root=ws, gateway=gws["M"], sid=sid),
                   workspace_root=str(ws), sid=sid, from_env=False)
    assert run.stop_reason == "final", run.to_dict()
    gateway = gws["M"]
    assert gateway.prompts and gateway.systems, (gateway.prompts, gateway.systems)
    assert _problems(gateway.prompts[0], gateway.systems[0]) == [], (
        "正控不成立：" + repr(_problems(gateway.prompts[0], gateway.systems[0])))
    assert "x.pdf" in gateway.prompts[0], gateway.prompts[0][-800:]
    assert AP.WORKSPACE_READING_HEADER in gateway.prompts[0], gateway.prompts[0][-800:]


def test_deleting_or_moving_the_bullet_turns_the_check_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空 A：把 bullet 从 user 删掉 / 塞回 system ⇒ 同一检查必红；真跑打桩成空串也红。"""
    good_user = "【工作区读数（每步现读，不是记忆）】\n- **未收编的本地材料**：`source/` 1 份未入编（例：x.pdf）\n"
    good_system = "system 里没有这一段"
    assert _problems(good_user, good_system) == [], "夹具前提：好的那一对应当先绿"
    assert _problems("user 里没有那段", good_system), "删掉 user 的 bullet 之后还绿 ⇒ 判据无牙"
    moved = good_system + "\n" + good_user
    assert _problems("user 里没有那段", moved), "塞回 system 之后还绿 ⇒ 判据没在查 system"

    # 真跑：把每步读数打桩成空串 ⇒ 正控的 user 断言必红（证明它量的是这一条路，不是空气）。
    st, cond, reg, gws, ws = _wired(tmp_path / "patched", _m_script(), max_steps=2)
    _plant_source(ws)
    monkeypatch.setattr(AP, "workspace_reading_block", lambda *a, **k: "")
    sid = "t-local-patched"
    run = run_role("M", "看一眼工作区", store=st, registry=reg, conductor=cond,
                   seam=LlmSeam(role="M", session_root=ws, gateway=gws["M"], sid=sid),
                   workspace_root=str(ws), sid=sid, from_env=False)
    assert run.stop_reason == "final", run.to_dict()
    assert _problems(gws["M"].prompts[0], gws["M"].systems[0]), (
        "把读数打桩成空串之后仍然判绿 ⇒ 正控是空转")


def test_the_old_real_render_paths_no_longer_put_it_in_the_system(
        tmp_path: pathlib.Path) -> None:
    """反真空 B：旧 bug 的两条渲染路（direct / split）都不再出现这个 bullet。"""
    ws = tmp_path / "ws"
    Store(ws).init()
    _plant_source(ws)
    reg = build_registry(store=Store(ws), workspace_root=ws).registry
    facts = AP.prompt_facts(task="看一眼工作区", workspace_root=str(ws))
    facts.pop("selfheal", None)
    system_facts, _moved = PS.split_facts(facts)
    direct = AP.system_prompt("M", registry=reg, **facts)
    split = AP.system_prompt("M", registry=reg, **system_facts)
    assert _BULLET not in direct, "直接传真实根的 system 里还有动态段 ⇒ 段没退役"
    assert _BULLET not in split, "生产 split 路的 system 里还有动态段"
    # 反真空：读数本体仍在（不是把函数删了）；它在 user 尾部块里。
    block = AP.workspace_reading_block(str(ws), "M")
    assert _BULLET in block and "x.pdf" in block, block


def test_e_program_dir_is_in_the_step_prompt_only(tmp_path: pathlib.Path) -> None:
    """E 的程序目录只在 user 尾部块；M 的块里没有；system 不含该 bullet。"""
    st, cond, reg, gws, ws = _wired(
        tmp_path, {"E": [json.dumps({"final": "好"}, ensure_ascii=False)]}, max_steps=2)
    (ws / "code" / "exp").mkdir(parents=True, exist_ok=True)
    (ws / "code" / "exp" / "exp-000001.py").write_text("print(1)\n", encoding="utf-8")
    sid = "t-program-dir"
    run = run_role("E", "核验这条实验", store=st, registry=reg, conductor=cond,
                   seam=LlmSeam(role="E", session_root=ws, gateway=gws["E"], sid=sid),
                   workspace_root=str(ws), sid=sid, from_env=False)
    assert run.stop_reason == "final", run.to_dict()
    prompt, system = gws["E"].prompts[0], gws["E"].systems[0]
    assert _PROGRAM_BULLET in prompt and "exp-000001.py" in prompt, prompt[-1000:]
    assert _PROGRAM_BULLET not in system, "system 里还出现程序目录动态段"
    # 同一工作区 M 的块不含程序目录（受众不变：只给 E）。
    m_block = AP.workspace_reading_block(str(ws), "M")
    assert _PROGRAM_BULLET not in m_block, m_block


def test_the_reading_is_live_and_disappears_after_ingest(tmp_path: pathlib.Path) -> None:
    """现读：登记进 literature 之后下一次读数里那条消失（不是开场冻死的快照）。"""
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    _plant_source(ws, "paper.pdf")
    reg = build_registry(store=st, workspace_root=ws).registry
    loop = AL.AgentLoop(role="M", session_root=ws, registry=reg, seam=None,
                        workspace_root=str(ws), store=st)
    before = loop._workspace_reading_block()
    assert _BULLET in before and "paper.pdf" in before, before
    (ws / "data" / "literature.json").write_text(json.dumps({
        "schema_version": 1,
        "rows": [{"lit_id": "lit-1", "title": "paper", "path": "source/paper.pdf"}],
    }, ensure_ascii=False), encoding="utf-8")
    after = loop._workspace_reading_block()
    assert _BULLET not in after, after
