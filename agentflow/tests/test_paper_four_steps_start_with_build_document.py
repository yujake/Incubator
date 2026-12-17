# -*- coding: utf-8 -*-
"""判据：成稿序列的第 ⓪ 步（`doc.build_document` 落一行 `documents`）必须写在编译之前。

## 缺口（2026-11-04）

`doc.paper_compile` 在 2026-11-04 加了一道门：没有 `documents` 行 ⇒ 受控拒绝
`paper_not_registered`（判据 `tests/test_paper_compile_needs_a_registered_document.py`）。
两处"成稿四步序列"还停在旧口径（① 写正文 → ② 落对应表 → ③ 逐行核 → ④ 编译），
照它做到第 ④ 步会撞门 —— 而序列本身是教学面，读的人会以为 ① 是第一步。

⇒ 序列改成 ⓪ 先 `doc.build_document` → ① … → ④ `doc.paper_compile`。
两处落点：`src/agentflow/specs/g.py` 的 G 动作描述、`src/agentflow/agent_skills.py`
的 G 手册「成稿-正文自己写」。

## 判据

| # | 判据 | 改前为什么红 |
|---|---|---|
| a | 权威那一份：有 ⓪、⓪ 在 ④ 之前、⓪ 那一格点名 `doc.build_document` / `documents` / `paper_not_registered`、且 `build_document` 在 `paper_compile` 之前 | 没有 ⓪ 这一步 |
| b | 反真空：把真身里 ⓪ 那一格删掉 ⇒ 同一份判据必须报缺 | 没有这一格可删，判据会读别处 |
| c | 覆盖：序列只在权威这一处教；手册那一处必须是回指（回指要指得到权威） | 两处各教一遍（2026-11-28 之前） |

b 为什么必要：`specs/g.py` 那一句的开头（D-38 的引子里）本来就有
`doc.build_document` 四个字 —— 只比 "`build_document` 在 `paper_compile` 之前"的话，
把 ⓪ 整格删掉判据仍然绿（它读到的是引子里那一处）。所以判据钉的是"⓪ 这一格"，
不是"这四个字在不在这一段里"。

## 2026-11-22：回指不算第二份教法（`specs/g.py:520`）

p315（PA34「同一事实一处真身」）在同一条动作的说明里新增了一段讲 `doc.mapping_cells`
的正文，其中用 `「成稿是四步动作序列」` 指回上一条（原文逐字：「在上一条
「成稿是四步动作序列」里，这里不重复」）。改前 `surfaces()` 只按"段落里出现这串字"
取段 ⇒ 把这段回指也当成一份教法，逼着一处交叉引用再抄一遍 ⓪ —— 而它明明写着
"这里不重复"。判据改成：标题被 `「」` 整个引起来的写法是回指，不是教法。
放行面窄到只这一种写法，两档负控在 `test_d_a_quoted_cross_reference_is_not_a_second_copy`：
① 回指段落不进 `surfaces()`、也不该被 `problems()` 报缺；② 没有 ⓪ 的旧口径教法段落
（真的漏改）照旧被取到并报缺 —— 回指这条规则不许变成漏改的暗门。

## 2026-11-28（FIXGHTEXT：同义反复 ≈1,800 字 ⇒ 一处权威 + 一处回指）

审计 `temp/audit-ghv/REPORT.md` §3.1 的读数：这份序列在 G 的渲染面里教了两遍
（`specs/g.py` 1,679 字 ↔ 手册 227 字起），合计约 1,800 字。业主本轮口径：
一处权威表述 + 其余处只留指针。所以：

- 权威处 = `specs/g.py` 的那一段（`EXPECTED` 现在只剩它）；
- 手册 `agent_skills.py` 那一处改成 回指（`「成稿是四步动作序列」`，逐字引用标题），
  它不再重抄 ⓪①②③④ —— 这正是本文件 2026-11-22 那一节定义的"回指不算教法"；
- 判据不放松：回指段落必须真的指得到权威那一段（`test_d` 的 ② 现算标题在不在），
  而权威那一段的 ⓪ 在 ④ 之前、`build_document` 在 `paper_compile` 之前照旧逐条判。

为什么不是"两处都留着"：两处教法会让同一件事各漂各的（真机 2026-10-24 那次就是
`doc.build_document` 都成功、`doc.write_mapping` 两次都是 0 —— 手册与政策各说一半）。
"""
from __future__ import annotations

import ast
import pathlib
import re

PROJECT = pathlib.Path(__file__).resolve().parents[1]
SOURCES = (
    PROJECT / "src/agentflow/agent_skills.py",
    PROJECT / "src/agentflow/agent_prompts.py",
    *sorted((PROJECT / "src/agentflow/specs").glob("*.py")),
)

