# -*- coding: utf-8 -*-
"""PA1（规矩 1）：提示词与工具面对得上 —— 教了不存在的 / 教了已退场的 / 重要工具没教。

## 这一条守什么（业主 2026-11-21 七条里的第 1 条，逐字）

> 提示词与工具面对得上：「不教没实现的东西，不教已退场的东西，已实现的重要工具和逻辑都要教」

现行判据各守一半，但都漏了同一层：

- `test_the_prompt_never_names_a_tool_that_does_not_exist` 只扫「反引号里的两段点号」，
  而且用的是「不带工作区」的注册表（没有 `fs.*`）⇒ 模型真正读到的那一百多件工具的
  说明里的点号 token 不在射程；它也只问"这个名字存不存在"，不问"它是不是已经退场"。
- `test_prompt_never_teaches_a_handoff_target_the_decoder_rejects` 问的是「解码器」
  （`_decode_shape`）收不收 `to=ALL`，而 2026-11-20 退的是「写入口」
  （`_broadcast_retired_refusal`）—— 解码器收 `ALL`（读侧兼容）这件事恰好让
  「M 的政策还在教 `to="ALL"`」逃过所有读数。
- 没有任何判据问"真机上高频调用的那些动作，在这一格的渲染面里有没有出现"。

## 三块（与规矩 1 的三半一一对应）

1. `test_no_retired_name_is_taught_as_usable`：渲染面（十一格 prompt）与 skills 正文里，
   「已退场的名字」只许出现在"它没了 / 别用 / 读侧兼容"这类句子里；正面的祈使句
   （「给所有人写 `to="ALL"`」）一律红。退场登记逐条带出处（`RETIRED`）。
2. `test_every_tool_token_on_the_rendered_face_is_real`：「生产同一张注册表」
   （带 `store` / `workspace_root`，一百多件）渲染出的全文里，每个"像工具名"的点号
   token 要么是真工具、要么是本角色的 `own.<动作>`、要么在"不是工具"的登记表里。
   这一块补上旧判据用残缺注册表留下的缝（`fs.read` 的说明里有 `meta.next_line`）。
3. `test_high_frequency_machine_actions_are_on_the_role_face`：把真机
   （`projects/lp-ball-1*` 的 `agent_step.payload.name`，2026-11-21 现算）里
   「≥25 次」的动作逐条钉到对应角色的渲染面上。这条表的用途不是"再数一遍"，
   而是：任何一次提示词删减把高频动作从面上抹掉，这里当场红。

## 三态与反真空

- 扫不到东西（token 数 / 高频表 / 渲染文本为空）⇒ 红，不折成"没问题"；
- 每条正控都配一条负控：把已退场的名字塞回一段真提示词、把高频动作从同一段
  文本里删掉 ⇒ 同一个读法必须点出来（证明它有牙，而不是恒真）。

零模型调用、零网络；`tmp_path` 只用于建一个空工作区让 `fs.*` 装得起来。
"""
from __future__ import annotations

import pathlib
import re
import tempfile

import pytest

from agentflow import agent_prompts as AP
from agentflow import agent_skills as AS
from agentflow import capabilities as C
from agentflow import schema as S
from agentflow.store import Store
from agentflow.tools import build_registry

#: 与生产同一条口径（Lean 开档 ⇒ 含 L；主控也算一格）。
ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: 真机高频读数的门槛（动作在这一批真机里被调了多少次）。
HIGH_FREQ_MIN = 25

# ============================================================ 一、已退场的名字

