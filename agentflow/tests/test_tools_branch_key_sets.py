"""工具 handler 的跨分支键集合一致性（`R7-AN-1` 的根因判据）。
## 为什么需要它
`R7` 的重审报出两条 low，都是同一个形态：同一个 handler 的两条返回分支给出不同的键集合，于是 `returns=` 只能描述其中一支，另一支永远是"声明看不见的缺口"，调用方必须先判某个标志位才能安全读键。
- `tools/search_tools.py::_h_register`（`F2` 修前）：新建支 12 键 / 判重支 13 键（判重支多 `matched_key`），
而代码注释逐字声称"两条分支必须返回同一套键（`G-23`）"；- `tools/research_tools.py::research_submit_gap`（`F2` 修前）：判重支没有 `mode`/`topic`，新建支没有
`reason`/`open_requests`，而 `returns=` 写了其中的一半。
它们能活下来的原因是结构性的：现有的子集判据对每个工具只真跑一次（走"新建成功"那一支），所以另一支的键集合从来没有被任何判据看过。这条判据改看静态字节：同一个函数里所有（看得见的）`ok({...})` 字面量，键集合必须相同。
## 口径（写清楚，因为它同时是判据的一部分）
- 管：同一个函数里出现两个以上"看得见"的 `ok(...)` 调用时，它们的键集合必须两两相等。"看得见的" = 实参是字面量 dict，且所有键都是字符串常量（没有 dict 展开）。- 不管，如实登记：1.
实参不是字面量（变量、函数调用、`ok(True)` 这类）；2. dict 里有 dict 展开或非字面量键；3. 跨函数的间接返回；4. `fail(...)` 的键（失败分支本来就不该与成功分支同形）—— 那是另一个主题；5.
`returns=` 的措辞（属于 `C1` 的词表判据）。- 对第 1、2 类：本文件用一个钉死的每模块计数表把它们原样记下来。这不是"豁免"，而是"让看不见这件事可见"：新增一个看不见的调用点 ⇒ 这张表就对不上 ⇒ 红。
要放行必须改表，而改表会出现在 diff 里，评审看得见。
## 正控 / 负控
- 正控：真实模块全过，并断言"看得见的调用点足够多"（否则判据自己成了真空）；- 负控（证明注入生效）：把当前字节复制一份、只删掉一个键，同一个扫描函数必须报出不一致，并打印副本 sha256 作指纹；
锚点漂了也要红（不许静默通过）。
"""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "src" / "agentflow" / "tools"

