"""全局不变量校验。

为什么需要一个独立的校验器，而不是"相信写入路径是对的"：

- 写入路径只覆盖"正常流程"。而本系统的数据会被两个智能体 + 可能的人工编辑同时
  触碰，schema 级校验（`schema.validate`）只能保证"单行自洽"，管不了跨表一致性
  ——例如 `relations.lit_id` 指向的文献是否真的存在、`related_concepts` 是否与关系表
  一致、`processed=true` 的文献是否真的处理过。
- 校验器也是自愈的入口：`related_concepts` 若与派生结果不一致，报告里会给出
  "应该是多少"，可以直接据此修复，而不是靠人肉比对。

`verify` 分两级：默认只做静态检查（快，随时可跑）；`--deep` 会重新打开文献做引文复核
（慢，需要文件在本地）。`--deep` 报两类引文问题，分级不同：引文找不到
（`quote_not_found` / `quote_known_unverifiable`）与引文逐字存在、但页码不在声明的
范围内（`page_range_mismatch`，`E-11`）—— 后者的引文是真的，错的是页码标注，
所以是 warning，处置是改 `page_range` 而不是查幻觉。
"""

from __future__ import annotations

import re

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import conceptrows as CR
from . import dedup as D
from . import dependency_use as DU
from . import evidencebits as EB
from . import interactions as IX
from . import litread as LR
from . import manuscriptfamily as MFAM
from . import schema as S
from . import signatures as SIG
from . import statementledger as SL  # 命题台账的查口（按号 / 按关键词，只读、零模型）
from . import textutil as T
# 假 `proof_review` 那一格：判据本体在 `verifications`（写入期闸、
# 收工门、审计期三处读同一处口径 —— 这里不抄第二份"什么叫一签"）。
from . import verifications as VR
from .agent_b import QUOTE_OUT_OF_DECLARED_RANGE as OUT_OF_DECLARED_RANGE
from .agent_e import declared_name_of_notes
from .formalgw import concluded_names
from .quoteverify import check_quote
from .store import MAX_ID, Store

#: 引用前缀的受控词表 —— `documents.*.claims[].citations` 里允许出现的那几档。
#:
#: 它曾各写两份字面量（判据里一份 `("rel","lit","exp","eval")`、拒绝消息里一份
#: `"（应为 rel:/lit:/exp:）"`），而两份不等 —— 消息漏了 `eval:`，调用方按消息改写法就会把合法
#: 引用当成非法。所以词表只留这一个来源，判据与消息都从它派生（`FC-03`：同一件事不许有两份定义）。
#: 前缀的唯一声明面是 `schema.CITATION_PREFIXES`（`tests/test_stmt_citation_prefix.py` 钉住）。题 18
#: 取值/类型/次序与两个引用点逐字不变。
#: 【FC-27 禁改区 · 本次改动所有者授权、主控代改】本文件登记在 `.noai-paths` 的 `[category: auth-audit]`。
CITATION_KINDS: tuple[str, ...] = tuple(S.CITATION_PREFIXES)
#: 逐档判据分支里各写了哪些 kind。它与 `CITATION_KINDS` 必须同轮改 ——
#: 这个常量是"分支那一侧"的声明，为的是让漂移在导入期就可见（见下面的断言）。
#:
#: 它与 `CITATION_KINDS` 现在是两个面，不再是两份清单：`CITATION_KINDS` 来自
#: 声明面（`schema.CITATION_PREFIXES`），本常量来自逐档判据分支
#: （`elif kind == "rel" and ...` 这样逐档写的；引用形状由 `textutil.citation_ref_parts`
#: 给，这里只关心它落在哪一档）。于是下面那条导入期断言的含义从"两份字面量互等"
#: 升级成"声明面与实现面脱钩就炸"：往声明面加一个前缀而不加分支（或反过来）
#: 都会在导入期红 —— 这正是 `D10` 活了很久的那个缺口
#: （没有任何一条既有断言会因为消息写错而变红）。
_BRANCH_KINDS: tuple[str, ...] = ("rel", "lit", "exp", "eval", "doc", "stmt")
assert set(CITATION_KINDS) == set(_BRANCH_KINDS), (
    f"CITATION_KINDS={sorted(CITATION_KINDS)} 与逐档判据分支 "
    f"{sorted(_BRANCH_KINDS)} 脱钩 —— 两边必须同轮改"
    "（改声明面就要同时加/删一条 `elif kind == ...` 分支）"
)


@dataclass
class Issue:
    level: str  # error | warning
    table: str
    row_id: str | None
    code: str
    message: str

    def to_dict(self) -> dict:
        return {
            "level": self.level,
            "table": self.table,
            "row_id": self.row_id,
            "code": self.code,
            "message": self.message,
        }


@dataclass
class VerifyReport:
    # `checked` 的值是三态的（`errors-5`）：整数 = 查了多少条；
    # None = 这一项没查成（例如计数器找不到对应的表）。
    # 缺键仍然只表示"这一类检查不适用于本次审计"，与 None 不是一回事。
    checked: dict[str, int | None] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)
    deep: bool = False
    #: 未处理文献的读数（`litread.unprocessed_literature_reading` 的同一份实现）：
    #: `{checked, count, ids, with_relations, rows, note, should_dispatch, dispatch}`。
    #: 它是给 M/B 的可执行读数（"还剩几篇没消化、哪几篇已经动过手"），不是第二套判据。
    unprocessed_literature: dict = field(default_factory=dict)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "deep": self.deep,
            "checked": self.checked,
            "errors": [i.to_dict() for i in self.errors],
            "warnings": [i.to_dict() for i in self.warnings],
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "unprocessed_literature": self.unprocessed_literature,
        }


def _band_contiguity(rows: list[dict], id_field: str, lo: int) -> tuple[bool, list[str]]:
    """一段号（闭区间起点 `lo`）里的连续性：本段的号该是 `lo, lo+1, …`。

    分号段的类别（`schema.ID_SEGMENTS`，今天只有 `experiment` 的 E / L 两段）不能拿
    「从 0 起连续」去判：L 那一段从 500000 起，按全局判会造出 50 万个假缺口。
    逐段判的口径与 `_id_contiguity` 相同，只是起点换成这一段的起点。
    """
    ids = sorted(int(str(r[id_field])) for r in rows
                 if str(r.get(id_field) or "").isdigit())
    if not ids:
        return True, []
    have = set(ids)
    # 按值做集合差：按位 zip 会在前面已有一个空洞时，把后面的每个现有号
    # 都顶成"缺号"（例如 0000,0002,0003 会被报成缺 0001、0002）。
    missing = [S.format_id(n) for n in range(lo, ids[-1] + 1) if n not in have]
    return (not missing), missing


def _id_contiguity(rows: list[dict], id_field: str) -> tuple[bool, list[str], int]:
    """检查 4 位 ID 是否从 0000 起连续无空洞。

    空洞本身不是错误（ID 只需唯一+单调），但值得报警告：它通常意味着"分配了 ID 却没建成行"。
    `D-R44`（第 44 轮新发现，判据四第 5 组的负控里撞出来的）：非数字 ID 不许把审计器炸掉。
    实测形态（库里有一行 `lit_id='raw-p3-97'` 时）：`int(ids[-1])`
    直接抛 `ValueError: invalid literal for int() with base 10: 'raw-p3-97'` —— `verify_all`
    于是从"审计器"变成"崩溃点"：调用方拿到一次 Python 异常，而不是一条"ID 不合法"的 finding。
    三态纪律里"查了、结论是坏"与"没查成"必须分开，而崩掉两者都不是。现在：非数字 ID 被显式
    报出来（`missing` 里给出那些串），`maxid` 只取数字 ID 的最大值（一个都没有时为 -1，与
    "空表"同形 —— 那本身会由 schema 级判据接住）。
    """
    ids = sorted(str(r[id_field]) for r in rows if id_field in r)
    if not ids:
        return True, [], -1
    numeric = [i for i in ids if i.isdigit()]
    bad = sorted({i for i in ids if not i.isdigit()})
    if bad:
        # 有非法 ID ⇒ 这一条判据的结论是"坏"（不是"没查成"），并把它报出来。
        return False, bad, (max(int(i) for i in numeric) if numeric else -1)
    # 按数值比，不按固定宽度比：宽度是 `schema.ID_DIGITS` 一处定义的
    # 而盘上同时存在两种宽度的历史行 ——
    # 按字面量比会把全部旧行报成"缺号"（那是假读数，不是缺号）。
    nums = sorted(int(i) for i in ids)
    have = set(nums)
    # 缺号列表同样是集合差：按位比较（第 i 位应当等于 i）在多空洞时会把
    # 后续所有现有号都算成缺号（0000,0002,0003 会误报 0002 也缺）。
    missing = [S.format_id(n) for n in range(0, nums[-1] + 1) if n not in have]
    return (not missing), missing, nums[-1]


def _check_1(rep, store):
    """`verify_all` 的第 1 段（行 162–265）。

    由 `temp/_t5_split.py` 逐字搬移而来：判据一条没改，只是换了个位置。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    # ---- schema 级（逐表逐行）
    for table in S.TABLES:
        doc = store.read(table)
        rep.checked[table] = len(doc.get("rows") or [])
        try:
            S.validate_table(table, doc)
        except (ValueError, TypeError) as e:
            rep.issues.append(Issue("error", table, None, "schema_invalid", str(e)))

    requests = store.rows("search_requests")
    literature = store.rows("literature")
    # 概念行读合成视图（`conceptrows`，并表过渡期）：老表（`concepts`）与新标准
    # （`statements` 里 `kind="concept"` 的那些行）合成一个视图、同号去重。
    # 直接读老表会在迁移之后读到 0（表已删），直接读新标准会在迁移之前读不到老行 ——
    # 两条路都会让这份审计静默瞎掉，而"没报问题"与"没看见"在报告里同形。
    # 投影用老字段名（`concept_id`/`name`/`definition`）阅读侧一次只搬一件事：
    # 先换读口，再逐处改字段名（见 `conceptrows.view` 的 docstring）。
    _crow_view = CR.view(store, shape="legacy")
    concepts = list(_crow_view["rows"])
    if not _crow_view["checked"]:
        # 三态：读不成 ⇒ 报出来，不许当成"库里没有概念"（那会让下面每一条
        # 关系都变成"指向一个不存在的概念"，满屏假红——比不报更糟）。
        # `rep.checked["concept_view"] = None` 是三态里的"没查成"那一档：
        # `_check_3` 据此把 `dangling_concept` 那一段整段跳过（并记下跳过了几条），
        # 而不是让它拿一个空的概念表去逐条关系报红。
        # 这一格必须有实现（`test_the_concept_view_during_the_merge.py` 钉住：1 条关系且概念视图
        # 读不成时，会报 `concept_view_unreadable` + 跳过 `dangling_concept`）。
        rep.checked["concept_view"] = None
        rep.issues.append(Issue(
            "error", "concepts", None, "concept_view_unreadable",
            f"概念行的合成视图读不成（{_crow_view['reason']}）⇒ 这一段的两条判据都没做成："
            "概念表/命题表至少有一边读不出来，而'读不出来'与'库里没有概念'必须分得开；"
            "`relations` 那一段的 `dangling_concept` 也随之整段跳过（跳过的条数记在 "
            "`checked.dangling_concept_skipped_relations`）—— 拿一个空的概念表逐条关系报红"
            "只会造出满屏假红，把真问题淹掉"))
    else:
        rep.checked["concept_view"] = len(concepts)
    relations = store.rows("relations")

    lit_by_id = {r.get("lit_id"): r for r in literature}
    con_by_id = {r.get("concept_id"): r for r in concepts}   # 坏行没有这个键
    rel_by_id = {r.get("relation_id"): r for r in relations}  # 同上

    # ---- ID 唯一性与连续性
    #
    #  "哪些表属于 4 位编号空间"必须从 schema 推导，不许写死表名。
    #
    # 写死一张表的名单会让新表直接炸：`reprocess_requests`（ID 形如 `p-NNNN`）若被
    # `_id_contiguity` 做 `int("p-0001")` ⇒ verify 自己崩掉，而崩掉的原因与"库里有没有
    # 问题"完全无关。
    # 判据只有一个：这个表的 id_field 是否被 ID_COUNTERS 覆盖。
    counter_fields = set(S.ID_COUNTERS.values())
    for table, spec in S.TABLES.items():
        rows = store.rows(table)
        idf = spec["id_field"]
        ids = [r.get(idf) for r in rows]
        # 判重一趟扫完：原先对每个 id 各做一次 `ids.count(i)` —— 每张表 O(n²)
        # （6000 行 = 3600 万次比较），而"出现两次以上"只要一份见过的集合：
        # 第一次见到入 `seen`，再见到入 `dupes`。结果集与
        # `{i for i in ids if ids.count(i) > 1}` 相同（`sorted(dupes)` 的次序未变）。
        seen_ids: set[Any] = set()
        dupes: set[Any] = set()
        for i in ids:
            if i in seen_ids:
                dupes.add(i)
            else:
                seen_ids.add(i)
        for d in sorted(dupes):
            rep.issues.append(Issue("error", table, d, "duplicate_id", f"{idf}={d} 重复出现"))
        if idf not in counter_fields:
            continue  # 非 4 位编号空间（`r-NNNN` / `p-NNNN` 这类过程记录）
        bands = S.counter_bands(spec["id_kind"])
        if len(bands) > 1:
            # 分号段的类别：逐段判连续（理由见 `_band_contiguity`）。每一段各报一条，
            # 读数里带段名 —— 「哪一段有缺口」与「整表有缺口」是两件不同的事。
            for label, (lo, hi) in sorted(bands.items(), key=lambda kv: kv[1][0]):
                band_rows = [r for r in rows
                             if str(r.get(idf) or "").isdigit()
                             and lo <= int(str(r.get(idf))) <= hi]
                if not band_rows:
                    continue
                contiguous, missing = _band_contiguity(band_rows, idf, lo)
                if not contiguous:
                    rep.issues.append(
                        Issue("warning", table, None, "id_gap",
                              f"{idf} 在 {spec['id_kind']}:{label} 这一段不连续，"
                              f"缺 {missing[:8]}{'…' if len(missing) > 8 else ''}；"
                              "通常是某次事务分配了 ID 但未建成行（无害，但值得查）"))
            continue
        contiguous, missing, maxid = _id_contiguity(rows, idf)
        if not contiguous:
            rep.issues.append(
                Issue(
                    "warning",
                    table,
                    None,
                    "id_gap",
                    f"{idf} 不连续，缺 {missing[:8]}{'…' if len(missing) > 8 else ''}；"
                    "通常是某次事务分配了 ID 但未建成行（无害，但值得查）",
                )
            )

    # ---- counters 与已用 ID 的一致性
    counters = (store.read("counters") or {}).get("counters", {}) or {}
    rep.checked["counters"] = len(counters)
    for kind, field in S.ID_COUNTERS.items():
        # 从 ID_COUNTERS 反查表名，而不是写死一张映射 —— 否则每新增一张表都要改这里，
        # 忘了改就会在 verify 里 KeyError（新增 research_questions/analysis_reports 时正是如此）。
        table = next((t for t, sp in S.TABLES.items() if sp["id_field"] == field), None)
        if table is None:
            # 这里不能直接 continue：既不记 Issue 也不写 checked 的话，
            # 于是"这个计数器没查成"与"查过、没问题"在报告里完全同形
            # （checked 里缺一个键不等于有问题，ok 也照样是 True）。
            # 审计器最不该有的形态就是"悄悄少查一项而仍然报通过"：
            # 将来某次 schema 改名只改了 ID_COUNTERS，这条路径就会安静地
            # 让整个计数器检查消失。所以这里显式写三态里的"没查成"这一档，
            # 并记一条 issue。级别取 warning 而不是 error：它本身不是数据坏了，
            # 是"这次审计有一项没做" —— 但它必须出现在报告里。
            # 与上面那处 `idf not in counter_fields` 的跳过区分开：那里的跳过
            # 是判据的一部分（非 4 位编号空间本就不该做连续性检查），
            # 这里的跳过是失败。
            rep.checked[kind] = None
            rep.issues.append(
                Issue(
                    "warning",
                    "counters",
                    kind,
                    "counter_table_missing",
                    f"计数器 {kind}（id_field={field}）在 schema.TABLES 里找不到对应的表 "
                    f"⇒ 这一项没查成（不是查过没问题）：无法核对计数器与已用 ID 是否一致。"
                    "处理：确认 ID_COUNTERS 与 TABLES 是否已被同时改过。",
                )
            )
            continue
        # 这里也必须容忍非法 ID：`int(r[field])` 会把
        # "库里有一行 ID 不成形态"变成一次 `ValueError` 崩溃 —— 而 `verify_all`
        # 是审计器，它该把这件事报出来（`_id_contiguity` 已经会报），
        # 不该自己炸。非数字 ID 在这里被跳过（已经由上面那条 `id_gap` 记账）。
        #
        # 分号段的类别（`schema.ID_SEGMENTS`）逐段核：每一段有自己的计数器与自己的起点 ——
        # 拿整表的最大号去核 E 的计数器，会把 L 发过的 500000 读成「E 落后了 50 万」，
        # 而那是假红（两个角色本来就不共号）。
        for label, (lo, hi) in sorted(S.counter_bands(kind).items(),
                                      key=lambda kv: kv[1][0]):
            key = S.id_counter_key(kind, label)
            used = [int(r[field]) for r in store.rows(table)
                    if field in r and str(r[field]).isdigit()
                    and lo <= int(str(r[field])) <= hi]
            want = (max(used) + 1) if used else lo
            got = _safe_int(counters.get(key, lo))
            if got < want:
                rep.issues.append(
                    Issue(
                        "error",
                        "counters",
                        key,
                        "counter_behind",
                        f"{key} 计数器为 {got}，但表里已用到 {want - 1}；继续分配会**撞号**。"
                        "处理：把 counters.json 的该值改为 max(已用)+1，或 `agentflow rebuild`。",
                    )
                )
            if got > hi + 1:
                rep.issues.append(Issue(
                    "error", "counters", key, "counter_overflow",
                    f"{key} 计数器 {got} 超出这一段的号段（{S.format_id(lo)}–"
                    f"{S.format_id(hi)}）"))

    return con_by_id, concepts, lit_by_id, literature, rel_by_id, relations, requests




def _check_2(rep, lit_by_id, literature, requests, store):
    """`verify_all` 的第 2 段（行 267–335）。

    由 `temp/_t5_split.py` 逐字搬移而来：判据一条没改，只是换了个位置。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    # ---- 请求 ↔ 文献 双向可追溯
    for r in requests:
        rid = r.get("request_id")
        for lid in r.get("result_lit_ids") or []:
            if lid not in lit_by_id:
                rep.issues.append(
                    Issue("error", "search_requests", rid, "dangling_lit_ref",
                          f"result_lit_ids 含不存在的文献 {lid}")
                )
        # 这条检查必须与 schema 的规则一致，否则它就是一个假警报源。
        #
        # 原实现是"`done=true` 且既无 `result_lit_ids` 也无 `last_error` ⇒ error"。但 `outcome="no_results"`
        # （搜索正常执行、确实没有命中）本来就是一个有效的终局，而 `schema.SearchRequest.validate` 明确允许
        # 这种组合（见 `SEARCH_OUTCOMES` 的说明）。后果实测：一条 `outcome="no_results"` 的请求让 `verify`
        # 报 error —— 而"假报警比不校验更糟，因为它会训练人忽略告警"（FC-11：校验器与写入方必须共享同一份规则）。
        # 修法：只在 schema 判不出语义的那一种情况下报 —— `outcome` 缺失（历史数据）且既无文献也无错误，
        # 此时"跑过了"与"空转"确实无法区分；其余情形交由 `schema.SearchRequest.validate`。
        if r.get("done") and r.get("outcome") is None \
                and not (r.get("result_lit_ids") or r.get("last_error")):
            rep.issues.append(
                Issue("error", "search_requests", rid, "done_without_result",
                      "done=true、outcome 缺失、且既无 result_lit_ids 也无 last_error —— "
                      "无法判断是真的搜索过还是空转。请补 outcome（ok/all_rejected/"
                      "search_failed/query_not_applicable）")
            )

    # ---- I7 在途上限的事后读数（CS-1 的乙半边，批 R19 新增；本段其余部分是 T-5 的逐字搬移）
    #
    # 为什么必须有这条读数：I7 的闸门（`interactions.admit_search_request`）只装在
    # 角色面的入队口上；人工面（CLI `submit`、WebUI `/api/submit`）刻意不过闸门 ——
    # 理由逐字写在 `agent_a/core.py:60-63`（"CLI 那条人工路径不闸（人自己知道自己在提交什么）"）。
    # 于是"在途超过上限"在盘上是一个合法状态。合法不等于不必看见：上限是 A 的产能约束，
    # 超了就意味着 A 的队列比设计的更长，而在此之前没有任何地方会说出这件事
    # （角色面被闸门挡住 ⇒ 没有读数；人工面不闸 ⇒ 也没有读数。这正是"没人看守的那条边"）。
    #
    # 判据只报事实、不判对错：人有权把队列排长（他可能正要手工塞一批），
    # 机器要做的是把"谁把它排长的"指名道姓地写下来，而不是替人决定不许。
    inflight = IX.inflight_requests(requests)
    rep.checked["inflight_requests"] = len(inflight)
    _limit = IX.DEFAULTS["max_inflight_requests"]
    if len(inflight) > _limit:
        by: dict[str, int] = {}
        for r in inflight:
            by[str(r.get("submitted_by") or "")] = by.get(str(r.get("submitted_by") or ""), 0) + 1
        detail = "、".join(f"{k or '(空)'}×{v}"
                          for k, v in sorted(by.items(), key=lambda kv: (-kv[1], kv[0])))
        rep.issues.append(Issue(
            "warning", "search_requests", None, "inflight_over_limit",
            f"在途检索请求 {len(inflight)} 条，超过 I7 上限 {_limit}（按提交方：{detail}）—— "
            "角色面的入队口都过 `admit_search_request`，所以超限只可能来自**不过闸门的人工面**"
            "（CLI `submit` / WebUI `/api/submit`；那是写下来的设计决定，见 "
            "`agent_a/core.py:60-63`）或历史数据。这一条**不拦**（人有权把队列排长），"
            "只把'谁排长的'记下来；要拦的是角色面那几条路，它们已经被闸门挡住",
        ))

    # ---- 在途行的提交方是否都登记过（`schema.SUBMITTER_DEFAULT_PRIORITY`）
    #
    # `schema.py:46-49` 逐字要求"本框架自己的角色必须显式登记，不能靠'未登记 ⇒ low'
    # 这条兜底"（否则"F 提交的需求读到 low，看上去像框架决定它不重要，实际是框架没登记它"）。
    # 登记面漂了不会让任何判据变红，所以在审计里读一次：过闸门的来源若不在那张表里，
    # 它的优先级会落到 low、理由串会写成"陌生来源" —— 对框架自己的角色那是一句错话。
    # 只读在途行：请求结束之后 `priority` 已经是历史，活着的那个值才是排队依据。
    _strangers = sorted({str(r.get("submitted_by") or "") for r in inflight}
                        - set(S.SUBMITTER_DEFAULT_PRIORITY))
    if _strangers:
        rep.issues.append(Issue(
            "warning", "search_requests", None, "unregistered_submitter",
            f"在途行里有没登记的提交方：{_strangers} —— 它们不在 "
            "`schema.SUBMITTER_DEFAULT_PRIORITY` 里。过闸门的来源会因此把优先级落到 low，"
            "理由串写成'未登记默认优先级 ⇒ 落到 low（不让陌生来源插队）'；不过闸门的人工面"
            "（CLI/WebUI）读不到那张表，它们的 priority 是行上写下的值。两种都不必然错，"
            "但'谁是陌生来源'必须是有意为之（`schema.py:46-49`）；本读数只报事实 ——"
            "有意的就把它登记进那张表，无意的就补上",
        ))

    for l in literature:
        lid = l.get("lit_id")
        for rid in l.get("source_request_ids") or []:
            if not any(x.get("request_id") == rid for x in requests):
                rep.issues.append(
                    Issue("warning", "literature", lid, "unknown_request_ref",
                          f"source_request_ids 指向未知请求 {rid}")
                )
        # ---- 命中校验：下错了的那一篇不许被消化。
        #
        # 为什么这条必须是 error 而不是 warning：真机实测里 A 把 Brown 1971
        # 下成了 2022 年另一篇 CLT 论文 —— 登记成功、下载成功、569,776 字节的真 PDF，
        # 没有任何地方报出来，于是下游会拿一篇无关文献去建概念与命题。
        # 这是"静默登记成找到"的形态，与 FC-23 那一族同源（把不是自己的东西当成自己的）。
        #
        # 分级：`mismatch` + 已消化 ⇒ error（必须撤）；`partial` + 已消化 ⇒ warning
        # （同一篇、元数据有出入，值得看一眼但不必然错）。
        if str(l.get("matched") or "") == "mismatch" and l.get("processed"):
            rep.issues.append(Issue(
                "error", "literature", lid, "mismatch_literature_processed",
                f"文献 {lid} 的命中校验结论是 matched='mismatch'（检索回来的不是派活时点名的"
                "那一篇），却已经被 processed ⇒ 下游会拿一篇无关文献建概念与命题。"
                "要么重新检索到对的那一篇，要么把这一行的 processed 撤回去（§2 R1b："
                "mismatch 不许进 processed）",
            ))
        elif str(l.get("matched") or "") == "partial" and l.get("processed"):
            rep.issues.append(Issue(
                "warning", "literature", lid, "partial_match_processed",
                f"文献 {lid} 的 matched='partial'（同一篇但元数据有出入）且已被消化："
                "确认了是同一篇就把它改成 exact，不是就按 mismatch 处理 —— 别让它停在中间态",
            ))

    # ---- 文献：文件是否真的在
    #
    # 只认 `library/` 一个基准（`store.library_path`）不够：B 的抽取入口用
    # `litread.resolve_literature_path` 的两基准解析，于是同一份盘上文件，B 说"找到了
    # （path_base=workspace）"，审计说"文件不存在"（现场 `ws03_legacy` 的 000003）。
    # 判据不另写一份：与抽取入口调**同一个** `litread.resolve_literature_path`，并把
    # `base` 读数带进报告 —— `checked.literature_path_base_*` 计数，加上 workspace 那一档
    # 单独一条 warning（点名"这一行是存量写法、B 领取时会归一"）。
    for l in literature:
        lid = l.get("lit_id")
        p = l.get("path")
        dl = l.get("download") or {}
        if p:
            try:
                resolved = LR.resolve_literature_path(store.root, store.library, p)
            except (OSError, ValueError) as e:
                rep.issues.append(
                    Issue("error", "literature", lid, "path_escape", str(e)))
                continue
            if resolved.found:
                key = (f"literature_path_base_{resolved.base}"
                       if resolved.base else "literature_path_base_unresolved")
                rep.checked[key] = int(rep.checked.get(key) or 0) + 1
                if resolved.base == LR.BASE_WORKSPACE:
                    # 只在"按 workspace 基准才读到"这一档报：它说明行上还是存量写法
                    # （`library/…` 多一层）。这不是错误 —— 文件确实在，只是坐标系多了一层；
                    # B 领取时会把这一格归一化后落盘（`agent_b/core._normalize_legacy_literature_paths`）。
                    rep.issues.append(Issue(
                        "warning", "literature", lid, "path_workspace_base",
                        f"文献 {lid} 的 path={p} 只按 workspace 基准读得到"
                        f"（path_base=workspace，解析到 {resolved.path}）：这一行是 "
                        "`library/` 前缀的存量写法，B 领取时会归一化后落盘；也可以 "
                        "`table.update(... patch={'path': ...})` 手动修成规范形态"))
            elif not resolved.candidates:
                # 形状本身越界（绝对路径 / `..`）：沿用 `store.library_path` 的拒信 ——
                # "路径非法"与"文件不存在"是两件事，不能折成一个读数。
                try:
                    store.library_path(p)
                except Exception as e:  # noqa: BLE001
                    rep.issues.append(
                        Issue("error", "literature", lid, "path_escape", str(e)))
                else:  # 解析器给不出候选、library 基准也不拒：如实报出解析器原话
                    rep.issues.append(
                        Issue("error", "literature", lid, "file_missing",
                              f"表里登记了 path={p} 但文件不存在（B 会跳过它）："
                              f"{resolved.reason}"))
            else:
                # 两基准都缺 ⇒ 候选绝对路径一个都不许省（`reason` 已逐个列出）。
                rep.issues.append(
                    Issue("error", "literature", lid, "file_missing",
                          f"表里登记了 path={p} 但文件不存在（B 会跳过它）："
                          f"{resolved.reason}")
                )
        elif dl.get("status") == "ok":
            rep.issues.append(
                Issue("warning", "literature", lid, "ok_without_path",
                      "download.status=ok 但没有 path，元数据与实际不一致")
            )
        elif dl.get("status") == "content_mismatch":
            # 缺陷 #8 的契约：检测到内容类型不符时，字节必须留作证据。
            # 丢了文件就再也无法回答"对方到底返回了什么"，而那个答案正是修复的依据。
            # 2026-11-26 LANDINGIDENT ④：证据字节不再住 `library/<文献号>/`
            # （那里是文献原件的位置，WAF 页住进去会被当成原件抽取），改落
            # `downloads/rejected/` ⇒ 本判据要认 `download.evidence_path` 那一格，
            # 否则"证据留下了"会被报成"没留下"（读数不许撒谎）。
            kept = str(dl.get("evidence_path")
                       or (dl.get("landing") or {}).get("evidence") or "")
            if not kept:
                rep.issues.append(
                    Issue("warning", "literature", lid, "mismatch_without_evidence",
                          "download.status=content_mismatch 但没有 path —— 证据字节没被保留，"
                          "事后无法核查对方返回了什么（缺陷 #8 的契约要求保留）")
                )




