# -*- coding: utf-8 -*-
"""判据：G 的软约束（读者视角自检五条）在渲染面上真的存在，且不许钉死成阈值。

## 业主口径（2026-11-26 逐字）

    「软的规范性问题，你需要做提示词约束（不钉死）。一切改动需要证据，一切形状基于事实。」

## 五条各治哪一类毛病（取证读数见 agentflow/temp/gpromptsoft/REPORT.md）

| # | 软问题 | 只读取证读数 |
|---|---|---|
| 1 | 证据状态在摘要 / 导言 / 每个证明后 / 附录各说一遍 | 正文 12 处声明覆盖 4 个对象（3 次每对象）；claims 台账只有 4 条 disclaimer ⇒ 结构只逼出 4 处，多出来的是作者加的 |
| 2 | 摘要同时装两个定理 + 一个 remark + 目标猜想未证 | 渲染 226 词 / 5 句，正文第一屏在页高 49.5% 处结束 |
| 3 | 结果清单三处、缺口清单两处各数一遍 | 三缺口的两份说法 4-gram 重合 1/148 —— 是改写式重复，不是复制 |
| 4 | 写作规范元话语占正文 | 一段 92 词，位于导言末尾 |
| 5 | 引理与主线挂接没写清 | 那条引理在正文里 0 次进入任何证明；6 次被引用全在讲「它与目标的关系」 |

## 判据（每条都给反真空）

a. G 的渲染面逐字出现五条锚点；
b. 逐条删掉锚点所在的那一句 ⇒ 同一条读法必红（五条各一遍）；
c. 政策 / 共用段 / G 手册里 0 个真机名与项目路径；塞进字符串 ⇒ 必红，只塞进注释 ⇒ 绿；
d. 不许机械阈值：G 的 policy 与那五条里 0 个数字阈值；塞「不得超过 200 词」⇒ 必红；
e. specs 每份不超过 800 行；十一个角色仍有停手规则与工具面；
f. G 的教法总量不越 p333 的读数（policy 字符串字节，HEAD 为 11808）。

零模型调用、零网络；只读源码与渲染面。
"""
from __future__ import annotations

import ast
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import agentflow.specs.g as GSPEC                  # noqa: E402
from agentflow import agent_prompts as AP          # noqa: E402
from agentflow import agent_skills as AS           # noqa: E402
from agentflow import schema as S                  # noqa: E402

#: 五条软约束的锚点（逐字；提示词与手册两处都要有）。
#: 锚点取每一句里最不容易被改写的半句 —— 换一种说法就等于这条判据要重判。
SOFT: tuple[tuple[str, str], ...] = (
    ("证据状态在正文里只在一处说清楚", "① 声明不重复"),
    ("摘要只写问题、证明了什么、没做到什么", "② 摘要写什么不写什么"),
    ("结果清单与缺口清单各自只在一处展开", "③ 结果与缺口各自的展开处"),
    ("写作规范不占正文", "④ 元话语不占正文"),
    ("引理要写明它在证明链的哪一步被用", "⑤ 引理与主线的挂接"),
)

#: 那一段的起止（用整句定位，不靠行号）。
BLOCK_START = "落笔后按读者视角自检"
BLOCK_END = "自检：旁人读完首屏，说得出贡献与缺口。"

#: 五个序号必须都在（少一个就是把某条并进了另一句）。
ORDINALS = ("①", "②", "③", "④", "⑤")

#: 真机名 / 项目路径的形状（R6：教法里只写一般化的习惯）。
#: 项目级路径锚在 `projects/<名字>/` 这一形态上：产品自己的 `out/package/main.tex`
#: 是通用落点、不算真机名，所以不在此列。
MACHINE = re.compile(
    r"sunflower-digest|digest-\d|projects/[A-Za-z0-9][A-Za-z0-9_.-]*/"
    r"|cube2|r34d|lp-ball|sylow")

#: 数字阈值的两族写法：中文比较词 + 数字 + 量词；数字区间 + 句。
THRESHOLD = re.compile(r"(不得超过|不超过|至多|至少)\s*\d+\s*(词|字|句|次|处|行|个)")
SENT_RANGE = re.compile(r"\d+\s*[–—-]\s*\d+\s*句")

#: 工具面名字的形状：软约束讲的是「写什么」，不该再教一遍「调哪件工具」。
TOOL_CALL = re.compile(r"`(doc|fs|conductor|table|clock)\.[a-z_]+")

#: G 的 policy 字符串字节上限 = p333（HEAD d8c6002d）的读数。
#: 这一格刻意是绝对值：抬它要另开一笔并写清为什么，不许顺手改大。
POLICY_BYTES_CEILING = 11808

#: 行数软基线（本仓既有口径）。
SPEC_LINES_CEILING = 800

#: 停手规则的开头（每个角色都读得到的那一段）。
STOP_RULE = "什么时候停、停下来怎么报"


# ============================================================ 小工具


