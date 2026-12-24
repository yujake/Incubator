# -*- coding: utf-8 -*-
"""FIX27 收口判据：`-k "na or lean or load_bearing"` 那 27 条红逐类修完之后，"改后
必须长成这样"的清单（a / b / c / d 四组，含反真空）。

## 这份文件与那 27 条判据的关系

那 27 条是判据，不是本文件的复制品：它们继续守着各自的读数。本文件守的是
「这次修法的落点还在、而且换回旧形态会红」—— 因为 27 条里有 13 条的红是
"旧期望跟不上本批别的修路改出来的新实现"，只把断言改成新口径不够：还要钉住
（a）改后真的绿、（b）把产品口径改回旧形态真的红。

| 组 | 条数 | 判什么 |
|---|---:|---|
| a | 8 | 七类各一条 + 关档扫描面一条：改后的读数（贴 nodeid 见报告 §3） |
| b | 3 | 反真空：撤掉共用段关档替换 ⇒ 关档重漏 L；把 `load_bearing` 改回 `pass` ⇒ C9/C10 的负控红；逐行摘掉一个自清落点自己的重载口 ⇒ 那一行（及它的调用方）立刻变红 |
| c | 1 | 断言强度：`authoritative_failure_problems` 的每一条都必须还能咬（七向） |
| d | 1 | 冻结快照那 8 份产物逐份 sha 与最近一次统一重钉（`p344` 版）相同 |

## 零模型 / 不写工作区

除 d 之外全部只读代码与本地开关；缓存那一条读的是已经落盘的读数文件，并把
摘要按同一档重算一遍（`test_prompt_cache_warm` 的两个 helper，本文件不抄第二份）。
"""
from __future__ import annotations

import ast
import hashlib
import json
import pathlib
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import leanscope as LS
from agentflow import schema as S
from agentflow import settings as SET
from agentflow import shared_policy as SP
from agentflow.tools import build_registry

from conftest import restore_lean_baseline

import test_lean_state_does_not_leak_between_tests as LEAK
import test_lit_pending_names_its_table as LIT
import test_model_face_has_no_impl_names as FACE
import test_prompt_cache_warm as WARM
import test_secretary_prompt_alignment as SEC

REPO = pathlib.Path(__file__).resolve().parents[1]

#: 角色名 `L` 的记号（与两份隔离判据同一条口径：ASCII 词边界，`Lean` / `ALL` 不算）。
ROLE_NAME = re.compile(r"(?<![A-Za-z0-9_])L(?![A-Za-z0-9_])")