#: `(人话名字, 正则, 退场出处)`。正则只匹配"教模型去用它"的写法：
#: `to=ALL` 只在「给所有人写 …」这种祈使句里算教；「`to=ALL` 已退场，会被受控拒绝」
#: 不算（那是禁令，是模型必须知道的那一句）。
RETIRED: tuple[tuple[str, str, str], ...] = (
    ("conductor.broadcast", r"(?<![A-Za-z0-9_.])conductor\.broadcast(?![A-Za-z0-9_])",
     "2026-11-16 工具面全面退场（tools/conductor_tools.py::conductor_void_items；"
     "agent_loop.BROADCAST_RETIRED 受控拒）"),
    ("给所有人写 to=ALL / to=#public",
     r"给所有人写\s*`?to\s*=\s*[\"']?(?:ALL|#public)",
     "2026-11-20 广播通道面退场（agent_loop._broadcast_retired_refusal ⇒ "
     "`broadcast_retired`，写入口零落盘）"),
    ("related_concepts", r"(?<![A-Za-z0-9_])related_concepts(?![A-Za-z0-9_])",
     "S1r 并表退役：`concepts` 已从 schema.TABLES 移除（store._MOVED_TABLES；"
     "conceptrows.py:618 明写「新标准里那件事由 `relations` 表管」）"),
    ("clock.timer", r"(?<![A-Za-z0-9_.])clock\.timer(?![_A-Za-z0-9])",
     "clockbase.RETIRED_TIMING_TOOLS：退役计时入口，改用 clock.timer_start"),
    ("evidence migrate", r"(?<![A-Za-z0-9_])evidence\s+migrate(?![A-Za-z0-9_])",
     "cli.RETIRED_COMMANDS：A4 退场（2026-11-20 业主批准；移植期实现已删）"),
    ("manuscripts.write", r"(?<![A-Za-z0-9_.])manuscripts\.write(?![A-Za-z0-9_])",
     "全仓没有这件工具：手稿走 `handoff` 形状（tools/manuscript_tools.py 的表格逐字写着）"),
    ("message.send", r"(?<![A-Za-z0-9_.])message\.send(?![A-Za-z0-9_])",
     "`message` 是循环形状，不是工具（没有 message.send）"),
)

#: 同一句里出现这些词 ⇒ 这句话在讲"它没了 / 别用它"，不是在教它。
#: 与 `tests/_prompt_surface.py` 的 `negation_note` 同一口径（受控标记，不新开类目）。
PROHIBITION_MARKERS: tuple[str, ...] = (
    "已退场", "退役", "受控拒", "会被拒", "不许", "不要", "别再", "别用", "别填", "别写",
    "不是", "没有", "只能在", "只读兼容", "历史读数", "旧数据", "旧写法", "已删除",
    "改走", "替代", "以前那种", "不再",
)


def _clause(text: str, start: int, end: int) -> str:
    """命中点所在的那一句（按 `。` / `；` / 换行切；不跨句判"这是不是在禁止"）。"""
    left = max(text.rfind("。", 0, start), text.rfind("；", 0, start),
               text.rfind("\n", 0, start))
    rights = [i for i in (text.find("。", end), text.find("；", end),
                          text.find("\n", end)) if i != -1]
    right = min(rights) if rights else len(text)
    return text[left + 1:right]


def _is_prohibition(clause: str) -> bool:
    """这句话是不是在说"它没了 / 别用它"（空串 ⇒ 没有语义，交给调用方判）。"""
    return any(mark in clause for mark in PROHIBITION_MARKERS)


def taught_retired(text: str) -> list[tuple[str, str]]:
    """这段文本里"教模型去用已退场的东西"的那些命中 ⇒ `[(名字, 那句话)]`。"""
    out: list[tuple[str, str]] = []
    for name, pattern, _why in RETIRED:
        for m in re.finditer(pattern, text):
            clause = _clause(text, m.start(), m.end())
            if _is_prohibition(clause):
                continue
            out.append((name, clause.strip()))
    return out


def _prompt(role: str, root: pathlib.Path, registry: object) -> str:
    return AP.system_prompt(role, registry=registry, task="把这条链路走一遍",
                            workspace_root=str(root))


