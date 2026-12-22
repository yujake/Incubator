"""表 CRUD 工具（A/B/C/D 共用的数据面原子动作）。

## 为什么这些工具长这样
形状由 `base.py` 定（名字 / JSON Schema / 副作用声明 / 结构化返回），本模块只负责
把形状接上真实数据。三条硬规矩：
1. 写操作一律走 `store.tx(...)`，并显式声明要碰的每一张表 —— 包括 `counters`
   （`alloc_id` 在事务内改它，没声明就会 `StoreError`）。`Tx.rows()` 只允许读已声明的
   表，所以"声明"实际就是"这次操作依赖哪些表的一致性"，漏声明会在运行时报错，而不是
   悄悄读到脏数据。
2. 读操作不加锁：`store.rows()` 是无锁快照，只用于展示/统计。C 的分析任务会对同一批
   数据反复组合查询；每次只读都抢排他锁，就会把 A/B 的写入挡在外面。写工具独占锁、
   读工具无锁 —— 这个分工是刻意的。
3. 业务性失败返回 `fail(...)`，不抛异常："名字重复""被关系引用所以不能删""字段拼错"
   都不是环境故障，而是调用方需要看到并纠正的信息。抛异常会打断智能体的循环，而它
   恰恰是唯一能修好这个错误的一方。

## 派生字段：为什么工具要顺手补
`relations.concept_group_key` / `quote_normalized` / `dedup_key` 是纯派生字段（写入
路径见 `agent_b/` 的登记路径）。`verify` 会用
`textutil.concept_group_key(concept_ids)` 独立复算并比对，不一致就是
`stale_group_key`（错误级）—— 建行不补就会造出"结构合法但 verify 报错"的行。所以
create 时字段为空就补，update 时依赖变了且调用方没显式给就重算；调用方显式给的值永远
优先（"给定字段被悄悄改写"比缺字段更难排查）。
"""

from __future__ import annotations

import dataclasses
import difflib
import types
import typing
from dataclasses import dataclass, replace
from functools import partial
from typing import Any, Callable, Iterable, Mapping, Sequence

from .. import dedup as _dedup
from .. import identity as _IDENT
from .. import rowscope as _RS
from .. import schema as S
from .. import statementabandon as _SA
from .. import store as _store_mod
from .. import textutil as _text
from ..interactions import IdSpaceExhausted, next_prefixed_id
from ..store import IdExhausted, Store, StoreError, Tx
from .base import ToolError, ToolRegistry, ToolResult, ToolSpec, fail, ok, tool

#: 各表的表名（从 schema 反射，不手抄）。
ALL_TABLES: tuple[str, ...] = tuple(S.TABLES)

#: 按 DESIGN-TOOLS.md §1.1，表与文件的 CRUD 对 A/B/C/D 全部开放。
TOOL_ROLES: tuple[str, ...] = ("A", "B", "C", "D")

#: 通用表写口整组不给的角色（2026-11-28，FIXCONN-7）。
#:
#: 依据是审计 `temp/audit-cross/tools_matrix.md` 那 7 件 ✗ 里属于 L 的三行
#: （`table.create` / `table.update` / `table.delete` 记为「L 的写集只有 experiments；
#: `#3` 边界说不许动台账」）与 `specs/l.py::SPEC.write_set ==
#: frozenset({"experiments"})`：L 落的唯一一行由 `formal.record` 经它自己的写口落
#: （现跑检查器 → 对账 → 盖归属），通用写口既不跑检查器也不对账。
#:
#: 这条与 `NO_GENERIC_FS_WRITE_ROLES`（`fs_tools`）是同一件事的两半：L 的写面 =
#: `formal.formalize`（盘上）+ `formal.record`（台账）。读口
#: （`table.list` / `get` / `count` / `schema` / `search`）**不动** —— 反真空：
#: L 仍要读台账才知道 `statement_id` 指向哪一条。
#:
#: 与 `table_tools` 里 FIXCROSS 那道 `_formal_evidence_refusal`（`experiments` 的
#: `method="formal"` 一律受控拒）的关系：那一道判**载荷**、对所有角色生效；这一条判
#: **面**、只对 L。两条互不替代 —— 前者挡的是"别人替 L 伪造"，后者挡的是"L 自己走
#: 通用写口"。两层同时在场时先说话的是面（`unknown_tool` 那一档在调用之前）。
NO_GENERIC_TABLE_WRITE_ROLES: tuple[str, ...] = ("L",)

#: `table.list` / `table.search` 的 limit 边界。上限 500 是防"一次把整表灌进上下文"：
#: 工具层的读者是 LLM，返回 1 万行对它是纯噪声（还会顶掉真正有用的内容）。
LIST_LIMIT_MIN, LIST_LIMIT_MAX, LIST_LIMIT_DEFAULT = 1, 500, 50
SEARCH_LIMIT_MIN, SEARCH_LIMIT_MAX, SEARCH_LIMIT_DEFAULT = 1, 500, 50

#: 建行前的"探针 ID"里那几位数字的取值（当前宽度下全 9）。见 `_probe_id`。
_PROBE_ID = "9" * S.ID_DIGITS


@dataclass(frozen=True)
class TableContext:
    """工具执行所需的共享状态。注册时一次性绑定，handler 本身因此保持无状态。"""

    store: Store
    #: 写进 events.jsonl 的 actor，用于审计"这行是谁改的"。
    actor: str = "tool"


# ---------------------------------------------------------------- 通用小工具


def _spec_of(table: str) -> dict:
    if table not in S.TABLES:
        retired = S.retired_table(table)
        if retired is not None:
            # 退役表：不是"表名写错了"，是"这张表不许再写" —— 拒信要说清是哪一种，
            # 否则模型会按"未知表"那条路去猜表名（`eval_results` 明明是它认识的名字）。
            raise ToolError(
                f"表 {table!r} 已退役（{retired.get('retired_at') or ''}）："
                f"{retired.get('why') or ''}。表工具读不了也写不了它。"
                f"{retired.get('how') or ''}"
            )
        raise ToolError(f"未知表名 {table!r}；可用：{list(ALL_TABLES)}")
    return S.TABLES[table]


def _fields_of(table: str) -> list[dataclasses.Field]:
    return list(dataclasses.fields(_spec_of(table)["row"]))


def _field_names(table: str) -> set[str]:
    return {f.name for f in _fields_of(table)}


def _has_field(table: str, name: str) -> bool:
    return name in _field_names(table)


def _rows(ctx: TableContext, table: str, *,
          raw_out: list[dict] | None = None) -> list[dict]:
    """无锁快照读。

    只读工具用它是对的（理由见模块 docstring），但它拿到的是某一瞬间的副本：
    读出来的行不能再 upsert 回去，否则会覆盖别人在这期间的修改。

    `tasks` 是唯一带角色过滤的一张表（业主 2026-10-24 裁定「普通代理能追一层，
    M能想追几层追几层」）：通用读口不许把全表交给非主控角色，否则
    `table.list("tasks")` 就是那条"想追几层追几层"的绕过路径。过滤口径见
    `_visible_tasks`（本文件），全树那一半在 `conductor.watch`（只有 M 拿得到）。

    ## 行级归属（K11，2026-11-19）
    从本批起，**有归属的表**（`rowscope.OWNED_TABLES`：`experiments` / `documents`）
    也按调用者收窄：同一角色的另一个实例读不到我这一行（口径与理由见 `rowscope`
    的模块 docstring —— 判据本体在那里，这里只调用，不另写一份）。别的角色照旧
    整表读得到：证据要能从 E 流到 V / B / G，那不是「泄露」，是这条流水线的设计。
    """
    _spec_of(table)  # 提前校验表名，给出比 KeyError 更清楚的错误
    rows = ctx.store.rows(table)
    if raw_out is not None:
        # 收窄**之前**的那一份快照（同一个 `rows` 对象）：`table.list` 要靠
        # 「盘上几行 − 可见面几行」算出 `hidden_by_scope`，而两份读数必须来自同一
        # 瞬间 —— 事后再读一次表，中间有人写了一行，那个差就不是"被收窄掉的行"了。
        # 只给需要它的读口传（`table.list` / `table.count` / `table.search`）。
        raw_out.extend(rows)
    if table == "tasks":
        role, me = _caller_role(), _caller_task_id()
        # 实例标签只解析一次（`_caller_instance` 会读台账 + 名册）：逐行解析会把一次
        # 解析放大成 N 次。读不到 ⇒ 空串 ⇒ 板项的实例档不成立（父台账号那一档照旧）。
        # M 不看地址（`_visible_tasks` 对它是全表）⇒ 省掉那一次台账 + 名册读。
        instance = ("" if role == S.CONDUCTOR_ROLE
                    else _caller_instance(ctx.store, role=role, me=me))
        return _visible_tasks(rows, role=role, task_id=me, instance=instance)
    if _RS.owned(table):
        who = _RS.caller(ctx.store)
        return _RS.scope_rows(table, rows, role=who["role"], task_id=who["task_id"],
                              instance=who["instance"], code=who.get("code") or "",
                              store=ctx.store)
    return rows


def _row_scope_reading(table: str) -> str:
    """读侧收窄的读数（进 `meta.row_scope`）：有归属的表才写，别的表返回空串。"""
    if not _RS.owned(table):
        return ""
    # 这里只生说明文字，不需要实例码；`_rows` 那一侧才把 code 传给判据。
    who = _RS.caller(None)
    mine = who["role"] in _RS.producers(table)
    if not mine:
        return "workspace（别的角色读这张表的全部行：证据是公共的；写权仍按归属判）"
    who_label = who["instance"] or who["task_id"] or "（没有身份 ⇒ 只看得到角色级老行）"
    return f"own-instance（{who_label} 这一支笔的行 + 角色级老行）"


# ---------------------------------------------------------------- `tasks` 的收窄三态
#
#: `tasks` 读侧收窄的三态（进 `meta.row_scope`，**取值就是这三个 token**）。
#:
#: 为什么 `tasks` 需要这一格，而 `experiments` / `documents` 只需要一句文案：
#: 后两张表对"别的角色"是整表可读的（`_row_scope_reading` 的 `workspace`），收窄只发生在
#: "同一个角色的另一个实例"这一档，读的人至少知道自己是哪个角色。`tasks` 的收窄是
#: **对整个非 M 角色面**成立的（`_visible_tasks`），而返回里改前只有 `rows` / `total`：
#: `rows=0 / total=0` 既可能是"表里真的没有行"，也可能是"行全在我的可见面之外" ——
#: 读的人只能猜。今天这三态加 `hidden_by_scope`（见 `_tasks_scope_meta`）把两件事分开。
#:
#: 取值刻意是**裸 token**（不带括号文案）：判据要按等号读它，文案另放
#: `meta.row_scope_detail`（要点名依据，又要能被机器判，这两件事必须分开）。
#: `experiments` / `documents` 的旧文案（`_row_scope_reading`）逐字不动 —— 那是既成契约，
#: 本批只给 `tasks` 补这一格，不顺手动别人的口径。
ROW_SCOPE_WORKSPACE = "workspace"
ROW_SCOPE_VISIBLE_OWN = "visible-own"
ROW_SCOPE_UNKNOWN = "unknown"

#: `workspace` 那一档的 detail：`tasks` 上只有主控 M 是"直通"（`_visible_tasks` 对它是全表）。
_ROW_SCOPE_WORKSPACE_DETAIL = (
    "主控 M：看得见整张 `tasks`（`_visible_tasks` 对 M 不过滤）⇒ 一行都没藏")

#: `visible-own` 那一档的四档依据（`row_scope_detail` 的前半句，实例标签另拼）。
#: 与 `_is_visible_task_row` 逐条对应：写在这里只是措辞，判据仍只有那一处。
_ROW_SCOPE_VISIBLE_OWN_BASIS = (
    "自己那一行 + 直接下级（`parent_task_id` = 我且 `kind` 为空的实例行）"
    "+ 我的父那一行 + 开给我的板项（`parent_task_id` = 我，或 `instance` = 我的实例标签）")

#: 身份判不了（非 M 而没有台账号）时的 detail：这是"没查成"，不是"表里没有行"。
_ROW_SCOPE_UNKNOWN_IDENTITY_DETAIL = (
    "判不了：这一次调用没有台账号（身份解析失败）⇒ `tasks` 的收窄可见面算不出来，"
    "本次没查成（不按全表兜底）。补上台账号再读；看直接下级用 `trace.children`")

#: 表读不到时的 detail：同上，但缺的是那张表本身。
_ROW_SCOPE_UNKNOWN_TABLE_DETAIL = (
    "判不了：`tasks` 台账读不成（表文件坏了 / 读不动）⇒ 收窄可见面算不出来，"
    "不是「表里没有行」")

#: `_tasks_scope_meta` 的 `target` 缺省值：没给目标行 ⇒ 走「整表被收窄掉几行」的聚合口径
#: （`table.list` / `table.count` / `table.search` 用这一档）。
#: 刻意不用 `None` 当缺省值：`None` 在这里是一种**读数**（`table.get` 的「目标行不在盘上」），
#: 与「这个读口不问某一行」必须分得开 —— 两者折成同一个值，`table.get` 的 0 就会与
#: `table.list` 的聚合差混在一起，而那正是本批要分开的东西。
_NO_TARGET: Any = object()

#: `table.get` 的 `meta.why`：把三态读数翻成一句人话（读数本身仍只由 `_tasks_scope_meta`
#: 一处产生；这里只做措辞，不另立判据）。
#:
#: 为什么单行读口需要这句话：`found=false` 只回答"你拿不到"，回答不了"为什么拿不到"。
#: 同一句话在 `table.list` 上不存在，因为那里的 `hidden_by_scope` 是条数（"你被藏了 N 行"），
#: 读者自己就能看出方向；到了 `get` 上它只有 1 / 0，没有这句话时 1 与 0 的差别要靠猜。
_TASKS_GET_HIDDEN_WHY = (
    "存在但不在你的可见面（自己/直接下级/父/开给我的板项）")
_TASKS_GET_ABSENT_WHY = (
    "盘上没有这个号（不是被收窄掉：收窄后的可见面里也不会有它）")
_TASKS_GET_UNKNOWN_WHY = (
    "判不了（身份或台账读不成）⇒ 本次没查成，不能按「没有这一行」处置")


def _tasks_get_why(scope: str, hidden: int | None) -> str:
    """`table.get` 的 `meta.why`：按三态读数选一句话（三档一一对应，没有第四种说法）。"""
    if scope == ROW_SCOPE_WORKSPACE:
        return "主控 M 直通整张 `tasks`（`_visible_tasks` 对 M 不过滤）⇒ 盘上没有这个号"
    if scope == ROW_SCOPE_UNKNOWN or hidden is None:
        return _TASKS_GET_UNKNOWN_WHY
    return _TASKS_GET_HIDDEN_WHY if hidden else _TASKS_GET_ABSENT_WHY



def _build_row(table: str, raw: Mapping[str, Any]) -> tuple[Any, dict]:
    """把 dict 规范化成 (行对象, 待落盘的整行)。任何问题抛 `ToolError`。

    - 未知字段直接拒绝：`S.row_from_dict` 会静默忽略未知键，于是一个拼错的字段名
      会表现为"我明明写了却没生效"。宁可在这里炸，也不要让智能体去猜。
      （以 `_` 开头的是诊断字段，如 `agent_a` 写的 `_keys`，允许保留。）
    - 保留 schema 之外的诊断字段：`store.rebuild()` 是刻意保留它们的
      （见其合并逻辑），工具若只写 `obj.to_dict()` 就会在一行 update 之后
      把 `_keys` / `_quote_check` 悄悄抹掉 —— 两条写入路径的行为必须一致。
    """
    cls = _spec_of(table)["row"]
    known = {f.name for f in dataclasses.fields(cls)}
    unknown = sorted(str(k) for k in raw if k not in known and not str(k).startswith("_"))
    if unknown:
        raise ToolError(f"{table} 没有字段 {unknown}；可用字段：{sorted(known)}")

    try:
        obj = S.row_from_dict(table, dict(raw))
    except TypeError as e:
        # 缺必填字段时 dataclass 抛的是 TypeError，不是 ValueError
        raise ToolError(f"{table} 缺少必填字段（{e}）") from e
    except ValueError as e:
        # 2026-10-17（子代理 tools 根因 B）：`schema.PageRange.__post_init__` 抛的是
        # 「ValueError」（"页码必须 >= 1" / "start 不能大于 end"），原来只捕 TypeError
        # ⇒ 本该是 `validation` 的可读拒绝，被 `call` 兜成 "库内部出错"（`kind=unexpected`）。
        raise ToolError(f"{table} 行校验失败：{e}") from e
    try:
        obj.validate()
    except ValueError as e:
        raise ToolError(f"{table} 行校验失败：{e}") from e

    canonical = obj.to_dict()
    extra = {k: v for k, v in raw.items() if k not in canonical}
    return obj, {**extra, **canonical}


