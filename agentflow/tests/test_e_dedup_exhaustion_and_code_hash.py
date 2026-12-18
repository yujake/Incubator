# -*- coding: utf-8 -*-
"""判据：E 的两把指纹尺只有一把、穷举协议只剩一处权威（FIXEDEDUP，2026-11-28）。

## 这一份钉的是什么

审计 `temp/audit-bef/REPORT.md` §E（CE-3 / PE-3 / TE-1）的两条读数：

| # | 审计读数（改前，2026-11-28 现场复算） | 改后口径（2026-12-09 R-3 统一） |
|---|---|---|
| ① | `verify.code_hash` 给 sha256 前 16 位、`fs.stat` 给完整 64 位 —— 同一个文件两个指纹，两处各写一套、互不认（CE-3 / PE-3） | `verify.code_hash` 与 `fs.stat` 都回 64 位整串；16 位只作为历史行的前缀形态被读兼容（`schema.same_code_hash` / `webui.readers.code_consistency`） |
| ② | 穷举协议在 policy（L73，1,925 字）与 skills（L705 起，4,637 字）各写一遍（TE-1） | 权威只剩 policy 那一条（L73，3,011 字）；skills 改成指针 + 这一趟的清单（1,462 字） |

## 为什么改选 64 位（2026-12-09 推翻 2026-11-28 的 (b)）

改前那一轮选了 (b)：把 16 位定义成「长哈希的头 16 位」、读侧按前缀认同一份。它解决了
"两处互不认"，但没有解决写侧的契约分家：`schema.Experiment.voided_code_to` 声明要
「整串」，而写侧只产出 16 位；撤销的逐字校验于是拿模型自己填的 16 位/路径去拼期望串，
真机 22/22 条撤销拒信全栽在自指上（`temp/probe-e-submit/REPORT.md` R-3 / R-4）。

业主 2026-12-09 裁定「均派修」：统一成 64 位整串。历史 16 位行不重写（存量数据），
但读侧（`same_code_hash` / `code_consistency`）按前缀继续认同一份 ⇒ 旧行不会被判成
"脚本改了"。

## 判据 a–f（每条都带正控；反真空是 b / f）

- a：两把尺的关系被钉住 —— 行为（现算：短 = 长[:16]，且 `fs.stat` 回完整 64 位、
  历史 16 位行按前缀读成 `match`）+ 文本（渲染面里两侧都写清同一关系，且互相点名）；
- b：反真空 —— 把关系改坏（两侧各写一套、互不点名）⇒ a 必红；
- c：穷举协议的权威表述只出现一处（按段首/首句定位，现算）：标题只 1 处、
  六款锚点各只 1 处、且全在 `ROLE_POLICY`；`SKILLS_INDEX` 只有指针（带「」的标题引用 + 「不重抄第二遍」）；
- d：改后渲染面里仍能读到两处原文里的每一条规则（对照表；缺一条红）；
- e：E 的提示词总字数减少（现算；两段分读 + 整份）；
- f：反真空 —— 把 skills 那段整段删掉而不留指针 ⇒ d 必红。

## 口径（复算得出来）

- 渲染 = 真装配（`Store` + `build_registry(store=…, workspace_root=…)`）+ 真渲染
  （`AP.system_prompt("E")`），与 `temp/fixededup/probe_render_e.py` 同一条路；
- 钉住 Lean 关档（改前那两个字数就是这一档量的）：进 ⇒ 钉 `AGENTFLOW_LEAN_ENABLED=0`
  + `AP.reset_toolchain_readings()`；断 ⇒ 装配读数里读到 `formal_tools` 这一档被摘掉；
  出 ⇒ 还原环境变量并重置（R9：进/断/出）；
- 段单位：policy 的一条 = 渲染出来的一行 `- 穷举要按一份协议跑…`；skills 那一份 =
  `### <title>` 到下一份手册的标题之前（手册正文自己带 `###` 小标题，不能拿 `### ` 当边界）。
"""
from __future__ import annotations