#: 判据 d 钉住的八份冻结产物：`rel -> (mtime_ns, sha256)`。
#:
#: 这一条钉的是「收口之后不许再动」。历史（两行都要留着，读的人要知道这张表被钉过几次）：
#: 本路开工时钉的是「开工那一刻」的读数（证明"那 5 条冻结快照红不是本路改的"）；lead
#: 收口时统一重冻（抬 p343、重算摘要、重生成 ROLE-GUIDE / ROLE-SPECS、重冻两份 golden）
#: ⇒ 第一次按收口时的 sha 重钉。2026-11-29 又抬到 `p344` 并重冻了两份 golden（现 sha
#: 见下）⇒ 两份 golden 的 pin 再重钉一次（其余六份未动）。2026-12-09 p368 收口：两份
#: golden 按现值重冻（`table.delete` 能力段 + V 手册那一句 + 版本行）、契约基线补了 4 条
#: `contract_amendments` ⇒ 这三份的 pin 按现值重钉（其余五份未动）。2026-12-09 p369 期：189a501a /
#: b2352d21 给 `verify.verify_proof` 的 kind / reason 词表加了 sha_in_flight / sign_claimed /
#: statement_scope_retracted，tool golden 的 `returns` 是现拼的 ⇒ 仅这一格过期，tool golden 按
#: 现值重冻、本表那一格跟着重钉（agent / warm 两份未动）。重钉之后语义不变：这八份
#: 冻结产物在收口那一刻是这一版，之后任何人再动它们（哪怕只是重跑一次 `--write`）都必须
#: 在这里留一条新读数 —— 冻结面只许由人统一重钉，不许被某条路顺手改掉。
#: 断言只钉 sha256：内容变了才是"被动过"的硬读数；`mtime_ns` 只作证据留在报告里
#: （不参与断言 —— 一次 `git checkout` 就会把 mtime 改成检出时刻，拿它做判据会在别人的
#: 干净检出上假红）。
#: 2026-12-10 p371：`agent_f/core.py` 的计划归属读数改按实例级绝对编码（业主口径
#: 「所有说绝对编码的地方都不是任务号，而应该是实例级绝对编码」）⇒ 官方 `--write`
#: 重冻 `f_prompt_literals.json`（3622 → 3636 条），这一格按现值重钉（其余七份未动）。
#: 2026-12-10 p371 收口（同一晚的第二笔）：两份 golden 与契约基线一起按现值重钉 ——
#: agent 面只差 11 条提示词的版本行（p369 → p371）、tool 面只差三格 `doc.*` 的
#: `returns` 声明（mapping_cells / build_document / register_dependency 的归属与
#: evidence_status 格）、契约基线补了那几格的 `contract_amendments` ⇒ 这三份的 pin
#: 重钉（其余五份未动，`f_prompt_literals.json` 上一笔已钉）。
#: 2026-12-10 收口第 163 号（第一笔：修闸）：重冻闸从"版本号相同就拒"改成
#: "渲染后的模型面变了才拒"（`refreeze()` 比对 `model_surface`，见该文件 docstring）
#: ⇒ 判据文件多两格（`model_surface` / `refreeze_reason`），这一格的 pin 按现值重钉
#: （其余七份未动；`f_prompt_literals.json` 的重冻在下一笔，它的 pin 那时跟着改）。
#: 2026-12-10 收口第 163 号（第二笔：重冻）：按修好的正路重冻 `f_prompt_literals.json`
#: （3636 → 3638 条：`83ccae35` 在 F 写路的返回 dict 里加了 `instance_code` 与一个
#: 空串缺省，渲染面逐角色没变 ⇒ `reason=not_model_facing`，版本仍 p371），
#: 这一格的 pin 按现值重钉（其余七份未动）。
#: 2026-12-10 p372：M 的手册补一句「修订要 reuse 原作者那一支实例」⇒ 官方 `--write`
#: 重冻两份：（a）`tests/fixtures/f_prompt_literals.json` 仍 3638 条，记 p372 与新
#: `model_surface`（`reason=version_bumped`）；（b）`tests/golden/agent_surface_snapshot.json`
#: 十一格版本行各一行 + M 的 SKILLS_INDEX 多一句。这两格的 pin 按现值重钉
#: （其余六份未动）。
#: 2026-12-11 p373：一次抬格两格（H 的 `review.report` 可选参来自 d15bb4a5；G 的
#: 广告收窄来自本笔）⇒ 官方 `--write` 重冻 `agent_surface_snapshot.json`（11 格版本行
#: + G 那一行 + H 的 tools_lines）与 `tests/fixtures/f_prompt_literals.json`
#: （仍 3638 条，记 p373 与新 `model_surface`，`reason=version_bumped`）；tool golden 与
#: 契约基线经 d15bb4a5 已重冻、本笔复跑 `--write` 报 `[same]` ⇒ 只重钉那两格，其余六份未动。
#: 2026-12-11（判据修，R9）：`tests/test_agent_surface_snapshot.py` 的 `_snapshot` 现在显式
#: 钉 Lean 开档并 `reset_toolchain_readings()`（全量串跑时前面某条关档用例把 `_lean_switch`
#: 的 lru_cache 留成 False ⇒ 11 条提示词全换成关档措辞、快照整面红；单跑不复现）。尺子本身
#: 改了 ⇒ 本表那一格按现值重钉；其余七份未动。
#: 2026-12-11 p374：一次抬四格（C 的自写档 / D 的 kind / G 的依赖要求 / M 的 ⑤看）⇒ 官方
#: `--write` 重冻两份：（a）`tests/golden/agent_surface_snapshot.json`（11 格版本行 + C 的
#: 动作表）；tool golden 报 `[same]`；（b）`tests/fixtures/f_prompt_literals.json` 条目逐条未变
#: （仍 3638 条、total_bytes 不变 —— 它冻的是 `agent_f/core.py`，这四处的文件都不在其中），
#: 只换 `prompt_version` 与 `model_surface` 两格（`reason=version_bumped`）。这两格的 pin
#: 按现值重钉（其余六份未动）。
#: 2026-12-11 p376：一次抬格只换 L 那一格（L 手册的 `unknown` 三档原因改写；E 的
#: 「程序目录」清单是动态段、摘要夹具渲染为空，`_FROZEN_PROMPT_DIGESTS["E"]` 未动）⇒
#: 官方 `--write` 重冻两份：（a）`tests/golden/agent_surface_snapshot.json`（11 格版本行
#: + L 那 5 行）；tool golden 报 `[same]`；（b）`tests/fixtures/f_prompt_literals.json`
#: 条目逐条未变（仍 3638 条、total_bytes 不变 —— 它冻的是 `agent_f/core.py`，这三项
#: 都不在那份文件里），只换 `prompt_version` 与 `model_surface` 两格
#: （`reason=version_bumped`）。这两格的 pin 按现值重钉（其余六份未动）。
#: 2026-12-13 p377：`b2142d88` 的 manuscripts.adopt_claim 进 B/E/F 工具行 ⇒ 按官方
#: `--write` 抬版重冻 `agent_surface_snapshot.json`（11 格版本行）与
#: `f_prompt_literals.json`（仍 3640 条，只换 prompt_version / model_surface，
#: `reason=version_bumped`）；那一笔此前已重冻两份 golden 与契约基线、却没重钉本表 ⇒
#: 本笔把四格按现值重钉（agent / tool golden、契约基线、f_prompt_literals；
#: 其余四份未动）。重钉之后语义不变：这八份冻结产物在这一刻是这一版。
#: 2026-12-15 p378 / p379（G↔H 审稿环 `ecab2fdf` + G 的环境教法 `64718ea0`，并线收口）：
#: 按官方 `--write` 重冻 agent golden、tool golden（随另一路的 declaration 修复）与
#: `f_prompt_literals.json`（仍 3640 条，只换 prompt_version / model_surface）；
#: 本表按现值重钉这三格（其余五份未动）。warm 两档按 p379 真跑，`_VERSION_ARTIFACTS`
#: 的 prompt_cache_warm 一格按现值重钉；重钉之后这八份仍是收口那一刻的这一版。
#: 2026-12-15 p380 / p381（H 的审稿声明改由 G 派，`057c86bf` / `1119cd93`）：`1179e5e2`
#: 按官方 `--write` 重冻了 `agent_surface_snapshot.json` 与 `f_prompt_literals.json`
#: （仍 3640 条，只换 prompt_version / model_surface），warm 两档按 p381 重落；那一笔
#: 动了两份冻结产物与 warm，却没同步本表与 `_VERSION_ARTIFACTS` ⇒ 本笔按现值补钉：
#: 本表重钉 agent golden 与 f_prompt_literals 两格（其余六份未动），
#: `_VERSION_ARTIFACTS` 重钉 agent golden 与 prompt_cache_warm 两格（tool golden 未动）。
#: 不重新重冻：官方 `refreeze_goldens.py` 复跑两份 golden 都报 `[same]`，产物已在 p381。
#: 2026-12-16 p387（Lean 逐步对照表落 `out/formal-logs/`：specs/l.py 两处路径文案 + 文档同批）：按官方
#: `--write` 重冻 `agent_surface_snapshot.json`（11 格版本行）与 `f_prompt_literals.json`（3640 条，
#: 只换 prompt_version / model_surface，reason=version_bumped）；tool golden 未动（工具声明没改）、
#: 契约基线未动 ⇒ 本表重钉 agent golden 与 f_prompt_literals 两格（其余六份未动）。
#: 2026-12-18 p396（G 排版/H 美观/F+E example/动作指针 + L5/L6 policy 与单表整合）：
#: 按官方 `refreeze_goldens.py --write` 重冻 agent golden 与 tool golden
#: （tool golden 因 L6 摘 `doc.proof_manuscripts_table`：130→129、G 56→55、声明少一件），
#: 并按 `test_the_f_prompt_literals_are_frozen.py --write` 重冻 `f_prompt_literals.json`
#: （3680 条，只换 prompt_version p395→p396 / model_surface 等，reason=version_bumped）。
#: 同时 `tool_declaration_baseline.json` 做了契约记账（L6 摘 `doc.proof_manuscripts_table`：n_tools 130→129、
#: 移出 declarations/added、记入 removed、清其 amendment；L4 `attack.step.params` 的 product 现值重记）
#: ⇒ 该格也按现值重钉。本表按现值重钉这四格（其余四份未动）。
#: 2026-12-18 p397（全量收口后 3 处提示词面修正：H 声明去 `doc.write_mapping` 字样、D 指针去两条、E example
#: 段压缩）：按官方 `refreeze_goldens.py --write` 只重冻 agent golden（tool golden 报 `[same]`，未动），
#: `f_prompt_literals.json` 按 `--write` 重冻（3680 条，version_bumped）；本表重钉 agent golden 与
#: f_prompt_literals 两格（tool golden / tool_declaration_baseline 及其余四份未动）。
#: 2026-12-18 p398（B 概念/定义良定义证明教法：新增 B 手册 + ACTION_SKILL_POINTERS 四条 + optimize/open_polish/register
#: 同步）：按官方 `refreeze_goldens.py --write` 只重冻 agent golden（tool golden 报 `[same]`，未动），
#: `f_prompt_literals.json` 按 `--write` 重冻（3680 条，version_bumped，F 正文未动）；本表重钉 agent golden 与
#: f_prompt_literals 两格（tool golden / tool_declaration_baseline 及其余四份未动）。
#: 2026-12-20 V 审稿 proof_no 完全退场：`verify.verify_proof` 参数面删 `proof_no`
#: + V 提示词/手册同步（签文件也不写、继承不改写）；按官方 `refreeze_goldens.py --write`
#: 重冻 agent/tool golden 与 F 字面冻结面（p400→p401：V 审稿 proof_no 退场），prompt_cache_warm 两档重跑（关/开），并把 `verify.verify_proof`
#: params/returns 的契约演进重记进 tool_declaration_baseline 的 contract_amendments；
#: 本表按现值重钉 agent/tool golden 与 tool_declaration_baseline 三格（f_prompt_literals 未动）。
FROZEN_PINS: dict[str, tuple[int, str]] = {
    "tests/golden/agent_surface_snapshot.json": (
            1798007529494691200,
           "f62a304a48063ba6107398405f305ce5aa02c19f9a6bcb976a82e08b86022594"),
    "tests/golden/tool_surface_snapshot.json": (
            1797969288919526400,
           "09fcbf2c3052768999316f65c780ce2134fefb3176ae6a48121f0c44e933d8b4"),
    "tests/fixtures/tool_declaration_baseline.json": (
            1797968450382334800,
           "e51b9a07bb0e9fa9ae31253acd44ba5620191922477f1e31eca53c59c4d867fb"),
    "tests/fixtures/f_prompt_literals.json": (
            1798007544934875000,
           "e267354efda1f2ad4c0314b284d7bc766b84ad3f24e140aa6915e4af76a55025"),
    "tests/test_agent_surface_snapshot.py": (
        1797131895344693600,
        "3e789d423a44c8a75829b7652acff6fc844e08b8b8dc2a2af67b4bf160f2585b"),
    "tests/test_tool_surface_snapshot.py": (
        1797131913473757800,
        "751ae9637a05b13495bdea18f06381f8b2b7081d1d40b684a0923af759505454"),
    "tests/test_tool_descriptions_are_compressed.py": (
        1797131913399291600,
        "0628f19499f0a8d269bf36d3da89379afc89078ab4cff2545ac409a1cd73b519"),
    "tests/test_the_f_prompt_literals_are_frozen.py": (
        1797131912166987800,
        "444c8bd5171850fc9afbdf45ae7a6a09cb56c6f211b7290fea7a8f78391b9493"),
}