@pytest.fixture(scope="module")
def registry():
    """与 scripts/recompute_prompt_digests.py 同一份装配（不带工作区的注册表）。"""
    from agentflow.tools import build_registry
    return build_registry().registry


def _render(registry, role: str = "G") -> str:
    return AP.system_prompt(role, registry=registry)


def _missing(text: str) -> list[str]:
    """返回文本里读不到的锚点（空 = 五条都在）。"""
    return [anchor for anchor, _issue in SOFT if anchor not in text]


def _soft_block(text: str) -> str:
    i = text.find(BLOCK_START)
    j = text.find(BLOCK_END)
    assert i >= 0 and j > i, "渲染面里找不到那五条的那一段（先修渲染，再判内容）"
    return text[i:j + len(BLOCK_END)]


def _policy_text() -> str:
    return "\n".join(GSPEC.SPEC.brief.policy)


def _manual_bodies() -> list[str]:
    return [skill.body for skill in AS.CATALOG["G"]]


def _machine_hits(texts) -> list[str]:
    hits: list[str] = []
    for text in texts:
        hits.extend(MACHINE.findall(text))
    return hits


def _string_constants(src: str) -> list[str]:
    """源码里的字符串常量（注释不在其中 —— 这正是「注释里可以留现场」的那一半）。"""
    out: list[str] = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.append(node.value)
    return out


def _policy_bytes(src: str) -> int:
    """`AgentBrief(policy=(...))` 里那些字符串常量加起来多少字节。"""
    total = 0
    found = False
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            if kw.arg != "policy":
                continue
            found = True
            total += sum(len(s.value) for s in ast.walk(kw.value)
                         if isinstance(s, ast.Constant) and isinstance(s.value, str))
    assert found, "源码里找不到 policy=(...) ⇒ 这条判据量的不是教法"
    return total


# ============================================================ a / b 锚点在渲染面


def test_a_the_g_render_carries_every_soft_anchor(registry) -> None:
    """a：五条锚点逐字出现在 G 的渲染提示词里（看渲染面，不看源码 —— R7）。"""
    text = _render(registry)
    assert len(text) > 5000, f"G 的渲染只有 {len(text)} 字符 ⇒ 这一条没有落脚点"
    missing = _missing(text)
    assert not missing, f"G 的渲染面读不到这些软约束：{missing}"
    block = _soft_block(text)
    for ordinal in ORDINALS:
        assert ordinal in block, f"那一段里没有序号 {ordinal} ⇒ 某一条被并掉或删掉了"


def test_a_the_same_anchors_are_in_the_manual(registry) -> None:
    """a 的第二落点：G 的手册里也有同一组锚点（手册是它按需翻的那一页）。"""
    text = "\n".join(_manual_bodies())
    assert len(text) > 2000, f"G 的手册只有 {len(text)} 字符 ⇒ 这一条没有落脚点"
    missing = _missing(text)
    assert not missing, f"G 的手册读不到这些软约束：{missing}"


def test_b_deleting_any_anchor_turns_the_reading_red(registry) -> None:
    """b：逐条删掉那一句里的锚点 ⇒ 同一条读法必须报出它（反真空，五条各一遍）。"""
    text = _render(registry)
    assert _missing(text) == [], "基线就不是绿的，反真空测的是别的东西"
    for anchor, issue in SOFT:
        assert anchor in text, (anchor, issue)
        broken = text.replace(anchor, "（删掉）")
        assert _missing(broken) == [anchor], (
            f"删掉「{issue}」的锚点之后读法没红 ⇒ 这条约束没有被真正判到")


# ============================================================ c 真机名不进教法


def test_c_no_machine_name_or_project_path_in_the_teaching(registry) -> None:
    """c：政策 / 共用段 / G 手册里 0 个真机名与项目路径。"""
    surfaces = {
        "specs/g.py 的 policy": _policy_text(),
        "agent_prompts 的共用段": AP.PAPER_PACK,
        "G 的手册": "\n".join(_manual_bodies()),
        "G 的渲染面": _render(registry),
    }
    for name, text in surfaces.items():
        hits = _machine_hits([text])
        assert not hits, f"{name} 里出现了真机名 / 项目路径：{sorted(set(hits))}"


def test_c_red_when_a_machine_name_is_stuffed_into_the_teaching() -> None:
    """c 的反真空：塞进字符串 ⇒ 必红；只塞进注释 ⇒ 绿（注释不进渲染面）。"""
    src = pathlib.Path(GSPEC.__file__).read_text(encoding="utf-8")
    probe = "projects/sunflower-digest-3/out/package/main.tex"
    assert _machine_hits([probe]), "扫描器认不出项目路径 ⇒ 上面那条是空判据"
    assert _machine_hits(_string_constants(src)) == [], "基线字符串常量里本来就有真机名"

    poisoned = src.replace("WRITING_SCOPE = (", f"# 现场：{probe}\nWRITING_SCOPE = (", 1)
    assert poisoned != src, "没塞进去 ⇒ 这一条测的不是注释"
    assert _machine_hits(_string_constants(poisoned)) == [], (
        "只写进注释也会被算进教法 ⇒ 注释里留现场的权利被剥夺了")


