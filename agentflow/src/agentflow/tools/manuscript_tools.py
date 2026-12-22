# -*- coding: utf-8 -*-
"""交接手稿的工具面（`draft/37` §134）：写 / 读 / 列。

用户口径（逐字）：「我觉得各智能体在互相传递信息时可以借助手稿的方式，即建一个收集
手稿的文件夹，每个智能体要交接工作前写一份手稿放在里面，且有标号（这个标号靠脚本拿
最新的，从 0000 开始顺次标），传信息时就传手稿编号。这样的话派活也有依据，溯源也很
清晰。」

实现本体只有一份：`agentflow.manuscripts`（编号分配 + 追加式账本 + 读回）；存储是
`work/handoffs.jsonl`（一行一份交接，`draft/39` §C1 起）。旧格式 `.md`（`0007-DtoF.md`
一类）与旧布局 `manuscripts/handoffs.jsonl` 都不再读（业主 2026-11-22 裁定「旧工作区
不必兼容」）—— 盘上还在时 `manuscripts.legacy_layout_note()` 逐字报「旧布局（不再支持）」。
这里只是把它包成工具，让「每个角色」（含只读的 C/H —— 交接手稿不是领域表，与
`notes/<角色>.md` 同族）都能用。三件工具：

| 工具 | 谁用 | 作用 |
|---|---|---|
| `manuscripts.write` | 所有角色（含 M） | 交接前写一份（编号由脚本给），返回 `id` —— 它不是工具：走循环形状 `handoff` |
| `manuscripts.read` | 全部可召唤角色 | 按编号读全文（留言里传的就是这个编号） |
| `manuscripts.list` | 全部可召唤角色 | 列最近的手稿（可按收件人过滤；`to=ALL` 只看老数据里的广播行 —— 老行仍可读，写入已退场） |
| `manuscripts.submission_reading` | 全部可召唤角色 | 读一份证明稿的提交状态（产出方 / 已签 / 已提交 / 时刻 / `via`） |

## 为什么主控 M 不在这张工具面上（口径，别改回去）
M 的工具面是"编排面 + 文件面白名单"（`draft/37` §38/§57，判据
`tests/test_conductor_tools.py::test_m_tool_surface_is_orchestration_only`），而
`manuscripts.read` / `manuscripts.list` 是领域读面：塞进 M 的面里，扩的就不是"能不能
碰盘"而是"M 拿什么读"这条边界 —— 那要先有裁定。M 不是看不见手稿：它手上有
`fs.list` / `fs.read` / `fs.search`（§38 的白名单），`manuscripts/` 就在工作区里。
"""
from __future__ import annotations

from .. import manuscripts as M
from .. import schema as S
from . import ToolError, ToolResult, fail, ok, tool

#: 读/列交接手稿：所有在册角色都能读自己的交接链（交接手稿不是领域表）。
#: 写不在这里 —— 见下面 `_TOOL_FUNCTIONS` 的理由：写走循环形状 `handoff`。
#: 主控 M 也不在这里 —— 理由见模块 docstring（M 的读面是 fs.* 白名单，扩它要裁定）。
_READ_ROLES: tuple[str, ...] = tuple(S.ROLES)


@tool(
    "manuscripts.read",
    "按编号读一份交接手稿的全文；没有这份就如实说没有，不是空文本",
    {"type": "object",
     "properties": {"id": {"type": "string", "description": "手稿编号（四位，如 0007）"}},
     "required": ["id"], "additionalProperties": False},
    side_effect="read",
    roles=_READ_ROLES,
    scenario="留言给了手稿编号时；它是交接手稿，正文在 manuscripts/<角色>/",
    example="读 0007；不存在时拒信会指去 manuscripts.list 看现有编号",
    example_code='manuscripts.read(id="0007")',
    # `returns` 与实跑分家过一次（`draft/124` §17）：实跑返回整份手稿行（含 `body` 等
    # 六格），声明只列了 `text`。`returns` 只是台账/冻结快照的契约（模型面看不到它），
    # 但两边必须同形。
    returns="{'id','path','sender','to','summary','text','sha256','bytes',"
            "'body','created_at','format','note','refs','sid','task_id'}",
)
def manuscripts_read(store, id: str) -> ToolResult:
    """工具体：按编号读全文。"""
    root = getattr(store, "root", None)
    if root is None:
        raise ToolError("manuscripts.read 需要一个带 root 的 store")
    got = M.read(root, id)
    if got is None:
        # 2026-10-16 亲测 A 的工具面时撞出的真 bug：原写成 `ToolError(msg, kind=...)`，
        # 而 `ToolError.__init__` 不收 `kind` ⇒ 可读拒绝变成 `TypeError`，第一次调它的
        # 智能体既看不懂也学不到下一步。类别要交给工具层的统一出口 `fail(...)`。
        return fail(
            f"没有编号 {id!r} 的手稿（`manuscripts.list` 看现有的编号）",
            kind="manuscript_not_found", id=id,
        )
    rec = dict(got["record"])
    data = {**rec, "text": got["text"], "path": got["path"]}
    return ok(data, **data)


