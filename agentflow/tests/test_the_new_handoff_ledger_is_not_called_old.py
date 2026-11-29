# -*- coding: utf-8 -*-
"""TEXT-ALIGN 判据：源码里不许把新旧交接账本说反（钉的是字，不是判词）。

## 背景

2026-11-22 交接账本换家（B2b-2）：新家 = `work/handoffs.jsonl`（canonical），
旧家 = `manuscripts/handoffs.jsonl`（旧布局，不再支持）。判词本身由
`wellformed/layout.py` 与 `tests/test_wellformed_layout.py` 钉住（那一路不归本文件）。

本文件钉的是另一层：读代码的人看到的那层字 —— 源码注释 / docstring / 读数标签。
实测的坏形态是"句子本意是「旧账本在 manuscripts、新家在 work」，只是措辞反了"：
`work/handoffs.jsonl` 被写成"旧路径/旧的"，`manuscripts/handoffs.jsonl` 被当成账本落点。
它不改任何行为，但会把下一个读代码的人看反（HANDOFF-LAYOUT 路实测）。

## 三条规则（判据 a）

| 规则 | 红的口径 |
|---|---|
| a1 `old_qualifier_on_new` | 一句里出现 `work/handoffs.jsonl`，又出现「旧/legacy/不再支持」一类词，且这句没有任何「新」标记（新家/新落点/新路径/new/canonical/挪出） |
| a2 `old_path_without_a_verdict` | 一句里出现工作区相对路径 `manuscripts/handoffs.jsonl`，却不说它是「旧布局/旧家/旧路径/旧落点/不再支持/UNSUPPORTED」 |
| a3 `move_sentence_does_not_land` | 「从 A 挪/搬/移到 B」里 A == B（原地搬家），或 B 是旧家（搬回旧家） |

「一句」= 一行之内按 `。` `；` `;` 切开的片段（跨行的一句话按行看，宁可多报）。
`projects/<工作区>/manuscripts/handoffs.jsonl` 这类历史真机读数（前面还有路径成分）
不算工作区相对落点，不参与 a2 —— 那是"当时那一趟的现场"，本来就不该带判词。

## 只报不改的 1 条（`KNOWN_STALE_MENTIONS`）

当前树里还剩 1 条 a2 违例，逐条登记、只报不改（改了就是越界）：

- `wellformed/layout.py:31`：真机盘点读数（`manuscripts/handoffs.jsonl` 26 个），
  是历史计数不是落点判词。

2026-11-23（p319–p322 文案批，02:31–02:48）：`agent_prompts.py` ×3 与 `specs/m.py` ×1
那四句已改成新家 `work/handoffs.jsonl` —— 按本文件自己的规矩（修好了就删登记），
那 4 条登记已删，这里只留上面那 1 条。

登记逐条按逐字片段钉：片段必须在文件里恰好出现一次、且当下确实是一条违例。
修好了不删登记 ⇒ 本文件红（"登记过期"）—— 否则这张表会替未来的错话背书。

## 反真空（判据 b）

- 合成句：`旧的 `work/handoffs.jsonl`` ⇒ a1 红；`manuscripts/handoffs.jsonl` 是新家 ⇒ a2 红；
  `从 `work/handoffs.jsonl` 挪到 `work/handoffs.jsonl`` ⇒ a3 红；
- 真文件回退：把三处已改好的句子逐字改回改前形态（内存里改，不写盘）⇒ 对应规则红，
  且只有那一条红（精确性：不靠"整棵树到处都在报"蒙对）。

## 反空集的另外两条

- `test_the_scan_covers_the_tree`：扫到的文件数有下限（rglob 写错 / 路径写错 ⇒ 红），
  并且三份被改的文件真的在这次扫描里；
- `test_a_the_correct_pairing_is_green`：正确说法必须绿（否则"永远红"的那条规则也能让上面全"绿"）。
"""
from __future__ import annotations

import re
from pathlib import Path

#: 产品根（`agentflow/`）与源码根。
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "agentflow"

NEW = "work/handoffs.jsonl"
OLD = "manuscripts/handoffs.jsonl"

#: 工作区相对路径才算"账本落点"：`projects/x/manuscripts/handoffs.jsonl` 是历史真机读数。
_NEW_RE = re.compile(r"(?<![/\w.-])work/handoffs\.jsonl")
_OLD_RE = re.compile(r"(?<![/\w.-])manuscripts/handoffs\.jsonl")