def _unprocessed_lit_evidence(cls: Mapping[str, Any]) -> str:
    """`processed=false` 那一档的证据格（游标 / 关系时刻 / `download.note`）。

    这三个格是判"要不要派 B 处理"的最小集合：有没有游标说明 B 抽到哪、关系是什么
    时候建的说明它写在读前还是读后、`download.note` 说明候选期到底抽没抽过。
    """
    at = "、".join(cls.get("relation_created_at") or ()) or "（行上没有 created_at）"
    note = str(cls.get("download_note") or "") or "（空）"
    cursor = cls.get("cursor")
    if isinstance(cursor, Mapping):
        cur = (f"extract_resume.chunks_done={cursor.get('chunks_done')}/"
               f"chunks_usable={cursor.get('chunks_usable')}"
               f"（stage={cursor.get('stage') or '?'}，"
               f"游标时刻={cursor.get('at') or '?'}）")
    else:
        cur = "无 extract_resume 游标"
    return (f"文献 {cls.get('lit_id')}：processed=false；{cur}；"
            f"关系建立时刻={at}；download.note={note}")


def _lit_not_processed_message(cls: Mapping[str, Any], rid: Any) -> tuple[str, str]:
    """`lit_not_processed` 的分级与证据句（返回 `(level, message)`）。

    判据不是"有没有关系"，而是"这条关系有没有读证据"：

    - `budget_stop` / `candidate_read`：两条合法写路，各有机器证据（续跑游标 /
      候选期抽读回执）⇒ warning。这是"源拿到了、还没处理"的正常状态，保留可见性，
      但不再当 error 去修 —— 要处理就单派 B。
    - 两条机器证据都没有 ⇒ error。这是真的"关系写在读之前"（§2.4 的写入顺序），
      不能因为上面那一档放宽而一并放掉（反真空）。

    自由文本 `unprocessed_reason` 不参与分级：它可以写得很像证据，但证明不了读过。
    """
    ev = _unprocessed_lit_evidence(cls)
    path = str(cls.get("write_path") or "")
    if path == "budget_stop":
        return ("warning",
                f"{ev}；关系={rid}。这是「源拿到了、还没处理」的正常状态"
                "（写路=预算停止：已抽块的关系落盘、processed 故意不翻、游标留着）"
                "，不是写入顺序违规。需要处理就单派 B"
                "（conductor.summon(target_role=\"B\", task=…)；B.run_once 会按 "
                "extract_resume 从上次停处接着抽），别把这一档当错误修。")
    if path == "candidate_read":
        return ("warning",
                f"{ev}；关系={rid}。这是「源拿到了、还没处理」的正常状态"
                "（写路=候选期抽读：引文取自候选期抽读件，全文还没被 B 抽完）"
                "，不是写入顺序违规。需要处理就单派 B"
                "（conductor.summon(target_role=\"B\", task=…)；B.run_once 会抽全文），"
                "别把这一档当错误修。")
    return ("error",
            f"{ev}；关系={rid}。这一条在盘上没有可解释的读证据（无续跑游标、"
            "download.note 里也没有「候选期已抽读」回执），而关系已经存在 "
            "⇒ 关系写在读之前（违反 §2.4 的写入顺序）。先让 B 读这一篇"
            "（run_once）再建关系；若它确实读过，补上机器证据（预算停止游标 / "
            "候选期抽读回执）。")


def _check_3(rep, con_by_id, lit_by_id, rel_by_id, relations):
    """`verify_all` 的第 3 段（行 337–402）。

    由 `temp/_t5_split.py` 逐字搬移而来：判据一条没改，只是换了个位置。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    # ---- 关系
    #
    # `dangling_concept` 只在概念视图查成了的时候判：视图读不成时 `con_by_id`
    # 是空的，逐条关系报"引用了不存在的概念"会把真问题淹掉（`_check_1` 已经报过
    # `concept_view_unreadable`，那一条才是要读的东西）。跳过要计数，不许静默
    # （三态纪律）：`checked.dangling_concept_skipped_relations` 是这一段的"没查成"读数。
    concept_view_ok = rep.checked.get("concept_view", 0) is not None
    dangling_skipped = 0
    rels_by_lit: dict[str, list[dict]] = {}
    for r in relations:
        rels_by_lit.setdefault(str(r.get("lit_id") or ""), []).append(r)
    for r in relations:
        rid = r.get("relation_id")
        cids = r.get("concept_ids") or []
        if len(cids) < 2:
            rep.issues.append(Issue("error", "relations", rid, "too_few_concepts", f"概念组只有 {len(cids)} 个"))
        if cids != sorted(set(cids)):
            rep.issues.append(Issue("error", "relations", rid, "unsorted_concepts", f"concept_ids 未升序去重：{cids}"))
        if not concept_view_ok:
            dangling_skipped += 1
        else:
            for c in cids:
                if c not in con_by_id:
                    rep.issues.append(Issue("error", "relations", rid, "dangling_concept", f"引用了不存在的概念 {c}"))
        if r.get("concept_group_key") != T.concept_group_key(cids):
            rep.issues.append(
                Issue("error", "relations", rid, "stale_group_key",
                      f"concept_group_key={r.get('concept_group_key')!r} 与 concept_ids 派生的 "
                      f"{T.concept_group_key(cids)!r} 不一致（判重会失效）")
            )
        lid = r.get("lit_id")
        if lid not in lit_by_id:
            rep.issues.append(Issue("error", "relations", rid, "dangling_lit", f"引用了不存在的文献 {lid}"))
        elif not lit_by_id[lid].get("processed"):
            # 需求的因果顺序在这里从"只要未处理就 error"改成"看写路"：预算停止 /
            # 候选期抽读这两条合法写路产出的关系是"源拿到了、还没处理"的正常状态，
            # 降 warning 保留可见性；两条机器证据都没有才是写入顺序违规（仍 error）。
            cls = LR.classify_unprocessed(
                lit_by_id[lid], rels_by_lit.get(str(lid or ""), ()))
            level, message = _lit_not_processed_message(cls, rid)
            rep.issues.append(Issue(level, "relations", rid, "lit_not_processed", message))
        if r.get("duplicate_of") and r["duplicate_of"] not in rel_by_id:
            rep.issues.append(Issue("warning", "relations", rid, "dangling_duplicate_of",
                                    f"duplicate_of 指向不存在的关系 {r['duplicate_of']}"))
        pr = r.get("page_range") or {}
        if pr.get("start") is not None and pr.get("end") is not None and pr["start"] > pr["end"]:
            rep.issues.append(Issue("error", "relations", rid, "bad_page_range", f"页码 start>end：{pr}"))

    # ---- 关系去重自检：同一概念组内不应存在两条 quote_normalized 相同的 active 关系
    if not concept_view_ok:
        # "没查成"的那一档必须落在报告里（不是静默跳过，也不是假装查过）。
        rep.checked["dangling_concept_skipped_relations"] = dangling_skipped
    by_group: dict[str, list[dict]] = {}
    for r in relations:
        if r.get("status") == "rejected":
            continue
        by_group.setdefault(r.get("concept_group_key", ""), []).append(r)
    for gk, rows in by_group.items():
        seen: dict[str, str] = {}
        for r in rows:
            q = r.get("quote_normalized") or T.normalize_for_quote(r.get("quote", ""))
            if not q:
                continue
            if q in seen:
                rep.issues.append(
                    Issue("error", "relations", r.get("relation_id"), "duplicate_quote",
                          f"与 {seen[q]} 在同一概念组 {gk} 内有完全相同的引文（判重漏了）")
                )
            else:
                seen[q] = r.get("relation_id")
        for i, a in enumerate(rows):
            for b in rows[i + 1 :]:
                qa = a.get("quote_normalized") or T.normalize_for_quote(a.get("quote", ""))
                qb = b.get("quote_normalized") or T.normalize_for_quote(b.get("quote", ""))
                if not qa or not qb or qa == qb:
                    continue
                s = T.similarity(qa, qb)
                if s >= 0.92:
                    rep.issues.append(
                        Issue("warning", "relations", b.get("relation_id"), "near_duplicate",
                              f"与 {a.get('relation_id')} 相似度 {s:.3f} ≥ 0.92 却都被标为 "
                              f"{b.get('status')}/{a.get('status')}（判重阈值配置可能被改动）")
                    )




def _check_4(rep, con_by_id, concepts, lit_by_id, rel_by_id, relations, requests, store):
    """`verify_all` 的第 4 段（行 404–467）。

    由 `temp/_t5_split.py` 逐字搬移而来：判据一条没改，只是换了个位置。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    # ---- 概念：related_concepts 是否与关系表派生结果一致
    #
    # 并表过渡期：`concepts` 是合成视图（老表 + 新标准 `kind="concept"`）。
    # `related_concepts` 这一格只有老表有（新标准里那件事由 `relations` 表管，
    # 见 `conceptrows.LEGACY_VIEW_FIELDS`）⇒ 对 `via="statements"` 的那些行，
    # 这一格不是"表里写着空"，而是"这一版没有这一格"。拿它去比派生结果会造出
    # 一条假红（新标准 + 关系表本来就是这个样子），而假红比不报更糟 ——
    # 它训练人忽略告警。所以这里按 `via` 分档：只有老表那一档判这一条，
    # 跳过的行数记进 `checked` 读数（"少判了几行"必须看得见）。
    _related_skipped = 0
    for c in concepts:
        cid = c.get("concept_id")
        # 判据据"这一格有没有权威值"分档（`legacy_related` 由合成视图给：老表那一份
        # 存在 ⇒ 这一格有值），不是据 `via` —— `via` 说的是"这一行以谁为准"，
        # 而 `related_concepts` 只在老表里维护：一行"两边都有"的概念若按 `via` 跳过，
        # 它的这一格就再也没人判了（实测：`add_concept` 夹具改成两处同号之后，
        # `test_wrong_related_concepts_is_reported_as_related_drift` 当场变红）。
        if not (c.get("legacy_related") or str(c.get("via") or "") == "legacy"):
            _related_skipped += 1
            continue
        related = c.get("related_concepts") or []
        if related != sorted(set(related)):
            rep.issues.append(Issue("error", "concepts", cid, "unsorted_related", f"related_concepts 未升序去重：{related}"))
        if cid in related:
            rep.issues.append(Issue("error", "concepts", cid, "self_related", "related_concepts 含自身"))
        for r in related:
            if r not in con_by_id:
                rep.issues.append(Issue("error", "concepts", cid, "dangling_related", f"related_concepts 含不存在的概念 {r}"))
        want = D.derive_related_concepts(cid, relations, include_suspect=True)
        if related != want:
            rep.issues.append(
                Issue(
                    "warning",
                    "concepts",
                    cid,
                    "related_drift",
                    f"related_concepts 与关系表派生结果不一致：表中 {related}，应为 {want}。"
                    "可用 `agentflow repair --related` 整体重算修复。",
                )
            )
    rep.checked["related_concepts_skipped_new_standard"] = _related_skipped

    # ---- C/D 新增表的代号外键（DESIGN-TOOLS.md §8.4）
    # 这两张表全靠 4 位代号互相引用（`origin`、`related_*_ids`、`waiting_request_ids`）。
    # 代号引错是静默的：报告照样生成，只是溯源到不存在的东西。所以必须在校验器里拦住。
    questions = store.rows("research_questions")
    reports = store.rows("analysis_reports")
    req_ids = {r.get("request_id") for r in requests}

    for q in questions:
        qid = q.get("question_id")
        for cid in q.get("related_concept_ids") or []:
            if cid not in con_by_id:
                rep.issues.append(Issue("error", "research_questions", qid, "dangling_concept_ref",
                                        f"related_concept_ids 含不存在的概念 {cid}"))
        for rid in q.get("related_relation_ids") or []:
            if rid not in rel_by_id:
                rep.issues.append(Issue("error", "research_questions", qid, "dangling_relation_ref",
                                        f"related_relation_ids 含不存在的关系 {rid}"))
        for lid in q.get("evidence_lit_ids") or []:
            if lid not in lit_by_id:
                rep.issues.append(Issue("error", "research_questions", qid, "dangling_lit_ref",
                                        f"evidence_lit_ids 含不存在的文献 {lid}"))
        for rid in q.get("waiting_request_ids") or []:
            if rid not in req_ids:
                rep.issues.append(Issue("error", "research_questions", qid, "dangling_request_ref",
                                        f"waiting_request_ids 含不存在的请求 {rid}"))
        # 状态与等待集的一致性（schema 只保证"needs_evidence 必须有等待集"，
        # 这里反向检查"已完成的问题不该还挂着等待项"）
        if q.get("status") in ("answered", "dropped") and q.get("waiting_request_ids"):
            rep.issues.append(Issue("warning", "research_questions", qid, "stale_waiting",
                                    f"status={q.get('status')} 却仍挂着 waiting_request_ids="
                                    f"{q.get('waiting_request_ids')}（应清空，否则 poll 会永远等下去）"))

    for ar in reports:
        arid = ar.get("report_id")
        mp = ar.get("markdown_path")
        if mp:
            p = store.root / mp
            if not p.exists():
                rep.issues.append(Issue("warning", "analysis_reports", arid, "report_file_missing",
                                        f"登记了 markdown_path={mp} 但文件不存在"))

    return questions, req_ids