@tool(
    "manuscripts.list",
    "列最近的交接手稿（可按收件人、作者过滤）；交接前先看，别重复别人的结论",
    {"type": "object",
     "properties": {"to": {"type": "string", "description": "只看发给谁（角色名；`ALL` 只匹配老数据里的广播行，写入已退场）"},
                    "sender": {"type": "string", "description": "只看谁写的"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 200}},
     "required": [], "additionalProperties": False},
    side_effect="read",
    roles=_READ_ROLES,
    scenario="接手别人做过的一摊之前，先看留下了什么",
    example="列发给自己的最近手稿；to=ALL 只匹配老广播行",
    example_code='manuscripts.list(to="A")',
    returns="{'count','items':[{id,sender,to,summary,path,created_at}]}",
)
def manuscripts_list(store, to: str = "", sender: str = "", limit: int = 50) -> ToolResult:
    """工具体：列手稿。

    TOOLFACE-SHARD4（业主 2026-11-22 三段格式）：`summary` 里原来那句
    「`to=ALL` 只看老数据里的广播行（写入已退场：`broadcast_retired`）」按「实现细节
    只留注释」搬到这里 —— 广播写入退场后的受控码是 `broadcast_retired`（本轮只是
    读老行，不写新行）；模型面只留「`ALL` 只匹配老广播行」这条用法。
    """
    root = getattr(store, "root", None)
    if root is None:
        raise ToolError("manuscripts.list 需要一个带 root 的 store")
    rows = M.list_all(root, to=to, sender=sender, limit=int(limit or 50))
    return ok({"count": len(rows), "items": rows}, count=len(rows), items=rows)


@tool(
    "manuscripts.submission_reading",
    "读一份证明稿的提交状态：产出方、已签、已提交、时刻与 via；未提交与没查成分开报",
    {"type": "object",
     "properties": {
         "manuscript": {"type": "string",
                        "description": "证明稿的工作区相对路径（`manuscripts/F/f-proof-*.md` / "
                                       "`manuscripts/B/b-proof-*` / `manuscripts/E/e-proof-*` / "
                                       "`manuscripts/E/e-num-*`；旧落点 `reports/*-proof-*.md` 是"
                                       "不再支持的旧布局，仍读得出）"},
         "manuscript_id": {"type": "string",
                           "description": "六位稿号；与路径二选一（给了路径就以路径为准）"},
     },
     "required": [], "additionalProperties": False},
    side_effect="read",
    roles=_READ_ROLES,
    scenario="想确认某份证明稿签没签、进没进论文时",
    example="按正文路径读；证明稿在 manuscripts/<角色>/ 下",
    example_code='manuscripts.submission_reading(manuscript="manuscripts/F/f-proof-000007.md")',
    returns="{'checked','manuscript','manuscript_id','producer_role','producer_code',"
            "'state','submitted_at','via','signed','signed_sha','sign_sha','sign_at',"
            "'token','task_id','task_role','problems','why'}",
)
def manuscripts_submission_reading(store, manuscript: str = "",
                                    manuscript_id: str = "") -> ToolResult:
    """工具体：统一读口 `manuscriptsubmission.submission_reading`（E / F / B 读自己那份稿）。"""
    root = getattr(store, "root", None)
    if root is None:
        raise ToolError("manuscripts.submission_reading 需要一个带 root 的 store")
    from .. import manuscriptsubmission as _MSUB

    got = _MSUB.submission_reading(store, root, manuscript=manuscript,
                                   manuscript_id=manuscript_id)
    return ok(got, **got)


