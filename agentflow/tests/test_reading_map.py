# -*- coding: utf-8 -*-
"""`docs/READING-MAP.md` 的判据（`draft/36` 的 T-1）。

为什么文档也要判据：这张图的用途是"新人照它找到文件"，而过期的图比没有图更坏 ——
它会把读者指到一个已经不存在的文件、或者让读者以为某个模块"不重要所以没提"。
所以钉两件事：

1. 图里出现的每个文件名都真实存在（把读者指到盘上真有的地方）；
2. `src/agentflow` 的每个模块至少被提到一次（不许有"孤儿文件"）——
   新增一个模块却忘了在图上给它位置，这条判据会红。

## 两处刻意的取舍

- 只认"看起来像文件名"的 token（带扩展名且不含空格）。图里还有 `agent_<x>.py`
  这种占位写法（它指的是"八个角色各自的 `agent_x.py`"这一类），
  占位符一律跳过：把占位符当文件名去断言存在，会逼着作者把话写死。
  判据的强度靠第 2 条（模块必须逐个被提到）补回来。
- 模块名比对用"裸名"（`agent_d.py`），因为图里就是这么写的；
  带路径的写法（`tools/base.py`）也认，两者都算"提到过"。
"""
from __future__ import annotations

import pathlib
import re

#: 账骨架渲染（`docs/DEVELOPMENT-SPEC.md` 第 17.1 节）：把「这一行该写多少」渲染成
#: 第 3 节那张表里的一整行（行数是现算值，后两格留占位）。只渲染，不写盘。
import _skeleton as SK

REPO = pathlib.Path(__file__).resolve().parents[1]
DOC = REPO / "docs" / "READING-MAP.md"
SRC = REPO / "src" / "agentflow"

#: 看起来像文件名：带这些扩展名、且不含空格/尖括号（后者是占位写法）。
_FILENAME_RE = re.compile(r"[A-Za-z0-9_./-]+\.(?:py|md|json|jsonl|txt|toml|cfg|yaml|yml)")
#: 占位写法：`agent_<x>.py` / `<模块>.py` 这类，跳过。
_PLACEHOLDER = re.compile(r"[<>{}]")