#: 「把这条路径说成旧的」一类词。只认能指落点的（不认"旧行/旧账无号"这类行级措辞）。
LEGACY_WORDS = ("旧", "legacy", "Legacy", "LEGACY", "不再支持", "不再读", "不再回读", "老")
#: 一句里只要有一个「新」标记，就不算把新落点说成旧的。
NEW_MARKERS = ("新家", "新落点", "新路径", "新位置", "新的", "canonical", "CANONICAL",
               "从 `manuscripts", "挪出")
#: 旧路径旁边必须出现的判词（`UNSUPPORTED` 是它的机读名）。
OLD_MARKERS = ("旧布局", "旧落点", "旧家", "旧路径", "不再支持", "UNSUPPORTED", "unsupported")

_MOVE_RE = re.compile(
    r"从\s*`?([^`\s]+?handoffs\.jsonl)`?\s*(?:挪|搬|移)到\s*`?([^`\s]+?handoffs\.jsonl)`?")

#: 逐条登记的「只报不改」：`(相对 src/agentflow 的路径, 那一句里逐字的片段, 归谁)`。
KNOWN_STALE_MENTIONS: tuple[tuple[str, str, str], ...] = (
    ("wellformed/layout.py", "`manuscripts/handoffs.jsonl` 26 个", "DOCALIGN（真机盘点读数）"),
)


def clauses_of(line: str) -> list[str]:
    return [c for c in re.split(r"[。；;]", line) if c.strip()]


def scan_text(text: str) -> list[tuple[int, str, str]]:
    """一本文本里全部违例：`(行号, 规则名, 那一句)`。"""
    bad: list[tuple[int, str, str]] = []
    for no, line in enumerate(text.splitlines(), 1):
        for clause in clauses_of(line):
            has_new = bool(_NEW_RE.search(clause))
            has_old = bool(_OLD_RE.search(clause))
            legacy = [w for w in LEGACY_WORDS if w in clause]
            moved = _MOVE_RE.search(clause)
            if has_new and legacy and not any(mk in clause for mk in NEW_MARKERS):
                bad.append((no, "old_qualifier_on_new", clause.strip()))
            # 搬家句由 a3 单独判（「从旧家挪到新家」这句本身就把旧家说成旧的了）。
            if has_old and not moved and not any(mk in clause for mk in OLD_MARKERS):
                bad.append((no, "old_path_without_a_verdict", clause.strip()))
            if moved and (moved.group(1) == moved.group(2)
                          or moved.group(2).endswith(OLD)):
                bad.append((no, "move_sentence_does_not_land", clause.strip()))
    return bad


def _source_files() -> list[Path]:
    return [p for p in sorted(SRC.rglob("*.py")) if "__pycache__" not in p.parts]