def _registry():
    return build_registry().registry


def _sha(rel: str) -> str:
    return hashlib.sha256((REPO / rel).read_bytes()).hexdigest()


# ============================================================ a) 七类各一条 + 扫描面
def test_a_task_signature_old_positional_call_is_gone_and_new_form_works() -> None:
    """a-1 `Task.__init__` 签名（6 条红的根因）：`stopctl` 不再把整行 dict 当 `task_id`。

    改前：`block_remaining_tasks` 里 `S.Task(patch)`（`patch` 是 dict）⇒
    `TypeError: Task.__init__() missing 2 required positional arguments: 'role' and 'action'`。
    改后：与 `conductor.py` 各处同一写法（只传 Task 认得的键）。这条判两半：
    旧写法必须抛（证明这确实是个真 bug，不是"测试写错了"）、新写法必须能建出
    一行且三格按 patch 落。
    """
    source = (REPO / "src" / "agentflow" / "stopctl.py").read_text(encoding="utf-8")
    # 扫的是调用形态，不是注释里提到它：`tx.upsert("tasks", S.Task(patch)` 就是改前那一行。
    assert 'tx.upsert("tasks", S.Task(patch)' not in source, (
        "旧写法又回来了：整行 dict 被当成 task_id")
    assert "S.Task.__dataclass_fields__" in source, "新写法（只传 Task 认得的键）不见了"

    row = {"task_id": "t-0001", "role": "D", "action": "survey",
           "status": "block", "kind": "delegation", "expects": "work",
           "item_state": "block",
           "detail": "优雅停止（user_stop）：这活停在这里、没做完"}
    with pytest.raises(TypeError):
        S.Task(row)                       # 旧形态：一条真 bug
    built = S.Task(**{k: v for k, v in row.items() if k in S.Task.__dataclass_fields__})
    built.validate()
    assert (built.task_id, built.role, built.action, built.status) == (
        "t-0001", "D", "survey", "block"), built