def _check_dependency_use_points(rep: Any, store: Any, dependencies: list[dict],
                                 documents: list[dict],
                                 experiments: list[dict]) -> None:
    """`dependencies.used_by` / `source_stmt_id` 的使用点在不在册（R5 / 读数审计 R16）。

    从 `_check_5` 抽出（2026-12-02，函数体 >200 行压回线内）。行为逐字节等价：
    同一段代码、同一调用次序、同一 `rep.issues` / `rep.checked` 变更；判据本体仍只有
    `dependency_use.used_by_reading` 一处，本函数只把读数翻成 Issue 与 `checked[...]`。

    三态：`dependencies` 读不成 ⇒ 计数 `None`（不是 0 条）；某张目标表读不成 ⇒ 指到
    它的行记 `unknown`（不是悬空）；`paper/main.tex#…` 那类旧写法记 `unparsed`
    （判不了，既不报悬空也不冒充通过）。只报不拦：全部是 warning。
    """
    # ---- 使用点在不在册（2026-12-02 读数审计 R16 / 本路 R5）
    #
    # 缺口：`dependencies.used_by` 指不到任何在册行时，此前只有"有这条边"这个读数，
    # 没有任何判据（`dangling_dep` 判的是**来源**那一端：closed 却指向不存在的文献 /
    # 实验 / 稿件；`used_by` 这一端没人看）。这里补一条「只报不拦」的 warning：
    # 判据本体只有一处（`dependency_use.used_by_reading`），本段只把读数翻成 Issue
    # 与 `checked[...]`，不抄第二份解析。
    #
    # 三态：`dependencies` 读不成 ⇒ 计数 `None`（不是 0 条）；某张目标表读不成 ⇒
    # 指到它的行记 `unknown`（不是悬空），逐条在 `unknown[]` 里；`paper/main.tex#…`
    # 那类旧写法记 `unparsed`（判不了，既不报悬空也不冒充通过）。
    def _target_rows(name: str) -> list[dict[str, Any]] | None:
        try:
            return list(store.rows(name))
        except Exception:  # noqa: BLE001 - 目标表读不成 ⇒ 那一档记 unknown
            return None

    try:
        dep_use = DU.used_by_reading(
            dependencies,
            statements=_target_rows("statements"), documents=documents,
            experiments=experiments, relations=_target_rows("relations"))
    except Exception as exc:  # noqa: BLE001 - 读数层：读不到就说没查成，不折成 0
        dep_use = DU.unreadable_reading(
            f"依赖使用点没查成（{type(exc).__name__}: {exc}）⇒ 悬空计数记 unknown（不是 0）")
    _use_counts = dep_use.get("counts") or {}
    _source_counts = dep_use.get("source_counts") or {}

    def _merged_count(bucket: str) -> int | None:
        """`used_by` 与 `source_stmt_id` 两个使用点的合计（键名仍是旧四格，不新增键）。

        两个面分别在 `dependency_use.used_by_reading` 里数（`counts` / `source_counts`）：
        只写 `counts` 会让 source 悬空在审计汇总里读成 0（而 warning 又说有一条），
        所以这里合并；`checked` 的键集不改，避免动冻结的 verify 快照。
        """
        vals = [c.get(bucket) for c in (_use_counts, _source_counts)
                if c.get(bucket) is not None]
        return sum(vals) if vals else None

    for _bucket in ("ok", "dangling", "unknown", "unparsed"):
        rep.checked[f"dependency_used_by_{_bucket}"] = _merged_count(_bucket)
    for one in dep_use.get("dangling") or []:
        _is_source = bool(one.get("source"))
        _field = "source_stmt_id" if _is_source else "used_by"
        if _is_source:
            _what = ("这条依赖的被依赖端（来源）指不到在册行（「靠什么站着」读不出来）。"
                     "按 `schema.Dependency` 把 source_stmt_id 改成在册命题号，"
                     "或换一个来源（`source_lit_id` / `source_experiment_id` / "
                     "`source_doc_id`）。本读数只报不拦")
        else:
            _what = ("这条依赖挂在一个不存在的使用点上（「谁用它」读不出来）。"
                     "按 `schema.Dependency` 的写法改成 `stmt:<号>[#pN]` / "
                     "`doc:<号>[#claim]` / `experiment:<号>` / `relation:<号>` 之一。"
                     "本读数只报不拦")
        rep.issues.append(Issue(
            "warning", "dependencies", one.get("dep_id"), "dangling_dependency_used_by",
            f"`{_field}={one.get('used_by')!r}` 指不到在册的行：{one.get('why')} ⇒ "
            + _what,
        ))
    _unparsed = dep_use.get("unparsed") or []
    if _unparsed:
        _shown = "、".join(
            f"{x.get('dep_id')}:{'source_stmt_id' if x.get('source') else 'used_by'}"
            f"={x.get('used_by')}" for x in _unparsed[:5])
        rep.issues.append(Issue(
            "warning", "dependencies", None, "unparsed_dependency_used_by",
            f"有 {len(_unparsed)} 条 `used_by` / `source_stmt_id` 读不懂（{_shown}"
            f"{'…' if len(_unparsed) > 5 else ''}）⇒ 这一档判不了（既不报悬空，也不冒充"
            "通过）；旧写法（`paper/main.tex#…`）逐条见 `dependency_use.used_by_reading` "
            "的 `unparsed`",
        ))
    for one in dep_use.get("unknown") or []:
        _field = "source_stmt_id" if one.get("source") else "used_by"
        rep.issues.append(Issue(
            "warning", "dependencies", one.get("dep_id"), "unknown_dependency_used_by",
            f"`{_field}={one.get('used_by')!r}` 这一档没查成：{one.get('why')} ⇒ "
            "不是「悬空」，也不是「在册」",
        ))


