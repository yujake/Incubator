# -*- coding: utf-8 -*-
"""判据：`conductor.summon` / `summon_many` 不给 `input_key` 时派生一个确定性键。

真机 2026-12-16（projects/my-research-6，t-000199）：M 调 `conductor.summon` 只给了
`target_role` + `task`，落库的 `tasks` 行 `input_key=""` ⇒ 收工门的内容级验收
（`reviewaccept` 的 `hops_have_readable_prompts`，数"成功的召唤"有没有 input_key）
报 blocker ⇒ 整趟 final_refused。形状路径（`agent_loop._summon_key`）早有兜底，
工具路径没有 —— 这次补上：工具与形状用同一个派生口径（action 为空、params 带 task）。
"""

from __future__ import annotations

from agentflow.tools import conductor_tools as CT


def test_summon_many_payload_derives_a_key_when_missing() -> None:
    payload = CT.summon_many_payload([{"target_role": "B", "task": "做一件事"}])
    got = payload["targets"][0]
    assert got["input_key"], "没给 input_key 时应当派生一个确定性键"
    assert got["input_key"] == CT._derived_input_key("做一件事", {}), got["input_key"]
    # 同一件活再派一次 ⇒ 同一个键（循环检测的"同一件事"）
    again = CT.summon_many_payload([{"target_role": "B", "task": "做一件事"}])
    assert again["targets"][0]["input_key"] == got["input_key"]
    # 给了就逐字保留，不覆盖调用方的键
    kept = CT.summon_many_payload(
        [{"target_role": "B", "task": "做一件事", "input_key": "k-1"}])
    assert kept["targets"][0]["input_key"] == "k-1"
