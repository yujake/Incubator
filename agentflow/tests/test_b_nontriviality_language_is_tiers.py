# -*- coding: utf-8 -*-
"""判据（D-48）：B 的提示词只用「非平凡性档位 T0–T4 ＋ 未判」，不再留"是否太平凡"那一栏。

## 这条判据守什么

业主 2026-10-24 的原话：「B侧收录为什么还是有"是否太平凡"这栏？不是已经被T0到T4取代了吗？」

行为侧早就对了（拒绝码 `statement_too_trivial` 在 `agent_b/register_statement.py` 与
`schema.py` 里已无产生点），错的是措辞：B 的政策与立场里仍写着"判太平凡就降为 T0"、
"提交时要写清为什么它不平凡"、"秘书判「太平凡/合格」"——两套语言并存，读的人（人也是、
模型也是）会以为还有一道"收不收"的关，而它已经变成"判哪一档"。

## 判据四条

1. `specs/b.py` 里零命中 `(?<!非)平凡` —— 源码与注释一律算。2026-11-12 起
   不再有"历史留痕注释"豁免：E4 清扫已按设计把那些裁定引语删掉，整份文件现在是
   零命中；再留一条豁免就是一条没有对象的暗门（"注释里藏措辞"不再有任何放行通道）；
2. B 的职责声明（`agent_prompts.ROLE_BRIEFS["B"]` 的 duty / boundary / policy /
   signature_error / deliverable / stance）里零命中；
3. 负控（不许把档位口径一起删掉）：`T0`、`T4`、`T0–T4`、`非平凡性档位`、`未判`
   这五样仍在 B 的声明里；
4. 反真空：往声明里塞回一句"太平凡的命题不许收"⇒ 第 2 条必红；往源码里塞回一行
   字符串 ⇒ 第 1 条必红；塞进一条不带裁定留痕的注释 ⇒ 第 1 条也必红。

## 边界（这条判据不覆盖谁）

2026-11-22 PROMPTFIX 的 doctrine 变更：`agent_skills.index_block` 改成把每岗手册全文
随提示词渲染（业主裁定「skills 应该在系统内而非在工作区」）。于是
`skills/B/审美-太平凡的不收` 这条手册的正文（slug 是历史名字，正文里写着"非平凡结论 /
2 证明方法都平凡但工作量较大…"）现在就是 B 的渲染面的一部分。旧第 4 条判据
（"整份提示词里只许剩那一行技能名"）在新 doctrine 下前提已不成立，改成两条：

* 正控：那条手册的正文与索引三格逐字在 B 的渲染面里，且 `CATALOG["B"]` 把它登记为
  B 的技能；整份提示词里凡命中"平凡"的行，都必须归得住这条手册（正文/标题/slug）——
  不是"随便出现都行"；
* 反真空：把这条手册从 `CATALOG["B"]` 摘掉再渲染 ⇒ 正文不在提示词里 ⇒ 正控必红。

`webui/readers.py` 的 hover 说明（人类在页面上看到的那句）只改字符串、不改键名，
第 6 条判据钉住这一点：档位键仍是 0..4 五个、每句仍以 `T<档>` 开头、`未判` 仍是
`NONTRIVIALITY_UNJUDGED_WORD` 的值。
"""
from __future__ import annotations

import pathlib
import re
from dataclasses import replace

import pytest

from agentflow import agent_prompts as AP
from agentflow.tools import build_registry
from agentflow.webui import readers as R

_REPO = pathlib.Path(__file__).resolve().parents[1]
_B_SPEC = _REPO / "src" / "agentflow" / "specs" / "b.py"

#: "太平凡 / 平凡"；"非平凡"不算（那是档位轴的正式名字）。
TRIVIAL_WORDING = re.compile(r"(?<!非)平凡")

#: B 的声明的六个字段（顺序同 `AgentBrief`）。
_BRIEF_FIELDS = ("duty", "boundary", "policy", "signature_error", "deliverable", "stance")

#: 负控要的五样档位口径（T0–T4 用区间写法钉住；逐个 T1/T2/T3 不在文案里逐字出现是允许的）。
_TIER_WORDS = ("T0", "T4", "T0–T4", "非平凡性档位", "未判")


def _brief_pieces(brief: object | None = None) -> list[tuple[str, str]]:
    """B 的声明拆成 (字段名, 那一段正文) 的列表（str 与 tuple 两种字段形状都认）。"""
    got = brief if brief is not None else AP.ROLE_BRIEFS["B"]
    out: list[tuple[str, str]] = []
    for field in _BRIEF_FIELDS:
        value = getattr(got, field)
        if isinstance(value, str):
            out.append((field, value))
        else:
            out.extend((field, str(item)) for item in value)
    return out


def _brief_hits(brief: object | None = None) -> list[tuple[str, str]]:
    """声明里命中的那几段（空 = 干净）。"""
    return [(field, text) for field, text in _brief_pieces(brief)
            if TRIVIAL_WORDING.search(text)]