def _check_5(rep, lit_by_id, questions, store):
    """`verify_all` 的第 5 段（行 469–580）。

    由 `temp/_t5_split.py` 逐字搬移而来：判据一条没改，只是换了个位置。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    # ---- E/F/G/H 新增表的交叉引用（同样是"悬空引用"检查的一部分）
    #
    # 为什么每个新表都要在这里过一遍：`schema.py` 的行校验只能保证本行内部自洽
    # （字段非空、枚举合法、交叉字段一致），它看不到别的表。
    # "这个 lit_id 真的存在吗"这种问题只有在这里才可能被发现 —— 而它正是
    # "依赖集不闭合"的技术形态。
    experiments = store.rows("experiments")

    plans = store.rows("attack_plans")
    documents = store.rows("documents")
    dependencies = store.rows("dependencies")
    findings = store.rows("review_findings")
    # `source_stmt_id` 是 closed 依赖的第四种来源（schema.Dependency.validate
    # 已把它列进"必须指向一个已入库的来源"）；写侧会核，存量/直写行由这里核。
    stmt_ids = {str(r.get("stmt_id") or "") for r in store.rows("statements")
                if isinstance(r, Mapping)}

    exp_by_id = {r["experiment_id"]: r for r in experiments}
    doc_by_id = {r["doc_id"]: r for r in documents}
    # FC-24：稿件可以引评测结果，所以它的索引要在稿件检查之前就绪
    eval_by_id = {r["eval_id"]: r for r in store.rows("eval_results")}
    q_id_set = {q.get("question_id") for q in questions}

    for e in experiments:
        eid = e.get("experiment_id")
        qid = e.get("for_question_id")
        if qid and qid not in q_id_set:
            rep.issues.append(Issue("error", "experiments", eid, "dangling_question_ref",
                                    f"for_question_id 指向不存在的研究问题 {qid}"))
        # FC-22 的第二道闸：schema 已在写入时拒绝"计算类称 proof"，
        # 这里再核一遍表里的存量数据（历史数据、手工改过的数据都在射程内）。
        #
        # 纯数值实验把整个命题证掉了也能拿 proof（理由是穷举，签名是那份程序）：
        # 这一闸从"计算类一律不许 proof"变成"穷尽证据齐备才许"，
        # 判据本体只有一处（`numericproof.exhaustion_problems`）。不齐的行照旧是
        # `evidence_kind_overclaim` —— 这正是"算了几千个点就说已证明"的拦网。
        if e.get("evidence_kind") == "proof" and e.get("method") != "formal":
            from . import numericproof as _NP

            _num_problems = _NP.exhaustion_problems(
                method=e.get("method"), observations=e.get("observations"),
                certificate=e.get("certificate"), search_bound=e.get("search_bound"),
                code_path=e.get("code_path"), result=e.get("result"))
            if _num_problems:
                rep.issues.append(Issue(
                    "error", "experiments", eid, "evidence_kind_overclaim",
                    f"method={e.get('method')!r} 却记录 evidence_kind='proof'，"
                    "而穷尽证据不齐（" + "；".join(_num_problems) + "）。"
                    "数值/符号/穷举通常只是交叉验证，不构成证明（FC-22）；"
                    "要拿 proof 就得给出搜索空间 + exhaustive=true + 覆盖说明，"
                    f"并由 {_NP.NUMERIC_SIGNER} 签（证明栏写程序脚本）"))
        if e.get("code_path") and not str(e.get("code_hash") or "").strip():
            rep.issues.append(Issue("error", "experiments", eid, "unhashed_experiment_code",
                                    "有 code_path 却没有 code_hash：这样的'可复现'只是口号"
                                    "（脚本一改，记录就指向了另一段代码）"))
        if e.get("result") == "refutes" and not e.get("counterexample"):
            rep.issues.append(Issue("error", "experiments", eid, "refutation_without_counterexample",
                                    "result='refutes' 但没给 counterexample ⇒ '证否'不可复核"))
        # 真机读数：E 把"这条全称命题为假"写成了 `claim`
        # （本该写被检验的那条命题）、配 `result=supports`，而反例落进了 `certificate`
        # —— `method=exhaustive_search` 本来就要求给出证书，E 给得很诚实（`n=40`、
        # `1681=41×41`）。于是 `counterexample` 那一格是空的（框架只在 `result=refutes`
        # 时收它），收工门那一档实测 `counterexample_or_proof_rows=0`、验收表判 `fail`。
        # 盘上有反例证书、台账那一格却是空的 —— 症状不是"丢了反例"，
        # 而是"机器读数与盘上事实相反"，而下游（五元位、收工门、验收表）读的全是那一格。
        cert = e.get("certificate")
        if (isinstance(cert, dict) and str(cert.get("kind") or "") == "counterexample"
                and str(e.get("result") or "") != "refutes"):
            rep.issues.append(Issue(
                "error", "experiments", eid, "counterexample_certificate_off_ledger",
                f"这一行带了 `certificate.kind='counterexample'`"
                f"（{str(cert)[:160]}），而 result={e.get('result')!r}、"
                f"counterexample={e.get('counterexample')!r} ⇒ 反例在证书里、台账那一格却是空的："
                "收工门的 `counterexample_or_proof_rows` 与五元位的反例读数都会按「没有反例」算"
                "（真机实测过：那一档记 0、验收表判 fail，而判决性证据就在盘上）。"
                "反例只有一个合法落法 —— `claim` 写**被检验的那条命题**、"
                "`result` 写 'refutes'、`counterexample` 给可复核的那一个。",
            ))

    plan_ids = {r["plan_id"] for r in plans}
    for pl in plans:
        pid = pl.get("plan_id")
        qid = pl.get("for_question_id")
        if qid and qid not in q_id_set:
            rep.issues.append(Issue("error", "attack_plans", pid, "dangling_question_ref",
                                    f"for_question_id 指向不存在的研究问题 {qid}"))
        ppid = pl.get("parent_plan_id")
        if ppid and ppid not in plan_ids:
            rep.issues.append(Issue("error", "attack_plans", pid, "dangling_plan_ref",
                                    f"parent_plan_id 指向不存在的计划 {ppid}"))
        # 子目标引用的实验必须真的存在 —— "有数值支持"这句话必须可核对
        for sg in pl.get("subgoals") or []:
            for xid in list(sg.get("experiment_ids") or []) + list(sg.get("proof_experiment_ids") or []):
                if str(xid) not in exp_by_id:
                    rep.issues.append(Issue("error", "attack_plans", pid, "dangling_experiment_ref",
                                            f"子目标 {sg.get('sid')} 引用了不存在的实验 {xid}"))
        if pl.get("status") == "stalled" and not str(pl.get("best_partial") or "").strip():
            rep.issues.append(Issue("error", "attack_plans", pid, "stalled_without_partial",
                                    "stalled 却没写 best_partial：攻坚停下来了却什么都不交出去"))

    # ---- I12 / FC-23：依赖闭合检查（本块是 verify 里最"数学"的一条）
    #
    # 数学上把引用的定理当成自己的定理，会静默放大结论的适用范围。
    # 下面这条检查把"我们依赖了一个拿不到的外部结论"变成一条可查询的事实，
    # 而不是藏在引文角标里。
    dep_ok = 0
    #: `refuted` / `disputed` 的条数（两档）。
    #: 单独记一个读数而不是并进 `dep_ok`：它俩不是"没闭合"，而是"引用本身有问题"，
    #: 处置方向相反（补来源 / 撤结论）。并进同一个数会让两种局面在读数上同形。
    dep_refuted_disputed = 0
    for d in dependencies:
        did = d.get("dep_id")
        used_by = str(d.get("used_by") or "")
        st = str(d.get("status") or "")
        if st == "closed":
            lid, xeid = d.get("source_lit_id"), d.get("source_experiment_id")
            sdid = str(d.get("source_doc_id") or "")
            scid = str(d.get("source_claim_id") or "")
            sstmt = str(d.get("source_stmt_id") or "")
            if lid and lid not in lit_by_id:
                rep.issues.append(Issue("error", "dependencies", did, "dangling_dep",
                                        f"status='closed' 但 source_lit_id={lid} 不在文献表里 ⇒ 空头支票"))
            elif xeid and xeid not in exp_by_id:
                rep.issues.append(Issue("error", "dependencies", did, "dangling_dep",
                                        f"status='closed' 但 source_experiment_id={xeid} 不在实验表里 ⇒ 空头支票"))
            elif sstmt and sstmt not in stmt_ids:
                # 内部来源：引用我们自己命题台账里的一条命题（与 lit/exp/doc 同权）
                rep.issues.append(Issue("error", "dependencies", did, "dangling_dep",
                                        f"status='closed' 但 source_stmt_id={sstmt} 不在 statements 表里 ⇒ 空头支票"))
            elif sdid and sdid not in doc_by_id:
                # 内部来源：引用我们自己的一篇稿子
                rep.issues.append(Issue("error", "dependencies", did, "dangling_dep",
                                        f"status='closed' 但 source_doc_id={sdid} 不在稿件表里 ⇒ 空头支票"))
            elif sdid and scid and scid not in {
                    str(cl.get("claim_id")) for cl in (doc_by_id[sdid].get("claims") or [])
                    if isinstance(cl, dict)}:
                rep.issues.append(Issue("error", "dependencies", did, "dangling_dep",
                                        f"status='closed' 但 source_claim_id={scid} 不在稿件 "
                                        f"{sdid} 的断言里 ⇒ 空头支票"))
            elif sdid and str(doc_by_id[sdid].get("status") or "") != "accepted":
                rep.issues.append(Issue(
                    "error", "dependencies", did, "internal_dep_not_accepted",
                    f"内部来源稿件 {sdid} 的 status={doc_by_id[sdid].get('status')!r}（不是 accepted）"
                    "⇒ 依赖了一条**没审过**的内部断言。内部引用成立的前提是那一版被审过",
                ))
            else:
                dep_ok += 1
        elif st == "external_unavailable":
            #  分级（FC-13）：这是"我们已经知道并记录了这个前提拿不到" ——
            # 属于已知边界，不是谎报 ⇒ warning。
            # 报成 error 会把红灯训练成噪音，于是真正的 error 也会被忽略。
            rep.issues.append(Issue(
                "warning", "dependencies", did, "dangling_dep_external",
                f"{used_by} 依赖的「{str(d.get('label') or '')[:80]}」在本项目可得范围之外："
                f"{str(d.get('status_reason') or '')[:160]}。"
                "**引用该结论时必须一并声明这一前提**",
            ))
        elif st == "dangling":
            rep.issues.append(Issue("error", "dependencies", did, "dangling_dep",
                                    f"{used_by} 的依赖「{str(d.get('label') or '')[:80]}」悬空且未闭合。"
                                    "要么补上来源（closed），要么说明为什么拿不到（external_unavailable）"))
        elif st == "refuted":
            # 被证否的前提撑不起任何东西。
            # 报 error 而不是 warning：它不是"已知边界"，而是"压在它上面的结论现在
            # 都不能算数了"，必须有人去撤（或改成 disputed 并送裁决）。
            rep.issues.append(Issue(
                "error", "dependencies", did, "refuted_dependency_in_use",
                f"{used_by} 依赖的「{str(d.get('label') or '')[:80]}」已被证否："
                f"{str(d.get('status_reason') or '')[:160]}。"
                "压在它上面的结论必须一起降档或撤回（§9：如果错的是文献，"
                "那么以它为据的结论就不能再算数）",
            ))
        elif st == "disputed":
            # 与 `external_unavailable` 同级（warning）：这是"我们已经记录了
            # 这里有争议、尚未裁决"，属于已知边界而不是谎报。§16 P3 的收工门会
            # 把未裁决的 disputed 当成拦路条件 —— 那是交付的口径，比 verify 更严；
            # 两处不同是刻意的：verify 说"账记得对"，收工门说"这样还不能交"。
            rep.issues.append(Issue(
                "warning", "dependencies", did, "disputed_dependency_in_use",
                f"{used_by} 依赖的「{str(d.get('label') or '')[:80]}」有争议、尚未裁决："
                f"{str(d.get('status_reason') or '')[:160]}。"
                "在裁决之前，引用它的结论必须带上这个保留（§8/§9 的矛盾闭环）",
            ))
        if st in ("refuted", "disputed"):
            dep_refuted_disputed += 1
    rep.checked["dependencies_closed"] = dep_ok
    rep.checked["dependencies_refuted_or_disputed"] = dep_refuted_disputed

    _check_dependency_use_points(rep, store, dependencies, documents,
                                   experiments)

    return dependencies, doc_by_id, documents, eval_by_id, exp_by_id, experiments, findings




#: `evidence_kind="proof"` 的两条合法通道（设计口径，不是为某一次真机新增的规则）：
#:
#: 1. 穷举论证 —— `method="exhaustive_search"`：凭据是那份穷举程序的运行结果，
#:    不是证明检查器的绑定诊断；
#: 2. 形式化通过 —— `method="formal"`：凭据是检查器原话里绑在被检查声明名上的诊断。
#:
#: 两条都表示"绝对正确"；两条都不满足的 proof 档才是"自我宣称"。判据本体见
#: :func:`_exhaustive_proof_missing` 与 `_check_6` 里的 `selfreported` 分支。
PROOF_CHANNELS: tuple[str, ...] = ("exhaustive_search", "formal")

#: 穷举通道的证据格清单（缺任一格 ⇒ 这条 proof 仍是无据的自报）。
#:
#: 五格都是写侧 `agent_e.run_experiment` 的穷举支实际写下的格，不是为这条判据
#: 新加的格：`code_path` / `exit_code` / `result` / `artifact_paths` 在实验行上，
#: 穷举结论读数在 `observations` 里（`exhaustion_report` 或 `conclusion_source`）。
EXHAUSTIVE_PROOF_CELLS: tuple[str, ...] = (
    "code_path", "exit_code", "result", "artifact_paths", "conclusion",
)


def _exhaustive_proof_missing(experiment: Mapping[str, Any] | None) -> list[str]:
    """穷举通道缺哪几格（空清单 = 齐）。五格清单见 :data:`EXHAUSTIVE_PROOF_CELLS`。

    逐格要求（从严，不许读成"proof 档什么都行"）：

    1. `code_path` 非空 —— 穷举证明的签名就是那份程序（证明栏写程序地址）；
    2. `exit_code == 0` —— 程序真的正常跑完；崩溃/超时不得当证明；
    3. `result == "supports"` —— 正面结论；`inconclusive` 不是结论；
    4. `artifact_paths` 里至少一份运行日志 —— 原始输出要能复读；
    5. `observations` 里有穷举结论读数（`exhaustion_report` 或 `conclusion_source` 之一）——
       覆盖说明 / 结论出处那一格（写侧 `agent_e.run_experiment` 的穷举支写它）。

    为什么这五格而不是"检查器绑定诊断"：穷举档的凭据是程序跑出来的读数，检查器从没
    检查过这条命题 ⇒ 拿 `verifier_output` 判它，等于要求一条根本不存在的证据。
    """
    row = experiment if isinstance(experiment, Mapping) else {}
    missing: list[str] = []
    if not str(row.get("code_path") or "").strip():
        missing.append("`code_path`（穷举程序的相对路径）")
    exit_code = row.get("exit_code")
    if isinstance(exit_code, bool) or not isinstance(exit_code, int) or exit_code != 0:
        missing.append(f"`exit_code=0`（读到 {exit_code!r}：崩溃/超时不得当证明）")
    result = str(row.get("result") or "").strip()
    if result != "supports":
        missing.append(f"`result='supports'`（读到 {result!r}：没有结论的结果不是证明）")
    artifacts = row.get("artifact_paths")
    logs = ([str(a).strip() for a in artifacts if str(a).strip()]
            if isinstance(artifacts, (list, tuple)) else [])
    if not logs:
        missing.append("`artifact_paths` 里至少一份运行日志（原始输出要能复读）")
    obs = row.get("observations")
    obs = obs if isinstance(obs, Mapping) else {}
    has_conclusion = bool(obs.get("exhaustion_report")) or bool(obs.get("conclusion_source"))
    if not has_conclusion:
        missing.append("`observations` 里的穷举结论读数"
                       "（`exhaustion_report` 或 `conclusion_source` 之一）")
    return missing


def _check_6(rep, dependencies, documents, exp_by_id, experiments):
    """`verify_all` 的第 6 段（行 582–716）。

    由 `temp/_t5_split.py` 逐字搬移而来；本函数里唯一被改过的判据是
    `selfreported_proof`（proof 档按通道分叉，见模块级 `PROOF_CHANNELS` 的说明）——
    其余判据一条没动。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    # ---- 依赖的缺陷继承（来自对本地先例 Danus 的观摩）
    #
    # Danus 的收束点是"让前提不干净沿着依赖链传播下去"。我们已经有
    # `dependencies` 表了，缺的只是让它在前提变脏时说话。三条检查：
    #
    # 1. `proof` 级断言引用的实验本身不是 `proof` 级 ⇒ error。
    #    这是"证据等级被偷偷升级"的机械形态：断言的等级不能强于它的依据。
    # 2. `status="closed"` 的依赖指向一条 `inconclusive` 的实验 ⇒ error。
    #    "closed" 的意思是"这条依赖有支撑"；一条没跑出结论的实验不是支撑。
    # 3. `proof` 级断言挂在一条未闭合（`dangling`/`external_unavailable`）的依赖上 ⇒ error。
    #    这是最要紧的一条：整套框架允许"引用一个拿不到的外部定理"，但必须限制它的后果 ——
    #    拿不到的前提撑不起 `proof` 级的主张。（若挂的是 `cross_check` 级断言，维持原来的 warning。）
    weaker: list[tuple[str, str, str, str]] = []  # (docid, cid, expid, exp_kind)
    for doc in documents:
        docid = str(doc.get("doc_id") or "")
        for c in doc.get("claims") or []:
            if c.get("evidence_kind") != "proof":
                continue
            cid = str(c.get("claim_id") or "")
            for x in c.get("citations") or []:
                # 引用解析的唯一实现在 `textutil.citation_ref_parts`（`P-5`：
                # 这里不内联第二份 `partition(":")` + `split("#")`）。
                kind, ref = T.citation_ref_parts(x)
                if kind != "exp":
                    continue
                e = exp_by_id.get(ref)
                if e is not None and str(e.get("evidence_kind")) != "proof":
                    weaker.append((docid, cid, ref, str(e.get("evidence_kind"))))
    for docid, cid, expid, exp_kind in weaker:
        rep.issues.append(Issue(
            "error", "documents", docid, "proof_claim_rests_on_weaker_evidence",
            f"断言 {cid} 声称 evidence_kind='proof'，但它引用的实验 {expid} 只有 "
            f"evidence_kind={exp_kind!r} ⇒ **断言不能强于它的依据**（FC-22）",
        ))

    # ---- proof 只锚在自报字段上是漏洞：手写一行就能进库。
    # 口径：在 verify 里事后加严，且按通道分叉 —— proof 档有两条合法通道（见
    # `PROOF_CHANNELS`）：① 穷举论证（`method="exhaustive_search"`，凭据是那份程序的运行
    # 结果，五格清单见 `_exhaustive_proof_missing`）；② 形式化通过（`method="formal"`，
    # 凭据是检查器原话里绑在被检查声明名上的结构化诊断）。两条都表示"绝对正确"；
    # 两条都不满足的 proof 档才是自报，报 error。
    #
    # 形式化那一支的判据（`R2-AN-2`）：绑的是检查器实际检查的那个声明名，写在 `notes` 里
    # —— 写入 `agent_e._declared_name_note`、读法 `formalgw.concluded_names`（只一处实现），
    # 读不到才退回 `verifier_subject_key`。证据上界（`R2b-AN-2-A`）：`notes` 是
    # 可写自由文本、不校验它等于本行 `claim_key` ⇒ 只到"依据可以被读出来"，不是"依据就是
    # 本行命题的"。
    #
    # 穷举那一支不读 `verifier_output`：穷举档的检查器从没检查过这条命题，要求检查器
    # 绑定诊断等于要求一条不存在的证据（写侧 `agent_e.run_experiment` 的穷举支根本不写
    # 那一格）。它读的是程序运行结果那五格 —— 缺任一格仍报，不放成"proof 档什么都行"。
    selfreported: list[tuple[str, str, str]] = []   # (experiment_id, method, 为什么不算)
    for e in experiments:
        if str(e.get("evidence_kind")) != "proof":
            continue
        eid = str(e.get("experiment_id") or "")
        method = str(e.get("method") or "")
        if method not in PROOF_CHANNELS:
            selfreported.append((eid, method, (
                f"method={method!r} 既不是穷举论证（'exhaustive_search'）"
                "也不是形式化通过（'formal'）—— 两条合法通道都不成立")))
            continue
        if method == "exhaustive_search":
            missing = _exhaustive_proof_missing(e)
            if missing:
                selfreported.append((eid, method, (
                    "穷举通道的证据格不齐（缺 " + "；".join(missing) + "）—— "
                    "穷举档的凭据就是那份程序的运行结果，缺一格就不能叫证明")))
            continue
        key = str(e.get("verifier_subject_key") or "").strip()
        out_text = str(e.get("verifier_output") or "")
        # 被检查的声明名：优先 `notes` 里那一段（写入期的事实），
        # 读不到（历史行 / 手工行）才退回本行自己声称的 `verifier_subject_key`。
        nm = declared_name_of_notes(e.get("notes")) or key
        if not key or nm not in concluded_names(out_text):
            selfreported.append((eid, method, (
                f"`verifier_output` 里没有**绑在**被检查声明名 {nm!r} 上的检查器诊断"
                f"（本行 `verifier_subject_key={key!r}`；"
                f"要的是 `'<声明名>' does not depend on any axioms` 或 "
                f"`'<声明名>' depends on axioms: [...]`；输出开头：{out_text[:80]!r}）"
                "—— 形式化通道的凭据就是检查器原话")))
    for eid, method, why in selfreported:
        rep.issues.append(Issue(
            "error", "experiments", eid, "selfreported_proof",
            f"实验 {eid}（method={method!r}）声称 evidence_kind='proof'，但{why}。"
            "⇒ **这条 proof 是自报的**：没有任何一条合法通道对这条命题给出过结论。"
            "proof 档只有两条合法通道：① 穷举论证（`method='exhaustive_search'`：程序路径 + "
            "`exit_code=0` + 正面结论 + 运行日志 + 穷举结论读数）；② 形式化通过"
            "（`method='formal'`：检查器原话 + 绑在被检查声明名上的诊断）。"
            "处置：补上该通道的证据格；若本来就只是断言，就把 `evidence_kind` 改成它真实的"
            "等级（`E-2`/`R2-AN-2`，FC-22：断言不能强于它的依据）。",
        ))

    no_exp_ref: list[tuple[str, str]] = []
    for doc in documents:
        docid = str(doc.get("doc_id") or "")
        for c in doc.get("claims") or []:
            if c.get("evidence_kind") != "proof":
                continue
            kinds = {T.citation_ref_parts(x)[0] for x in (c.get("citations") or [])}
            if "exp" not in kinds:
                no_exp_ref.append((docid, str(c.get("claim_id") or "")))
    for docid, cid in no_exp_ref:
        rep.issues.append(Issue(
            "error", "documents", docid, "proof_claim_without_formal_experiment",
            f"断言 {cid} 声称 evidence_kind='proof'，却**一条 `exp:` 引用都没有** ⇒ "
            "没有任何形式化实验参与过这条断言（`E-2`，与 `doc_tools.check_proofs` 的写入期"
            "判据同口径，差别只是这一条事后也对**历史行**生效）。",
        ))

    for d in dependencies:
        if str(d.get("status")) != "closed":
            continue
        did = d.get("dep_id")
        xeid = d.get("source_experiment_id")
        if xeid and str(exp_by_id.get(str(xeid), {}).get("result")) == "inconclusive":
            rep.issues.append(Issue(
                "error", "dependencies", did, "closed_dep_on_inconclusive_experiment",
                f"标为 closed 的依赖指向实验 {xeid}，而该实验的结果是 inconclusive ⇒ "
                "没有结论的实验不能作为已闭合的支撑",
            ))




#: 两条"断言与所引证据"义务的判据码（受控 kind 名；测试从这里读，不另抄字面量）。
#: 本体在 `verifications.opposite_direction_evidence` / `one_evidence_used_twice`
#: —— `_check_7` 只负责把判定翻译成 `Issue`（写入期 `doc_tools.check_proofs`
#: 读的是同一个本体，见 `verifications` 那一节的说明）。
OPPOSITE_DIRECTION_EVIDENCE_CODE = "opposite_direction_evidence"
ONE_EVIDENCE_USED_TWICE_CODE = "one_evidence_used_twice"


