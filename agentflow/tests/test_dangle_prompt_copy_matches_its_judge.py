# -*- coding: utf-8 -*-
"""判据（DANGLE 文案侧）：六条悬空指令的文案与真身对得上。

## 用法（COL2 合稿路）

先把 `temp/dangle/patch_copy.py --check` 的 16 条替换落进 `specs/*` / `agent_skills.py` /
`agent_prompts.py`（并抬 p313 版本连带），再把本文件放进 `tests/`。在那之前它会红 ——
这正是"先红后绿"的红端，不是回归。

## 六条与真身的对应

| # | 文案改成 | 真身（判据指向的东西） | 反真空 |
|---|---|---|---|
| ① | 默认路径 + 直登读数 | `readings.literature_intake`（`litstage.intake_provenance`） | 塞回「不许跳过建候选」⇒ 红 |
| ② | 建议换规范术语 | `all_rejected_topics` / `rejection_reasons`（`closing.py` 现算；旧 `no_result_repeated_topics` 随 `no_results` 撤档退场） | 塞回「必须换规范术语」⇒ 红 |
| ③ | 开稿是框架、洗是 B；纪律不是闸 | `stage_two.washed_count` / `unwashed` / `statements_unoptimized` | 塞回「不许把先攒着当排期」⇒ 红 |
| ④ | 模型面删 `?sleep` | 声明仍在 + `capabilities.PARAM_SEAMS`（只服务夹具） | 在渲染行塞回 `?sleep` ⇒ 红 |
| ⑤ | 回执建议写 | `literature_pending` 第八格（blocker） | 塞回「回执里必须写」⇒ 红 |
| ⑥ | 可以回一句（建议） | `checked=false` + `reason=bad_manuscript_path` | 塞回「先回一句」⇒ 红 |

零模型调用、零网络。
"""
from __future__ import annotations

from agentflow import agent_prompts as AP
from agentflow import agent_skills as AS
from agentflow import capabilities as C
from agentflow.tools import build_registry

TASK = "把这条链路走一遍"


def _manual(role: str) -> str:
    return "\n".join(str(getattr(s, f)) for s in AS.CATALOG.get(role, ())
                     for f in ("slug", "title", "summary", "when", "body"))


def _texts() -> dict[str, str]:
    reg = build_registry().registry
    prompts = {r: AP.system_prompt(r, registry=reg, task=TASK) for r in ("A", "B", "V")}
    return {"A": prompts["A"], "B": prompts["B"], "V": prompts["V"],
            "A-manual": _manual("A"), "V-manual": _manual("V"),
            "A-index": AS.index_block("A")}


def _p1(t: dict[str, str]) -> list[str]:
    bad = []
    for where, body in t.items():
        for needle in ("不许跳过建候选", "顺序不许换"):
            if needle in body:
                bad.append(f"① {where}: 还写着「{needle}」（没有闸）")
    if "literature_intake" not in t["A"]:
        bad.append("① A 的题面没指向 `readings.literature_intake`")
    if "direct_without_fulltext" not in t["A"]:
        bad.append("① A 的题面没点出 `direct_without_fulltext`")
    return bad


def _p2(t: dict[str, str]) -> list[str]:
    bad = []
    for where in ("A", "A-manual", "A-index"):
        if "必须换规范术语" in t[where]:
            bad.append(f"② {where}: 还写着「必须换规范术语」（只有读数、没有闸）")
        if "换规范术语再查一次" not in t[where] and "换规范术语重查一次" not in t[where]:
            bad.append(f"② {where}: 丢了「换规范术语再查一次」这个锚")
    # 2026-11-29：`no_result_repeated_topics` 随 `no_results` 撤档一起退场（那一格
    # 读的是"同一 topic 在 no_results 之后又原样提交"—— 新词表下没有 no_results 行，
    # 这条读数不再有对象）。现在真身是收工门给的两格：`all_rejected_topics` 与
    # `rejection_reasons`（`closing.py` 现算；A 的手册已按新口径写）。
    if "all_rejected_topics" not in t["A"]:
        bad.append("② A 的题面没指向 `all_rejected_topics`")
    if "all_rejected_topics" not in t["A-manual"]:
        bad.append("② A 的手册没指向 `all_rejected_topics`")
    return bad


