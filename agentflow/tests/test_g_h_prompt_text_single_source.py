# -*- coding: utf-8 -*-
"""判据：G / H 两面的「一处口径」与「重复条目」—— FIXGHTEXT（2026-11-28）。

## 这一份钉的是什么

审计 `temp/audit-ghv/REPORT.md` §3（G）与 §4（H）的读数：

| # | 审计读数（改前，2026-11-28 现场复算） | 改后口径 |
|---|---|---|
| G-1 | L66「正文用 `fs.write` 写 `out/package/main.tex`」254 字 ↔ L68「通用写口造稿 / 改稿一律拒」258 字（两句话打架） | 一张「写作落点与写口一一对应」表：① main.tex ↔ `fs.write`/`fs.edit`；② `manuscripts/G/<doc_id>.md` ↔ `doc.build_document`/`G.revise`/`G.refresh_markdown`；③ MAPPING 三件 ↔ `doc.write_mapping`；④ 通用写口不许造稿 / 改稿。其余处只留指针。 |
| G-2 | 动作面 `build_document.out_path` 的 description：「要改主稿请用 `fs.edit`」，而实现是「别手写正文」（`doc_tools.py` 里 `build_document` 的 `out_path` description） | description 与实现同一句（`主稿由 doc.build_document 渲染…别手写正文`） |
| G-3 | 「四步动作序列」L86 1,679 字 ↔ 手册 L928 227 字起；索引四格 5–6 处 | 权威只剩政策那一条；手册回指（`「成稿是四步动作序列」`）；索引四格只在 `doc.mapping_cells` 那一条列全 |
| H-1 | 三张都叫「审稿清单」的表 L67/L69/L70，合计 1,873 字 | 一张三组（读数 → 正文禁令 → 骨架），重复条目各留一句并写清为什么在这里 |
| H-2 | L68「别一件一件去要旧工具」↔ 面内 `review.scan_document` / `review.scan_text_integrity`（真机 35 / 15 次） | 「先用手上的扫描工具，缺什么再要」，并点名两件（2026-11-28：`scan_text_integrity` 摘件，六类字符改由 `review.scan(kinds=["text_integrity"])` 承担 —— 这一格点名的第二件随之变成统一入口的调用形态） |
| — | 两角色渲染面 82,133 + 66,332 = 148,465 字（Lean 关档；`p01_render.py`） | 总字数不增加（本判据现算） |

## 判据 a–h（每条都带正控；反真空是 c / g）

- a：G 的渲染面里「哪个落点用哪件工具」只有一处权威表述，且不存在互相矛盾的两句；
- b：G 的渲染面 + 动作面不再出现「要改主稿请用 `fs.edit`」这类与实现相反的话，且动作面
  说的是实现那一句；
- c：反真空——把旧句塞回渲染面 / 动作面 ⇒ b 必红；
- d：「四步序列」只教一次（政策），手册只留回指，且回指能在同一份提示词里落地；
- e：H 的「审稿清单」只剩一处标题，重复条目字符数比改前至少少 400（现算），
  三条重复条目各只留一句、并各带一句"为什么在这里"；
- f：H 的渲染面里 `review.scan(kinds=[…])` / `review.scan_document` 在教法那一段被点名，
  且不再有「别一件一件要工具」这类禁令；
- g：反真空——把 f 的改动撤回（塞回禁令 / 删掉两件工具名）⇒ f 必红；
- h：两角色提示词总字数不增加（逐角色也不增加）——现算改前/改后。

## 口径（复算得出来）

- 渲染 = 真装配（`Store` + `build_registry(store=…, workspace_root=…)`）+ 真渲染
  （`AP.system_prompt`），与 `temp/audit-ghv/p01_render.py` 同一条路；
- 钉住 Lean 关档（审计那两个字数是那一档量的）：进 ⇒ 钉 `AGENTFLOW_LEAN_ENABLED=0`
  + `AP.reset_toolchain_readings()`；断 ⇒ 渲染面里读到关档替身；出 ⇒ 还原环境变量并重置；
- 段单位 = bullet 项（`- ` 起头 + 它的缩进续行）；渲染出来的 policy / 手册项是一行一项，
  按空行切段会把整份 policy 并成一段（那样"两句话打架"就量不出来）。
"""
from __future__ import annotations