def test_a_off_tier_renders_zero_l_for_every_visible_role(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """a-2 L 隔离（9 条红的根因）：关档下每一份可见提示词里 `L` 与 `formal.` 都是 0 次。

    改前：共用段 `children` 那条的举例写着「C 的父可能是 B / D / F / G / L」、
    F 的动作摘要写着「`formal` 归 L」⇒ 10 个角色各 2~3 处。改后：这两处只在关档
    被 `_apply_no_lean_variant` 换掉（声明层一个字不改；开档由
    `test_fixmguide_…` 与 `test_shared_policy_blocks_are_rendered_once` 逐字钉住）。
    """
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "0")
    AP.reset_toolchain_readings()
    try:
        assert AP._lean_switch()[0] is False, "R9：关档没钉住"
        registry = _registry()
        roles = LS.visible_roles(tuple(S.ROLES) + (S.CONDUCTOR_ROLE,))
        assert "L" not in roles, sorted(roles)
        texts = {role: AP.system_prompt(role, registry=registry) for role in roles}
        dirty = {role: (len(ROLE_NAME.findall(text)), text.count("formal."))
                 for role, text in texts.items()
                 if ROLE_NAME.findall(text) or "formal." in text}
        assert not dirty, f"关档下仍有角色在提示词里点名 L / formal.：{dirty}"
        # 反真空：提示词本身不是空的（否则上一条是"扫描面坏了"）
        assert sum(len(text) for text in texts.values()) > 20000, "关档下提示词被清空了"
    finally:
        restore_lean_baseline(monkeypatch)


def test_a_policy_boundary_sentence_is_the_current_one() -> None:
    """a-3 政策句（2 条红）：M 的派活文案不禁止洗，但「边界是 V 签」两层意思都还在。

    走 `test_lit_pending_names_its_table` 的 `_forbid_problems`（同一份实现，不抄第二份）：
    真身必须绿；把旧禁令塞回 ⇒ 必红；把现行边界整句删掉 ⇒ 必红。
    """
    spec_text = LIT.M_SPEC.read_text(encoding="utf-8")
    body = LIT._m_handbook_body()
    assert LIT._forbid_problems(spec_text, body) == []
    for needle in ("界线是 V 签不是洗不洗", "优化仍要重拿 V 签盖这一版"):
        assert needle in spec_text, f"policy 里读不到现行的边界句：{needle}"
    for banned in ("不要让 B 去润色", "不处理、不润色", "禁止洗稿", "不许洗稿"):
        assert banned not in f"{spec_text}\n{body}", f"旧禁令又回来了：{banned}"
    assert LIT._forbid_problems(spec_text + "\n" + LIT.OLD_POLICY_SENTENCE, body) != []
    without = spec_text.replace(
        "（界线是 V 签不是洗不洗），优化仍要重拿 V 签盖这一版才许替换", "")
    assert LIT._forbid_problems(without, body) != []


def test_a_model_face_names_no_implementation_from_this_batch() -> None:
    """a-4 模型面实现名（1 条红）：`_parent_roles` / `conductor.state.ledger_assets` 不再出现。

    两处都是本批写进模型面的实现名：改前 11 个角色里 9 个带 `conductor_tools._parent_roles`，
    M 还带 `conductor.state.ledger_assets`；`statements_unsigned` 是 M 真要读的读数键，
    按判据自己的机制登记进 `READING_PREFIXES`（带理由），不是放宽扫描器。
    """
    registry = _registry()
    a_text = AP.system_prompt("A", registry=registry)
    m_text = AP.system_prompt("M", registry=registry)
    assert "conductor_tools._parent_roles" not in a_text + m_text
    assert "conductor.state.ledger_assets" not in m_text
    assert "statements_unsigned" in FACE.READING_PREFIXES
    assert "by_class" in FACE.READING_PREFIXES["statements_unsigned"]


