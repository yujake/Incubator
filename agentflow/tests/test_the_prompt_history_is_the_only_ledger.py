# -*- coding: utf-8 -*-
r"""判据：提示词版本账只有一个家，且它的末节标题就是当前的 `PROMPT_VERSION`。

## 背景（这一条补的是 F-5）

`agent_prompts.py` 里原先躺着 2,879 行按序追加的版本账（`#: p38 —— …` 起，每抬一格
`pNNN` 追加一段）。它不是代码、只有一个语义单元（"按序追加"），却有两个后果：

1. 那个文件永远出不了「`>800` 行」的体量软基线；而按年代把它切成几块，正是
   `draft/190` §0 明令禁止的"按体量切"（切的位置由体量决定，不是由语义决定）。
2. 它此前一条判据都没有：漏写一段、写错一格、把两版合成一段，都不会红。
   本仓对其它台账（`STEP_VOLATILE_FACTS` 账本、提案台账、签台账）都有判据，
   只有这一份没有 —— 这就是 F-5 那条"静默面"。

2026-11-20 按业主口径（方案 C）整块逐字节搬进 `docs/PROMPT-HISTORY.md`：
账不是代码、与任何代码单元都没有调用边，搬的是文件位置，不是把语义单元切开。
这一条判据接管原来那条"地址约定"（~15 处注释按"`PROMPT_VERSION` 上方那一格"引用它），
并把"人记得追加"换成机器检查。

## 这一条钉住什么

1. 源码里一段不留：`src/agentflow/agent_prompts.py` 里不许再出现版本账的段头
   （行首 `#: pNNN`）—— 搬回去就红。
2. 账必须读得到：`docs/PROMPT-HISTORY.md` 存在、且读得到段头。读不到是"没查成"，
   不许折成"源码里没有历史段落"（三态纪律：没检查 ≠ 检查过了没问题）。
3. 末节标题 == `PROMPT_VERSION`：抬了版本而账末没有新的一段 ⇒ 红；账末多了一段而
   版本没抬 ⇒ 也红（版本号是那一版的名字，账末是它的落点，两件事必须同笔）。
4. 两条读法必须指向同一格：段头读法（`#: pNNN` 与 `#: pA → pB` 两种体例，箭头
   取 B）算一次"末节"，"最后一条「标记行」上的 `pNNN`"（不认体例）再算一次；两者
   不等、或任一不等于 `PROMPT_VERSION` ⇒ 红。"标记行"指行首（允许前导空白）是 `#`
   的行 —— 正文里提到旧版号（p348 那节开头的「p347 那批修法…」）不是标记，见第 5 条。

判据只认账末那一节：前面的老段是历史，写错一个字不该让今天变红（那是"改历史"，
归 review 管）；今天能不能红得住，全看"下一次抬版本有没有落账"。

## 为什么要有第 4 条（2026-11-21 的一次真实误读）

那一天人用 `^#+[^\n]*?(p\d{3})` 扫"标题"，末条读到 `p310`，而账末其实是
`#: p310 → p311（2026-11-21，CLEANFIX：…）`（本文件第 3291 行）。

不是判据错了，是那条正则读错了：`[^\n]*?` 是惰性的，于是它抓到行内第一个
`pNNN`；而箭头体例里"这一版"是箭头右边那个。同一条正则还会命中续行
（行首两格以上 `#:   …` 的段内文字，本账一共 414 行命中而真段头只有 110 个），
所以它读出来的"末条标题"既不是标题、也不是末节。

段头读法对箭头体例本身是取的 B（`_section_version` 里 `end or start`），所以它没有
这一条缺陷；但它只认一种段头写法。这一条"不认体例的末标记"就是它的第二只眼睛：
下一次抬版本若换了段头形态，两条读数会分家而当场红，而不是静默地拿老段当末节。

## 第 5 条（2026-11-30 实测的假红）：正文里的旧版号不是"末条标记"

p347 → p348 那一节的开头是「p347 那批修法往 M/D 的正文里加了新口径」—— 它是「正文引用
上一版」，不是版本标记。旧实现把"整份账里最后一个 `pNNN`"扫成全文，于是末尾这几段正文
让第二只眼睛读到 `p347`、段头读法读到 `p348`，两条分家 ⇒ 判据红在一条「正常写法」上。
这不是"末节用错体例"，是第二只眼睛把散文当成了标记。修法：第二只眼睛只看「标记行」
（行首一格 `#` 的行）；正文里的版本引用不参与。反真空的两端见下面的 ⑧（末节写成
Markdown 标题 ⇒ 仍红）与 ⑨（正文引用旧版号 ⇒ 仍绿）。

## 反真空（这一条自己也承重）

九条形态各喂一次真文本（不是造的针）：七条该红、两条（⑥ / ⑨）该绿；九条里有两条
（⑦ / ⑧）是段头读法看不见、只有第二只眼睛看得见的那一种：

1. 把账搬回 `agent_prompts.py`（真源码 + 真账拼起来）；
2. 把末节标题改错一格（在真账文本上改段头）；
3. 账被清空（空文档同样满足"末节标题 == `PROMPT_VERSION`"这句话，所以必须单独判）；
4. 账文档不存在（"读不到"与"没有历史段落"必须分得开）；
5. 删掉末段（真账截到末节段头之前）⇒ 必红，且红在"末节落回上一格"上；
6. 末节标题换成另一种体例（单号 `#: pNNN（…`）⇒ 仍绿 —— 两种标题格式都覆盖；
7. 账末多一条指向别的版本号的一格标记 ⇒ 必红（段头读法看不见它，第 4 条承重）。

## 边界

本文件只读盘（`src/` 与 `docs/` 一个字节都不写、不改 `PROMPT_VERSION`、不动 golden）。
"""
from __future__ import annotations