import os
import pathlib
import re
import sys

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_prompts as AP          # noqa: E402
from agentflow import capabilities as C            # noqa: E402
from agentflow import settings as SET              # noqa: E402
from agentflow.promptkit import Scope              # noqa: E402
from agentflow.store import Store                  # noqa: E402
from agentflow.tools import build_registry         # noqa: E402

#: 与审计探针同一条渲染串（任务串只影响任务框，不影响这两条政策）。
TASK = "这一趟派给你的活是 —— 审这一份证明稿。"

#: 改前字数（审计 p01 现场复算；Lean 关档，真装配 + 真渲染）。
BEFORE_CHARS = {"G": 82133, "H": 66332}

#: 改前的「本角色自己那一份」段字数（`role_prompt_registry(...).assemble()` 的逐段读数；
#: 审计 `01_render.json` 的 sections 里逐段有值）。
#:
#: 为什么 h 判段、不判整份：同一条树里还有别的路在改「共用段」（`LOOP_PROTOCOL` /
#: `PAPER_PACK` / 伙伴表那一类），整份字数会跟着它们动 —— 那与本路改的 G/H 文本无关。
#: 本路只动这两段（`ROLE_POLICY` = `specs/g.py` / `specs/h.py` 的 policy；
#: `SKILLS_INDEX` = `agent_skills._g_skills()` / `_h_skills()` 的手册全文），所以按段比
#: 才是"这一改有没有让两角色的提示词变胖"的可归因读数。整份的 before/after 表在报告里
#: （`p01_render.py` + `p03_measure.py` 的现场读数）。
BEFORE_SECTIONS = {
    "G": {"ROLE_POLICY": 13561, "SKILLS_INDEX": 15684},
    "H": {"ROLE_POLICY": 5247, "SKILLS_INDEX": 9661},
}

#: 改前三张「审稿清单」合计字数（L67 1078 + L69 381 + L70 414）。
BEFORE_H_CHECKLIST_CHARS = 1873

#: 合并后至少要比改前少这么多（任务书 d 的 ≥400）。
MIN_H_SAVED = 400

#: G 的权威标题（唯一一处）与它必须点到的四组落点。
G_AUTHORITY = "写作落点与写口一一对应"
G_AUTHORITY_NEEDLES = (
    "out/package/main.tex",
    "`fs.write`",
    "`fs.edit`",
    "`manuscripts/G/<doc_id>.md`",
    "`doc.build_document`",
    "`G.revise`",
    "`G.refresh_markdown`",
    "`doc.write_mapping`",
    "MAPPING.json",
    "`table.create`",
)
G_FOUR_STEP = "成稿是四步动作序列"
G_STEP_TITLE = "成稿是四步动作序列，少一步都不算完"

#: 实现口径（`tools/doc_tools.py` 的 `OUT_PATH_CLOBBER_MESSAGE` 与 `out_path` description）。
IMPL_VOICE = ("主稿由 `doc.build_document` 渲染", "别手写正文")

#: 改前那两句与实现相反的话（反真空逐句回灌）。
OLD_G_WRONG = (
    "要改主稿请用 `fs.edit`",
    "要写主稿请用 `fs.edit` / `fs.write`",
)

#: H 的教法那一段的标题与它必须点名的两件工具。
#:
#: 2026-11-28（横切审计 `temp/audit-ghv` §6 第 5 条）：`review.scan_text_integrity` 摘件
#: —— 六类字符就在 `review.scan` 的 `kinds=["text_integrity"]` 里（同一份实现）。
#: 所以第二格从"那件旧工具"换成统一入口的调用形态（`review.scan(kinds=`），
#: 否则 `review.scan` 是 `review.scan_document` 的子串，`in` 判据会被名字骗过。
H_MECH_HEAD = "机械读数先走一个入口"
H_SCAN_TOOLS = ("review.scan(kinds=", "review.scan_document")
H_BANS = ("别一件一件", "别一件一件去要旧工具")

#: H 合并后三条"重复条目"各只能出现一次，并各带一句"为什么在这里"。
H_DUP_ITEMS = (
    ("正文内部编号数 == 0", "A 组只取读数"),
    ("计算证据写在正文", "与 A 组同一条扫面"),
    ("**顺序**", "这里只判顺序"),
)


