# -*- coding: utf-8 -*-
"""路由表：把 `do_GET` / `do_POST` 里的 `if path == …` 链换成一张可读的表。

## 为什么要有这张表

三条理由，一条比一条硬：

1. 一屏能看全"这个服务有哪些端点"，而 if 链只能靠通读；
2. 前端 `ui/src/api.ts` 的端点集合要与后端逐字对齐 —— 有一张表才能机械地比
   （`tests/test_webui_contracts.py` 的 A 条就是拿 `ROUTES` 当后端那一侧）；
3. 表的每一行都必须说清"谁实现它"：第三个元素是 :class:`agentflow.webui.server.WebHandler`
   上的方法名。写错名字在第一次请求时就炸（表驱动没有"漏网"的中间态）。

## 表怎么读

每条是 `(method, path 模式, 处理器方法名)`：

- 模式里的 `{name}` 匹配一段路径（`/run/{sid}` 不匹配 `/run/a/b`）；
- 末尾写成 `{name...}` 的那个匹配剩下整段（可以含 `/`）—— 静态资源要用它，
  因为 `assets/app.<hash>.css` 是两段；
- 未知路径不由这里处理：`GET` 走 :func:`agentflow.webui.server.WebHandler.handle_unknown`
  （裁定 Q1：`/api/*` 未知 ⇒ JSON 404；其余未知 ⇒ 有 `index.html` 就吐它，
  否则回一张诚实的 404 页 `server._error_page`），`POST` 未知 ⇒ 404。

## 这张表由三段拼起来（`draft/78 §3` 的接缝）

:data:`ROUTES` 是 `_OWN`（A 线自有）＋ `readers.ROUTES`（B 线的只读面）＋
`writes.ROUTES`（C 线的写面）。三条零交线各自往自己的子表里加端点，本文件不必被
别人碰 —— 反过来，本文件里也不许再出现"别人的端点"。

## 这张表现在有什么

A 线自有：页面与静态（`/`、`/index.html`、`/run/{sid}`、`/static/{file...}`）与四条
读数（`/api/run-index`、`/api/run-digest`、`/api/errors`、`/api/errors/categories`）。
其余全部来自两条子表：`readers.ROUTES`（只读面）与 `writes.ROUTES`（写面）。
「前端声明了而后端没有」正是 A 条要抓的漂移（反过来也一样：这一张表里有的，
`api.ts` 就必须有）。

## 响应形态：流（stream）不是一击即返的 JSON

这张表里的端点有两种响应生命周期，不是一种：

- 一击即返（JSON / HTML / 静态）：请求 → 读完 → 连接结束。可以用
  「`urlopen(...).read()` 在秒级返回」这种断言测它；
- 流（`GET /api/stream`，SSE `text/event-stream`）：连上就一直推，处理器
  不返回，直到客户端断开或这一代服务结束。拿普通 GET 的"读完即返"断言去测它
  必超时 —— 那不是端点坏了，是断言用错了。

判据（写在这里，也写在 `tests/test_webui_batch2_stream_and_projection.py`）：
拿普通 GET 的断言去测 stream 必超时 ⇒ 清单里它必须被标成 stream。
所以本模块给每一种响应形态一个词（:data:`ROUTE_KIND_JSON` 等），并在
:data:`ROUTE_KINDS` 里显式登记 stream。`--list-routes`、文档与判据都读这一格，
不许各自再维护一份"哪些是流"的名单。
"""

from __future__ import annotations

import re
from typing import Any, Sequence

from .readers import ROUTES as READER_ROUTES
from .writes import ROUTES as WRITE_ROUTES

__all__ = ["ROUTE_KINDS", "ROUTE_KIND_HTML", "ROUTE_KIND_JSON", "ROUTE_KIND_STATIC",
           "ROUTE_KIND_STREAM", "ROUTES", "compose", "endpoint_inventory", "handler_for",
           "match", "route_kind", "stream_paths"]


def compose(own: Sequence[tuple[str, str, str]],
            reader: Sequence[tuple[str, str, str]],
            write: Sequence[tuple[str, str, str]]) -> tuple[tuple[str, str, str], ...]:
    """把三段子表拼成总表（与导入期用的同一条公式）。

    为什么把它写成一个函数：判据要证明"子表真的被拼进去了"，而不是只在导入的那一刻
    拼过一次、之后谁把子表换掉都没人知道。有了它，判据可以喂一份"多了一条端点的
    子表"给同一条公式，看 A 条是否当场红。
    """
    return tuple(own) + tuple(reader) + tuple(write)