def _check_7(rep, dependencies, doc_by_id, documents, eval_by_id, exp_by_id, lit_by_id, rel_by_id, relations,
             stmt_by_id):
    """`verify_all` 的第 7 段（行 718–864）。

    由 `temp/_t5_split.py` 逐字搬移而来：判据一条没改，只是换了个位置。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    #: 哪些依赖状态会让压在它上面的 `proof` 级断言变成违规，以及各自的理由码。
    #:
    #: 为什么要分开三个理由码（而不是一个 `proof_claim_on_bad_dependency`）：
    #: 本仓的代码就是处置把手 —— `dangling`/`external_unavailable` 要做的是
    #: "去把来源补齐"，`refuted` 要做的是"把结论撤下来或降档"，`disputed` 要做的是
    #: "送裁决"。三件事的接手人都不一样（前者 G、中者 D+G、后者人）。合并成一个码，
    #: 台账上就只剩一句"有个问题"，而"谁去做、做什么"必须靠读 message 才猜得出来。
    unusable_dep_reasons: dict[str, tuple[str, str]] = {
        "dangling": ("proof_claim_with_unclosed_dependency", "未闭合"),
        "external_unavailable": ("proof_claim_with_unclosed_dependency", "在本项目可得范围之外"),
        "refuted": ("proof_claim_on_refuted_dependency", "已被证否"),
        "disputed": ("proof_claim_on_disputed_dependency", "有争议、尚未裁决"),
    }
    for d in dependencies:
        st = str(d.get("status"))
        if st not in unusable_dep_reasons:
            continue
        code, why = unusable_dep_reasons[st]
        used_by = str(d.get("used_by") or "")
        kind, _, ref = used_by.partition(":")
        if kind != "doc":
            continue
        docid, _, cid = ref.partition("#")
        doc = doc_by_id.get(docid)
        if doc is None or not cid:
            continue
        claim = next((c for c in doc.get("claims") or [] if str(c.get("claim_id")) == cid), None)
        if claim is None:
            continue
        if claim.get("evidence_kind") == "proof":
            rep.issues.append(Issue(
                "error", "dependencies", d.get("dep_id"), code,
                f"断言 {docid}#{cid} 声称 evidence_kind='proof'，却挂在一条{why}的依赖上"
                f"（「{str(d.get('label') or '')[:60]}」，status={st}）⇒ "
                "**拿不到 / 不算数的前提撑不起 proof 级的主张**。要么把该断言的等级降为 "
                "cross_check，要么补上可得的来源，要么先裁决这条依赖。",
            ))

    # ---- 稿件断言的可追溯性（FC-02）
    #
    #  这里除了"引用存不存在"，还要查被引用的东西现在还算不算数。
    #
    # 这一条来自对本地先例 Danus 的观摩：它有明确的撤回（retraction）语义，
    # 并强调"撤回会级联"、"没有 revoke 动作时要把撤回面向上暴露"。
    # 仅有 `duplicate_of` / `status="rejected"` 这类行级状态，
    # 却没有一条检查去问"引用了它的那些结论还站得住吗" ——
    # 于是"关系被判重否决"与"稿件还在拿它当依据"可以长期共存而没有任何报错。
    # 这就是撤回不级联的形态：知识被撤回了，依赖它的结论却静默地留在那里。
    rejected_by_id: dict[str, dict] = {}
    suspect_ids: set[str] = set()
    for r in relations:
        rid = str(r.get("relation_id") or "")
        if not rid:
            continue
        st = str(r.get("status") or "active")
        if st == "rejected" or r.get("duplicate_of"):
            rejected_by_id[rid] = r
        elif st == "suspect":
            suspect_ids.add(rid)

    for doc in documents:
        docid = doc.get("doc_id")
        # ---- 行内自洽：`content_sha256` 是"审的是这一版"的锚。
        # 它由写侧（G）算一次，这里重算比对 —— 存的哈希是一句声称，重算才是判据。
        stored_hash = str(doc.get("content_sha256") or "")
        if stored_hash:
            want_hash = SIG.content_sha256_of(doc)
            if stored_hash.lower() != want_hash:
                rep.issues.append(Issue(
                    "error", "documents", docid, "content_hash_mismatch",
                    f"content_sha256 与重算不符（存 {stored_hash[:16]}… / 算 {want_hash[:16]}…）"
                    "⇒「审批/引用钉的是这一版」这句话不成立。内容改过就必须重算（G 的 revise 会做）",
                ))
        for c in doc.get("claims") or []:
            cid = str(c.get("claim_id") or "")
            cites = c.get("citations") or []
            if not cites:
                rep.issues.append(Issue("error", "documents", docid, "unsupported_claim",
                                        f"断言 {cid} 没有 citations（无引用的断言不允许进入稿件）"))
                continue
            for x in cites:
                # 唯一实现在 `textutil.citation_ref_parts`（`P-5`）。与
                # `doc_tools.citation_ref_parts` 是同一个函数：两边不可能再给出
                # 不同答案（否则"G 认为合法"与"verify 认为悬空"会静默分家）。
                kind, ref = T.citation_ref_parts(x)
                if kind == "rel" and ref not in rel_by_id:
                    rep.issues.append(Issue("error", "documents", docid, "dangling_citation",
                                            f"断言 {cid} 引用了不存在的关系 {ref}"))
                elif kind == "lit" and ref not in lit_by_id:
                    rep.issues.append(Issue("error", "documents", docid, "dangling_citation",
                                            f"断言 {cid} 引用了不存在的文献 {ref}"))
                elif kind == "exp" and ref not in exp_by_id:
                    rep.issues.append(Issue("error", "documents", docid, "dangling_citation",
                                            f"断言 {cid} 引用了不存在的实验 {ref}"))
                elif kind == "eval" and ref not in eval_by_id:
                    rep.issues.append(Issue("error", "documents", docid, "dangling_citation",
                                            f"断言 {cid} 引用了不存在的评测结果 {ref}"))
                elif kind == "stmt" and ref not in stmt_by_id:
                    # `stmt:` 与
                    # 其余几档同权 —— 加进词表就必须同时有一条真检查它的分支，
                    # 否则它变成"既不 warn 也没人查"的一类，那正是方案 B 被否掉的
                    # 理由（逐字："不校验就等于不设防"）。
                    rep.issues.append(Issue("error", "documents", docid, "dangling_citation",
                                            f"断言 {cid} 引用了不存在的命题 {ref}"))
                elif kind == "doc":
                    # 内部引用：`doc:<稿件>#<断言>@<哈希前 16 位>`。三段判据（稿件在 / 那条断言在 /
                    # 钉的哈希就是目标稿件当前这一版）的唯一实现是 `signatures.doc_ref_verdict` —— 题 5/5a 把写入期
                    # （`doc_tools._doc_citation_problem`）与这里共用一份：两份各对同一个字符串判一次，
                    # 漂了没有任何地方会报。本支现在只做「判定码 → 审计期文案」的翻译，外加一条审计期独有的档：目标
                    # 稿件必须 accepted（它不在三段里，写入期不查 —— 那是写入期与审计期刻意的口径差）。
                    # 【FC-27 禁改区 · 待人审】本档：正式论文（`kind="paper"`）
                    # 直接引我方手稿 ⇒ `paper_cites_manuscript`（口径与写入期同源 `doc_tools.check_citations(citing_kind=)`；
                    # 正式论文中手稿内容不可直接引用，必须重建。这一档管历史行与手工写入；`--approve` 未跑。
                    citing = doc_by_id.get(docid) or {}
                    if str(citing.get("kind") or "") == "paper":
                        rep.issues.append(Issue(
                            "error", "documents", docid, "paper_cites_manuscript",
                            f"断言 {cid} 在正式论文（documents {docid}，kind=paper）里直接引了"
                            f"我方手稿 {x!r}：**手稿里的成果若要用，只可在论文正文里重建**"
                            "（业主 2026-10-09）—— 重建后以 `stmt:` / `exp:` / `rel:` 引它"
                            "变成的台账行；要引真实论文写 `lit:`",
                        ))
                        continue
                    verdict = SIG.doc_ref_verdict(str(x), doc_by_id.get)
                    if verdict.code == SIG.DOC_REF_BAD_SHAPE:
                        rep.issues.append(Issue(
                            "error", "documents", docid, "dangling_doc_citation",
                            f"断言 {cid} 的内部引用 {x!r} 形状不对：应为 "
                            "doc:<稿件>#<断言>@<内容哈希前 16 位>（引某条断言），或 "
                            "doc:<稿件>（引我方那份手稿的整体成果，可写 "
                            "doc:<稿件>@<内容哈希前 16 位> 钉版本）",
                        ))
                    elif verdict.code in (SIG.DOC_REF_NO_DOC, SIG.DOC_REF_NO_CLAIM):
                        rep.issues.append(Issue(
                            "error", "documents", docid, "dangling_doc_citation",
                            f"断言 {cid} 引用了不存在内部断言 "
                            f"{verdict.doc_id}#{verdict.claim_id}",
                        ))
                    else:
                        # 走到这一支 ⇒ 前两段都过了 ⇒ 目标稿件那一行一定在
                        # （`verdict.doc` 一并带回来了）；`or {}` 只是让"万一不在"
                        # 落进下面那条 fail-closed 的判定，而不是静默放过。
                        tdoc = verdict.doc or {}
                        # 审计期独有的一条内容政策（两侧保持不对称）。
                        # 写入期刻意不查这一条 —— 写稿阶段本来就要能引一份还在审的稿子
                        # （否则"边写边审"的正常流程会被挡住）；审计期才判"引文图能不能把
                        # 没审过的稿子当来源"。
                        # 两侧共用的是前三段（`signatures.doc_ref_verdict`），这一档是调用方档、
                        # 不在那三段里 —— 见那个函数的 docstring。谁要"顺手统一"，先看这一句。
                        if str(tdoc.get("status") or "") != "accepted":
                            rep.issues.append(Issue(
                                "error", "documents", docid, "internal_citation_not_accepted",
                                f"断言 {cid} 引用的内部断言 {verdict.doc_id}#{verdict.claim_id} 所在稿件"
                                f"status={tdoc.get('status')!r}（不是 accepted）⇒ "
                                "引文图不能把没审过的稿子当来源（`draft/29` §8.5 第 1 条）",
                            ))
                        elif verdict.code == SIG.DOC_REF_STALE:
                            # 比的是重算出来的当前内容哈希（判定里一并带回来的
                            # `verdict.current_hash`），不是行里存的那个字段：内容改了而
                            # 存字段没刷时，旧引用照样必须失效（存字段的问题另有
                            # `content_hash_mismatch` 单独报）。改一字节即失效，说的就是这条。
                            rep.issues.append(Issue(
                                "error", "documents", docid, "internal_citation_stale",
                                f"断言 {cid} 引用 {verdict.doc_id}#{verdict.claim_id} 时钉的是 "
                                f"{verdict.pinned_hash or '(没钉哈希)'}，而该稿件当前内容是 "
                                f"{verdict.current_hash}"
                                " ⇒ 改稿之后旧引用失效（不许静默沿用）",
                            ))
                elif kind not in CITATION_KINDS:
                    # `D10`：消息里的词表从上面那个判据元组派生，不许再写一遍字面量 ——
                    # 两处各写一份时实测漏了 `eval:`（而它上一行刚被单独检查过）。
                    rep.issues.append(Issue("warning", "documents", docid, "unknown_citation_kind",
                                            f"断言 {cid} 的引用 {x!r} 前缀无法识别"
                                            f"（应为 {'/'.join(k + ':' for k in CITATION_KINDS)}）"))
                # ---- policy[7]：引用一条与断言方向相反的证据行（error）
                #
                # 这是"比没有引用更坏"的那一形态：读者会以为它被核过，而它自己的
                # `result` 正是否证。判据本体只有一份
                # （`verifications.opposite_direction_evidence`）：写入期
                # `doc_tools.check_proofs` 读同一个函数，两处不可能分家。
                # 悬空引用（`ref not in exp_by_id`）由上面的 `dangling_citation` 报，
                # 这里传空行 ⇒ 判据不适用，不重复报。
                if kind == "exp":
                    hit = VR.opposite_direction_evidence(c, exp_by_id.get(ref) or {})
                    if hit is not None:
                        rep.issues.append(Issue(
                            "error", "documents", docid,
                            OPPOSITE_DIRECTION_EVIDENCE_CODE,
                            f"断言 {cid}：{hit['why']}",
                        ))
                # ---- 撤回级联：引用了已被否决的关系 ⇒ 结论失去依据
                if kind == "rel" and ref in rejected_by_id:
                    row = rejected_by_id[ref]
                    why = (f"判重（duplicate_of={row.get('duplicate_of')}）"
                           if row.get("duplicate_of") else "status='rejected'")
                    rep.issues.append(Issue(
                        "error", "documents", docid, "citation_to_retracted_relation",
                        f"断言 {cid} 引用了已被否决的关系 {ref}（{why}）⇒ "
                        "该结论的依据已被撤回。**撤回必须级联**：请改引幸存关系，或删掉这条断言。"
                        "（Danus 的做法是把撤回面向上暴露；我们在这里把它变成一条 error）",
                    ))
                elif kind == "rel" and ref in suspect_ids:
                    rep.issues.append(Issue(
                        "warning", "documents", docid, "citation_to_suspect_relation",
                        f"断言 {cid} 引用的关系 {ref} 处于 status='suspect'（依据可疑，未判定）⇒ "
                        "该结论目前只有**未经确认**的依据",
                    ))
            if c.get("evidence_kind") in ("cross_check", "proof_review") \
                    and not str(c.get("disclaimer") or "").strip():
                # 两档共一个 code（`overclaim`），但话要说清是哪一档：
                # `cross_check` = 数值交叉验证；`proof_review` = 逐行审阅过的证明
                # （没 Lean 也要能写论文，那一档的凭据是 V 的审阅）。
                rep.issues.append(Issue(
                    "error", "documents", docid, "overclaim",
                    f"断言 {cid} 是 {c.get('evidence_kind')} 却没有 disclaimer（FC-22）"))

    # ---- policy[9]：同一份证据不能当第二份用
    #
    # warning 而不是 error：同一份证据被两条断言引用可以是正当的 —— 定理与它的
    # 推论、综述复述同一条读数、两条不同表述压在同一次计算上。台账分不出"两条独立
    # 支撑"与"一份支撑被数了两遍"，所以它必须是看得见的读数而不是硬拦；硬拦会红掉
    # 合规稿件（"判据过窄 ⇒ 红掉合规输入"），完全不说又正是 D39 的形态。
    # 判据本体见 `verifications.one_evidence_used_twice`（同一身份定义也供 E 那条
    # `[同一份证据]` note 使用）。
    for hit in VR.one_evidence_used_twice(documents, exp_by_id.values()):
        rep.issues.append(Issue(
            "warning", "documents", hit["doc_id"], ONE_EVIDENCE_USED_TWICE_CODE, hit["why"]))

    return rejected_by_id




def _check_8(rep, doc_by_id, findings, questions, rejected_by_id, store):
    """`verify_all` 的第 8 段（行 866–986）。

    由 `temp/_t5_split.py` 逐字搬移而来：判据一条没改，只是换了个位置。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    # ---- 研究问题的依据是否也已被撤回（同一类级联，作用在 D 的台账上）
    for q in questions:
        qid = q.get("question_id")
        stale = sorted(str(r) for r in (q.get("related_relation_ids") or []) if str(r) in rejected_by_id)
        if stale:
            rep.issues.append(Issue(
                "warning", "research_questions", qid, "question_based_on_retracted_relation",
                f"该问题的 related_relation_ids 含已被否决的关系 {stale} ⇒ "
                "研究可能建立在已撤回的依据上（需人工确认是否降级/关闭该问题）",
            ))

    # ---- 审校发现（H）
    for f in findings:
        fid = f.get("finding_id")
        doc_row = doc_by_id.get(str(f.get("doc_id")))
        if doc_row is None:
            rep.issues.append(Issue("error", "review_findings", fid, "dangling_doc_ref",
                                    f"finding 指向不存在的稿件 {f.get('doc_id')}"))
        if not str(f.get("evidence") or "").strip():
            rep.issues.append(Issue("error", "review_findings", fid, "finding_without_evidence",
                                    "审校发现没有 evidence —— 审校者的判断也需要证据"))
        if doc_row is not None and str(doc_row.get("status") or "") == "accepted" \
                and str(f.get("level")) == "error" \
                and str(f.get("status")) not in ("fixed", "wontfix", "disputed", "superseded"):
            # `superseded` 也是"已处置"的一档 —— 它被更晚的同处判词
            # 覆盖了，原文与轮次都还在；把它读成"仍未关闭"会让覆盖之后 open 数降下来
            # 而这条审计继续报红（那正是本题要修的反面）。
            rep.issues.append(Issue("error", "review_findings", fid, "accepted_with_open_error",
                                    "稿件已被 accepted，但它还有未处置的 error 级发现"))

    # ---- 主控编队 / 花销 / 评测口径（`tasks` / `usage_ledger` / `eval_results`）
    #
    # 口径：这里是台账全量读，不是委托计数 ——
    # 本段自己判三条（父任务悬空 / 深度不连续 / 缺 input_key），另两条
    # （离线仍 running / artifacts）转发给唯一实现（下面那个 forward 循环），
    # 与 usage 对账（`dangling_usage_task` / `usage_task_total_mismatch`）问的都是
    # "台账自己一致吗"。所以顶趟行（`role=<本体>`、`action="run"`、`called_by="user"`、
    # `depth=1`、`parent_task_id=None`、`input_key="top:…"`）在这里是一行合法记录：
    # 它不触发上面任何一条（父为 None、深度无父、input_key 非空、status=done），
    # 也不进任何 `checked[...]` 计数（本函数没有任何"tasks 行数"读数）。
    # ⇒ 不排除、不改口径；数"派了几跳"的地方在 `reviewaccept._c_hops`
    # （那里已按 `called_by != "user"` 排除顶趟行，并留 `excluded_top_run_rows` 读数）。
    tasks = store.rows("tasks")
    usage = store.rows("usage_ledger")
    # ---- 幂等键的唯一性（"同一笔账被记了两次"的唯一自动防线）
    #
    # 为什么必须新增而不是复用 duplicate_id：重复记账的两行 usage_id 不同，
    # 所以按主键数重复永远不响；而 tasks.tokens 与账本汇总是一起虚高的，
    # 所以 usage_task_total_mismatch 也不响 —— 它们仍然"相等"，只是相等的是错的数。
    seen_idem: dict[str, str] = {}
    for u in usage:
        k = str(u.get("idem_key") or "").strip()
        if not k:
            continue
        if k in seen_idem:
            rep.issues.append(Issue(
                "error", "usage_ledger", u.get("usage_id"), "duplicate_idem_key",
                f"幂等键 {k} 出现两次（{seen_idem[k]} 与 {u.get('usage_id')}）⇒ "
                "同一笔账被记了两次，花销与预算翻倍",
            ))
        else:
            seen_idem[k] = str(u.get("usage_id"))
    evals = store.rows("eval_results")

    task_by_id = {str(r.get("task_id")): r for r in tasks}
    for r in tasks:
        tid = r.get("task_id")
        pid = r.get("parent_task_id")
        # 父任务必须存在 —— 否则"深度"这条链断了，而深度是判循环与判越权的依据
        if pid is not None and str(pid) not in task_by_id:
            rep.issues.append(Issue("error", "tasks", tid, "dangling_parent_task",
                                    f"parent_task_id={pid} 不在 tasks 表里 ⇒ 召唤链断了"
                                    "（深度/循环判据都依赖这条链）"))
        elif pid is not None:
            p = task_by_id[str(pid)]
            if int(r.get("depth") or 0) != int(p.get("depth") or 0) + 1:
                rep.issues.append(Issue("error", "tasks", tid, "task_depth_discontinuous",
                                        f"depth={r.get('depth')} 但父任务 {pid} 的 depth="
                                        f"{p.get('depth')} ⇒ 子任务深度必须恰为父+1（FC-18 ③）"))
        # 判重键为空 ⇒ 循环检测对它无效
        if not str(r.get("input_key") or "").strip():
            rep.issues.append(Issue("warning", "tasks", tid, "task_without_input_key",
                                    "input_key 为空 ⇒ 这条召唤**无法参与循环检测**"
                                    "（同一 (role, action, input_key) 出现在祖先链上才算循环）"))
        # ---- 两条判据转发给唯一实现，不在这里写第二份
        #
        # `capabilities.audit_task_ledger` 是台账审计的唯一实现（它的 docstring 逐字这么
        # 写；`Conductor.task_issues()` 也读那一份）。本段只挑出归它管、且 `verify_all`
        # 必须报的码：仍然欠着活的 `task_still_running` 与两种 artifacts 形态。
        #
        # 为什么必须转发而不是各写一份 —— 两份必然漂移，漂移的形态是"其中一处永远
        # 说没问题"。实测过两次：
        #   · R-47 的产出摘要（文件路径）先在 `verify.py` 这份副本里被认下，
        #     `audit_task_ledger` 那份仍在报 ⇒ `verify_all` 干净、`verify_tasks()` 报 61 条；
        #   · `task_still_running` 这份副本只数 `status == "running"`，而板项行的
        #     `status` 是**类型标记**（`conductor._item_row` 建行写死 `pending`，收口只改
        #     `item_state`）⇒ 整个板项类静默地不在审计里：真机 `projects/sylow-1` 的
        #     1 条真待办，`verify_all` 报 0 条（按 status 数会读成 58 条假积压）。
        # "还欠着活吗"只有一处判据：`boardrows.row_is_open`（板项按 `item_state`、
        # 代理行按 `status`）。逐行转发（`[r]`）是安全的：这两个码都是行级判据。
        from . import capabilities as _C

        for issue in _C.audit_task_ledger([r], store=store):
            if issue.code in ("task_still_running", "unknown_artifact_kind",
                              "dangling_task_artifact"):
                rep.issues.append(Issue(issue.level, "tasks", tid, issue.code, issue.message))

    usage_by_task: dict[str, int] = {}
    for u in usage:
        uid = u.get("usage_id")
        tk = u.get("task_id")
        if tk is not None and str(tk) not in task_by_id:
            rep.issues.append(Issue("error", "usage_ledger", uid, "dangling_usage_task",
                                    f"task_id={tk} 不在 tasks 表里 ⇒ 这笔花销挂不到任何一次召唤上"))
        if tk is not None:
            usage_by_task[str(tk)] = usage_by_task.get(str(tk), 0) + int(u.get("tokens_total") or 0)
    for tk, total in sorted(usage_by_task.items()):
        declared = int((task_by_id.get(tk) or {}).get("tokens") or 0)
        if declared != total:
            rep.issues.append(Issue(
                "warning", "tasks", tk, "usage_task_total_mismatch",
                f"tasks.tokens={declared} 与 usage_ledger 汇总的 {total} 不一致 ⇒ "
                "两处对同一次召唤的花销给出了不同的数字（预算判断会按哪一份？）",
            ))
    rep.checked["usage_tokens_total"] = sum(int(u.get("tokens_total") or 0) for u in usage)

    # 同一口径下的同一个数字不该有两个值
    eval_key: dict[tuple, list[dict]] = {}
    for e in evals:
        k = (str(e.get("claim_key")), str(e.get("benchmark")), str(e.get("benchmark_version")),
             str(e.get("split")), _safe_int(e.get("k") or 0))
        eval_key.setdefault(k, []).append(e)
    for k, rows in sorted(eval_key.items()):
        vals = {float(r.get("value") or 0.0) for r in rows}
        if len(vals) > 1:
            rep.issues.append(Issue(
                "error", "eval_results", rows[0].get("eval_id"), "eval_duplicate_conflicting",
                f"同一口径 {k} 下出现了互相冲突的值 {sorted(vals)} ⇒ "
                "口径相同却给出不同的数字，至少有一条是错的（FC-24：口径就是数字的一部分）",
            ))