# ============================================================ 渲染面（真装配 + 真渲染）
def _bullets(text: str) -> list[str]:
    """按 bullet 项切（`- ` 起头 + 缩进续行）；非 bullet 的块（标题 / 表格）不计。

    为什么不用空行切段：渲染出来的 policy / 手册是一行一项、项间没有空行 ——
    按空行切会把整份 policy 并成一个 1.3 万字的段，"两句话打架"就量不出来。
    """
    out: list[str] = []
    cur: list[str] = []
    for line in text.splitlines():
        if line.startswith("- "):
            if cur:
                out.append("\n".join(cur))
            cur = [line]
        elif not line.strip():
            if cur:
                out.append("\n".join(cur))
                cur = []
        elif cur:
            cur.append(line)
    if cur:
        out.append("\n".join(cur))
    return out


def _render(root: pathlib.Path) -> dict[str, str]:
    """三态纪律（R9）：钉 Lean 关档 → 断言真的关着 → 还原进这一档。

    `lean_off` 是审计那两个字数的档（`p01_render.py` 的读数），不钉住的话
    "总字数不增加"会在开档那一份上量到另一组数（两边都合法，但不是同一个口径）。
    """
    saved = os.environ.get(SET.ENV_LEAN_ENABLED)
    os.environ[SET.ENV_LEAN_ENABLED] = "0"
    AP.reset_toolchain_readings()
    try:
        st = Store(root)
        st.init()
        build = build_registry(store=st, workspace_root=str(root))
        assert "formal_tools" in (build.lean_off or ()), (
            f"Lean 关档没钉住 ⇒ 这一条测的不是审计那一档（lean_off={build.lean_off!r}）")
        out: dict[str, str] = {}
        for role in ("G", "H"):
            text = AP.system_prompt(role, registry=build.registry, task=TASK,
                                    workspace_root=str(root))
            assert len(text) > 5000, f"{role} 的渲染只有 {len(text)} 字 ⇒ 判据没有落脚点"
            out[role] = text
        # 断：关档替身真的在（不是"以为钉了"）
        assert "这一档没有 Lean 工具链" in out["G"], "关档替身没进 G 的渲染面"
        return out
    finally:
        AP.reset_toolchain_readings()
        if saved is None:
            os.environ.pop(SET.ENV_LEAN_ENABLED, None)
        else:
            os.environ[SET.ENV_LEAN_ENABLED] = saved


@pytest.fixture(scope="module")
def prompts(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    root = tmp_path_factory.mktemp("fixghtext") / "ws"
    return _render(root)


def _section_chars(role: str, root: pathlib.Path) -> dict[str, int]:
    """该角色 `assemble()` 的逐段字数（h 用；与 `BEFORE_SECTIONS` 同一口径）。

    与 `_render` 的差别：这里不取 `system_prompt`，所以不套 Lean 关档替身 ——
    审计 `01_render.json` 的 sections 也是 `assemble()` 的读数，两边同一条口径。
    """
    st = Store(root)
    st.init()
    build = build_registry(store=st, workspace_root=str(root))
    asm = AP.role_prompt_registry(role, registry=build.registry, task=TASK,
                                  workspace_root=str(root)).assemble(Scope(role=role))
    return {sec.name: len(sec.render(asm.scope)) for sec in asm.sections}


@pytest.fixture(scope="module")
def section_chars(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, int]]:
    root = tmp_path_factory.mktemp("fixghtext-sec") / "ws"
    return {role: _section_chars(role, root) for role in ("G", "H")}


def _g_action_descriptions() -> dict[str, str]:
    """G 的动作面（`capabilities.actions_for("G")` 的逐参数 description）。"""
    out: dict[str, str] = {}
    for spec in C.actions_for("G"):
        params = getattr(spec, "params", None) or {}
        props = params.get("properties") if isinstance(params, dict) else None
        if not isinstance(props, dict):
            continue
        out[str(spec.action)] = "\n".join(
            str((v or {}).get("description") or "") for v in props.values())
    return out