ANCHOR = "成稿是四步动作序列"
#: 这两处曾是业主 2026-11-04 点名的落点（`specs/g.py` 与 `agent_skills.py::_c_skills`（历史落点））。
#: 2026-11-28（FIXGHTEXT）起只剩权威这一处；手册那一处改成回指（见模块 docstring 末节）。
EXPECTED = ("src/agentflow/specs/g.py",)

#: 回指必须落在这一份里（权威那一段的所在）：回指文本逐字引用标题，标题必须真的在
#: 权威那一份里出现 —— 否则"回指"指向一段不存在的话（判据 d 的 ②）。
AUTHORITY_FILE = "src/agentflow/specs/g.py"
MANUAL_FILE = "src/agentflow/agent_skills.py"

#: 回指形态：标题被 `「」` 整个引起来的写法（逐字见模块 docstring 的 2026-11-22 一节）。
#: 只放行"整段引用标题"这一种写法；`**成稿是四步动作序列**` / `成稿是四步动作序列，少一步…`
#: 这些真的在教的写法都还进 `surfaces()`。
_QUOTED_ANCHOR = re.compile("「" + re.escape(ANCHOR) + "」")

STEP_ZERO = "⓪"
STEP_ONE = "①"
STEP_FOUR = "④"


def _teaches(text: str) -> bool:
    """这一段是在教这份序列，还是只把标题引一次当回指？"""
    return ANCHOR in _QUOTED_ANCHOR.sub("", text)


def _teaching_paragraphs(text: str) -> list[str]:
    """一段字符串里的教法段落（`surfaces()` 的唯一取段口径）。"""
    return [para for para in re.split(r"\n\s*\n", text) if _teaches(para)]


def _paragraphs(text: str) -> list[str]:
    """按空行切段（回指落地那一档用；不判教法，只判"这句话在一段里"）。"""
    return [para for para in re.split(r"\n\s*\n", text) if para.strip()]


def _rel(path: pathlib.Path) -> str:
    return str(path.relative_to(PROJECT)).replace("\\", "/")


def surfaces() -> list[tuple[str, int, str]]:
    """模型可见面里教这份序列的段落 ⇒ `[(相对路径, 行号, 段落原文)]`。"""
    rows: list[tuple[str, int, str]] = []
    for path in SOURCES:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:  # 读不动 ⇒ 没查成，不许当成"没有这段"
            raise AssertionError(f"{_rel(path)}: 解析失败（{exc}）⇒ 没查成") from exc
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for para in _teaching_paragraphs(node.value):
                    rows.append((_rel(path), int(node.lineno), para))
    return sorted(rows, key=lambda r: (r[0], r[1]))


def problems(text: str) -> list[str]:
    """这一段缺哪几样（a 用真身；b 把删掉 ⓪ 的正文喂进同一个判据）。"""
    out: list[str] = []
    i0 = text.find(STEP_ZERO)
    i4 = text.find(STEP_FOUR)
    if i0 < 0:
        out.append(f"没有 {STEP_ZERO} 这一步（先调 `doc.build_document` 落一行 `documents`）")
    if i4 < 0:
        out.append(f"没有 {STEP_FOUR} 这一步（`doc.paper_compile` 编译）")
    if i0 >= 0 and i4 >= 0 and not i0 < i4:
        out.append(f"{STEP_ZERO} 不在 {STEP_FOUR} 之前")
    if i0 >= 0:
        i1 = text.find(STEP_ONE, i0)
        zero = text[i0:i1 if i1 > i0 else len(text)]
        if "build_document" not in zero:
            out.append(f"{STEP_ZERO} 那一格没写 `doc.build_document`")
        if "documents" not in zero:
            out.append(f"{STEP_ZERO} 那一格没说落哪张表（`documents`）")
        if "paper_not_registered" not in zero:
            out.append(f"{STEP_ZERO} 那一格没说缺它的后果（`paper_not_registered`）")
        rebuild = zero.find("build_document")
        compile_at = text.find("paper_compile", i0)
        if compile_at < 0:
            out.append("整段没有 `paper_compile`（说不清 ⓪ 要先于哪一步）")
        elif rebuild < 0 or not rebuild < compile_at:
            out.append("`build_document` 不在 `paper_compile` 之前")
    if i4 >= 0 and ("编译" not in text[i4:] and "compile" not in text[i4:]):
        out.append(f"{STEP_FOUR} 那一格没说是编译")
    return out


def _drop_step_zero(text: str) -> str:
    """把真身里的 ⓪ 那一格（到下一个 `→` 为止）整段删掉 —— 反真空用的改前形态。"""
    return re.sub(rf"{STEP_ZERO}.*?→\s*", "", text, count=1, flags=re.S)