def test_a_prompt_cache_readings_are_fresh_in_both_tiers() -> None:
    """a-5 缓存（2 条红）：两档读数都由装载入口给出，且摘要等于今天按同一档重算。

    走 `test_prompt_cache_warm` 的同一对 helper（`_rendered` / `_tier_freshness_problems`）：
    本文件不重写"什么叫新鲜"。改前的红是 p340 与 p342 的漂移 + 两档全部摘要过期，
    处置是重跑 §14.5 的两条预热命令（不是改判据）。
    """
    loaded = {lean: WARM.W.cache_readings(lean) for lean in WARM.TIERS}
    rendered = {lean: WARM._rendered(lean) for lean in WARM.TIERS}
    assert WARM._tier_freshness_problems(loaded, rendered) == []
    for lean in WARM.TIERS:
        assert loaded[lean]["prompt_version"] == AP.PROMPT_VERSION, loaded[lean]["tri"]
    # 反真空：两档真的不同（否则"都新鲜"可能只是把同一档比了两次）
    assert WARM._RENDERED[False] != WARM._RENDERED[True]


def test_a_secretary_registry_claims_the_new_promises() -> None:
    """a-6 秘书措辞（1 条红）：新工具面里的"B 经秘书登记"承诺有登记、E 的新句子被认领。

    改前：`table.create` / `table.update` 两段工具面（本批新增）写着
    「只有 B 经秘书登记」却不在 `DUTIES` 里；E 的穷举支改写成「`source=exhaustion_report`，
    不经秘书」之后旧探针「经秘书的是在册散文支」失配。
    """
    entry = SEC.DUTIES["statement_write_routed"]
    assert entry["visibility"] == "prompt"
    assert entry["code"] and entry["where"] and entry["why"]
    registry = _registry()
    text = AP.system_prompt("A", registry=registry)
    assert any(str(p) in text for p in entry["probe"]), entry["probe"]

    axis = SEC.DUTIES["v_axis_from_the_secretary"]
    assert "`source=exhaustion_report`，不经秘书" in axis["probe"]
    e_text = AP.system_prompt("E", registry=registry)
    v_text = AP.system_prompt("V", registry=registry)
    for role, role_text in (("E", e_text), ("V", v_text)):
        assert any(str(p) in role_text for p in axis["probe"]), role