# ============================================================ d 不许机械阈值


def test_d_the_g_policy_carries_no_numeric_threshold() -> None:
    """d：G 的 policy 里 0 个数字阈值（摘要句数 / 声明次数这一类都不许钉）。"""
    policy = _policy_text()
    assert len(policy) > 8000, f"policy 只读到 {len(policy)} 字符 ⇒ 扫的不是教法"
    assert not THRESHOLD.findall(policy), f"policy 里出现了阈值写法：{THRESHOLD.findall(policy)}"
    assert not SENT_RANGE.findall(policy), f"policy 里出现了句数区间：{SENT_RANGE.findall(policy)}"


def test_d_the_soft_block_is_digit_free_and_says_so_in_words() -> None:
    """d 的第二半：那五条自己一个阿拉伯数字都没有 —— 判据用词写成「一处 / 一遍」。

    反真空：把「不得超过 200 词」塞进那一段 ⇒ 必红。
    """
    block = _soft_block(_render_soft())
    digits = re.findall(r".{0,6}\d.{0,6}", block)
    assert re.search(r"\d", block) is None, f"那五条里出现了数字：{digits}"
    assert not THRESHOLD.findall(block), "那五条里出现了阈值写法"

    broken = block.replace("摘要只写问题", "摘要不得超过 200 词、且只写问题", 1)
    assert broken != block
    assert THRESHOLD.findall(broken), "塞进阈值之后同一族写法没被抓到 ⇒ 这条纪律没被钉住"


def _render_soft() -> str:
    """渲染一份 G 的提示词（内部用：与 conftest 的 registry 夹具同一条装配）。"""
    from agentflow.tools import build_registry
    return AP.system_prompt("G", registry=build_registry().registry)


# ============================================================ e 体量与角色面


def test_e_every_spec_file_stays_under_the_line() -> None:
    """e：`specs/*.py` 每份不超过 800 行（本仓既有软基线，不许为一个角色抬）。"""
    specs = sorted((SRC / "agentflow" / "specs").glob("*.py"))
    assert len(specs) >= 10, f"只找到 {len(specs)} 份 spec ⇒ 判据可能在扫空集"
    over = {p.name: len(p.read_text(encoding="utf-8").splitlines())
            for p in specs if len(p.read_text(encoding="utf-8").splitlines()) > SPEC_LINES_CEILING}
    assert not over, f"这些 spec 越过 {SPEC_LINES_CEILING} 行：{over}"


def test_e_all_eleven_roles_still_carry_stop_rules_and_a_tool_surface(registry) -> None:
    """e：十一个角色都还有停手规则与工具面（改 G 的教法不许把别的角色改瘦）。"""
    roles = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)
    assert len(roles) == 11, f"角色数变了：{roles}"
    thin: list[str] = []
    for role in roles:
        text = AP.system_prompt(role, registry=registry)
        if len(text) < 800 or STOP_RULE not in text or not AP.tools_lines(role, registry):
            thin.append(f"{role}（{len(text)} 字符）")
    assert not thin, f"这些角色丢了停手规则或工具面：{thin}"


# ============================================================ f 教法总量


def test_f_the_g_teaching_does_not_grow_past_the_p333_reading() -> None:
    """f：G 的 policy 字符串总量不越 p333 的读数（新加五条、就得把旧句精简掉）。"""
    src = pathlib.Path(GSPEC.__file__).read_text(encoding="utf-8")
    got = _policy_bytes(src)
    assert got <= POLICY_BYTES_CEILING, (
        f"G 的 policy 有 {got} 字节，越过 p333 的 {POLICY_BYTES_CEILING} 字节 —— "
        "先精简旧句，不许直接抬这条线")


def test_f_the_soft_block_does_not_teach_mechanism(registry) -> None:
    """f 的第二半：那五条讲「写什么」，不再教一遍「调哪件工具」。

    反真空：把一件工具名塞进那一段 ⇒ 必红。
    """
    block = _soft_block(_render(registry))
    assert not TOOL_CALL.findall(block), f"软约束里出现了工具名：{TOOL_CALL.findall(block)}"
    assert TOOL_CALL.findall(block + " `doc.build_document`"), "工具名扫描器认不出 ⇒ 这条是空判据"


# ============================================================ 渲染面的反真空


def test_the_render_is_the_real_one(registry) -> None:
    """反真空：G 的渲染面里确实有论文体例那一段（不是只渲染了骨架）。"""
    text = _render(registry)
    for needle in ("论文是写给同行的数学文本", "第 3 节的合格线", "Appendix A: Computational evidence"):
        assert needle in text, f"G 的渲染面里读不到 {needle!r} ⇒ 上面几条判的可能不是那份提示词"