#: 运行时产物：跑一次 `run`/`project run` 才会出现在 `out/run-<N>/` 下，
#: 仓库里本来就没有它们。读图里会提到它们（那六件产物是"查一次运行做了什么"的入口），
#: 所以显式登记、写明理由 —— 而不是把判据放宽成"找不到就算了"。
#: 反向断言见 `test_the_runtime_product_exemptions_are_not_stale`：
#: 一旦仓库里真的出现了同名文件，这条登记就过期了，判据会红。
_RUNTIME_PRODUCTS = frozenset({
    "report.md", "run-manifest.json", "claims.json", "evidence.json",
    "cost.json", "model-transcript.jsonl",
    # 交接账本（`draft/39` §C1）：每个工作区自己的那个（2026-11-22 起落
    # `<工作区>/work/`，旧布局 `<工作区>/manuscripts/` 不再支持；第一次写手稿之后才有）
    # —— 仓库根这一层永远没有它。
    # 两个名字都要登记：`_FILENAME_RE` 的扩展名分支把 `json` 排在 `jsonl` 前面，
    # 于是图里写的 `handoffs.jsonl` 被切成 `handoffs.json` 这个 token（判据的已知切词行为，
    # 改切词顺序会牵动一批历史文档，不在这里动）。
    "handoffs.jsonl", "handoffs.json",
    # 产物台账（`artifacts.py::LEDGER_NAME`）：落点是 `<工作区根>/ARTIFACTS.jsonl`，
    # 同样是"跑起来才有"的运行时产物 —— 仓库里没有它。
    # 与 `handoffs` 同一个切词行为（`ARTIFACTS.jsonl` 被切成 `ARTIFACTS.json`），
    # 所以两个 token 都登记。为什么不是把读图里那个名字改成占位写法：那个名字是真的
    # （`LEDGER_NAME` 逐字就是它），把它降级成 `ARTIFACTS.<ext>` 等于为了让判据好过
    # 而让文档不再指到真名 —— 那正是这张图的用途的反面。
    "ARTIFACTS.jsonl", "ARTIFACTS.json",
    # 名册旁支（`out/roster/<父编号>-index.jsonl` 与 `-retired.jsonl`）：同样只在工作区里
    # 才有，仓库里没有。读图里写的是真名（带 `<父编号>` 前缀），但切词从 `-index` 起算、
    # 又把 `.jsonl` 切成 `.json` ⇒ 得到 `-index.json` / `-retired.json` 两个 token。
    # 与 handoffs/ARTIFACTS 同一个已知切词行为，登记而不是把真名改成占位写法。
    "-index.json", "-retired.json",
    # 论文对应表的两份（`papermapping`，业主 2026-10-22）：落点是论文包
    # （`<工作区>/out/package/`），仓库这一层永远没有它们 —— 跑完 G 的写作与
    # `doc.paper_compile` 才会出现。与 `ARTIFACTS.jsonl` 同一条道理：读图里写的是真名
    # （`MAPPING.json` 是那份唯一真身、`MAPPING.md` 由它渲染），把它们降级成占位写法
    # 等于让图不再指到真名。
    "MAPPING.json", "MAPPING.md",
    # 论文包的文献清单（`litmd.LIT_MD_REL` 逐字就是 `out/package/LIT.md`）：由
    # `litmd.write_lit_md` 从 `literature` 台账现渲染才出现，仓库这一层永远没有它 ——
    # 与 MAPPING 同一条道理（它是论文包里的一份，不是仓库文件）。读图 §1.12 写的是
    # 真名（`LIT.md`），所以登记裸名，同时由 `out/` 前缀放行 `out/package/LIT.md`
    # 那个带目录的写法；仍由 `test_the_runtime_product_exemptions_are_not_stale`
    # 反向核它不在盘上。
    "LIT.md",
    # V 签的派生归档（`vsigns.py` 的 `issued.json`）：落点是 `<工作区>/out/vsigns/issued.json`，
    # 仓库根这一层永远没有它 —— 与四份运行时产物同一条道理。注意：逐份签
    # `out/vsigns/<artifact_sha>.json` 的 token 含 `<`，按占位写法跳过；这里只登记归档这一个
    # 裸文件名，且仍由 `test_the_runtime_product_exemptions_are_not_stale` 反向核它不在盘上。
    "issued.json",
    # 用户声明白名单（`locallib.DECLARATION_NAME`，2026-11-21 业主裁定）：落点是
    # `<工作区>/RELIABLE-REFERENCES.json`，由 M 读用户提示词后逐字落盘 —— 仓库这一层
    # 永远没有它（与 `ARTIFACTS.jsonl` 同一条道理：它是运行时产物，不是仓库文件）。
    "RELIABLE-REFERENCES.json",
    # 种子投放的标记文件（`seedinject.MARKER_NAME`）：落点是
    # `<工作区>/reference/SEED-README.md`（输入区，2026-11-22 起；改前在工作区根），
    # 只在开 `--seed-literature` 建新工作区时出现 —— 仓库这一层没有它。
    "SEED-README.md",
    # 启动自愈清扫的账（`selfheal.LEDGER_REL`）：落点是 `<工作区>/data/selfheal-ledger.jsonl`，
    # 仓库这一层永远没有它（与 ARTIFACTS.jsonl 同一条道理）。切词把 `.jsonl` 切成
    # `.json`，所以登记 `selfheal-ledger.json` 这一个 token。
    "selfheal-ledger.json",
})