#: 子表模块放 handler 的约定名字：`HANDLERS: dict[str, Callable]`，键 = 路由表第三元素。
#: 为什么要有这条接缝：`routes.py` 的第三元素是"`WebHandler` 上的方法名"，而 B/C 两条线
#: 不许改 A 线的 `server.py` —— 没有这条约定，它们就只能往 `WebHandler` 上猴补丁
#: （`setattr(WebHandler, ...)`），那会让"谁实现了哪个端点"从源码里看不出来。
#: 有了它：B/C 在自己的模块里写 `HANDLERS = {"handle_evidence": _handle_evidence}`，
#: 签名 `(handler, params, query)`，`handler` 就是那个 `WebHandler` 实例。
_SUBTABLE_MODULES = ("readers", "sse", "writes")

#: 首次查找解析出来的三个子表模块对象。缓存的是模块本身，不是它们的 `HANDLERS`
#: （那张表仍每次现读，于是运行期新增一条登记照样取得到）。
_MODULES: tuple[Any, ...] | None = None


def handler_for(name: str):
    """按名字找子表模块里的 handler（A 线自己的方法由 `server.py` 先用 `getattr` 找）。

    刻意在这里才 import 那三个模块：它们导入期就要 `from .routes import ...`，
    模块级互相导入会成环；调用期导入既安全又便宜（模块已缓存）—— 所以首次查找之后
    就把这三个模块对象留在 :data:`_MODULES` 里，省掉每个请求都重走一遍导入机制。
    """
    global _MODULES
    mods = _MODULES
    if mods is None:
        from . import readers, sse, writes  # noqa: PLC0415 - 见上：避免导入期成环

        mods = _MODULES = (readers, sse, writes)

    for mod in mods:
        table = getattr(mod, "HANDLERS", None) or {}
        fn = table.get(name)
        if fn is not None:
            return fn
    return None


# ============================================================== 响应形态（stream 的分类）
#: 一击即返的 JSON（读面与写面）。绝大多数 `/api/*` 是这一档。
ROUTE_KIND_JSON = "json"
#: SPA 外壳 / 错误页（`GET /`、`/index.html`、`/run/{sid}`）。
ROUTE_KIND_HTML = "html"
#: 前端构建产物（`/static/{file...}`）。
ROUTE_KIND_STATIC = "static"
#: SSE 推送流：连上就一直推，处理器不返回。不许用"读完即返"的断言测它。
ROUTE_KIND_STREAM = "stream"

#: 显式登记的"响应形态"。只登记非 JSON 的那几条，其余缺省按 :func:`route_kind`
#: 的规则判（JSON / HTML / 静态三类各有自己的前缀，不靠逐条抄名单）。
#:
#: 为什么要有这一格（而不是在注释里写一句"stream 是流"）：端点清单、`--list-routes`
#: 与判据都要回答"这一条能不能用普通 GET 测"，三处各写一份名单就一定会漂。这里是
#: 唯一的结构化分类；判据 `tests/test_webui_batch2_stream_and_projection.py` 逐条钉。
ROUTE_KINDS: dict[str, str] = {
    "/api/stream": ROUTE_KIND_STREAM,
}

#: 静态资源前缀（与 `server.STATIC_PREFIX` 逐字一致；本模块不 import server ——
#: 那会成环，而 `routes` 是 `server` 的依赖方向）。
_STATIC_PREFIX = "/static/"
#: 页面外壳那三条（与 `_OWN` 里的模式逐字一致）。静态那条按前缀判，不在这里。
_HTML_PATHS: frozenset[str] = frozenset({"/", "/index.html", "/run/{sid}"})