# ============================================================ a：一处权威 + 无矛盾
def check_a(text: str) -> list[str]:
    """G 的渲染面：落点↔写口只有一处权威，别处只能是指针（空 = 干净）。

    「指针」的形态钉死一种：把权威标题整个放进 `「」` 里（`见…「写作落点与写口一一对应」`）。
    这不是登记表，是"别处只能指过去"的可判形态 —— 指针必须点得到权威那一处
    （`G_AUTHORITY in text`），而权威那一处必须把四组落点 ↔ 工具都列全。
    """
    problems: list[str] = []
    items = _bullets(text)
    authority = [item for item in items
                 if G_AUTHORITY in item and "**论文正文**" in item]
    if len(authority) != 1:
        problems.append(
            f"「{G_AUTHORITY}」的权威表述应当恰好 1 处（带「**论文正文**」那一项），"
            f"实得 {len(authority)} 处")
        return problems
    auth = authority[0]
    for needle in G_AUTHORITY_NEEDLES:
        if needle not in auth:
            problems.append(f"权威那一处没点到 {needle!r}（落点 ↔ 工具没对上）")
    quoted = "「" + G_AUTHORITY + "」"
    for item in items:
        if item is auth or G_AUTHORITY not in item:
            continue
        if quoted not in item:
            head = item.splitlines()[0][:60]
            problems.append(f"还有一处独立复述落点↔写口、且没指回权威：{head}…")
    # 别处只要同时提 main.tex 与 `fs.write`，就必须指回权威（否则又是一句独立口径）
    for item in items:
        if item is auth:
            continue
        if "main.tex" in item and "`fs.write`" in item and quoted not in item:
            head = item.splitlines()[0][:60]
            problems.append(f"还有一处独立教「main.tex 用 fs.write」且没指回权威：{head}…")
    # 改前那句无限定的禁令（`documents` 行 / 主稿 / 正文三种写口混成一句）
    if "通用写口造稿 / 改稿一律拒" in text:
        problems.append("旧的无限定禁令「通用写口造稿 / 改稿一律拒」还在（与 main.tex 放行打架）")
    return problems


def test_a_one_authoritative_landing_to_tool_table(prompts: dict[str, str]) -> None:
    """a：G 的渲染面里「哪个落点用哪件工具」只有一处权威表述。"""
    assert check_a(prompts["G"]) == [], "\n".join(check_a(prompts["G"]))
    # 正控：权威那一处真的读得到（不是"没东西可判"）
    assert G_AUTHORITY in prompts["G"]


# ============================================================ b：动作面不再教旧路
def check_b(prompt: str, actions: dict[str, str]) -> list[str]:
    """与实现相反的话（四处：渲染面 + G 的每个动作参数说明），空 = 干净。"""
    problems: list[str] = []
    for old in OLD_G_WRONG:
        if old in prompt:
            problems.append(f"G 的渲染面仍写着旧句 {old!r}")
        for action, desc in actions.items():
            if old in desc:
                problems.append(f"G 的动作面 {action} 的参数说明仍写着旧句 {old!r}")
    build_desc = actions.get("build_document", "")
    for needle in IMPL_VOICE:
        if needle not in build_desc:
            problems.append(f"G 的动作面没写实现那一句 {needle!r}")
    return problems


def test_b_the_action_face_speaks_the_implementation(prompts: dict[str, str]) -> None:
    """b：G 的渲染面 / 动作面不再出现「要改主稿请用 `fs.edit`」。"""
    actions = _g_action_descriptions()
    assert "build_document" in actions, actions
    assert check_b(prompts["G"], actions) == [], "\n".join(check_b(prompts["G"], actions))


def test_c_putting_the_old_edit_sentence_back_turns_b_red(prompts: dict[str, str]) -> None:
    """c（反真空）：把旧句塞回渲染面 / 动作面 ⇒ b 必红。"""
    actions = _g_action_descriptions()
    for old in OLD_G_WRONG:
        # ① 渲染面回灌
        broken_prompt = prompts["G"] + "\n" + old
        assert check_b(broken_prompt, actions), (
            f"把 {old!r} 塞回渲染面之后 b 仍然绿 ⇒ 这一条是纸面通过")
        # ② 动作面回灌（`out_path` 那一段回到改前那句话）
        broken_actions = dict(actions)
        broken_actions["build_document"] = (
            broken_actions["build_document"].replace("别手写正文", "") + old)
        assert check_b(prompts["G"], broken_actions), (
            f"把 {old!r} 塞回动作面之后 b 仍然绿 ⇒ 动作面那一半不可达")