def test_a_dead_name_baseline_covers_the_six_new_names() -> None:
    """a-7 死名白名单（1 条红）：六条新名字逐条带处置与理由，已接线的 `ALL_PROBLEM_KINDS` 收行。

    2026-11-30 收口：本批又登记两条生产侧零读者、测试在用的新公开名
    （`experiment_manuscript_reading` / `repeated_no_result_topics`，处置 wire_or_delete），
    收掉已接线的那行 `refute_by_sign`，并按并发路新模块 `inherit.py` 补一条
    `RUNTIME_TABLES`（同样 wire_or_delete）⇒ 222 → 224。判据的核对面（逐条处置/理由、
    `ALL_PROBLEM_KINDS` 必须不在）一格未动。
    """
    raw = json.loads((REPO / "tests" / "fixtures" / "public_dead_baseline.json")
                     .read_text(encoding="utf-8"))
    rows = {str(row.get("name")): row for row in raw["rows"]}
    expected = ("AUDIT_GROUPS", "RETIRED_FROM_MODEL_FACE", "SECTION_NAME",
                "gap_tools", "notice_addressee_of", "void_evidence_of")
    for name in expected:
        row = rows.get(name)
        assert row is not None, f"基线里没有 {name}"
        assert str(row.get("action") or "").strip(), f"{name} 没写处置"
        assert str(row.get("why") or "").strip(), f"{name} 没写理由"
    assert "ALL_PROBLEM_KINDS" not in rows, "已有生产读者的那一行该收掉"
    # 2026-12-01 收口：本批新增四行（依赖面三类的声明、R9 的 kind→环境生成、验收数字刷新口、
    # 副本来源读口），逐行带处置与理由；同时收掉一条已接线的 grade_index。227 → 230。
    # 2026-12-02 收口路 B（`#105b` 全量 32 red 的登记簇）按现盘重钉份数：`cache_reading`
    # （`webui/readers.py:5568` 真调）与 `refresh_acceptance_numbers`（`tools/doc_tools.py:3360` /
    # `tools/fs_tools.py::_refresh_acceptance_table` 真调）两条已有生产读者 ⇒ 各收一行；新模块 `litmd.py` 的只读半
    # `lit_md_reading` 生产零读者 ⇒ 补 1 行。233 → 232。核对面（逐条处置/理由、
    # `ALL_PROBLEM_KINDS` 必须不在）一格未动 —— 变的只是"盘上有几条"，不是判据强度。
    # 2026-12-06：`PREFIX_OF_TABLE` 已接线（依赖面兜底读它）⇒ 按台账规则删掉那一行，232 → 231。
    # 2026-12-09：归属改按绝对编码新落的两个公开读口（`ownership.row_cells` /
    # `manuscriptids.write_claim_conflicts`）生产侧零读者、测试/注释在读 ⇒ 各补 1 行
    # （wire_or_delete），231 → 233。核对面一格未动。
    # 2026-12-10：本批新落的 V 审法 / 趟数模块（`reviewplan.py`，39598f14）有三个公开名
    # 生产侧零读者 —— `MODES` / `plan_for_manuscript`（wire_or_delete，测试/文档/注释在读）、
    # `ROW_KEYS`（delete，定义行之外全仓零提及）⇒ 各补 1 行；同时 `SIGNED_TEXT_CELLS`
    # 已接线 ⇒ 撤那一行（87a03dd0）。233 + 3 − 1 = 235。核对面一格未动。
    # 2026-12-10（9babee6c，D3 收口）：D6 的同名局部改名 + D3 摘掉 `most_active_state`
    # 的唯一读者 ⇒ 基线补 1 行（wire_or_delete）；那笔漏改本断言 ⇒ 2026-12-11 按现盘
    # 补成 236（只改数字 pin，判据与核对面一格未动）。
    # 2026-12-11：`obligations.registration_digest` / `resubmit_digest` 被
    # `webui/readers.py::_obligation_digests` 接成生产读者（1269bf6c 的三族对账）
    # ⇒ 那两行按台账规则撤掉，236 → 234。核对面（逐条处置/理由）一格未动。
    # 2026-12-12（eefbe1d0，证据面收口）：+4（`EXHAUSTIVE_PROOF_CELLS` 声明面 ·
    # `bucket_problems` 测试面 · `sign_streak_need` / `verification_identity_rows` 两条别名链活名字）
    # −1（`QUOTE_STATES` 已被 `readers.py` 的 `EB.QUOTE_STATES` 接上生产读者）⇒ 234 + 4 − 1 = 237。
    # 只改数字 pin，判据与核对面一格未动。
    # 2026-12-13：15967909 已按现盘补五行（`inheritchain.has_events` / `chargebatch.merge_stats` /
    # `chargebatch.reset_merge_stats` / `locktrace.set_enabled` / `locktrace.reset_switch`）⇒ 237 → 242。
    # 只改数字 pin，判据与核对面一格未动。
    # 2026-12-14：`1a5ac08e` 新落的 `workdemand.py` 里那个公开布尔面
    # `is_work_demand_item` 生产侧零读者（生产读口是证据串与三态读数，这一格只有判据读）
    # ⇒ 按判据失败信息补 1 行，242 → 243。只改数字 pin，判据与核对面一格未动。
    # 2026-12-15（G↔H 审稿环 `ecab2fdf`）：新模块 `hreviews.py` 的 `read_rounds`
    # （生产侧零读者、测试在读）与 `obligations.h_resubmit_sha_of`（全仓零提及）
    # ⇒ 按判据失败信息各补 1 行（243 → 245）。只改数字 pin，判据与核对面一格未动。
    # 2026-12-16（决策 6）：`THREE_STATES` 被 L 的 record 入口校验接成生产读者 ⇒ 从基线删行，245 → 244。
    # 只改数字 pin，判据与核对面一格未动。
    # 2026-12-22：`opened_polish_sources` 被 open_polish_path 接成生产读者（优化归属/来源校验）
    # ⇒ 从基线删行，244 → 243。只改数字 pin，判据与核对面一格未动。
    # 2026-12-24：tests-tooling 停用 write_system_docs 后 `check_edge` 成公开死名，基线多 1 行（243 → 244）。
    assert len(rows) == 244, len(rows)


def test_a_off_tier_scan_reports_no_missing_cleanup() -> None:
    """a-8 关档扫描面（1 条红）：所有"摘开关 + 渲染提示词"的函数都收干净了。

    直接跑 `test_lean_state_does_not_leak_between_tests` 的扫描器与收尾判据
    （同一份实现）：改后 `missing` 必须为空。自清名单（旧 `EXEMPT_TAIL_RESET`）
    不再参与这个判定 —— 扫描面的 clean 只认结构证据，名单只给 b-3 当承重锚点。
    """
    sites = LEAK._off_tier_render_sites()
    found = {(file_name, func) for file_name, func, _restored, _line in sites}
    assert set(LEAK.KNOWN_OFF_RENDER_FIXED) <= found
    missing = [(file_name, func, line) for file_name, func, restored, line in sites
               if not restored]
    assert missing == [], f"这些函数摘了开关、渲染过提示词，却没有把基线收回来：{missing}"
    assert not (set(LEAK.KNOWN_OFF_RENDER_FIXED) & set(LEAK.SELF_CLEAN_WITNESS))


# ============================================================ b) 反真空（三类）
def test_b_dropping_the_shared_policy_replacement_leaks_l_again(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """b-1（L 隔离）：撤掉共用段的关档替换 ⇒ 关档的 C 又读出 `L`。

    这是"共用段的替换在承重"的直接证明：正控 0 次，撤掉表之后 >0 次。
    """
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "0")
    AP.reset_toolchain_readings()
    try:
        c_ok = AP.system_prompt("C", registry=_registry())
        assert ROLE_NAME.findall(c_ok) == [], "正控没成立：关档的 C 本来就带 L"
        monkeypatch.setattr(SP, "NO_LEAN_REPLACEMENTS", ())
        c_leak = AP.system_prompt("C", registry=_registry())
        assert ROLE_NAME.findall(c_leak), (
            "撤掉共用段的关档替换之后，关档的 C 仍然一处 L 都没有 ⇒ 那条替换是空转的")
        assert "C 的父可能是 B / D / F / G / L" in c_leak
    finally:
        restore_lean_baseline(monkeypatch)