def _read(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8")


def _exemption_for(rel: str, clause: str) -> tuple[str, str, str] | None:
    for item in KNOWN_STALE_MENTIONS:
        if item[0] == rel and item[1] in clause:
            return item
    return None


def _unexempted() -> list[str]:
    out: list[str] = []
    for path in _source_files():
        rel = path.relative_to(SRC).as_posix()
        for no, rule, clause in scan_text(path.read_text(encoding="utf-8")):
            if _exemption_for(rel, clause) is None:
                out.append(f"{rel}:{no} [{rule}] {clause}")
    return out


# --------------------------------------------------------------------------- a
def test_a_the_two_homes_are_not_swapped_in_the_source():
    """a：源码里没有把新家说成旧的、也没有把旧家当成账本落点（登记过的 5 条除外）。"""
    got = _unexempted()
    assert not got, (
        "源码里还有把新旧交接账本说反的句子（新家 = `work/handoffs.jsonl`，"
        "旧家 = `manuscripts/handoffs.jsonl`）：\n  " + "\n  ".join(got))


def test_a_the_correct_pairing_is_green():
    """a 的正控：正确说法（旧家带判词、新家带新标记、搬家句落到新家）必须绿。"""
    ok = ("旧布局（不再支持）：`manuscripts/handoffs.jsonl` 在盘上，而新落点 "
          "`work/handoffs.jsonl` 不在。账本从旧布局 `manuscripts/handoffs.jsonl` 挪到新家 "
          "`work/handoffs.jsonl`。历史真机读数 `projects/mp3-r3/manuscripts/handoffs.jsonl` "
          "是那一趟的现场。")
    assert scan_text(ok) == [], scan_text(ok)


def test_the_scan_covers_the_tree():
    """反空集：扫到的文件数有下限，三份被改的文件真的在扫描面里。"""
    files = _source_files()
    assert len(files) > 350, f"只扫到 {len(files)} 个 .py ⇒ 扫描面没了（不是'没有错话'）"
    rels = {p.relative_to(SRC).as_posix() for p in files}
    for rel in ("manuscripts.py", "closing.py", "webui/readers.py"):
        assert rel in rels, f"{rel} 不在扫描面里"


def test_the_reported_mentions_are_still_the_ones_we_reported():
    """登记不过期：每条逐字片段仍恰好命中一次，且当下确实是一条违例。

    修好了就删登记；被复制成两处就要重判 —— 这张表不能替未来的错话背书。
    """
    for rel, snippet, owner in KNOWN_STALE_MENTIONS:
        text = _read(rel)
        hits = text.count(snippet)
        assert hits == 1, (
            f"{rel} 的登记命中 {hits} 次（要 1 次）：{snippet!r}\n"
            f"  · 0 次 ⇒ 它被修好了（或改了措辞）：删掉这条登记（归 {owner}）；\n"
            "  · ≥2 次 ⇒ 同一句错话又多了一处：先判它是哪一处，再决定登记")
        violated = [v for v in scan_text(text) if snippet in v[2]]
        assert violated, (
            f"{rel} 的登记现在不违例了：删掉这条登记（{snippet!r}，归 {owner}）")
        assert violated[0][1] == "old_path_without_a_verdict", violated


# --------------------------------------------------------------------------- b
def test_b_reintroduced_old_wording_turns_the_scan_red():
    """b：把三处已改好的句子逐字改回改前形态 ⇒ 对应规则必红（且只那一条）。"""
    cases = (
        # (文件, 改好之后的那一句, 改回去的那一句, 该红的规则)
        ("closing.py",
         "`manuscripts/handoffs.jsonl`（旧布局，不再支持）与旧 `.md` 格式都不再读",
         "`work/handoffs.jsonl` 与旧 `.md` 格式都不再读",
         "old_qualifier_on_new"),
        ("manuscripts.py",
         "旧路径不再读（业主裁定「旧工作区不必兼容」）：`manuscripts/handoffs.jsonl` 在盘上",
         "旧路径不再读（业主裁定「旧工作区不必兼容」）：`work/handoffs.jsonl` 在盘上",
         "old_qualifier_on_new"),
        ("webui/readers.py",
         'what="交接台账 work/handoffs.jsonl"',
         'what="交接台账 manuscripts/handoffs.jsonl"',
         "old_path_without_a_verdict"),
    )
    for rel, fixed, reverted, expected in cases:
        text = _read(rel)
        assert text.count(fixed) == 1, (
            f"{rel} 里找不到改好之后的那一句 —— 可能有人又把它改回去了，先看源码：\n  {fixed}")
        got = scan_text(text.replace(fixed, reverted))
        rules = [r for _no, r, _clause in got]
        assert expected in rules, (f"{rel}：改回旧说法之后 {expected} 没红，实际 {rules}")
        assert rules == [expected], (
            f"{rel}：改回旧说法之后应当只有 {expected} 一条红，实际 {got}")


def test_b_synthetic_sentences_that_swap_the_homes_are_red():
    """b：最小合成句逐条打到三条规则上（引号里是"把话说反"的三种形态）。"""
    cases = (
        ("旧的 `work/handoffs.jsonl` 与旧 `.md` 格式都不再读", "old_qualifier_on_new"),
        ("`work/handoffs.jsonl` 是旧路径", "old_qualifier_on_new"),
        ("`manuscripts/handoffs.jsonl` 是账本的新家", "old_path_without_a_verdict"),
        ("账本从 `work/handoffs.jsonl` 挪到 `work/handoffs.jsonl`", "move_sentence_does_not_land"),
        ("账本从 `work/handoffs.jsonl` 挪到 `manuscripts/handoffs.jsonl`",
         "move_sentence_does_not_land"),
    )
    for sentence, expected in cases:
        rules = [r for _no, r, _clause in scan_text(sentence)]
        assert rules == [expected], (sentence, rules)