#: 运行时产物可以带的工作区相对目录前缀（白名单）。读图里会把工作区里的落点写成
#: `work/handoffs.jsonl` 这种带目录的形式；`_FILENAME_RE` 的 `json` 分支先吃掉扩展名，
#: 切出来的 token 是 `work/handoffs.json` —— 与裸名 `handoffs.json` 只差前缀。
#: 所以豁免按"白名单前缀 + 表里登记过的裸名"认；不是"带目录的 .json 都算存在"：
#: 前缀不在白名单里（`somewhere/handoffs.json`）、或裸名没登记（`work/random.json`）
#: 仍然算缺失。反真空见 `test_every_filename_in_the_map_exists_on_disk` 里的哨兵。
_RUNTIME_PRODUCT_DIRS = frozenset({"work/", "manuscripts/", "out/", "reference/"})

#: 反真空哨兵：一个既没登记、也不在白名单前缀下的名字。任何"全部放行"式的放宽
#: 都会让它被当成运行时产物 ⇒ `test_every_filename_in_the_map_exists_on_disk` 自己红。
_SENTINEL_FILENAME = "no-such-dir/no-such-runtime-product.json"


def _is_runtime_product(name: str) -> bool:
    """这个名字是不是显式登记过的运行时产物（裸名，或白名单目录 + 登记过的裸名）。"""
    if name in _RUNTIME_PRODUCTS:
        return True
    head, sep, rest = name.partition("/")
    if not sep or head + "/" not in _RUNTIME_PRODUCT_DIRS:
        return False
    return rest.rsplit("/", 1)[-1] in _RUNTIME_PRODUCTS


def _mentioned_filenames(text: str) -> set[str]:
    """图里提到过的文件名（去重，跳过占位写法与明显的外链）。"""
    out: set[str] = set()
    for raw in _FILENAME_RE.findall(text):
        if _PLACEHOLDER.search(raw):
            continue
        if raw.startswith(("http", "www")):
            continue
        out.add(raw)
    return out


def _resolves(name: str) -> bool:
    """这个名字能不能在盘上找到（相对 `agentflow/`、`agentflow/docs/` 或仓库根）。"""
    cands = [REPO / name, REPO / "docs" / name, REPO.parent / name,
             SRC / name, REPO / "src" / "agentflow" / name]
    return any(p.is_file() for p in cands)


def test_the_reading_map_exists_and_is_not_empty() -> None:
    """反真空：图必须在，而且真的有内容（不是一句"待补"）。"""
    assert DOC.is_file(), f"读图不存在：{DOC}"
    text = DOC.read_text(encoding="utf-8")
    assert len(text.splitlines()) > 80, "读图太短 ⇒ 它还没写完（本判据防的是'占位文档'）"
    assert "## §2" in text and "我想…" in text, "读图缺 §2 的『想改什么 ⇒ 读哪几个文件』表"


def test_every_filename_in_the_map_exists_on_disk() -> None:
    """图里出现的每个文件名都真实存在（把读者指到盘上真有的地方）。

    运行时产物（六件产物等）除外 —— 它们由 `_RUNTIME_PRODUCTS` 显式登记，可带白名单
    目录前缀（见 `_RUNTIME_PRODUCT_DIRS`）。反真空：豁免不许退化成"全部放行"，
    见 `_SENTINEL_FILENAME` 那条断言。
    """
    text = DOC.read_text(encoding="utf-8")
    assert not _is_runtime_product(_SENTINEL_FILENAME), (
        "运行时产物豁免被放宽成『全部放行』了 ⇒ 这条判据再也证明不了任何文件存在")
    missing = sorted(n for n in _mentioned_filenames(text)
                     if not _resolves(n) and not _is_runtime_product(n))
    assert not missing, (
        "读图里这些文件名在盘上找不到（过期的图比没有图更坏）："
        + "、".join(missing)
        + "。若它是有意举的假名字例子，请写成占位写法（如 agent_<x>.py）让判据跳过它"
    )


def test_the_runtime_product_exemptions_are_not_stale() -> None:
    """反向断言：登记为"运行时产物"的名字，现在确实不在仓库里。

    没有这一条，上面那条豁免会慢慢变成"随便往表里塞名字"的垃圾桶：
    塞进去的名字哪怕后来真成了仓库里的文件，也没有任何东西会响。
    """
    stale = sorted(n for n in _RUNTIME_PRODUCTS if _resolves(n))
    assert not stale, (
        "这些名字被登记为『运行时产物』，但仓库里真的有同名文件 ⇒ 登记过期了，"
        "请把它们从 `_RUNTIME_PRODUCTS` 里删掉（它们现在是真文件，该被第 2 条判据管）："
        + "、".join(stale))