# ============================================================ d：四步只教一次
def check_d(text: str) -> list[str]:
    """G 的渲染面：四步序列只教一次，别处只能是能落地的回指（空 = 干净）。"""
    problems: list[str] = []
    items = _bullets(text)
    titles = [item for item in items if "少一步都不算完" in item]
    if len(titles) != 1:
        problems.append(f"权威的四步序列标题应当恰好 1 处，实得 {len(titles)} 处")
        return problems
    auth = titles[0]
    zero = [item for item in items if "⓪" in item]
    if len(zero) != 1 or zero[0] is not auth:
        problems.append(f"「⓪」应当只在权威那一处出现，实得 {len(zero)} 处")
    if G_STEP_TITLE not in auth:
        problems.append("权威那一处没写全标题「成稿是四步动作序列，少一步都不算完」")
    quoted = "「" + G_FOUR_STEP + "」"
    refs = [item for item in items if quoted in item and item is not auth]
    if not refs:
        problems.append(f"没有回指「{G_FOUR_STEP}」⇒ 手册那一处还在一份一份地教")
    if not any("不再重抄" in item or "不重抄" in item for item in refs):
        problems.append("回指那一处没写「不再重抄」（读起来像第二份教法）")
    # 除权威与带引号的回指之外，不许再有一处没加引号的教法
    for item in items:
        if G_FOUR_STEP in item and item is not auth and quoted not in item:
            head = item.splitlines()[0][:60]
            problems.append(f"还有一处没加引号的教法：{head}…")
    # 回指要能落到同一份提示词里的权威标题上
    if G_STEP_TITLE not in text:
        problems.append("回指指向的标题不在同一份提示词里 ⇒ 指针落不了地")
    return problems


def test_d_the_four_step_sequence_is_taught_once(prompts: dict[str, str]) -> None:
    """d：G 的四步序列只出现一次，其余处是指针、指针能落地。"""
    assert check_d(prompts["G"]) == [], "\n".join(check_d(prompts["G"]))


# ============================================================ e：H 的三张表合成一张
def _h_checklist_items(text: str) -> list[str]:
    return [item for item in _bullets(text) if "**审稿清单" in item]


def check_e(text: str) -> list[str]:
    """H 的渲染面：审稿清单只剩一处标题，重复条目变少（空 = 干净）。"""
    problems: list[str] = []
    tables = _h_checklist_items(text)
    if len(tables) != 1:
        problems.append(f"「审稿清单」标题应当恰好 1 处，实得 {len(tables)} 处")
        return problems
    table = tables[0]
    saved = BEFORE_H_CHECKLIST_CHARS - len(table)
    if saved < MIN_H_SAVED:
        problems.append(
            f"合并后只有 {len(table)} 字（改前 {BEFORE_H_CHECKLIST_CHARS}），只省了 {saved} 字 "
            f"< {MIN_H_SAVED} ⇒ 重复条目没真的去掉")
    for needle, why in H_DUP_ITEMS:
        if table.count(needle) != 1:
            problems.append(f"重复条目 {needle!r} 出现 {table.count(needle)} 次（应当 1 次）")
        if why not in table:
            problems.append(f"重复条目 {needle!r} 没写清为什么在这里（缺 {why!r}）")
    # 改前那三张表的标题各自都不许再在渲染面里出现
    for old in ("审稿清单（四条，逐条打勾；答不上就是没审）",
                "审稿清单（正文禁令，六项逐条打勾）",
                "审稿清单（骨架与证明粒度）"):
        if old in text:
            problems.append(f"旧表头还在：{old!r}")
    return problems


def test_e_the_three_review_tables_are_one(prompts: dict[str, str]) -> None:
    """e：H 的「审稿清单」只剩一处标题，重复条目 ≥400 字（现算）。"""
    assert check_e(prompts["H"]) == [], "\n".join(check_e(prompts["H"]))
    # 现算读数（报告与判据同一组数）
    table = _h_checklist_items(prompts["H"])[0]
    assert len(table) <= BEFORE_H_CHECKLIST_CHARS - MIN_H_SAVED