def _check_9(rep, documents, questions, req_ids, store):
    """`verify_all` 的第 9 段（行 988–1073）。

    由 `temp/_t5_split.py` 逐字搬移而来：判据一条没改，只是换了个位置。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    # ---- FC-24 的渲染层 gate：报告里的数字必须能追到一条带完整口径的评测结果
    # 为什么这条检查必须有：FC-24 的判据②是"缺任一字段的数字不得进入对外报告"，而
    # `EvalResult.validate` 只能在登记时保证字段齐全 —— 它管不到"正文里写了一个数字却没引用任何评测
    # 记录"这种情况，而后者才真正会流出去：一句"pass@1 达到 97%"，读者不知道那是 LLM judge 分、端到端精确值，还是别人论文的数字。
    # 同一个 miniF2F 数字可以是四件完全不同的事，同对模型在两口径下差 13–30 个百分点（`08-…md` §A.5.5）
    # ⇒ "没带口径的数字"与"没有出处的断言"是同一类错误。
    # 判据写成"出现了基准数字的形态 且 没有任何 `eval:` 引用" ⇒ warning：正则识别"基准数字"必然有假
    # 阳性（正文里的年份、章节号、页码都可能是数字），所以它交付的是指针而不是缺陷判定（同 R006 的取舍）。
    _bench_number = re.compile(r"(pass@\s*\d+|\d+(?:\.\d+)?\s*%|\bSOTA\b|\bstate[- ]of[- ]the[- ]art\b)")
    for doc in documents:
        docid = doc.get("doc_id")
        for c in doc.get("claims") or []:
            cid = str(c.get("claim_id") or "")
            text = str(c.get("text") or "")
            m = _bench_number.search(text)
            if not m:
                continue
            kinds = {T.citation_ref_parts(x)[0] for x in (c.get("citations") or [])}
            if "eval" in kinds:
                continue
            rep.issues.append(Issue(
                "warning", "documents", docid, "number_without_eval_scope",
                f"断言 {cid} 的正文里出现了基准数字「{m.group(0)}」，但它**没有引用任何 "
                "`eval:` 评测记录** ⇒ 这个数字的口径（基准/版本/切分/k/去污染/来源）无法追溯。"
                "FC-24：**口径不是补充说明，口径就是那个数字的一部分**。"
                "请补一条 `eval:<id>` 引用，或改写这句话去掉数字",
            ))

    # ---- FC-05：每个数组字段都必须声明是"集合"还是"序列"
    import dataclasses as _dc

    for table, spec in S.TABLES.items():
        row_cls = spec["row"]
        declared = S.array_kinds(table)
        for f in _dc.fields(row_cls):
            if f.type in ("list[str]", "list[dict]", "list[Any]") or str(f.type).startswith("list["):
                if f.name not in declared:
                    rep.issues.append(Issue(
                        "error", table, None, "undeclared_array_field",
                        f"字段 {table}.{f.name} 是数组但没在 schema.ARRAY_FIELD_KINDS 里声明"
                        "是 set 还是 seq。未声明的数组会被默认当成集合 ⇒ **顺序被静默破坏**"
                        "（FC-05 的由来正是'跳序被升序不变量吃掉'）",
                    ))

    # ---- D 的提问台账（模块私有文件，不在 schema 里）
    # `tools/research_tools.py` 刻意把"本问题已经问过 A 什么"记在
    # `data/research_request_ledger.json` 而不是 schema 表里（避免牵动 LOCK_ORDER/rebuild）。
    # 代价是它不能从 events.jsonl 重建。既然接受了这个代价，就必须让它可观测：
    # 否则台账与主表一旦漂移，D 会重复提问或永远等不到，而没有任何地方会报错。
    ledger_path = store.data / "research_request_ledger.json"
    if ledger_path.exists():
        try:
            led = json.loads(ledger_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            rep.issues.append(Issue("error", "research_request_ledger", None, "ledger_corrupt",
                                    f"台账不是合法 JSON（{e}）；注意它**无法从 events.jsonl 重建**，"
                                    "只能人工修复或删除（删除会退化为'可能重复提问一次'）"))
            led = None
        if isinstance(led, dict):
            q_by_id = {q["question_id"]: q for q in questions}
            for i, row in enumerate(led.get("rows") or []):
                if not isinstance(row, dict):
                    rep.issues.append(Issue("error", "research_request_ledger", None, "ledger_bad_row",
                                            f"第 {i} 行不是对象"))
                    continue
                qid = row.get("question_id")
                if qid and qid not in q_by_id:
                    rep.issues.append(Issue("error", "research_request_ledger", qid, "ledger_dangling_question",
                                            f"台账引用了不存在的研究问题 {qid}"))
                for rid in row.get("request_ids") or row.get("waiting_request_ids") or []:
                    if rid not in req_ids:
                        rep.issues.append(Issue("error", "research_request_ledger", qid, "ledger_dangling_request",
                                                f"台账引用了不存在的请求 {rid}"))
                # 台账说"还在等"，主表却说这个问题的等待集是空的 → 两者漂移
                if row.get("open") and qid in q_by_id:
                    if not q_by_id[qid].get("waiting_request_ids"):
                        rep.issues.append(Issue("warning", "research_request_ledger", qid, "ledger_drift",
                                                "台账认为该问题仍有未完成提问，但 research_questions."
                                                "waiting_request_ids 为空 —— 两者已漂移，D 的去重判断会失准"))




def _check_10(rep, allow_fulltext_quote_fallback, deep, extract_text, lit_by_id, quote_widen, relations, store):
    """`verify_all` 的第 10 段（行 1075–1144）。

    由 `temp/_t5_split.py` 逐字搬移而来：判据一条没改，只是换了个位置。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    # ---- 深度：重新打开文献复核引文
    if deep:
        if extract_text is None:
            rep.issues.append(Issue("warning", "relations", None, "deep_unavailable",
                                    "要求 --deep 但未提供 extract_text，跳过引文复核"))
        else:
            doc_cache: dict[str, Any] = {}
            for r in relations:
                rid = r.get("relation_id")
                lid = r.get("lit_id")
                if lid not in lit_by_id:
                    continue
                if lid not in doc_cache:
                    ap = store.library_path(lit_by_id[lid].get("path"))
                    try:
                        doc_cache[lid] = extract_text(ap) if ap and ap.exists() else None
                    except Exception as e:
                        doc_cache[lid] = None
                        rep.issues.append(Issue("warning", "literature", lid, "reextract_failed", str(e)))
                doc = doc_cache[lid]
                if doc is None:
                    continue
                pr = S.PageRange.from_dict(r.get("page_range"))
                chk = check_quote(
                    doc,
                    r.get("quote", ""),
                    pr,
                    widen=quote_widen,
                    allow_fulltext_fallback=allow_fulltext_quote_fallback,
                )
                stored = r.get("quote_verified")
                if chk.verified is not stored:
                    rep.issues.append(
                        Issue("warning", "relations", rid, "quote_state_changed",
                              f"重算引文校验为 {chk.verified}（{chk.reason}），表中记录为 {stored}")
                    )
                if chk.reason == OUT_OF_DECLARED_RANGE:
                    # `E-11`：引文逐字存在、但落在声明的页码范围之外（±widen 内命中）。
                    # 修法前这里一声不响：`chk.verified` 是 True，与表里的 True 相同 ⇒
                    # 上面那条 `quote_state_changed` 不触发；下面那条 `verified is False` 也不触发。
                    # 于是"全部引文逐字可达"这条判据在所有页码都记错时照样通过。
                    #
                    # 加这一条是加严（`verify.py` 是 auth-audit 禁改区，只许加不允许放宽）：
                    # 不删任何既有判据、不改任何既有分级，只多报一个以前没人看见的形态。
                    # 定级 warning（不是 error）：引文本身是真的，错的是页码标注 ——
                    # "这条引文不存在"（error）与"页码写错了"（warning）处置不同。
                    rep.issues.append(Issue(
                        "warning", "relations", rid, "page_range_mismatch",
                        f"引文逐字存在，但不在关系声明的页码范围（{pr.label or pr}）内："
                        f"实际命中第 {chk.matched_page} 页（窗口 {chk.window!r}）。"
                        f"引文 {str(r.get('quote') or '')[:80]!r}…"
                        " ⇒ '逐字可达'是真的，但页码标注是错的：按声明页码去复核的人"
                        "会翻到一页空文，而那条路径上没有任何别的检查会提醒他（`E-11`）。"
                        "处置：把 `page_range` 改成实际命中页，或改写引文。",
                    ))
                if chk.verified is False:
                    # 区分"表里已经承认这条引文不可核实"与"表里说能核实、实际找不到"：
                    #  - 表里 `quote_verified=False` → 这是一个已知并被记录的缺陷，
                    #    重算只是确认它，不该升级成 error（否则任何刻意保留坏样本的数据集
                    #    都会永远 verify 失败，而 error 应当是"需要动手修的不一致"）。
                    #  - 表里 `quote_verified=True` → 表与现实矛盾，这才是 error（上面那条
                    #    `quote_state_changed` 已经报了，这里再补一条更明确的原因）。
                    level = "warning" if stored is False else "error"
                    code = "quote_known_unverifiable" if stored is False else "quote_not_found"
                    rep.issues.append(
                        Issue(level, "relations", rid, code,
                              f"引文在文献 {lid} 的声明页范围（{pr.label or pr}）内找不到："
                              f"{r.get('quote', '')[:80]!r}…"
                              + ("（表里已记录 quote_verified=false，属已知并承认的缺陷）" if stored is False else ""))
                    )