def _source_scan(path: pathlib.Path) -> list[str]:
    """扫一个源码文件：返回命中（注释与源码一律算）。空表 = 干净。"""
    bad: list[str] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if TRIVIAL_WORDING.search(line):
            bad.append(f"{number}:{line.lstrip()}")
    return bad


def _full_prompt() -> str:
    """按测试口径渲染一份 B 的提示词（不带工作区：没有 fs 工具那一档）。"""
    registry = build_registry().registry
    return AP.system_prompt("B", registry=registry, task="把这条链路走一遍",
                            workspace_root="D:/x")


@pytest.fixture(scope="module")
def b_prompt() -> str:
    return _full_prompt()


# ---------------------------------------------------------------- ① 源码


def test_b_source_has_no_trivial_wording_at_all() -> None:
    """① `specs/b.py` 零命中（源码与注释一律算）。

    若这条破了：B 的政策里还挂着"判太平凡就降为 T0"这类说法，读的人会以为
    还有一道"收不收"的关 —— 而行为侧早已改成"判哪一档"。

    2026-11-12：同文件里原先"注释可以是引用业主裁定的历史留痕"那一档撤掉。
    它要求的那几行已被 E4 清扫按设计删掉（"历史篇数/引语不留在源码里"是现在的口径），
    而它守的意图（有人把旧措辞塞进注释 ⇒ 当场红）由本用例自己 + 下面两条注入口
    负控继续守，且现在注释不再有放行通道 —— 判据比原来更严，不是更松。
    """
    bad = _source_scan(_B_SPEC)
    assert bad == [], (
        "`specs/b.py`（含注释）里还有 '太平凡/平凡' 这套措辞（应当只用 T0–T4 ＋「未判」）：\n  "
        + "\n  ".join(bad))


def test_a_trivial_wording_smuggled_into_a_comment_is_red(tmp_path: pathlib.Path) -> None:
    """①的反真空：往注释里塞回措辞 ⇒ 必须红；塞进字符串 ⇒ 也必须红。

    若这条破了：`_source_scan` 漏扫了注释或字符串面，"藏进注释"就成了后门。
    """
    lines = _B_SPEC.read_text(encoding="utf-8").splitlines()
    comment_variant = tmp_path / "b_comment.py"
    comment_variant.write_text(
        "\n".join(lines[:290] + ["            # 这里塞回一句：太平凡的命题不许收。"] + lines[290:]),
        encoding="utf-8")
    bare_comment = _source_scan(comment_variant)
    assert bare_comment, "注释里塞回措辞，扫描却绿了 ⇒ 注释面漏扫，是个后门"

    string_variant = tmp_path / "b_string.py"
    string_variant.write_text(
        "\n".join(lines[:290] + ['            "这里塞回一句：太平凡的命题不许收。",'] + lines[290:]),
        encoding="utf-8")
    bad_string = _source_scan(string_variant)
    assert bad_string, "往源码字符串里塞回措辞，扫描却绿了 ⇒ 这条判据没有牙"


# ---------------------------------------------------------------- ② 提示词


def test_b_brief_has_no_trivial_wording() -> None:
    """② B 的职责声明（六个字段）里零命中。

    若这条破了：模型在政策/立场里仍会读到"太平凡"这套判断，于是它照旧去猜
    "这一条会不会被拒"，而真正的口径是"判哪一档、判不了写未判"。
    """
    hits = _brief_hits()
    assert hits == [], (
        "B 的声明里还有 '太平凡/平凡' 这套措辞：\n  "
        + "\n  ".join(f"[{field}] {text[:160]}" for field, text in hits))


def test_putting_the_wording_back_into_the_brief_makes_it_red() -> None:
    """②的反真空：把一句"太平凡"塞回声明 ⇒ 同一个检查必须点名它。"""
    brief = AP.ROLE_BRIEFS["B"]
    broken = replace(brief, policy=brief.policy + ("这条命题太平凡，不许收。",))
    hits = _brief_hits(broken)
    assert hits, "塞回一句『太平凡』之后声明仍判干净 ⇒ ② 这条判据没有牙"
    assert any("太平凡" in text for _field, text in hits), hits


# ---------------------------------------------------------------- ③ 负控


def test_the_tier_language_is_still_there() -> None:
    """③ 负控：不许为了删措辞把档位口径一起删掉（T0–T4 与「未判」都得在）。

    若这条破了：B 既不知道有档位轴、也不知道判不了怎么写 —— D-48 的"改成只用
    T0–T4 的说法"就变成了"什么说法都没有"。
    """
    text = "\n".join(piece for _field, piece in _brief_pieces())
    missing = [word for word in _TIER_WORDS if word not in text]
    assert missing == [], f"B 的声明里缺了这些档位口径：{missing}"


# ---------------------------------------------------------------- ④ 技能手册渲染面


def _b_manual() -> object:
    """B 那一岗里 slug 带「审美」的那条 skill 手册（本轮 doctrine 下随提示词渲染）。"""
    from agentflow import agent_skills as AS

    rows = [s for s in AS.CATALOG["B"] if "审美" in s.slug]
    assert len(rows) == 1, f"CATALOG['B'] 里带「审美」的手册应当恰好一条：{[s.slug for s in rows]}"
    return rows[0]