import hashlib
import os
import pathlib
import sys

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_prompts as AP          # noqa: E402
from agentflow import agent_skills as AS           # noqa: E402
from agentflow import settings as SET              # noqa: E402
from agentflow.promptkit import Scope              # noqa: E402
from agentflow.store import Store                  # noqa: E402
from agentflow.tools import build_registry         # noqa: E402
from agentflow.tools import verify_tools as VT     # noqa: E402
from agentflow.webui import readers as R           # noqa: E402

#: 权威表述的段首（唯一一处：policy 那一颗 bullet 的开头）。
AUTHORITY = "穷举要按一份协议跑"

#: 协议六款的段首锚点（每一款只许在权威那一处出现一次）。
CLAUSE_ANCHORS: tuple[str, ...] = (
    "① 跑之前先报三件套",
    "② 证明栏只写",
    "③ 跑出穷举证据之后",
    "④ 不完全的实验",
    "⑤ 普通数值实验也落一份手稿",
    "⑥ 拿到 V 的签之后",
)

#: 改前读数（2026-11-28 现场：`temp/fixededup/readings_before_E.json`；
#: Lean 关档、真装配 + 真渲染）。
#: - policy 那一行 = 1,925 字（`- ` + 1,923）；skills 那一份 = 4,637 字；
#: - 两段合计 6,562；整份 58,895。
BEFORE = {
    "policy": 1925,
    "skills": 4637,
    "blocks": 1925 + 4637,
    "prompt": 58895,
}

#: 规则表：`(id, 改前只出现在哪一处, 改后渲染面里必须读得到的片段)`。
#: 出处 = "P"（policy）/ "S"（skills）；"改后只在一处"的那几条是特意留给 f 当靶子的
#: （skills 那几格是 E 自己的操作细节，不在协议之列，删掉它 d 就该红）。
#:
#: e 的口径：两段合计至少省这么多（改前 6,562 字，改后 4,473 ⇒ 省 2,089）。
MIN_SAVED = 1500
RULES: tuple[tuple[str, str, str], ...] = (
    ("R1", "P", "穷举、签名是那份程序"),
    ("R2", "P", "搜索空间（多大"),
    ("R3", "P", "顶格参数"),
    ("R4", "P", "边界处理"),
    ("R5", "P", "缺一件就不算穷举"),
    ("R6", "P", "`observations[\"design\"]`"),
    ("R7", "P", "署名 `作者：E`"),
    ("R8", "P", "报告没落成或三块不齐"),
    ("R9", "P", "E → V 是直接边"),
    ("R10", "P", "不给 `statement_id`"),
    ("R11", "P", "numeric_evidence_reviewed_not_signed"),
    ("R12", "P", "真凭据是 **V 台账那一行**"),
    ("R13", "P", "你自己签不了"),
    ("R14", "S", "按正文 sha 认领"),
    ("R15", "S", "V 的签盖在"),
    ("R16", "S", "七项机械会审"),
    ("R17", "S", "签到位才算过"),
    ("R18", "S", "一稿一签"),
    ("R19", "P", "收工门按签拦"),
    ("R20", "P", "`via=sign_issued`"),
    ("R21", "P", "别空转"),
    ("R22", "P", "不许自己把这一条的等级报到 `theorem`"),
    ("R23", "S", "只升不降"),
    ("R24", "S", "`manuscripts/E/e-num-<E稿号>.md`"),
    ("R25", "P", "这一族**不过 V"),
    ("R26", "P", "父是 D 就报 D"),
    ("R27", "P", "索引四格"),
    ("R28", "P", "不要自己去找 B 的"),
    ("R29", "S", "形态闸"),
    ("R30", "S", "- 证明号："),
    ("R31", "S", "`#p1`"),
    ("R32", "S", "省略"),
    ("R33", "S", "签名者=secretary:E"),
    ("R34", "S", "identity_state"),
    ("R35", "S", "resolved"),
    ("R36", "S", "unmatched"),
    ("R37", "S", "legacy"),
    ("R38", "S", "九格"),
    ("R39", "S", "`手稿号`"),
    ("R40", "S", "numeric / symbolic / exhaustive_search"),
    ("R41", "S", "不派 V"),
    ("R42", "S", "不拿签"),
    ("R43", "S", "cross_check"),
    ("R44", "S", "strong_conjecture"),
    ("R45", "S", "proof_review"),
    ("R46", "S", "按通道"),
    ("R47", "S", "不要求先有一份"),
    ("R48", "S", "第二阶段"),
    ("R49", "S", "同一份正文"),
    ("R50", "S", "defect_step"),
    ("R51", "S", "missing_material"),
)