#: 看不清的 `ok(...)` 调用点：每模块处数（2026-09-27 由本文件的扫描函数量出；
#: 2026-10-01 `T-8` 搬移后按调用点去重后重算，见 `scan` 的 docstring）。
#: 它保守、可复算：任何一处新增/删除都会让 `test_invisible_ok_sites_do_not_grow_silently` 变红。
INVISIBLE_OK_SITES: dict[str, int] = {
    "attack_tools.py": 1,
    # 2026-11-27（CEDIT）：`analysis_tools.py` 0 → 1 —— 新增的 `analysis.edit_report` 收尾写
    # `return ok(out, ...)`，`out` 是运行时拼的读数（edited / revision / before / after /
    # checked / refused），静态扫描读不出键集。为什么不改成字面量：那几格的键由同一条
    # 三态约定决定（成功/受控拒/读不到），在调用点抄一遍就是第二套口径。
    "analysis_tools.py": 1,
    # 2026-11-04（业主「如果数据位置都知道，要给 G 开发辅助工具直接拿到」）：`doc_tools.py`
    # 2 → 3 —— 新增的 `doc.mapping_cells` 是 `return ok(got)`：`got` 是
    # `papermapping.mapping_cells` 的运行时返回值（六键 dict，键由
    # `MAPPING_CELL_FIELDS` 与那份函数的契约决定），静态扫描在工具层读不出字面量键。
    # 为什么不在调用点抄成字面量：抄一遍就是第二套「该交哪几格」的口径，而这一格的
    # 判据只有一处（`papermapping.mapping_cells`）；`returns=` 已逐字声明六格与九格，
    # 由 `tests/test_tools_returns_declaration.py` 的实跑观测钉住。
    # 2026-12-02：3 → 4 —— 新增第 128 件 `doc.proof_manuscripts_table`，成功支是
    # `return ok(body)`（body 在 `_doc_proof_manuscripts_table` 里逐键构造，键集由
    # `returns=` 与实跑观测钉住）；数字跟着"多了一个 ok 站点"走，判据强度不变。
    "doc_tools.py": 4,
    "fs_tools.py": 7,
    "ocr_tools.py": 1,
    # 2026-11-02（业主「给 H 加个工具审」）：多了一处 `ok(scan_text_integrity(...))` ——
    # 那个键集不是写在调用点的字面量，而是纯函数 `scan_text_integrity()` 的返回（六键由
    # `TEXT_INTEGRITY_KINDS` 与它自己的 `returns=` 一起钉住，见 `test_h_can_audit_text_integrity`）。
    # 要在调用点写成字面量，就得把六格在工具体里再抄一遍 —— 那正是"两处说法分家"的形态，
    # 所以这里按处数登记（1 → 2），并在提交信息里说明为什么不是字面量。
    # 2026-11-01（业主「将 H 的所有机械扫描工具统一成一个」）：3 处 —— 第三处是
    # `review.scan` 的 `ok(texaudit.scan_tex(...))`，八键由 texaudit 的 `returns=` 与
    # `tests/test_texaudit.py` 的形状判据一起钉住（同一个理由：在调用点抄一遍就是第二个口径）。
    # 2026-11-28：3 → 2（`review.scan_text_integrity` 摘件，横切审计 `temp/audit-ghv` §6
    # 第 5 条）：那一处 `ok(scan_text_integrity(...))` 的调用点随工具一起删掉，六类字符的
    # 键集仍由 `review.scan` 那一处 `ok(texaudit.scan_tex(...))` 观察到（texaudit 内部按引用
    # 调同一个纯函数）。判据强度一格未动：仍是"盘上处数 == 本表数字"的等额。
    "review_tools.py": 2,
    "search_tools.py": 3,
    "table_tools.py": 8,
    # 2026-11-05（068cc9d9「字段投影」）：7 → 8 —— 第 8 处是 `table_list` 现在写
    # `ok(data, ...)`（原来那一处是 `ok({……字面量……}, ...)`）：投影分支要按
    # `fields is None` 决定 data 里的 `rows` 与 meta 里的 `fields`，`data` 由运行时拼，
    # 静态扫描读不出键集。为什么走"改数字并在提交信息里说明"这一档而不是改回字面量：
    # `data` 正是「投影只改每一行回哪几个键、不改 data 的键」那条读数的载体
    # （`test_table_list_projects_fields.py` 的 a/b 两支都读它）；在调用点再抄一份
    # 字面量等于把"默认路径（不给投影）逐字不变"变成第二份口径。键集本身仍由
    # `tests/test_tools_returns_declaration.py` 的实跑逐工具钉住，这条表只记处数。
    # 判据强度一格未动：仍是"盘上处数 == 本表数字"的等额。
    # 2026-10-01（`draft/28` §218.3）：`T-8` 把工具体从 `register` 里搬到模块级之后，
    # 这两个数字当场减半（22 → 11、18 → 9）—— 不是因为代码变了，而是因为原来的
    # 数法是 `ast.walk` 每层函数各数一遍（嵌套的 `ok(...)` 被外层与内层各走到一次）。
    # 真实处数一直是 11 / 9；跟着改的是条数法本身（`scan` 现在按 `(行, 列)` 去重）。
    # 2026-10-26（H3）：11 → 12 —— 新的一件是 `trace.children`（沿树看一层），
    # 它的 `ok(...)` 实参同样是运行时拼的 dict（键由 `Conductor.trace_children`
    # 那一侧决定），静态扫描读不出来。数字来自盘上实测。
    "trace_tools.py": 12,
    # `verify_tools.py` 同族：5 里那 2 处是 `register` 的嵌套 helper 被重复数的，
    # 真实处数是 3。
    #
    # 2026-10-06（F-02，角色 V）：3 → 6。新增的三件只读工具
    # （`verify.verify_proof` / `verify.list_verifications` / `verify.read_proof`）
    # 都写成 `ok(_agent_v().<方法>(…))`：键由 `AgentV` 那三个 handler 决定
    # （它们是"三条返回路径键集合完全相同"的实现，见 `agent_v/core.py`），
    # 静态扫描在工具层读不出来，所以如实记进本表（这是本文件允许的"次之"路径：
    # 改数字并在说明里写清）。没有改判据的强度 ——
    # `tests/test_tools_returns_declaration.py` 的"声明必须是实跑键集的子集"
    # 仍然逐工具跑过这三件（探针不求模型，走 `checked=False` 那条）。
    # 2026-11-28（被引面）：6 → 7。新增的 `verify.cited_surface` 写成
    # `ok(_cited_surface_reading(...))`：键由 `v_surface.surface_of` / `empty_reading`
    # 的运行时读数决定（三态：读不成 / 查过且空 / 查到了），静态扫描在工具层读不出字面量。
    # 为什么不在调用点抄成字面量：那七格是三态约定的形状，抄一遍就是第二套口径；
    # `returns=` 已逐字声明七格与 `surface[]` 的五格，由
    # `tests/test_tools_returns_declaration.py` 的实跑观测钉住。
    # 2026-12-09（E 撤销）：7 → 8。新增的 `verify.void_experiment` 写成
    # `ok(_void_tool(...))`：键由 `agent_e.void_experiment` 的五格现算读数决定
    # （同一条读数在 `AgentE.void_experiment` 一处产出），工具层静态扫描读不出字面量。
    # 它的 `returns=` 已逐字声明八个顶层键，由 `test_tools_returns_declaration` 实跑钉住。
    "verify_tools.py": 8,
    # 主控工具模块里"键由运行时数据决定、静态扫描读不出来"的那几处（如实记在"看不清"这一栏，逐批归位）：
    # T0-9（2026-09-28）：8 件，工具体一律 `ok(data, data)`；§198（2026-09-30）`conductor.summon_many` 加进来
    # ⇒ 16 → 18（旧数法），2026-10-01 按调用点去重后是 9。2026-10-09（S1b 加 `conductor.board` 时欠下的一格，
    # H-1a 归位）：10 → 11 —— `conductor_board` 写 `ok(view, **view)`，键由 `Conductor.board_view` 的返回值决定，
    # 它的 `returns=` 逐字声明 `{'checked','board_open_items','board_open_count','readings'}` 并已通过实跑核（2026-11-03 改名：153-U-05）。
    # 2026-10-09（S6-b 加 `conductor.broadcast` 时欠下的一格，同批归位）：11 → 12 —— `conductor_broadcast`
    # 写 `ok(got, **got)`，键由 `Conductor.broadcast` 的返回值决定，`returns=` 逐字声明八个键并由实跑核钉住
    # （探针在 `calling_as` 里跑，走"没有收件人"那一支）。该函数的载荷见它自己的注释；"声明必须是实跑键集的 # 子集"由 `test_tools_returns_declaration.py` 钉住。
    # 2026-10-21：12 → 13 —— 第 13 处是 `conductor_escalate` 的 `ok(payload, **got)`。
    # 它 2026-10-19 随 `conductor.escalate`（业主「父子天然双向」）进树时就没登记，
    # 于是这一条前存红（清洁前 `cdcb843` 上同样红，不是清洁造成的）。
    # 为什么它是"看不清"而不是"看得见"：键由 `Conductor.escalate` 的返回 dict 决定
    # （`checked`/`state`/`to`/`msg_id` … 十二条都在运行时那一份里），静态扫描读不出来。
    # 为什么不改成字面量 dict（本条判据的"好"方向）：那一处现在是透传
    # （只摘掉 `addressing` / `roster_unavailable` 两格框架读数，其余照原样给出），
    # 而 `test_tools_returns_declaration.py` 的"给了却没声明"那一半正是靠透传才咬得住
    # —— 硬写字面量会让它以后新加的键永远不可能"出现在 `data` 里"，那条判据对这一件
    # 工具就永远看不见缺口了。两害相权：保透传 + 在这里如实登记处数。
    #
    # 2026-10-26（H3）：13 → 31。这一批新增的五件编排工具都是同一种形态
    # （`conductor.ack` / `conductor.guide` / `conductor.post_task` /
    # `conductor.retire_child` / `conductor.watch`），每一件里 `ok(...)` 的实参是
    # 运行时拼出来的 dict（键由 `Conductor` / `Secretary` 那一侧决定），静态扫描
    # 读不出键集合 —— 与 `conductor_board` / `conductor_broadcast` / `conductor_escalate`
    # 那三格完全同族。数字来自盘上实测（`scan` 的 `(行, 列)` 去重口径）。
    # 它们不是"新长的豁免"：`returns=` 有没有把实跑键集说全，由
    # `tests/test_tools_returns_declaration.py` 逐工具真跑钉住。
    #
    # 2026-10-30：37 → 40。新增的三处全在 `conductor_wake_blocked` 一件工具里
    # （`conductor.wake_blocked` 的三种结局各写一次 `ok(...)`，实参都是运行时拼的
    # dict：键由 `Conductor.wake_blocked` 的返回决定），与上面那五件同族 ——
    # 补的是登记，不是口径。数字来自盘上实测（同一套 `(行, 列)` 去重）。
    # 2026-11-16：40 → 39。`conductor.broadcast` 整件退场（业主逐字「广播工具…全面退场」）
    # ⇒ 它那一处 `ok(got, **got)` 跟着消失；不是把某处改成看得见，是那一件工具没有了。
    "conductor_tools.py": 39,
    # T3-P7（2026-09-29）：猜想台账的产出面。那一栏随业主 2026-11-13 的裁定甲退场：
    # `tools/conjecture_tools.py` 整份删除，写点搬到库层 `agentflow.conjectureledger`
    # （它不是工具、没有 `ok(...)` 的键面）⇒ 这一格不再有对象，登记一并删掉。
    # 2026-10-04（`draft/37` §134）：交接手稿的读面。那 1 处是 `manuscripts.read` 的
    # `ok(data, data)` —— 键由手稿索引里的那条 record（`manuscripts.write` 落的行）
    # 决定，静态扫描读不出来。与 `conductor_tools.py` 那一栏同族：该工具的 `returns=`
    # 已逐字声明那 12 个键，由 `test_tools_returns_declaration.py` 的
    # "声明必须是实跑键集的子集"钉住。
    # 2026-11-11：第二处 —— `manuscripts.submission_reading` 的 `return ok(got, **got)`，
    # 键由 `manuscriptsubmission.submission_reading` 的返回值决定（同样是"看不清"的
    # 那一档，不是新口径）；它的 `returns=` 已逐字声明 16 个键，实跑核同一条判据。
    # 2026-12-13（p377）：2 → 3 —— `b2142d88` 新增的 `manuscripts.adopt_claim` 成功支是
    # `return ok(got, **got)`，键由 `manuscriptids.adopt_claim` 的返回值决定（同属"看不清"
    # 的那一档）；它的 `returns=` 已逐字声明 16 个键，由 `test_tools_returns_declaration.py`
    # 的实跑核同一条判据。为什么不改成字面量：那 16 格与 `manuscriptids.adopt_claim` 的
    # 返回 dict 是同一份口径，在工具层抄一遍就是第二套说法。
    "manuscript_tools.py": 3,
    # 2026-10-24：这批新增的两处 —— cache_tools 的两个 ok(doc) 与 formal_tools 的三处 ok({...})，
    # 数字来自盘上实测；它们都是"看不清的分支"（ok 里没有 await/return 那种显式键）。
    "cache_tools.py": 2,
    "formal_tools.py": 3,
    # 2026-11-10（`draft/181` A+B 批，C 的两件台账工具）：2 处 ——
    # `ledger_resolve` 的 `return ok(got, **got)` 与 `ledger_expand` 的
    # `return ok(tree, checked=True, node=..., depth=..., direction=..., truncated=...)`。
    # 两处的键集都由 `ledgerindex.LedgerIndex.resolve` / `.expand` 的返回值决定，
    # 静态扫描在工具层读不出字面量键 —— 与 `conductor_tools` / `trace_tools` 那几格同族。
    # 为什么不把键抄成字面量：`ledger.expand` 的 payload 是"局部树 + 预算/增量读数"，
    # 在调用点再抄一份就是第二套"该交哪几格"的口径；`returns=` 已逐字声明两件的键格，
    # 由 `tests/test_tools_returns_declaration.py` 的实跑核钉住。补的是登记，不是口径。
    "ledger_tools.py": 2,
    # 2026-10-26（H3）：时钟九件落地时这一栏没有登记 —— 盘上实测 4 处
    # （`clock_alarm_start` / `clock_periodic_start` / `clock_timer_start` /
    # `clock_wait_any` 各一处，`ok(reading)` 的键由 `Clock` 那一侧决定）。
    # 这一格与上面 conductor / trace 两格同族：补的是登记，不是口径。
    "clock_tools.py": 4,
}