def _skills_text(role: str) -> str:
    """该格手册的全部可见文本（索引里那两格 + 正文；正文就是落盘后模型读的那份）。"""
    parts: list[str] = []
    for skill in AS.CATALOG.get(role, ()):
        parts.append(f"### {skill.slug}")
        for field in ("title", "summary", "when", "body"):
            parts.append(str(getattr(skill, field)))
    return "\n".join(parts)


@pytest.fixture(scope="module")
def world() -> tuple[pathlib.Path, object]:
    """一套带工作区的注册表（`fs.*` / `research.*` 装得起来的那一份 = 生产的面）。"""
    root = pathlib.Path(tempfile.mkdtemp(prefix="pa1-face-"))
    store = Store(root)
    store.init()
    return root, build_registry(store=store, workspace_root=str(root)).registry


def test_no_retired_name_is_taught_as_usable(world) -> None:
    """正控：十一格渲染面 + 各格手册里，已退场的名字只许出现在禁令句里。

    改前红（逐字）：M 的 policy 写着「交给主控写 `M`、给所有人写 `to=\"ALL\"`」，
    而写入口 2026-11-20 起对 `to=ALL` 受控拒绝 `broadcast_retired`；B 的
    `去重-两个说法一个概念-先判再合并` 手册写着「所有受影响概念的 `related_concepts`
    整体重算」，而那一列随 S1r 并表退役（新标准由 `relations` 现算）。
    """
    root, registry = world
    bad: list[str] = []
    for role in ROLES:
        text = _prompt(role, root, registry)
        assert len(text) > 20000, f"{role} 的提示词只有 {len(text)} 字 ⇒ 渲染面不对"
        for name, clause in taught_retired(text):
            bad.append(f"{role} 的渲染面教了已退场的 {name}：{clause}")
        for name, clause in taught_retired(_skills_text(role)):
            bad.append(f"{role} 的手册教了已退场的 {name}：{clause}")
    # 共享手册只落一份，但它进每一格的面 ⇒ 单独扫一次（不按角色重复报）。
    for name, clause in taught_retired(_skills_text(AS.SHARED)):
        bad.append(f"共享手册教了已退场的 {name}：{clause}")
    assert not bad, "提示词/手册里还在教已退场的东西：\n  - " + "\n  - ".join(bad)


def test_a_retired_name_in_an_imperative_clause_is_caught(world) -> None:
    """负控：改前那两句逐字喂进同一个读法 ⇒ 必须被抓到（证明它有牙）。

    同时反负控：「禁令句」里的同一个名字不许被误伤 —— 否则模型就再也读不到
    「广播已退场、别填 ALL」这一句，判据会变成"删掉所有说明"的机器。
    """
    assert taught_retired(
        '交给主控写 `M`、给所有人写 `to="ALL"`；编号由脚本分配'), \
        "旧句「给所有人写 to=ALL」没被读出来"
    assert taught_retired("所有受影响概念的 `related_concepts` **整体重算**（派生而非增量）"), \
        "旧句「related_concepts 整体重算」没被读出来"
    for allowed in (
        "**广播已退场**：以前那种 `to=ALL` / `to=#public` 现在会被**受控拒绝** "
        "`broadcast_retired`，改点具体的人。",
        "`to` 只写具体收件人；要通知多人就逐条写给人（广播 `ALL` 已退场）。",
        "`related_concepts` 已随并表退役、读侧由 `relations` 现算。",
        "`conductor.broadcast` 2026-11-16 全面退场：任何角色面上都没有它。",
    ):
        assert taught_retired(allowed) == [], f"把禁令句误判成教它：{allowed}"


# ============================================================ 二、点号 token 是不是真工具

#: 「像工具名但不是工具」的判据在 `tests/_prompt_surface.py`（2026-11-23
#: PROMPT-SURFACE-DERIVE）：3 段及以上 / 表.列 / 文件名 / 模块符号 / 返回字段路径 /
#: `own.<动作>` 逐类现算。改前这里除了 `test_agent_prompts._NON_TOOL_DOTTED_TOKENS`
#: 那张 66 条的表，还补了一格 `EXTRA_NOT_A_TOOL`（`meta.next_line`）；两处都退役 ——
#: 判据不再需要"逐条登记它是哪一类非工具"，只需要问"注册表里有没有它"。