# ============================================================ 渲染面（真装配 + 真渲染）
def _render(root: pathlib.Path) -> dict[str, object]:
    """三态纪律（R9）：钉 Lean 关档 → 断言真的关着 → 退出时还原进这一档。"""
    saved = os.environ.get(SET.ENV_LEAN_ENABLED)
    os.environ[SET.ENV_LEAN_ENABLED] = "0"
    AP.reset_toolchain_readings()
    try:
        st = Store(root)
        st.init()
        build = build_registry(store=st, workspace_root=str(root))
        # 断：关档真的生效（不是"以为钉了"）
        assert "formal_tools" in (build.lean_off or ()), (
            f"Lean 关档没钉住 ⇒ 这一条测的不是改前那一档（lean_off={build.lean_off!r}）")
        text = AP.system_prompt("E", registry=build.registry, workspace_root=str(root))
        asm = AP.role_prompt_registry("E", registry=build.registry,
                                      workspace_root=str(root)).assemble(Scope(role="E"))
        sections = {sec.name: sec.render(asm.scope) for sec in asm.sections}
        assert len(text) > 10000, f"E 的渲染只有 {len(text)} 字 ⇒ 判据没有落脚点"
        return {"text": text, "sections": sections, "registry": build.registry,
                "root": root}
    finally:
        AP.reset_toolchain_readings()
        if saved is None:
            os.environ.pop(SET.ENV_LEAN_ENABLED, None)
        else:
            os.environ[SET.ENV_LEAN_ENABLED] = saved


@pytest.fixture(scope="module")
def prompts(tmp_path_factory: pytest.TempPathFactory) -> dict[str, object]:
    root = tmp_path_factory.mktemp("fixededup") / "ws"
    return _render(root)


# ============================================================ 定位两段（现算）
def _authority_items(text: str) -> list[str]:
    """渲染面里以权威段首开头的 bullet（policy 的条目渲染成一行一条）。"""
    prefix = "- **" + AUTHORITY + "**"
    return [line for line in text.splitlines() if line.startswith(prefix)]


def _skill_title() -> str:
    return next(s.title for s in AS.skills_for("E") if s.slug.startswith("穷举证明"))


def _skill_block(text: str) -> tuple[int, int, str]:
    """`### <title>` 到下一份 E 手册的标题之前：`(起行, 止行, 正文)`。

    边界不能认 `### `：手册正文自己带 `### …` 小标题（这一份就有两处）。
    """
    lines = text.split("\n")
    heads = {f"### {s.title}" for s in AS.skills_for("E")} - {f"### {_skill_title()}"}
    start = next(i for i, line in enumerate(lines) if line == f"### {_skill_title()}")
    end = next((i for i in range(start + 1, len(lines)) if lines[i] in heads), len(lines))
    return start + 1, end, "\n".join(lines[start:end])


def _strip_skill_block(text: str) -> str:
    """把 skills 那一份整段删掉（不留指针）—— f 的靶子。"""
    lines = text.split("\n")
    start = next(i for i, line in enumerate(lines) if line == f"### {_skill_title()}")
    heads = {f"### {s.title}" for s in AS.skills_for("E")} - {f"### {_skill_title()}"}
    end = next((i for i in range(start + 1, len(lines)) if lines[i] in heads), len(lines))
    return "\n".join(lines[:start] + lines[end:])


# ============================================================ a：两把尺的关系
def _tool_line(text: str, name: str) -> str:
    prefix = f"- {name}："
    for line in text.splitlines():
        if line.startswith(prefix):
            return line
    return ""