#: 看得见的 `ok({...})` 调用点下界（判据不许真空：扫描器坏掉时必须先是红）。
VISIBLE_MIN = 27


def _literal_keys(arg: ast.AST) -> tuple[str, ...] | None:
    """字面量 dict 且键全是字符串常量 ⇒ 键集合；否则 `None`（看不清）。"""
    if not isinstance(arg, ast.Dict):
        return None
    keys: list[str] = []
    for k in arg.keys:
        if k is None or not isinstance(k, ast.Constant) or not isinstance(k.value, str):
            return None
        keys.append(k.value)
    return tuple(sorted(keys))


def scan(root: Path) -> tuple[dict[str, list[tuple[int, tuple[str, ...]]]], dict[str, int]]:
    """扫一个目录下的 `*_tools.py`。

    返回 `(每个函数看得见的 ok 键集合, 每模块看不清的处数)`。

    "看不清"按调用点去重（`(行, 列)`）：`ast.walk` 会从外层函数走进嵌套函数，
    所以同一个 `ok(...)` 在外层与内层各被走到一次。原来不去重 ⇒ 每模块的处数
    被嵌套层数放大（实测：`conductor_tools` 18 / `trace_tools` 22 是双倍，
    真实处数是 9 / 11 —— 见 `draft/28` §218.3 的读数）。`T-8` 把工具体从
    `register` 里搬到模块级之后那两个数字当场减半，红的就是本条判据。
    """
    found: dict[str, list[tuple[int, tuple[str, ...]]]] = {}
    invisible: dict[str, int] = {}
    for f in sorted(root.glob("*_tools.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        sites: set[tuple[int, int]] = set()
        for fn in [n for n in ast.walk(tree)
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            sets: list[tuple[int, tuple[str, ...]]] = []
            for call in ast.walk(fn):
                if not isinstance(call, ast.Call):
                    continue
                name = getattr(call.func, "id", None) or getattr(call.func, "attr", None)
                if name != "ok":
                    continue
                keys = _literal_keys(call.args[0]) if call.args else None
                if keys is None:
                    sites.add((call.lineno, call.col_offset))
                else:
                    sets.append((call.lineno, keys))
            if sets:
                found[f"{f.name}::{fn.name}"] = sets
        if sites:
            invisible[f.name] = len(sites)
    return found, invisible


def _disagreeing(found: dict[str, list[tuple[int, tuple[str, ...]]]]) -> dict[str, list[tuple[int, tuple[str, ...]]]]:
    return {k: v for k, v in found.items() if len({s for _, s in v}) > 1}


def _visible_total(found: dict[str, list[tuple[int, tuple[str, ...]]]]) -> int:
    return sum(len(v) for v in found.values())


# ------------------------------------------------------------------ 判据本体


def test_no_handler_returns_two_different_key_sets() -> None:
    """正控：每个 handler 里看得见的 `ok(...)` 键集合必须两两相同。"""
    found, _invisible = scan(TOOLS)
    bad = _disagreeing(found)
    detail = "; ".join(
        f"{k}: " + " | ".join(f":{ln} {len(keys)} 键" for ln, keys in v)
        for k, v in sorted(bad.items())
    )
    assert not bad, (
        "同一个 handler 的两条分支给了不同的键集合（调用方得先判标志位才能安全读键）："
        + detail
    )


def test_the_criterion_is_not_vacuous() -> None:
    """判据不许真空：看得见的调用点要够多，且必须真的有 handler 有多条分支。"""
    found, _invisible = scan(TOOLS)
    total = _visible_total(found)
    multi = {k: v for k, v in found.items() if len(v) > 1}
    assert total >= VISIBLE_MIN, (
        f"看得见的 ok(...) 只剩 {total} 处（下界 {VISIBLE_MIN}）—— 扫描器坏了，"
        "或者工具层的返回形态整体改成了看不清的那种；两种情况都必须先红"
    )
    assert multi, "一个含两条以上分支的 handler 都没有 ⇒ 上面那条判据是空的"
    print("含多条分支的 handler：", sorted(multi))


def test_invisible_ok_sites_do_not_grow_silently() -> None:
    """看不见的调用点：每模块处数必须与钉死的表逐字一致（新增/删除都要显式改表）。"""
    _found, invisible = scan(TOOLS)
    assert invisible == INVISIBLE_OK_SITES, (
        "看不清的 ok(...) 分布变了。两个方向都不许：\n"
        f"  盘上多出来的：{ {k: v for k, v in invisible.items() if INVISIBLE_OK_SITES.get(k) != v} }\n"
        f"  表里对不上的：{ {k: v for k, v in INVISIBLE_OK_SITES.items() if invisible.get(k) != v} }\n"
        "处置：要么把那个返回改成字面量 dict（好），要么在这个表里改数字并在提交信息里说明（次之）。"
    )


def test_the_two_known_handlers_now_agree() -> None:
    """把修过的两处钉住：它们都必须在扫描结果里、且各自两支的键集合相同。"""
    found, _invisible = scan(TOOLS)
    for name in ("search_tools.py::_h_register", "research_tools.py::research_submit_gap"):
        assert name in found, f"{name} 没被扫描到（它应该有两个以上看得见的分支）"
        got = found[name]
        keysets = {s for _, s in got}
        assert len(got) >= 2, f"{name} 只看到一个看得见的分支：{got}"
        assert len(keysets) == 1, f"{name} 的两支键集合仍不同：{got}"


def test_scanner_reports_a_deliberately_removed_key(tmp_path: Path) -> None:
    """负控：复制当前字节、只删一个键 ⇒ 同一个扫描函数必须报出不一致。"""
    raw = (TOOLS / "search_tools.py").read_text(encoding="utf-8")
    anchor = '"matched_key": None,'
    assert anchor in raw, (
        "负控锚点不在了（`search_tools.py` 里没有 "
        '"matched_key": None,`）—— 锚点漂了就必须让这条判据红'
    )
    dst = tmp_path / "search_tools.py"
    dst.write_text(raw.replace(anchor, "", 1), encoding="utf-8", newline="")
    assert anchor not in dst.read_text(encoding="utf-8"), "注入没生效（副本里那一行还在）"
    print("负控指纹：副本 sha256 =", hashlib.sha256(dst.read_bytes()).hexdigest()[:16])

    found, _invisible = scan(tmp_path)
    bad = _disagreeing(found)
    assert bad, "删掉一个键之后扫描器没报不一致 ⇒ 这条判据是真空的（永远通过）"
    assert any("_h_register" in k for k in bad), f"报的不是预期那一处：{sorted(bad)}"