# ============================================================ f：H 点名两件扫描工具
def check_f(text: str) -> list[str]:
    """H 的渲染面：教法那一段点名两件扫描工具、且不再有"一件一件要"禁令（空 = 干净）。"""
    problems: list[str] = []
    items = _bullets(text)
    mech = [item for item in items if H_MECH_HEAD in item]
    if len(mech) != 1:
        problems.append(f"「{H_MECH_HEAD}」那一段应当恰好 1 处，实得 {len(mech)} 处")
        return problems
    para = mech[0]
    for name in H_SCAN_TOOLS:
        if name not in para:
            problems.append(f"教法那一段没点名 {name!r}（面内有这件工具却不教它）")
    if "先用手上的扫描工具" not in para:
        problems.append("没写「先用手上的扫描工具，缺什么再要」")
    for ban in H_BANS:
        if ban in text:
            problems.append(f"H 的渲染面仍有禁令 {ban!r}（与面内两件扫描工具打架）")
    return problems


def test_f_h_names_the_two_scanners_and_drops_the_ban(prompts: dict[str, str]) -> None:
    """f：`review.scan(kinds=[…])` / `review.scan_document` 被点名，禁令消失。"""
    assert check_f(prompts["H"]) == [], "\n".join(check_f(prompts["H"]))


def test_g_reverting_the_scan_paragraph_turns_f_red(prompts: dict[str, str]) -> None:
    """g（反真空）：把禁令塞回去 / 删掉两件工具名 ⇒ f 必红。"""
    text = prompts["H"]
    # ① 塞回改前那句禁令
    broken = text + "\n别一件一件去要旧工具，更别在正文里自己数。"
    assert check_f(broken), "把「别一件一件去要旧工具」塞回去之后 f 仍然绿 ⇒ f 不可达"
    # ② 把两件工具名从教法那一段摘掉（面内 TOOL_* 那一份还在，但 f 不该被它喂饱）
    items = _bullets(text)
    mech = [item for item in items if H_MECH_HEAD in item][0]
    stripped = mech
    for name in H_SCAN_TOOLS:
        stripped = stripped.replace(name, "")
    broken2 = text.replace(mech, stripped)
    assert broken2 != text, "反真空没摘到那一段"
    assert check_f(broken2), (
        "把两件工具名从教法那一段摘掉之后 f 仍然绿 ⇒ f 读的是工具面，不是教法")


# ============================================================ h：总字数不增加
def test_h_the_two_prompts_do_not_grow(prompts: dict[str, str],
                                       section_chars: dict[str, dict[str, int]]) -> None:
    """h：G / H 的提示词不增加（本角色自己那两段逐段现算；整份读数见报告）。

    判段不判整份的理由写在 `BEFORE_SECTIONS` 上方：同一条树里别的路在改共用段，
    整份字数会跟着它们动，而本路只动 `ROLE_POLICY` 与 `SKILLS_INDEX` 这两段。
    """
    problems: list[str] = []
    totals: dict[str, tuple[int, int]] = {}
    for role in ("G", "H"):
        names = tuple(BEFORE_SECTIONS[role])
        missing = [name for name in names if name not in section_chars[role]]
        if missing:
            problems.append(f"{role}: 段读不到 {missing}（判据没有落脚点）")
            continue
        before = sum(BEFORE_SECTIONS[role].values())
        after = sum(section_chars[role][name] for name in names)
        totals[role] = (before, after)
        if after > before:
            problems.append(f"{role}: 改前 {before} → 改后 {after}（增加了）")
    if len(totals) == 2:
        before_all = sum(v[0] for v in totals.values())
        after_all = sum(v[1] for v in totals.values())
        if after_all > before_all:
            problems.append(f"两角色合计：改前 {before_all} → 改后 {after_all}（增加了）")
    assert problems == [], "\n".join(problems)
    # 正控：这一条不是"两边都是 0"——两段都在、量级落在审计那一档上
    assert section_chars["G"]["SKILLS_INDEX"] > 10000, section_chars["G"]
    assert section_chars["G"]["ROLE_POLICY"] > 10000, section_chars["G"]
    assert section_chars["H"]["SKILLS_INDEX"] > 5000, section_chars["H"]
    # 附：整份渲染仍然远大于 5000（`BEFORE_CHARS` 是报告里那张整份表的口径）
    for role in ("G", "H"):
        assert len(prompts[role]) > 50000, (role, len(prompts[role]))


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