import pathlib
import re

from agentflow import agent_prompts as AP

PROJECT = pathlib.Path(__file__).resolve().parents[1]

#: 版本账的唯一落点（2026-11-20 从 `src/agentflow/agent_prompts.py` 的第 31–2,909 行
#: 逐字节搬出，共 2,879 行；核对读数见 `temp/prompthist/REPORT.md`）。
HISTORY_DOC = PROJECT / "docs" / "PROMPT-HISTORY.md"
#: 账原来的家：现在里面一段历史都不许留。
PROMPTS_SOURCE = PROJECT / "src" / "agentflow" / "agent_prompts.py"

#: 版本账里"这一段记的是哪个 p 号"的行首。只认行首一格 `#: p`：
#: 段头一律写成一格（`#: pNNN` / `#: pA → pB（…`），段内的续行是两格以上（`#:   …`）
#: —— 那是账自己的体例，不是这里另立的规矩（`#:   p298 同值）…` 那种续行就是靠
#: 一格/两格分开的，放宽成 `\s*` 会把续行读成段头，末节就会指错）。
_LEDGER_HEADING = re.compile(r"^#: p(?P<start>\d+)(?:\s*→\s*p(?P<end>\d+))?", re.MULTILINE)

#: 第二只眼睛："最后一条「标记行」上的 `pNNN`"，不认体例。
#: 段头读法只认行首一格 `#: p`；这一条只认"账末的标记行上最后提到的版本号"，所以段头
#: 若换了写法（Markdown 标题、别的箭头、少空格），段头读法会指到老段上去，而这一条不会。
#: 两条读数分家 ⇒ 当场红（不许挑一个绿的），理由见模块 docstring 第 4 条。
#:
#: "标记行"= 行首（允许前导空白）是 `#` 的行。为什么不是全文扫：正文里引用上一版
#: （「p347 那批修法…」）是账的正常写法，不是标记 —— 2026-11-30 实测它让这条判据在
#: 一个完全正常的 p348 末节上红了（见模块 docstring 第 5 条）。
_VERSION_MARKER = re.compile(r"p(?P<num>\d{3})(?!\d)")
_MARK_LINE = re.compile(r"^\s*#")

#: 反真空下限：账今天有 109 个段头（只增不减；2026-11-21 用本文件自己的段头读法
#: 数的）。注意"以 `#: p` 开头"是 110 行 —— 多出来的那一行是第 720 行的
#: `#: planner」…`（p199 段内的散文续行），前缀相同不等于段头相同。读到远少于这个数
#: ⇒ 账被截了、或者段头格式变了（格式一变，"末节"就会指到老段上去，必须当场红
#: 而不是静默）。
_MIN_SECTIONS = 90


def _headings(text: str) -> list[re.Match[str]]:
    """账里的全部段头（行首一格 `#: pNNN`），按出现顺序。"""
    return list(_LEDGER_HEADING.finditer(text))


def _section_version(match: re.Match[str]) -> int:
    """一个段头记的版本号（`pA → pB` 取 B：那一节讲的是搬到 B 这一版）。"""
    return int(match.group("end") or match.group("start"))