def test_every_tool_token_on_the_rendered_face_is_real(world) -> None:
    """正控：生产那张注册表（带 `store` / `workspace_root`）渲染出的全文里，
    每个"像工具名"的二段 dotted token 都要被判据解释成工具或某一类非工具。

    为什么不用旧判据的夹具：`build_registry()` 少 13 件（`fs.*` / `research.*`），
    于是 `fs.read` 说明里的 `meta.next_line` 根本不在扫描面 —— 而模型在生产里
    读到的正是带它的那一份。
    """
    from _prompt_surface import dotted_runs, sources, token_kind, unknown_tool_like_tokens

    root, registry = world
    src = sources(registry)
    bad: list[str] = []
    non_tool = 0
    for role in ROLES:
        text = _prompt(role, root, registry)
        assert len(text) > 20000, f"{role} 的提示词只有 {len(text)} 字 ⇒ 渲染面不对"
        for tok in dotted_runs(text):
            if token_kind(tok, src) != "tool":
                non_tool += 1
        bad += [f"{role} 的渲染面点名了不存在的工具 {tok}" for tok in
                unknown_tool_like_tokens(text, src)]
    # 反真空：判据真的走到了"非工具"那一支（否则"解释得了"是空转）。
    assert non_tool >= 100, f"十一格合计只有 {non_tool} 条非工具 token ⇒ 扫描面不对"
    assert not bad, "渲染面点名了不存在的工具（模型照着调只会拿 unknown_tool）：\n  - " \
        + "\n  - ".join(bad)


def test_the_tool_token_scan_can_go_red(world) -> None:
    """负控：往一段真提示词里塞一个没实现的名字 ⇒ 同一个读法必须点出来。"""
    from _prompt_surface import sources, unknown_tool_like_tokens

    root, registry = world
    src = sources(registry)
    text = _prompt("A", root, registry)
    assert "fake.tool_name" not in unknown_tool_like_tokens(text, src), \
        "真提示词里本来就有 fake.tool_name ⇒ 这个负控的靶子换了"
    poisoned = text + "\n再顺手用 `fake.tool_name` 写一句。\n"
    assert "fake.tool_name" in unknown_tool_like_tokens(poisoned, src), \
        "塞进 fake.tool_name 之后扫描器没报 ⇒ 这一格没有牙"
    # 反负控 ①：真工具不许被误伤（否则判据会变成"凡点号 token 都红"）。
    assert "fs.read" not in unknown_tool_like_tokens(text, src)
    # 反负控 ②：返回字段路径也不许被误伤（`readings.acceptance.rows` 是业主点名的例子：
    # 以后每加一个返回字段都误报 = 逼出下一张登记表）。
    assert unknown_tool_like_tokens(
        text + "\n- 读 `readings.acceptance.rows` / `readings.run_evidence` 这两格。\n",
        src) == []


# ============================================================ 三、真机高频动作在不在面上