def route_kind(pattern: str) -> str:
    """一条路径模式的响应形态：`json` / `html` / `static` / `stream`。

    判定顺序：显式登记（:data:`ROUTE_KINDS`）优先，然后静态前缀、页面外壳，其余
    一律 JSON。它只回答"这条端点的连接怎么结束"，不回答"哪个处理器实现它"。
    """
    got = ROUTE_KINDS.get(pattern)
    if got:
        return got
    if pattern.startswith(_STATIC_PREFIX):
        return ROUTE_KIND_STATIC
    if pattern in _HTML_PATHS:
        return ROUTE_KIND_HTML
    return ROUTE_KIND_JSON


def stream_paths(table: Sequence[tuple[str, str, str]] | None = None) -> tuple[str, ...]:
    """表里所有被标成 stream 的路径模式（缺省 = 真表）。

    为了"标了却不在表里"也能被抓到，返回的是表里存在的 stream 模式；另一条
    反向检查（`ROUTE_KINDS` 里的每一条都在表里）由判据做 —— 只查一边会漏掉
    "登记了一条永远不生效的流"。
    """
    return tuple(p for p in patterns(table=table) if route_kind(p) == ROUTE_KIND_STREAM)


def endpoint_inventory(
    table: Sequence[tuple[str, str, str]] | None = None,
) -> tuple[dict[str, str], ...]:
    """端点清单：每条一行 `{method, path, handler, kind}`（`--list-routes` 的机器可读面）。

    它把"哪条是流"与"哪条是普通 GET"放在同一张表里，且 `kind` 直接读
    :func:`route_kind` —— 于是清单与分类不会各说各的。
    """
    rows = ROUTES if table is None else tuple(table)
    return tuple({"method": m, "path": p, "handler": h, "kind": route_kind(p)}
                 for m, p, h in rows)


#: A 线（自有：页面 + 静态资源）那一段子表。
#:
#: 注意 `("GET", "/api/state", ...)` 不在这里：那条路由归 `readers.ROUTES`（B 线），
#: 于是"哪条线上的模块声明这条路由"与"谁实现它"落在同一个文件里（`readers.py`），
#: 而公开面不变：`readers.handle_state` 回的就是 `state.snapshot(root)` 本身。
_OWN: tuple[tuple[str, str, str], ...] = (
    # --- 页面：两条入口都吐同一支 SPA 外壳（裁定 P1；会话不在盘上由 /api/run/{sid}
    #     的三态说）
    ("GET", "/", "handle_root"),
    ("GET", "/index.html", "handle_root"),
    ("GET", "/run/{sid}", "handle_run"),
    # --- 读数 JSON
    # 存活探针：常量应答（本进程的 root / pid），零盘上读取。它是绑完自证的存活
    # 判据 —— 原先自证打 `/api/state`，而大工作区构造一次快照真机超过 5 秒 ⇒ 把
    # "慢"判成"打不通"、服务自己退出 1（2026-12-12 复现两次）。"端口能不能应答"
    # 与"最重的读数能不能在 5 秒内算完"是两件事，这一条只问前者。
    ("GET", "/api/ping", "handle_ping"),
    # 趟次索引的读数（裁定 O2 的页面消费端）：Run 页要同时拿到"索引本身"与
    # "索引与事件现算结果的对账结论"，两样必须来自同一次读（`sessions.run_index_report`
    # 的理由逐字写在它的 docstring 里）。它是一条自有端点，不是 B 线只读面里的一个：
    # 只读面读的是"盘上的事实"，这一条读的是"一条派生数据是否还与源一致"。
    ("GET", "/api/run-index", "handle_run_index"),
    # 趟次档案（业主裁定「甲」）：索引只在"收工成功"时建；未走完的趟
    # 另给一份从事件流现算的档案 —— 不读也不落 `index/run-index.json`。
    # 它与上一条是两条独立读数（Run 页两格并排），谁都不许拿对方的数据顶替自己。
    ("GET", "/api/run-digest", "handle_run_digest"),
    # 错误动作计数那一栏：两条都只读。第一条回 `readouts.errors_readout(root)` 逐字
    # （五个键，口径全在 `errorstats`），第二条回类目含义那几句（真身是
    # `errorstats.ERROR_CATEGORIES`，网页那一层不许自己再写一份释义）。两条的处理都在
    # `WebHandler` 上，与 `handle_run_index` 同一档：只读盘、不花钱、不需要写权限。
    ("GET", "/api/errors", "handle_errors"),
    ("GET", "/api/errors/categories", "handle_errors_categories"),
    # --- 静态资源（前端构建产物：裁定 B1 的落点）
    ("GET", "/static/{file...}", "handle_static"),
)