def _last_marker(text: str) -> int | None:
    """账里最后一条「标记行」上的 `pNNN`（不认体例；正文里的版本引用不算）。

    标记行 = 行首（允许前导空白）是 `#` 的行。正文行（例如 p348 那节开头的
    「p347 那批修法…」）提到旧版号不是标记 —— 把它算进来会在一个正常的末节上假红。
    `None` = 一条标记行上的版本号都没有。
    """
    found: list[re.Match[str]] = []
    for line in text.splitlines():
        if not _MARK_LINE.match(line):
            continue
        found.extend(_VERSION_MARKER.finditer(line))
    return int(found[-1].group("num")) if found else None


def _ledger_problems(source: str, history: str | None, version: str) -> list[str]:
    """版本账的两件事（空列表 = 都成立）。纯函数：喂替身进来就能给两端做反负控。

    ① `agent_prompts.py` 里不许再留着历史段落；
    ② 账文档读得到、且末节标题与账末最后一条「标记行」上的 `pNNN` 都 == `version`
    （`pA → pB` 取 B）；两条读法互相不等也红 —— 那说明"末节"有两种答案。
    """
    bad: list[str] = []
    left = len(_headings(source))
    if left:
        bad.append(
            f"`src/agentflow/agent_prompts.py` 里还有 {left} 个版本账段头（行首 `#: pNNN`）⇒ "
            "账只许活在 `docs/PROMPT-HISTORY.md`：搬回去等于把 2,879 行历史重新塞进提示词装配"
            "文件（那个文件因此出不了 `>800` 行的体量软基线，而按年代切是 `draft/190` §0 "
            "禁的按体量切）")
    if history is None:
        bad.append(
            "`docs/PROMPT-HISTORY.md` 读不到 ⇒ 版本账没有落点"
            "（`agent_prompts.py` 里没有历史段落这句话，这时是没查成，不是查过了）")
        return bad
    heads = _headings(history)
    if not heads:
        bad.append(
            "`docs/PROMPT-HISTORY.md` 里一个段头（行首 `#: pNNN`）都没读到 ⇒ 账被清空了"
            "（空文档同样满足「末节标题 == PROMPT_VERSION」，所以这一格必须单独判）")
        return bad
    last = _section_version(heads[-1])
    marker = _last_marker(history)
    if marker is None:
        bad.append(
            "`docs/PROMPT-HISTORY.md` 里一个 `pNNN` 标记都没读到（不认体例的那只眼睛"
            "也是空的）⇒ 账里没有版本号可对")
    else:
        if marker != last:
            bad.append(
                f"两条读法分家：段头读法读到末节 `p{last}`，而账里最后一条 pNNN 标记是 "
                f"`p{marker}` ⇒ 要么末节用了段头读法认不出的写法（段头体例是行首一格 "
                "`#: pNNN` / `#: pA → pB`），要么段头之后还有一行写着别的版本号 —— "
                "两种都让「末节」指错地方，必须当场红而不是挑一个绿的")
        if f"p{last}" != version or f"p{marker}" != version:
            bad.append(
                f"版本账末节标题是 `p{last}`、账里最后一条 pNNN 标记是 `p{marker}`，而 "
                f"`PROMPT_VERSION` 是 {version!r} ⇒ 抬了版本没在账末追加一段，或者追加了"
                "没抬版本；这两件事必须在同一个 commit 里（判据只看账末那一节：前面的老段"
                "是历史，只读不判）")
    return bad


def test_the_ledger_lives_in_its_own_document_and_ends_at_the_current_version() -> None:
    """正控：账在 `docs/PROMPT-HISTORY.md`、源码里一段不留、末节标题 == 当前版本。"""
    source = PROMPTS_SOURCE.read_text(encoding="utf-8")
    history = HISTORY_DOC.read_text(encoding="utf-8") if HISTORY_DOC.exists() else None

    problems = _ledger_problems(source, history, AP.PROMPT_VERSION)
    assert problems == [], "\n".join(problems)

    # 这一条自己也要承重：账真的是一整块（不是"只剩末节那一段"也算绿）
    assert history is not None
    heads = _headings(history)
    assert len(heads) >= _MIN_SECTIONS, (
        f"`docs/PROMPT-HISTORY.md` 里只读到 {len(heads)} 个段头（应当 ≥ {_MIN_SECTIONS}）⇒ "
        "要么账被截掉了一段，要么段头格式变了（段头必须是行首一格 `#: pNNN`，"
        "判据按这个格式认「末节」）")