def test_b_reverting_load_bearing_to_pass_turns_the_rehearsal_red() -> None:
    """b-2（C9/C10 的 `na` 格）：把 `load_bearing` 改回旧的 `pass` ⇒ 负控必红。

    走 `rehearsal_contract.authoritative_failure_problems`（同一份实现）：正控
    （`load_bearing=na` + rc=5 + `final_refused` 那一档）绿；改回 `pass` 之后
    "非 pass 的格子恰好是点名的那些"立刻咬住。
    """
    import rehearsal_contract as RC

    cells = [
        {"check": "contradictions", "status": "fail"},
        {"check": "load_bearing", "status": "na", "why": "本文没有声明任何承重断言"},
        {"check": "delivery", "status": "pass"},
        {"check": "user_pending", "status": "pass"},
        {"check": "substance", "status": "pass"},
        {"check": "acceptance", "status": "fail"},
        {"check": "artifact_ledger", "status": "pass"},
        {"check": "literature_pending", "status": "na", "why": "这一趟没有待裁文献"},
    ]
    base = {
        "authoritative": True, "verdict": "fail", "exit_code": 1, "cells": cells,
        "blockers": [{"code": "contradiction_unadjudicated"},
                     {"code": "acceptance_missing_for_research"},
                     {"code": "quote_verified_without_span"}],
    }
    kw = dict(red=("acceptance", "contradictions"),
              codes=("contradiction_unadjudicated",
                     "acceptance_missing_for_research",
                     "quote_verified_without_span"),
              na=("literature_pending", "load_bearing"))
    assert RC.authoritative_failure_problems(5, base, rc_expected=5, **kw) == []
    old = dict(base, cells=[dict(c, status="pass") if c["check"] == "load_bearing" else c
                            for c in cells])
    assert RC.authoritative_failure_problems(5, old, rc_expected=5, **kw), (
        "把 load_bearing 改回 pass 之后判据仍然绿 ⇒ 那条 na 登记没有牙")


def _module_sites(file_name: str, strip_func: str | None = None
                  ) -> dict[tuple[str, str], tuple[bool, str]]:
    """单份测试模块的扫描读数（`strip_func` 自己的重载口先被摘掉）。

    只喂一份真实模块的 deepcopy 语法树：自清落点自己写开关，链尾是它自己；
    它的调用方也在同一份测试文件里。
    """
    rows = LEAK._site_readings(LEAK._trees_without_cleanup(file_name, strip_func))
    return {(row_file, func): (restored, state)
            for row_file, func, restored, _line, state, _chains in rows}


def test_b_every_self_cleaning_witness_is_load_bearing() -> None:
    """b-3（关档扫描面）：自清落点每一行的收尾都必须承重 —— 摘掉就红。

    历史：这条原先断言"把 `_render_g` 从 `EXEMPT_TAIL_RESET` 摘掉 ⇒ 它的调用方
    变红"。2026-12-11 扩面（5ad09c45）之后，扫描面的 clean 只认结构证据，而豁免
    表自己的自证断言（`_ends_clean_by_itself`）正是结构证据之一 ⇒ 表里每一行摘掉
    也不红（实测：表清空后 `missing` 仍为 []；`_render_g` 的 try/finally 在
    `test_g_bearing_judgement_is_the_writers.py:117-129`，它真把缓存与环境都还原了）。
    表因此撤销，改成 `SELF_CLEAN_WITNESS`：逐行在 deepcopy 的真实语法树上摘掉它
    自己的重载口，那一行必须从 clean 变红；`_render_g` 的调用方也必须跟着红。
    表还要与 `_self_clean_sites()` 的机器读数逐条相同 —— 从表里删掉任何一行也红。
    """
    witnesses = tuple(sorted(LEAK.SELF_CLEAN_WITNESS))
    assert witnesses, "自清锚点表空了 ⇒ 这条反真空没有落脚点"
    target = ("test_g_bearing_judgement_is_the_writers.py", "_render_g")
    assert target in witnesses, "`_render_g` 的承重锚点被摘掉了"
    rows = LEAK._site_readings()
    real = {(row_file, func): (restored, state)
            for row_file, func, restored, _line, state, _chains in rows}
    derived = LEAK._self_clean_sites(rows)
    assert derived == witnesses, (
        "自清锚点表与扫描面按同一把尺读出来的集合不同（表少一行 ⇒ "
        "从表里删掉它就能绕过承重判据；表多一行 ⇒ 它已不再是自清落点）："
        f"只在表里：{sorted(set(witnesses) - set(derived))}；"
        f"只在扫描面：{sorted(set(derived) - set(witnesses))}")
    for file_name, func in witnesses:
        node = LEAK._function_node(file_name, func)
        assert node is not None, f"承重锚点找不到落脚点：{file_name}::{func}"
        calls = {LEAK._call_name(sub.func) for sub in ast.walk(node)
                 if isinstance(sub, ast.Call)}
        assert LEAK.HELPER not in calls and not LEAK._guarded_by_shared_reset(node), (
            f"{file_name}::{func} 现在走共用收尾，不该再算自清锚点（表要按现盘重钉）")
        assert LEAK._ends_clean_by_itself(node), (
            f"{file_name}::{func} 已经不是自清落点（没有 finally 里的重载口，"
            "也没有写回真值之后重载）—— 表要按现盘重钉")
        assert real.get((file_name, func), (False, ""))[0] is True, (
            f"正控没成立：{file_name}::{func} 在扫描面上不是 clean："
            f"{real.get((file_name, func))}")
        stripped = _module_sites(file_name, func)
        assert (file_name, func) in stripped, (
            f"摘掉重载口之后这一格从扫描面消失了（它本来就不摘开关/不渲染了）："
            f"{file_name}::{func}")
        assert stripped[(file_name, func)][0] is False, (
            f"摘掉 {file_name}::{func} 自己的重载口之后它仍算 clean ⇒ 那几句收尾不承重")

    # 调用方照旧红（原判据那一半）：`_render_g` 不认账 ⇒ 它的 6 条调用方进 missing。
    file_name, func = target
    rows = LEAK._site_readings(LEAK._trees_without_cleanup(file_name))
    marker = (LEAK._module_name(file_name), func)
    callers = {name for row_file, name, restored, _line, _state, chains in rows
               if row_file == file_name and name.startswith("test_") and restored
               and any(marker in chain for chain in chains)}
    assert callers, "扫描面没读到 `_render_g` 的调用方 ⇒ 这条反真空没有落脚点"
    stripped_rows = {(row_file, name): restored
                     for row_file, name, restored, *_rest in
                     LEAK._site_readings(LEAK._trees_without_cleanup(file_name, func))}
    still_clean = sorted(name for name in callers
                         if stripped_rows.get((file_name, name), True))
    assert still_clean == [], (
        f"`_render_g` 已经不认账，它的调用方却仍算收干净 ⇒ 两层判定是空转的："
        f"{still_clean}")