def check_a_text(text: str) -> list[str]:
    """渲染面里两侧都写清「sha256 是 64 位整串、两件同一把尺」（空 = 干净）。

    只有 `code_hash` 那一侧点名 `fs.stat`：`fs.stat` 在所有角色面上、而 `code_hash`
    只在 E/F/G/H/L 等角色面上，所以 `fs.stat` 那一行不许点名 `verify.code_hash`
    （判据 `test_the_rendered_prompt_names_only_its_own_tools` 会红）；它只写能力与关系。
    """
    problems: list[str] = []
    code = _tool_line(text, "verify.code_hash")
    stat = _tool_line(text, "fs.stat")
    if not code:
        problems.append("渲染面里没有 `verify.code_hash` 那一行")
    else:
        for needle in ("64 位", "sha256", "fs.stat", "整串"):
            if needle not in code:
                problems.append(f"`verify.code_hash` 那一行没写 {needle!r}（长哈希那一侧没交代）")
        if "前 16 位" in code or "短哈希" in code:
            problems.append("`verify.code_hash` 那一行还在教 16 位/短哈希（R-3 已统一成 64 位整串）")
    if not stat:
        problems.append("渲染面里没有 `fs.stat` 那一行")
    else:
        for needle in ("64", "sha256", "整串"):
            if needle not in stat:
                problems.append(f"`fs.stat` 那一行没写 {needle!r}（长哈希那一侧没交代）")
        if "16 位短哈希" in stat:
            problems.append("`fs.stat` 那一行还在教 16 位短哈希（写侧已不再产出它）")
        if " `verify.code_hash`" in stat:
            problems.append("`fs.stat` 那一行点名了 `verify.code_hash` —— 它不是所有角色面上的工具"
                            "（`test_the_rendered_prompt_names_only_its_own_tools` 会红）")
    return problems


def _fingerprints(root: pathlib.Path) -> dict[str, str]:
    """造一份脚本，分别用 E 的口径（`verify.code_hash`）与 `fs.stat` 取指纹。"""
    rel = "code/exp/dedup_probe.py"
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = "print('dedup probe')\n".encode("utf-8")
    path.write_bytes(payload)
    return {"rel": rel, "short": VT.code_hash(path),
            "full": hashlib.sha256(payload).hexdigest()}


def test_a_the_two_fingerprint_rulers_are_one(prompts: dict[str, object]) -> None:
    """a：行为（现算）+ 文本（渲染面）两头都钉住同一个关系。"""
    root = pathlib.Path(str(prompts["root"]))
    got = _fingerprints(root)
    # 行为：两件都给 64 位整串，且与 `fs.stat` 是同一个值
    assert len(got["full"]) == 64, got
    assert got["short"] == got["full"], (
        f"`verify.code_hash` 与 `fs.stat` 不是同一把尺（R-3 要求 64 位整串）：{got}")
    res = prompts["registry"].call("fs.stat", {"path": got["rel"]}, role="E")
    assert res.ok, res
    assert res.data["sha256"] == got["full"], (res.data.get("sha256"), got["full"])
    # 历史 16 位按前缀读成同一份（读侧唯一判据 `code_consistency`）
    row = {"experiment_id": "000001", "code_path": got["rel"], "code_hash": got["full"][:16]}
    assert R.code_consistency(row, got["full"]) == R.SHA_MATCH, row
    assert R.code_consistency(row, "0" * 64) == R.SHA_MISMATCH, row
    # 文本：两侧都写清（渲染面里两个工具行都在 E 的提示词上）
    text = str(prompts["text"])
    problems = check_a_text(text)
    assert problems == [], "\n".join(problems)
    # 正控：这两行真的在这份渲染面里（不是"没东西可判"）
    assert _tool_line(text, "verify.code_hash") and _tool_line(text, "fs.stat")