def _jsonable_default(value: Any) -> Any:
    """把反射出来的默认值转成"能落进 JSON"的形态。
    ## 为什么必须有这一级（2026-10-13 真机，`p9-t1-nolean` 的三跳那一趟）
    `statements.page_range` / `dependencies.page_range` 的默认值是一个 「`PageRange`实例」，而 
    `table.schema`（不带 `table` ⇒ 反射全部表）原先把它原样塞进返回里。后果不是"少看一眼结构"，而是「这一趟循环在落产出时崩」：子代理 B 被二级唤起
    做 `register_statement`，它第一步读了 `table.schema`，随后这一趟在记步/落产出时`json.dumps` 抛 
    `TypeError: Object of type PageRange is not JSON serializable`⇒ 整趟以 `failed` 收场（实测
    t-0020 / t-0021 / t-0024 三条全废）。
    口径：「只读工具的返回必须能被如实记录」 —— 记录不了就等于这一趟没有产出（"我查了"落不到盘上）。所以这里按对象自己的 `to_dict()`（schema 的行对象都
    有一份）→ `dataclasses.asdict` → 递归容器 的顺序降级；最后一档兜底成字符串，宁可让那一格读起来粗糙，也不许让一个只读工具的返回把整趟运行弄崩。
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        try:
            return _jsonable_default(to_dict())
        except Exception:  # noqa: BLE001 —— 转不动就走下面的降级，不许在这里抛
            pass
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _jsonable_default(dataclasses.asdict(value))
    if isinstance(value, (list, tuple, set)):
        return [_jsonable_default(v) for v in value]
    if isinstance(value, Mapping):
        return {str(k): _jsonable_default(v) for k, v in value.items()}
    return str(value)


def _probe_id(table: str) -> str:
    """建行前用来"预演校验"的占位 ID（按这张表自己的 ID 契约造）。
    为什么需要预演：4 位 ID 是 `alloc_id` 在事务内发出去的，而只要发过号，计数器就已经脏了 —— 哪怕这行随后校验失败、什么都没落盘，号也收不回来，表现为 
    `verify` 的 `id_gap` 警告。所以先用一个合法占位 ID 把"字段/取值有没有问题"查一遍，只有真到了发号那一步才进入事务。
    ## 占位 ID 必须满足"这张表自己的 ID 契约"（`P-17`）
    `schema` 的过程记录契约是 `<前缀>-NNNN`（`PROCESS_ID_PREFIXES`：`search_requests` = `r`、
    `reprocess_requests` = `p`、`tasks` = `t`），而实体表用的是裸 4 位。此前这里对所有表都返回裸 `"9999"`，于是
    `schema` 把 `require_process_id` 接进 `SearchRequest.validate` 之后，
    `table.create(table="search_requests")` 在预演那一步就被自己的校验拒掉（实测原文：
    `search_requests 行校验失败：request 的过程记录 ID 必须是「前缀 'r' + 连接号 + 恰好 4 位数字」（如 r-0001），收到 '9999'`），
    连事务都进不去 —— 建行功能整个失效。占位值因此不能写死一种形态，而要从 `schema` 的声明面读前缀：前缀只有一处定义，这里不另抄一份。
    """
    prefix = S.PROCESS_ID_PREFIXES.get(_spec_of(table)["id_kind"])
    return f"{prefix}-{_PROBE_ID}" if prefix else _PROBE_ID


def _touch_timestamps(table: str, data: dict, *, create: bool, patch: Mapping[str, Any] | None = None) -> None:
    """按需补 `created_at` / `updated_at`。

    这两个字段在 schema 里默认是空串，调用方不填就会永远空着（下游按时间排序会莫名奇妙）。
    规则刻意保守：只在字段存在、且调用方没给值时才写，绝不覆盖显式给的值。
    """
    now = S.now_iso()
    if create:
        if _has_field(table, "created_at") and not data.get("created_at"):
            data["created_at"] = now
        if _has_field(table, "updated_at") and not data.get("updated_at"):
            data["updated_at"] = now
        return
    # 更新：只有"改了这一行却不动 updated_at"才是 bug（调用方显式指定则尊重它）
    if _has_field(table, "updated_at") and (patch is None or "updated_at" not in patch):
        data["updated_at"] = now


def _fill_derived(table: str, data: dict, *, create: bool, patch: Mapping[str, Any] | None = None) -> None:
    """补齐 `relations` 的派生字段（只在"缺"或"依赖变了"时补，理由见模块 docstring）。"""
    if table != "relations":
        return
    p = patch or {}
    if create or not data.get("concept_group_key"):
        data["concept_group_key"] = _text.concept_group_key(data.get("concept_ids") or [])
    elif "concept_ids" in p and "concept_group_key" not in p:
        data["concept_group_key"] = _text.concept_group_key(data.get("concept_ids") or [])

    depends_on_quote = create or "quote" in p
    if (create or "quote_normalized" not in p) and (depends_on_quote or not data.get("quote_normalized")):
        data["quote_normalized"] = _text.normalize_for_quote(data.get("quote") or "")
    if (create or "dedup_key" not in p) and (depends_on_quote or "concept_ids" in p or not data.get("dedup_key")):
        data["dedup_key"] = _dedup.relation_dedup_key(data.get("concept_group_key", ""), data.get("quote") or "")


# ------------------------------------- `relations` 的引文回验接线（写侧断言）
#
# 判据本体只有一份：`quoteevidence.enforce_quote_evidence`（D1 写侧断言）。这一节
# 只做两件本文件才有资格做的事：
#   ① 把这一行指的文献全文端到判据面前（路怎么解析、文本怎么抽都复用既有实现）；
#   ② 按判据返回的那四档（keep / mismatch / downgrade / refuse）分派到写口 ——
#      keep/mismatch/downgrade 把判据算出来的四栏并进这一笔（降档要写 reason，
#      读数进 `meta.quote_evidence`，不许静默），refuse 整笔不写。
#
# 为什么必须接在这里：真机 lp-ball-14 的 6 条关系（rel:000003–000008）是经
# `table.create` / `table.update` 写的，而这两条通用写口此前不跑 `quoteverify`
# ⇒ `quote_verified=true` 与"算得出 quote_span"在盘上是两件互不相干的事，
# 收工门只能靠 B 逐行如实降档变绿。

#: `relations` 上属于"引文回验"的那几栏（字段名与那张表逐字一致）。
_QUOTE_FIELDS: tuple[str, ...] = (
    "quote_verified", "quote_mode", "quote_span", "quote_call_sha256", "quote_reason",
)

#: 一次 `table.update` 的 patch 里出现这些键 = 这一笔在动"引文已核过"的断言
#: （只改 `quote_reason` 不算：理由不构成新的断言，见 `enforce_quote_evidence`）。
_QUOTE_ASSERT_KEYS: tuple[str, ...] = (
    "quote_verified", "quote_mode", "quote_span", "quote_call_sha256",
)


def _quote_doc_for_lit(ctx: TableContext, lit_id: str) -> tuple[Any, str]:
    """把 `relations.lit_id` 指的那一篇取成可回验的文档视图；取不到 ⇒ `(None, 为什么)`。

    只负责"把材料端到判据面前"，不判任何一句话：路径解析用
    `litread.resolve_literature_path`（与 B 的抽取同一套两基准口径），文本抽取用
    `extract.extract_text`（与 B 的 `run_once` 同一份实现）。取不到全文不是异常，
    是这一笔"没有可比的全文" —— 由判据降档并写清原因，而不是把写口打挂。
    """
    if not lit_id:
        return None, "这一行没有 lit_id（指不出这条例子的来源文献）"
    store = getattr(ctx, "store", None)
    if store is None:
        return None, "工具没有装配 store，取不到文献全文"
    try:
        row = next((r for r in store.rows("literature")
                    if str(r.get("lit_id") or "") == str(lit_id)), None)
    except Exception as exc:  # noqa: BLE001 - 文献表读不出来 = 这一笔没有可比的全文
        return None, f"literature 读不出来（{type(exc).__name__}: {exc}）"
    if row is None:
        return None, f"literature 里没有 lit_id={lit_id}（来源不在册）"
    rel = str(row.get("path") or "").strip()
    if not rel:
        return None, f"lit:{lit_id} 没有本地全文（path 为空）"
    from .. import litread as _LR
    resolved = _LR.resolve_literature_path(store.root, store.library, rel)
    if resolved.path is None:
        return None, f"lit:{lit_id} 的全文不在盘上（{resolved.reason or rel}）"
    from ..extract import extract_text as _extract_text
    try:
        doc = _extract_text(resolved.path)
    except Exception as exc:  # noqa: BLE001 - 抽不出来 = 这一笔没有可比的全文，走降档
        return None, (f"lit:{lit_id} 的全文抽不出来（{type(exc).__name__}: {exc}）")
    return doc, ""


def _quote_evidence_on_relations_write(
        ctx: TableContext, *, table: str, data: dict) -> tuple[ToolResult | None, dict]:
    """`relations` 落盘前的引文回验；返回 `(受控拒或 None, 本次读数)`。

    只在这一行在断言"引文已核过"（`quote_verified is True`）时才跑：`False` 是
    "查过、不一致"，`None` 是"还没查"，两者都不是断言，判据也不改它们（三态纪律）。
    这一笔算出来的四栏会写回 `data`；`refuse` 那一档返回受控拒（整笔不写）。
    """
    if table != "relations" or data.get("quote_verified") is not True:
        return None, {}
    lit_id = str(data.get("lit_id") or "")
    doc, problem = _quote_doc_for_lit(ctx, lit_id)
    page_range = data.get("page_range")
    hint = 0
    if isinstance(page_range, Mapping):
        try:
            hint = int(page_range.get("start") or 0)
        except (TypeError, ValueError):
            hint = 0
    from .. import quoteevidence as _QE
    fixed, reading = _QE.enforce_quote_evidence(
        {key: data.get(key) for key in _QUOTE_FIELDS},
        quote=str(data.get("quote") or ""), doc=doc, page_range=page_range,
        field=f"relations.quote（lit:{lit_id or '未给'}）", doc_problem=problem,
        hint_page=hint)
    if reading.get("ok") is False:
        return fail(
            f"relations 写口拒了这一笔：{str(reading.get('why') or '')}"
            "（判据是 `quoteevidence.enforce_quote_evidence` 四档里的 refuse："
            "这一笔说不出'核的是哪一段'，本行一个字节都没写）",
            table=table, kind="quote_evidence_refused",
            code=str(reading.get("code") or "quote_evidence_refused"),
            action=str(reading.get("action") or ""), quote_evidence=reading,
        ), reading
    for key in _QUOTE_FIELDS:
        data[key] = fixed.get(key)
    return None, reading


# ------------------------------------------------- `literature.path` 的写侧两格


def _normalize_literature_path(table: str, data: dict) -> bool:
    """剥掉 `literature.path` 上多余的 `library/` 前缀；`True` = 改动过（进 `meta.normalized`）。

    ## 为什么只剥一层、其余形状一个字节不碰（2026-11-05，M4 补写入闸）
    真机事故：B 用 `table.update` 把 `library/000001/…txt`（比库根多一层）原样写了进去，
    下游按 `library` 基准拼成 `library/library/000001/…` ⇒ `file_missing`（逐字证据与
    "注释承诺了一句它没做的事"写在 `schema.literature_path_problem` 的 docstring 里）。
    `library/` 只是把库根又写了一遍，剥掉它不改变任何语义，所以这一档归一化而不是拒
    —— 但改动必须回在 `meta.normalized` 上（"我改过你的输入"可查，不是静默改）。

    除此之外一个字节都不改，三条边界各有理由：
    - `downloads/x.pdf` 是另一个合法坐标系（`search_tools._lit_file` 认它：先 library、
      再 workspace）。猜它会改掉一条已经跑通的路径；
    - `../x` / 盘符 / 绝对路径是非法形状，交给 `schema` 的闸拒 —— 在这里"修"等于替调用方
      猜他想指哪个文件，而猜错的那条路没有任何下游会报错；
    - `library/library/x` 只剥一层 ⇒ 剩下的 `library/x` 仍被闸拒：不递归猜。
    """
    if table != "literature":
        return False
    rel = data.get("path")
    if not isinstance(rel, str) or not rel.startswith(S.LIT_PATH_PREFIX):
        return False
    rest = rel[len(S.LIT_PATH_PREFIX):]
    if not rest:
        # 只有 `library/` 本身：不是"多一层"，是空路径。别在这里造一个空串交给下游 ——
        # 空串在盘上同形于"没有 path"，而那个坑（`ok_without_path`）归 schema 的闸去拒。
        return False
    data["path"] = rest
    return True


def _literature_path_refusal(ctx: TableContext, *, table: str, rel: Any,
                             id: str | None = None) -> ToolResult | None:
    """`literature.path` 的落地判据（形状之外那一半：需要盘）。`None` = 放行。

    ## 为什么"文件不在"放行、"不是普通文件"拒（两条口径分开写清）
    - 文件不在是可修的状态：这一格本来就是三态（`None` = 没下到 / 有路径 = 声称有
      全文 / 文件真的在盘上），落地与否由审计期 `verify` 的 `file_missing` 与 B 的
      `last_mine_error` 点名（与 `relations.dangling_concept` 同一条口径：存在性不归写侧
      管）。写侧拒它会误伤"先写行、后补字节"的正路（A 的 backfill / `search.retry_pending`）。
    - 是目录 / 其它非普通文件不是状态，是形状：这一格的承诺就是"能取到正文"，而目录
      没有任何一个下游读得懂。这一档在写侧就拒。
    - 解析之后越出 `library/`（软链/`..` 绕过了 `schema` 那一层的形状判据）同样拒：
      `Store.library_path` 是防穿越的最后一道闸，这里只是把它提前到写侧说清楚。
    """
    if table != "literature" or not isinstance(rel, str) or not rel:
        return None
    store = getattr(ctx, "store", None)
    if store is None:
        # 没有工作区就没有盘可查。这不是"查过了没问题"，只是这一层不在场；工具装配处
        # （`register(reg, store=...)`）保证了拿得到 store 的调用方不会走到这里。
        return None
    try:
        ap = store.library_path(rel)
    except StoreError as e:
        # 「旧布局（不再支持）」要原样带出：它是口径，不是"越界"（越界有自己的措辞）。
        text = str(e)
        if "旧布局" in text:
            return fail(text, table=table, path=rel, kind="validation",
                        **({"id": id} if id is not None else {}))
        return fail(f"literature.path 解析越出 library/：{e}", table=table, path=rel,
                    kind="validation", **({"id": id} if id is not None else {}))
    if ap is not None and ap.exists() and not ap.is_file():
        what = "一个目录" if ap.is_dir() else "一个非普通文件"
        return fail(
            f"literature.path 指向的不是普通文件：{rel!r} 在盘上是{what}。"
            "这一格要写的是能取到正文的那份文件的相对路径（相对 library/，"
            "如 `000001/xxx.pdf`）。",
            table=table, path=rel, kind="validation",
            **({"id": id} if id is not None else {}),
        )
    return None


def _literature_summary_refusal(*, table: str, summary: Any,
                                op: str = "create") -> ToolResult | None:
    """`literature.summary` 的正文闸（复用 `search.register` 那一份实现）。`None` = 放行。

    ## 为什么这一格必须接（WRITERESIDUE ①）
    `store.direct_write_refusal("literature")` 是空串（`test_docgate2_two_side_doors_are_closed.py`
    明确它是放行的）⇒ 通用写口可以直写文献行。QUOTEWIRE 把正文闸接到了 `search.register`，
    却没接这条 —— 真机 `lp-ball-14` 的 5 行 `metadata_only` 就是 `table.update` 把带内容性
    断言的 summary 写进去的（`data/events.jsonl` 里 `note="tool:table.update"` 的 5 条，
    `download.fulltext=metadata_only`、summary 里带着 `定理` / `不等式` / `公式`）。

    ## 判据只有一份
    这里不判"哪些话算内容性断言"：整句交给 `search_tools._content_claim_refusal`
    （它自己调 `litavail.content_assertion`，受控码是 `litstage.CONTENT_CLAIM_WITHOUT_READ`），
    本函数只做两件事 —— 限定表名、把 `read_ok` 按这条写路的真实读数交进去。

    ## 为什么直写路的 `read_ok` 恒为 `False`
    这条口没有任何"读过正文"的机器证据（没有抽读回执、没有 `fs.read` 观察台账；
    `read_ok` 的真值只有候选链 `_registrar_from_candidate` 算得出来）。按三态纪律，
    不能把"不知道"冒充成"读过"：要写内容性断言就走去候选链（`lit.add` →
    `text.extract` → `fs.read` → `lit.admit`），否则 summary 只写题录性说明。

    ## 只在这一笔真的写 summary 时判
    `table.update` 只改 `processed` / `download` 时不碰这一闸 —— 存量行里的旧断言
    不归这一笔管（`table.create` 看它自己的载荷）。
    """
    if table != "literature":
        return None
    from . import search_tools as ST
    return ST._content_claim_refusal(str(summary or ""), read_ok=False,
                                     port=f"table.{op}")


def _literature_declaration_refusal(ctx: TableContext, *, table: str,
                                    data: Mapping[str, Any], op: str) -> ToolResult | None:
    """`table.create` 落到 `literature` 时的**用户声明闸**。`None` = 放行。

    ## 为什么这一格必须接（2026-11-21 DGWIDE ③）

    `store.direct_write_refusal("literature")` 是空串（`test_docgate2_two_side_doors_are_closed.py`
    明确它是放行的）⇒ 通用写口可以自己造一行文献，一次声明都不核。DGWIDE 取证：
    生产代码里没有任何模块用 `table.create(table="literature")` 造行（真机
    `lp-ball-12/14` 的 `events.jsonl` 里 `tool:table.create` 落在 `literature` 上 0 次；
    26 次 `tool:table.update` 全是对既有行的维护），而"这个口能造行"本身是模型可达的
    ⇒ 按业主裁定「只有用户点名的才可入库」，造行这一笔必须过与 `search.register`
    同一道判据（复用 `search_tools._declaration_refusal`，正文闸之后、预演校验之前）。

    ## 为什么造行这一半只接 `create`、而 `update` 只在写 `path` 时接（BOOKPORT ② 之后）

    `table.update` 不能造行（主键必须已存在，未知 id 走 `not_found`）；真机上它在
    `literature` 上的全部用法都是既有行的维护（`summary` / `download` / `matched`）。
    把声明闸一股脑套到 `update` 上会连"收编之后的行"一起误伤：声明点名的是原路径
    （`source/a.pdf`），而收编后的行上写的是 `library/<lit_id>/a.pdf`（DECLAREGATE §⑥-3
    已登记这条代价），于是任何维护性补写都会被拒 —— 那不是"没点名的不许入库"，
    是"入库之后不许维护"。

    所以 `update` 上只接**写 `path`** 那一笔（`ctx` 里的 `path` 指向哪份字节，仍是
    "哪一份文件被允许进库"的问题）；身份格由 `_literature_identity_refusal` 挡
    （BOOKPORT ②：那一半是"这一行是谁"，不是"哪份文件被点名"）。
    """
    if table != "literature":
        return None
    from . import search_tools as ST
    intake = ST._Ctx(workspace=ctx.store.root, store=ctx.store)
    return ST._declaration_refusal(intake, data.get("path"), port=f"table.{op}")


#: `literature` 的**身份格**：`table.update` 一律不许改（理由与真机读数见
#: `_literature_identity_refusal`）。刻意不写 `path`（那是"全文在哪"的指针，走声明闸）
#: 与 `summary`（另有正文闸）；主键由 `primary_key_change` 更早拒。
#: 名单里的 `year` 也在内：`sysresidue.literature_dedup_cells(title, year, doi)` 用它算键集。
_LITERATURE_IDENTITY_FIELDS: tuple[str, ...] = (
    "title", "doi", "year", "authors", "venue", "type", "language",
)

#: `literature` 的**派生去重格**（`sysresidue.literature_dedup_cells` 算出来的那两个）。
#: `_keys` 不是 schema 字段而是诊断字段（`_build_row` 刻意保留它），所以单独列出来 ——
#: 不列会让"改题名"从这一格绕过来（把 `dedup_key` 直接写成另一个键同样能让判重分家）。
_LITERATURE_DERIVED_FIELDS: tuple[str, ...] = ("dedup_key", "_keys")


def _literature_identity_refusal(*, table: str, patch: Mapping[str, Any],
                                 idf: str) -> ToolResult | None:
    """`table.update` 落到 `literature` 时，**身份格**一律不许改。`None` = 放行。

    ## 为什么这一格必须接（BOOKPORT ②，2026-11-21）

    `table.update` 不能造行（主键必须已存在），但它能把一行既有文献改写成另一篇：
    `title` / `doi` / `year` / `authors` / `venue` / `type` / `language` 一起换掉之后，
    盘上那一行还是同一个 `lit_id`，内容却已经是另一篇文献 —— 那不是"新增一行"，
    但"这一行是谁"（入库判据回答的那个问题）已经被换掉了。两个派生去重格
    （`dedup_key` / `_keys`）同理：它们是身份格的函数，单独写等于从旁边绕过来。

    ## 按真机读数定（26 次 `table.update(literature)`，逐格统计见
    `temp/bookport/update-cells.txt`）

    | 格 | 次数 | 改前 → 改后 |
    |---|---|---|
    | `download` | 14 | 状态（失败的下载记录 → 成功/metadata_only） |
    | `processed` | 7 | 状态（B 领取/处理）|
    | `path` | 8 | 全是 `null` → `downloads/lit-…`（补上系统刚下到的字节）|
    | `summary` | 1 | 正文（由 `_literature_summary_refusal` 管）|
    | `pages` / `matched` | 各 1 | 状态 |
    | `title` + `authors` | 各 1 | 同一笔：题名占位 `main` → 真题名（2026-10-13 的存量行）|
    | `doi` | 0 | 从未改过 |

    ⇒ 真实用法里**没有一笔是"换一篇文献"**；身份格的写入只出现在"机器占位 → 人工补齐"
    这一档，而那一档的正路是收编口（`search.register` / 候选链 `lit.admit`）——
    它们的身份格来自文件或 provider 记录。

    ## 为什么身份格必须由系统保证（"第二个写者"会写坏什么）

    `literature` 的两个去重格 `dedup_key` / `_keys` 由 `sysresidue.literature_dedup_cells`
    从 `title` + `year` + `doi` 算（唯一实现，三个写点共用），而 `_fill_derived` 只补
    `relations` 的派生格 —— `table.update` 改身份格**不会**重算它们。于是改完 title 之后
    行上的 `dedup_key` 仍指向旧题名：`verify` 不一定报，`dedup._row_keys` 读到的键与
    这一行的身份对不上，"同一篇文献只有一个主键"这条不变量静默失效。这是"系统产物
    系统保证每格"的机械含义：身份格只有一个写者（收编口 + 它自己的派生格），通用写口
    不是第二个。

    ## 边界

    * `path` 不在这张拒绝名单里：它是"全文在哪"的指针而不是书目身份，真机 8 次全是
      `null` → 下载落地（`verify` 也点名用 `table.update(patch={'path': …})` 修
      `library/` 前缀的存量写法）。它走的是**另一道**闸：与 `table.create` 同一个用户
      声明判据（`_literature_declaration_refusal`）—— 指到未声明的文件照样拒。
    * 两个派生去重格（`dedup_key` / `_keys`）一并拒（见 `_LITERATURE_DERIVED_FIELDS`）：
      它们是身份格的函数，单独写等于绕过身份格这一半。
    * `summary` 不在这里（正文闸 `_literature_summary_refusal` 管）。
    * 主键仍在更前面被 `primary_key_change` 拒；这里排除它，免得抢那条更准的读数。
    * 状态格（`processed` / `download` / `matched` / `pages` / 租约那几格）原样放行 ——
      真机 26 次里有 24 次是它们。
    """
    if table != "literature":
        return None
    offending = sorted(str(k) for k in (patch or {})
                       if str(k) != idf
                       and (str(k) in _LITERATURE_IDENTITY_FIELDS
                            or str(k) in _LITERATURE_DERIVED_FIELDS))
    if not offending:
        return None
    how_to_fix = (
        "这一行的身份格不是通用写口能改的。二选一：① 这一行指错了文献（题名/DOI/作者/"
        "年份不是这一篇）⇒ `table.delete` 之后按用户点名的文件重新登记"
        "（`search.register(path=…)`），或走候选链 `lit.stage_add` → `lit.admit`"
        "（登记器按 provider 记录写身份格）；② 缺全文想补 `path` ⇒ 走 "
        "`search.retry_pending` / `search.download`（它们自己写 `path` 与 `download`）。"
        "状态格（`processed` / `download` / `matched` / `pages` / `summary`）照旧可写。"
    )
    return fail(
        f"table.update 不改 `literature` 的身份格：{offending}。"
        "这些格由收编口从文件或 provider 记录写，而本口的 `title` / `year` / `doi` 一改，"
        "行上的 `dedup_key` / `_keys`（`sysresidue.literature_dedup_cells` 算的）不会跟着"
        "重算 ⇒ 同一篇文献会有两个主键，且改写之后这一行还是同一个 `lit_id` 却是另一篇"
        f"文献。本行一个字节都没写。处置：{how_to_fix}",
        table=table, kind="identity_cell_refused", recorded=False,
        fields=offending, how_to_fix=how_to_fix,
    )


def assert_request_id_in_space(new_id: str) -> str:
    """`r-NNNN` 的编号空间守卫（全项目唯一实现）。
    ## 为什么"转发给 `next_prefixed_id`"还不够
    `interactions.next_prefixed_id` 负责取号规则（max+1、跳过已占用、前缀守卫），但它没有任何上限保护：表里已经用到`r-9999` 时，它会给出 `"r-10000"`。
    而 `r-NNNN` 是一个4 位契约，不是风格偏好：
    - `store.MAX_ID`：`MAX_ID = 9999`，"4 位 ID 的上限。用满即 fail-closed （DESIGN.md §0.1 C4）"——项目级的规则是宁可显式失败，也不静默升位宽；
    - `tests/test_agent_c_service.py` 里直接断言`S.is_valid_id(row["request_id"][2:])` —— `"10000"` 不是合法 4 位 ID；
    - `SearchRequest.validate` 现在也查前缀与 4 位形态（`P-17` 的`require_process_id`），但那只在落库那一刻生效，而取号发生在落库之前 ——越界号必须在发出
    来的那一刻就挡住，否则计数器已经脏了（`id_gap`）。判据在"发号"与"落库"两处都在，不是重复：一处保证不发，一处保证落了也非法。
    # 待修：按 FC-03 的口径，这道上限最好下沉进 `interactions.next_prefixed_id`# 本身（那才是取号的唯一实现，agent_c/d/f/cli/demo 都直接调它，它们现
    在同样# 没有上限 —— 也就是说直接调它的路径仍会产出 `r-10000`）。# `interactions.py` 是 FC-27 禁改区（auth-audit），我不改它，因此把守卫放在# 工具层的这一
    个函数里，并让 `research_tools` 也调它（不是各写一份）。
    """
    # 判据本体在 `_assert_process_id_in_space`（过程记录通用版）：这里只把
    # "哪张表用哪个前缀"这两个参数固定成 `search_requests` 与 `r`。
    # `research_tools` 与既有调用方按这个名字取用，名字与语义都不动。
    return _assert_process_id_in_space(new_id, prefix="r", table="search_requests")


def _assert_process_id_in_space(new_id: str, *, prefix: str, table: str) -> str:
    """`<前缀>-<号码>` 的编号空间守卫（过程记录通用版）。

    为什么参数化成"前缀 + 表名"而不是各写一份：过程记录不止 `search_requests`
    一张（`schema.PROCESS_ID_PREFIXES` 里还有 `p` 与 `t`），而"号必须落在编号
    空间内"这条判据只能有一处 —— 复制一份出来，两处的上限就会漂移，
    而漂移的表现是"一处 fail-closed、另一处静默升位宽"。

    宽度与上限都从 `schema` 现取（2026-10-14 四位改六位之后，这里原本写死的
    `9999` 与"4 位契约"会变成假读数）。
    """
    from ..store import MAX_ID as _MAX

    digits = new_id[len(prefix) + 1:] if new_id.startswith(f"{prefix}-") else ""
    if not digits.isdigit() or int(digits) > _MAX:
        raise ToolError(
            f"{table} 的 {prefix}-{'N' * S.ID_DIGITS} 编号空间已用尽（上限 {_MAX}），"
            f"取号器给出的是 {new_id!r} —— 超长号会静默违反 {S.ID_DIGITS} 位契约"
            "（`store.MAX_ID` 的 fail-closed 规则），因此在这里就拒绝。"
        )
    return new_id


def _next_process_id(rows: Sequence[Mapping[str, Any]], *, id_field: str, prefix: str,
                     table: str) -> str:
    """过程记录取号（唯一实现 + 空间守卫）；主键字段名与前缀由调用方从 schema 传来。

    这里曾经把"不在 `ID_COUNTERS` 里的表"一律当成 `search_requests`：用写死的
    `"request_id"` 与 `"r"` 取号。`reprocess_requests`（id_kind `reprocess`、
    主键 `reprocess_id`、前缀 `p`）因此拿到一个 `r-NNNN` 塞进 `reprocess_id` ——
    `schema` 把 `require_process_id` 接进校验之前，这会静默落库（错误前缀的号）；
    之后就变成建行必失败。两种后果都不是取号规则的问题，而是"表与前缀的对应关系"
    被写死了第二份，所以这里改成由 `_allocate_id` 从 `schema.PROCESS_ID_PREFIXES` 读。
    """
    try:
        new_id = next_prefixed_id(rows, id_field, prefix)
    except IdSpaceExhausted as exc:
        raise ToolError(str(exc)) from exc
    return _assert_process_id_in_space(new_id, prefix=prefix, table=table)


def _next_request_id(rows: Sequence[Mapping[str, Any]]) -> str:
    """`search_requests` 的主键是 `r-NNNN`（转发给唯一实现 + 空间守卫）。

    取号语义是 `interactions.next_prefixed_id` 的"最大号 + 1"，不是"最小可用号"：
    后者会复用已删行的号，而 `literature.source_request_ids` /
    `research_questions.waiting_request_ids` 长期引用 `r-NNNN` —— 号一旦复用，溯源
    会静默指向另一条请求。

    它抛的 `IdSpaceExhausted` 在这里精确翻成 `ToolError`：否则会一路冒到
    `ToolRegistry.call` 被兜成 `kind='unexpected'`，"编号空间用尽"（已知、可处理）
    与"工具内部有 bug"在下游同形。不翻整个 `ValueError`：`next_prefixed_id` 也会因
    "prefix 带了连接号"抛它，那是调用方编码错误，应当原样冒出去。实现只有一份
    （`_next_process_id`），这里只固定"`request_id` + `r` + `search_requests`"三个参数。
    """
    return _next_process_id(rows, id_field="request_id", prefix="r",
                            table="search_requests")


def _allocate_id(tx: Tx, table: str) -> str:
    """按这张表在 `schema` 里的声明发一个主键。

    两类分开：`ID_COUNTERS` 覆盖的实体表走编号计数器（用满抛 `IdExhausted`）；
    过程记录表（`id_kind` 不在 `ID_COUNTERS` 里）走 `interactions.next_prefixed_id`。
    主键字段名与前缀一律从 `schema` 现取 —— 这里不再写死任何一张表的对应关系。
    宽度同理：形态只有 `schema.format_id()` 一处（2026-10-14 由四位改六位）。
    """
    spec = _spec_of(table)
    kind = spec["id_kind"]
    if kind in S.ID_COUNTERS:
        # 分号段的类别（K13）：号段按角色分，发号点必须点名那一段 —— 由调用者角色现读，
        # 不在这里猜（`schema.segment_for_role` 没登记这句角色 ⇒ 空串 = 唯一那一段）。
        return tx.alloc_id(kind, segment=S.segment_for_role(kind, _caller_role()))
    return _next_process_id(tx.rows(table), id_field=spec["id_field"],
                            prefix=S.PROCESS_ID_PREFIXES[kind], table=table)


# ---------------------------------------------------------------- 手填主键的受控拒绝（D4）
def _hand_typed_id_refusal(table: str, payload: Mapping[str, Any],
                           idf: str) -> ToolResult | None:
    """这一笔把"本该由台账分配的号"按前缀手填了吗？手填了 ⇒ 受控拒绝（`None` = 照常写）。

    ## 真机形态（`draft/156` 的 D4，已核）
    B 按 `rel-` 前缀的直觉给 `relations` 填了 `relation_id="rel-000001"`，拿到的拒信是
    "`relation_id` 必须是 6 位十进制字符串（如 000000…）"—— 那句话只说"位数不对"，
    模型据此只能猜"那我该填几位"，猜不到"这一格根本不该我填"。同族还有 `stmt-1` /
    `p-1`（按表名缩写手填）、`p-000001` 填进 `request_id`（前缀认错表）。

    ⇒ 拒信要说清三件事，一句话说完（模型读的是这一句，不是我们的注释）：
      ① 这一格由台账分配；② 不要手填，去掉它即可；③ 前缀号只有过程记录那种人工号才用
      （并且点名这一张表的人工号长什么样 —— 如果它允许手填）。

    ## 判据为什么是"带前缀"而不是"给了主键就拒"
    `000123` 这种当前宽度的裸号是合法的手工号（`Relation.validate` 认它，`create`
    也照收），所以不能一刀切 —— 那会误伤合法的显式建行（正控见
    `tests/test_hand_filled_ids_are_refused.py` 的 (c) 两档）。真正要堵的是"按前缀直觉
    编一个号"，而它有一个可判定的形态：`schema.looks_like_prefixed_id`。那一条是这条
    拒绝的检测谓词，单独成函数就是为了让"打桩成永假 ⇒ 本拒绝失效"这条负控可写。

    ## 为什么它先于兜底路由（`_direct_write_disposal`）
    手填的号是"这一笔输入本身错了"，与"该由谁执行"无关：`statements` 的 `stmt-1` 若先
    被路由给秘书，秘书会照它自己的判据发一个新号并把行落下 —— 于是模型的输入被静默
    改掉（正是本批 D5 要防的同一种形态）。先拒，模型读到的才是"这一格不该你填"。
    """
    if not idf or not payload or idf not in payload:
        return None
    value = payload.get(idf)
    if not isinstance(value, str) or not value.strip():
        # 空串 = "我不填，让台账发号"（`tests/test_direct_write_is_routed_to_the_secretary.py`
        # 就有一档显式传 `stmt_id=""`），不是手填。
        return None
    if not S.looks_like_prefixed_id(value):
        return None
    spec = S.TABLES.get(str(table or ""))
    if spec is None:
        return None
    manual_prefix = S.PROCESS_ID_PREFIXES.get(str(spec["id_kind"]))
    got = value.strip()
    if manual_prefix is not None and got.split("-", 1)[0] == manual_prefix:
        # 正控：这一张表的人工号就是这种前缀（`search_requests` 的 `r-000001`）⇒ 照常写。
        return None
    if manual_prefix is None:
        shape = (f"`{table}` 吃的是 {S.ID_DIGITS} 位十进制编号（如 {S.format_id(0)}，"
                 "也就是整格不写、让台账发）")
    else:
        shape = (f"`{table}` 的人工号前缀是 `{manual_prefix}`"
                 f"（如 {manual_prefix}-{S.format_id(1)}）")
    return fail(
        f"{idf} 由台账分配，这一格不要手填（去掉它即可）；前缀号只有 `r-` 那种"
        f"人工号才用 —— {shape}，收到 {got!r}。",
        table=table, kind="hand_filled_id", field=idf, got=got,
    )


# ---------------------------------------------------------------- 外键检查
#: 删除某张表的行之前，必须查清"谁在引用它"。
#: 格式：被删表 -> ((引用表, 引用字段, 引用表的主键字段), ...)
#:
#: 为什么必须查：静默删掉被引用的行，`verify` 之后会报 `dangling_concept` /
#: `dangling_lit`（错误级），而那时"原来是谁引用的"已经查不出来了 ——
#: 证据在删除的那一刻就丢了。在删除前拦下，是唯一能给出可操作错误信息的时机。
_REF_SPECS: dict[str, tuple[tuple[str, str, str], ...]] = {
    # S1r 并表之后概念行住 `statements`（`kind="concept"`）⇒ "删一条概念行之前
    # 先查谁引用了它"这件事挂在新家上：`relations.concept_ids` 与
    # `research_questions.related_concept_ids` 照旧，`statements.derived_from`
    # 是本表内互相引用（verify 的 `dangling_stmt_ref` 就是这条）。
    "statements": (
        ("relations", "concept_ids", "relation_id"),
        ("statements", "derived_from", "stmt_id"),
        ("research_questions", "related_concept_ids", "question_id"),
    ),
    "literature": (
        ("relations", "lit_id", "relation_id"),
        ("search_requests", "result_lit_ids", "request_id"),
        ("research_questions", "evidence_lit_ids", "question_id"),
    ),
    "relations": (
        ("relations", "duplicate_of", "relation_id"),
        ("research_questions", "related_relation_ids", "question_id"),
    ),
    "search_requests": (
        ("literature", "source_request_ids", "lit_id"),
        ("research_questions", "waiting_request_ids", "question_id"),
    ),
    "research_questions": (),
    "analysis_reports": (),
    # FIX186-G（2026-11-19）：猜想行被谁引用 —— `attack_plans.problem_key` 就是它的
    # `conjecture_id`（F 立项「problem_key 用猜想的 conjecture_id」，`fs_tools` 的同一句）。
    # 没有这一条，`table.delete("conjectures")` 在"已经有人拿它立项"时也照删，
    # 留下的悬空引用只有 `verify` 事后才报，而那时已查不出是谁删的。
    "conjectures": (
        ("attack_plans", "problem_key", "plan_id"),
    ),
}

#: 这些表的行一旦被引用，删除必须硬拒绝。
#: `relations` / `search_requests` 不在其中：DESIGN-TOOLS 明确"删 relations 没事"，
#: 且它们被引用的后果是可恢复的（`duplicate_of` 只是警告级）—— 所以对它们
#: 采取"放行但在 meta 里如实列出将变成悬空引用的行"，而不是一刀切拦住。
#: `conjectures` 在列（FIX186-G）：它是第二份命题台账，被一条攻坚计划的 `problem_key`
#: 指着时删掉它 = 让那条计划指着一个不存在的命题（`verify` 的 `dangling_*` 事后才报）。
_BLOCKING_TARGETS: tuple[str, ...] = ("statements", "literature", "conjectures")


def _ref_tables(target: str) -> tuple[str, ...]:
    return tuple({t for t, _, _ in _REF_SPECS.get(target, ())})


def _find_references(tx: Tx, target: str, target_id: str) -> list[dict]:
    """返回 [{table, field, row_id}, ...]，指出谁引用了 `target_id`。"""
    out: list[dict] = []
    for ref_table, ref_field, ref_id_field in _REF_SPECS.get(target, ()):
        for row in tx.rows(ref_table):
            if ref_table == target and row.get(ref_id_field) == target_id:
                continue  # 自己引用自己不算（删的就是它）
            val = row.get(ref_field)
            if val is None:
                continue
            values = val if isinstance(val, (list, tuple, set)) else (val,)
            if target_id in values:
                out.append({"table": ref_table, "field": ref_field, "row_id": row.get(ref_id_field)})
    return out


def _format_refs(refs: Sequence[Mapping[str, Any]], limit: int = 10) -> str:
    shown = [f"{r['table']}.{r['row_id']}({r['field']})" for r in refs[:limit]]
    more = f" 等共 {len(refs)} 处" if len(refs) > limit else ""
    return "、".join(shown) + more


# ---------------------------------------------------------------- 过滤 / 反射


def _match_filter(rows: Sequence[Mapping[str, Any]], filt: Mapping[str, Any] | None) -> list[dict]:
    """等值过滤。

    刻意只做等值：模糊匹配是 `table.search` 的活。把两种语义混在一个参数里，
    调用方就再也说不清"我这次到底要的是哪种匹配"。

    返回的就是 `rows` 里命中的那几个对象本身，不再逐行 `dict(...)` 拷一层：
    两个调用点（`table_list` / `table_count`）交进来的都是 `_rows()` 现造的副本
    （`Store.rows` 出口逐行新建 dict，`_visible_tasks` 出口同样新建），
    而 `table_count` 取完 `len()` 就丢掉（一张 6000 行的表白拷 6000 个 dict）。
    """
    if not filt:
        return list(rows)
    return [r for r in rows if all(r.get(k) == v for k, v in filt.items())]


def _type_hints(cls: type) -> dict[str, Any]:
    try:
        return typing.get_type_hints(cls)
    except Exception:  # noqa: BLE001 —— 反射失败不该让工具不可用
        return {f.name: f.type for f in dataclasses.fields(cls)}


def _type_name(tp: Any) -> str:
    """把注解渲染成人能读的短名（不用 repr，`Literal[...]` 的 repr 会长到没法看）。"""
    if tp is type(None):
        return "null"
    origin = typing.get_origin(tp)
    if origin in (typing.Union, types.UnionType):
        return " | ".join(_type_name(a) for a in typing.get_args(tp))
    if origin is typing.Literal:
        return "str(literal)"
    if origin in (list, tuple, set, frozenset, dict):
        args = typing.get_args(tp)
        inner = ", ".join(_type_name(a) for a in args) if args else "any"
        return f"{getattr(origin, '__name__', str(origin))}[{inner}]"
    return getattr(tp, "__name__", str(tp))


def _is_array_type(tp: Any) -> bool:
    return typing.get_origin(tp) in (list, tuple, set, frozenset)


def _mentions_str(tp: Any) -> bool:
    if tp is str:
        return True
    return any(getattr(a, "__name__", "") == "str" for a in typing.get_args(tp))


def _scalar_str_fields(table: str) -> list[str]:
    """默认的"全部字符串字段"。只取标量 str（含 `str | None`）。

    数组字段（`related_concepts` 等）不默认参与：它们是代号不是文本，
    默认搜进去会让一次搜 "0001" 命中半张表的每一行，噪声远大于收益。
    需要时用 `fields` 显式指定，那时按"任一元素命中即命中"处理。
    """
    hints = _type_hints(_spec_of(table)["row"])
    return [f.name for f in _fields_of(table) if not _is_array_type(hints.get(f.name)) and _mentions_str(hints.get(f.name))]


#: `statements` 的搜索面：与命题台账查口（`statementledger.by_keywords`）同一把尺。
#
# 2026-11-09「两把尺」：`table.search` 原先对全部标量字符串字段（`statements` 实测 18 个）
# 做 `casefold` 裸子串，而查口只比这两列、用 `textutil.normalize`（全半角 / 大小写 / 标点 /
# 空白都折叠）。同一份台账、同一个查询，模型与秘书会得到不同结论，而两边各自都自洽 ——
# 实测：`noether，环` 在查口命中 `Noether 环`、在工具层 0 命中；全角 `Ｐ 阶元` 同样分家。
# 现在两边调同一份判据（`textutil.normalized_keywords` / `matched_keywords`）：
# 默认搜索面 = 这两列；`fields=` 点名别的列 ⇒ 受控拒绝（不静默忽略，否则
# "我搜了 proof_text 却 0 条"会被读成"台账里没有"）。其它表的通用搜索一个字节都不动
# （它们没有"命题语义面"这回事；`normalize` 还会吃掉 `literature.path` 里的 `/` 与 `.`）。
# 设计取舍见 `temp/_design_two_rulers.md`；判据见
# `tests/test_the_two_rulers_agree_on_the_ledger.py`。
STATEMENT_SEARCH_FIELDS: tuple[str, str] = ("label", "statement_full")


def _statement_matched_fields(row: Mapping[str, Any], names: Sequence[str],
                              wanted: Iterable[tuple[str, str]]) -> list[str]:
    """`statements` 行命中了哪几个字段（与命题查口同一把尺）。

    单独成函数有两个理由：
    1. 工具侧只需要"哪些字段命中"（进 `meta.matched_fields`），判据本体在
       `textutil.matched_keywords` —— 这里不再抄一遍"包含"；
    2. 它是反真空的替换点：`tests/test_the_two_rulers_agree_on_the_ledger.py`
       把这个函数换回统一前的 `casefold` 子串实现，断言同一个查询在两处给出不同
       hit 集 —— 证明"一致性判据"不是恒真的。
    """
    found: list[str] = []
    for name in names:
        val = row.get(name)
        # 非字符串不猜成一个字面量：工具层对非 str 的字段一律当"这一段没有文本"。
        if _text.matched_keywords([val if isinstance(val, str) else ""], wanted):
            found.append(name)
    return found


def _vocabularies() -> dict[str, list[str]]:
    """反射出 `schema` 模块里的全部受控词表。

    做法：模块级的"非空、元素全为 str 的 tuple"就是受控词表。这样新增词表会自动出现，
    而"手抄一份常量清单"必然会随 schema 演进悄悄过期 —— 过期的词表比没有词表更危险，
    因为调用方会照着它写出非法值。
    """
    return {
        name: list(val)
        for name, val in vars(S).items()
        if isinstance(val, tuple) and val and all(isinstance(x, str) for x in val)
    }


#: 字段 -> 词表属性名（不是值）。值一律 `getattr(S, name)` 现取，杜绝两处不一致。
_VOCAB_BY_FIELD: dict[tuple[str, str], str] = {
    ("search_requests", "mode"): "SEARCH_MODES",
    ("search_requests", "outcome"): "SEARCH_OUTCOMES",
    ("literature", "type"): "LIT_TYPES",
    # 命中校验（`draft/37` §2 R1b / §16 P2 的 A 行）：`matched` 参与判据分支
    # （`verify.mismatch_literature_processed` 读它决定"这一篇能不能被消化"）⇒
    # 必须登记；不登记 = 参数期静默不校验（与 `dependencies.status` 同一族）。
    ("literature", "matched"): "LIT_MATCH_STATUSES",
    ("relations", "status"): "RELATION_STATUS",
    ("research_questions", "status"): "QUESTION_STATUSES",
    ("research_questions", "priority"): "PRIORITIES",
    ("analysis_reports", "kind"): "REPORT_KINDS",
    # 猜想（`draft/30` §T1 第 6 处）：状态与形态各有受控词表，不登记就会被静默不校验。
    ("conjectures", "status"): "CONJECTURE_STATUSES",
    ("conjectures", "form"): "CONJECTURE_FORMS",
    # 命题台账（`draft/37` §16 P1 第 6 处触点）：`origin` / `status` / `evidence_kind`
    # 各有一条判据分支（`verify` 的不变量与"报告分栏"都读它们），所以必须登记 ——
    # 不登记的表现是参数层静默不校验，即"写进去一个谁都不认识的取值，没人响"。
    # `kind` 刻意不登记：它不是受控词表（理由见 `schema.Statement` 的 docstring）。
    ("statements", "origin"): "STATEMENT_ORIGINS",
    ("statements", "status"): "STATEMENT_STATUSES",
    ("statements", "evidence_kind"): "EVIDENCE_KINDS",
    # 依赖状态这一条是补的历史缺口：`DEP_STATUSES` 从 FC-23 起就有四档语义
    # （closed / dangling / external_unavailable，今天又加了 refuted / disputed），
    # 而它从来没登记在这里 ⇒ 走 `table.*` 写 dependencies 时 `status` 不受词表校验，
    # 只有 `schema.Dependency.validate()` 那一层拦得住（那是写盘期，不是参数期）。
    # 两层的区别：参数期拒绝会告诉调用方"允许哪些取值"，写盘期只给一句异常。
    ("dependencies", "status"): "DEP_STATUSES",
    # 撤销实验行的受控理由码（2026-12-09，R-1/R-5）：改前这张表里没有它，模型只能
    # 靠拒信一句一句试（`#413` 甚至故意填一个不存在的码去换回全表）。登记词表之后
    # `table.schema(table="experiments")` 会直接回五档，读侧不用再猜。
    ("experiments", "void_reason_code"): "VOID_REASON_CODES",
}

#: 字段 -> 可照抄的形态说明（`format` / `example` 两格，2026-12-09 R-3/R-4）。
#:
#: 为什么放在 `table.schema` 而不是只写进 schema 报错：拒信只在写错之后才出现，而模型
#: 在写之前读的是这张 schema。R-4 的 22/22 条撤销拒信全部源于"拿 16 位/路径当 sha"，
#: 所以在读侧放一个 64 位整串的可照抄例子，比在拒信里教一次更早、更省一轮。
_FIELD_FORMAT: dict[tuple[str, str], dict[str, str]] = {
    ("experiments", "code_hash"): {
        "format": "64 位十六进制 sha256 整串（脚本内容的摘要）",
        "example": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    },
    ("experiments", "voided_code_to"): {
        "format": ("64 位十六进制 sha256 整串；不是路径、不是 16 位截断值"
                   "（history 行才按前缀读前 16 位）"),
        "example": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    },
}

#: 嵌在 JSON 对象里的词表。`literature.download` 是自由 dict，但它的 `status`
#: 是 B 用来决定"要不要抽取这个文件"的开关（见 schema.DOWNLOAD_STATUSES 的长注释），
#: 因此必须让调用方在 schema 里就看到它 —— 而不是等 verify 报错才知道。
_NESTED_VOCAB: tuple[tuple[str, str, str], ...] = (("literature", "download.status", "DOWNLOAD_STATUSES"),)


# ---------------------------------------------------------------- 参数片段

_TABLE_PROP = {"type": "string", "enum": list(ALL_TABLES),
               "description": f"{len(ALL_TABLES)} 张表之一"}
_LIMIT_PROP = {
    "type": "integer",
    "minimum": LIST_LIMIT_MIN,
    "maximum": LIST_LIMIT_MAX,
    "default": LIST_LIMIT_DEFAULT,
    "description": f"返回条数上限（{LIST_LIMIT_MIN}-{LIST_LIMIT_MAX}）",
}
_FILTER_PROP = {"type": "object", "description": "等值过滤：{字段: 期望值}；模糊匹配请用 table.search"}

#: 字段投影参数（`table.list` 那一格叫 `fields`）。
#:
#: 为什么需要它（`temp/dep_probe/REPORT-dependency-surface.md` 第 4 条，2026-11-05 实测）：
#: 50 行 `statements` = 250 KB（`proof_text` 全文就在行里），而 F 唯一便宜的清单是每轮
#: 第 4.1 段（最多 20 条、只收 `proof_review` 及以上）—— 想"浏览一下台账里有什么"的代价
#: 是 250 KB 级。有搜索、没有浏览，这是"查得到但不顺手"的最后一件。
_PROJECTION_PROP = {
    "type": "array",
    "items": {"type": "string"},
    "minItems": 1,
      "description": ("字段投影：只回这几个键（例如 statements 的 "
                       "stmt_id / label / kind / evidence_kind）；省略=整行（与改前逐字相同，"
                       "含 proof_text 全文）。**键名必须取 `table.schema` 或 `table.get` "
                       "返回的真实键，不要猜别名**（如 `manuscripts` / `content_read` 不是列）；"
                       "猜错会 param_error 并列出该表可投影的字段，按返回的清单重交。"),
}
#: 同一件事在 `table.search` 那一格的名字叫 `select`：它的 `fields` 已经是"搜哪些字段"，
#: 两个含义不能共用一个参数名（改 `fields` 的语义就是改既有调用方的行为）。
#: 两者都只做一件事：投影 —— 只回这些键。
_SELECT_PROP = {
    "type": "array",
    "items": {"type": "string"},
    "minItems": 1,
      "description": ("字段投影（与 table.list 的 `fields` 是同一件事）：只回这几个键；"
                       "键名必须取自 `table.schema` / 真实行键，不要猜别名（未知列会受控拒"
                       "并列出可投影字段）；省略=整行。注意它不参与搜索：搜哪些字段仍由 "
                       "`fields` 决定"),
}


def _obj(props: Mapping[str, Any], required: Iterable[str] = ()) -> dict:
    """构造 object 根 schema 的小工具（`additionalProperties=False` 让拼错的参数立刻报错）。"""
    return {
        "type": "object",
        "properties": dict(props),
        "required": list(required),
        "additionalProperties": False,
    }


# ---------------------------------------------------------------- 直写兜底（路由）
#
# 由来：业主 2026-10-24 裁定「不应该是提醒智能体要走秘书，而是自动将直写请求路由
# 到秘书接管」，并且「包装得足够好后可以让智能体对秘书的存在无感，只是知道某些动作
# 会有人帮他兜底」。于是模型那一侧读到的是 `_direct_write_disposal`（先兜底、
# 兜不了才拒），判据本身仍是 `store.direct_write_refusal`（`Store.tx` 的提交块读
# 同一个函数）。
#
# 分工（与 `store.DIRECT_WRITE_ROUTES` 那一格逐字对齐）：
#   判据 = `store.direct_write_refusal`（没变：通用写口就是不许自己写这些表）；
#   处置 = 本节的 `_direct_write_disposal`：先问"这一笔能不能交给兜底方"，
#          能就交（判据一条不跳过），不能才拒。
# 路由只换入口，不换判据：兜底方各自的校验（秘书的洗格式 / 出处 / 引文 / 升档，
# litstage 的受控理由码与配额，`register_dependency` 的"来源必须在册"）全部照跑，
# 所以"接管"不等于"放行"。
#
# 三态（返回形状见 `_routed_ok` / `_routed_refused` / `_route_unavailable`）：
#   | 结局 | ok | `state` | 读数 |
#   |---|---|---|---|
#   | 兜底方办成了 | True | routed | `backstop` / `what_happened` / `row` / 编号 |
#   | 兜底方拒（含它自己的校验） | False | refused_by_backstop | `refused_by_backstop` 原话 |
#   | 兜底方不可达（异常 / 没实现） | False | unknown | 不折成成功 |
#   | 野路（载荷碰派生面 / 意图不明 / 没有正路的表） | False | refused | `direct_write_refused` |
#
# 仍然要拒的（逐条，负控在 `tests/test_direct_write_is_routed_to_the_secretary.py`）：
#   1. 载荷带 `_NOT_ROUTABLE_KEYS` 里任何一格（`bits` / `verification_id` / `reviewed_by` /
#      `created_by`）—— 那是写入期现算的派生面与别人的签名面，接管它等于把"绕开推导"
#      洗成"系统代劳"；
#   2. `table.update` 只改 `proof_text` 而不改 `statement_full` —— 这一格的正路是 B 的
#      `own.register_statement`（同一条 `statement_full` + 新正文 ⇒ canonical 覆盖、
#      旧正文进 `proof_history`、旧签转 stale），通用写口不接管它（它同时能改
#      `bits` / `quote_verified`，而没有任何东西核过那些字段）；
#   3. 迁移 / 账本类表（`counters` / `tasks` / `usage_ledger` / `eval_results`）与
#      "意图读不出来"的 `lit_candidates` 更新；
#   4. 依赖边的"就地改"（没有这条正路：改来源就是另一条边）；
#   5. 带 `tool:` 记号的裸事务 —— 它根本不经这里，由 `Store.tx` 的提交块逐笔拒。

#: 兜底路由的类目名（`errorstats.ERROR_CATEGORIES` 的 `routed_to_backstop` 那一档）。
#: 结局码是 `<类目>.<兜底方>[.<结局>]`：类目一格、结局分开计（成功 / 兜底方拒 / 不可用）。
ROUTED_CATEGORY = "routed_to_backstop"

#: 全部结局码（逐条写出来，不靠运行时拼）。
#:
#: 为什么必须逐条写字面量：`errorstats` 的"码 → 类目"那张表要逐条登记出处，而它的判据
#: （`tests/test_error_action_stats.py::test_every_category_has_a_code_that_really_exists_in_the_source`）
#: 要求那个码真的出现在出处文件里。只在运行时用 f-string 拼出来的码，在那条判据眼里
#: 就是"编的"。所以字面量在这里、拼装只允许拼出这张表里的东西（`_route_code` 末尾那条断言）。
ROUTED_CODES: tuple[str, ...] = (
    "routed_to_backstop.secretary",
    "routed_to_backstop.literal",
    "routed_to_backstop.secretary_refused",
    "routed_to_backstop.literal_refused",
    "routed_to_backstop.secretary_unavailable",
    "routed_to_backstop.literal_unavailable",
)

#: 路由不接管的载荷键（"野路"的第二档，见上面"仍然要拒的"第 1 条）。
_NOT_ROUTABLE_KEYS: frozenset[str] = frozenset(
    {"bits", "verification_id", "reviewed_by", "created_by"})

#: `table.update(table="statements")` 里"带正文/证据"的那几个键：带它们的 patch 仍走
#: 登记路（"整行再交一次登记"），不走非正文写口。2026-11-01（真机 82 · A-1…A-4）：
#: 只有不带它们的 patch 才允许落进 `Secretary.amend_statement_meta` 的三格白名单。
#:
#: 为什么 `evidence_kind` 算这一档：升档本来就是"同一份内容再交一次、带更强凭据"那条路
#: （`Secretary._upgrade_evidence_kind` 是唯一实现），把它挪进就地改写口会绕开凭据判据。
STATEMENT_BODY_PATCH_KEYS: frozenset[str] = frozenset({
    "statement_full", "statement_text", "proof_text", "proofs",
    "evidence_kind", "proof_manuscript",
})


#: `statements` 的登记归属（2026-10-26，D8）：只有 B 的 `register_statement` 能写。
#:
#: 为什么不是"路由到秘书就够"：路由把调用方的角色原样传给秘书，而非 B 的角色会被
#: 秘书按它自己的判据拒（`not_statement_writer`）—— 那道拒是"兜底方拒"，读数上分不清
#: "这次直写本来就该拒"与"兜底方今天不可用"。这一档的语义是前者：`statements` 的
#: 每一格都带语义（五元位 / 依赖面 / 非平凡度 / 定理名），而它们只长在 B 的那一笔上。
STATEMENTS_REGISTERED_BY_B = "statements_are_registered_by_b"

#: 这一档的拒信（逐字，见 D8 的裁定）：说清四样与出口，不把模型劝到墙角。
STATEMENTS_BY_B_REFUSAL = (
    "证明内容写进 statements 只能经 B 的 `register_statement`（它同时算五元位、读 "
    "`## 依赖` 落依赖边、判非平凡度、洗定理名）。你这一笔直写会让这四样全空 —— "
    "请把手稿与命题交给 B。"
)


def _statements_are_registered_by_b(role: str) -> bool:
    """这一次写 `statements` 的是不是 B 的登记那一笔（反真空的判据只有这一处）。

    空串 = 没有角色挂点（脚本 / 单测 / 直接调 handler），不是"非 B"。这一档刻意
    fail-open，理由三段：

    1. 三态纪律：`conductor.current_caller_role()` 的空串是"没有挂点 / 没查"，不是
       "查过了、结论是不是 B"。把空串判成非 B，等于把"没查"折成"查过且不合格"。
    2. 放行的只是这一格，兜底仍然 fail-closed：干净载荷会走 `_route_to_secretary`，
       用 `role=""` 调 `Secretary.record_statement`，被 `not_statement_writer` 拒
       （`routed_to_backstop.secretary_refused`）；带 `bits` 的载荷在
       `_NOT_ROUTABLE_KEYS` 那一档被拒（`direct_write_refused`）。两条都 0 行 ——
       所以"这里放行"不等于"能写"。
    3. 谁会走这一条：脚本、单测、直接调 `table_create` / `table_update` 的夹具
       （`ToolContext.actor` 恒为 `"tool"`，没有发起人这一格）。生产里
       `AgentLoop._do_tool` 用 `calling_as` 包住每一次工具调用，F / A / C / D / E / G /
       H / M / V 都会拿到可读角色并在这一格被拒；把空串也拒会误伤内部播种，
       且与 `test_statement_write_is_the_secretarys_only.py` 里"带 bits ⇒
       direct_write_refused"的既有读数分家。
    """
    got = str(role or "")
    return not got or got == "B"


def _wild_road_reason(table: str, why: str) -> str:
    """野路（兜底方也接不住）时的拒信正文：只说"这一笔为什么不能落"，不指路。

    业主 2026-10-24 的追加口径逐字：「只有真的办不成（秘书拒 / 参数非法）才把理由
    原样带回，且理由里不出现'请改用某个工具'的指路语」。所以这里不给工具名，
    只说这一笔缺什么 / 为什么不能落盘。
    """
    return (f"{_store_mod.DIRECT_WRITE_REFUSED}：这一笔写请求没有由通用写口落盘，"
            f"也没有兜底方接得住（表 {table!r}）：{why}"
            "整笔不写：盘上那一行一个字节都没变。")


#: `research_questions` 的通用写口归属（2026-11-28，FIXADP D-①，FC-27 先斩后奏）。
#:
#: 审计 §3.3 D13 的实测：`table.create(table="research_questions", row={question, kind})`
#: 不带主键号、`kind` 合法 ⇒ `ok=True`，台账发 `000000` / `000001`，`research.list_gaps`
#: 当场看到 2 行 —— 而 `question` / `kind` / `gap_reason` / `priority` 四格与号分配本该由
#: D 的 `propose_question` 现算并校验。绕过去的后果是安静的那种：盘上那一行看起来完全
#: 合法（与 `statements` / `documents` 被 `store.direct_write_refusal` 收进拒表前同一个病）。
#:
#: 2026-11-28 追补（同一份审计的口径、业主「同一个洞有三个口」）：**三个口一起关**
#: （`table.create` / `table.update` / `table.delete`）。理由与 create 同一个形状：
#:   - update 能改 `question` / `kind` / `priority` / `gap_reason`（`propose_question`
#:     立行那一刻才算一次的四格）与 `status`（`research.set_status` 按受控迁移表判，
#:     `needs_evidence` 还要求一起写 `waiting_request_ids`）⇒ 手改把来路与校验整条换掉；
#:   - delete 让台账里那条问题消失，`search_requests.for_question_id` 变悬空引用，
#:     而"问题没有删除这一档"（判不下去是 `set_status(status="dropped", notes=…)`）。
#: 三口的正路都在 `tools/research_tools.py`（`set_status` / `write_note` / `submit_gap`）
#: 与动作 `propose_question`，它们都直接走 `store.tx`、不经过通用写口 ⇒ 关掉这三格不误伤。
#:
#: 为什么判据落在这里而不是 `store.direct_write_refusal`：那张拒表是**全表级**的
#: （`lit_candidates` 那样按意图路由），而这张表的 `table.list` / `table.get` / `table.search`
#: 仍是合法只读面 —— 要关的只是三件写口。
RESEARCH_QUESTIONS_ARE_PROPOSED_BY_ACTION = "research_questions_are_proposed_by_action"

#: 这一档的拒信（逐字，按口分三份）：点名**你自己**的写口，并说清为什么通用写口不接。
RESEARCH_QUESTIONS_REFUSALS: dict[str, str] = {
    "create": (
        "`research_questions` 这张表由 D 的动作 `propose_question`（手册里写作 "
        "`D.propose_question`，工具名 `own.propose_question`）写 —— 号由台账分配，"
        "`question` / `kind` / `priority` / `gap_reason` 四格由那一笔现算并校验；"
        "通用写口（`table.create`）不接这张表的新行：手写一行能落盘，却绕过了必填格与号分配，"
        "而盘上那一行看起来完全合法。要立一个问题：改交 `propose_question(question=…, "
        "kind=…, priority=…, gap_reason=…)`。整笔不写：盘上一个字节都没变。"
    ),
    "update": (
        "`research_questions` 这张表没有通用改行口（`table.update` 不接）：状态经 "
        "`research.set_status`（它按受控迁移表判，`needs_evidence` 还要一起写 "
        "`waiting_request_ids`）、备注经 `research.write_note`（只追加）、要检索证据经 "
        "`research.submit_gap`；`question` / `kind` / `priority` / `gap_reason` 四格只在 "
        "`propose_question` 立行那一刻算一次。手改这四格等于把那条问题的来路与校验整条"
        "换掉，而盘上那一行看起来完全合法。整笔不写：盘上一个字节都没变。"
    ),
    "delete": (
        "`research_questions` 这张表没有删除这一档（`table.delete` 不接）：删掉一行 = "
        "台账里那条问题消失，`search_requests.for_question_id` 会变成悬空引用，事后查不出"
        "原来指向哪一条。问题判不下去就如实收口：`research.set_status(question_id=<号>, "
        "status=\"dropped\", notes=<为什么>)`。整笔不写：盘上一个字节都没变。"
    ),
}


def _research_questions_write_refusal(*, table: str, op: str,
                                      role: str) -> ToolResult | None:
    """`research_questions` 的三个通用写口一律受控拒（返回 None = 不是这张表）。

    `op` 取 `create` / `update` / `delete`，各给一份点名正路的拒信。三份都不许折成
    "参数不对"：模型读到的是"这条路不存在、该走哪条"，不是"再猜一次参数"。

    反真空的判据只有这一处（`tests/test_fixadp_a_chain_and_d_gate.py` 的 e/e2/e3/g 四格）：
    把它打桩成 `None` ⇒ 同一笔 `table.create` / `table.update` / `table.delete` 必须又能落行
    （证明"拒"真的来自这一闸，不是别的参数门碰巧拦下）。
    """
    if str(table or "") != "research_questions":
        return None
    key = str(op or "").strip() or "create"
    message = RESEARCH_QUESTIONS_REFUSALS.get(key, RESEARCH_QUESTIONS_REFUSALS["create"])
    return fail(message, table=str(table or ""),
                kind=RESEARCH_QUESTIONS_ARE_PROPOSED_BY_ACTION,
                actor_role=str(role or ""))


def _route_code(backstop: str, state: str = "") -> str:
    """结局码：`routed_to_backstop.<兜底方>` / `.…_refused` / `.unavailable`。

    为什么结局写进码里：`errorstats`（只读、按码归类的那个读数）拿到的只有一段文本，
    "路由成功了"与"兜底方拒了"如果共用一个码，那一档就分不开 —— 而分开正是业主
    2026-10-24 第 3 条要的（"成功 / 被兜底方拒 分开计"）。
    """
    who = str(backstop or "unknown")
    tail = str(state or "")
    code = f"{ROUTED_CATEGORY}.{who}" if not tail else f"{ROUTED_CATEGORY}.{who}_{tail}"
    # 拼出来的码必须已经在 `ROUTED_CODES` 里登记过（否则 `errorstats` 那张表里没有它，
    # 这一笔就会掉进"没见过的东西不许编"那一档 —— 那比没有读数更坏）。
    # 没登记 ⇒ 退成裸类目名：`errorstats` 会把它读成"未归类"（看得见），而不是记到别的类目上。
    return code if code in ROUTED_CODES else ROUTED_CATEGORY


def _caller_role() -> str:
    """这一次工具调用是哪个角色发起的（空串 = 读不到，不是"没有角色"）。

    为什么从 `conductor.current_caller_role()` 现读：工具的形状里没有"我是谁"这一格
    （`TableContext.actor` 是装配期绑的常量 "tool"，不是发起人）。`conductor.calling_as`
    在 `AgentLoop._do_tool` 里包住每一次工具调用（`agent_loop.py::AgentLoop._do_tool`），所以生产路径上
    这一格总是有值；只读工具、脚本与单测里没有挂点 ⇒ 空串。
    这个值只「转交」给兜底方（"谁要求写这一条命题"），不替兜底方放宽它的判据：
    秘书那条路有"只有 B 能交命题内容"的规矩，路由把它原样传过去。
    """
    try:
        from ..conductor import current_caller_role
    except Exception:  # noqa: BLE001 —— 读不到就是读不到（空串），不编一个角色出来
        return ""
    try:
        return str(current_caller_role() or "")
    except Exception:  # noqa: BLE001
        return ""


def _caller_task_id() -> str:
    """这一次工具调用是哪个台账号发起的（空串 = 读不到，不是"零号"）。

    与 `_caller_role` 同一处挂点（`AgentLoop._do_tool` 的 `calling_as`），但它是
    `tasks` 行级过滤唯一能用的身份：角色名只说"我是哪一类代理"，说不了"我这一支
    是哪一棵子树"。空串 = 没有挂点（脚本 / 单测），`_visible_tasks` 会据此拒读，
    而不是把"不知道我是谁"折成"可以看全表"。
    """
    try:
        from ..conductor import current_task_id
    except Exception:  # noqa: BLE001 - 读不到就是读不到（空串），不编一个号出来
        return ""
    try:
        return str(current_task_id() or "")
    except Exception:  # noqa: BLE001
        return ""


def _caller_instance(store: Store | None, *, role: str, me: str) -> str:
    """这一次工具调用者的「实例标签」（`tasks` 板项投递式寻址的收件地址读法）。

    ## 为什么不能只读 `identity.current_instance()`

    那只是"召唤时点名的标签"，而实例身份有四个来源、优先次序是
    「名册名 > 召唤标签 > `tasks.instance` > 台账号」（`identity.resolve_identity`
    的模块 docstring）。真机上三种来源确实分叉过：`projects/lp-ball-12` 的
    `t-000092` / `t-000119` 台账行 `instance` 是空串、`t-000229` 的 `tasks.instance`
    是 `digest2`，而它们各自名册名是 `B2` / `B1` / `B3` —— 也正是它们收下的那三条
    板项行上写的收件实例。只读 `tasks.instance` 会让这三条对收件人永远读不到。

    所以这里与 `conductor._instance_of_task`（`ack_items` / `open_items_of` 的判据）
    和 `obligations._row_instance` 走同一条读法：`identity.resolve_identity` 是唯一
    来源；台账号兜底（`source == "task_id"`）「不算」实例标签（拿它当地址会让同一个
    实例换个号就收不到自己的项）。

    读不到（没有 store / 台账读不成 / 没有实例标签）⇒ 空串 = 这一档判不了 ⇒
    实例档不成立（fail-closed；父台账号那一档一个字都不受影响）。
    """
    if store is None or not str(me or ""):
        return ""
    try:
        from .. import identity as _IDENT

        got = dict(_IDENT.resolve_identity(store, str(role or ""), task_id=str(me)))
    except Exception:  # noqa: BLE001 - 读不成 = 这一趟没有实例标签（不是"实例是空"）
        return ""
    if str(got.get("source") or "") == "task_id":
        return ""
    return str(got.get("instance") or "").strip()


#: `tasks` 读侧的可见面：自己 + 直接下级 + 自己的父（父是向上的一格，不漏下去）
#: + 开给我的板项（`parent_task_id == 我` 或 `instance == 我的实例标签` 两种寻址写法）。
#: 为什么不是"自己整棵子树"：普通代理只能追一层（业主 2026-10-24 原话），给子树
#: 等于让 `table.list("tasks")` 变回那条绕过路径。为什么留父那一行：它是"我这一趟
#: 从哪来"，本来就在提示词里（`{{parent_task_id}}`），读它不增加任何可见面。
#:
#: 这一层深度**写死**在 `_is_visible_task_row` 的"直接下级"那一支里（`parent_task_id == 我`
#: 且 `kind == ""`）。改前它旁边还有一个"可见深度"常量，零读者（深度从来没从它读），
#: 2026-11-22（VISIBILITY-FIX ④）按"零读者 ⇒ 退役"删掉，行为一个字节没变。

# ---------------------------------------------------------------- `tasks` 的写侧判据
#
# 堵的是"通用写口能伪造任务台账"这个权限面缺口（D12，2026-10-27 实测）：
# `store.direct_write_refusal` 只拒那几张"有唯一写点"的表（`statements` /
# `dependencies` / `lit_candidates` / `conjectures` / `documents`），
# `tasks` 不在其中 —— 于是 `table.create(table="tasks")` 对任何角色都敞开。
#
# 这不是"参数校验"而是权限面：一条伪造的板项会让销号门的"板项没清"读数失真
# （`conductor_retire_child` 读的就是"名下还有几条 item_state != done"），也会让
# `Conductor._set_item` 的两条不变量（只许往后走 / 没 seen 不许 done）整个失效 ——
# 而盘上那一行看起来完全合法。
#
# 三条判据各有一个机器码（理由码进 `kind=`，拒信进 `error`）：
#   a) 板项只能由它的收件人自己落（`parent_task_id` 必须是调用者的台账号）；
#   b) 新行 / 补丁不许伪造收口（`item_state` 只许 queued，`item_close` 只许空）；
#   c) 不许绕过投递写"已读"（`item_state="seen"` 与 `seen_by` / `seen_step` 都拒）。
# 收口唯一的路仍是 `Conductor._set_item`（`conductor.ack` 与 `mark_item_seen` 的那两条）。
TASKS_POSTED_BY_THEIR_OWNER = "tasks_are_posted_by_their_owner"
TASKS_CLOSE_ONLY_THROUGH_THE_MACHINE = "tasks_close_only_through_the_item_state_machine"
TASKS_SEEN_ONLY_THROUGH_DELIVERY = "tasks_seen_only_through_delivery"


def _tasks_write_refusal(*, table: str, row: Mapping[str, Any],
                         op: str) -> ToolResult | None:
    """`tasks` 行的通用写口判据：返回 None = 放行，否则是受控拒绝的 `ToolResult`。

    `op` 只用于措辞（`create` / `update`）：两条路判的是同一件事 ——
    "这一笔改动替你改的是谁的任务台账"。

    三态纪律：判据只看调用上下文（`_caller_task_id` / `_caller_role`）与载荷。
    没有调用上下文（脚本 / 单测里没挂 `calling_as`）⇒ 一律拒（fail-closed）：
    "不知道是谁"不能读成"谁都可以"。
    """
    if str(table) != "tasks":
        return None
    payload = dict(row or {})
    me = _caller_task_id()
    role = _caller_role()
    where = "table.create" if op == "create" else "table.update"
    if not me:
        return fail(
            (f"{TASKS_POSTED_BY_THEIR_OWNER}：`{where}(table=\"tasks\")` 需要知道是哪一趟代理"
             "在写 —— 这一次没有调用上下文（没有台账号）⇒ 拒。"
             "任务台账的写者只有两条正路：`conductor.post_task`（给自己落一条活）与框架自己的"
             "收口路径（`conductor.ack` / `mark_item_seen` / `open_item`）。"),
            table="tasks", kind=TASKS_POSTED_BY_THEIR_OWNER)
    # ---- a) 只许给自己落项
    if "parent_task_id" in payload:
        owner = str(payload.get("parent_task_id") or "")
        if op == "create" or owner:
            if owner != me:
                return fail(
                    (f"{TASKS_POSTED_BY_THEIR_OWNER}：`parent_task_id` 是"
                     f"{owner or '（空）'}，不是你（{me}）⇒ 板项的收件人只能是调用者自己。"
                     "要让别人办一件事，走 `conductor.summon`（那条正路会自己建行、自己发号）。"),
                    table="tasks", kind=TASKS_POSTED_BY_THEIR_OWNER)
    elif op == "create":
        return fail(
            (f"{TASKS_POSTED_BY_THEIR_OWNER}：建 `tasks` 行必须写 `parent_task_id`（收件人 = 你自己 "
             f"{me}）—— 没有收件人的行是另一类东西（顶层运行由 `conductor` 发号），"
             "不是这里能建的。"),
            table="tasks", kind=TASKS_POSTED_BY_THEIR_OWNER)
    called_by = str(payload.get("called_by") or "")
    if called_by and role and called_by != role:
        return fail(
            (f"{TASKS_POSTED_BY_THEIR_OWNER}：`called_by` 是 {called_by!r}，而你这一趟是 "
             f"{role!r} ⇒ 板项的『谁开的』不许写成别人。"),
            table="tasks", kind=TASKS_POSTED_BY_THEIR_OWNER)
    row_role = str(payload.get("role") or "")
    if row_role and role and row_role != role:
        return fail(
            (f"{TASKS_POSTED_BY_THEIR_OWNER}：这一行的 `role` 是 {row_role!r}，而你这一趟是 "
             f"{role!r} ⇒ 只能给自己落项（给别人落项不是这条路的语义）。"),
            table="tasks", kind=TASKS_POSTED_BY_THEIR_OWNER)
    # ---- c) 不许绕过投递写"已读"
    state = str(payload.get("item_state") or "")
    if state == "seen" or payload.get("seen_by") or payload.get("seen_step") not in (None, ""):
        return fail(
            (f"{TASKS_SEEN_ONLY_THROUGH_DELIVERY}：`{where}` 不许写『已读』"
             "（`item_state=\"seen\"` / `seen_by` / `seen_step`）—— 那个读数只由投递那一拍"
             "（`Conductor.mark_item_seen`）写：谁在第几步读到的，是要被读的人自己说的。"),
            table="tasks", kind=TASKS_SEEN_ONLY_THROUGH_DELIVERY)
    # ---- b) 不许伪造收口
    if str(payload.get("item_close") or ""):
        return fail(
            (f"{TASKS_CLOSE_ONLY_THROUGH_THE_MACHINE}：`{where}` 不许写 `item_close`"
             "（`acked` / `completed`）—— 收口只有一处：`Conductor._set_item`，"
             "工具面走 `conductor.ack`。"),
            table="tasks", kind=TASKS_CLOSE_ONLY_THROUGH_THE_MACHINE)
    if state and state != "queued":
        return fail(
            (f"{TASKS_CLOSE_ONLY_THROUGH_THE_MACHINE}：新行 / 补丁里的 `item_state` 只许 "
             f"\"queued\"，收到 {state!r} —— 收口、接手、投递三档都只由状态机写"
             "（`_set_item`），通用写口不许替它走。"),
            table="tasks", kind=TASKS_CLOSE_ONLY_THROUGH_THE_MACHINE)
    return None


#: 通用写口改 / 删 `tasks` 行时的受控码：**目标行不是你的**。
#:
#: 与上面三条分开（不是第四个同族码）：那三条判**载荷**（你要把项种给谁 / 你要把行
#: 写成什么状态），这一条判**盘上那一行归谁** —— 两件事，两个码。
TASKS_ROW_NOT_YOURS = "tasks_row_is_not_yours"


def _tasks_row_is_mine(row: Mapping[str, Any], *, me: str) -> bool:
    """这一行 `tasks` 是不是"我自己那一行"（`tasks` 写侧的归属判据，唯一一处）。

    为什么不用读侧的 `_is_visible_task_row`：读侧还有"父那一行 / 直接下级的实例行 /
    开给我的板项"三档 —— 那三档是**看得见**，不是**能动**。写侧只认 `task_id == 我`：
    父改子、子改父都是"替别人收工"；板项收口唯一的路是 `Conductor._set_item`
    （工具面 `conductor.ack`），不是通用写口 —— 所以"开给我的板项"能读、不能改/删。
    """
    mine = str(me or "")
    return bool(mine) and str(row.get("task_id") or "") == mine


def _tasks_write_target_refusal(*, table: str, target: Mapping[str, Any] | None,
                                op: str = "update") -> ToolResult | None:
    """改 / 删 `tasks` 行之前的**目标行**判据：返回 None = 放行，否则受控拒绝。

    ## 改前（洞②与洞③的同一个根因）

    `table.update` 交给 `_tasks_write_refusal` 的是 `dict(patch)` —— 判的是"你要改成
    什么"，不是"你要改哪一行" ⇒ `table.update(tasks, id=任意行, patch={"detail": …})`
    全放行。`table.delete` 更彻底：三个写口里只有它**一处都没调** `_tasks_write_refusal`
    （`_RS.write_refusal` 对 `tasks` 立即返回 None，表级那道闸也不开这张表）⇒ 任何角色
    可删任意任务行。归属是**盘上那一行的事实**，所以判据必须在事务里、拿到 `target`
    之后生效（与 `rowscope.write_refusal` 同型：那边判的也是 `current` 不是载荷）。

    `op` 只用于措辞（`update` / `delete`）：两条路判的是同一件事 ——
    "这一笔动的是谁那一行"。`target is None` 不在这里拒：那一档由调用方自己的
    `not_found` 说（这里不抢那句话）。
    """
    if str(table) != "tasks":
        return None
    me = _caller_task_id()
    where = f"table.{str(op or 'update')}"
    if not me:
        return fail(
            (f"{TASKS_ROW_NOT_YOURS}：`{where}(table=\"tasks\")` 需要知道是哪一趟代理在动这一行"
             " —— 这一次没有调用上下文（没有台账号）⇒ 拒。"),
            table="tasks", kind=TASKS_ROW_NOT_YOURS)
    if target is None:
        return None
    if _tasks_row_is_mine(target, me=me):
        return None
    tid = str(target.get("task_id") or "")
    parent = str(target.get("parent_task_id") or "")
    return fail(
        (f"{TASKS_ROW_NOT_YOURS}：`{where}(table=\"tasks\")` 要动的是 {tid!r}"
         f"（`parent_task_id` = {parent!r}），不是你这一趟（{me}）那一行 ⇒ 拒。"
         "任务台账的每一行只有它自己那一趟能动：父 / 直接下级 / 开给别人的板项看得见，"
         "不等于动得了。派活走 `conductor.summon` / `conductor.post_task`，"
         "收口走 `conductor.ack`（状态机是 `Conductor._set_item` 那一处）。"),
        table="tasks", id=tid, kind=TASKS_ROW_NOT_YOURS)


def _is_board_item_for_me(row: Mapping[str, Any], *, me: str, role: str,
                          instance: str = "") -> bool:
    """这一行板项（`kind` 非空）是不是"开给我这一趟的"（`tasks` 读侧的 owner 档）。

    ## 两种寻址写法都认（2026-11-22，BOARD-ADDR-FIX）

    板项行的收件地址在盘上有两种写法，写侧两条路都在用：

    ① 「展开式」：`parent_task_id` = 收件人的台账号（D89）。历史行几乎全是这一种，
       同一条判据在 `Conductor.open_items_by_parent` / `_item_authority` /
       `open_item(..., parent_task_id=…)` 的每个调用点上。
    ② 「投递式」：`parent_task_id = None` + `instance` = 收件实例标签（K9）。两个写点：
       - opener 在收件人「不在飞」时写（`obligations.ensure_resubmit` /
         `obligations.ensure_registration` 的 `open_item(parent_task_id=None,
         recipient_instance=…)`）；
       - 角色地址的项被投递那一刻由 `Conductor._set_item` 领取（`state="seen"` 时把
         投递实例写进 `instance` 的那一支）。

    改前这里只比 `parent_task_id == 我` ⇒ ② 的行对收件人「读不到」：真机
    `projects/lp-ball-10` 的 B1（台账号 `t-000086`）对自己的义务项 `t-000091`
    （`instance=B1`、`parent_task_id=None`）调 `table.get` 是 `found=false`
    （`temp/boardaddr/REPORT.md` ① 有该 run 的 `steps[28]`）。

    ## `instance` 怎么比（逐字相等；取证见 `temp/boardaddr/REPORT.md` ②）

    - 全仓只有一种比法：`conductor.open_items_for`（`row_inst == want`）、
      `open_items_of`（`== instance`）、`ack_items`（`addressed == mine_instance`）、
      `rowscope.visible`（`got["instance"] == my_instance`）「都是逐字 `==`」；
      没有任何一处对实例标签做 `lower()` / `casefold()` / 角色前缀剥离；
    - 盘上实际标签是自由文本（`B1` / `B2` / `b-reg-p12-1` / `register-ap-proof` /
      `b-batch4-1`），大小写与连字符都有意义 ⇒ 两边 `.strip()` 之后逐字相等；
    - `instance` 与 `role` 两格必须同时成立（行上的 `role` 是收件角色）：号撞上而
      角色不同只可能是写错行 / 号复用。行上 `role` 为空（历史行）⇒ 不拦。

    ## 2026-11-17（INV2 钉死的第二处；证据 `temp/inv2/REPORT.md` §2.3）

    改前 `_visible_tasks` 只认"`kind == ""` 的直接下级"，板项行一律排除在可见面外。
    后果不是"少看一条"，而是"义务的收件人看不见自己的义务正文"：真机
    `projects/lp-ball-6` 上 B 的 `table.get(tasks, "t-000079")` 回 `found=false`
    （`table.list(tasks)` 只回 2 行），它只能去 `fs.search` 翻 `events.jsonl` 的原文。
    """
    if not str(row.get("kind") or ""):
        return False
    mine = str(me or "")
    by_parent = bool(mine) and str(row.get("parent_task_id") or "") == mine
    my_instance = str(instance or "").strip()
    by_instance = bool(my_instance) and str(row.get("instance") or "").strip() == my_instance
    if not (by_parent or by_instance):
        return False
    row_role = str(row.get("role") or "")
    return not row_role or not role or row_role == role


class _TasksNoIdentity(ToolError):
    """读 `tasks` 却没有台账号（身份判不了）—— 只是给读口一个可捕的**那一档**。

    为什么要有单独一类而不是直接用 `ToolError`：`table.list` 在身份判不了时**仍然**要给出
    `meta.row_scope="unknown"`（否则"没查成"与"表里没有行"在读的人那里又折成同一件事），
    而注册表的通用兜底（`base.py` 的 `except ToolError` → `fail(kind="tool_error")`）没有
    这一格可带。读口捕这一档，再把 `_scope_meta(...)` 的读数放进 `fail(...)` 的 meta。

    读数**不在异常里自带一份**：三态只有一个出口（`_tasks_scope_meta`）。异常自带一份
    等于同一格有两个来源 —— 打桩打掉一处、另一处还在，判据就测不到它该测的东西。
    """


def _tasks_no_identity_error() -> ToolError:
    """读 `tasks` 却没有台账号时的受控错误（`table.list` / `table.get` 共用的同一句话）。

    做成函数而不是两处各写一遍：`get` 与 `list` 在"没身份"这一档必须给出**同一句话**
    —— 两个读口两套措辞，读的人会以为它们是两条规矩。

    返回的是 `_TasksNoIdentity`（`ToolError` 的子类）：普通调用方照旧只把它当
    `ToolError` 捕，而 `table.list` / `table.count` / `table.search` 那一支会顺手把
    `_scope_meta(...)` 的读数（`unknown`）带进 `fail(...)` 的 meta。
    """
    return _TasksNoIdentity(
        "tasks 全表只有主控 M 能读；非主控角色必须带着自己的台账号来读，"
        "而这一次调用没有台账号 ⇒ 本次没查成（不按全表兜底）。"
        "看自己的直接下级用 trace.children；要看更深的分支请向 M 请求："
        "conductor.escalate(need=\"深看请求：…\", kind=\"other\")"
    )


def _tasks_parent_of(rows: Iterable[Mapping[str, Any]], me: str) -> str:
    """「我」那一行的父号（同号多行取最后一行，与原先 `by_id` 的后者覆盖前者同口径）。

    为什么要遍历全表而不是只看手边这一行：父那一行是「我从哪来」的锚点，而它只能从
    **我自己那一行**读出来。在手边只有一行（`table.get` 改前传的 `[row]`）时，这个函数
    恒得空串 ⇒ 「父那一行」那一档永不成立 —— 那正是洞①。
    """
    parent = ""
    for r in rows:
        if str(r.get("task_id") or "") == str(me or ""):
            parent = str(r.get("parent_task_id") or "")
    return parent


def _is_visible_task_row(row: Mapping[str, Any], *, role: str, me: str,
                         parent: str, instance: str = "") -> bool:
    """这一行 `tasks` 该不该给「我」看 —— `table.list` 与 `table.get` 共用的**唯一判据**。

    四档（与 `_visible_tasks` 的口径逐条对应，不另写一份）：
    - 主控 M：全表；
    - 自己那一行 / 自己的父那一行；
    - 我的直接下级（`parent_task_id == 我` 且 `kind == ""` 的实例行）；
    - 开给我的板项（`_is_board_item_for_me`：`parent_task_id == 我` 或
      `instance == 我的实例标签` 两种寻址写法）。

    `table.get` 必须走这一处而不是把目标行切片再喂给 `_visible_tasks`：后者要从全部行里
    找"我自己那一行"才能算出父号，切片上永远找不到（洞①的根因）。
    """
    if str(role or "") == S.CONDUCTOR_ROLE:
        return True
    tid = str(row.get("task_id") or "")
    if tid == str(me or "") or (parent and tid == str(parent)):
        return True
    if str(row.get("parent_task_id") or "") == str(me or "") and not str(row.get("kind") or ""):
        return True
    return _is_board_item_for_me(row, me=me, role=role, instance=instance)


def _visible_tasks(rows: Iterable[Mapping[str, Any]], *, role: str,
                   task_id: str, instance: str = "") -> list[dict[str, Any]]:
    """`tasks` 的读侧过滤（业主 2026-10-24 裁定的执行点）。

    四条口径：
    - 主控 M：全表（它能想追几层追几层；全树的正路是 `conductor.watch`）；
    - 非 M 且有台账号：自己那一行 + 直接下级（`parent_task_id` 等于我、且
      `kind == ""` 的实例行）+ 自己的父那一行 + 开给我的板项
      （`_is_board_item_for_me`，两种寻址写法都认）；
    - 非 M 且没有台账号：受控拒绝。不许"没挂身份就按全表读"——那正是这次要关的
      那条路（`table.get` / `table.list` / `table.search` / `table.count` 都经
      `_rows`，所以关在这一处就够）。

    为什么板项不算"直接下级"、却要单独给 owner 一档：`tasks` 里板项（`kind` 非空）的
    `parent_task_id` 口径是"收件人的编号"（D89），把它们当子代理会让"我的直接下级"
    多出一批通报项（与 `Conductor._children_of` 同一条出身过滤）。但"不算下级"不等于
    "收件人也不该看见"——反过来，那一行正是它这一趟要处置的活。所以两件事分开：
    实例轴只给 `kind == ""`（可见面一个字没放宽），板项轴只给收件人自己的那几行
    （`parent_task_id == 我` 或 `instance == 我的实例标签`；别人的板项照旧看不见）。

    每一行的判定只走 `_is_visible_task_row`（与 `table.get` 同一处）：这里只负责
    "把父号算出来、再逐行问它"，不另写一套条件 —— 两个读口各写一套正是洞①的形态。
    `instance` 由调用方（`_rows`）用 `_caller_instance` 只解析一次再传进来：逐行解析
    会把一次名册读放大成 N 次。
    """
    if str(role or "") == S.CONDUCTOR_ROLE:
        return [dict(r) for r in rows]
    me = str(task_id or "")
    if not me:
        raise _tasks_no_identity_error()
    # 先落成一份列表：父号那一趟要遍历全部行，筛选那一趟还要再走一遍（入参可能是生成器）。
    # 只做浅拷贝，不为每行 `dict(...)` 造副本。
    table_rows = list(rows)
    parent = _tasks_parent_of(table_rows, me)
    return [dict(r) for r in table_rows
            if _is_visible_task_row(r, role=role, me=me, parent=parent,
                                    instance=instance)]


def _visible_task_row(row: Mapping[str, Any], *, role: str, task_id: str,
                      all_rows: Iterable[Mapping[str, Any]], instance: str = "") -> bool:
    """`table.get` 的可见面：按**目标行本身**判（与 `table.list` 同一判据、同一真身）。

    洞①的修法：改前这里是 `_visible_tasks([row], …)` —— 把"目标行"当成"全表"喂进去，
    于是 `_visible_tasks` 找不到"我自己那一行"，父号恒空 ⇒ 父那一行永远 `found=false`
    （而 `table.list` 上它是可见的：同一判据在两个读口上给出两个答案）。
    现在父号从 `all_rows`（整张表的快照）里算，判据本身复用 `_is_visible_task_row`。
    """
    role_s = str(role or "")
    me = str(task_id or "")
    if role_s == S.CONDUCTOR_ROLE:
        return True
    if not me:
        raise _tasks_no_identity_error()
    return _is_visible_task_row(row, role=role_s, me=me,
                                parent=_tasks_parent_of(all_rows, me),
                                instance=instance)


def _visible_own_detail(instance: str) -> str:
    """`visible-own` 那一档的 detail：四档依据 + 这一次实例标签的读数。

    实例标签读不到是**一档要明说的读数**（板项的"投递式"寻址那一半算不出来），
    不是"实例是空"：写清楚它，读的人才知道自己为什么少看见几条。
    """
    label = (f"我的实例标签是 {instance!r}" if str(instance or "")
             else "实例标签没读到 ⇒ 板项只认 `parent_task_id` 那一档")
    return f"{_ROW_SCOPE_VISIBLE_OWN_BASIS}；{label}"


def _tasks_target_row(rows: Iterable[Mapping[str, Any]], *, id_field: str,
                      id: str) -> Mapping[str, Any] | None:
    """按主键在**收窄之前**的那份快照里找目标行 —— 「有但看不见」与「没有这一行」的唯一分界。

    为什么不能拿"收窄前 − 收窄后"的差来判目标行：那个差是**整表**被藏了几行，与目标是
    哪一行无关（孩子去读兄弟的号时，它等于"表里所有别人的行"）。单行读口要回答的是
    "目标行在不在盘上"：在盘上却读不到 ⇒ 存在但不可见；盘上找不到 ⇒ 真没有。
    这是 `table.get` 的 `found=false` 唯一允许问存在性的地方（反真空判据就钉在这一处：
    把它打桩成恒 `None`，`hidden_by_scope=1` 那一档必须变红）。

    只按主键相等找（与改前 `for row in table_rows: if row.get(idf) != id` 同口径），
    不在这里做任何可见性判断 —— 那是 `_is_visible_task_row` 的事，两件事分开才能
    各自被打桩、各自被证伪。
    """
    for row in rows:
        if row.get(id_field) == id:
            return row
    return None


def _tasks_target_hidden(target: Mapping[str, Any] | None, *,
                         table_rows: Sequence[Mapping[str, Any]],
                         role: str, me: str, instance: str) -> int:
    """单行口径的 `hidden_by_scope`：`1` = 目标行在盘上但不可见，`0` = 盘上没有这一行。

    `None`（判不了）不从这里产生：它只在 `_tasks_scope_meta` 的 `unknown` 那一档出现
    （身份 / 台账读不成），因为那时可见面本身算不出来 —— 让这个函数再返回 `None`
    等于同一格有两个来源。

    可见性仍只问 `_is_visible_task_row`（与 `table.list` / `table.get` 的正路同一处）：
    这里只决定"问哪一行"，不另写一套判据。目标行不可见时调用方已经拿不到它
    （`table.get` 的正路先过了同一判据），所以这一次复算只是为了让读数自己站得住
    —— 打桩掉正路那一处，读数也不会跟着说谎。
    """
    if target is None:
        return 0
    if str(role or "") == S.CONDUCTOR_ROLE:
        return 0
    me_s = str(me or "")
    visible = _is_visible_task_row(target, role=str(role or ""), me=me_s,
                                   parent=_tasks_parent_of(table_rows, me_s),
                                   instance=str(instance or ""))
    return 0 if visible else 1


def _tasks_scope_meta(ctx: TableContext, *,
                      rows: Sequence[Mapping[str, Any]] | None = None,
                      narrowed: int | None = None,
                      role: str | None = None, me: str | None = None,
                      instance: str | None = None,
                      target: Any = _NO_TARGET,
                      with_why: bool = True) -> dict[str, Any]:
    """`tasks` 的收窄三态读数（`meta.row_scope` / `row_scope_detail` / `hidden_by_scope`）。

    ## 三态
    - `workspace`：主控 M（`tasks` 上唯一"看整表"的角色）⇒ `hidden_by_scope=0`；
    - `visible-own`：非 M 且台账号读得到 ⇒ 按 `_is_visible_task_row` 的四档收窄，
      `hidden_by_scope` 见下（两种口径）；
    - `unknown`：判不了 —— 非 M 而**没有台账号**（身份解析失败），或 `tasks` 台账读不成。
      `hidden_by_scope=None`（不是 0）：那一格写 0 会把"没查"说成"一行都没藏"。

    ## `hidden_by_scope` 的两种口径（由 `target` 选，同一处真身）

    1. **聚合口径**（`target` 没给，`table.list` / `count` / `search` 用）：
       `hidden_by_scope = 盘上行数 − 可见行数`，回答"整页被收窄掉几行"。
    2. **单行口径**（`target` 给了，`table.get` 的两个分支都用它）：
       `hidden_by_scope = 1 / 0`，回答"**这一行**是不是盘上有、你看不见"。
       目标行不在盘上（`target is None`）⇒ 0；在盘上而不可见 ⇒ 1。
       `table.get` 取到行时目标行可见 ⇒ 恒 0。

    为什么 `table.get` 的成功分支也要走单行口径：同一个 `hidden_by_scope` 在一支钩子里
    是"这一行藏没藏"、在另一支里是"整表藏了几行"，读的人就分不出这个 1 是在说谁 ——
    而那正是本批要消掉的那种"两套口径"。整表藏了几行仍由 `table.list` / `count` 给。

    `with_why` 只对单行口径有效：`found=false` 要一句"为什么没拿到"，`found=true` 上
    那句话没有位置（写上去就会是一句假话）。

    为什么单行读口不能沿用聚合差：那个差恒等于"表里所有别人的行"，与目标行无关。
    孩子去读兄弟的号时，聚合差是"我被藏了 N 行"，而它真正要问的是"我读的**这一行**
    是藏起来了还是没有" —— 两个问题在 `found=false` 上折成同一个读数，就等于没修
    （真机里模型正是靠这一格决定要不要去 `conductor.escalate` 的）。

    ## 为什么 `hidden_by_scope` 用同一份快照算
    `rows` 由调用方从 `_rows(..., raw_out=...)` 里带过来（收窄**之前**的那一份）。
    看不见的行数与可见面必须来自同一瞬间：分两次读表，中间别人写一行，那个差就
    不是"被收窄掉的行数"了。`target` 也必须来自同一份快照（`table.get` 在收窄前
    那份里按主键找），否则"盘上有没有这一行"与"可见面"来自两个瞬间。

    ## 它不回答什么
    它只按**可见面**数，不按 `filter` 数：`total` 是"过滤 + 收窄"之后的数，而
    `hidden_by_scope` 问的是"收窄藏了几行" —— 两格各自回答一个问题，混在一起
    就又回到"读的人只能猜"。
    """
    target_mode = target is not _NO_TARGET

    def _reading(scope: str, detail: str, hidden: int | None) -> dict[str, Any]:
        """三态共用的一个出口：`target` 档另带 `why`（`table.get` 才需要那一句）。

        `why` 只在单行口径里出现：聚合口径的读者看到的是条数，方向自己就看得出来；
        单行口径只有 1 / 0，没有一句"为什么"时仍要靠猜。
        """
        out: dict[str, Any] = {"row_scope": scope,
                               "row_scope_detail": detail,
                               "hidden_by_scope": hidden}
        if target_mode and with_why:
            out["why"] = _tasks_get_why(scope, hidden)
        return out

    role_s = _caller_role() if role is None else str(role)
    if role_s == S.CONDUCTOR_ROLE:
        return _reading(ROW_SCOPE_WORKSPACE, _ROW_SCOPE_WORKSPACE_DETAIL, 0)
    me_s = _caller_task_id() if me is None else str(me)
    if not me_s:
        return _reading(ROW_SCOPE_UNKNOWN, _ROW_SCOPE_UNKNOWN_IDENTITY_DETAIL, None)
    try:
        table_rows = list(rows) if rows is not None else list(ctx.store.rows("tasks"))
    except Exception:  # noqa: BLE001 - 读不成 = 判不了（不是「表里没有行」）
        return _reading(ROW_SCOPE_UNKNOWN, _ROW_SCOPE_UNKNOWN_TABLE_DETAIL, None)
    if instance is None:
        instance = _caller_instance(ctx.store, role=role_s, me=me_s)
    if target_mode:
        hidden = _tasks_target_hidden(target, table_rows=table_rows, role=role_s,
                                      me=me_s, instance=str(instance or ""))
    else:
        if narrowed is None:
            narrowed = len(_visible_tasks(table_rows, role=role_s, task_id=me_s,
                                          instance=instance))
        hidden = max(0, len(table_rows) - int(narrowed))
    return _reading(ROW_SCOPE_VISIBLE_OWN, _visible_own_detail(str(instance or "")), hidden)


def _scope_meta(ctx: TableContext, table: str, *,
                rows: Sequence[Mapping[str, Any]] | None = None,
                narrowed: int | None = None,
                role: str | None = None, me: str | None = None,
                instance: str | None = None,
                target: Any = _NO_TARGET,
                with_why: bool = True) -> dict[str, Any]:
    """`meta` 里「这一页为什么少了几行」的读数（本模块唯一出口，四个读口共用）。

    - `tasks`：三态 `row_scope` + `row_scope_detail` + `hidden_by_scope`（`_tasks_scope_meta`）；
      给了 `target` 就走单行口径（`table.get`：1/0；`found=false` 那一档另带 `why`）；
    - 有行级归属的表（`experiments` / `documents`）：沿用 `_row_scope_reading` 的旧文案；
    - 别的表：空（这些表不收窄，没有可说的；给一格恒空的值只会让读的人去猜它的意思）。
    """
    if table == "tasks":
        return _tasks_scope_meta(ctx, rows=rows, narrowed=narrowed,
                                 role=role, me=me, instance=instance,
                                 target=target, with_why=with_why)
    if _RS.owned(table):
        return {"row_scope": _row_scope_reading(table)}
    return {}


def _direct_write_intent(table: str, op: str, payload: Mapping[str, Any]) -> str:
    """从这一次写请求读出"想做的那件事"（`store.DIRECT_WRITE_ROUTES` 的第 3 列）。

    读不出来 ⇒ 空串 ⇒ 兜底不接管（"猜一个入口"等于换判据，比拒更坏）。
    口径：
      - `table.create`：`statements` / `dependencies` ⇒ register；`lit_candidates` ⇒ add；
      - `table.delete`：⇒ withdraw（`lit_candidates` 的"删掉"必须表现为"撤掉"）；
      - `table.update`：看载荷里的 `status` 与理由栏（admitted ⇒ admit、rejected /
        `reject_reason` ⇒ reject、withdrawn / `withdrawn_reason` ⇒ withdraw），其余 ⇒ 空串。
    """
    name = str(table or "")
    kind = str(op or "")
    if kind == "delete":
        return "withdraw"
    if kind in ("create", "update"):
        if name == "statements":
            # 新建 / 改 / 升档都走秘书那一条（它自己按 statement_full 查重、按 verifications 升档）
            return "register"
        if name == "dependencies":
            # 登记一条边可以兜底；"就地改一条已登记的边"没有正路（改来源就是另一条边），
            # 故意给它一个读不出入口的意图名 —— 于是它落到"兜底不接管"那一档。
            return "register" if kind == "create" else "amend"
        if name == "lit_candidates":
            if kind == "create":
                return "add"
            got = dict(payload or {})
            status = str(got.get("status") or "").strip()
            if status == "admitted":
                return "admit"
            if status == "rejected" or str(got.get("reject_reason") or "").strip():
                return "reject"
            if status == "withdrawn" or str(got.get("withdrawn_reason") or "").strip():
                return "withdraw"
            return ""
    return ""


def _routed_shape(*, backstop: str, entry: str, table: str, state: str,
                  what_happened: str, row: Mapping[str, Any] | None = None,
                  landed_id: str = "", changes: Sequence[Any] = (),
                  requested_id: str = "", dropped_keys: Sequence[str] = (),
                  refused: str = "", detail: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """一次兜底处置的完整读数（三态共用同一个形状，读的人不用猜缺了哪一格）。

    `backstop` 是"谁兜的底"（`secretary` / `literal`），`routed_to` 是那条正路的入口名，
    `routed_from` 固定是 `direct_write`（这次请求本来走的是通用写口）。
    成功与失败只在 `state` / `refused_by_backstop` 两格上分叉 —— 所以读的人不必
    从两套键名里推断"这到底成没成"。
    """
    payload: dict[str, Any] = {
        "backstop": str(backstop),
        "routed_to": str(entry),
        "routed_from": "direct_write",
        "table": str(table),
        "state": str(state),
        "what_happened": str(what_happened),
        "row": dict(row) if isinstance(row, Mapping) else None,
        "id": str(landed_id),
        "requested_id": str(requested_id),
        "changes": list(changes or ()),
        "dropped_keys": list(dropped_keys or ()),
        "refused_by_backstop": str(refused),
        # 秘书那一档另外留一个同名键（业主 2026-10-24 第一条裁定逐字用的是 "refused_by_secretary"）。
        "refused_by_secretary": str(refused) if str(backstop) == "secretary" else "",
    }
    if detail:
        payload["detail"] = dict(detail)
    return payload


def _routed_ok(*, backstop: str, entry: str, table: str, what_happened: str,
               row: Mapping[str, Any] | None = None, landed_id: str = "",
               changes: Sequence[Any] = (), requested_id: str = "",
               dropped_keys: Sequence[str] = (),
               detail: Mapping[str, Any] | None = None,
               extra: Mapping[str, Any] | None = None) -> ToolResult:
    """兜底方办成了：`ok=True`，`data` 是上面那个形状。

    为什么 `error` 那一格也带一句（`ok` 仍然是 True）：`errorstats` 那份按码归类的读数
    只读 `result.error` / `warn` / `problem` / `kind` 这几个通道（见 `errorstats._step_text`），
    而"这一笔被兜底接管了"正是业主第 3 条要计的事件。所以那一格写的是接管读数、
    不是失败：`ok=True` 说明这条路走通了。正文里逐字写明这一点，避免模型把
    "有人兜底"读成"我做错了"。

    `extra`（2026-11-02 加）是"这一笔顺手办成的另一件事"的读数（今天只有一处：
    放弃命题时作废名下重送义务，键是 `abandon`）。不给就一个键都不多 —— 老调用点的
    返回形状逐字不变。
    """
    data = _routed_shape(backstop=backstop, entry=entry, table=table, state="routed",
                         what_happened=what_happened, row=row, landed_id=landed_id,
                         changes=changes, requested_id=requested_id,
                         dropped_keys=dropped_keys, detail=detail)
    if extra:
        data.update({str(k): v for k, v in extra.items()})
    note = (f"{_route_code(backstop)}：{what_happened}"
            "（这一格是兜底读数，不是失败读数：ok=true 就是'系统替你办成了'）")
    return ToolResult(True, data, note, {"kind": _route_code(backstop),
                                         **{k: v for k, v in data.items()
                                            if k not in ("row", "detail")}})


def _routed_refused(*, backstop: str, entry: str, table: str, why: str,
                    changes: Sequence[Any] = (), requested_id: str = "",
                    dropped_keys: Sequence[str] = (),
                    detail: Mapping[str, Any] | None = None) -> ToolResult:
    """兜底方自己拒了：理由原样带回（不翻译、不裁剪、不指路）。"""
    data = _routed_shape(backstop=backstop, entry=entry, table=table,
                         state="refused_by_backstop",
                         what_happened="系统替你转交过，兜底方按它自己的判据拒了；这一笔没有落盘",
                         changes=changes, requested_id=requested_id,
                         dropped_keys=dropped_keys, refused=why, detail=detail)
    return fail(f"{_route_code(backstop, 'refused')}：{why}",
                kind=_route_code(backstop, "refused"),
                **{k: v for k, v in data.items() if k not in ("row", "detail")},
                detail=dict(detail or {}))


def _route_unavailable(*, backstop: str, entry: str, table: str, why: str,
                       requested_id: str = "") -> ToolResult:
    """兜底方不可达 / 这一格没实现：`state="unknown"`，不许折成成功（三态纪律）。"""
    data = _routed_shape(backstop=backstop, entry=entry, table=table, state="unknown",
                         what_happened="系统没接上兜底方：这一笔既没落盘、也没被它判过（unknown）",
                         requested_id=requested_id, refused="",
                         detail={"why": why})
    return fail(f"{_route_code(backstop, 'unavailable')}：兜底方不可达（{why}）"
                "⇒ 这一笔按'没查成'读，不是'办成了'。",
                kind=_route_code(backstop, "unavailable"),
                **{k: v for k, v in data.items() if k not in ("row", "detail")},
                detail=dict(data.get("detail") or {}))


def _direct_write_disposal(ctx: TableContext, *, table: str, op: str,
                           payload: Mapping[str, Any], id: str = "",
                           idf: str = "") -> ToolResult | None:
    """通用写口碰到"只能经正路写"的表时，先算一次处置。返回 None = 照常写。

    调用点在三个写口的入口（`table_create` / `table_update` / `table_delete`），
    在进事务之前 —— 兜底方自己会开它自己的事务，两层事务叠在一起会死锁
    （`filelock` 不可重入），所以顺序必须是"先处置、后决定要不要自己写"。
    """
    name = str(table or "")
    if not _store_mod.direct_write_refusal(name):
        return None          # 不是禁区表：一个字节都不干预
    if str(op or "") == "delete" and name != "lit_candidates":
        # 删除不制造证据：`statements` / `dependencies` / `documents` 的行删掉不算"直写"
        # （判据同 `Store.tx` 提交块那一段：只有 delete 的那一笔放行）。`lit_candidates`
        # 是唯一的例外 —— 它的"删掉"必须表现为"撤掉"，所以走下面的兜底。
        return None
    if name in _store_mod.DOCUMENT_WRITE_TABLES:
        # 稿件台账只有一个写点：`doc.build_document`（成文门 + 引用核对 + proof 证据锚）。
        # 这里给模型可读的那一份拒信（判据本体仍是 `store.direct_write_refusal`，
        # 不抄第二遍）；位置在路由解析之前：这张表没有"兜底方"可转交 —— 正路是一条
        # **动作**（`doc.build_document` / `doc.write_mapping`），不是"换个写法的行"。
        # 2026-11-17 DOCGATE2：真机探针 `temp/docgate1/PROOF-third-path.txt` ③ 里
        # `table.create(table="documents", …)` 零签、零地基、引用不存在的 `stmt:000000`
        # 都 `ok=True`，而它写下的 `markdown_path` 在盘上根本不存在。
        return fail(_store_mod.direct_write_refusal(name), table=name,
                    kind=_store_mod.DIRECT_WRITE_REFUSED, actor_role=_caller_role())
    if name == "statements" and not _statements_are_registered_by_b(_caller_role()):
        # F 与其余非 B 角色对这张表的直写一律受控拒绝：它们没有"五元位 / 依赖面 /
        # 非平凡度 / 洗名"那四件活，路由到秘书也只会被秘书的角色判据拒一次。
        # 位置在 `_NOT_ROUTABLE_KEYS` 之前：带 `bits` 的载荷也归这一档（它同样是直写）。
        return fail(f"{STATEMENTS_REGISTERED_BY_B}：{STATEMENTS_BY_B_REFUSAL}",
                    table=name, kind=STATEMENTS_REGISTERED_BY_B,
                    actor_role=_caller_role())
    if name in _store_mod.CONJECTURE_WRITE_TABLES:
        # 猜想台账只有一个写点（产出侧：E 的实验 / F 的稿命题 / B 的收录）。
        # 这里给模型可读的那一份拒信（判据本体仍是 `store.direct_write_refusal`，不抄第二遍）；
        # 位置在路由解析之前：这张表没有"兜底方"可转交 —— 没有任何角色有"立一条猜想"这个动作。
        return fail(_store_mod.direct_write_refusal(name), table=name,
                    kind=_store_mod.DIRECT_WRITE_REFUSED, actor_role=_caller_role())
    keys = {str(k) for k in (payload or {}) if not str(k).startswith("_")}
    if op and str(op) == "update" and idf and str(idf) in keys and str(payload.get(idf)) != str(id):
        # 改主键 = 把 delete+create 伪装成 update（所有外键都指向旧代号）⇒ 不接管。
        return fail(
            f"不允许修改主键 {idf}（{id} → {payload.get(idf)}）。"
            "主键是外键的锚点，改了会让所有引用它的行变成悬空引用。",
            table=name, id=id, kind="primary_key_change",
        )
    wild = sorted(_NOT_ROUTABLE_KEYS & keys)
    if wild:
        return fail(
            f"{_store_mod.DIRECT_WRITE_REFUSED}：这一笔要写 {wild} —— "
            "那几格是写入期现算的派生面（五元位）与别人的签名 / 审计面，"
            "手写它等于把推导整条跳过，所以兜底不接管它。整笔不写：盘上一个字节都没变。",
            table=name, kind=_store_mod.DIRECT_WRITE_REFUSED, wild_keys=wild,
        )
    if (str(op or "") == "update" and "proof_text" in keys and "statement_full" not in keys):
        # 这一格的拒信改过一次（2026-10-27，业主裁定 D7）：改前写着"证明正文变了就是
        # 另一条命题，不能就地替换已登记的那一份"—— 那句话与框架的实际能力相反。
        # `statements.proof_text` 是可以就地被覆盖的（正路是 B 的
        # `own.register_statement`：同一条 `statement_full` + 新的 `proof_text`，
        # 旧正文进 `proof_history`、旧签转 stale、需 V 重签）。真机上模型读到这句
        # "不能就地替换"，就在 handoff 里写"本面内无改行写口"、把整条链停在墙前。
        # 拒信要指回真有的做法，不能把模型劝到墙角。
        return fail(
            f"{_store_mod.DIRECT_WRITE_REFUSED}：`table.update` 改不了 `proof_text` —— "
            "这一格只有一条正路，不是这里的通用写口：再交一次 "
            "`own.register_statement`（`statement_full` 与在册那一行相同 + 新的 "
            "`proof_text`）。秘书判它同一条命题 ⇒ 就地覆盖 canonical 正文，旧正文整段"
            "进那一行的 `proof_history`（每条带 `sha`/`at`/`replaced_by`），盖在旧正文上的"
            "那一签读侧转 stale（台账里那一签不删，需要 V 重签）。整笔不写："
            "盘上一个字节都没变。",
            table=name, kind=_store_mod.DIRECT_WRITE_REFUSED, wild_keys=["proof_text"],
        )
    intent = _direct_write_intent(name, op, payload)
    route = _store_mod.direct_write_route(name, intent)
    if route is None:
        if name == "dependencies" and str(op or "") == "update":
            return fail(_wild_road_reason(
                name,
                "依赖边没有「就地改」这一条正路 —— 换一个来源就是另一条边，"
                "不是把这条边改掉（它的 status 由核对那一步写，不由通用写口写）。"),
                table=name, kind=_store_mod.DIRECT_WRITE_REFUSED, intent=intent)
        return fail(_wild_road_reason(
            name,
            f"这一笔的意图读不出来（动作 {op!r}，载荷键 {sorted(keys)}）⇒ "
            "系统不替你猜该走哪一条正路。要做的那件事得写进载荷"
            "（例如目标状态与受控理由码），再交一次。"),
            table=name, kind=_store_mod.DIRECT_WRITE_REFUSED, intent=intent)
    return _route_direct_write(ctx, route=route, table=name, op=str(op or ""),
                               payload=payload, id=id, idf=idf)


def _route_direct_write(ctx: TableContext, *, route: tuple[str, str, str, str, str],
                        table: str, op: str, payload: Mapping[str, Any],
                        id: str = "", idf: str = "") -> ToolResult:
    """按 `store.DIRECT_WRITE_ROUTES` 那一行把请求交给兜底方（分发器）。"""
    backstop, _intent, entry = route[1], route[2], route[3]
    if backstop == "secretary":
        return _route_to_secretary(ctx, entry=entry, table=table, op=op,
                                   payload=payload, id=id, idf=idf)
    if backstop == "literal" and table == "dependencies":
        return _route_to_dependency_register(ctx, entry=entry, payload=payload)
    if backstop == "literal" and table == "lit_candidates":
        return _route_to_lit_backstop(ctx, entry=entry, intent=_intent,
                                      payload=payload, id=id)
    if backstop not in _store_mod.DIRECT_WRITE_BACKSTOPS:
        return _route_unavailable(backstop=str(backstop), entry=str(entry), table=table,
                                  why=(f"兜底方 {backstop!r} 不在 "
                                       f"{sorted(_store_mod.DIRECT_WRITE_BACKSTOPS)} 里"))
    # 表里登记了兜底方、实现没接上：unknown（不许折成成功，也不许折成"拒"）
    return _route_unavailable(backstop=str(backstop), entry=str(entry), table=table,
                              why="工具层没有这一格的实现（表登记了入口、代码没接上）")


def _abandon_reading(ctx: TableContext, *, statement_id: str,
                     row: Mapping[str, Any] | None) -> dict[str, Any]:
    """就地写成功之后：这一行若是可解析的 `abandoned`，就作废它名下的重送义务。

    调用点只有一处（`_route_to_secretary` 的"非正文 patch 成功之后"）：`table.update`
    是业主验收的通用写口，模型真看得到、真会用的就是它（83 里 4 条 abandoned 全走这里）。
    改前 `statementabandon.apply_abandonment` 只有测试在调，于是"放弃命题"这一笔写完之后，
    板上那条 `v-resubmit@<命题>@<sha>` 还开着（`retire_integrity` 因此把放弃这条出口
    反锁死），要等收工对账才关得掉 —— 它本该是"放弃"这件事的一部分。

    为什么不在这里另写一遍 close：放弃的语义（状态 + 标记 + 义务作废）只有
    `statementabandon.apply_abandonment` 那一份实现；它已经写好"这一行早就是 abandoned"
    的幂等档（`already=True`：不写 statements，只 `close_resubmits_for`）。所以这里
    只做两件事：认标记（`parse_abandon`，读侧唯一实现）与调用它。

    ## 三态（拒绝折平）
    - 这一行不是 `abandoned` ⇒ 返回 `{}`（不碰任何东西，老返回形状逐字不变）；
    - 是 `abandoned` 但标记不可解析 ⇒ 返回 `checked=False` + `why`，不去猜理由
      （`schema.Statement.validate` 会先挡这一档，这里是兜底）；
    - 调用抛错 ⇒ `checked=False` + `problems`，不带走那一笔已经落盘的改写。
    """
    data = dict(row or {})
    if str(data.get("status") or "") != "abandoned":
        return {}
    out: dict[str, Any] = {"checked": False, "abandoned": False, "already": False,
                           "stmt_id": str(statement_id or ""), "marker": "",
                           "resubmits": {}, "why": ""}
    try:
        from .. import statementabandon as _SA
    except Exception as exc:  # noqa: BLE001 —— 模块都拿不到：没查成，不是"没有义务"
        out["why"] = (f"放弃那一格没接上（{type(exc).__name__}: {exc}）"
                      "⇒ 名下重送义务没作废（不是「没有义务」）")
        return out
    parsed = _SA.parse_abandon(data.get("quote_reason"))
    if not parsed.get("checked"):
        out["why"] = (f"这一行是 abandoned，而放弃标记读不出来（{parsed.get('why')}）"
                      " ⇒ 不猜理由、也不动板项（schema 校验本该先挡下这一行）")
        return out
    out["marker"] = str(data.get("quote_reason") or "")
    try:
        got = _SA.apply_abandonment(ctx.store, statement_id=str(statement_id),
                                    reason=str(parsed.get("reason") or ""),
                                    at=str(parsed.get("at") or ""),
                                    actor=f"table.update:{_caller_role() or 'unknown'}")
    except Exception as exc:  # noqa: BLE001 —— 作废失败不带走那一笔改写（读数要说清）
        out["why"] = (f"作废名下重送义务时抛了（{type(exc).__name__}: {exc}）"
                      "⇒ 命题已放弃，板项可能仍开着")
        return out
    out.update(checked=bool(got.get("checked")), abandoned=bool(got.get("abandoned")),
               already=bool(got.get("already")), marker=str(got.get("marker") or ""),
               resubmits=dict(got.get("resubmits") or {}),
               stmt_id=str(got.get("stmt_id") or statement_id))
    if not got.get("checked"):
        out["why"] = (f"{got.get('refused') or '没写成'}：{got.get('why') or ''}"
                      " ⇒ 命题那一笔改写已经落盘，重送义务没作废")
    return out


def _route_to_secretary(ctx: TableContext, *, entry: str, table: str, op: str,
                        payload: Mapping[str, Any], id: str = "",
                        idf: str = "") -> ToolResult:
    """`statements` 的直写 ⇒ 秘书那条正路（`Secretary.record_statement`）。

    改（`table.update`）走"同一份内容再交一次"：把盘上那一行读出来、叠上 patch、
    整份交给秘书 —— 于是查重、升档、出处核对都还是秘书那一条在判，
    而"改哪一格"由秘书决定（升档会就地改上去，内容没变则回"已在册、不新建"）。
    """
    role = _caller_role()
    body = dict(payload or {})
    # `dropped` 只算调用方自己交上来的键（改那一档的 patch）：合并出来的整行里
    # 有一堆行对象字段（`stmt_id` / `created_at` / `status` …）不是"被丢掉的载荷"。
    allowed = _secretary_keys()
    dropped = sorted(k for k in body
                     if allowed and k not in allowed and not str(k).startswith("_"))
    requested = str(payload.get(str(idf or "stmt_id")) or "") if idf else ""
    if op == "update":
        current = None
        if id:
            current = next((r for r in _rows(ctx, table)
                            if str(r.get(str(idf or "stmt_id")) or "") == str(id)), None)
        if current is None:
            # 与不带兜底那一档同形（`tx.find` 找不到就是 not_found）：空 id 也走这里，
            # 因为"要改哪一行"根本不知道（不是"路由没成"）。
            #
            # 建议那一句（业主 2026-11-02：「其它拒都最好要回复一句原因，一句建议」+
            # 「建议侧务必保证真实可达，不是误导」）：
            #   - `table.list` 是真工具（`table_tools.py:1512` 的 `@tool("table.list"`），
            #     行里带 `stmt_id`（`schema.py::TABLES` 的 `id_field`）；
            #   - `own.register_statement` 是 B 的真动作（`specs/b.py:94` / `:229`），
            #     号由秘书在事务里发 —— 通用写口本来就写不出"不存在的行"。
            # 判据：`tests/test_table_update_refusals_say_what_next.py` 照这句真的走一步。
            return fail(f"{table} 里没有主键 {id} ⇒ 这一笔要改的那一行不在册（一个字节都没写）。"
                        "建议：先用 `table.list(table=\"statements\")` 读出在册的 `stmt_id`"
                        "（每行都带它）再拿那个号重交；要新建一条命题请走 "
                        "`own.register_statement`（号由秘书在事务里现发）",
                        table=table, id=id, found=False, kind="not_found")
        keys = {str(k) for k in (payload or {}) if not str(k).startswith("_")}
        if not (keys & STATEMENT_BODY_PATCH_KEYS):
            # ---- 非正文 patch ⇒ 秘书的"就地改三格"写口（真机 82 · A-1…A-4）。
            #
            # 若把"盘上那一行 + patch"整份再交一次 `record_statement`，查重判据
            # （"同一条 statement_full 已在册"）会让 kind / status / quote_reason 这类
            # 非正文 patch 100% 落 duplicate 拒。不新加一条 B 的动作：这一笔要做的事
            # 已有主人（秘书的写侧），写仍由 `Secretary.amend_statement_meta` 在
            # `store.tx` 里做、过 `schema.Statement.validate()`，白名单之外的键由它
            # 受控拒绝。
            from ..secretary import for_role_wired

            try:
                sec = for_role_wired(role, root=ctx.store.root, store=ctx.store)
                got = sec.amend_statement_meta(str(id), dict(payload or {}), role=role,
                                               task_id=_caller_task_id())
            except Exception as exc:  # noqa: BLE001 —— 兜底方不可达必须回 unknown
                return _route_unavailable(backstop="secretary", entry=str(entry),
                                          table=table,
                                          why=f"{type(exc).__name__}: {exc}",
                                          requested_id=str(id))
            if got.get("refused"):
                # 受控拒绝用秘书自己的码（`statement_patch_key_not_allowed` /
                # `bad_statement_kind` / `bad_statement_status` / `not_found`）：
                # 把"我多给了哪一格"留在 `meta.kind` 上，模型据此就能改对。
                return fail(f"{got['refused']}：{got.get('reason') or ''}",
                            table=table, id=id, kind=str(got.get("refused")), detail=got)
            changes = list(got.get("changes") or ())
            what = ("已由系统就地改写非正文格（" + "、".join(changes) + "）"
                    if changes else
                    "已由系统核对非正文格（已经是这些值 ⇒ 一个字节都没写）")
            # ---- 放弃命题必须当场作废名下的重送义务（真机 83 · ①）。
            #
            # 若只改 `statements` 那一行，该命题名下开着的 `v-resubmit@<命题>@<sha>`
            # 会一直留在板上，要等到收工前那一趟对账才关得掉；在那之前
            # `retire_integrity` 的"名下还有未消的板项"把"放弃"这条出口反锁死。
            # 调 `statementabandon.apply_abandonment` 而不是在这里搬一遍 close 逻辑：
            # "放弃"的语义只有那一处实现，且它自带"已经 abandoned"的幂等档
            # （`already=True`：不写 statements、只作废义务）。失败不带走已经落盘的
            # 改写：读数进 `detail.abandon`（`checked=False` + `problems`），不折成
            # "没有义务"。
            abandon = _abandon_reading(ctx, statement_id=str(id), row=got.get("row"))
            if abandon:
                closed = list((abandon.get("resubmits") or {}).get("closed") or ())
                if closed:
                    what += f"，并作废它名下开着的 {len(closed)} 条重送义务"
                elif not abandon.get("checked"):
                    what += "；名下重送义务没作废成（见 detail.abandon，别当成「没有义务」）"
            return _routed_ok(backstop="secretary", entry=str(entry), table=table,
                              what_happened=what, row=got.get("row"),
                              landed_id=str(got.get("stmt_id") or ""),
                              changes=changes, requested_id=str(id),
                              detail=({**dict(got), "abandon": abandon} if abandon else got),
                              extra=({"abandon": abandon} if abandon else None))
        merged = dict(current)
        merged.update(dict(payload or {}))
        body = merged
        requested = str(id)
    try:
        # ---- 这一支必须带着缝造秘书（真机 sylow5）。
        #
        # 若用 `Secretary(role, root=..., store=...)`（没传 `seam=`），命题同一性判定
        # 每次都在第二道闸（`if self.seam is None`）上折成 `checked=False`、静默退回
        # 机械判据（相似度 0.15–0.33 ⇒ 判 different），同一条定理被登记 2–3 次。
        # `for_role_wired` 与它只差一件事：造秘书之前先把缝拿来（秘书档没配 key ⇒
        # 缝是 None + `model_source` 写明为什么）；判不了时返回值里的
        # `proposition_adjudication` 会把这一句原样透出来。
        from ..secretary import for_role_wired

        sec = for_role_wired(role, root=ctx.store.root, store=ctx.store)
        got = sec.record_statement(body, role=role)
    except Exception as exc:  # noqa: BLE001 —— 兜底方不可达必须回 unknown，不许折成成功
        return _route_unavailable(backstop="secretary", entry=str(entry), table=table,
                                  why=f"{type(exc).__name__}: {exc}", requested_id=requested)
    refused = str(got.get("refused") or "")
    reason = str(got.get("reason") or "")
    if refused:
        return _routed_refused(backstop="secretary", entry=str(entry), table=table,
                               why=(f"{refused}：{reason}" if reason else refused),
                               changes=list(got.get("changes") or ()),
                               requested_id=requested, dropped_keys=dropped, detail=got)
    if got.get("duplicate"):
        # 秘书的判据是"同一份 statement_full 只登记一次"：这不是失败，也不是"这次写成了"
        # —— 它是兜底方的"已在册、没新建"，按兜底方拒记，并把它的原话逐字带回。
        return _routed_refused(backstop="secretary", entry=str(entry), table=table,
                               why=(reason or "duplicate：同一条命题已在册，未新建行"),
                               changes=list(got.get("changes") or ()),
                               requested_id=requested, dropped_keys=dropped, detail=got)
    created = bool(got.get("created"))
    upgraded = bool(got.get("upgraded"))
    what = ("已由系统代为登记（秘书那条正路：洗格式 / 发编号 / 查重 / 改表一次做完）"
            if created else
            "已由系统代为升档（同一份内容、更强的证据档；没有新建行）" if upgraded else
            "已由系统代为处理（秘书那条正路没有新建行，读数见 detail）")
    row = got.get("row") if isinstance(got.get("row"), Mapping) else None
    return _routed_ok(backstop="secretary", entry=str(entry), table=table,
                      what_happened=what, row=row,
                      landed_id=str(got.get("stmt_id") or ""),
                      changes=list(got.get("changes") or ()),
                      requested_id=requested, dropped_keys=dropped, detail=got)


def _secretary_keys() -> frozenset[str]:
    """秘书那条路认得的载荷键（正名 ∪ 别名 ∪ 换号理由那七格）；读不到 ⇒ 空集。

    换号理由那七格（`statementabandon.ABANDON_PARAM_KEYS`）也算"认得"：它们不是可写的
    列，而是 `Secretary.amend_statement_meta` 在写之前要判的那几格 —— 不列在这里，
    它们会出现在 `dropped_keys` 读数里被当成"白给了"。终态那一路的证据格
    （`STATEMENT_RETIRE_PATCH_KEYS`：`construction` / `counterexample_valid` 等）同理。
    """
    try:
        from ..secretary import (STATEMENT_KEY_ALIASES, STATEMENT_PARAM_KEYS,
                                 STATEMENT_RETIRE_PATCH_KEYS)
    except Exception:  # noqa: BLE001
        return frozenset()
    out = set(STATEMENT_PARAM_KEYS)
    out.update(_SA.ABANDON_PARAM_KEYS)
    out.update(STATEMENT_RETIRE_PATCH_KEYS)
    for alts in STATEMENT_KEY_ALIASES.values():
        out.update(alts)
    return frozenset(out)


def _route_to_dependency_register(ctx: TableContext, *, entry: str,
                                  payload: Mapping[str, Any]) -> ToolResult:
    """`dependencies` 的直写 ⇒ `doc.register_dependency`（那条正路的函数本身）。

    它的判据（`kind` / `status` 词表、`status=closed` 时来源必须在册、规矩 A 的
    "`source_stmt_id` 要指向一条可用的命题"）一条都不跳过 —— 路由只换入口。
    """
    def _s(key: str) -> str:
        return str(payload.get(key) or "")

    #: 那条正路的参数表里没有的键（`source_doc_id` 不是 `register_dependency` 的入参 ——
    #: 它只收三种来源）。载荷里给了就进 `dropped_keys`（看得见，不静默丢）。
    dropped = sorted(k for k in ("source_doc_id", "dep_id", "created_at", "created_by")
                     if k in payload)
    try:
        from .doc_tools import register_dependency

        row = register_dependency(
            ctx.store,
            used_by=_s("used_by"),
            kind=_s("kind"),
            label=_s("label"),
            source_lit_id=_s("source_lit_id") or None,
            source_experiment_id=_s("source_experiment_id") or None,
            source_stmt_id=_s("source_stmt_id") or None,
            path_group=int(payload.get("path_group") or 1),
            proof_no=int(payload.get("proof_no") or 1),
            page_range=payload.get("page_range"),
            quote=_s("quote"),
            status=_s("status") or "dangling",
            status_reason=_s("status_reason"),
            actor=str(ctx.actor or "tool"),
        )
    except ValueError as exc:     # 它自己的受控拒绝（词表 / 来源不在册 / 缺必填）
        return _routed_refused(backstop="literal", entry=str(entry), table="dependencies",
                               why=str(exc), dropped_keys=dropped)
    except Exception as exc:  # noqa: BLE001
        return _route_unavailable(backstop="literal", entry=str(entry), table="dependencies",
                                  why=f"{type(exc).__name__}: {exc}")
    landed = dict(row or {})
    return _routed_ok(backstop="literal", entry=str(entry), table="dependencies",
                      what_happened="已由系统代为登记这条依赖边（来源在册性照核）",
                      row=landed, landed_id=str(landed.get("dep_id") or ""),
                      dropped_keys=dropped)


def _route_to_lit_backstop(ctx: TableContext, *, entry: str, intent: str,
                           payload: Mapping[str, Any], id: str = "") -> ToolResult:
    """`lit_candidates` 的直写 ⇒ 按意图分派到 `lit.*` 那四条正路。

    这里调的是 `litstage` 那几个函数本体（槽位发号、受控理由码、入库上限、报告刷新
    都在里面），不是抄一份判据：`search_tools` 的 `_h_lit_*` 只是给它们套了一层
    工具壳。`admit` 那一档是唯一例外 —— 它还需要"登记路径"那个闭包
    （`_registrar_from_candidate`，`lit.admit` 与 `lit.admit_all` 共用的那一份），
    所以那一档直接调 `_h_lit_admit`（同一份实现，不自造第二份）。
    """
    from ..litstage import LitStageError
    from ..litstage import reject as _lit_reject
    from ..litstage import stage_entries as _lit_stage_entries
    from ..litstage import withdraw as _lit_withdraw

    actor = str(ctx.actor or "tool")
    slot = str(id or payload.get("slot") or "")
    note = str(payload.get("note") or "")
    try:
        if intent == "add":
            got = _lit_stage_entries(ctx.store, [dict(payload)],
                                     request_id=str(payload.get("request_id") or ""),
                                     batch=payload.get("batch"), actor=actor)
            staged = list(got.get("staged") or ())
            row = dict(staged[0] or {}) if staged else None
            return _routed_ok(backstop="literal", entry=str(entry), table="lit_candidates",
                              what_happened="已由系统代为追加进待新增列表（槽位号只增不复用）",
                              row=row, landed_id=str((row or {}).get("slot") or ""),
                              detail=got)
        if intent == "withdraw":
            got = _lit_withdraw(ctx.store, slot, str(payload.get("reason_code") or ""),
                                str(payload.get("withdrawn_reason") or note), actor=actor)
            return _routed_ok(backstop="literal", entry=str(entry), table="lit_candidates",
                              what_happened="已由系统代为撤掉那一槽（行留在列表里、理由写在行上）",
                              row=dict(got), landed_id=str(got.get("slot") or ""))
        if intent == "reject":
            got = _lit_reject(ctx.store, slot, str(payload.get("reason_code") or ""),
                              str(payload.get("reject_reason") or note), actor=actor)
            return _routed_ok(backstop="literal", entry=str(entry), table="lit_candidates",
                              what_happened="已由系统代为拒收那一槽（理由写在行上、行没删）",
                              row=dict(got), landed_id=str(got.get("slot") or ""))
    except LitStageError as exc:          # 兜底方自己的受控拒绝（受控理由码 / 槽位 / 配额）
        return _routed_refused(backstop="literal", entry=str(entry), table="lit_candidates",
                               why=str(exc), detail=dict(getattr(exc, "detail", {}) or {}))
    except Exception as exc:  # noqa: BLE001
        return _route_unavailable(backstop="literal", entry=str(entry),
                                  table="lit_candidates", why=f"{type(exc).__name__}: {exc}")
    if intent != "admit":                 # 表里登记了意图、实现没接上
        return _route_unavailable(backstop="literal", entry=str(entry),
                                  table="lit_candidates",
                                  why=f"没有 {intent!r} 这一格的分派")
    try:
        from pathlib import Path

        from . import search_tools as ST

        tctx = ST._Ctx(Path(str(ctx.store.root)), store=ctx.store, actor=actor)
        got_res = ST._h_lit_admit(tctx, slots=[slot])
    except Exception as exc:  # noqa: BLE001
        return _route_unavailable(backstop="literal", entry=str(entry),
                                  table="lit_candidates", why=f"{type(exc).__name__}: {exc}")
    if not got_res.ok:
        return _routed_refused(backstop="literal", entry=str(entry), table="lit_candidates",
                               why=str(got_res.error or ""), detail=dict(got_res.meta or {}))
    body = dict(got_res.data or {})
    admitted = list(body.get("admitted") or ())
    if not admitted:
        why = "；".join(str(r.get("why") or r.get("code") or "")
                        for r in (body.get("refused") or ())) or str(body.get("reason") or "")
        return _routed_refused(backstop="literal", entry=str(entry), table="lit_candidates",
                               why=(why or "一条都没入库"), detail=body)
    row = dict(admitted[0] or {})
    return _routed_ok(backstop="literal", entry=str(entry), table="lit_candidates",
                      what_happened="已由系统代为入库（条数上限与重叠检查照核）",
                      row=row, landed_id=str(row.get("lit_id") or row.get("slot") or ""),
                      detail=body)



# ---------------------------------------------------------------- 工具实现


#: `statements` 行上模型最常点、而盘上没有对应列的**三格读侧派生列**
#: （2026-11-28 FIXSMALL-2，真机 31 次投影拒里前两名就是 `proof_sha256` 9 次 /
#: `manuscript_id` 8 次；这两格在表里根本不存在 ⇒ 只列白名单，模型只能换一个
#: 近义词再撞一次）。三格都**不新增表字段**，值从既有读数现算：
#:
#: - `proof_sha256`：`proofregistry.proof_sha(row["proof_text"])` —— 与 V 签盖的是
#:   同一把尺（"这一版正文的 sha"），不是整份文件的字节 sha；
#: - `manuscript_id`：`statementledger.statement_manuscript_identity(row)` —— 行上
#:   记的稿号（跨族，`family:number` 那一格另见 `manuscript_family`）；
#: - `optimized`：`evidencebits.optimized_state(row, 1)` 的三态（`true` / `false` /
#:   `not_recorded`，唯一读侧口径），针对 canonical 那一份证明。
#:
#: 只在**投影点名时**才现算（`_with_proof_routes(..., fields=…)`）：默认整行输出
#: 逐字不变 —— 那一条契约由 `tests/test_table_list_projects_fields.py` 的 b 钉着。
_DERIVED_STATEMENT_EXTRA: tuple[str, ...] = ("proof_sha256", "manuscript_id", "optimized")

#: 读侧派生格的键（`_with_proof_routes` 现算的那几格）：投影可以点名它们，
#: 否则"我只想看命题的名字与路线"这件事在 `table.list` 上做不到。
#:
#: 2026-11-28（审计 `temp/audit-ghv/REPORT.md` §2.3 的 ③ 落地方案 A）：`grade`
#: 也进这一格 —— 它与 `route` 同层现算（每一次读都从 `bits` 重算，不新增表字段），
#: 所以既在默认行里（模型读 `table.get` 就看得到等级），也能被投影点名。
_DERIVED_ROW_KEYS: dict[str, tuple[str, ...]] = {
    "statements": ("route", "proof_routes", "proof_routes_problem", "grade",
                   "grade_problem",
                   *_DERIVED_STATEMENT_EXTRA),
}

#: 真正不在表里的那几格：拒信直接回答"这一格不存在，要看 X 请用 Y"
#: （白名单只说明"这里没有"，不说明"那去哪里拿" —— 真机同一个问法在 8 个角色上
#: 重复了 20 次，正是缺这一句）。键是**模型点过的不存在的名字**，值是那一句指路。
_TABLE_FIELD_HINTS: dict[str, dict[str, str]] = {
    "statements": {
        "proof_no": ("这一格不存在：证明的份数与逐路径稿号在行上的 `manuscripts` 那一格"
                     "（`{证明号: 相对路径}`）；逐份签的读数是文件账本 "
                     "`verifications/<命题号>.jsonl`（不是表）"),
        "manuscripts": ("这一格不存在为可投影列：稿号用派生列 `manuscript_id`，"
                        "稿正文用 `manuscripts.read`（按路径读）"),
        "manuscript_sha256": "这一格不存在：正文 sha 用派生列 `proof_sha256`",
        "level": ("这一格不存在：等级由五元位现算（`bits`），历史列名是 "
                  "`evidence_kind`；两者都在本表里"),
        "source_lit_ids": "这一格不存在：出处是单值 `source_lit_id`；多条来源请分开查",
    },
}


def _nearest_columns(name: str, allowed: Iterable[str], n: int = 3) -> list[str]:
    """与 `name` 编辑距离最近的已声明列（照 `tools/base._undeclared_hint` 的做法）。

    与参数门那一侧同一条口径：只列允许清单时，模型得自己把"我传的是什么"与
    "表里有什么"对一遍 —— 而真机读数显示它做不到。这里用 `difflib` 把"最近的那个键"
    直接说出来。
    """
    return difflib.get_close_matches(str(name), sorted(str(x) for x in allowed),
                                     n=max(1, int(n)), cutoff=0.5)


def _missing_column_hint(table: str, name: str, allowed: Iterable[str]) -> str:
    """"这一格不存在"之后的那一句：先去登记的指路表，再退到"最近的键"。"""
    known = (_TABLE_FIELD_HINTS.get(str(table)) or {}).get(str(name))
    if known:
        return known
    near = _nearest_columns(name, allowed)
    if near:
        more = f"（还有 {near[1:]}）" if len(near) > 1 else ""
        return f"{name!r} 不存在；最接近的已声明键是 {near[0]!r}{more} —— 是不是想投它？"
    return f"{name!r} 不存在，也没有相近的已声明键（把不认识的键删掉再交）"


def _projection_problem(table: str, names: Sequence[str] | None, *,
                        derived: bool) -> str:
    """投影参数的名字判据：回空串 = 都认得，回一句可读拒信 = 不许这么投。

    三态纪律：名字认不出就受控拒绝，不许"悄悄少一格"（那会让调用方以为台账里没有这字段）；
    空列表也拒 —— 它会把每一行删成 `{}`，与"省略投影（整行）"是两件完全不同的事。
    `derived` 决定要不要把读侧派生格算进可用名：`table.list` 会补那几格，`table.search` 不会。

    拒信除了白名单，还要回答两件事（2026-11-28 FIXSMALL-2）：**最近的那个键是哪个**
    （`_nearest_columns`，与参数门同一套 difflib）；**这一格是不是派生列、该去哪个读口拿**
    （`table.search` 不派生它 ⇒ 指路 `table.list`）。只给白名单时，模型会换一个近义词
    再撞一次 —— 真机 31 次投影拒里 20 次是同一个问法在 8 个角色上重复。
    """
    if names is None:
        return ""
    allowed = set(_field_names(table))
    if derived:
        allowed |= set(_DERIVED_ROW_KEYS.get(table, ()))
    given = [str(x) for x in names]
    if not given:
        return (f"投影参数是空列表 ⇒ 每一行都会被删成空字典；要么省略它（整行），要么"
                f"给出要回的字段（{table} 的可用字段：{sorted(allowed)}）")
    bad = sorted({name for name in given if name not in allowed})
    if bad:
        hints: list[str] = []
        for name in bad:
            if not derived and name in _DERIVED_ROW_KEYS.get(table, ()):
                # 派生列在这一条读口上是"存在、但这一路不算" —— 要指路，不是"没有"。
                hints.append(
                    f"{name!r} 是读侧派生列（盘上没有这一列，`table.list` 会现算它）；"
                    "`table.search` 不派生它 —— 要看它请改用 `table.list`"
                    "（并把名字写进 `fields`）")
            else:
                hints.append(_missing_column_hint(table, name, allowed))
        return (f"{table} 没有字段 {bad}；可投影的字段：{sorted(allowed)}"
                "（投影只回你点的键，写错一个字就会少一格，所以这里直接拒）。"
                + "；".join(hints))
    return ""


def _project_row(row: Mapping[str, Any], fields: Sequence[str] | None) -> dict[str, Any]:
    """只留 `fields` 点到的键（`None` ⇒ 整行原样 —— 默认形态一个字都不动）。

    键一个不多、一个不少：`set(结果) == set(fields)`。值取 `row.get`：投影到的那一格
    若这一行本来就没有（`proof_routes_problem` 只在算不出来时才有），如实给 `None`，
    而不是"这一行少一个键"（少键会让调用方以为这张表没有这个字段）。
    """
    if fields is None:
        return dict(row)
    return {str(name): row.get(name) for name in fields}


def _statement_extra_reading(row: Mapping[str, Any]) -> dict[str, Any]:
    """`statements` 行上那三格派生列（`_DERIVED_STATEMENT_EXTRA`）的现值。

    只从**既有读数**现算，不新增表字段（schema 一个字没动）：
    `proof_sha256` 走 `proofregistry.proof_sha`（与 V 签同一把尺）；`manuscript_id` 走
    `statementledger.statement_manuscript_identity`（行上的稿号，跨族）；`optimized` 走
    `evidencebits.optimized_state` 的三态。

    三态纪律：算不出来给空串，**不**折成 `None`／`false`（`optimized` 的 "没有这一份"
    与 "没洗过" 是两件事，后者由 `optimized_state` 的 `not_recorded` 表达）。
    """
    out: dict[str, Any] = {"proof_sha256": "", "manuscript_id": "", "optimized": ""}
    text = str(row.get("proof_text") or "")
    try:
        from .. import proofregistry as _PR

        if text.strip():
            out["proof_sha256"] = str(_PR.proof_sha(text))
    except Exception:  # noqa: BLE001 —— 派生格读不成不许把整行读数带走
        out["proof_sha256"] = ""
    try:
        from .. import statementledger as _SL

        out["manuscript_id"] = str(
            _SL.statement_manuscript_identity(row).get("manuscript_id") or "")
    except Exception:  # noqa: BLE001
        out["manuscript_id"] = ""
    try:
        from .. import evidencebits as _EB

        out["optimized"] = str(_EB.optimized_state(row, 1))
    except Exception:  # noqa: BLE001
        out["optimized"] = ""
    return out


def _statement_grade_of(row: Mapping[str, Any]) -> str:
    """一条 `statements` 行的等级（现算；唯一读口是 `depsection.statement_grade`）。

    为什么单独一个函数而不是在 `_with_proof_routes` 里直接调：它是"等级从哪来"的唯一
    转发点，反真空判据（`tests/test_v_cited_surface_and_grade.py` 的 b）就钉在这一格上
    —— 把它打桩成恒空串，等级派生当场消失，a 必须跟着红。转发而不是另写一份：
    `depsection.statement_grade` 是全仓唯一的等级读口（它内部走 `bits_from_row`，含占位签 /
    旧稿 / 形式化过期那三档读侧降档），这里再写一份就会漂。
    """
    from .. import depsection as _DS

    return _DS.statement_grade(row)


def _with_proof_routes(table: str, row: Mapping[str, Any], *,
                       fields: Sequence[str] | None = None) -> dict[str, Any]:
    """`statements` 行的读侧派生格：这一份证明走的是哪条路 + 这一行的等级（读侧接线点）。

    `fields` 给了才现算 `_DERIVED_STATEMENT_EXTRA` 那三格（投影点名它们时）；
    `route` / `proof_routes` / `grade` 三格**每一条读法都有**（`table.get` 与
    `table.list` 不带投影的那一路也走同一只函数）。

    为什么必须有这一格：路子住在 `secretary.PROOF_ROUTES_KEY` 里（由 `Secretary.record_statement`
    写进那一行，键名带下划线），而它在任何工具读数上都没有被翻出来过 ——
    `secretary.proof_routes_of` / `proof_route_of` 这两只读侧唯一口径全仓 0 个非测试
    调用点（`docs/WIRING-AUDIT-2026-10-27.md` 第四节第一行）。后果不是"少一格"：
    "这份证明走的是哪条路"在写侧存在、在读侧不存在，模型读得到行、读不到那句话。

    这一处就是那条线的落点（`table.get` 与 `table.list` 共用同一只函数）：
    `route` 是第 1 份证明的那一句（模型最常问的就是它），`proof_routes` 是
    `{证明号: 一句话}` 的全量（JSON 键必须是字符串）。下划线那个内部键原样留着
    （它是写侧的形态，读的人有权看见原样）；两只派生格由同一处算，不各写一份。

    ## 等级那一格（2026-11-28，审计 §2.3 的 ③ 落地方案 A）

    `grade` 与 `route` 同层派生：从 `bits` **现算**（唯一读口
    `depsection.statement_grade` → `evidencebits.bits_from_row`，含占位签 / 旧稿 /
    形式化过期那三档读侧降档），**不新增表字段**。为什么必须有它：`specs/v.py` 的
    policy 教 V「等级 `pre_theorem` 及以上当既定事实」，而 `schema.Statement` 里没有
    `grade` 这一列（盘上只有历史列 `evidence_kind` 与五位 `bits`）⇒ 模型读不到等级，
    那条口径在读数面上做不到。改前真机 `table.get` 的返回 34 个键里没有 `grade`。

    三态：算不出来也如实落一格（`grade_problem`），并把 `grade` 留成空串
    —— 空串是「判不了」，不是「最弱的猜想」，调用方必须 fail-closed。
    """
    out = dict(row)
    if str(table or "") != "statements":
        return out
    try:
        from ..secretary import proof_route_of, proof_routes_of

        routes = proof_routes_of(row)
        out["proof_routes"] = {str(no): text for no, text in sorted(routes.items())}
        out["route"] = proof_route_of(row, 1)
    except Exception as exc:  # noqa: BLE001 —— 派生格读不成不许把整行读数带走
        out["proof_routes"] = {}
        out["route"] = ""
        out["proof_routes_problem"] = f"{type(exc).__name__}: {exc}"
    try:
        out["grade"] = _statement_grade_of(row)
    except Exception as exc:  # noqa: BLE001 —— 同上：判不了就说判不了，不猜一档
        out["grade"] = ""
        out["grade_problem"] = f"{type(exc).__name__}: {exc}"
    wanted = {str(x) for x in (fields or ())}
    extra = [name for name in _DERIVED_STATEMENT_EXTRA if name in wanted]
    if extra:
        got = _statement_extra_reading(row)
        for name in extra:
            out[name] = got.get(name, "")
    return out


@tool(
    "table.list",
    "列出表行（等值过滤 + 分页）与过滤后总数；`statements` 行另带 route/proof_routes/grade（算不出时说明）。",
    _obj(
        {
            "table": _TABLE_PROP,
            "limit": _LIMIT_PROP,
            "offset": {"type": "integer", "minimum": 0, "default": 0, "description": "跳过的行数"},
            "filter": _FILTER_PROP,
            "fields": _PROJECTION_PROP,
        },
        required=("table",),
    ),
    side_effect="read",
    roles=TOOL_ROLES,
    # 键名逐个从 `table_list` 的 ok(...) 读出。注意 `filtered` 不在 data 里，
    # 它只出现在 `table.count` 的 meta 里（两处不同，别混）。
    returns="{'table','rows','total','returned','limit','offset'}；meta 里重复关键计数便于断言。"
            "给了 `fields` 时 meta 多一格 `fields`（本次投影的字段名，按请求顺序）；"
            "不给就没有这一格（不适用，不是空串）。",
    scenario="想浏览或翻页看某张表里有什么、按字段等值筛一批行时用它；按词找行用 table.search。",
    example="看命题表里 status=active 的前 5 条，只回号与标题；返回本页 rows 与过滤后 total。",
    example_code='table.list(table="statements", filter={"status": "active"}, limit=5, '
                 'fields=["stmt_id", "label"])',
    tags=("table", "crud"),
)
def table_list(
    ctx: TableContext,
    *,
    table: str,
    limit: int = LIST_LIMIT_DEFAULT,
    offset: int = 0,
    filter: Mapping[str, Any] | None = None,
    fields: Sequence[str] | None = None,
) -> ToolResult:
    """列表 + 总数（`fields` 给了就只回这几个键，见 :func:`_projection_problem`）。

    `total` 是过滤后的总数而不是本页条数：调用方要靠它判断"还有没有下一页"，
    只给 `len(rows)` 的话分页逻辑只能靠"这页是不是满的"来猜，最后一页正好装满时会多跑一轮。
    """
    try:
        _spec_of(table)
    except ToolError as e:
        return fail(str(e), table=table, kind="unknown_table")
    problem = _projection_problem(table, fields, derived=True)
    if problem:
        return fail(problem, table=table, kind="param_error")
    # 收窄之前的那一份快照由 `raw_out` 带出（同一个 `rows` 对象）：
    # `hidden_by_scope` = 盘上行数 − 可见行数，两格必须来自同一瞬间。
    raw_rows: list[dict] = []
    try:
        narrowed = _rows(ctx, table, raw_out=raw_rows)
    except _TasksNoIdentity as e:
        # 身份判不了：照旧 fail-closed（不按全表兜底），但要把 `unknown` 那一格带出去 ——
        # 否则「没查成」与「表里没有行」在读的人那里还是同一句话。
        return fail(str(e), tool="table.list", kind="tool_error", **_scope_meta(ctx, table))
    matched = _match_filter(narrowed, filter)
    page = matched[offset : offset + limit]
    # 默认路径（`fields is None`）逐字保留改前的样子：整行 + `statements` 的派生格
    # （`route` / `proof_routes` / `grade` —— 2026-11-28 起 `grade` 与 `route` 同层派生）。
    # 2026-11-28 FIXSMALL-2：投影点名了 `_DERIVED_STATEMENT_EXTRA` 那三格时才现算
    # （`fields=None` 传下去等于"不现算"，那三格在默认行里因此不出现）。
    rows = [_with_proof_routes(table, row, fields=fields) for row in page]
    data: dict[str, Any] = {
        "table": table,
        "rows": rows,
        "total": len(matched),
        "returned": len(page),
        "limit": limit,
        "offset": offset,
    }
    if fields is not None:
        # 投影只改"每一行回哪几个键"，不改 data 的键（调用方的分页逻辑不用跟着改）；
        # 只回投影的名字，另落一格读数 —— 否则"这一页为什么这么小"在返回里看不出来。
        data["rows"] = [_project_row(row, fields) for row in rows]
    return ok(
        data,
        table=table,
        total=len(matched),
        returned=len(page),
        offset=offset,
        limit=limit,
        **({"fields": list(fields)} if fields is not None else {}),
        # 行级归属（K11）：收窄过就说一声（「这一页为什么少了几行」不该靠猜）。
        # `tasks` 在这一格上给三态 + `hidden_by_scope`（见 `_tasks_scope_meta`）。
        **_scope_meta(ctx, table, rows=raw_rows, narrowed=len(narrowed)),
    )


@tool(
    "table.get",
    "按主键取一行；不存在时 ok=True、data=None（meta.found=False）。`statements` 行另带 route/proof_routes/grade（算不出时说明）。",
    _obj({"table": _TABLE_PROP, "id": {
        "type": "string",
        "description": (f"主键值（{S.ID_DIGITS} 位十进制字符串如 `000000`，"
                        "或 `r-000001`；旧数据里的 4 位号仍可读）")}},
         required=("table", "id")),
    side_effect="read",
    roles=TOOL_ROLES,
    # 豁免清单成员：data 是行对象或 None —— 行对象的字段由那张表的 schema
    # 决定（concepts 12 个字段、literature 又是另一套），不是本工具的形状。
    # "到底有没有"由 meta.found 表达。
    returns="data=行对象或 None（**形状由表 schema 决定，本工具不承诺固定键集合**）；meta.found 表达到底有没有。",
    scenario="知道号、想读那一行的全貌时用它；要一批行用 table.list。",
    example="按号读一条命题；返回该行，没有这一行时 data 是 None、meta.found 是 false。",
    example_code='table.get(table="statements", id="000004")',
    tags=("table", "crud"),
)
def table_get(ctx: TableContext, *, table: str, id: str) -> ToolResult:
    """「没找到」不是错误。

    它是最常见的一种有效结论（比如判重前先探一下），所以走 `ok(found=False)`。
    若返回 `fail`，调用方就得靠"错误文本里有没有'不存在'"来决定分支 —— 那太脆了。
    """
    try:
        idf = _spec_of(table)["id_field"]
    except ToolError as e:
        return fail(str(e), table=table, kind="unknown_table")
    # 行级归属（K11）：按主键点名取一行时，「不是你的行」与「没有这一行」必须分开说 ——
    # 折成 `found=False` 会让调用方把「别人的实验」读成「没做过这个实验」。
    who = _RS.caller(ctx.store)
    # `tasks` 的可见面必须与 `table.list` 同一条判据（`_rows` → `_visible_tasks`）：
    # K11 把这里从 `_rows(ctx, table)` 换成直读 `store.rows` 之后，按主键点名
    # 绕过了 `_visible_tasks` —— `table.get(tasks, 别人那一行的号)` 会答 `found=true`，
    # 而 `table.list` 里并没有它（「非主控只能看一层」这条门在 get 上是漏的）。
    # 2026-11-22（VISIBILITY-FIX ①）：判据改为**按目标行本身**判，且父号从整张表的
    # 快照里算（`_visible_task_row`）。改前这里把 `[row]` 单行切片喂给 `_visible_tasks`，
    # 那一份永远找不到"我自己那一行" ⇒ 父那一行在 `get` 上恒 `found=false`，而
    # `list` 上可见 —— 同一判据两个答案（洞①）。父行档今天必须与 `list` 同集。
    table_rows = ctx.store.rows(table)
    # `tasks` 的两种身份都只解析一次（循环里逐行解析 = 把一次台账/名册读放大成 N 次）。
    task_role = task_me = task_instance = ""
    if table == "tasks":
        task_role, task_me = _caller_role(), _caller_task_id()
        if task_role != S.CONDUCTOR_ROLE:
            task_instance = _caller_instance(ctx.store, role=task_role, me=task_me)
    # 目标行只在**收窄之前**的那份快照上按主键找一次（`_tasks_target_row`）：
    # 找到了却不可见 ⇒ 「有但看不见」；找不到 ⇒ 「真没有」。改前这两档都落到同一个
    # `ok(None, found=False)` 且不带任何读数，调用方分不出该补身份重试（前一种）
    # 还是该收工（后一种）。
    target = _tasks_target_row(table_rows, id_field=idf, id=id)
    if target is not None:
        # 这一档与 list 一致：看不见 = 「没有这一行」（不是 `row_not_visible`，
        # 那条受控码是给有行级归属的表用的）。
        invisible_tasks = (table == "tasks"
                           and not _visible_task_row(
                               target, role=task_role, task_id=task_me,
                               all_rows=table_rows, instance=task_instance))
        if not invisible_tasks:
            if _RS.owned(table) and not _RS.visible(table, target, role=who["role"],
                                                    task_id=who["task_id"],
                                                    instance=who["instance"],
                                                    code=who.get("code") or "",
                                                    store=ctx.store):
                return fail(
                    (f"{_RS.ROW_NOT_VISIBLE}：`{table}` 里确实有主键 {id}，但它归另一支笔"
                     "（同一角色的另一个实例）⇒ 这次调用读不到它。"
                     "这不是「没有这一行」：要全表读数请用别的角色/框架侧的审计口，"
                     "要自己那一行请在写它的那一趟里读。"),
                    table=table, id=id, id_field=idf, found=True, kind=_RS.ROW_NOT_VISIBLE)
            return ok(_with_proof_routes(table, target), table=table, id=id, id_field=idf,
                      found=True,
                      # 收窄读数与 `table.list` 同一处（`_scope_meta`）：`tasks` 上改前这里
                      # 落的是 `_row_scope_reading("tasks")` = 空串（tasks 不是归属表）⇒
                      # 按主键点名取到的那一行反而没有"这一行在什么可见面里"的读数。
                      # 两个读口各说一套正是本批要关掉的形态。
                      # 同一条判据下 `hidden_by_scope` 走单行口径（取到的这一行可见 ⇒ 0）：
                      # 不传 `target` 会退成"整表藏了几行"，同一个键在 `get` 的两支里
                      # 就是两个意思。`with_why=False`：`why` 只解释"为什么没拿到"。
                      **_scope_meta(ctx, table, rows=table_rows, role=task_role,
                                    me=task_me, instance=task_instance,
                                    target=target, with_why=False))
        # 目标行在盘上但不在我的可见面：落到函数末尾那一个 `ok(None, found=False)` 出口
        # （不另写一处 ok 站）：判据 `test_invisible_ok_sites_do_not_grow_silently` 按
        # "隐形的 ok(...) 站数"守这一栏，多一个出口就要多登记一条 —— 这两档本来就是
        # 同一句话，区别只在 `meta` 的读数上。
    return ok(None, table=table, id=id, id_field=idf, found=False,
              # `found=false` 必须自带"为什么"：`row_scope` 给可见面档位，
              # `hidden_by_scope` 给这一行是「藏起来了(1)」还是「压根没有(0)」，
              # `why` 把两者翻成一句话（三档口径见 `_tasks_scope_meta`）。
              # 非 `tasks` 表不带这三格（`_scope_meta` 对它们是空 / 旧文案）。
              **_scope_meta(ctx, table, rows=table_rows, role=task_role,
                            me=task_me, instance=task_instance, target=target))


#: `table.create` / `table.update` 把形式化证据写成 `experiments` 行的受控理由码
#: （2026-11-28 FIXCROSS ①）。判据读它：`tests/test_fixcross_c_l_table_formal_shared_partners.py`。
FORMAL_EVIDENCE_VIA_RECORD = "formal_evidence_via_record"


def _formal_evidence_refusal(table: str, payload: Mapping[str, Any]) -> ToolResult | None:
    """`experiments` 的 `method="formal"` 只经 `formal.record` 落 —— 通用写口一律受控拒。

    ## 为什么要这一道（现场：`temp/audit-cross/_runtime.json`）

    L 的写集只有 `experiments`（`specs/l.py`），而它的工具面有通用的 `table.create`。
    审计实测：L 用
    `table.create(table="experiments", row={..., method="formal", evidence_kind="proof",
    verifier_output="fake output"})` **成功**落了一行（`experiment_id=500000`），
    绕开了 `formal.record` 的三件现跑读数：

    - 现跑检查器（`formal.record` 会重跑并写 `exit_code` / `verifier_output` / `runtime_sec`）；
    - 对账 `verifier_subject_key` 与 `code_hash`（那一行必须对应盘上真源码的 sha）；
    - 归属（`created_by` 由调用者身份现盖，见下面 `_row_author`）。

    所以「形式化证据」这一族**没有**通用写口：专用口是唯一一条，通用写口连"先建 numeric、
    再改 formal"的第二步也一起拒（`table.update` 的 `patch.method` 同一道判据）。

    判据是**载荷里的 method**，不是调用者角色：E 的 numeric / symbolic /
    exhaustive_search 照旧可以经通用写口落（那不是形式化证据）；只有 `formal` 这一档没有。
    """
    if str(table or "") != "experiments":
        return None
    if str(dict(payload or {}).get("method") or "").strip() != "formal":
        return None
    return fail(
        "拒绝：`experiments` 的 `method=\"formal\"` 行只经 `formal.record` 落 —— "
        "形式化证据的唯一写口是 `formal.formalize`（写盘 + 现跑检查器 + 三态）→ "
        "`formal.record`（现跑对账后落 `experiments`，并写 `code_hash` / `verifier_output` / 归属）。"
        "通用写口不跑检查器、也不对账：照这条写进去的 `verifier_output` 只是一句话，"
        "而下游（V / B / G）会把它当成核验过的证明证据读。"
        "要落形式化证据请走 `formal.record`；数值 / 符号 / 穷举实验不受这道闸管。",
        table=table, kind=FORMAL_EVIDENCE_VIA_RECORD, method="formal",
        next_steps=["formal.formalize(claim=…, source=…, statement_id=…)",
                    "formal.record(statement_id=…, code_path=…)"])


def _row_author(table: str, *, role: str, instance: str, task_id: str,
                actor: str) -> str:
    """这一行的 `created_by` 该写谁：**谁写的就是谁**（2026-11-28 FIXCROSS ① 第二半）。

    ## 为什么要有这一格（现场：`_runtime.json`）

    审计实测：L 建 `experiments` 行，落盘的 `created_by` 是 `agent-E` ——
    那只是 schema 的字段缺省（`ExperimentsRow.created_by = "agent-E"`），
    而通用写口一个字节都没往这一格盖。后果有两层：读数上"这条证据是谁造的"错成另一个
    角色；行级归属（`rowscope`）虽然另有 `owner_task` / `owner_instance` 两格，但
    `agenttrace` / `proofauthors` / 各角色的"这是不是我那一行"判据都读 `created_by`。

    ## 取值次序（与装配期 `host._actor_for` / `identity.actor_for` 同一个拼法）

    1. 装配期显式注入的 `actor` 如果就是**本角色**的形态（`agent-<role>` /
       `agent-<role>-<实例>`）⇒ 原样用（CLI / 判据直调走这条，读数稳定）；
    2. 否则按调用者身份现拼：`instance` 优先，没有实例标签就用角色桶
       `agent-<role>`（与 `specs/<role>.py::_build` 的 `or "agent-<role>"` 同一口径）。

    只对**有行级归属的表**（`rowscope.OWNED_TABLES`）生效；别的表的 `created_by`
    另有各自的登记口语义（`statements` 是 secretary 的登记口，不能在这里改）。
    """
    if not _RS.owned(table):
        return ""
    want = f"agent-{role}"
    got = str(actor or "").strip()
    if role and (got == want or got.startswith(want + "-")):
        return got
    return _IDENT.actor_for(role, instance or "")


# TOOLFACESHARD2（2026-11-22，工具面分片2 · 接 TOOLFACE-CLEAN「实现只留在代码注释里」）
# 原文（旧 summary）：「主键由台账分配（整格别写），校验通过才落盘」。发号走哪本账
# （`_allocate_id`：`counters` 号段 `tx.alloc_id` / 前缀号 `_next_process_id`）、
# 校验先用占位号预演（`_probe_id`）、落盘是 `tx.upsert` 整行写回 —— 三件都是实现；
# 模型面只需要「主键别写、校验过了才写入」。
# 判据：`tests/test_tool_face_three_segments.py`（逐件三段字数 + 实现名只在注释里）。
@tool(
    "table.create",
    "新建一行：主键别写（自动分配），字段校验通过才写入。",
    _obj(
        {
            "table": _TABLE_PROP,
            "row": {"type": "object", "description":
                    "行内容；主键整格别写（由台账分配：知识实体是六位十进制如 000000，"
                    "过程记录是 r-/p-/t- 前缀号）"},
        },
        required=("table", "row"),
    ),
    side_effect="write_local",
    roles=TOOL_ROLES,
    # 豁免清单成员：data 是新主键字符串（标量），声明不出键集合。
    returns=("data=新主键字符串（标量）；meta.row 是实际落盘的整行；meta.normalized "
             "列出这一笔被排序去重过的集合字段与被剥掉多余 `library/` 前缀的 "
             "`literature.path`（空列表 = 一个字节都没动）。"
             "被兜底接管那一档 data 是对象：{backstop, routed_to, routed_from, state, "
             "what_happened, row, id, requested_id, dropped_keys, refused_by_backstop}"),
    scenario="要往某张表加一条新记录时用它；改已有的行用 table.update。",
    example="新登记一条关系；返回台账新分配的号。",
    example_code='table.create(table="relations", row={"concept_ids": ["000000", "000001"], '
                 '"description": "群与域都由交换性刻画", "lit_id": "000000"})',
    tags=("table", "crud", "write"),
)
def table_create(ctx: TableContext, *, table: str, row: Mapping[str, Any]) -> ToolResult:
    """建行。

    校验刻意放在进入事务之前先做一遍（用占位 ID），理由见 `_probe_id`：
    先发号再发现字段非法，会白白烧掉一个 4 位编号并留下 `id_gap`。

    本批（`draft/156`）在这一格上加了两条写侧行为，各自的判据只有一处：
      1. 手填主键 ⇒ 受控拒绝（`_hand_typed_id_refusal`，D4）；
      2. 集合字段 ⇒ 排序去重后照收（`schema.normalize_set_fields`，D5），
         改动过的字段名回在 `meta.normalized` 上。

    2026-11-05（M4，FC-27 放权）：`literature.path` 另有两格，判据同样是各自唯一一处 ——
    `_normalize_literature_path`（剥掉多余的 `library/` 前缀，读数进 `meta.normalized`）与
    `_literature_path_refusal`（存在但不是普通文件 ⇒ 拒；文件不在 ⇒ 放行，归审计期）。
    """
    try:
        spec = _spec_of(table)
    except ToolError as e:
        return fail(str(e), table=table, kind="unknown_table")
    idf: str = spec["id_field"]
    # ---- 手填主键的受控拒绝（D4，2026-10-28）：按前缀直觉编一个号 ⇒ 先说清"这一格不该你填"。
    # 位置刻意在兜底路由之前，理由见 `_hand_typed_id_refusal`：先路由会把模型的输入静默改掉。
    hand_filled = _hand_typed_id_refusal(table, dict(row or {}), idf)
    if hand_filled is not None:
        return hand_filled
    # ---- `tasks` 台账的写侧判据（D12）：不许伪造"谁开的项 / 已收口 / 已读过"。
    # 位置在兜底路由之前：这张表没有兜底方（`store.direct_write_refusal` 不拒它），
    # 路由层对它什么也不做，所以这条判据必须自己说话。
    tasks_refused = _tasks_write_refusal(table=table, row=dict(row or {}), op="create")
    if tasks_refused is not None:
        return tasks_refused
    # ---- 行级归属（K11）：造行的人和这一行的归属必须是同一支笔。
    # 判据本体在 `rowscope.create_refusal`（唯一一处）；这里只做「拒就拒、过就盖两格」。
    # 位置在兜底路由之前：`documents` 那条正路（`doc.build_document`）自己盖归属，
    # 通用写口这一笔无论兜不兜底，都得先回答「你是谁、这一行归谁」。
    who = _RS.caller(ctx.store)
    owner_refused = _RS.create_refusal(table, dict(row or {}), role=who["role"],
                                       task_id=who["task_id"], instance=who["instance"],
                                       code=who.get("code") or "")
    if owner_refused is not None:
        kind_code, message = owner_refused
        return fail(message, table=table, kind=kind_code)
    # ---- `research_questions` 的新行只由 D 的 `propose_question` 写（2026-11-28，FIXADP D-①）。
    # 位置与另两条闸一致：都在兜底路由之前 —— 这张表没有兜底方，路由层不会替它说话；
    # 而路由会把模型的输入静默改道（那正是"看起来完全合法的一行"的来路）。
    research_refused = _research_questions_write_refusal(table=table, op="create",
                                                         role=who["role"])
    if research_refused is not None:
        return research_refused
    # ---- 形式化证据的唯一写口（2026-11-28 FIXCROSS ①）：`method="formal"` 只经 `formal.record`。
    # 位置与另两条闸一致：在兜底路由之前（路由会把输入改道，那正是"看起来合法的一行"的来路），
    # 也在发号之前（被拒的这一笔连一个 4 位号都不该烧掉）。
    formal_refused = _formal_evidence_refusal(table, dict(row or {}))
    if formal_refused is not None:
        return formal_refused
    # ---- 直写兜底（2026-10-24 业主裁定）：这两张表不由通用写口直写 —— 请求转交正路执行。
    # 判据只有一处（见 `_direct_write_disposal`）：能兜底的由兜底方办、兜不了的才拒。
    refused = _direct_write_disposal(ctx, table=table, op="create",
                                     payload=dict(row or {}), idf=idf)
    if refused is not None:
        return refused

    data: dict[str, Any] = dict(row or {})
    # 归属两格由调用者身份现盖（载荷里自带的已在校验里核过一致）。
    _RS.stamp(table, data, role=who["role"], task_id=who["task_id"],
              instance=who["instance"], code=who.get("code") or "")
    # ---- `created_by`（2026-11-28 FIXCROSS ① 第二半）：有行级归属的表里"谁写的就是谁"。
    # 改前这一格没人盖 ⇒ L 建的 `experiments` 行落成 schema 缺省 `agent-E`（审计实测）：
    # 归属读数点名了另一个角色，而 `proofauthors` / `agenttrace` 一类判据读的就是这一格。
    author = _row_author(table, role=who["role"], instance=who["instance"],
                         task_id=who["task_id"], actor=ctx.actor)
    if author:
        data["created_by"] = author
    # ---- `literature.path` 写入前归一化（M4，2026-11-05）：剥掉多余的 `library/` 前缀。
    # 位置与集合字段归一同一处（预演校验之前）⇒ 预演看到的就是要落盘的那一份；
    # 只剥一层、其余形状不猜的边界见 `_normalize_literature_path`。
    path_normalized = _normalize_literature_path(table, data)
    # ---- 集合字段写入前归一（D5，2026-10-28）：把 [`000004`,`000002`] 排成落盘形态而不是拒收。
    # 归一化必须发生在 `_fill_derived` 之前 ⇒ `concept_group_key` / `dedup_key` 看的是
    # 真正落盘的次序；也必须在预演校验之前 ⇒ 预演不会被"未升序"这一档挡下来。
    # 判据只有一处（`schema.normalize_set_fields`），"哪些字段是集合"由 `ARRAY_FIELD_KINDS` 声明。
    normalized = S.normalize_set_fields(table, data)
    if path_normalized:
        normalized.append("path")
    # ---- `literature.path` 的落地判据（需要盘）：存在但不是普通文件 / 解析越界 ⇒ 拒；
    # "文件不在"放行（口径与理由见 `_literature_path_refusal`）。
    path_refused = _literature_path_refusal(ctx, table=table, rel=data.get("path"))
    if path_refused is not None:
        return path_refused
    # ---- `literature` 造行的用户声明闸（2026-11-21 DGWIDE ③）：与 `search.register`
    # 同一道判据（`search_tools._declaration_refusal` → `locallib.declaration_verdict`）。
    # `path=None` 也拒（没有用户点名的文件 ⇒ 只能当研究参考）；正文闸在它之后仍在。
    declaration_refused = _literature_declaration_refusal(
        ctx, table=table, data=data, op="create")
    if declaration_refused is not None:
        return declaration_refused
    # ---- `literature.summary` 的正文闸（本路 ①，与 `search.register` 同一份实现）：
    # 通用写口可以直写 literature（`direct_write_refusal("literature") == ""`），
    # 所以正文闸必须也长在这里 —— 否则内容性断言绕过 `search.register` 从这里进库。
    # 位置在预演校验之前：这一笔若会被拒，就不该先分配号或写半行。
    summary_refused = _literature_summary_refusal(
        table=table, summary=data.get("summary"), op="create")
    if summary_refused is not None:
        return summary_refused
    # ---- 引文回验（D1 写侧断言的接线）：这一行若在说"引文已核过"，落盘前当场回验；
    # 算得出区间就写实，算不出就按判据降档（读数进 meta），refuse 那一档整笔不写。
    # 位置在预演校验之前：预演看到的必须是这一笔真正要落的那份四栏。
    quote_refused, quote_reading = _quote_evidence_on_relations_write(
        ctx, table=table, data=data)
    if quote_refused is not None:
        return quote_refused
    explicit_id = data.get(idf)
    probe = str(explicit_id) if explicit_id not in (None, "") else _probe_id(table)
    try:
        _build_row(table, {**data, idf: probe})
    except ToolError as e:
        return fail(str(e), table=table, kind="validation")

    try:
        with ctx.store.tx(table, "counters", actor=ctx.actor, note=f"tool:table.create:{table}") as tx:
            if explicit_id not in (None, ""):
                new_id = str(explicit_id)
                if tx.find(table, **{idf: new_id}) is not None:
                    return fail(
                        f"{table} 已存在主键 {new_id}；要改它请用 table.update（create 不允许覆盖既有行）",
                        table=table,
                        id=new_id,
                        kind="duplicate_id",
                    )
            else:
                new_id = _allocate_id(tx, table)
            data[idf] = new_id
            _touch_timestamps(table, data, create=True)
            # 派生字段要在时间戳之后、校验之前补：它们参与 schema 校验之外的一致性检查
            _fill_derived(table, data, create=True)
            try:
                _obj_row, merged = _build_row(table, data)
            except ToolError as e:
                return fail(str(e), table=table, id=new_id, kind="validation")
            tx.upsert(table, merged, note="tool:table.create")
    except (IdExhausted, StoreError) as e:
        return fail(f"{table} 建行失败：{e}", table=table, kind="store_error")
    return ok(new_id, table=table, id=new_id, id_field=idf, row=merged,
              normalized=normalized,
              **({"quote_evidence": quote_reading} if quote_reading else {}))


def _void_route_hint(table: str, row: Mapping[str, Any]) -> str:
    """旧路对撤销五格受控拒时，补一句指向专用写口（边界不放开，只是指出正路）。

    2026-12-09（R-2/R-4）：五格留痕由 `verify.void_experiment` 现算；`table.update`
    仍然拒绝「缺格 / sha 形态不对」的手填行，不因为有了专用口就放宽。
    """
    if table != "experiments" or str(row.get("status") or "") != S.EXPERIMENT_VOIDED:
        return ""
    return ("；正路：`verify.void_experiment(experiment_id=…, why=…)` —— 五格留痕由框架现算"
            "（谁撤的 / 事务时刻 / 64 位 sha / 理由 / 码），不要在这里手填。")


def _responsibility_reown_refusal(table: str, current: Mapping[str, Any],
                                  patch: Mapping[str, Any], who: Mapping[str, Any],
                                  store: Any) -> tuple[str, str] | None:
    """责任面（接手老 e-proof 稿）只放行读/改/作废，不许改 experiments 行的归属格：
    否则接手人可把 owner_instance_code 改成自己，释放占用后仍永久拥有该行。"""
    cells = {"owner_instance_code", "owner_task", "owner_instance"}
    if str(table or "") != "experiments" or not any(str(k) in cells for k in (patch or {})):
        return None
    cur_code = str(_RS.owner_of(current).get("code") or "")
    my_code = str((who or {}).get("code") or "")
    if (cur_code and my_code and cur_code != my_code
            and _RS._claim_responsible("experiments", current,
                                       role=str((who or {}).get("role") or ""),
                                       code=my_code, store=store)):
        return ("row_owner_readonly",
                "row_owner_readonly：你凭接手的 e-proof 稿对这个 experiments 行只有读/改/作废的"
                "临时责任面，不能改归属格（owner_task / owner_instance / owner_instance_code）"
                "——归属是历史事实；释放占用后责任面即失效，不能靠自改归属永久接管。"
                "要改归属只能走人工/修复审计口。")
    return None


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 原文（旧 param space）：「取 numericproof._space_reading 的既有字段」。规模读数的内部函数名属实现；模型要知道的是「可以直接给区间 / 枚举例数 / 那一行那三格」。
# 判据：`tests/test_tool_face_three_segments.py` 钉住这条 needle（'_space_reading'）
# 仍在注释里、且不在模型可见面上。
@tool(
    "table.update",
    "改一行：statements 改 status/kind/quote_reason；放弃按五档给证据；"
    "refuted 只经证伪通道：证伪论证稿 + V 签 → own.refute_by_sign。",
    _obj(
        {
            "table": _TABLE_PROP,
            "id": {"type": "string", "description": "要改的行主键"},
            "patch": {
                "type": "object",
                "description": ("只写要改的字段。改 `statements` 时：`status` / `kind` / "
                                "`quote_reason` 就地改；**放弃**写 `{\"status\":\"abandoned\"}`"
                                " + 顶层五档理由。**命题判错不在这里改**：`refuted` 只能经"
                                "证伪通道（证伪论证稿 → 证伪形态 V 签 → "
                                "`own.refute_by_sign`）；写 `{\"status\":\"refuted\"}` 或任何"
                                "证伪证据格都会得到受控拒与指路（一个字节都不写）。"),
                # 声明面与 `secretary_statement` 的白名单逐键对齐：这三格就地改
                # （`STATEMENT_META_PATCH_KEYS`），下面四格是终态那一路的「证据格」
                # （`STATEMENT_RETIRE_PATCH_KEYS`，只用来判证据，不是可写列）。
                "properties": {
                    "status": {
                        # 这里**不写 `enum`**：`table.update` 是通用写口，`status` 的词表
                        # 按表而异（statements 是 STATEMENT_STATUSES、lit_candidates 是
                        # CANDIDATE_STATUSES …）。声明层的 enum 只能是一张表的词表，写上去
                        # 就会把别的表的合法状态挡在参数校验（`param_error`）—— 实测：
                        # `lit_candidates` 的 `{"status": "withdrawn"}` 被 statement 那一套
                        # 词表拒掉，路由表里 withdraw 那条正路整条不通。逐表的词表由行类
                        # `validate()` 在落盘前判（下面 `_build_row` 那一处）。
                        "type": "string",
                        "description": "这一行的状态（含 refuted / abandoned 两个终态）。"
                                       "`refuted` 只能经证伪通道落，不在这里改。",
                    },
                    "kind": {
                        "type": "string",
                        "description": "命题类（theorem / lemma / proposition / corollary / "
                                       "conjecture / concept / definition）。",
                    },
                    "quote_reason": {
                        "type": "string",
                        "description": "这一行的理由正文；放弃 / 判错时不要手写时间戳。",
                    },
                    "construction": {
                        "type": "string",
                        "description": ("证伪的老证据格（历史形状）：今天 `table.update` **不收**"
                                        "它 —— `refuted` 只能经证伪通道（证伪论证稿 → "
                                        "证伪形态 V 签 → `own.refute_by_sign`）。给了它只会"
                                        "得到受控拒与指路（`refute_requires_refutation_channel`）。"),
                    },
                    "counterexample_valid": {
                        "type": "boolean",
                        "description": ("反例实验那一路的配套格（历史形状）：`table.update` 不再"
                                        "用它落 `refuted` —— 同上只能经证伪通道。"),
                    },
                    "hard_to_prove": {
                        "type": "string",
                        "description": ("「难以自证」那一档的理由（写在本 patch 里）；它不是终态，"
                                        "`status` 不动。"),
                    },
                    "proof_no": {
                        "type": "integer", "minimum": 1,
                        "description": "`hard_to_prove` 指哪一份证明（缺省 1，写在本 patch 里）。",
                    },
                },
            },
            "abandon_kind": {
                "type": "string", "enum": list(_SA.ABANDON_KINDS),
                "description": "换号理由的档（五档）：math_error（命题有实质数学错误）/ "
                               "difficulty（证明遇到难以逾越的困难）/ counterexample"
                               "（发现反例）/ space_too_large（枚举空间过于宏大）/ "
                               "no_longer_needed（命题没错，只是对核心理论成果不再需要："
                               "贡献度/相关度不足、已被新命题替代、论文/文档未引用）。只在 "
                               "patch.status=abandoned 时用，且那时必填。"},
            "abandon_basis": {
                "type": "string",
                "description": "换号理由正文：math_error 点名错在第几步、错是什么；difficulty "
                               "说清难在哪；counterexample 写清哪一个参数组让它假；"
                               "space_too_large 写清为什么在合理成本内做不到；"
                               "no_longer_needed 写清为什么对核心理论成果不再需要（不要拿它"
                               "掩盖数学错误或困难）。只在 "
                               "patch.status=abandoned 时用，且那时必填。"},
            "defect_ref": {
                "type": "string",
                "description": "math_error 档必填：`verifications/<6 位命题号>.jsonl#"
                               "v-<6 位验证号>`，命题号必须是**被放弃的这条**；那一行要判"
                               "「有毛病」且 proof_sha256 与现行证明一致（跨命题 / 陈旧 ⇒ 拒）。"},
            "difficulty": {
                "type": "string",
                "description": "difficulty 档必填：说清难在哪（缺哪条引理 / 哪一步的界对不上"
                               " / 哪条假设用不上）；秘书会判它是不是真困难、难在哪"
                               "（没判成或判不是 ⇒ 拒）。"},
            "salvaged": {
                "type": "array",
                "description": "difficulty 档可选（业主 2026-11-15：放弃时可以"
                               "不指向任何引理；之后按正常流程注册新命题、再在后续动作"
                               "里记成可取之处，是合法路径）。给了才逐条判：在册、"
                               "status=active、kind=lemma、不是这条自己、正文与证明都在、"
                               "有经手人（空壳 ⇒ abandon_salvaged_not_reviewable）；秘书同一问判它是不是"
                               "从原证明拆出来的。判据不看 created_at —— 引理比被放弃的"
                               "那一条晚注册不是问题。",
                "items": {"type": "object",
                          "properties": {"label": {"type": "string"},
                                         "stmt_id": {"type": "string"}},
                          "required": ["stmt_id"]}},
            "experiment_id": {
                "type": "string",
                "description": "counterexample 档必填：`experiments` 里那条反例实验的号 —— "
                               "那一行要 `result=refutes`、带非空反例、且检验的是被放弃的"
                               "这一条（引一条不存在的实验 / 没反驳它的实验 / 另一条命题的"
                               "反例 ⇒ 拒）。"},
            "space": {
                "type": "object",
                "description": "space_too_large 档必填：枚举参数与规模。可直接给各维区间"
                               "（`[lo, hi]`）/ 枚举例数，也可给实验行那三格"
                               "（`observations` / `certificate` / `search_bound`）—— 取 "
                               "那一行那三格的既有规模字段；自由文本或读不出"
                               "规模 ⇒ 拒。"},
        },
        required=("table", "id", "patch"),
    ),
    side_effect="write_local",
    roles=TOOL_ROLES,
    # 豁免清单成员：data 是主键字符串（标量），声明不出键集合。
    returns=("data=主键（标量）；meta.row 是合并后实际落盘的整行；meta.normalized 列出这一笔"
             "被排序去重过的集合字段与被剥掉多余 `library/` 前缀的 `literature.path`"
             "（空列表 = 一个字节都没动）。"
             "被兜底接管那一档 data 是对象（同上：backstop / state / what_happened / row / "
             "refused_by_backstop …）。"),
    scenario="改正文字段、状态或放弃理由时用它；正文不在这里改。",
    example="把一篇文献标成已消化；返回改后的整行与本次自动整理过的字段。",
    example_code='table.update(table="literature", id="000000", patch={"processed": True})',
    tags=("table", "crud", "write"),
)
def table_update(ctx: TableContext, *, table: str, id: str, patch: Mapping[str, Any],
                 abandon_kind: str = "", abandon_basis: str = "",
                 defect_ref: str = "", difficulty: str = "",
                 salvaged: Sequence[Mapping[str, Any]] | None = None,
                 experiment_id: str = "",
                 space: Mapping[str, Any] | None = None) -> ToolResult:
    """部分更新。
    实现上是"读整行 → 覆盖 patch → 整行校验 → 整行写回"，而不是"只写 patch 的字段"：
    后者要先做字段级校验，等于把 `validate()` 的逻辑拆开重写一遍，两套规则迟早会漂移。
    整行验证则天然保证"改完之后这一行仍然是合法的"（比如 `concept_ids` 改完必须仍是
    升序去重的形态 —— 那一档现在由 `schema.normalize_set_fields` 在写前排好序，
    读数落在 `meta.normalized` 上，见 `_hand_typed_id_refusal` 同批的 D5）。
    `literature.path` 的两格（M4，2026-11-05）见 `table.create` 的同名一段：归一化只在
    这一笔真的写了 path 时做（patch 里没有 path ⇒ 存量原样保留，不替业主改盘）。
    ## `literature` 的两道写侧判据（2026-11-21 BOOKPORT ②）
    1. 身份格不许改（`_literature_identity_refusal`）：`title` / `doi` / `year` /
       `authors` / `venue` / `type` / `language` 一出现就受控拒
       （`identity_cell_refused`）。理由与 26 次真机读数见那个函数的 docstring ——
       一句话：`dedup_key` / `_keys` 由 `title` + `year` + `doi` 算而本口不重算，
       "第二个写者"会把"同一篇文献只有一个主键"写坏；且改完还是同一个 `lit_id`
       却是另一篇文献（那是绕过"只有用户点名的才可入库"的改写，不是维护）。
    2. 写 `path` 要过用户声明闸（`_literature_declaration_refusal`，与 `table.create`
       同一份判据）：指针指向未声明的文件 ⇒ `not_declared_reference`。状态格
       （`processed` / `download` / `matched` / `pages` / 租约那几格）与 `summary`
       （正文闸）照旧可写。

    ## 换号理由那七格（业主 2026-11-07 裁定）
    `abandon_kind` / `abandon_basis` / `defect_ref` / `difficulty` / `salvaged` /
    `experiment_id` / `space` 不是可写的列：它们是"放弃命题"这件事的理由形状。`statements`
    那一笔在下发路由之前把它们并进载荷，于是 `Secretary.amend_statement_meta` 能在写之前判它们
    （受控拒 = 一个字节都不写）。判据本体只有一份（`statementabandon.check_abandon_reason`），
    五档各有各的证据：math_error 要 `defect_ref`、difficulty 要 `difficulty`（`salvaged`
    可空：放弃之后按正常流程注册新命题是合法路径）、counterexample 要 `experiment_id`、
    space_too_large 要 `space`。

    ## 标记为错误（`status="refuted"`）**不在这条路**（业主 2026-11-29 裁定）
    `table.update(patch={"status": "refuted"})` 受控拒（`refute_requires_refutation_channel`），
    拒信原文点名三步正路：证伪论证稿（`manuscripts/B/b-proof-<稿号>.md`）→ 送 V 拿对
    那份论证的证伪形态签 → `own.refute_by_sign`。判据本体只有一处：
    `secretary_statement_meta.refute_shortcut_refusal`（拒信也在那里）；这一笔在
    `_direct_write_disposal` 之后、动盘之前就被兜底方拒，盘上一个字节都不变。
    改前那套"三选一证据"（`defect_ref` / `experiment_id` / `construction`）不再能把一行推成
    `refuted`：它们只是「哪一轮判词 / 哪一条反例触发了这次证伪」的读数，证伪稿与 V 签一样
    不能少（裁定逐字：「refuted 类需要有证伪的证据，所以仍然需要**证伪稿**和**证伪形态
    V 签**，**不准封**」——"不准封"指终态行仍能挂证伪稿，不是指这里可以留短路口）。
    """
    try:
        idf = _spec_of(table)["id_field"]
    except ToolError as e:
        return fail(str(e), table=table, kind="unknown_table")
    # ---- 直写兜底：同 `table.create`（见 `_direct_write_disposal`）。
    # 这一格也是"V 签完之后把档位写强"那条路被接管的地方：同一份内容再交一次，
    # 秘书会按 `verifications` 里那一签决定升不升档（升档就地改那一行、不新建）。
    if not patch:
        return fail("patch 不能为空（空 patch 只会更新 updated_at，通常是调用方写错了）", table=table, id=id, kind="param_error")
    # ---- `research_questions` 没有通用改行口（2026-11-28，FIXADP D-① 的口②）。
    # 位置与 create 同一处（`_research_questions_write_refusal` 三份拒信那一处），
    # 且在直写处分与动盘之前：状态机与来路校验不该被一个"通用改行"绕过去。
    research_refused = _research_questions_write_refusal(table=table, op="update",
                                                         role=_caller_role())
    if research_refused is not None:
        return research_refused
    # ---- 换号理由七格：只在写 `statements` 时并进载荷（别的表没有这一档）---------
    extra_abandon = {k: v for k, v in (
        ("abandon_kind", abandon_kind), ("abandon_basis", abandon_basis),
        ("defect_ref", defect_ref), ("difficulty", difficulty),
        ("salvaged", salvaged), ("experiment_id", experiment_id),
        ("space", space)) if v not in (None, "", (), [], {})}
    payload = dict(patch or {})
    if extra_abandon:
        if str(table or "") != "statements":
            return fail(
                f"换号理由（{sorted(extra_abandon)}）只对 table='statements' 有意义 —— "
                f"这一笔改的是 {table!r}，那几格没有落点。整笔不写。",
                table=table, id=id, kind="param_error")
        payload.update(extra_abandon)
    # ---- 形式化证据的同一个口（2026-11-28 FIXCROSS ①）：`method="formal"` 只能经
    # `formal.record`。位置在直写处分之前、动盘之前：与 create 同一道判据（`_formal_evidence_refusal`），
    # 堵的是"先建 numeric、再改 formal"那第二步（它绕的是同一件东西：不跑检查器）。
    formal_refused = _formal_evidence_refusal(table, payload)
    if formal_refused is not None:
        return formal_refused
    # ---- `tasks` 台账的写侧判据（D12）：与 `table.create` 同一处判据、同一组理由码。
    # 这一格堵的是同一形状的第二个口子：update 可以把一行直接改成 `item_state="done"`，
    # 而那条路的语义是"绕过状态机伪造收口"，与 create 写的 done 是同一件事。
    # 注意这一笔判的是**载荷**（patch 写了什么）；"这一笔动的是谁那一行"由事务内
    # `_tasks_write_target_refusal` 判（洞②：改前只判载荷 ⇒ 改别人的行全放行）。
    tasks_refused = _tasks_write_refusal(table=table, row=dict(patch or {}), op="update")
    if tasks_refused is not None:
        return tasks_refused
    refused = _direct_write_disposal(ctx, table=table, op="update",
                                     payload=payload, id=id, idf=idf)
    if refused is not None:
        return refused

    normalized: list[str] = []
    quote_reading: dict = {}
    try:
        with ctx.store.tx(table, "counters", actor=ctx.actor, note=f"tool:table.update:{table}") as tx:
            current = tx.find(table, **{idf: id})
            if current is None:
                return fail(f"{table} 里没有主键 {id}", table=table, id=id, found=False, kind="not_found")
            # ---- `tasks` 的**目标行**判据（洞②）：先取到盘上那一行，再判"它归不归我"。
            # 位置在事务内、拿到 `current` 之后（与下面 K11 的 `_RS.write_refusal` 同型）：
            # 归属是行上的事实，不在 `patch` 里 —— 改前判的是 `dict(patch)`，于是
            # `table.update(tasks, id=别人那一行, patch={"detail": …})` 全放行。
            tasks_target_refused = _tasks_write_target_refusal(
                table=table, target=current, op="update")
            if tasks_target_refused is not None:
                return tasks_target_refused
            # 主键是行的身份。允许"顺手改主键"等于允许把 delete+create 伪装成 update，
            # 而所有外键都指向旧代号 —— 那样会一次性造出一片悬空引用。
            if idf in patch and patch[idf] != id:
                return fail(
                    f"不允许修改主键 {idf}（{id} → {patch[idf]}）。"
                    "主键是外键的锚点，改了会让所有引用它的行变成悬空引用；"
                    "确实需要请先 table.delete 再 table.create，并自行迁移引用。",
                    table=table,
                    id=id,
                    kind="primary_key_change",
                )
            merged_raw = dict(current)  # 整行起步 = 未在 patch 里出现的字段自动保留
            merged_raw.update(patch)
            # ---- 行级归属（K11）：改别人那一行 ⇒ 受控拒（判据本体在 `rowscope`）。
            # 位置在事务内、拿到 `current` 之后：归属是**行上的事实**，不在载荷里。
            _who = _RS.caller(ctx.store)
            _forged = _RS.forged_owner_fields(patch, role=_who["role"],
                                              task_id=_who["task_id"],
                                              instance=_who["instance"],
                                              code=_who.get("code") or "")
            if _forged is not None:
                return fail(_forged[1], table=table, id=id, kind=_forged[0])
            _reown = _responsibility_reown_refusal(table, current, patch, _who, ctx.store)
            if _reown is not None:
                return fail(_reown[1], table=table, id=id, kind=_reown[0])
            _owner_refused = _RS.write_refusal(table, current, op="update",
                                               role=_who["role"], task_id=_who["task_id"],
                                               instance=_who["instance"], code=_who.get("code") or "",
                                               store=ctx.store)
            if _owner_refused is not None:
                return fail(_owner_refused[1], table=table, id=id, kind=_owner_refused[0])
            # ---- `literature` 身份格的写侧判据（BOOKPORT ②）：本口不改"这一行是谁"。
            # 位置在归属判据之后、正文闸之前：归属是更基本的前提（改别人的行先拒），
            # 主键与"行不存在"这两档更准的读数已经在前面给过。
            identity_refused = _literature_identity_refusal(
                table=table, patch=patch, idf=idf)
            if identity_refused is not None:
                return identity_refused
            # ---- `literature.summary` 的正文闸（与 `table.create` 同一处判据、同一份实现）：
            # 只在 patch 真的写了 summary 时判 —— 只改 `processed` / `download` 不构成
            # 新断言，存量行里的旧断言不归这一笔管（本路 ① 的口径）。
            if table == "literature" and "summary" in patch:
                summary_refused = _literature_summary_refusal(
                    table=table, summary=merged_raw.get("summary"), op="update")
                if summary_refused is not None:
                    return summary_refused
            # ---- `literature.path` 写入前归一化（M4）：只在"这一笔真的写 path"时做
            # （patch 里没有 path ⇒ 盘上那一份原样保留）。存量坏行由业主另行处置，工具不
            # 替它悄悄改（"不擅自改存量"）；它若挡住这一笔，会由形状闸以可读的拒信点名。
            path_normalized = ("path" in patch) and _normalize_literature_path(table, merged_raw)
            # ---- 集合字段写入前归一（D5）：与 `table.create` 同一处判据、同一份读数。
            # 位置同样在 `_fill_derived` 之前（派生字段要看落盘的那一份次序）。
            normalized = S.normalize_set_fields(table, merged_raw)
            if path_normalized:
                normalized.append("path")
            if "path" in patch:
                path_refused = _literature_path_refusal(ctx, table=table,
                                                        rel=merged_raw.get("path"), id=id)
                if path_refused is not None:
                    return path_refused
            # ---- `literature.path` 也过用户声明闸（BOOKPORT ②，与 `table.create` 同一份）：
            # 指针指向哪份字节是入库判据管的（`path` 不在身份格名单里，但它必须指到
            # 用户点名的文件）。位置在归一化之后：核查的是**要落盘**的那一份路径。
            if table == "literature" and "path" in patch:
                decl_refused = _literature_declaration_refusal(
                    ctx, table=table, data={"path": merged_raw.get("path")},
                    op="update")
                if decl_refused is not None:
                    return decl_refused
            # ---- 引文回验（与 `table.create` 同一处接线、同一份判据）：这一笔在动
            # "引文已核过"的断言（`quote_verified` / `quote_mode` / `quote_span` /
            # `quote_call_sha256` 任一出现在 patch 里）才跑 —— 只改理由不构成新断言。
            # 位置在 `_fill_derived` 之前：派生字段看到的是降档后的那一份。
            if table == "relations" and any(key in patch for key in _QUOTE_ASSERT_KEYS):
                quote_refused, quote_reading = _quote_evidence_on_relations_write(
                    ctx, table=table, data=merged_raw)
                if quote_refused is not None:
                    return quote_refused
            _touch_timestamps(table, merged_raw, create=False, patch=patch)
            _fill_derived(table, merged_raw, create=False, patch=patch)
            try:
                _obj_row, merged = _build_row(table, merged_raw)
            except ToolError as e:
                _msg = str(e) + _void_route_hint(table, merged_raw)
                return fail(_msg, table=table, id=id, kind="validation")
            tx.upsert(table, merged, note="tool:table.update")
    except (IdExhausted, StoreError) as e:
        return fail(f"{table} 更新失败：{e}", table=table, id=id, kind="store_error")
    return ok(id, table=table, id=id, id_field=idf, row=merged, normalized=normalized,
              **({"quote_evidence": quote_reading} if quote_reading else {}))


# 2026-12-09（业主已批准「甲」）：能力段从 114 字压到 67 字，判据是
# `tests/test_tool_face_three_segments.py::test_every_tool_has_three_segments_within_budget`
# （能力段 <= 100 字）。压掉的两条细节一条都没删，搬到 `id` 的 description：
# 改字段用 `table.update`（它的参数是 patch）、本工具没有 fields 参数。
# 能力段只留两条最要紧的语义：删的是整行而不是字段；被 concepts/literature 引用时会被拒并列出引用者。
@tool(
    "table.delete",
    "删除一整行（不是删字段）；被 concepts/literature 引用时会被拒绝并列出引用者；"
    "改字段用 table.update。",
    _obj({"table": _TABLE_PROP, "id": {
        "type": "string",
        "description": ("要删的行主键。本工具只删整行，没有 fields 参数（传了会被参数门拒）；"
                        "要改某几个字段请用 table.update（参数是 patch，按主键合并）。")}},
         required=("table", "id")),
    side_effect="write_local",
    roles=TOOL_ROLES,
    # 豁免清单成员：data 是布尔标量（是否真的删掉了），声明不出键集合。
    # 引用者清单在 meta.references 里（被拒时是原因，放行时是将会悬空的清单）。
    returns=("data=是否真的删掉了（布尔标量）；meta.references 列出引用者（被拒时是原因，"
             "放行时是将会悬空的清单）。被兜底接管那一档 data 是对象（同上）。"),
    scenario="删一条确实要作废、也没被引用的行；有引用先把引用删掉。",
    example="删一条多余的关系；返回是否真删掉了，被引用时列出引用者。",
    example_code='table.delete(table="relations", id="000012")',
    tags=("table", "crud", "write"),
)
def table_delete(ctx: TableContext, *, table: str, id: str) -> ToolResult:
    """删除 + 外键保护。

    没有回收站：一行删掉就没了，连"原来是谁引用的"也一并消失。所以这里
    宁可误拒（调用方可以先删关系）也不能误删 —— 拒绝是可以用一句话解释的，
    而 `dangling_*` 是只能靠重建数据才能修的事故。
    """
    try:
        spec = _spec_of(table)
    except ToolError as e:
        return fail(str(e), table=table, kind="unknown_table")
    idf: str = spec["id_field"]
    # ---- `research_questions` 没有删除这一档（2026-11-28，FIXADP D-① 的口③）。
    # 位置在兜底处分与动盘之前：删一行 = 让 `search_requests.for_question_id` 变悬空引用，
    # 而问题台账的收口是"推到 dropped"，不是"把行抹掉"。
    research_refused = _research_questions_write_refusal(table=table, op="delete",
                                                         role=_caller_role())
    if research_refused is not None:
        return research_refused
    # ---- 删除也走一次兜底：`lit_candidates` 的行「删掉」按意图分派成「撤掉」（见
    # `_direct_write_disposal`）—— 物理删会把"第 3 号被撤了哪一篇、为什么"永久抹掉，
    # 而序号不复用只有在那一行还在盘上时才成立。别的表的删除不制造证据 ⇒ 判据放行。
    no_delete = _direct_write_disposal(ctx, table=table, op="delete",
                                       payload={}, id=id, idf=idf)
    if no_delete is not None:
        return no_delete
    # 声明所有会被读到的表（引用扫描要逐张查）+ counters。
    # counters 这次并不写，但写操作一律显式带上它：让"这张表会不会被动到"这件事
    # 在代码里一眼可见，而不是靠"tx() 会偷偷加"这条隐式知识。
    tables = tuple(sorted({table, "counters", *_ref_tables(table)}))

    try:
        with ctx.store.tx(*tables, actor=ctx.actor, note=f"tool:table.delete:{table}") as tx:
            row = tx.find(table, **{idf: id})
            if row is None:
                return ok(False, table=table, id=id, found=False, deleted=False)
            # ---- `tasks` 的删除闸（洞③）：改前这里**零闸** —— `_RS.write_refusal` 对
            # `tasks` 立即返回 None，表级那道直写闸也不开这张表 ⇒ 任何角色可删任意任务
            # 行（探针实测把 M 的顶层行与兄弟行都删掉了）。判据与 update 同一处
            # （`_tasks_write_target_refusal`，判的是盘上这一行归谁），所以"只允它自己
            # 那一趟删自己那一行"，跨行删除只留 conductor 的受控口（框架自己走 `tx`）。
            tasks_refused = _tasks_write_target_refusal(table=table, target=row, op="delete")
            if tasks_refused is not None:
                return tasks_refused
            # ---- 行级归属（K11）：删别人那一行 ⇒ 受控拒（与 update 同一处判据）。
            _who = _RS.caller(ctx.store)
            _owner_refused = _RS.write_refusal(table, row, op="delete",
                                               role=_who["role"], task_id=_who["task_id"],
                                               instance=_who["instance"],
                                               code=_who.get("code") or "",
                                               store=ctx.store)
            if _owner_refused is not None:
                return fail(_owner_refused[1], table=table, id=id,
                            found=True, deleted=False, kind=_owner_refused[0])
            refs = _find_references(tx, table, id)
            if refs and table in _BLOCKING_TARGETS:
                return fail(
                    f"不能删除 {table} {id}：仍被 {len(refs)} 处引用（{_format_refs(refs)}）。"
                    "请先删除或改指这些引用 —— 静默删除会让 verify 报 dangling_*，"
                    "而那时已经查不出原来是谁引用的。",
                    table=table,
                    id=id,
                    found=True,
                    deleted=False,
                    references=refs,
                    kind="referenced",
                )
            # `R-57`（`draft/28` §173 登记、§176 修）：必须走 `tx.delete`，不许就地改
            # `tx.rows(table)`。就地改的形态是"快照变了、事件流里没有痕迹" ⇒ `rebuild()`
            # 之后这一行复活，而返回的每个计数都"正常"（没有任何读数会告诉读的人
            # "恢复出来的数据比删之前多"）。
            # `tx.delete` 会追加一条 `op="delete"` 事件（含被删的整行，供审计）、
            # 在重建时被重放、并且自己把这张表标脏 —— 所以这里不再需要
            # §173 那会儿用来绕过 `mark_dirty` 缺失的 `_mark_dirty` helper
            # （那个 helper 与它的 `noqa: SLF001` 已随本次修法一起删除）。
            removed = tx.delete(table, id)
            if removed is None:
                # 走不到：上面 `tx.find(table, **{idf: id})` 已经找到过它，而 `tx.delete`
                # 用的是同一个比较（`r.get(idf) == key`）与同一份内存行。
                # 之所以留着这一格并让它响亮地失败（而不是返回 `ok(False, deleted=False)`）：
                # ① 三态纪律 —— "没删到"与"删的时候发现库里对不上"是两件事，后者不该折成
                #    "工具跑完了、什么都没删"；
                # ② `tests/test_tools_branch_key_sets.py` 把每个模块里看不清的 `ok(...)`
                #    调用点数钉在表里（`data` 不是字面量 dict 的那种就算看不清），
                #    而这里返回的是 bool 标量、静态读不出键 ⇒ 多一处就得多改一次那张表；
                #    走 `fail` 那条路（`except StoreError` 已经在下面）不占那一栏。
                raise StoreError(
                    f"{table} {id} 在本次事务里刚刚还在，删除却没命中 —— "
                    "内存行与主键比较出现了不一致，请先 `verify` 再继续（本次事务已放弃）"
                )
    except StoreError as e:
        return fail(f"{table} 删除失败：{e}", table=table, id=id, kind="store_error")
    return ok(True, table=table, id=id, found=True, deleted=True, references=refs)


@tool(
    "table.count",
    "统计行数（filter 做等值过滤）。",
    _obj({"table": _TABLE_PROP, "filter": _FILTER_PROP}, required=("table",)),
    side_effect="read",
    roles=TOOL_ROLES,
    # 豁免清单成员：data 是整数行数（标量），声明不出键集合。
    # 依据在实现里逐字写着（`table_count` 的 docstring："计数不该受 limit 影响"）。
    returns="data=整数行数（**标量，无键集合**）。",
    # 2026-11-28 DUPTOOLS（审计 §横切二 G2）：`table.count` 与 `table.list` 的重叠本批取 (b) ——
    # 两件都留在面上（`for_role` 现算），但这一件的场景段收成「只在 …（走主入口）」一种形态。
    # 判据 `tests/test_fix_dup_tools.py::test_a_*` 逐角色读渲染出来的这一行；反真空把
    # 「只在」那一句换成"任何时候都能用"必须红。为什么不再加一行政策：`READ_USAGE`
    # 的 400 字预算是另一条判据钉着的（D/F/H 已到 393/383/396），加一行就把它顶红。
    scenario="只在只要数量时用它（要行 / 分页 / 投影走 table.list）；计数不受 limit 影响。",
    example="数一数还有多少条待办任务；返回一个整数。",
    example_code='table.count(table="tasks", filter={"item_state": "queued"})',
    tags=("table", "crud"),
)
def table_count(ctx: TableContext, *, table: str, filter: Mapping[str, Any] | None = None) -> ToolResult:
    """计数。单独给一个工具（而不是让调用方拿 list 数长度）：计数不该受 limit 影响。"""
    try:
        _spec_of(table)
    except ToolError as e:
        return fail(str(e), table=table, kind="unknown_table")
    raw_rows: list[dict] = []
    try:
        narrowed = _rows(ctx, table, raw_out=raw_rows)
    except _TasksNoIdentity as e:
        return fail(str(e), tool="table.count", kind="tool_error", **_scope_meta(ctx, table))
    n = len(_match_filter(narrowed, filter))
    return ok(n, table=table, total=n, filtered=bool(filter),
              **_scope_meta(ctx, table, rows=raw_rows, narrowed=len(narrowed)))


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 原文（旧 summary）：「（从 dataclass 与 schema 反射）」。字段与词表是反射出来的内部机制；模型面只需要知道「它一次给出全部字段与词表」。
# 判据：`tests/test_tool_face_three_segments.py` 钉住这条 needle（'反射得到'）
# 仍在注释里、且不在模型可见面上。
@tool(
    "table.schema",
    # 张数必须现算（2026-10-07 修，R6 的 `draft/63 §3-2`）：这里原写死"返回 6 张表"，
    # 而 `ALL_TABLES` 的真身是 17 —— 模型看到的摘要因此是假的，且全仓没有任何判据
    # 看着那句话（改前实测：`grep "返回 6 张表"` 在 tests/scripts/tools 里零命中）。
    # 现算的判据在 `tests/test_tool_summary_readings.py`（含"写死 6 必红"的负控）。
    f"返回 {len(ALL_TABLES)} 张表的字段名/类型/是否必填/默认值，以及全部受控词表。",
    _obj({"table": {"type": "string", "maxLength": 60}}),
    side_effect="read",
    roles=TOOL_ROLES,
    # 键名从实现读出（`table_schema` 的 ok(...)）：tables 里每个表名 → {fields,
    # primary_key, vocabularies}，键名是表名（所以不能写进键集合）。
    returns="{'tables','vocabularies'}；tables 的键是表名，值是 {'fields','primary_key','vocabularies'}。",
    scenario="不知道某张表有哪些字段、某格能填什么值时先查它。",
    example="查命题表的字段与候选值；返回该表字段表与全部词表。",
    example_code='table.schema(table="statements")',
    tags=("table", "meta"),
)
def table_schema(ctx: TableContext, table: str | None = None) -> ToolResult:  # noqa: ARG001
    """表结构自描述。

    为什么必须反射而不是手写：手写的 schema 说明是文档，文档会过期；
    过期的字段说明会直接导致智能体写出非法参数（然后被 validate 拒绝，白烧一轮）。
    同理，受控词表的取值一律 `getattr(S, name)` 现取，绝不在本模块复制一份。
    """
    vocabs = _vocabularies()
    tables: dict[str, Any] = {}
    # 2026-10-18（缺陷 ⑤）：`table="statements"` 只回一张表。真机（T4/T5）里模型要的是
    # 「一张表」的字段，而无参调用返回全部 17 张（47KB）⇒ 被上下文预算截断，于是它们改用
    # 「故意写错换字段名」那种笨办法（33 次失败调用里 15 次是 table.create）。
    _only = str(table or "").strip()
    for tname, spec in S.TABLES.items():
        if _only and tname != _only:
            continue
        cls = spec["row"]
        hints = _type_hints(cls)
        fields: list[dict] = []
        table_vocabs: dict[str, Any] = {}
        for f in dataclasses.fields(cls):
            tp = hints.get(f.name, f.type)
            required = f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING
            if f.default is not dataclasses.MISSING:
                default = _jsonable_default(f.default)
            elif f.default_factory is not dataclasses.MISSING:
                # 只在反射期调用，用于把 [] 之类如实展示出来
                default = _jsonable_default(f.default_factory())
            else:
                default = None
            item: dict[str, Any] = {
                "name": f.name,
                "type": _type_name(tp),
                "required": required,
                "default": default,
                # 形态说明也逐格给（不适用时 `None`）：数组里每个元素必须同形，
                # 否则按 `field["format"]` 读的调用方会在别的元素上拿 KeyError
                # （`placeholder` 同族，判据见 `test_tools_returns_declaration.py`）。
                "format": None,
                "example": None,
                # 「这三格每个元素都要在」，哪怕它不适用。
                #
                # 只在适用时才给 ⇒ 同一个 `fields[]` 里一部分元素有、另一部分没有，而
                # 本工具的用途恰恰是让智能体读受控词表：调用方按同一形状读
                # `field["enum"]` 会拿到 KeyError，而不是"这个字段没有词表"。所以如实
                # 给空值：`[]` = 这个字段确实没有候选值，`None` = 没有词表这件事本身；
                # 两者都不等于"我没读到"（三态纪律）。
                "literal_values": [],
                "vocabulary": None,
                "enum": [],
            }
            fmt = _FIELD_FORMAT.get((tname, f.name))
            if fmt:
                item["format"] = fmt["format"]
                item["example"] = fmt["example"]
            if typing.get_origin(tp) is typing.Literal:
                item["literal_values"] = list(typing.get_args(tp))
            vocab_name = _VOCAB_BY_FIELD.get((tname, f.name))
            if vocab_name:
                item["vocabulary"] = vocab_name
                item["enum"] = list(getattr(S, vocab_name))
                table_vocabs[f.name] = {"vocabulary": vocab_name, "values": item["enum"]}
            fields.append(item)
        for v_table, v_path, v_name in _NESTED_VOCAB:
            if v_table == tname:
                table_vocabs[v_path] = {"vocabulary": v_name, "values": list(getattr(S, v_name))}
        tables[tname] = {
            "file": spec["file"],
            "primary_key": spec["id_field"],
            "id_kind": spec["id_kind"],
            "uses_id_counter": spec["id_kind"] in S.ID_COUNTERS,
            "fields": fields,
            "required": [f["name"] for f in fields if f["required"]],
            "vocabularies": table_vocabs,
        }
    if _only and not tables:
        # 未知表 ⇒ 「可读拒信」（带在册表名），别让调用方读成"这张表没有字段"。
        retired = S.retired_table(_only)
        if retired is not None:
            # 退役表不是"表名写错了"：受控码与拒信分开，否则模型会去猜表名/以为要补登记。
            return fail(
                f"表 {_only!r} 已退役（{retired.get('retired_at') or ''}）："
                f"{retired.get('why') or ''}。表工具读不了也写不了它；"
                f"{retired.get('how') or ''}",
                kind="retired_table", table=_only)
        return fail(
            f"没有名为 {_only!r} 的表；在册的是 {sorted(S.TABLES)}",
            kind="unknown_table", table=_only)
    return ok({"tables": tables, "vocabularies": vocabs}, table_count=len(tables), vocabulary_count=len(vocabs))


# 这里的 summary / 参数说明是模型面契约，且被冻结在
# `tests/golden/tool_surface_snapshot.json`、`tests/golden/agent_surface_snapshot.json`
# 与 `tests/fixtures/tool_declaration_baseline.json` 里（前两份属 FC-27 `eval-criteria`：
# 重冻必须由人逐格看过）。2026-11-09 的"两把尺"统一让 `statements` 的默认搜索面变成
# `label` / `statement_full`（见 `STATEMENT_SEARCH_FIELDS`），因此 summary 与
# `query` / `fields` 的说明**按真口径写明**（不再写"默认全部标量字符串字段"）：
# 声明面与实现必须逐句对得上，否则模型会照着一句假的默认面去用工具。
# 重冻与版本：三份冻结面已按各自做法重冻（快照用 `--write`、契约基线补
# `contract_amendments`），并抬了 `PROMPT_VERSION`（summary 进 `tools_lines`）。
# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 原文（旧 param query）：「经 textutil.normalize 归一后包含」。归一化函数住哪属实现；模型要知道的是「全半角 / 大小写 / 标点 / 空白不敏感」这条用法。
# 判据：`tests/test_tool_face_three_segments.py` 钉住这条 needle（'textutil.normalize'）
# 仍在注释里、且不在模型可见面上。
@tool(
    "table.search",
    "子串匹配；statements 只搜 `label`/`statement_full`，其余搜标量字符串字段。",
    _obj(
        {
            "table": _TABLE_PROP,
            "query": {"type": "string", "minLength": 1,
                      "description": "要查找的子串（不做正则解释）。statements 表按内容面匹配："
                                     "label / statement_full 做归一化后包含"
                                     "（全半角 / 大小写 / 标点 / 空白不敏感）；归一后为空 ⇒ 受控拒绝"},
            "fields": {"type": "array", "items": {"type": "string"},
                       "description": "限定扫描字段；省略时：statements 表 = label / statement_full"
                                      "（与命题查口同一把尺），其它表 = 全部标量字符串字段。"
                                      "statements 上点名这两列之外的字段 ⇒ 受控拒绝"
                                      "（要按其它字段找请用 table.list 的 filter 或 table.get）"},
            "select": _SELECT_PROP,
            "limit": {
                "type": "integer",
                "minimum": SEARCH_LIMIT_MIN,
                "maximum": SEARCH_LIMIT_MAX,
                "default": SEARCH_LIMIT_DEFAULT,
            },
        },
        required=("table", "query"),
    ),
    side_effect="read",
    roles=TOOL_ROLES,
    # 键名从实现读出（`table_search` 的 ok(...)）：`fields` 是本次实际扫描的字段名
    # （不是 data 里的字典键）；`matched_fields` 在 meta 里，键是主键值。
    returns="{'table','query','fields','rows','total','returned'}；meta.matched_fields 的键是主键、值是命中的字段名。"
            "给了 `select` 时 meta 多一格 `select`（本次投影的字段名，按请求顺序）；"
            "不给就没有这一格（不适用，不是空串）。",
    scenario="只记得一个词、想找出哪些行提到它时用它；按字段筛用 table.list。",
    example="在命题里找提到「紧」的行；返回命中的 rows 与每行命中的字段。",
    example_code='table.search(table="statements", query="紧", limit=20)',
    tags=("table", "read"),
)
def table_search(
    ctx: TableContext,
    *,
    table: str,
    query: str,
    fields: Sequence[str] | None = None,
    select: Sequence[str] | None = None,
    limit: int = SEARCH_LIMIT_DEFAULT,
) -> ToolResult:
    """子串搜索（`select` 给了就只回这几个键，见 :func:`_projection_problem`）。

    刻意不做正则：这是数据面的"找一找"，正则属于文本面（`fs.search`）。
    大小写不敏感用 `casefold()` 而不是 `lower()` —— 后者对某些语言（如德语 ß）会漏匹配，
    而"大小写不敏感"的承诺必须是字面成立的。

    ## `statements` 上走的是命题查口那把尺（2026-11-09「两把尺」）

    通用表（`literature` / `relations` / …）仍是上面那句：`casefold` 裸子串、默认扫全部
    标量字符串字段。命题台账例外：搜索面是 `label` / `statement_full`，判据是
    `textutil.normalize` 后包含（全半角 / 大小写 / 标点 / 空白都折叠），与
    `statementledger.by_keywords` 是同一份实现（`textutil.matched_keywords`）⇒
    同一个查询在两处给出同一批行。三条边界（都是受控拒绝，不静默忽略）：
    - `fields=` 点名内容面之外的列（`proof_text` / `status` / `stmt_id` …）⇒ `param_error`，
      并指路 `table.list` 的 `filter`（等值）与 `table.get`（按号）；
    - `query` 归一化后为空（纯标点 / 纯空白）⇒ `param_error`（"这一问不成立"，不是 0 命中）；
    - 没有 `stmt_id` 的行不返回（台账行没有号就没有身份，与查口同一口径）。

    `fields` 与 `select` 是两件事，别混：前者说"搜哪些字段"，后者说"回哪几个键"。
    合并成一个名字会让"只想看 id 与名字"的调用方被迫改搜索范围。
    """
    try:
        _spec_of(table)
    except ToolError as e:
        return fail(str(e), table=table, kind="unknown_table")

    known = _field_names(table)
    if table == "statements":
        scanned = list(fields) if fields else list(STATEMENT_SEARCH_FIELDS)
    else:
        scanned = list(fields) if fields else _scalar_str_fields(table)
    bad = sorted({f for f in scanned if f not in known})
    if bad:
        return fail(f"{table} 没有字段 {bad}；可用字段：{sorted(known)}", table=table, kind="param_error")
    if not scanned:
        return fail(f"{table} 没有可用于子串搜索的标量字符串字段；请用 fields 显式指定", table=table, kind="param_error")
    statement_surface = table == "statements"
    if statement_surface:
        off = sorted(set(scanned) - set(STATEMENT_SEARCH_FIELDS))
        if off:
            return fail(
                f"`statements` 的搜索面是命题台账的内容面 {list(STATEMENT_SEARCH_FIELDS)}"
                "（与命题查口同一把尺：`textutil.normalize` 后包含）；"
                f"{off} 不在这一面里。要按其它字段找，请用 `table.list` 的 `filter`（等值）"
                "或 `table.get`（按号）—— 这里不静默忽略：否则「我搜了那一列却 0 条」"
                "会被读成「台账里没有」。",
                table=table, kind="param_error", fields=off)
    problem = _projection_problem(table, select, derived=False)
    if problem:
        return fail(problem, table=table, kind="param_error")

    if statement_surface:
        wanted = _text.normalized_keywords([query])
        if not wanted:
            return fail(
                f"查询 {query!r} 归一化后没有可比的词（纯标点 / 纯空白）⇒ 这一问不成立"
                "（不是「0 命中」）；请给一个有内容的词。",
                table=table, kind="param_error")
        needle = ""
    else:
        wanted = []
        needle = query.casefold()
    hits: list[dict] = []
    matched: dict[str, list[str]] = {}
    raw_rows: list[dict] = []
    try:
        scanned_rows = _rows(ctx, table, raw_out=raw_rows)
    except _TasksNoIdentity as e:
        return fail(str(e), tool="table.search", kind="tool_error", **_scope_meta(ctx, table))
    for row in scanned_rows:
        if statement_surface:
            if not str(row.get("stmt_id") or ""):
                continue  # 台账行没有号就没有身份（与查口同一口径）
            found_in = _statement_matched_fields(row, scanned, wanted)
        else:
            found_in = []
            for name in scanned:
                val = row.get(name)
                if isinstance(val, str):
                    if needle in val.casefold():
                        found_in.append(name)
                elif isinstance(val, (list, tuple)) and any(isinstance(x, str) and needle in x.casefold() for x in val):
                    found_in.append(name)
        if found_in:
            hits.append(dict(row))
            rid = str(row.get(_spec_of(table)["id_field"]))
            matched[rid] = found_in
    page = hits[:limit]
    if select is not None:
        # 投影只动"每一行回哪几个键"：`fields` 仍是本次实际扫描的字段名，分页读数不变。
        page = [_project_row(row, select) for row in page]
    return ok(
        {"table": table, "query": query, "fields": scanned, "rows": page, "total": len(hits), "returned": len(page)},
        table=table,
        total=len(hits),
        returned=len(page),
        matched_fields=matched,
        truncated=len(hits) > len(page),
        **({"select": list(select)} if select is not None else {}),
        **_scope_meta(ctx, table, rows=raw_rows, narrowed=len(scanned_rows)),
    )


# ---------------------------------------------------------------- 装配


#: 全部工具函数（保持声明顺序，便于按序注册与阅读）。
_TOOL_FUNCTIONS: tuple[Callable[..., ToolResult], ...] = (
    table_list,
    table_get,
    table_create,
    table_update,
    table_delete,
    table_count,
    table_schema,
    table_search,
)


def tool_specs() -> list[ToolSpec]:
    """未绑定 store 的工具清单（供装配前做目录/审计/文档生成）。"""
    return [fn.__tool_spec__ for fn in _TOOL_FUNCTIONS]  # type: ignore[attr-defined]


def _effective_roles(base: ToolSpec, injected: tuple[str, ...]) -> tuple[str, ...]:
    """把注入的角色集合按"只读角色不能拿写工具"过一遍。

    为什么要在这里做：`build_registry` 会把全部 `ROLES` 传进来，
    于是本模块的 8 个表工具（含 `create/update/delete`）会被声明给所有角色 ——
    包括只读的 C 与 H。实测过：`AgentH` 的工具面里出现了 `table.update`，
    即 审校者手里有能改稿件的刀。

    `ToolRegistry.for_role` 已经会做结构性拦截（防御不能只靠声明），
    但声明本身也应该对 —— 否则那条拦截会一直在“救火”，而调试者看到的
    角色工具数与声明不一致时会怀疑自己。
    """
    from . import READ_ONLY_ROLES, SIDE_EFFECTS_WRITE

    if base.side_effect in SIDE_EFFECTS_WRITE:
        out = tuple(r for r in injected if r not in READ_ONLY_ROLES)
        # 2026-11-28（FIXCONN-7）：L 的通用表写口整组不给（理由见
        # `NO_GENERIC_TABLE_WRITE_ROLES`）。只收写副作用那几件：读口照旧。
        return tuple(r for r in out if r not in NO_GENERIC_TABLE_WRITE_ROLES)
    return injected

def register(
    registry: ToolRegistry,
    *,
    store: Store,
    roles: Iterable[str] = TOOL_ROLES,
    actor: str = "tool",
) -> list[ToolSpec]:
    """把 8 个表工具注册进 `registry`，并把 store 绑定进 handler。

    为什么用 `partial` 而不是让 handler 收 `store` 参数：`ToolRegistry.call` 只把
    工具参数转发给 handler，且 `spec.params` 会被原样喂给 function-calling。
    若 store 出现在参数表里，LLM 就会看到一个它永远填不对的必填参数。
    把依赖绑在注册期，工具参数表里就只剩"数据"。
    """
    ctx = TableContext(store=store, actor=actor)
    out: list[ToolSpec] = []
    for fn in _TOOL_FUNCTIONS:
        base_spec: ToolSpec = fn.__tool_spec__  # type: ignore[attr-defined]
        spec = replace(base_spec, handler=partial(fn, ctx), roles=_effective_roles(base_spec, tuple(roles)))
        out.append(registry.register(spec))
    return out


# ---------------------------------------------------------------- 自检


def _selftest() -> int:
    """端到端自检：真建库、真走 registry、真校验正/负用例。返回 0 表示全过。"""
    import json
    import shutil
    import tempfile
    from pathlib import Path

    failures: list[str] = []

    def check(label: str, cond: bool, detail: str = "") -> None:
        print(f"  [{'PASS' if cond else 'FAIL'}] {label}" + (f" —— {detail}" if detail else ""))
        if not cond:
            failures.append(label)

    def show(label: str, res: ToolResult, limit: int = 220) -> None:
        body = repr(res.to_dict())
        if len(body) > limit:
            body = body[:limit] + "…"
        print(f"  {label}: ok={res.ok} data={body}")

    tmp = Path(tempfile.mkdtemp(prefix="agentflow_table_selftest_"))
    try:
        st = Store(tmp)
        st.init()
        # 2026-11-21 DGWIDE ③：`table.create(table="literature")` 造行也按用户声明核。
        # 自检要真的走到 `literature` 的建行成功支 ⇒ 先铺一份用户点名的投放处，
        # 并让那一行指向 library/ 下真实存在的文件（否则 verify 会报 file_missing）。
        (st.library / "selftest").mkdir(parents=True, exist_ok=True)
        (st.library / "selftest" / "lit-probe.pdf").write_bytes(b"%PDF-1.4 selftest")
        (st.root / "RELIABLE-REFERENCES.json").write_text(
            json.dumps({"paths": ["library/", "selftest/"],
                        "verbatim": "自检夹具点名 selftest/"},
                       ensure_ascii=False, default=str),
            encoding="utf-8", newline="\n")
        reg = ToolRegistry(name="selftest")
        # 绑定角色（`P-14`）：本自检要真的写表，而 `table.*` 的声明角色是 A/B/C/D ——
        # 取一个非只读角色（C 是只读，拿不到写工具）。
        reg.bound_role = "A"
        register(reg, store=st, roles=("A", "B", "C", "D"))
        print(f"[环境] 临时库={tmp}；已注册工具={reg.names()}")

        # ---- (1) 逐张 schema / count（张数现算：别再写死"六张表"）
        print(f"\n[1] {len(ALL_TABLES)} 张表 schema / count")
        for t in ALL_TABLES:
            cr = reg.call("table.count", table=t)
            check(f"table.count {t}", cr.ok and cr.data == 0, f"count={cr.data}")
        sr = reg.call("table.schema")
        check("table.schema ok", sr.ok, f"vocabulary_count={sr.meta.get('vocabulary_count')}")
        schemas = sr.data["tables"]
        for t in ALL_TABLES:
            info = schemas[t]
            vocab_fields = list(info["vocabularies"])
            print(
                f"    {t:<18} 主键={info['primary_key']:<12} 字段={len(info['fields']):>2} "
                f"必填={info['required']} 词表字段={vocab_fields}"
            )
        reflected = sorted(sr.data["vocabularies"])
        expected_vocabs = sorted(
            [
                "LIT_TYPES",
                "SEARCH_MODES",
                "RELATION_STATUS",
                "SEARCH_OUTCOMES",
                "DOWNLOAD_STATUSES",
                "QUESTION_STATUSES",
                "PRIORITIES",
                "REPORT_KINDS",
            ]
        )
        check("8 个受控词表全部反射出来",
              set(expected_vocabs) <= set(reflected),
              f"少了={sorted(set(expected_vocabs) - set(reflected))} 共反射 {len(reflected)} 个")
        for name in expected_vocabs:
            print(f"    词表 {name}: {sr.data['vocabularies'][name]}")
        check(
            "relations.concept_group_key 已补（依赖 concept_ids 派生）",
            "concept_group_key" in [f["name"] for f in schemas["relations"]["fields"]],
        )
        check(
            "literature 的嵌套词表 download.status 可见",
            "download.status" in schemas["literature"]["vocabularies"],
            str(schemas["literature"]["vocabularies"].get("download.status")),
        )

        # ---- 铺垫数据
        print("\n[2] 建行（含 r-NNNN 与派生字段）")
        r = reg.call(
            "table.create",
            table="search_requests",
            row={"timestamp": S.now_iso(), "topic": "群与域", "mode": "broad", "done": False},
        )
        # `r-NNNN` 是 `interactions.next_prefixed_id` 的 max+1 语义（不是"最小可用"）：
        # 空表给 `r-0001`（删中间行不复用号，否则溯源会静默指向另一条请求）。
        # 断言只认"号由那一处语义给出"，后面一律用拿到的这个号 —— 再写死一次就是漂移。
        req_id = r.data
        check("search_requests 自动分配 r-NNNN（max+1 语义）",
              r.ok and req_id == f"r-{S.format_id(1)}", f"id={r.data}")
        r = reg.call(
            "table.create",
            table="literature",
            row={
                "title": "Abelian groups and fields",
                "type": "J",
                "summary": "群与域的交换性",
                "path": "selftest/lit-probe.pdf",
                "processed": True,
            },
        )
        lit_id = r.data
        check("literature 分配最小号", r.ok and lit_id == S.format_id(0),
              f"id={r.data} err={r.error}")
        # ---- 概念行（`statements` 里 `kind="concept"`）「走正路」：B 交内容、秘书落盘。
        #
        # 自检的职责是真走一遍生产路径，所以这里不用 `table.create(table="statements")`
        # （那条路被 `store.direct_write_refusal` 受控拒绝，[4] 里单独判一次），而用
        # 「生产路径本身」。装配也要与直写路由同一支构造点（`for_role_wired`：先把缝
        # 拿来），否则自检会在一条"没接线"的形态上永远亮绿。
        #
        # 夹具显式写 `origin="own_result"` 就必须同时声明 `self_authored=True`
        # （`conceptrows.concept_origin_problem` 第 3 条：它不是默认值）；只写 origin
        # 会被 `concept_origin_refused` 拒掉，后面整条链跟着红。错在夹具一侧，判据不动。
        from ..secretary import for_role_wired

        sec = for_role_wired("B", root=st.root, store=st)
        concept_ids: list[str] = []
        for name in ("群", "域", "环"):
            got = sec.record_statement(
                {"kind": "concept", "label": name, "origin": "own_result",
                 "self_authored": True,
                 "statement_full": f"{name}的陈述"}, role="B")
            check(f"概念行 {name} 经秘书落盘", bool(got.get("created")),
                  f"stmt_id={got.get('stmt_id')} refused={got.get('refused')}")
            concept_ids.append(str(got.get("stmt_id") or ""))
        r = reg.call(
            "table.create",
            table="relations",
            row={
                "concept_ids": [concept_ids[0], concept_ids[1]],
                "description": "群与域都由交换性刻画",
                "lit_id": lit_id,
                "page_range": {"start": 12, "end": 13, "label": "pp.12-13"},
                "quote": "A field is an abelian group",
            },
        )
        check("relations 分配最小号且派生字段已补",
              r.ok and r.data == S.format_id(0), f"err={r.error}")
        if r.ok:
            row0 = r.meta["row"]
            check("concept_group_key 派生正确",
                  row0.get("concept_group_key") == f"{concept_ids[0]}|{concept_ids[1]}",
                  repr(row0.get("concept_group_key")))
            check("dedup_key 派生正确", bool(row0.get("dedup_key")), repr(row0.get("dedup_key")))
        r = reg.call("table.count", table="statements")
        check("statements.count = 3", r.ok and r.data == 3, f"count={r.data}")

        # ---- (2) create → get → update → get，确认未给字段被保留
        # 样品从 `statements` 换成 `analysis_reports`（2026-11-28，FIXADP D-①）：
        # 本节判的是「部分更新」这条机制，与样品挂在哪张表无关；而 `research_questions`
        # 的新行已由 `table_create` 的 `_research_questions_write_refusal` 受控拒
        # （那一档在 [4] 里单独判一次），不能再当"能建行"的样品。
        print("\n[3] create → get → update → get（未给字段必须保留）")
        r = reg.call(
            "table.create",
            table="analysis_reports",
            row={"kind": "hottest", "summary": "原始摘要", "request": "环为什么可交换？",
                 "payload": {"top": "000000"}, "_probe": "诊断字段"},
        )
        new_id = r.data
        check("建 analysis_reports 行", r.ok and bool(new_id),
              f"id={new_id} err={r.error}")
        g1 = reg.call("table.get", table="analysis_reports", id=new_id)
        check("get 取回", g1.ok and g1.data["summary"] == "原始摘要",
              f"summary={g1.data.get('summary') if g1.ok else None}")
        u = reg.call("table.update", table="analysis_reports", id=new_id,
                     patch={"summary": "改过的摘要"})
        check("update 改一格", u.ok, f"err={u.error}")
        g2 = reg.call("table.get", table="analysis_reports", id=new_id)
        row2 = g2.data or {}
        check("改名生效", row2.get("summary") == "改过的摘要", repr(row2.get("summary")))
        check("未给的 request 被保留", row2.get("request") == "环为什么可交换？",
              repr(row2.get("request")))
        check("未给的 kind 被保留", row2.get("kind") == "hottest",
              repr(row2.get("kind")))
        check("诊断字段 _probe 未被抹掉", row2.get("_probe") == "诊断字段",
              repr(row2.get("_probe")))
        check("created_at 已自动补", bool(row2.get("created_at")), repr(row2.get("created_at")))

        # ---- 负面：改主键 / 校验失败 / 未知字段 / 野路受控拒绝
        print("\n[4] 负面用例（写操作）")
        bad = reg.call("table.update", table="analysis_reports", id=new_id,
                       patch={"report_id": S.format_id(9)})
        check("改主键被拒", not bad.ok and "不允许修改主键" in (bad.error or ""), f"error={bad.error}")
        bad = reg.call("table.create", table="literature",
                       row={"title": "", "type": "J", "summary": "s",
                            "path": "selftest/bad.pdf"})
        check("空 title 校验失败返回 fail 而不是抛异常",
              not bad.ok and "校验失败" in (bad.error or ""), f"error={bad.error}")
        bad = reg.call("table.create", table="analysis_reports",
                       row={"kind": "hottest", "nmae": "拼错"})
        check("未知字段被拒", not bad.ok and "没有字段" in (bad.error or ""), f"error={bad.error}")
        # ---- `research_questions` 的新行只由 D 的 `propose_question` 写（2026-11-28，FIXADP D-①）。
        # 审计 §3.3 D13 实测：不带主键号 + 合法 `kind` ⇒ 旧版 `ok=True`、台账发号、`list_gaps`
        # 当场多两行。这一档的拒信必须点名 `propose_question`（不是一句"参数不对"）。
        bad = reg.call("table.create", table="research_questions",
                       row={"question": "手写一行", "kind": "gap", "status": "open",
                            "priority": "medium"})
        check("research_questions 的新行被受控拒（点名 propose_question）",
              not bad.ok
              and bad.meta.get("kind") == RESEARCH_QUESTIONS_ARE_PROPOSED_BY_ACTION
              and "propose_question" in (bad.error or ""),
              f"ok={bad.ok} kind={bad.meta.get('kind')} err={bad.error}")
        check("被拒之后 research_questions 仍为 0 行",
              reg.call("table.count", table="research_questions").data == 0,
              f"count={reg.call('table.count', table='research_questions').data}")
        # ---- 同一个洞的三个口（2026-11-28 追补）：`update` / `delete` 一并不接。
        # 正路（`research.set_status` / `write_note` / `submit_gap` / `propose_question`）
        # 都直接走 `store.tx`，不经通用写口 ⇒ 关掉这两格不误伤；
        # 这里只钉"通用写口被拒且点名正路"，正路的真跑在 `tests/test_propose_question.py`
        # 与 `tests/test_fixadp_a_chain_and_d_gate.py` 的 f 格。
        upd = reg.call("table.update", table="research_questions", id=S.format_id(0),
                       patch={"status": "dropped"})
        check("research_questions 的改行被受控拒（点名 set_status）",
              not upd.ok
              and upd.meta.get("kind") == RESEARCH_QUESTIONS_ARE_PROPOSED_BY_ACTION
              and "research.set_status" in (upd.error or ""),
              f"ok={upd.ok} kind={upd.meta.get('kind')} err={upd.error}")
        dele = reg.call("table.delete", table="research_questions", id=S.format_id(0))
        check("research_questions 的删行被受控拒（点名 dropped）",
              not dele.ok
              and dele.meta.get("kind") == RESEARCH_QUESTIONS_ARE_PROPOSED_BY_ACTION
              and "dropped" in (dele.error or ""),
              f"ok={dele.ok} kind={dele.meta.get('kind')} err={dele.error}")
        # ---- 直写兜底（2026-10-24 业主裁定）：`statements` / `dependencies` 的直写请求
        # 由系统转交正路执行 —— 通用写口不再自己写，也不再"拒 + 指路"。
        for tname in ("statements", "dependencies"):
            bad = reg.call("table.create", table=tname,
                           row={"origin": "own_result", "kind": "theorem",
                                "statement_full": "手写的", "quote_reason": "尚未逐字校验"})
            check(f"直写 {tname} 被转交正路（routed_to_backstop.*）",
                  not bad.ok and str(bad.meta.get("kind") or "").startswith(
                      "routed_to_backstop"),
                  f"ok={bad.ok} kind={bad.meta.get('kind')}")
            check(f"{tname} 的读数带着兜底方的原话（refused_by_backstop）",
                  bool(bad.meta.get("refused_by_backstop")), f"meta={bad.meta}")
        bad = reg.call("table.update", table="statements", id=concept_ids[0],
                       patch={"evidence_kind": "proof_review"})
        check("直改 statements 也被转交（升档由秘书按 V 那一签判）",
              not bad.ok and (str(bad.meta.get("kind") or "").startswith("routed_to_backstop")
                              or bad.meta.get("kind") == "not_found"),
              f"ok={bad.ok} kind={bad.meta.get('kind')}")
        check("野路被拒之后一行都没多", reg.call("table.count", table="statements").data == 3,
              "(statements 仍为 3 行)")
        # ---- D5（2026-10-28，`draft/156`）：集合字段写侧排序去重，不再拒收。
        # 这一条原先断言的是"未升序 → fail"—— 那是改前的行为，而真机上模型因此同一个坑
        # 连踩 3 次（把次序写错 → 读拒信 → 再猜）。现在的判据是"照收 + 读数点名归一化过"，
        # 正反两档都在这里：非法元素照旧拒（归一化不是放宽）。
        ok_set = reg.call(
            "table.create",
            table="relations",
            row={
                "concept_ids": [concept_ids[1], concept_ids[0]],
                "description": "乱序",
                "lit_id": lit_id,
                "page_range": {"start": 1, "end": 1, "label": "p.1"},
            },
        )
        check("concept_ids 未升序 → 排序去重后照收（不再拒收）",
              ok_set.ok and ok_set.meta.get("normalized") == ["concept_ids"],
              f"ok={ok_set.ok} normalized={ok_set.meta.get('normalized')} err={ok_set.error}")
        check("落盘的是升序去重形态",
              list((ok_set.meta.get("row") or {}).get("concept_ids") or [])
              == sorted(set(concept_ids[:2])),
              repr((ok_set.meta.get("row") or {}).get("concept_ids")))
        bad_set = reg.call(
            "table.create",
            table="relations",
            row={
                "concept_ids": ["abc", concept_ids[0]],
                "description": "坏号",
                "lit_id": lit_id,
                "page_range": {"start": 1, "end": 1, "label": "p.1"},
            },
        )
        check("非法的概念号仍被拒（归一化不放宽元素校验）",
              not bad_set.ok and "concept_ids[]" in (bad_set.error or ""),
              f"error={bad_set.error}")
        # 这一行只为核读数而造：删掉它，后面几节的行数假设与改前逐字一致。
        if ok_set.ok:
            reg.call("table.delete", table="relations", id=str(ok_set.data))
        bad = reg.call("table.list", table="nope")
        check("未知表名 → fail", not bad.ok, f"error={bad.error}")

        # ---- (3) 负面：删除被关系引用的一条概念行（概念行也在这一张表里）
        print("\n[5] 负面：删除被关系引用的 statement")
        d = reg.call("table.delete", table="statements", id=concept_ids[0])
        check("删除被引用的 statement 被拒 (ok=False)", not d.ok, f"ok={d.ok}")
        check("错误信息点名了引用它的关系",
              concept_ids[0] in (d.error or "") and "relations" in (d.error or ""), f"error={d.error}")
        check("meta.references 列出引用者",
              (d.meta.get("references") or [{}])[0].get("row_id") is not None,
              f"references={d.meta.get('references')}")
        check("被拒后行仍在",
              reg.call("table.get", table="statements", id=concept_ids[0]).meta.get("found") is True)

        # ---- 负面：删除被请求/关系引用的 literature
        r = reg.call(
            "table.create",
            table="literature",
            row={"title": "第二篇", "type": "M", "summary": "备胎",
                 "path": "selftest/lit-probe.pdf", "processed": False},
        )
        lit1 = r.data
        reg.call("table.update", table="search_requests", id=req_id,
                 patch={"result_lit_ids": [lit1], "done": True, "outcome": "ok"})
        d = reg.call("table.delete", table="literature", id=lit1)
        check("删除被 search_requests.result_lit_ids 引用的 literature 被拒", not d.ok, f"error={d.error}")

        # ---- 放行路径：先删关系，再删概念行/文献
        print("\n[6] 放行路径：relations 可直接删，随后概念行/文献可删")
        d = reg.call("table.delete", table="relations", id=S.format_id(0))
        check("删 relations 放行", d.ok and d.data is True, f"err={d.error}")
        d = reg.call("table.delete", table="statements", id=concept_ids[0])
        check("关系删掉后概念行可删", d.ok and d.data is True, f"err={d.error}")
        d = reg.call("table.delete", table="statements", id=concept_ids[0])
        check("重复删除返回 data=False（found=False）",
              d.ok and d.data is False and d.meta.get("found") is False, f"data={d.data}")

        # ---- search / filter / list
        print("\n[7] search / filter / list / get 未命中")
        s = reg.call("table.search", table="statements", query="环")
        check("search 命中 1 行", s.ok and s.meta.get("total") == 1,
              f"total={s.meta.get('total')} fields={s.data.get('fields') if s.ok else None}")
        s = reg.call("table.search", table="literature", query="ABELIAN")
        check("search 大小写不敏感", s.ok and s.meta.get("total") == 1, f"total={s.meta.get('total')}")
        s = reg.call("table.search", table="statements", query="x", fields=["nope"])
        check("search 未知字段 → fail", not s.ok, f"error={s.error}")
        li = reg.call("table.list", table="statements", limit=1, offset=0)
        check("list 分页 total=2 returned=1",
              li.ok and li.data["total"] == 2 and li.data["returned"] == 1,
              f"{li.data['total']}/{li.data['returned']}")
        cn = reg.call("table.count", table="search_requests", filter={"done": True})
        check("count + filter", cn.ok and cn.data == 1, f"count={cn.data}")
        g = reg.call("table.get", table="statements", id=S.format_id(9))
        check("get 未命中 → ok=True / found=False",
              g.ok and g.data is None and g.meta.get("found") is False)
        v = reg.call("table.update", table="analysis_reports", id=new_id, patch={})
        check("空 patch → fail", not v.ok, f"error={v.error}")

        # ---- 交叉验证：工具写出来的库必须能过 verify 的错误级检查。
        # 这是"外键保护有没有真的起作用"的独立证据 —— 只测自己的返回值，
        # 有可能测的是自己的假设；用 verify 复算才是外部标准。
        from ..verify import verify_all

        rep = verify_all(st)
        errs = [f"{i.table}.{i.row_id}:{i.code}" for i in rep.errors]
        check("工具写入的库通过 verify（0 error）", rep.ok, f"errors={errs}")
        print(f"    verify checked={rep.checked} warnings={len(rep.warnings)}")

        print(f"\n[结果] 失败 {len(failures)} 项" + (f"：{failures}" if failures else "，全部通过"))
        return 1 if failures else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(_selftest())
