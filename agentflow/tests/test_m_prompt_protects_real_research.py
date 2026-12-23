"""M 提示词必须说清：不可为清 pending 轻举妄动；不得终止真研究；只有重复劳动可放弃；算力充足，不要怕多开子智能体。

用户 2026-12-23 下午明确担心 M 会为减少 pending 项而随便放弃任务。本条锁渲染后的 M prompt：
- 旧导向（边角概念/旧证据/凑数项 ⇒ 优先放弃）必须消失；
- 新四句必须逐字出现（空白归一后比对，避免换行影响）；
- 原工具纪律（adopt_claim / closing can_close / machine_pass）仍在。
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import agent_prompts as AP  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402


def _flat(text: str) -> str:
    return "".join(str(text or "").split())


def test_m_prompt_protects_real_research_and_encourages_subagents() -> None:
    prompt = AP.system_prompt("M", registry=build_registry().registry)
    flat = _flat(prompt)
    for needle in (
        "pending 多不是坏读数",
        "不可轻举妄动；不得终止真研究",
        "能放弃/撤销的只有重复劳动",
        "算力充足，不要害怕多开子智能体",
        "未决命题、开放方向、未完成证明、探索性计划/实验",
        "pending 里若是真研究，必须继续/交接并如实报告，不许靠放弃来清零",
        "同角色不同 `instance`，同表写集放不同波",
    ):
        assert _flat(needle) in flat, f"M prompt 缺这半句：{needle!r}"
    for bad in (
        "边角概念、旧证据、论文未引用的旧稿、凑数项 ⇒ 优先放弃",
        "优先放弃：命题/概念派 B",
    ):
        assert _flat(bad) not in flat, f"M prompt 还留着鼓励清 pending 的旧导向：{bad!r}"
    # 原工具纪律不能被这次重写冲掉。
    for keep in ("adopt_claim", "can_close=true", "machine_pass=true", "void_items"):
        assert keep in prompt, f"M prompt 缺原工具纪律锚点：{keep!r}"