def test_b_each_side_writing_its_own_ruler_turns_a_red(prompts: dict[str, object]) -> None:
    """b（反真空）：回到「各写一套、互不认」⇒ 同一个判定必须报。"""
    text = str(prompts["text"])
    code = _tool_line(text, "verify.code_hash")
    stat = _tool_line(text, "fs.stat")
    broken = text.replace(code, "- verify.code_hash：计算工作区内一个脚本文件的 sha256"
                                "（前 16 位），用于实验的可复现性绑定。")
    broken = broken.replace(stat, "- fs.stat：查看路径的大小 / 类型 / 修改时间；文件另给 sha256。")
    assert broken != text, "反真空没换到那两行"
    problems = check_a_text(broken)
    assert problems, "两侧各写一套之后判定仍然绿 ⇒ a 没在量「互认」"
    assert any("fs.stat" in p for p in problems), problems
    assert any("verify.code_hash" in p for p in problems), problems


# ============================================================ c：权威只一处
def check_c(prompt: str, policy: str, skills: str) -> list[str]:
    """权威表述只出现一处（标题 1 处 + 六款锚点各 1 处，且都在 policy）。"""
    problems: list[str] = []
    items = _authority_items(prompt)
    if len(items) != 1:
        problems.append(f"「{AUTHORITY}」的权威表述应当恰好 1 处，实得 {len(items)} 处")
        return problems
    if items[0] not in policy:
        problems.append("那一处权威不在 `ROLE_POLICY` 里（放错了段）")
    # 手册那一侧不许再有第二颗权威 bullet（哪怕整段提示词里数得出来）
    if _authority_items(skills):
        problems.append("手册那一份里也有一颗「穷举要按一份协议跑」bullet（第二份权威）")
    for anchor in CLAUSE_ANCHORS:
        count = prompt.count(anchor)
        if count != 1:
            problems.append(f"款首 {anchor!r} 在渲染面里出现 {count} 次（应当 1 次）")
        elif anchor not in policy:
            problems.append(f"款首 {anchor!r} 不在 `ROLE_POLICY` 里")
    # 手册那一侧只许是指针：带「」的标题引用 + 「不重抄第二遍」
    quoted = "「" + AUTHORITY + "」"
    if quoted not in skills:
        problems.append(f"手册里没有指回权威的 {quoted} ⇒ 指针落不了地")
    if "不重抄第二遍" not in skills:
        problems.append("手册里没写「不重抄第二遍」（读起来像第二份权威）")
    for anchor in CLAUSE_ANCHORS:
        if anchor in skills:
            problems.append(f"手册里又抄了一遍 {anchor!r}（第二份权威）")
    return problems


def test_c_the_protocol_is_authoritative_in_exactly_one_place(prompts: dict[str, object]) -> None:
    """c：穷举协议的权威表述只出现一处（按段首/首句定位，现算）。"""
    sections = prompts["sections"]
    got = check_c(str(prompts["text"]), sections["ROLE_POLICY"], sections["SKILLS_INDEX"])
    assert got == [], "\n".join(got)
    # 正控：权威那一处真的读得到（不是"没东西可判"）
    assert AUTHORITY in str(prompts["text"])


def test_c2_putting_a_second_copy_in_the_manual_turns_c_red(prompts: dict[str, object]) -> None:
    """c 的反真空：往手册里塞回第二份权威 ⇒ c 红。"""
    sections = prompts["sections"]
    extra = ("\n\n- **穷举要按一份协议跑**：① 跑之前先报三件套 —— 搜索空间 / 穷尽的判据 / 边界处理。")
    poisoned_skills = sections["SKILLS_INDEX"] + extra
    poisoned_prompt = str(prompts["text"]).replace(
        sections["SKILLS_INDEX"], poisoned_skills)
    got = check_c(poisoned_prompt, sections["ROLE_POLICY"], poisoned_skills)
    assert got, "手册里塞回第二份权威，c 仍然绿 ⇒ c 是纸面通过"
    assert any("应当恰好 1 处" in p or "又抄了一遍" in p or "第二份权威" in p for p in got), got


# ============================================================ d：规则一条不丢
def _rules_missing(text: str) -> list[tuple[str, str, str]]:
    return [(rid, src, needle) for rid, src, needle in RULES if needle not in text]