@tool(
    "manuscripts.adopt_claim",
    "接手原主已不干的同族证明稿（B/E/F）：接手后归你读写/更新状态；"
    "E 接手 e-proof 后对应 experiments 行也归你责任面（可读/改/void）",
    {"type": "object",
     "properties": {
         "manuscript": {"type": "string",
                        "description": "工作区相对路径，只收 `manuscripts/<角色>/` 下规范名"},
         "why": {"type": "string",
                 "description": "一句话说明为什么由你接手（落进登记与审计）"},
         "evidence": {"type": "string",
                      "description": "可选：接手依据（例如父的派活文字 / 原主收工的时刻）"},
     },
     "required": ["manuscript", "why"], "additionalProperties": False},
    side_effect="write_local",
    roles=("B", "E", "F"),
    scenario="父把它派给你、或你要收的正是这一份；先看诊断读数里的归属与家族",
    example="原主已收工、父派我收录这一份；族不对或原主还活着会被拒，按拒信下一步做",
    example_code='manuscripts.adopt_claim(manuscript="manuscripts/B/b-proof-000043.md", '
                 'why="原主已收工，父派我收录这一份")',
    returns="{'checked','ok','state','rel','family','manuscript_id','sha256','holder',"
            "'adopted_from','chain','audit','audit_problem','refused','why'}",
)
def manuscripts_adopt_claim(store, manuscript: str, why: str = "",
                            evidence: str = "") -> ToolResult:
    """工具体：接手一份没有活主、且与调用者同族的证明稿。

    身份从调用上下文现读（`rowscope.caller` + `identity.resolve_identity`）：工具层
    拿不到 per-call 身份这件事在这里不是障碍 —— 读的是同一个挂点，与 `attack.step`
    那条工具路径同源。写口本体是 `manuscriptids.adopt_claim`，族界 / 活主 / 真实存在
    三条判据都在那边，本层只做身份归一与拒信转形。
    """
    root = getattr(store, "root", None)
    if root is None:
        raise ToolError("manuscripts.adopt_claim 需要一个带 root 的 store")
    from .. import identity as _IDENT
    from .. import manuscriptids as _MID
    from .. import rowscope as _RS

    who = _RS.caller(store)
    ident = _IDENT.resolve_identity(store, who.get("role") or "",
                                    task_id=who.get("task_id") or None,
                                    instance=who.get("instance") or None)
    got = _MID.adopt_claim(
        root, manuscript,
        owner=str(ident.get("actor") or who.get("role") or ""),
        task_id=str(ident.get("task_id") or who.get("task_id") or ""),
        role=str(who.get("role") or ident.get("role") or ""),
        why=str(why or ""), evidence=str(evidence or ""),
        instance_code=str(ident.get("instance_code") or who.get("code") or ""),
        instance=str(ident.get("instance") or who.get("instance") or ""),
        store=store, identity=ident)
    if got.get("ok"):
        return ok(got, **got)
    return fail(str(got.get("why") or "这一笔认领没有落成"),
                kind=str(got.get("refused") or "adopt_refused"),
                refused=str(got.get("refused") or ""),
                rel=str(got.get("rel") or manuscript))


#: 装配清单（与 `attack_tools` 同一形态）：`(工具体函数, 需要从装配期注入的名字)`。
#:
#: 「只有读/列两件」：写手稿走循环形状 `handoff`（它知道"我是谁"，文件名要用它），
#: 而工具层拿不到 per-call 的身份（注入的 deps 是装配期的）—— 在这里再放一个 write
#: 只会得到"不知道谁写的交接手稿"，那正是溯源要防的形态。
_TOOL_FUNCTIONS: tuple[tuple[Any, tuple[str, ...]], ...] = (
    (manuscripts_read, ("store",)),
    (manuscripts_list, ("store",)),
    (manuscripts_submission_reading, ("store",)),
    (manuscripts_adopt_claim, ("store",)),
)

# ---- 板的两件（`manuscripts.items` / `manuscripts.ack`）暂不注册（2026-10-08 晚，S1b）
#
# 为什么不先挂上去：它们要判两件本层拿不到的事实 —— ① "谁在 ack"（必须知道调用方实例
# 的 `task_id`，那在循环上下文里，落点是 `conductor.current_task_id()`）；② "这一项是不是
# 发给我的"（按 `to` 目标实例或角色判）。本仓纪律是"不许挂空：要么真跑，要么不注册"
# （`draft/44 L-06` 那一族）⇒ 等这两处接线确认之后再补齐（连同
# `tests/test_tools_returns_declaration.py` 的 `observations` 夹具与 `EXECUTED_KEY_SOURCE`）。
# M 的那一半（`conductor.board`）已经真跑，见 `conductor_tools.py`。


def register(registry: Any, *, store: Any = None, **_: Any) -> None:
    """把交接手稿的工具装进注册表。

    `store` 为 None 时「照样注册」（调用时给 `not_wired`，`FC-08`）：
    "没接线"与"没有手稿"是两件事，不许折叠。
    """
    from functools import partial

    from dataclasses import replace

    for fn, deps in _TOOL_FUNCTIONS:
        bound = [store if name == "store" else None for name in deps]
        registry.register(replace(fn.__tool_spec__, handler=partial(fn, *bound)))