def _orphan_modules(text: str) -> list[str]:
    """图里没有位置的 `src/agentflow/*.py`（裸名比对；带路径的写法也算"提到过"）。"""
    bare = {name.split("/")[-1] for name in _mentioned_filenames(text)}
    modules = sorted(p.name for p in SRC.glob("*.py") if p.name != "__pycache__")
    return [m for m in modules if m not in bare]


def test_every_source_module_is_placed_somewhere_in_the_map() -> None:
    """`src/agentflow` 的每个模块都要在这张图里出现（不许有孤儿文件）。

    这是这条判据的主判据：光有第 2 条只能证明"图里写的都存在"，
    证明不了"盘上有的都在图里" —— 而后者才是"新人照图找不到某个文件"的根因。
    """
    text = DOC.read_text(encoding="utf-8")
    orphans = _orphan_modules(text)
    assert not orphans, (
        "这些模块在读图里没有位置（新增模块请在这张图上给它一行）：" + "、".join(orphans))

    bare = {name.split("/")[-1] for name in _mentioned_filenames(text)}
    tool_modules = sorted(p.name for p in (SRC / "tools").glob("*.py"))
    tool_orphans = [m for m in tool_modules if m not in bare]
    assert not tool_orphans, (
        "tools/ 下这些模块在读图里没有位置：" + "、".join(tool_orphans))


#: §3「这些文件为什么这么大」那张表的行：`| \`x.py\` | 行数 | 边界 | 为什么大 |`。
#: `goal-7f5116c1` M6/M7 把八个角色拆成了包 ⇒ 这一格也可以是包内的文件（`agent_b/core.py`）。
_BIG_TABLE_ROW = re.compile(r"^\|\s*`([A-Za-z0-9_/]+\.py)`\s*\|\s*([0-9]+)\s*\|", re.M)


def _big_file_rows(text: str) -> list[tuple[str, int]]:
    """§3 表里的 `(文件名, 图里写的行数)`（只认第二格是数字的行）。"""
    return [(m.group(1), int(m.group(2))) for m in _BIG_TABLE_ROW.finditer(text)]


def _stale_line_counts(text: str) -> list[str]:
    """图里写的行数与盘上实际行数对不上的那些（返回人话，空列表 = 都对得上）。"""
    out: list[str] = []
    for name, claimed in _big_file_rows(text):
        path = SRC / name
        if not path.is_file():
            out.append(f"{name}: 图里有这一行，盘上没有这个文件")
            continue
        actual = len(path.read_text(encoding="utf-8").splitlines())
        if actual != claimed:
            out.append(f"{name}: 图里写 {claimed} 行，盘上 {actual} 行")
    return out


def stale_big_rows(text: str) -> list[tuple[str, int]]:
    """§3 表里行数过期的那些 `(文件名, 现算行数)`（盘上没有的跳过 —— 那种要删行）。

    与 `_stale_line_counts` 共用「哪些行过期」这一个口径；这里给的是可粘贴的那一格。
    """
    out: list[tuple[str, int]] = []
    for name, claimed in _big_file_rows(text):
        path = SRC / name
        if not path.is_file():
            continue
        actual = len(path.read_text(encoding="utf-8").splitlines())
        if actual != claimed:
            out.append((name, actual))
    return out