def _check_11(rep, documents, store):
    """`verify_all` 的第 11 段（行 1146–1203）。

    由 `temp/_t5_split.py` 逐字搬移而来：判据一条没改，只是换了个位置。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    # ---- 签名台账：`accepted` 的稿件必须有可核的签名
    #
    # 台账是文件（`DOC-SIGNATURES.jsonl`），不进 `schema.TABLES`。
    # 三态纪律在这块的具体形态：账"读不出来"（坏行/断链）与"没有这条签名"是两件事，
    # 前者报 `signature_ledger_corrupt`，后者报 `accepted_without_signature`。
    sig_root = Path(getattr(store, "root", "."))
    sig_records, sig_bad_lines = SIG.read_ledger(SIG.ledger_path(sig_root))
    for bad in sig_bad_lines:
        rep.issues.append(Issue("error", "documents", None, SIG.CODE_LEDGER_CORRUPT,
                                f"签名台账读不出来：{bad}"))
    for broken in SIG.chain_problems(sig_records):
        rep.issues.append(Issue("error", "documents", None, SIG.CODE_LEDGER_CORRUPT,
                                f"签名台账链断了：{broken}"))
    sig_checked = 0
    #: 签名判据只对 `SIG.SIGNABLE_STATUSES` 的稿件成立 ⇒ "查了几行"数的就是这些行。
    #: 不写死 `"accepted"`：那个字面量的唯一落点现在是 `signatures.SIGNABLE_STATUSES`
    #: （两处各写一份就会分叉 —— 而分叉的症状是读数说"查了 N 行"而判据一行没查）。
    #: 它是元组（`accepted` + `revised`）：`revised` 那份
    #: 稿子的签名钉着改之前那一版，正是最该被看见的形态。
    sig_rows_checked = 0
    missing_statuses = [s for s in SIG.SIGNABLE_STATUSES if s not in S.DOC_STATUSES]
    if missing_statuses:
        # 词表分叉的当场上报：否则 `SIGNABLE_STATUSES` 一旦拼错，签名判据会一份稿件
        # 都不查，而 `checked` 里那个 0 看起来与"全部干净"逐字一样（P16 族的真空通过）。
        rep.issues.append(Issue(
            "error", "documents", None, "signable_status_not_in_doc_statuses",
            f"`signatures.SIGNABLE_STATUSES={SIG.SIGNABLE_STATUSES!r}` 里的 "
            f"{missing_statuses} 不在 `schema.DOC_STATUSES` "
            f"{S.DOC_STATUSES} ⇒ 签名判据会**一份稿件都不查**，而读数看起来是「零问题」。"
            "两处词表分叉必须当场吵，不许静默零查。",
        ))
    for d in documents:
        if str(d.get("status") or "") in SIG.SIGNABLE_STATUSES:
            sig_rows_checked += 1
        for code, msg in SIG.signature_problems(sig_root, d, sig_records):
            rep.issues.append(Issue("error", "documents", d.get("doc_id"), code, msg))
            sig_checked += 1
    # ---- 这一格的名字必须说实话
    #
    # 不能叫 `checked["signatures"]` 而值是"签名问题的条数"（`sig_checked` 只在
    # 发现问题时 `+= 1`），而同一个 `checked` 字典里相邻的计数全是"查了几行" ——
    # 同一个字典两种语义 ⇒ `0` 会被读成"没有稿件查过签名"（真相恰好相反：
    # 0 是"查过、干净"）。现在拆成两个各自说清自己的键：
    #   - `signature_problems`：问题条数（0 = 干净）；
    #   - `accepted_documents_checked`：签名判据真正看过的行数（0 = 没查，不是干净）。
    # 旧键删掉而不是留别名：留一个名字错的别名，`checked.get("signatures", 0)` 的
    # 读者照样会读错；删掉会让它当场 `KeyError` —— 吵，但不静默。
    rep.checked["signature_problems"] = sig_checked
    rep.checked["accepted_documents_checked"] = sig_rows_checked

    # ---- 猜想：它引用的东西必须真的存在
    #
    # schema 管一行内可判的条件（`Conjecture.validate`：proposed 要有 testable、
    # refuted 要有反例实验……）；这一层管跨对象的那半边：那些代号指的东西在不在。
    # 分工的理由：schema 不该去查别的表（它没有 store），而 verify 查得到。
    exp_by_id = {str(r.get("experiment_id")): r for r in store.rows("experiments")}
    doc_by_id = {str(r.get("doc_id")): r for r in store.rows("documents")}
    #: 已闭合依赖的证据侧实验号（第二跳要用）。算一次，不在循环里重扫。
    closed_dep_exps = {str(d.get("source_experiment_id") or "")
                       for d in store.rows("dependencies")
                       if str(d.get("status")) == "closed"
                       and str(d.get("source_experiment_id") or "")}

    return closed_dep_exps, doc_by_id, exp_by_id




def _check_12(rep, closed_dep_exps, doc_by_id, exp_by_id, lit_by_id, store):
    """`verify_all` 的第 12 段（行 1204–1317）。

    由 `temp/_t5_split.py` 逐字搬移而来：判据一条没改，只是换了个位置。
    入参 / 出参见该脚本的 dry-run 输出；出参是为了保持原来 for 循环变量的
    泄漏语义（后面的段确实读到了它们）。
    """
    for c in store.rows("conjectures"):
        cid = str(c.get("conjecture_id"))
        refs = [str(x) for x in (c.get("experiment_ids") or []) if x]
        for key in ("proof_experiment_id", "counterexample_experiment_id"):
            val = str(c.get(key) or "")
            if val:
                refs.append(val)
        for eid in refs:
            if eid not in exp_by_id:
                rep.issues.append(Issue("error", "conjectures", cid, "dangling_experiment",
                                        f"猜想引用的实验 {eid!r} 不存在"))
        lit = str(c.get("known_lit_id") or "")
        if lit and lit not in lit_by_id:
            rep.issues.append(Issue("error", "conjectures", cid, "dangling_lit",
                                    f"known_in_literature 指的文献 {lit!r} 不存在"))
        if str(c.get("status")) == "promoted":
            target = c.get("promoted_to") or {}
            want = str(target.get("id") or "")
            doc_id, _, claim_id = want.partition("#")
            doc = doc_by_id.get(doc_id)
            if doc is None:
                rep.issues.append(Issue("error", "conjectures", cid, "promotion_target_missing",
                                        f"promoted_to 指的稿件 {doc_id!r} 不存在（升格落空）"))
            elif claim_id:
                claim_ids = {str(cl.get("claim_id")) for cl in (doc.get("claims") or [])
                             if isinstance(cl, dict)}
                if claim_id not in claim_ids:
                    rep.issues.append(Issue("error", "conjectures", cid, "promotion_target_missing",
                                            f"promoted_to 指的断言 {claim_id!r} 不在稿件 "
                                            f"{doc_id!r} 里（升格落空）"))

        # ---- T2：状态配不配它自己举出的证据
        #
        # 三态纪律在这里的形态：状态是结论、不是声明。T1 判"代号在不在"，
        # 这一段判"这个结论有没有它自称的那件证据撑着"。
        # 缺行的情况（`eid not in exp_by_id`）由上面的 `dangling_experiment` 报，这里不重复报。
        status = str(c.get("status") or "")
        exp_ids = [str(x) for x in (c.get("experiment_ids") or []) if x]
        listed = [exp_by_id[e] for e in exp_ids if e in exp_by_id]

        proof_id = str(c.get("proof_experiment_id") or "")
        proof = exp_by_id.get(proof_id) if proof_id else None
        if status == "proved":
            # FC-22 同族：计算类永远拿不到 proof（method 必须是 formal 且 evidence_kind 是 proof，
            # 而且 verifier_output 非空 —— 空输出等于没跑过检查器）。
            why: list[str] = []
            if not proof_id:
                why.append("没有 proof_experiment_id（proved 必须挂一个形式化实验）")
            elif proof is None:
                pass  # 行不存在 ⇒ 上面的 `dangling_experiment` 已报，这里不重复
            else:
                if str(proof.get("method")) != "formal":
                    why.append(f"method={proof.get('method')!r}（应 formal）")
                if str(proof.get("evidence_kind")) != "proof":
                    why.append(f"evidence_kind={proof.get('evidence_kind')!r}（应 proof）")
                if not str(proof.get("verifier_output") or "").strip():
                    why.append("verifier_output 为空（没跑过检查器）")
            if why:
                rep.issues.append(Issue(
                    "error", "conjectures", cid, "proved_without_formal_proof",
                    f"status=proved 但证明不成立：{'；'.join(why)}"))

        if status == "promoted":
            target = c.get("promoted_to") or {}
            want = str(target.get("id") or "")
            doc_id, _, claim_id = want.partition("#")
            doc = doc_by_id.get(doc_id)
            claim = None
            if doc is not None and claim_id:
                claim = next((cl for cl in (doc.get("claims") or [])
                              if isinstance(cl, dict) and str(cl.get("claim_id")) == claim_id), None)
            # 第一跳（猜想→断言）不成立时由上面的 `promotion_target_missing` 报，这里只查第二跳。
            if claim is not None:
                cites = [str(x) for x in (claim.get("citations") or [])]
                bad2: list[str] = []
                if not proof_id:
                    bad2.append("猜想没有 proof_experiment_id")
                if str(claim.get("evidence_kind")) != "proof":
                    bad2.append(f"升格断言的 evidence_kind={claim.get('evidence_kind')!r}（应 proof）")
                if proof_id and f"exp:{proof_id}" not in cites:
                    bad2.append(f"升格断言的 citations 里没有 {'exp:' + proof_id!r}")
                if proof_id and proof_id not in closed_dep_exps:
                    bad2.append(f"没有 status=closed 且 source_experiment_id={proof_id!r} 的依赖")
                if bad2:
                    rep.issues.append(Issue(
                        "error", "conjectures", cid, "promoted_without_closed_dep",
                        f"status=promoted 但升格链断在第二跳：{'；'.join(bad2)}"))

        if status == "refuted":
            ce_id = str(c.get("counterexample_experiment_id") or "")
            ce = exp_by_id.get(ce_id) if ce_id else None
            refusal = str(c.get("refusal_ref") or "")
            if not ce_id and not refusal:
                rep.issues.append(Issue(
                    "error", "conjectures", cid, "refuted_without_counterexample",
                    "status=refuted 却既没有 counterexample_experiment_id（反例实验）"
                    "也没有 refusal_ref（谁拒了它）—— 被否证必须有证据"))
            elif ce_id and ce is not None and str(ce.get("result")) != "refutes":
                rep.issues.append(Issue(
                    "error", "conjectures", cid, "refuted_without_counterexample",
                    f"status=refuted 但反例实验 {ce_id!r} 的 result={ce.get('result')!r}"
                    "（inconclusive 不得转 refuted：没查成 ≠ 查过了、被否证）"))

        if status == "supported_not_proved" and not any(
                str(r.get("result")) == "supports" for r in listed):
            rep.issues.append(Issue(
                "error", "conjectures", cid, "supported_without_support",
                f"status=supported_not_proved 但 experiment_ids={exp_ids!r} 里没有 result='supports' 的实验"))

        if status in ("proved", "promoted", "supported_not_proved"):
            refuters = sorted(e for e in exp_ids
                              if e in exp_by_id and str(exp_by_id[e].get("result")) == "refutes")
            if refuters:
                rep.issues.append(Issue(
                    "error", "conjectures", cid, "status_conflicts_with_experiment",
                    f"status={status!r} 自称成功，而 experiment_ids 里的 {refuters!r} 的 result='refutes'"))


#: 「概念行带证明文本」这一条审计的受控 kind 名（`Issue.code`）。
#:
#: 为什么要它：概念行（`statements.kind == "concept"`）的
#: `proof_text` 只该是空的 —— 定义不需要证明，而"良定义性证明"一旦编出来就是造假
#: （`conceptrows` 的写入期闸写着这一句）。读侧早就点名了这件事
#: （`verifications.proof_review_gap`：概念行带 `proof_text` ⇒ `why` 说"概念行不该带证明文本"），
#: 但那只是读侧：`verify_all` 的 error 清单里没有它，于是"审计通过"这句话在
#: 这一类存量行面前是假的 —— 而审计是交付面上唯一被当成"没有问题"的那一栏。
#:
#: 历史形态（真机 `projects/mp3`）：1143 条概念行全带哨兵 `concept:primitive`
#: （迁移脚本 `migrate_concepts.PRIMITIVE_PROOF` 造的），于是任何"有没有证明"的
#: 读数（`proof_review_gap` 的非空判据、收工门的 `reviewed` 档、五元位）都被顶高。
#: 存量行改不动（审计只能点名），所以这一条逐条点名：带上 `stmt_id` 与 `created_by`，
#: 让"这是谁写进来的、有多少条"成为一个可读的读数，而不是一个被平均掉的数字。
CONCEPT_PROOF_TEXT_CODE = "concept_row_carries_proof_text"


def concept_rows_with_proof_text(rows: Iterable[Mapping[str, Any]], *,
                                 root: Any = None, store: Any = None
                                 ) -> list[dict[str, Any]]:
    """`kind == "concept"` 且 `proof_text` 非空、而**没有 V 签**的行（一处口径）。

    概念行的 `proof_text` 是「良定义证明」那一格 —— B 落
    `reports/b-proof-<号>.md`、V 三转签、B 收录之后它就该非空。所以这一条判据的
    语义从"概念行不许带 `proof_text`"改成"**没有签的** `proof_text` 才是污染"：

    - 有签（`vsigns.sign_reading.state == "signed"`，既有唯一判据）⇒ 不报；
    - 没签 / 打回 / 读不出来 ⇒ 照旧点名（哨兵 `concept:primitive` 就落在这一档）；
    - 没给 `root` ⇒ 判不了签，按"没签"报（折的方向是点名，不是放行 —— 审计宁可
      多说一句，也不把"没查成"折成"查过、没问题"）。

    返回 `[{stmt_id, proof_head, proof_chars, created_by, well_definedness}]`
    （按 `stmt_id` 排序）：三态纪律在这里的落点 —— `proof_text` 是 `None` / 空串 /
    全空白都算"没有"（那不是"有证明"）。`well_definedness` 取
    `conceptrows.well_definedness_reading` 的三态（`signed` / `unsigned` / `rejected`），
    让读到这一条 issue 的人一眼看出"是没签、还是 V 打回了"。

    为什么单独抽成函数：判据（`tests/test_verify.py`）要能对它做负控
    （"把这一条摘掉 ⇒ 判据红"），而"摘掉"必须摘的是判据本体，
    不是某条断言的字符串。这也是 `_check_13` 里唯一读它的地方。
    """

    out: list[dict[str, Any]] = []
    for row in rows:
        if str(row.get("kind") or "") != "concept":
            continue
        proof = str(row.get("proof_text") or "")
        if not proof.strip():
            continue
        state = ""
        if root is not None:
            try:
                from . import conceptrows as _CR

                reading = _CR.well_definedness_reading(
                    root, row, store=store)
                state = str(reading.get("state") or "")
            except Exception:  # noqa: BLE001 —— 读不出来按"没签"点名（折向点名）
                state = ""
            if state == "signed":
                continue
        out.append({
            "stmt_id": str(row.get("stmt_id") or ""),
            "proof_head": proof.strip()[:80],
            "proof_chars": len(proof.strip()),
            "created_by": str(row.get("created_by") or ""),
            "well_definedness": state or "unsigned",
        })
    return sorted(out, key=lambda item: item["stmt_id"])


#: 「`active` 的文献命题必须逐字回验」这一条判据的判据本体（一处口径）。概念行不在这一条的适用面里（`demo/run` 深验实测 `active_stmt_quote_unverified` 全是
#: 概念行）：① 概念行的 `source_lit_id` 不是"定义逐字抄自那里"（`agent_b/run_once.py` 逐字注明它记的
#: 是术语的出处，`origin` 由它推出，见 `conceptrows.resolve_concept_origin`）；② `quote_verified` 的
#: 比对对象是 `proof_text`（见 `schema.Statement` 的 docstring），而概念行结构上不许带 `proof_text`
#: （`conceptrows.concept_statement` 收到非空当场 `ValueError`）⇒ 这一条对概念行永远不可能被满足，留着它就是把审计变成一台恒红的机器；③ 读侧早就是这么判的（
#: `verifications.weaker_than_evidence_gaps` 直接 `continue`）⇒ 审计面单独算 warning 就是两处口径不一致。
#: 反真空不许省：没出处的非概念命题（`active` + `external_lit` + `quote_verified is not True`）照旧出 ——
#: `tests/test_verify.py::test_an_unsourced_non_concept_statement_still_warns` 钉住，负控是"把判据本体换成永远 False"。
def active_stmt_needs_quote_check(row: Mapping[str, Any]) -> bool:
    """这一行适不适用"`active` 的文献命题必须逐字回验"（`_check_13` 第 4 条的唯一口径）。

    三态纪律：`quote_verified is not True` 收的是 `False`（比对过、不一致）与 `None`
    （还没查）两档 —— 它们与 `True` 不是同一件事，所以这里写 `is not True` 而不是 `!=`。
    """
    if str(row.get("kind") or "") == "concept":
        return False
    return (str(row.get("status") or "") == "active"
            and str(row.get("origin") or "") == "external_lit"
            and row.get("quote_verified") is not True)


def _statement_manuscript_carrier(root: Any, row: Mapping[str, Any]) -> dict[str, Any]:
    """命题行的 `manuscript_id` 指向的稿在不在盘上（`statement_manuscript_missing` 的判据本体）。

    【FC-27 禁改区 · 本文件登记为 auth-audit；本次改动所有者授权、主控代改】
    （2026-11-30，P2 缺口）`statements.manuscript_id` 是一个**裸稿号**，它的载体是
    `manuscripts/<族目录>/<前缀><号>.md`（族目录与前缀的唯一真身是 `manuscriptfamily`，
    经 `manuscriptids.canonical_rel` 拼名）。这条号可以被继承 / 落稿 / 收录写成
    "指向一份盘上不存在的稿"——`agentflow/temp/inherit-gaps2/REPORT.md` §2 的剧本：
    落了稿没写 `manuscripts` 路径格 ⇒ 再继承时闭包看不见那份稿 ⇒ 号被留下而稿没跟过来。
    这种悬挂号在审计里必须是 red：下游（V 的载体面 / B 的改写 / 收录）读到它都会当成
    "这条命题有稿可签"，而实际上没有任何文件。

    三态（本项目的硬纪律）：
    - `applicable=False`：这一行没有 `manuscript_id`（不适用，不是"查过没问题"）；
    - `checked=True` + `present`：这一格的结论（`present=False` 就是悬挂）；
    - `checked=False`：族与规范名都认不出来（这一档不折成悬挂，也不折成通过）。

    族从 `manuscript_family` 取；它缺时从逐路径记录 `manuscripts` 里证明号最大的那一份
    现认（与 `inherit_renumber._derive_manuscript_id` 同一口径：`manuscripts` 是真相）；
    两处都没有就逐族试规范名（任一族在盘上即算存在，不猜"应该是哪一族"）。
    """
    from . import manuscriptids as _MID

    mid = str(row.get("manuscript_id") or "").strip()
    out: dict[str, Any] = {"applicable": bool(mid), "checked": False, "manuscript_id": mid,
                           "family": "", "rel": "", "present": False, "why": ""}
    if not mid:
        return out
    if not _MID.is_manuscript_id(mid):
        # 老盘 / 手改可能把整条路径写在这一格（不是裸号）：路径形态按路径存在性核。
        text = mid.replace("\\", "/")
        if "/" in text:
            out.update(checked=True, rel=text, present=(Path(str(root)) / text).is_file(),
                       why="`manuscript_id` 这一格是路径形态 ⇒ 按该路径核存在性")
            return out
        out.update(checked=True,
                   why=f"`manuscript_id={mid}` 不是合法的六位稿号 ⇒ 它指不到任何稿")
        return out
    fam = str(row.get("manuscript_family") or "").strip()
    if not fam:
        mss = row.get("manuscripts")
        if isinstance(mss, Mapping) and mss:
            key = sorted(mss, key=lambda k: int(str(k)) if str(k).isdigit() else -1)[-1]
            fam = str(_MID.family_of_rel(str(mss.get(key) or "")) or "")
    if fam:
        rel = _MID.canonical_rel(mid, family=fam)
        out.update(family=fam, rel=rel, checked=bool(rel),
                   present=bool(rel) and (Path(str(root)) / rel).is_file())
        out["why"] = (f"`manuscript_id={mid}`（{fam} 族）的规范名是 `{rel}`："
                      + ("盘上在" if out["present"] else "盘上不在"))
        return out
    rels = [r for r in (_MID.canonical_rel(mid, family=f) for f in _MID.families()) if r]
    present = [r for r in rels if (Path(str(root)) / r).is_file()]
    out.update(checked=bool(rels), rel=(present[0] if present else (rels[0] if rels else "")),
               present=bool(present),
               why=("行上没有 `manuscript_family` ⇒ 逐族试规范名："
                    + ("盘上在 `" + present[0] + "`" if present
                       else "四族同名稿都不在盘上")))
    return out


def _check_statement_manuscript_carriers(rep, statements: list[dict], root: Any) -> None:
    """命题行的 `manuscript_id` 必须指到盘上一份真稿（P2 缺口，2026-11-30）。

    这一格与 `dangling_doc_ref` 同族，但对象是"命题自己的证明稿"：裸稿号 + 族拼出的
    规范名不在盘上 ⇒ 悬挂号。判据本体只有一处（:func:`_statement_manuscript_carrier`），
    本函数只把读数翻成 `Issue`。

    为什么单独成函数（不是并进 `_check_13` 的主循环）：`_check_13` 已接近 200 行，
    加进去会越过函数体量软基线（`tests/test_repo_survey_does_not_get_worse.py` 的
    `src_functions_gt200_lines`）。这一格是独立的第二趟扫描（只读 statements），
    拆开不改变判据，只是不改那一格的读数。

    不新增 `rep.checked` 键：`tests/golden/verify_all_snapshot.json` 逐键对拍，加键须
    由人重冻（与 `proof_review` 那一格同一条纪律）。
    """
    for s in statements:
        sid = str(s.get("stmt_id") or "")
        carrier = _statement_manuscript_carrier(root, s)
        if not carrier.get("applicable") or not carrier.get("checked") \
                or carrier.get("present"):
            continue
        fam = str(carrier.get("family") or "")
        rel = str(carrier.get("rel") or "")
        rep.issues.append(Issue(
            "error", "statements", sid, "statement_manuscript_missing",
            (f"命题 {sid} 的 `manuscript_id={carrier.get('manuscript_id')}`"
             + (f"（{fam} 族）" if fam else "")
             + "指向的稿在盘上找不到"
             + (f"：`{rel}`" if rel else "")
             + " ⇒ 这是一个悬挂号（稿没被继承 / 被删 / 号记错了），而下游会把它"
             "当成「这条命题有稿可签」：V 的载体面、B 的改写与收录都读这一格，"
             "验签 / 改写因此没有载体。处置：把那份稿放回该路径，或把本行的 "
             "`manuscript_id` / `manuscripts` 改成盘上真有的那一份。"),
        ))


def _check_13(rep, store) -> None:
    """`verify_all` 的第 13 段：命题台账（`statements`）的不变量。

    这一段八条判据各守一种真机上出现过的病：
    1. 出处必须存在（`dangling_lit_ref` / `dangling_doc_ref`）：命题指着不存在的文献 ⇒ 逐字回验没有第二份文本而报告照样印；与 `dangling_dep` 同族，只是命题级。
    2. `derived_from` 引用完整性（`dangling_stmt_ref`）：承重链少一环，"靠什么站着"就答不出来。
    3. `proof` 级命题不许压在不可用的命题上（`proof_stmt_on_unusable_stmt`）：§8/§9 矛盾闭环的命题级落点，与 `proof_claim_on_refuted_dependency` 成对；`refuted` / `superseded` 报 error（结论必须撤或降档），`disputed` 报 warning（等裁决）。
    4. `active` 的文献命题没逐字回验（`active_stmt_quote_unverified`，warning）："B 的唯一自动幻觉防线"就是逐字回验（见 `quoteverify`）；降 warning 的理由同 `external_unavailable`（已知未做、不是谎报），但报告里必须看得见。概念行不在适用面（:func:`active_stmt_needs_quote_check`：`source_lit_id` 不是"逐字抄自"、`quote_verified` 的比对对象 `proof_text` 概念行不许带、读侧两处早已跳过）。
    5. 五元位与各自的台账对不对得上：判据本体是 `evidencebits.bit_evidence_gaps`，本处只把读数翻成 `Issue`，不抄第二份口径。
    6. `evidence_kind="proof_review"` 的命题必须真有 V 那一签（`proof_review_without_verification`，error）：只按 `schema.EVIDENCE_KINDS` 那句定义判 —— `statements.proof_text` 非空 ＋ `verifications` 里最近那一签是「成立」且 `proof_sha256` 等于现行 `proof_text`；不要求在命题行里回填 `verification_id`（`statements.verification_id` 这更严的可选口径 B 未采用：它需要 V 签完回写 `statements`，是一道新的写路径与权限面，归人裁）。
    7. 第 6 条的反方向（`weaker_than_evidence`，warning）：凭据够 `proof_review`，这一行却登记成 `heuristic` / `cross_check`；降档是安全方向，但强度声明会长期虚低而没有任何读数指出（口径只一处：`verifications.weaker_than_evidence_gaps`）。
    8. 概念行带 `proof_text` 而**没有 V 签**（`concept_row_carries_proof_text`，error）：这一格是「良定义证明」，有签才许非空（B 落 b-稿 → V 签 → B 收录）；没签的（哨兵 `concept:primitive` 那一类污染）逐条点名（`stmt_id` + `created_by` + 开头），口径只一处：:func:`concept_rows_with_proof_text`。
    """

    statements = store.rows("statements")
    stmt_by_id = {str(s.get("stmt_id")): s for s in statements}
    lit_ids = {str(x.get("lit_id")) for x in store.rows("literature")}
    doc_ids = {str(x.get("doc_id")) for x in store.rows("documents")}
    experiments = store.rows("experiments")

    usable = 0
    bit_gaps = 0
    # `evidence_kind="proof"` 的命题必须有
    # formal 实验背书 —— 否则命题可以自称 proof 而绕过检查器。`Statement` 没有引用
    # 实验的字段，所以只能在审计侧跨表对账（拿 verifier_subject_key/claim_key 撞 label）。
    # 级别 warning：不阻断写库，但报告里必须看得见。
    _formal_keys = [str(e.get("verifier_subject_key") or e.get("claim_key") or "").lower()
                    for e in experiments
                    if str(e.get("method")) == "formal"
                    and str(e.get("evidence_kind")) == "proof"]
    _formal_keys = [k for k in _formal_keys if k]
    # 穷举也能拿 proof（签名是那份程序）：第二条合法背书 ——
    # 命题的证明栏就是某条穷举证明的三段式证明栏（① 程序 + ② 程序设计 + ③ 穷举论证；V 签、②③ 由 E 写）。
    # 判据本体只有一处（`numericproof.find_signed_exhaustion_for_column`）。
    from . import numericproof as _NP

    for _s in statements:
        if str(_s.get("evidence_kind") or "") != "proof":
            continue
        _sid = str(_s.get("stmt_id") or "")
        _hay = (str(_s.get("label") or "") + " " + str(_s.get("proof_text") or "")).lower()
        if any(k in _hay for k in _formal_keys):
            continue
        _exh = _NP.find_signed_exhaustion_for_column(experiments, _s.get("proof_text"))
        if _exh is not None:
            # 结构上对（E 写的穷举行）不等于 V 签过：2026-12-14 起 E 自报的
            # `signed_by` 不再构成第三方签名，必须是 V 的台账里真有那一签。
            try:
                if bool(_NP.exhaustion_backing(
                        _exh, root=store.root, statements=statements,
                        statement_id=_sid).get("backed")):
                    continue
            except Exception:  # noqa: BLE001 —— 真签读不出来不认背书
                pass
        rep.issues.append(Issue(
            "warning", "statements", _sid, "proof_stmt_without_formal_backing",
            f"命题自称 proof，但台账里没有与它对应的 formal 实验（已有键 {_formal_keys[:4]}），"
            "也没有一条对应的穷举证明（证明栏应当是那份三段式：程序地址 + 程序设计 + 穷举论证）"
            "；要么补 run_experiment(method=formal) / 穷举证明，要么把 evidence_kind 降档"))
    for s in statements:
        sid = str(s.get("stmt_id") or "")
        lid = str(s.get("source_lit_id") or "")
        if lid and lid not in lit_ids:
            rep.issues.append(Issue(
                "error", "statements", sid, "dangling_lit_ref",
                f"命题的 source_lit_id={lid} 不在文献表里 ⇒ 逐字回验没有可比对的文本，"
                "而这条命题照样会被下游当成依据",
            ))
        docid = str(s.get("doc_id") or "")
        if docid and docid not in doc_ids:
            rep.issues.append(Issue(
                "error", "statements", sid, "dangling_doc_ref",
                f"命题的 doc_id={docid} 不在稿件表里（自产结果落在哪份稿子上说不清）",
            ))
        for dep in s.get("derived_from") or []:
            if str(dep) not in stmt_by_id:
                rep.issues.append(Issue(
                    "error", "statements", sid, "dangling_stmt_ref",
                    f"derived_from 里的 {str(dep)!r} 不是一条存在的命题 ⇒ "
                    "承重链上少了一环，'这条结论靠什么站着'就答不出来",
                ))
        if str(s.get("evidence_kind") or "") == "proof":
            for dep in s.get("derived_from") or []:
                row = stmt_by_id.get(str(dep))
                if row is None:
                    continue  # 上面已按 dangling_stmt_ref 报过，这里不重复
                dst = str(row.get("status") or "")
                if dst not in S.STATEMENT_UNUSABLE_STATUSES:
                    continue
                level = "warning" if dst == "disputed" else "error"
                rep.issues.append(Issue(
                    level, "statements", sid, "proof_stmt_on_unusable_stmt",
                    f"命题 {sid} 声称 evidence_kind='proof'，却建立在 {str(dep)} 上，"
                    f"而它的 status={dst!r}（不可用作依据）⇒ "
                    "要么把这条命题降为 cross_check，要么先解决被引用的那一条"
                    "（§8/§9：矛盾与错文献都要落到'压在它上面的结论怎么办'）",
                ))
        if active_stmt_needs_quote_check(s):
            rep.issues.append(Issue(
                "warning", "statements", sid, "active_stmt_quote_unverified",
                f"命题 {sid} 是 active 的文献命题，但 quote_verified={s.get('quote_verified')!r}"
                f"（{str(s.get('quote_reason') or '没说为什么')[:120]}）⇒ "
                "逐字回验是 B 那条路上唯一的自动幻觉防线；没做就要在报告里标明",
            ))
        for gap in EB.bit_evidence_gaps(s, experiments=experiments):
            bit_gaps += 1
            rep.issues.append(Issue(
                str(gap["level"]), "statements", sid, str(gap["code"]), str(gap["reason"]),
            ))
        # ---- 第 4 位是二维的（要指明对哪个路径做了形式化验证）。
        #
        # 这一条守的是"号不在册"的那一半：`evidencebits.formal_ledger_reading` 只把
        # 号在册的读数交给写侧（B 的登记），于是"绑到这条命题、却指着一个不在册的
        # 证明号"的实验行会被静默丢掉 —— 那条形式化到底验了什么，盘上再没有别的读数。
        # warning，不拦门：它是"这一行的绑定坏了"，不是"这条命题可疑"（同一族：
        # `bits_evidence_method_mismatch` 也是 warning）。
        _formal_reading = EB.formal_ledger_reading(s, experiments)
        if _formal_reading:
            _known = {no for no, _text in VR.proof_list(s)}
            _stray = sorted(no for no in _formal_reading if no not in _known)
            if _stray:
                rep.issues.append(Issue(
                    "warning", "statements", sid, "formal_path_not_registered",
                    (f"命题 {sid} 有绑到它的形式化实验行，证明号是 {_stray}，而它的证明清单里"
                     f"只有 {sorted(_known)} ⇒ 那几条读数进不了第 4 位（写侧只认在册的号），"
                     "于是「验了哪一份」在盘上无从查起。要么请 B 把那一份证明登记上"
                     f"（`register_statement` 的 proofs），要么把那几行的 `proof_no` 改对"),
                ))
        if str(s.get("status") or "") == "active":
            usable += 1
    # ---- `manuscript_id` 的载体必须真的在盘上（P2 缺口，2026-11-30） -------------
    # 判据本体只有一处（`_statement_manuscript_carrier`），这一趟只读 statements。
    _check_statement_manuscript_carriers(rep, statements, getattr(store, "root", "."))
    rep.checked["statements_usable"] = usable
    rep.checked["bit_ledger_gaps"] = bit_gaps
    # ---- 假 `proof_review`：definition 写了，必须有代码核它。
    # 活证据（`projects/mp1` 现算）：10 条 `evidence_kind="proof_review"` 的命题，`verification_id` /
    # `reviewed_by` 全是 null、`bits` 是 `{}`；盘上 10 个 `verifications/<命题号>.jsonl` 里 7 条签「成立」、
    # 3 条（`000031`/`000032`/`000036`）签「有毛病」—— 那 3 条就是这一格点名的那 3 条。
    # 为什么是 error 级（与 `proof_stmt_without_formal_backing` 的 warning 不同）：那一条说"来路可疑"，
    # 这一条说"这句话本身没有对象" —— 查不到签的 `proof_review` 会被读成"已被逐行审阅"，而它连"谁审的"
    # 都指不出来。写入期当场拒收（`store._refuse_fake_proof_review`），本格管存量；判据本体在
    # `verifications.proof_review_gap`。不加 `rep.checked` 键：`tests/golden/verify_all_snapshot.json` 逐键对拍，加键须由人重冻。
    try:
        gaps = VR.proof_review_gaps(getattr(store, "root", "."), statements)
        # ---- 反方向那一格：凭据够了却登记成更弱的档。
        #
        # 真机形态（`projects/mp2` 的 `stmt:000003`）：`proof_text` 1909 字、V 的
        # `verifications/000003.jsonl` 里 `v-000001` 签「成立」、`proof_sha256` 与现行
        # 正文相符 —— 按定义这条就是 `proof_review`，盘上却落 `heuristic`。
        # 它不是虚报（降档是安全方向）⇒ warning，不是 error：这条读数要的是
        # "让降档看得见"，不是把有意降档判成缺陷。口径与上面那道闸同一处
        # （`verifications.weaker_than_evidence_gaps` 内部复用 `proof_review_gap`）。
        weaker = VR.weaker_than_evidence_gaps(getattr(store, "root", "."), statements)
    except Exception as exc:  # noqa: BLE001 —— 读不到账本 = 这一格没查成（不是"一条都没有"）
        rep.issues.append(Issue(
            "warning", "statements", None, "proof_review_unchecked",
            f"`verifications/` 这一格**没查成**（{type(exc).__name__}: {exc}）⇒ "
            "「有多少条 proof_review 没有凭据」今天没有读数（不是「一条都没有」）",
        ))
    else:
        for gap in gaps:
            rep.issues.append(Issue(
                "error", "statements", gap.get("statement_id") or None,
                VR.CODE_AUDIT,
                f"{gap['why']}（存量行：审计只能点名，改不了它 —— "
                "要么补一次 V 的走查，要么把这一行的 evidence_kind 降成 heuristic）",
            ))
        for gap in weaker:
            rep.issues.append(Issue(
                "warning", "statements", gap.get("statement_id") or None,
                "weaker_than_evidence",
                f"{gap['why']}",
            ))
    # ---- 概念行带 `proof_text` 而没有 V 签
    #
    # 概念的良定义证明与一般手稿同一条链 —— B 落 b-稿、
    # V 三转签、B 收录进 `proof_text`。于是这一条不再问"有没有内容"，只问"有没有签"
    # （判据是既有唯一读口 `vsigns.sign_reading.state == "signed"`）；没签的照旧是
    # error：哨兵 `concept:primitive` 会把依赖它的每一条读数顶高（真机 mp3：1143 条）。
    #
    # 口径只一处（:func:`concept_rows_with_proof_text`）：判据的负控摘的就是它。
    # 读数条件（不是模型面）：这一条只进 `verify_all` 的离线审计报告（CLI / 自检人读面），
    # 下面那句 `reports/...` 旧名不构成"教模型写旧落点"。
    for row in concept_rows_with_proof_text(statements, root=store.root, store=store):
        rep.issues.append(Issue(
            "error", "statements", row["stmt_id"] or None, CONCEPT_PROOF_TEXT_CODE,
            f"概念行 {row['stmt_id'] or '（无号）'} 带 `proof_text`"
            f"（{row['proof_head']!r}，{row['proof_chars']} 字；来源 created_by="
            f"{row['created_by'] or '（未记）'}；well_definedness={row['well_definedness']}）"
            "⇒ 这一格是「良定义证明」，**没有 V 签**就不许非空：V 没签，"
            "下游会把它当成'这一条有证明'"
            "（`verifications.proof_review_gap` 的非空判据、收工门的 reviewed 档、五元位）。"
            "改法两条：① 把这一格清空（原始概念就是空）；② 要保留良定义证明 ⇒ "
            "B 落 `reports/b-proof-<号>.md` → V 三转签 → 按位置与格收录"
            "（`own.ingest_manuscript(apply, cells=['proof_text'])`）。"
            "存量行审计改不动 ⇒ 要么清空，要么按真结论改回概念/定理的归属",
        ))


#: 报告面：工作区里按角色分目录的正文（`manuscripts/<角色>/`）那一层 markdown。
#:
#: 2026-11-22 起正文按角色分目录（业主裁定），所以本读口只读这五处，目录表全部从
#: :mod:`agentflow.manuscriptfamily` 派生（族→目录的唯一真身）：F/B/E 三族的手稿目录
#: （`MANUSCRIPT_DIRS`）、D 的研究稿（`RESEARCH_DIR`）、G 的论文（`LEGACY_RESEARCH_DIR`
#: 这一格就是 `manuscripts/G/`；它同时是 D 研究稿"改前误写"的旧落点，但作为 G 自己的
#: 角色目录照常扫）。`reports/` 不在表里：它已退役，只由 :func:`_legacy_report_files`
#: 点名（旧布局，不再支持），不参与正常扫描。
#:
#: 为什么要从表派生而不是写死字符串：报告面与手稿族是同一条"正文按角色分目录"的链；
#: 两边各写一份目录表，改一边就会静默漏扫另一边（本读口曾写死已退役的 `reports/`，
#: 而判据夹具已按 `manuscripts/<角色>/` 落稿 —— 那条红就是两边不同口径）。
REPORT_SCAN_DIRS: tuple[str, ...] = tuple(dict.fromkeys(
    (*MFAM.MANUSCRIPT_DIRS, MFAM.RESEARCH_DIR, MFAM.LEGACY_RESEARCH_DIR)))

#: 退役目录（`reports/`）的 finding 码：旧布局只点名，不读内容。
CODE_REPORT_LEGACY = "report_legacy_layout"

#: 报告面里"引到某一行某一格"的记号：`前缀:编号.字段名`（如 `exp:000000.counterexample`）。
#:
#: 为什么不复用 `T.find_citations`：那一格的代号字符集里没有点
#: （`[A-Za-z0-9][A-Za-z0-9_\-]*`），读到 `exp:000000.certificate` 会在点前停住 ——
#: 字段那一段根本不在它的射程里。两件事、两条判据："这一行在不在"归它那一族，
#: "这一格在不在"归这里。代号用 `schema.ID_OR_LEGACY_PATTERN`：编号宽度是
#: `schema.ID_DIGITS` 一处的定义，这里只负责"看起来像别人写下的号"。
_FIELD_REF_RE = re.compile(
    r"(?<![\w:/])([A-Za-z][A-Za-z0-9_]*):(" + S.ID_OR_LEGACY_PATTERN + r")"
    r"\.([A-Za-z_][A-Za-z0-9_]*)"
)


def _legacy_reports_root() -> str:
    """退役目录名（`reports/`）的唯一真身：`wellformed.layout.REPORTS_DIR`。

    本文件不写这个字面量：旧布局的判词（`UNSUPPORTED` / `CODE_REPORTS_RETIRED`）都在
    `wellformed.layout` 那一层，读口只借它的名字来点名，不另立一份口径。函数内 import
    是为了不在 `verify` 的模块级把 `wellformed` 整包（它连着 closing）拉进来。
    """
    from .wellformed.layout import REPORTS_DIR
    return REPORTS_DIR


def _legacy_report_files(root: Path) -> list[Path]:
    """`reports/` 下现存的 markdown（旧布局：只点名，不读内容）。"""
    legacy_dir = root / _legacy_reports_root()
    return (sorted(p for p in legacy_dir.glob("*.md") if p.is_file())
            if legacy_dir.is_dir() else [])


def _check_14(rep, store) -> None:
    """`verify_all` 的第 14 段：报告面里的字段级引用必须落在真有的键上。

    守的是一类"看着可复核、实际查不到"的引用：报告里写 `exp:000000.<某一格>`，而那一行里没有这个键（名字写错、或写的是上一版的字段）—— 读者顺着它什么也找不到，而这条引用看上去仍然成立，比不引更坏。
    为什么要有这一格，而不是只在提示词/手册里写一句"引之前先看清那一行有哪些键"：那句话是纪律（靠作者记得），这一格是判据（机器每次都读一遍）；纪律告诉作者该怎么做，判据在作者忘掉时说话。
    【立这一格的直接由头】纪律说"引之前先看清那一行有哪些键"，这一格在作者忘掉时说话 ——
    它不是为某一次具体的误判立的，是为"引用一个不存在的落点"这一类立的。
    为什么报 warning 而不是 error（与 `dangling_citation` 的分界）：`documents` 里的 `citations` 是声明过的引用（作者填了那个字段就是声明"这是引用"）；而这里扫的是自由 markdown —— 作者也可能在描述某一格的缺失。把"提到"折成"引错"会冤枉人，本格的用处是让人看见，不是阻断收工。写入期的硬条件仍在 `Experiment.validate` 那一层（`result=refutes` 必须有反例）。
    三态口径（同 `checked` 其余各键）：工作区没有 `manuscripts/<角色>/*.md` ⇒ 不写这个键（不适用，不是"查过、干净"）；有、读得出来 ⇒ 写整数；有、读不出来 ⇒ 写 `None` 并报一条 warning（没查成）。旧布局 `reports/` 不参与本格：它的文件单列成 `report_legacy_layout` 的点名，不读、不计数。
    """
    root = Path(getattr(store, "root", ".") or ".")
    legacy_root = _legacy_reports_root()
    legacy_files = _legacy_report_files(root)
    files: list[Path] = []
    for rel_dir in REPORT_SCAN_DIRS:
        d = root / rel_dir
        if d.is_dir():
            files.extend(sorted(p for p in d.glob("*.md") if p.is_file()))
    if not files and not legacy_files:
        return

    for legacy_path in legacy_files:
        rel = legacy_path.relative_to(root).as_posix()
        rep.issues.append(Issue(
            "warning", legacy_root, rel, CODE_REPORT_LEGACY,
            f"{rel} 是旧布局（不再支持）：`{legacy_root}/` 已退役，本格只点名、不读它的内容"
            f" ⇒ 报告/手稿正文请挪到 `{MFAM.MANUSCRIPT_ROOT}/<角色>/`"
            f"（D 的研究稿是 `{MFAM.RESEARCH_DIR}/`）。",
        ))
    if not files:
        return

    scanned = 0
    unreadable = 0
    # 表 → {号: 行}。按需建、按表缓存：一份报告引几十条时不必逐条重读盘。
    id_index: dict[str, dict[str, dict]] = {}
    for report_path in files:
        rel = report_path.relative_to(root).as_posix()
        try:
            text = report_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            unreadable += 1
            rep.issues.append(Issue(
                "warning", MFAM.MANUSCRIPT_ROOT, rel, "report_unreadable",
                f"{rel} 读不出来（{type(exc).__name__}: {exc}）⇒ 这一份报告的字段级引用"
                "**一处都没核**。这是「没查成」，不是「查过、没问题」。",
            ))
            continue
        for m in _FIELD_REF_RE.finditer(text):
            prefix, code, field = m.group(1), m.group(2), m.group(3)
            table = S.citation_prefix_table(prefix)   # 认不认这个前缀，只有那一处说了算
            if table is None:
                continue      # 不认识的记号不归本格管（`textutil.find_citations` 同一口径）
            if table not in id_index:
                id_field = str((S.TABLES.get(table) or {}).get("id_field") or "id")
                id_index[table] = {str(r.get(id_field) or ""): r for r in store.rows(table)}
            scanned += 1
            row = id_index[table].get(code)
            if row is None:
                rep.issues.append(Issue(
                    "warning", MFAM.MANUSCRIPT_ROOT, rel, "report_ref_dangling",
                    f"{rel} 里引了 `{m.group(0)}`，而 `{table}` 里没有号 {code} 这一行 "
                    "⇒ 这条引用悬空（读者顺着它找不到任何东西）",
                ))
                continue
            if field in row:
                continue
            rep.issues.append(Issue(
                "warning", MFAM.MANUSCRIPT_ROOT, rel, "report_field_ref_missing",
                f"{rel} 里引了 `{m.group(0)}`，而 `{table}` 里 {code} 那一行**没有 "
                f"`{field}` 这个键**（那一行有的是：{sorted(row)}）⇒ "
                "引一个不存在的落点比不引更坏：它看起来是可复核的。"
                "要么改引真有的一格，要么把这句话写成散文。",
            ))
    # `None` = 有报告、但一份都没读成 ⇒ 没查成；整数 = 扫过几处字段级引用。
    rep.checked["report_field_refs"] = None if (unreadable and not scanned) else scanned


def verify_all(
    store: Store,
    *,
    deep: bool = False,
    extract_text: Any = None,
    quote_widen: int = 1,
    allow_fulltext_quote_fallback: bool = False,
) -> VerifyReport:
    """校验全局不变量。

    `quote_widen` / `allow_fulltext_quote_fallback` 必须与 agent_b 用的一致，
    否则 `--deep` 会按一套比写入时更严的规则重算，把"写入时合规"的引文报成
    `quote_not_found` —— 那是假报警，比不校验更糟，因为它会训练人忽略告警。
    调用方（CLI）负责从同一份配置里取这两个值。
    """
    rep = VerifyReport(deep=deep)

    con_by_id, concepts, lit_by_id, literature, rel_by_id, relations, requests = _check_1(rep, store)
    _check_2(rep, lit_by_id, literature, requests, store)
    _check_3(rep, con_by_id, lit_by_id, rel_by_id, relations)
    questions, req_ids = _check_4(rep, con_by_id, concepts, lit_by_id, rel_by_id, relations, requests, store)
    dependencies, doc_by_id, documents, eval_by_id, exp_by_id, experiments, findings = _check_5(rep, lit_by_id, questions, store)
    _check_6(rep, dependencies, documents, exp_by_id, experiments)
    # `E1/R-03`（方案 A）：`stmt:` 与其余几档同权 ⇒ 这里也要把命题表交给第 7 段，
    # 否则 `elif kind == "stmt"` 那条分支拿到的是未定义的名字（导入期不会红、运行期才炸）。
    # 索引的构造只有一处（查口 `index_by_id`）。
    stmt_by_id = SL.index_by_id(store.rows("statements"))
    rejected_by_id = _check_7(rep, dependencies, doc_by_id, documents, eval_by_id, exp_by_id, lit_by_id, rel_by_id, relations,
                              stmt_by_id)
    _check_8(rep, doc_by_id, findings, questions, rejected_by_id, store)
    _check_9(rep, documents, questions, req_ids, store)
    _check_10(rep, allow_fulltext_quote_fallback, deep, extract_text, lit_by_id, quote_widen, relations, store)
    closed_dep_exps, doc_by_id, exp_by_id = _check_11(rep, documents, store)
    _check_12(rep, closed_dep_exps, doc_by_id, exp_by_id, lit_by_id, store)
    _check_13(rep, store)
    _check_14(rep, store)
    # 未处理文献的可执行读数（同一份实现也给 M 的 `conductor.state` / `conductor.closing`）：
    # 它回答"还剩几篇等着 B、哪几篇已经动过手"，是 `lit_not_processed` 降 warning 之后
    # 保留可见性的那一半 —— 判据变宽了，读数必须变得更有用。
    rep.unprocessed_literature = LR.unprocessed_literature_from_rows(literature, relations)
    rep.checked["unprocessed_literature"] = rep.unprocessed_literature.get("count")
    return rep


def _safe_int(value: Any, default: int = 0) -> int:
    """会计数/校验用的安全 int（子代理 store #6/#15）。

    `verify_all` 会对已经被判 schema_invalid 的行继续取数；那些字段可能是 `"abc"`、
    `"one"`，裸 `int()` 就把"审计发现坏行"变成"审计自己崩了"。
    """
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