def _manual_hits_are_accountable(b_prompt: str, manual: object) -> list[str]:
    """整份提示词里命中"平凡"的行，扣除这条手册正文/索引三格之后剩下的（空 = 干净）。"""
    allowed = {line.strip() for line in str(manual.body).splitlines() if line.strip()}
    allowed |= {
        f"- 名字：`{manual.slug}`（属于 `B`）",
        f"- 什么时候用：{manual.when}",
        f"- 一句话：{manual.summary}",
        f"### {manual.title}",
    }
    hits = [line.strip() for line in b_prompt.splitlines() if TRIVIAL_WORDING.search(line)]
    return [line for line in hits if line not in allowed]


def test_the_skill_manual_is_rendered_in_full_and_registered_for_b(b_prompt: str) -> None:
    """④ 正控（2026-11-22 doctrine）：B 的手册正文随提示词渲染，且在 CATALOG 里归 B。

    三件事一起钉：
    * 正文逐字在渲染面里（不是只剩一个 slug 或一句摘要 —— 那就退回"要模型去盘上读"）；
    * 索引三格（名字 / 什么时候用 / 一句话）也在，且 owner 写的是 `B`；
    * 整份提示词里凡命中"平凡"的行都归得住这条手册 —— 新加一句政策措辞会当场红，
      而不是"这条手册在，所以随便出现都行"。
    """
    manual = _b_manual()
    assert str(manual.body).strip() in b_prompt, (
        "B 的手册正文没有随提示词渲染（doctrine：手册全文进提示词，工作区没有 skills/）")
    assert f"### {manual.title}" in b_prompt, manual.title
    assert f"- 名字：`{manual.slug}`（属于 `B`）" in b_prompt, manual.slug
    assert f"- 什么时候用：{manual.when}" in b_prompt, manual.when
    assert f"- 一句话：{manual.summary}" in b_prompt, manual.summary
    stray = _manual_hits_are_accountable(b_prompt, manual)
    assert stray == [], (
        "B 的提示词里有'平凡'措辞既不在登记手册的正文里、也不是它的索引三格：\n  "
        + "\n  ".join(stray))


def test_removing_the_manual_from_rendering_makes_the_residue_check_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """④ 的反真空：把这条手册从 `CATALOG["B"]` 摘掉 ⇒ 正文不在提示词里 ⇒ 正控必红。

    没有这一条，"正文在渲染面里"可能只是别的段落恰好抄了同一句话；摘掉手册之后
    还绿，说明这条判据没钉住那条手册。
    """
    from agentflow import agent_skills as AS

    manual = _b_manual()
    kept = tuple(s for s in AS.CATALOG["B"] if s is not manual)
    monkeypatch.setitem(AS.CATALOG, "B", kept)
    prompt = _full_prompt()
    assert str(manual.body).strip() not in prompt, (
        "把手册从 CATALOG 摘掉之后正文仍在提示词里 ⇒ ④ 不是靠这条手册成立的")
    assert not _manual_hits_are_accountable(prompt, manual), (
        "摘掉手册之后还剩下可归给它的命中 ⇒ 夹具没打中")


# ---------------------------------------------------------------- ⑤ 页面 hover


def test_reader_hover_strings_are_tier_only_and_the_keys_are_unchanged() -> None:
    """⑤ `readers.py` 的 hover 说明只用档位说法，档位键仍是 0..4、`未判` 仍是那个值。

    为什么只改字符串、不改键名：那个文件另有 lane 在动，而键名（`0..4`）是读数契约；
    改键名等于改"页面按哪一格取说明"，那不是措辞问题。
    """
    assert set(R._NONTRIVIALITY_MEANINGS) == {0, 1, 2, 3, 4}, (
        f"档位键变了：{sorted(R._NONTRIVIALITY_MEANINGS)}")
    bad = {level: text for level, text in R._NONTRIVIALITY_MEANINGS.items()
           if TRIVIAL_WORDING.search(text)}
    assert bad == {}, f"hover 说明里还有 '太平凡/平凡'：{bad}"
    for level, text in R._NONTRIVIALITY_MEANINGS.items():
        assert text.startswith(f"T{level} "), f"T{level} 的 hover 说明没有以档位名开头：{text!r}"
    assert "基础定理" in R._NONTRIVIALITY_MEANINGS[0], R._NONTRIVIALITY_MEANINGS[0]
    assert R.NONTRIVIALITY_UNJUDGED_WORD == "未判", R.NONTRIVIALITY_UNJUDGED_WORD


def test_a_hover_string_with_the_old_wording_would_be_caught() -> None:
    """⑤的反真空：把旧那句 hover 塞回去 ⇒ 同一个检查必须看见。"""
    broken = dict(R._NONTRIVIALITY_MEANINGS)
    broken[0] = "T0 基础定理或初步结论（平凡但真；含由数值实验直接穷举得出的那些）"
    bad = {level: text for level, text in broken.items() if TRIVIAL_WORDING.search(text)}
    assert bad, "旧那句 hover 塞回去之后检查仍判干净 ⇒ ⑤ 没有牙"