#: 总表 = 自有 + 只读面（B 线的 `readers.ROUTES`）+ 写面（C 线的 `writes.ROUTES`）。
#: 这条接缝是 `draft/78 §3` 的三条之一：三条零交线各自往自己的子表里加端点，
#: 于是"加一条路由"永远不会变成"两条线改同一个文件"。
#: 拼接发生在导入期，所以子表必须在导入期就存在（空元组也算存在）。
ROUTES: tuple[tuple[str, str, str], ...] = compose(_OWN, READER_ROUTES, WRITE_ROUTES)

#: `{name}` 与末尾的 `{name...}`（后者吃掉剩余路径，可含 `/`）。
_SEGMENT = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_REST = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\.\.\.\}")


def _compile(pattern: str) -> re.Pattern[str]:
    """把一个模式编译成正则（模式里除占位符外的字符一律按字面量匹配）。"""
    rest = _REST.search(pattern)
    if rest is not None:
        head = re.escape(pattern[:rest.start()])
        return re.compile(head + f"(?P<{rest.group(1)}>.+)$")
    parts: list[str] = []
    pos = 0
    for m in _SEGMENT.finditer(pattern):
        parts.append(re.escape(pattern[pos:m.start()]))
        parts.append(f"(?P<{m.group(1)}>[^/]+)")
        pos = m.end()
    parts.append(re.escape(pattern[pos:]))
    return re.compile("".join(parts) + "$")


#: 编译一次、反复用（表是常量，编译结果也是）。
_COMPILED: tuple[tuple[str, str, re.Pattern[str], str], ...] = tuple(
    (method, pattern, _compile(pattern), handler)
    for method, pattern, handler in ROUTES
)


def match(method: str, path: str, *,
          table: Sequence[tuple[str, str, str]] | None = None) -> tuple[str, dict[str, str]] | None:
    """按 `(method, path)` 查表：命中返回 `(处理器方法名, 占位符取值)`，否则 `None`。

    `table=None` = 真表（用导入期编译好的 `_COMPILED`，快路径）；
    给了表就现场编译（判据与 `serve(routes_table=...)` 的可注入点要用它 ——
    这样"多一条端点的总表"能在不污染模块全局的前提下走一遍真实请求）。
    """
    rows = _COMPILED if table is None else tuple(
        (m, p, _compile(p), h) for m, p, h in table)
    for m, _pattern, rx, handler in rows:
        if m != method:
            continue
        hit = rx.match(path)
        if hit is not None:
            return handler, {k: v for k, v in hit.groupdict().items() if v is not None}
    return None


def patterns(method: str | None = None,
             table: Sequence[tuple[str, str, str]] | None = None) -> tuple[str, ...]:
    """表里的路径模式（给判据用；`method=None` 表示全部，`table=None` 表示真表）。"""
    rows = ROUTES if table is None else tuple(table)
    return tuple(p for m, p, _h in rows if method is None or m == method)


def api_paths(table: Sequence[tuple[str, str, str]] | None = None) -> tuple[str, ...]:
    """契约判据 A 比对的那一栏：`/api/*` 与 `/answer` 的路径模式。

    为什么把 `/`、`/run/{sid}`、`/static/{file...}` 排除在外：C1 那张端点表里
    只有 JSON 端点与写端点（`/api/*` 与 `/answer`），页面与静态前缀不是"端点"，
    它们是路由契约（C4）与静态路由那两条判据的地盘。这里是显式登记的口径，
    不是"找不到就算了"。

    `table` 可换（缺省 = 真表）：接缝那条负控要拿"多了一条子表的总表"喂给同一条
    比对逻辑，看它是否当场红。
    """
    return tuple(p for p in patterns(table=table)
                 if p.startswith("/api/") or p == "/answer")


def methods() -> tuple[str, ...]:
    """表里出现过的方法（排序去重）。"""
    return tuple(sorted({m for m, _p, _h in ROUTES}))


def handler_names() -> Sequence[str]:
    """表里登记的处理方法名（判据拿它断言"表里写的名字真的存在"）。"""
    return tuple(h for _m, _p, h in ROUTES)