#: 真机读数（2026-11-21 现算；源 = `D:\Incubator\projects\lp-ball-1*` 的
#: `sessions/*.jsonl` 里 `kind=="agent_step"` 的 `payload.name`，按角色分组计数）。
#: 只收 「≥25 次」 的；`own.<动作>` 在渲染面上的写法是动作短名（动作表那一节）。
#: 复算命令（只读，不跑模型）：`python temp/pa1/survey_prompts.py` 产出
#: `temp/pa1/survey_usage.json`（按角色分组的动作计数）。
HIGH_FREQ: dict[str, tuple[tuple[str, int], ...]] = {
    "A": (("table.list", 113), ("text.extract", 83), ("lit.stage_reject", 70),
          ("search.literature", 69), ("search.download", 69), ("lit.stage_list", 59),
          ("fs.read", 56), ("lit.admit", 53), ("own.search_literature", 41),
          ("lit.admit_all", 31)),
    "B": (("table.list", 135), ("fs.read", 130), ("own.register_statement", 107),
          ("table.get", 58), ("table.create", 57), ("fs.search", 50),
          ("own.run_once", 46), ("fs.list", 43), ("table.update", 34), ("fs.stat", 30)),
    "C": (),
    "D": (("fs.read", 82), ("table.list", 58), ("fs.edit", 34), ("fs.list", 32)),
    "E": (("fs.read", 178), ("verify.run_experiment", 105), ("fs.write", 87),
          ("fs.edit", 58), ("fs.search", 57), ("fs.list", 42)),
    "F": (("attack.step", 100), ("fs.read", 59), ("clock.timer_start", 40),
          ("table.list", 39), ("attack.create_plan", 36)),
    "G": (("table.list", 43), ("fs.read", 30)),
    "H": (("review.record_finding", 32),),
    "L": (),
    "M": (("conductor.guide", 26), ("clock.timer_start", 26)),
    "V": (("fs.read", 184), ("verify.verify_proof", 93), ("table.get", 66),
          ("table.search", 65), ("table.list", 37), ("fs.search", 29)),
}


def _face_name(tool: str) -> str:
    """工具名在渲染面上的写法：`own.<动作>` 走动作表那一节的短名。"""
    return tool.split(".", 1)[1] if tool.startswith("own.") else tool


def missing_from_face(role: str, text: str,
                      table: dict[str, tuple[tuple[str, int], ...]]) -> list[str]:
    """这一格的面里读不到的那些高频动作（按 token 边界判，避免子串假阳）。"""
    out: list[str] = []
    for tool, count in table.get(role, ()):
        name = _face_name(tool)
        pat = rf"(?<![A-Za-z0-9_.]){re.escape(name)}(?![A-Za-z0-9_])"
        if not re.search(pat, text):
            out.append(f"{role}: {tool}（真机 {count} 次）")
    return out


def test_high_frequency_machine_actions_are_on_the_role_face(world) -> None:
    """正控：真机 ≥25 次的动作，逐条在对应角色的渲染面上读得到。

    这一条不是"再数一遍真机"：它钉的是"删提示词时不许把高频动作的入口删掉"。
    改前读数是 0 条缺（`HIGH_FREQ` 表与渲染面现算一致）；反真空在下面一条。
    """
    root, registry = world
    assert sum(len(v) for v in HIGH_FREQ.values()) >= 30, \
        "高频表太小 ⇒ 这条判据退化成只钉几件工具"
    assert any(HIGH_FREQ[r] for r in ROLES), "高频表一个角色都没有 ⇒ 空转"
    bad: list[str] = []
    for role in ROLES:
        bad += missing_from_face(role, _prompt(role, root, registry), HIGH_FREQ)
    assert not bad, "真机高频动作在这一格的渲染面上读不到：\n  - " + "\n  - ".join(bad)


def test_deleting_a_high_frequency_name_turns_it_red(world) -> None:
    """反真空：从同一段真提示词里删掉一个高频名字 ⇒ 同一个读法必须点出来。"""
    root, registry = world
    text = _prompt("E", root, registry)
    assert "verify.run_experiment" in text, "靶子不在面上 ⇒ 这条反真空失去对象"
    broken = text.replace("verify.run_experiment", "")
    assert missing_from_face("E", broken, HIGH_FREQ) == [
        "E: verify.run_experiment（真机 105 次）"], \
        missing_from_face("E", broken, HIGH_FREQ)
    # 反向：名字还在原文里 ⇒ 不许报（否则这条判据会变成"凡删一个字就红"）。
    assert missing_from_face("E", text, HIGH_FREQ) == []