# ============================================================ c) 断言强度
def test_c_the_shared_failure_contract_still_bites_from_seven_directions() -> None:
    """c：`authoritative_failure_problems` 的每一条都必须还能咬（七个方向各红一次）。

    这条就是"改判据时断言强度没降"的机器读数：改前它守五件事，改后守同样五件
    再加"实际 `stop_reason`"（c9/c10 各自加的那一句）。七向任意一向失效，这里都红。
    """
    import rehearsal_contract as RC

    cells = [
        {"check": "contradictions", "status": "fail"},
        {"check": "load_bearing", "status": "na", "why": "没有可判对象"},
        {"check": "delivery", "status": "pass"},
        {"check": "user_pending", "status": "pass"},
        {"check": "substance", "status": "pass"},
        {"check": "acceptance", "status": "fail"},
        {"check": "artifact_ledger", "status": "pass"},
        {"check": "literature_pending", "status": "na", "why": "没有可判对象"},
    ]
    base = {"authoritative": True, "verdict": "fail", "exit_code": 1, "cells": cells,
            "blockers": [{"code": "a"}, {"code": "b"}]}
    kw = dict(red=("acceptance", "contradictions"), codes=("a", "b"),
              na=("literature_pending", "load_bearing"))
    assert RC.authoritative_failure_problems(5, base, rc_expected=5, **kw) == []
    breaks = {
        "非权威": dict(base, authoritative=False),
        "verdict=pass": dict(base, verdict="pass"),
        "closing.exit_code=0": dict(base, exit_code=0),
        "缺 blocker 码": dict(base, blockers=[]),
        "na 格其实是 fail": dict(base, cells=[dict(c, status="fail")
                                            if c["check"] == "load_bearing" else c
                                            for c in cells]),
        "na 格没写 why": dict(base, cells=[{"check": c["check"], "status": c["status"]}
                                          for c in cells]),
    }
    for name, verdict in breaks.items():
        assert RC.authoritative_failure_problems(5, verdict, rc_expected=5, **kw), (
            f"这一向还绿 ⇒ 断言被放宽了：{name}")
    assert RC.authoritative_failure_problems(1, base, rc_expected=5, **kw), (
        "运行退出码与期望不符时仍绿 ⇒ rc 这一向被放宽了")

    # c9 / c10 已把"理由码"也钉上（只断言 rc==5 会放过 no_progress_limit / escalated）
    for name in ("test_rehearsal_c9_concept_graph.py", "test_rehearsal_c10_writing.py"):
        source = (REPO / "tests" / name).read_text(encoding="utf-8")
        assert "run_end_stop_reason" in source, name
        assert '"final_refused"' in source, name
        assert "rc_expected=FINAL_EXIT_CODE" in source, name


# ============================================================ d) 冻结快照未被动过
def test_d_the_frozen_snapshot_artifacts_are_untouched() -> None:
    """d：八份冻结产物的 sha 与最近一次统一重钉（`p344` 那一版）逐位相同。

    验收读数在报告 §5 / §6：这张表第一次钉的是本路开工那一刻的读数（用来证明那 5 条
    冻结快照红不是本路改的），lead 收口重冻之后按收口 sha 重钉；2026-11-29 抬 `p344`
    又重冻了两份 golden ⇒ 那两份的 pin 跟着重钉（其余六份未动）。重钉是 lead 的统一
    动作；本路不改冻结面，只把"现在这一版是哪一版"逐份钉住 —— 之后任何人再动它们
    （哪怕只是重跑一次 `--write`）都必须在这里留一条新读数。八份的 `mtime_ns` 也在
    报告里逐份贴着，但断言只认 sha：mtime 会被 `git checkout` 改写，拿它当判据会在
    别人的干净检出上假红。
    """
    for rel, (_mtime_ns, sha256) in FROZEN_PINS.items():
        assert (REPO / rel).exists(), f"冻结产物不见了：{rel}"
        assert _sha(rel) == sha256, (
            f"{rel} 的 sha 与最近一次统一重钉的读数不同 ⇒ 有人动过冻结快照"
            "（重冻要由 lead 统一做，并同步重钉本表）")