def test_the_ledger_checks_bite_on_every_broken_shape() -> None:
    """反真空：七种形态各喂一次真文本，该红的必须红、该绿的那一种必须绿。"""
    source = PROMPTS_SOURCE.read_text(encoding="utf-8")
    history = HISTORY_DOC.read_text(encoding="utf-8")
    version = AP.PROMPT_VERSION

    # 前提（0）：现状是绿的（否则下面几条"报了东西"可能只是它本来就红）
    assert _ledger_problems(source, history, version) == [], \
        "前提不成立：现状已经红了，下面七条反真空证明不了什么"

    # ① 把账搬回 `agent_prompts.py` ⇒ 必红（拼的是两份真文本，不是合成的针）
    back = _ledger_problems(source + "\n" + history, history, version)
    assert back, "反真空失效：账搬回了源码文件，判据却放过了"
    assert "还有" in back[0], back[0]

    # ② 把末节标题改错一格 ⇒ 必红
    last = _headings(history)[-1]
    doctored = (history[:last.start()]
                + re.sub(r"p\d+$", f"p{_section_version(last) + 1}", last.group(0))
                + history[last.end():])
    assert doctored != history, "探针没改到账末的段头 ⇒ 这条反真空是空转"
    assert _ledger_problems(source, doctored, version), \
        "反真空失效：末节标题改错了一格，判据却放过了"

    # ③ 账被清空 ⇒ 必红（空文档同样"末节对得上"，这一条专门钉它）
    assert _ledger_problems(source, "", version), \
        "反真空失效：账清空之后判据仍然绿"

    # ④ 账文档读不到 ⇒ 必红（"读不到"不许折成"没有历史段落"）
    assert _ledger_problems(source, None, version), \
        "反真空失效：读不到账文档，判据却当成没事"

    # ⑤ 删掉末段 ⇒ 必红，且红在"末节落回上一格"上（这是本判据的主句）
    last_head = _headings(history)[-1]
    truncated = history[:last_head.start()]
    assert truncated != history, "探针没删到末段 ⇒ 这条反真空是空转"
    trunc_bad = _ledger_problems(source, truncated, version)
    assert trunc_bad, "反真空失效：删掉末段之后判据仍然绿（那就只认『账读得到』）"
    prev = _section_version(_headings(truncated)[-1])
    assert prev != _section_version(last_head), "删完之后末节没换 ⇒ 探针没删到真末段"
    assert f"p{prev}" in "\n".join(trunc_bad), "\n".join(trunc_bad)

    # ⑥ 末节标题换成另一种体例（单号 `#: pNNN（…`）⇒ 仍绿：两种标题格式都覆盖
    bare = (history[:last_head.start()]
            + f"#: p{_section_version(last_head)}"
            + history[last_head.end():])
    assert bare != history, "探针没改到末节的段头体例 ⇒ 这条正控是空转"
    bare_bad = _ledger_problems(source, bare, version)
    assert bare_bad == [], (
        "正控失效：末节换成单号体例（`#: pNNN（…`）之后判据变红 ⇒ 它只认 `pA → pB` "
        "那一种写法：\n" + "\n".join(bare_bad))

    # ⑦ 账末多一条指向别的版本号的一格标记 ⇒ 必红（段头读法看不见它，第 4 条承重）
    trailing = history + f"#: （下一版计划 p{int(version[1:]) + 1}，尚未落账）\n"
    trailing_bad = _ledger_problems(source, trailing, version)
    assert trailing_bad, "反真空失效：账末多了一条别的版本号标记，判据却放过了"
    assert "两条读法分家" in "\n".join(trailing_bad), "\n".join(trailing_bad)

    # ⑧ 末节写成「段头读法认不出的」形态（Markdown 标题）⇒ 第二只眼睛必须点它。
    # 这一条钉住"只看标记行"没有把第二只眼睛关掉：`## pNNN` 行首是 `#`，仍是标记行。
    md_header = history + f"\n## p{int(version[1:]) + 1}（下一版，尚未落账）\n"
    md_bad = _ledger_problems(source, md_header, version)
    assert md_bad, "反真空失效：末节写成 Markdown 标题、段头读法看不见，判据却放过了"
    assert "两条读法分家" in "\n".join(md_bad), "\n".join(md_bad)

    # ⑨ 正文里引用上一版号 ⇒ 仍绿（这是 p348 那节的真形态；旧实现在这里假红）。
    # 与 ⑦/⑧ 的分界正是"标记行 vs 正文"：散文不是末节标记。
    prose = history + f"\n上一版 p{int(version[1:]) - 1} 那批修法把新口径加了进来。\n"
    prose_bad = _ledger_problems(source, prose, version)
    assert prose_bad == [], (
        "正控失效：正文引用上一版号（不是标记行）之后判据变红 ⇒ 第二只眼睛又把散文"
        "当成了标记：\n" + "\n".join(prose_bad))