def test_the_line_counts_in_the_big_file_table_are_current() -> None:
    """§3 表里的行数是手抄的，所以必须有判据：`T-5`/`T-7` 各改大一次文件后它就漂了。

    漂了不算小事：这张表的用途正是"读之前先知道边界"（哪个文件为什么这么大），
    一个偏了 140 行的数字会让读者以为拆分没做、或者以为某个文件比实际更大。
    判据红了就改数字（一行的事），别改判据。

    失败信息里嵌的是可粘贴的整行（行数换成现算值，后两格留占位）——
    `docs/DEVELOPMENT-SPEC.md` 第 17.1 节的检测面。
    """
    text = DOC.read_text(encoding="utf-8")
    rows = _big_file_rows(text)
    assert len(rows) >= 10, (
        f"§3 表只解析出 {len(rows)} 行 ⇒ 判据没接上（表格格式变了？）—— "
        "『没命中』在这里不等于『没问题』")
    stale = _stale_line_counts(text)
    assert not stale, SK.reading_map_rows_message(stale, stale_big_rows(text))


def test_the_line_count_judge_catches_a_stale_number() -> None:
    """负控：上面那条判据真的在读数字，不是"永远绿"。

    做法是把 §3 里第一行的数字 +1 再喂给同一个检查函数 —— 它必须报出来。
    没有这一条，`_big_file_rows` 哪天正则失配（比如表格换了写法），
    上面那条判据会以"一行都没解析到"的形态静默变绿（本例的 `>= 10` 也会拦住，
    但这条负控证明的是检查逻辑本身有效，而不只是"行数够多"）。
    """
    text = DOC.read_text(encoding="utf-8")
    rows = _big_file_rows(text)
    assert rows, "§3 表一行都没解析到 ⇒ 这条负控没有落脚点"
    name, claimed = rows[0]
    doctored = text.replace(f"| `{name}` | {claimed} |", f"| `{name}` | {claimed + 1} |", 1)
    assert doctored != text, f"负控没改到 `{name}` 那一行 —— 这条负控自己失效了"
    assert _stale_line_counts(doctored), "数字被改坏了，判据却一声不吭 ⇒ 它是真空的"


def test_the_orphan_judge_catches_a_module_whose_map_row_is_deleted() -> None:
    """负控：把图里提到某个模块的那一行删掉，"每个模块都要有位置"必须报它。

    做法与 §3 行数那条负控同族：不写盘，只在内存里删掉提到该模块的行，
    再喂给主判据同一个 `_orphan_modules`。没有这一条，主判据哪天扫空集
    （比如 `SRC` 指错、或 `_mentioned_filenames` 失配）会以"没有孤儿"的形态静默变绿。
    """
    text = DOC.read_text(encoding="utf-8")
    kept = [line for line in text.splitlines(keepends=True)
            if "attackledger.py" not in line]
    assert len(kept) < len(text.splitlines()), (
        "图里没有一句提到 attackledger.py ⇒ 这条负控没有落脚点（先给它一行）")
    assert "attackledger.py" in _orphan_modules("".join(kept)), (
        "从图里删掉了 attackledger.py 那一行，判据却一声不吭 ⇒ 它是真空的")


def test_the_runtime_product_rule_needs_a_registered_name_under_an_allowed_prefix() -> None:
    """负控：前缀豁免只认"白名单目录 + 登记过的裸名"，不是"带目录的 .json 都算存在"。

    这是第 2 条判据放宽面的负控：放宽的理由是"工作区里的运行时产物会带目录写"
    （`work/handoffs.json`），不是"凡带目录就不查"。两个负例各钉住放宽面的一半：
    前缀不在白名单、裸名不在登记表。
    """
    assert _is_runtime_product("handoffs.json"), "裸名登记失效 ⇒ 登记表本身坏了"
    assert _is_runtime_product("work/handoffs.json"), (
        "带前缀的运行时产物没被认出 ⇒ 第 2 条判据会把它当成盘上缺失")
    assert _is_runtime_product("manuscripts/handoffs.json")
    assert not _is_runtime_product("somewhere/handoffs.json"), (
        "前缀不在白名单里却被放行 ⇒ 豁免面放宽了")
    assert not _is_runtime_product("work/not-a-registered-product.json"), (
        "裸名没登记却被放行 ⇒ 豁免面已放宽成『任何 .json 都算存在』")