def test_d_every_original_rule_is_still_readable(prompts: dict[str, object]) -> None:
    """d：两处原文里的每一条规则，改后渲染面里仍读得到（对照表在报告 §4）。"""
    text = str(prompts["text"])
    missing = _rules_missing(text)
    assert missing == [], "改后读不到的规则：\n" + "\n".join(map(str, missing))
    # 反真空：规则表本身不是空表，且每条 needle 都真的有内容
    assert len(RULES) >= 45, len(RULES)
    assert all(needle.strip() for _rid, _src, needle in RULES)
    # 正控：确实存在「只在 skills 那一份里读得到」的规则 —— 否则 f 的靶子是空的
    policy = str(prompts["sections"]["ROLE_POLICY"])
    skills = _skill_block(text)[2]
    only_skills = [rid for rid, _src, needle in RULES
                   if needle in skills and needle not in policy]
    assert len(only_skills) >= 8, (
        f"只在手册里读得到的规则只有 {only_skills} ⇒ f 的靶子太薄（或规则被搬光了）")
    # 这些名字必须在两侧都逐字一致（另一条路 fix-bef-text 的三处枚举判据读它）
    assert "numeric / symbolic / exhaustive_search" in policy
    assert "numeric / symbolic / exhaustive_search" in skills


def test_f_deleting_the_manual_without_a_pointer_turns_d_red(prompts: dict[str, object]) -> None:
    """f（反真空）：把 skills 那一份整段删掉、不留指针 ⇒ d 必红。"""
    text = str(prompts["text"])
    stripped = _strip_skill_block(text)
    assert stripped != text, "反真空没删到那一份手册"
    # 动作行现在会挂 `；手册：《title》` 指针；删手册后标题仍可能出现在指针里，
    # 所以这里核「手册那一节的标题行 `### <title>` 不在了」，不是全文不许出现 title。
    assert f"### {_skill_title()}" not in stripped, "手册正文标题行还在 ⇒ 没删干净"
    missing = _rules_missing(stripped)
    assert missing, "整段删掉之后 d 仍然绿 ⇒ d 没在量手册那一份的规则"
    missing_ids = {rid for rid, _src, _needle in missing}
    # 删掉的正是在手册里那几条（policy 里有的不该跟着消失）
    assert {"R30", "R33", "R34"} <= missing_ids, sorted(missing_ids)
    policy = str(prompts["sections"]["ROLE_POLICY"])
    assert [m for m in _rules_missing(policy) if m[1] == "P"] == [], (
        "policy 那一份删手册后也不齐 ⇒ 反真空混进了别的红：\n"
        + "\n".join(map(str, _rules_missing(policy))))


# ============================================================ e：字数只减不增
def test_e_the_protocol_blocks_and_the_prompt_shrank(prompts: dict[str, object]) -> None:
    """e：穷举那两段与整份提示词都变短（现算；改前读数钉在 `BEFORE`）。"""
    text = str(prompts["text"])
    policy_items = _authority_items(text)
    assert len(policy_items) == 1
    after_policy = len(policy_items[0])
    after_skills = len(_skill_block(text)[2])
    after_blocks = after_policy + after_skills
    problems = []
    if after_policy > 3200:
        problems.append(f"权威那一处 {after_policy} 字（改前 {BEFORE['policy']}，上限 3,200）")
    if after_skills > 1700:
        problems.append(f"手册那一份 {after_skills} 字（改前 {BEFORE['skills']}，上限 1,700）")
    saved = BEFORE["blocks"] - after_blocks
    if saved < MIN_SAVED:
        problems.append(f"两段合计只省了 {saved} 字"
                        f"（要求 ≥ {MIN_SAVED}；改前 {BEFORE['blocks']}，改后 {after_blocks}）")
    if len(text) >= BEFORE["prompt"]:
        problems.append(f"整份提示词没有变短：改前 {BEFORE['prompt']}、改后 {len(text)}")
    assert problems == [], "\n".join(problems)
    # 正控：两段都在、量级落在改前那一档附近（不是"量到了 0"）
    assert after_policy > 2000 and after_skills > 800