# ============================================================ a ⓪ 在 ④ 之前
def test_a_the_authoritative_copy_starts_with_build_document_before_compile() -> None:
    """a：权威那一份有 ⓪，且 `build_document` 写在 `paper_compile` 之前。"""
    rows = surfaces()
    assert rows, f"模型可见面里找不到 {ANCHOR!r} ⇒ 判据没有落点"
    bad = [f"{rel}:{line}  " + "；".join(problems(text)) for rel, line, text in rows
           if problems(text)]
    assert bad == [], "成稿序列没有把 ⓪ 写在编译之前：\n  - " + "\n  - ".join(bad)
    # 正控（同一份判据必须对改后的形态说"不缺"）：绿的前提是真读到了权威那一处。
    assert len(rows) >= len(EXPECTED), rows


# ============================================================ b 反真空
def test_b_deleting_step_zero_from_the_real_text_turns_it_red() -> None:
    """b：把真身里 ⓪ 那一格删掉 ⇒ a 的判据必须报缺（不许被引子里的四个字骗过）。"""
    for rel, line, text in surfaces():
        if STEP_ZERO not in text:      # 改前形态：没有 ⓪ 可删，a 已经因此判红
            assert problems(text), f"{rel}:{line} 没有 ⓪，且判据不报缺"
            continue
        stripped = _drop_step_zero(text)
        assert stripped != text, f"{rel}:{line} 的 ⓪ 没删掉（打桩没生效）"
        assert STEP_ZERO not in stripped, f"{rel}:{line} 删了 ⓪ 之后还剩 ⓪"
        found = problems(stripped)
        assert found, (f"{rel}:{line} 把 {STEP_ZERO} 整格删掉之后判据仍然全绿 ⇒ "
                       "a 读的不是 ⓪ 这一格")
        assert any(STEP_ZERO in one for one in found), found


# ============================================================ c 覆盖
def test_c_the_sequence_is_taught_only_in_the_authoritative_place() -> None:
    """c：序列只在权威这一处教；多一处旧口径（或手册没改成回指）都红。"""
    got = sorted({rel for rel, _line, _text in surfaces()})
    assert got == sorted(EXPECTED), (
        "教这份序列的文件变了（2026-11-28 起权威处只有 "
        + " / ".join(EXPECTED) + "；其余处必须是回指）：\n  实得：" + " / ".join(got))


# ============================================================ d 回指不是第二份教法
def test_d_a_quoted_cross_reference_is_not_a_second_copy() -> None:
    """d：只把标题用 `「」` 引一次的段落不算教法；真缺 ⓪ 的旧口径段落照旧判红。

    三档缺一档，"回指"就会变成漏改的暗门：只钉 ① 时，谁都可以把一份旧序列
    包进 `「」` 里躲过判据；只钉 ② 时，520 行那种合法回指仍被逼着再抄一遍 ⓪；
    只钉 ①② 时，回指可以指向一段根本不存在的标题（2026-11-28 补的第三档）。
    """
    cross = ("对应表那几格先调 `doc.mapping_cells` 直接取（`lean_file` 按通道那张表在"
             "上一条「" + ANCHOR + "」里，这里不重复）。")
    assert not _teaches(cross), (
        "回指形态（整段引用标题）被当成教法了 ⇒ 每一处交叉引用都会被逼着再抄一遍 ⓪")
    assert _teaching_paragraphs(cross) == [], (
        "回指段落进了 `surfaces()` 的取段口径 —— 它没有 ⓪，a 会把它当成一份漏改的教法")

    old = ("**" + ANCHOR + "，少一步都不算完**：① 写正文 → ② 落对应表 → ③ 逐行核 → "
           "④ 编译。")
    assert _teaching_paragraphs(old) == [old], (
        "没有 ⓪ 的旧口径教法段落从 `surfaces()` 漏掉了 ⇒ 那不是回指，是真漏改")
    assert any(STEP_ZERO in one for one in problems(old)), problems(old)

    # ③ 回指必须落地：手册那一份里要有逐字引用标题的段落，权威那一份里要真有那个标题。
    manual = (PROJECT / MANUAL_FILE).read_text(encoding="utf-8")
    authority = (PROJECT / AUTHORITY_FILE).read_text(encoding="utf-8")
    assert "「" + ANCHOR + "」" in manual, (
        f"{MANUAL_FILE} 里没有回指「{ANCHOR}」⇒ 删掉第二份教法之后手册就断了指向")
    assert ANCHOR in authority, (
        f"{AUTHORITY_FILE} 里没有 {ANCHOR!r} ⇒ 手册的回指指向一段不存在的话")
    assert any("「" + ANCHOR + "」" in para for para in _paragraphs(manual)), (
        f"{MANUAL_FILE} 的标题引用不在一个段落里")


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    surfaces_got = surfaces()
    print(f"[读数] {ANCHOR!r} 出现在 {len(surfaces_got)} 处：")
    for rel, line, text in surfaces_got:
        missing = problems(text)
        print(f"  {'OK ' if not missing else 'RED'} {rel}:{line}"
              + ("" if not missing else "  " + "；".join(missing)))
    raise SystemExit(0 if all(not problems(t) for _r, _l, t in surfaces_got) else 1)