def _p3(t: dict[str, str]) -> list[str]:
    bad = []
    for needle in ("当场开稿洗", "不许把「先攒着最后一起洗」"):
        if needle in t["B"]:
            bad.append(f"③ B: 还写着「{needle}」（没有闸）")
    for needle in ("washed_count", "statements_unoptimized"):
        if needle not in t["B"]:
            bad.append(f"③ B: 没指向读数 `{needle}`")
    for anchor in ("stage_two.unwashed", "own.open_polish_copy", "不必等 M 派", "own.run_once"):
        if anchor not in t["B"]:
            bad.append(f"③ B: 丢了锚 `{anchor}`（`test_b_stage_two_self_drives` 要求同一行）")
    return bad


def _p4(line: str, declared: dict) -> list[str]:
    bad = []
    if "?sleep" in line:
        bad.append("④ E 的动作面仍广告 `?sleep`（实现刻意不收）")
    if "sleep" not in declared:
        bad.append("④ 声明里把 `sleep` 删了（替身夹具那条路断了）")
    return bad


def _p5(t: dict[str, str]) -> list[str]:
    bad = []
    for where in ("A", "A-manual"):
        if "回执里必须写" in t[where]:
            bad.append(f"⑤ {where}: 还写着「回执里必须写」（没有判据）")
        if "还剩几条待裁" not in t[where]:
            bad.append(f"⑤ {where}: 丢了「还剩几条待裁」（ASEARCH 的锚）")
    if "literature_pending" not in t["A"]:
        bad.append("⑤ A 的题面没点名真闸 `literature_pending`")
    if "回执里**建议**写" not in t["A-manual"]:
        bad.append("⑤ A 的手册没把「必须」改成「建议」")
    return bad


def _p6(t: dict[str, str]) -> list[str]:
    bad = []
    for where in ("V", "V-manual"):
        if "先回一句「这不是手稿」" in t[where]:
            bad.append(f"⑥ {where}: 还写着「先回一句…」（软建议被写成硬要求）")
        if "这不是手稿" not in t[where]:
            bad.append(f"⑥ {where}: 丢了「这不是手稿」这个锚")
    for needle in ("bad_manuscript_path", "checked=false", "不要重试同一个路径"):
        if needle not in t["V"]:
            bad.append(f"⑥ V 的题面缺 `{needle}`")
    if "建议，不是判据" not in t["V-manual"]:
        bad.append("⑥ V 的手册没把「先回一句」改成建议")
    return bad


def _line_and_declared():
    line = next(x for x in AP.actions_lines("E") if x.startswith("- run_experiment："))
    spec = C.find_action("E", "run_experiment")
    return line, (spec.params or {}).get("properties") or {}


def test_all_six_copy_items_match_their_judges() -> None:
    t = _texts()
    bad = _p1(t) + _p2(t) + _p3(t) + _p5(t) + _p6(t) + _p4(*_line_and_declared())
    assert not bad, "\n".join(bad)


def _anti(problems: list[str], label: str) -> None:
    assert problems, f"反真空失效：{label} 塞回改前逐字之后仍然绿"


def test_anti_vacuum_each_old_sentence_turns_its_own_criterion_red() -> None:
    t = _texts()
    poisoned = dict(t)
    for where in ("A",):
        poisoned[where] += "\n顺序不许换、也不许跳过建候选。\n"
    _anti(_p1(poisoned), "①")

    poisoned = dict(t)
    for where in ("A", "A-manual", "A-index"):
        poisoned[where] += "\n`no_results` 之后必须换规范术语再查一次。\n"
    _anti(_p2(poisoned), "②")

    poisoned = dict(t)
    poisoned["B"] += "\n不许把「先攒着最后一起洗」当排期。\n"
    _anti(_p3(poisoned), "③")

    line, declared = _line_and_declared()
    _anti(_p4(line + "?sleep", declared), "④")
    # 声明也不许删（替身夹具那条路会断）：把 sleep 从声明面摘掉 ⇒ 同一判据的第二半必须红。
    _anti(_p4(line, {k: v for k, v in declared.items() if k != "sleep"}), "④-删除声明")

    poisoned = dict(t)
    for where in ("A", "A-manual"):
        poisoned[where] += "\n交给召唤方的回执里必须写「还剩几条待裁」。\n"
    _anti(_p5(poisoned), "⑤")

    poisoned = dict(t)
    for where in ("V", "V-manual"):
        poisoned[where] += "\n**先回一句「这不是手稿」**。\n"
    _anti(_p6(poisoned), "⑥")
