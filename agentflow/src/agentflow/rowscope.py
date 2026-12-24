# -*- coding: utf-8 -*-
"""行级归属（K11）：一张表的每一行归谁，读 / 造 / 改 / 删都问同一处。

## 为什么需要这个模块

改前「行级归属」只有一张表有：`tasks`（`tools/table_tools.py` 的 `_visible_tasks` 与
`_tasks_write_refusal`）。其余表走的是表级判据：要么整张表谁都能读、能改、能删、能造
（`experiments` —— `direct_write_refusal("experiments")` 返回空串，实测评测里 E-2 用
`table.update("experiments", id="000000", patch={"result": …})` 当场改掉了 E-1 那一行），
要么整张表一律不许通用写口碰（`documents` —— DOCGATE2 的成文门），而删除又整张放开。

两件事都不对：

- 表级「一律拒」把「正路」和「别人那一行」混成一件事：`documents` 上我自己的稿也删不掉；
- 表级「一律放行」把「我的行」和「别人的行」混成一件事：任何角色都能改别人的实验证据。

所以这一层的判据是行级的：同一张表里，我那一行（以及我这一趟的产物）归我，
别人的行归别人。表级那道「这张表要不要走正路」的判据（`store.direct_write_refusal`）
原样保留、且先于本模块生效 —— 它不是「归属」问题，是「这张表有没有单点写口」。

## 判据（唯一一处）

- 归属两格：`owner_task`（写这一行那一趟的台账号）+ `owner_instance`（那一趟的实例
  标签）。两格都空 = 加这两列之前的老行。
- 写（改 / 删）：行的归属必须与调用者同一支笔 —— 实例相同，或台账号相同；
  老行按 `created_by` 的角色级归属判（`agent-E` ⇒ 任何 E 实例都不算它的主人，
  但 E 这个角色能处置它；带实例后缀的 `agent-E-E1` ⇒ 只认 E1）。
  归属读不出来（两格空、`created_by` 也读不出）⇒ 受控拒（fail-closed）：
  「不知道是谁的」不许读成「谁都能改」。
- 造行：调用者必须是这张表的产出角色之一，且带得出身份（台账号或实例标签）；
  两格由调用者身份现盖，载荷里自带的两格若与调用者不一致 ⇒ 受控拒（伪造）。
- 读：同一角色的另一个实例看不到这一行（「我做过哪些实验」按实例回答）；
  别的角色照旧整表读得到 —— 证据要能从 E 流到 V / B / G，这不是「泄露」，
  是这条流水线的设计；而这些角色对这张表没有写权（上面那条判据挡着）。
- 老行（两格空）在读侧：`created_by` 是角色级 ⇒ 该角色的任何实例都读得到
  （历史数据不能因为加列而消失）；带实例后缀 ⇒ 只认那个实例。

## 这个模块不做什么

- 不管「这张表的正路是哪一条」（`store.direct_write_refusal` / `_direct_write_disposal`）；
- 不管主题语义（谁能造一条实验行、稿过不过成文门）—— 那些各有各的判据；
- 不写盘：只给读数与拒信，写由调用方做。
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from . import identity as _IDENT
from . import schema as _S

#: 两张归属两格的字段名（唯一定义处）。
OWNER_TASK = "owner_task"
OWNER_INSTANCE = "owner_instance"
#: 实例级绝对编码（身份）：归属判定的唯一键（2026-12-10 业主口径）。
OWNER_CODE = "owner_instance_code"

#: 有行级归属的表 → 「哪几个角色会产出这张表的行」。
#:
#: 为什么只登记这两张（而不是全表）：这两张表改前各有一次实测越界
#: （`experiments` 被另一实例改行、`documents` 的删除整张放开），而且它们的行
#: 本来就是「某一支笔的产物」。其余表要么是公共知识台账（`statements` /
#: `literature` / `relations`，归属由各自的登记正路负责），要么是过程记录
#: （`tasks` 已有自己的一套可见面），不在这一层重复判。
OWNED_TABLES: dict[str, frozenset[str]] = {
    "experiments": frozenset({"E", "L"}),
    "documents": frozenset({"G"}),
}

#: 写侧受控理由码（进 `ToolResult.meta.kind`）。
ROW_NOT_YOURS = "row_not_yours"
ROW_OWNER_UNKNOWN = "row_owner_unknown"
ROW_OWNER_FORGED = "row_owner_forged"
ROW_OWNER_NOT_PRODUCER = "row_owner_not_producer"

#: 读侧受控理由码（按主键点名取一行、而那一行不是我的时候）。
ROW_NOT_VISIBLE = "row_not_visible"


# ---------------------------------------------------------------- 并发豁免的条件
#
#: 哪些 `(角色, 动作)` 的写入面确实有行级互斥（K14 / SH-05：并发豁免的唯一条件）。
#:
#: 登记一条 = 「这个动作写同一行 / 同一份稿时，数据面对第二个写者会受控拒」。
#: 调度面的实例豁免（`policy._same_role_other_instance`）只对这一张表里的动作生效：
#: 表外的动作即使两边都带实例、写集又相交，也必须分波 —— 因为"同角色不同实例"这个
#: 事实本身不证明两张表不会被同时改（SH-05 的原话：「豁免要以行级互斥确实存在为条件」）。
#:
#: 每条登记的证据（都是本模块或它点名的写口）：
#:
#: - `E.run_experiment` / `E.run_script_experiment` / `L.record`：`experiments` 的
#:   两格归属由调用者身份现盖，改 / 删别人的行受控拒（`write_refusal`）；
#: - `G.build_document` / `G.revise` / `G.refresh_markdown`：`documents` 同一套两格
#:   归属，改别人的稿受控拒（BATCH5 的 K11）；
#: - `B.register_statement` / `B.ingest_manuscript` / `B.land_manuscript`：稿的占用
#:   按路径登记（`manuscriptids.claim_for_write`；B 的收编占用是 K17 补的那一格），
#:   同一命题的正文判重在秘书的事务锁内重判（BR-02）。
#:
#: 不在表里的动作一律按冲突处理（保守方向：多花时间，不改坏数据）。所以新增动作
#: 想拿实例并发，得先让它真的过一遍行级判据，再把 `(角色, 动作)` 登记到这里 ——
#: 两条纪律的顺序不许反过来。
ROW_MUTEX_ACTIONS: frozenset[tuple[str, str]] = frozenset({
    ("E", "run_experiment"), ("E", "run_script_experiment"), ("L", "record"),
    ("G", "build_document"), ("G", "revise"), ("G", "refresh_markdown"),
    ("B", "register_statement"), ("B", "ingest_manuscript"), ("B", "land_manuscript"),
})


def row_isolated(role: Any, action: Any) -> bool:
    """这个 `(角色, 动作)` 的写入面有没有行级互斥（`ROW_MUTEX_ACTIONS` 的唯一读口）。"""
    return (str(role or ""), str(action or "")) in ROW_MUTEX_ACTIONS


# ---------------------------------------------------------------- 表的行面（跨角色）
#
#: 哪些表的哪些写入方之间「各写各的行」是可判定的（跨角色同波的唯一条件）。
#:
#: 这一张与 `ROW_MUTEX_ACTIONS` 是同一根轴的两层：那一张回答「同一个角色的两个实例
#: 会不会改同一行」，这一张回答「两个不同角色在同一张表上会不会撞同一行」。
#: 登记一条 = 「这两个写入方在这张表上任何时候写的都不是同一行」—— 不是「冲突不要紧」。
#:
#: 判据落点：`policy.estimate_write_conflict` 只在共享写集的每一张表都登记了双方时才
#: 放行同波；任何一张共享表没登记，照旧按表级冲突分波（保守方向一个字没松）。
#:
#: 每条登记的证据（主键分配点 + 各方的写口）：
#:
#: - `search_requests` 的 `A` + `D`：
#:   主键 `request_id` 在写事务内分配（`interactions.next_prefixed_id` 读的是事务快照，
#:   而 `store.tx` 先拿这张表的锁），两个写入方不可能拿到同一个号、也不可能读到对方的
#:   半成品。A 建的是「自己开的那一行」并回写它认领到的行（`search.literature` /
#:   `search.register` 建行或回填，`AgentA._claim` 在表事务里置租约后回写终局）；
#:   D 只建新行（`tools/research_tools.py` 的 `research.submit_gap` 与
#:   `agent_d/adjudicate.py` 的矛盾轮次），从不回写已有请求行 —— 所以「A 回头改 D 建过的
#:   那一行」成立，但那是 D 已经提交、此后不再碰的行，同一行上永远只有一个写入方在写。
#:   （D 侧唯一回写已有请求行的代码在 `agent_d/core.py` 的 selftest 模拟里，actor="sim"，
#:   不是动作面。）表级的两条跨行不变量也都落在同一个事务快照上：
#:   `interactions.admit_search_request` 的 I7 在途配额与号段分配。
#:
#: - `documents` 的 `D` + `G`（2026-11-23 D-POLICY-ROW；业主口径「D 只写自己那一行」）：
#:   D 的唯一写口是 `doc_tools.record_research_report`（`agent_d/write_report.py` 调它），
#:   只落 `kind=research` 那一行（`doc_id` 在事务内分配；同一路径重写只推进 `revision`，
#:   写的还是那一行）；G 的两条写路都不碰这一档 —— `doc.build_document` 对
#:   `kind=research` 当场拒（不造 D 的稿），`revise` / `refresh_markdown` 在写之前就对
#:   research 行受控拒（`agent_g/revise_gates.ensure_not_research_row`），`revise` 另有
#:   行级归属（别人的稿 `row_not_yours`）。所以两边在这张表上写的行集合不相交。
#:   这一格刻意只有 D 与 G：H 也写 `documents`（审校状态那几格），但它写的不是「自己
#:   那一行」（审任何一份稿都会改那一行）⇒ H 不登记，D×H / G×H 照旧表级冲突
#:   （保守方向一个字没松）。
#:
#: 不登记的写面一律按表级冲突算：`literature` / `research_questions` / `experiments`
#: 这些表还没有「只写自己那几行」的可判定结构（B 的按路径占用与 K14 的行级归属
#: 分别由 `ROW_MUTEX_ACTIONS`、`OWNED_TABLES` 管，不在这张表里）。
#:
#: 已登记的残留风险（本批不动，报告里有读数）：通用写口 `table.update` 对
#: `search_requests` 没有行级归属（`store.direct_write_refusal` 返空串），于是模型
#: 理论上可以拿它去改对方建的那一行 —— 那一条不在本判据的可见面里，要堵它得给这张表
#: 补 `owner_task` / `owner_instance`（schema 改动，FC-27）。本判据管的是动作面的写口
#: （A 的 `search.*` 与 `_claim`，D 的 `research.submit_gap` 与 `adjudicate`）。
ROW_DISJOINT_WRITERS: dict[str, frozenset[str]] = {
    "search_requests": frozenset({"A", "D"}),
    "documents": frozenset({"D", "G"}),
}


def row_disjoint(table: Any, role: Any) -> bool:
    """这个写入方在这张表上是不是「只写自己那几行」（`ROW_DISJOINT_WRITERS` 的唯一读口）。"""
    return str(role or "") in ROW_DISJOINT_WRITERS.get(str(table or ""), frozenset())


# ---------------------------------------------------------------- 调用者身份


def caller(store: Any = None) -> dict[str, str]:
    """这一次工具调用是「谁」：`{role, task_id, instance, code}`（读不到就是空串，不编）。

    `code` 是实例级绝对编码（身份，名册项出生号）；`task_id` 是动作记录格。
    给了 `store` 才现读；没有 store ⇒ `code=""`（判不了，不拿动作号顶替）。
    没有挂点（脚本 / 单测直调）⇒ 四格全空；判据据此 fail-closed。
    """
    role = task = ""
    try:
        from . import conductor as _C

        role = str(_C.current_caller_role() or "")
        task = str(_C.current_task_id() or "")
    except Exception:  # noqa: BLE001 —— 读不到就是读不到（空串），不编一个身份出来
        role, task = "", ""
    instance = str(_IDENT.current_instance() or "")
    code = ""
    if store is not None and task:
        try:
            code = str(_IDENT.absolute_identity(
                store, role, task_id=task, instance=instance or None).get("code") or "")
        except Exception:  # noqa: BLE001 —— 读不成 = 判不了
            code = ""
    return {"role": role, "task_id": task, "instance": instance, "code": code}


def write_identity(store: Any, role: Any, *, actor: Any = "", task_id: Any = None,
                   instance: Any = None) -> dict[str, Any]:
    """落行时的身份读数：身份格 / 记录格 / 展示格三格一次读齐（写侧唯一实现）。

    返回值与 `identity.absolute_identity` 同一份读数，另把三格折成写侧直接能用的名字：

    - `code` / `instance_code`：身份格。只取实例级绝对编码（名册项出生号，
      `identity.INSTANCE_CODE_SOURCE`），同一实例跨 summon / 唤醒不变；
    - `task_id`：记录格（这一行是哪一趟写的）；它只进 `owner_task`；
    - `instance`：展示格（名册名 / 召唤标签）；它只进 `owner_instance`；
    - `checked` / `why`：三态。`checked=False` 是没查成；`checked=True, code=""`
      是查过了、这一笔没有实例编码 —— 两档都要留下，不折成一个空串了事。

    为什么身份格不许退回台账号（2026-12-12，真机 `projects/my-research-3` §6）：
    台账号是「哪一趟」，不是「哪一支笔」。拿它当身份，同一实例的第二趟就与第一趟
    成了两个人 —— 自己的实验行撤不掉（受控拒 `row_not_yours`），复用 / 比对也都
    读不到自己那一行。名册项出生号在第一次 summon 时恰好等于本趟台账号，
    所以两种写法在首趟的行上长得一样；能分开它们的只有同一实例的第二趟
    （判据见 `tests/test_experiment_owner_code_is_the_birth_code.py`）。
    拿不到码就留空 + 一句 `why`：那一行的归属是 unknown（撤销会受控拒），
    这比把台账号写进身份格诚实。

    唯一读法是 `owner_cells`（三格映射也只许这一处）。
    """
    got = dict(_IDENT.absolute_identity(store, role, task_id=task_id,
                                        instance=instance, actor=str(actor or "")))
    display = dict(got.get("display") or {})
    code = str(got.get("code") or "").strip()
    return {
        "role": str(role or ""),
        "task_id": str(got.get("task_id") or "").strip(),
        "instance": str(display.get("instance") or "").strip(),
        "code": code,
        "instance_code": code,
        "checked": bool(got.get("checked")),
        "conflict": str(display.get("conflict") or ""),
        "why": str(got.get("why") or ""),
    }


def owner_cells(reading: Mapping[str, Any]) -> dict[str, str]:
    """把一份身份读数折成落行的三格：`{owner_task, owner_instance, owner_instance_code}`。

    只许这一处做映射：`owner_task` 永远取记录格 `task_id`，`owner_instance_code`
    永远取身份格 `code`（没有就空串），`owner_instance` 永远取展示格。三者互换任一格
    就是「拿台账号 / 名册名当身份」那条旧缺陷（`write_identity` 的 docstring）。
    """
    got = dict(reading or {})
    return {
        OWNER_TASK: str(got.get("task_id") or "").strip(),
        OWNER_INSTANCE: str(got.get("instance") or "").strip(),
        OWNER_CODE: str(got.get("code") or got.get("instance_code") or "").strip(),
    }


def owned(table: str) -> bool:
    """这张表有没有行级归属（没有 ⇒ 本模块全部放行、一个字节都不动）。"""
    return str(table or "") in OWNED_TABLES


def producers(table: str) -> frozenset[str]:
    """这张表的产出角色（`OWNED_TABLES` 的唯一读口；不是归属表 ⇒ 空集）。

    与 :func:`owned` 同一张登记表：`owned` 回答"有没有行级归属"，本函数回答
    "那这张表归哪几个角色造"。两问分开是因为写侧要按角色判"你是不是这张表的产出方"
    （`create_refusal` 的 `ROW_OWNER_NOT_PRODUCER`），而只读表两个答案都该是空的。
    """
    return OWNED_TABLES.get(str(table or ""), frozenset())


# ---------------------------------------------------------------- 一行归谁


def owner_of(row: Mapping[str, Any] | None) -> dict[str, str]:
    """这一行的归属读数：`{task, code, instance, legacy_role, legacy_instance, attributed}`。

    - `task` / `code`：绝对编码（本版 = 台账号）。两格同值，`code` 是给
      `ownership.row_cells` 那套读法用的正名；
    - `instance`：展示名（名册名 / 召唤标签）。不参与判定 —— 判「是不是我这一行」
      只比 `task`（2026-12-09 业主口径「凡是要识别产物归属哪个实例的地方都要用绝对编码」）；
    - `legacy_role` / `legacy_instance`：`created_by` 拆出来的角色级 / 实例级标签
      （`identity.split_actor` 是这层拆法的唯一来源）；只在行上没有 `owner_task`
      （加两格之前的老行）时用于兼容；
    - `attributed`：这一行指名到了某个实例（新行的 `owner_instance`，或老行
      `created_by` 里的实例后缀）。`False` 且两格空 = 角色级老行；两者都不是
      「没有归属」——「归属只到角色」与「归属到实例」是两档，判据分开用。

    反真空（`tests/test_ownership_codes_are_absolute.py` 的 b 条）：把 `task` 那一格
    的优先级降到 `instance` 之后 ⇒ 两个父各自名下的第二个 F（都叫 `F2`）又互认。
    """
    got = dict(row or {})
    task = str(got.get(OWNER_TASK) or "").strip()
    code = str(got.get(OWNER_CODE) or "").strip()
    instance = str(got.get(OWNER_INSTANCE) or "").strip()
    created_by = str(got.get("created_by") or "").strip()
    legacy = {"role": "", "instance": ""}
    for role in sorted(producers_of_row(got)):
        part = _IDENT.split_actor(role, created_by)
        if part.get("matched"):
            legacy = {"role": role, "instance": str(part.get("instance") or "")}
            break
    attributed = bool(code or instance or legacy["instance"])
    return {
        # `task` 是记录格（这一行是哪一趟写的）；`code` 是身份（实例级绝对编码）。
        # 老行没有 `owner_instance_code` ⇒ `code=""`（归属 unknown，不拿 task 兜底）。
        "task": task,
        "code": code,
        "instance": instance,
        "legacy_role": legacy["role"],
        "legacy_instance": legacy["instance"],
        "attributed": attributed,
    }


def producers_of_row(row: Mapping[str, Any]) -> set[str]:
    """这一行可能属于哪几个角色（从 `created_by` 的 actor 前缀反推）。

    为什么不问表名：同一张表可能被多个角色写（`experiments` 的 E / L），
    而「这一行的 `created_by` 是哪个角色的 actor」只有那一格说得清。
    """
    text = str((row or {}).get("created_by") or "").strip()
    if not text:
        return set()
    return {role for role in _all_producer_roles()
            if _IDENT.split_actor(role, text).get("matched")}


def _all_producer_roles() -> set[str]:
    out: set[str] = set()
    for roles in OWNED_TABLES.values():
        out.update(roles)
    return out


# ---------------------------------------------------------------- 读侧


def _adopted_instance_codes(holder: Mapping[str, Any]) -> set[str]:
    """这一格占用经 `adopt_claim` 从哪些老实例接手而来（没有接手记录 ⇒ 空集）。

    只认 `adopt_claim` 落下的 `adopted_from` / `chain`（`kind == "adopt"`）；
    `claim_for_write` 普通续写 / 覆盖留下的 `previous` 不算接手 —— 同一实例的
    续写也会更新 `previous`。这是责任面与「这一行本来就归我」之间的分界。
    """
    codes: set[str] = set()
    adopted = holder.get("adopted_from")
    if isinstance(adopted, Mapping):
        for key in ("instance_code", "task_id"):
            value = str(adopted.get(key) or "").strip()
            if value:
                codes.add(value)
    chain = holder.get("chain")
    if isinstance(chain, list):
        for step in chain:
            if not isinstance(step, Mapping) or str(step.get("kind") or "") != "adopt":
                continue
            origin = step.get("from")
            if isinstance(origin, Mapping):
                for key in ("instance_code", "task_id"):
                    value = str(origin.get(key) or "").strip()
                    if value:
                        codes.add(value)
    return codes


def _claim_responsible(table: str, row: Mapping[str, Any] | None, *, role: str = "",
                       code: str = "", store: Any = None) -> bool:
    """E 对老实例实验行的「责任面」放行：当前 E 实例已通过
    `manuscripts.adopt_claim` 接手该行的 `manuscript`（如 `e-proof-000000.md`），
    且该占用仍活跃（未 released），则视同这一行的责任主。

    只对 `experiments` + E + 行上有 `manuscript` 且占用同 `instance_code` 生效，
    并且必须是接手来的：行的身份格 `owner_instance_code` 要指着这次接手
    的来源老实例（`adopted_from` / `chain` 里的那一任），不是当前实例自己的
    台账号。光有同 `instance_code` 的占用、没有接手记录 ⇒ 不放行：否则把本趟
    台账号写进身份格的反真空行也会被「责任面」兜过去（判据
    `test_void_uses_the_callers_own_instance_code.py::test_c_anti_vacuum_a_task_id_in_the_identity_cell_turns_a_red`）。
    归属判据本身不放宽：没有明确接手的人照旧 `row_not_yours` / `row_not_visible`。
    """
    if str(table or "") != "experiments" or str(role or "") != "E":
        return False
    root = getattr(store, "root", None) or (store if isinstance(store, (str, bytes)) else None)
    if root is None or not str(code or "").strip():
        return False
    rel = str((row or {}).get("manuscript") or "").strip().replace("\\", "/")
    if not rel:
        return False
    try:
        from . import manuscriptids as _MID
        claims, ok = _MID._read_claims(root)
    except Exception:  # noqa: BLE001
        return False
    if not ok:
        return False
    holder = dict(claims.get(rel) or {})
    if not holder:
        return False
    if str(holder.get("released_at") or "").strip():
        return False
    if (str(holder.get("instance_code") or "").strip()
            != str(code or "").strip()):
        return False
    adopted_from = _adopted_instance_codes(holder)
    if not adopted_from:
        return False
    owner_code = str((row or {}).get("owner_instance_code") or "").strip()
    return bool(owner_code) and owner_code in adopted_from


def visible(table: str, row: Mapping[str, Any], *, role: str = "",
            task_id: str = "", instance: str = "", code: str = "",
            store: Any = None) -> bool:
    """这一行该不该给这个调用者看（判据见模块 docstring 的「读」那一条）。

    判据键是 `owner_instance_code`（身份）；`task_id` / `instance` 只在"两边都没有
    实例码"的直调 / 老盘兼容层里用。
    """
    if not owned(table):
        return True
    mine = str(role or "")
    if mine not in producers(table):
        # 别的角色：这张表对它们是「证据来源」，整表可读（写权由写侧判据挡着）。
        return True
    got = owner_of(row)
    if _claim_responsible(table, row, role=mine, code=str(code or ""), store=store):
        return True
    if got["legacy_role"] and got["legacy_role"] != mine:
        # 同一张表、另一个产出角色（`experiments` 的 E 与 L）：那是它自己的账，
        # 读得到（证据是公共的），但写侧不认（归属判据在 `write_refusal`）。
        return True
    my_code = str(code or "")
    my_task = str(task_id or "")
    my_instance = str(instance or "")
    if not (got["code"] or got["task"] or got["instance"]):
        # 加归属列之前的老行（只有 `created_by` 的角色级归属）：按角色级旧口径。
        return got["legacy_role"] == mine
    if got["code"] or my_code:
        # 有一边带实例级绝对编码 ⇒ 只比码；另一边空 = 判不了（不是"可以看"）。
        return bool(my_code) and got["code"] == my_code
    # ---- 兼容层：两边都没有实例码（直调 / 老盘）
    if got["task"]:
        # 老 K11 行只有动作记录格：判不了「是不是同一个实例」⇒ 不给同角色实例看。
        return False
    if got["instance"]:
        return bool(my_instance) and got["instance"] == my_instance
    if got["legacy_instance"]:
        return bool(my_instance) and got["legacy_instance"] == my_instance
    if got["legacy_role"]:
        return got["legacy_role"] == mine
    # 归属完全读不出来（`created_by` 空 / 认不出角色）⇒ 不给同角色实例看：
    # 「判不了」不是「可以看」；别的角色那一支上面已经放行（它们读的是公共证据）。
    return False


def scope_rows(table: str, rows: Iterable[Mapping[str, Any]], *, role: str = "",
               task_id: str = "", instance: str = "", code: str = "",
               store: Any = None) -> list[dict]:
    """按可见面收窄一批行（读侧唯一实现：`table.*` 与 E 的台账读口都走它）。"""
    if not owned(table):
        return [dict(r) for r in rows]
    return [dict(r) for r in rows
            if visible(table, r, role=role, task_id=task_id, instance=instance,
                       code=code, store=store)]


# ---------------------------------------------------------------- 写侧


def create_refusal(table: str, payload: Mapping[str, Any], *, role: str = "",
                   task_id: str = "", instance: str = "",
                   code: str = "") -> tuple[str, str] | None:
    """造行前的判据：`(理由码, 人话)` 或 `None`（放行）。"""
    if not owned(table):
        return None
    mine = str(role or "")
    if not mine:
        # 没有调用上下文（脚本 / 单测直调）⇒ 连「你是哪个角色」都不知道：这是身份缺，
        # 不是「角色不对」。两档必须分开说，否则读的人会去改角色而不是补身份。
        return (ROW_OWNER_UNKNOWN,
                f"{ROW_OWNER_UNKNOWN}：`{table}` 的行要写清「哪一趟、哪个实例」写下的，"
                "而这一次调用没有身份（没有角色，也没有台账号 / 实例标签）⇒ 拒。"
                "「不知道是谁」不许写成「谁都可以」—— 请在有身份的循环里调用。")
    if mine not in producers(table):
        return (ROW_OWNER_NOT_PRODUCER,
                f"{ROW_OWNER_NOT_PRODUCER}：`{table}` 的行是 "
                f"{' / '.join(sorted(producers(table)))} 的产出 —— 你这一趟是 "
                f"{mine or '（没有角色）'} ⇒ 通用写口不许替它们造行。"
                "要造这类行请走那个角色的正路动作（实验走 `run_experiment`，"
                "稿件走 `doc.build_document`）。")
    if not str(task_id or "") and not str(instance or ""):
        return (ROW_OWNER_UNKNOWN,
                f"{ROW_OWNER_UNKNOWN}：`{table}` 的行要写清「哪一趟、哪个实例」写下的，"
                "而这一次调用没有身份（没有台账号，也没有实例标签）⇒ 拒。"
                "「不知道是谁」不许写成「谁都可以」—— 请在有身份的循环里调用。")
    forged = forged_owner_fields(payload, role=mine, task_id=task_id,
                                 instance=instance, code=code)
    if forged is not None:
        return forged
    return None


def forged_owner_fields(payload: Mapping[str, Any], *, role: str = "", task_id: str = "",
                        instance: str = "",
                        code: str = "") -> tuple[str, str] | None:
    """载荷里自带归属格、且与调用者不一致 ⇒ 受控拒（伪造他人的归属）。"""
    got = dict(payload or {})
    task = str(got.get(OWNER_TASK) or "").strip()
    instance_value = str(got.get(OWNER_INSTANCE) or "").strip()
    code_value = str(got.get(OWNER_CODE) or "").strip()
    if code_value and code and code_value != str(code):
        return (ROW_OWNER_FORGED,
                f"{ROW_OWNER_FORGED}：载荷里的 `{OWNER_CODE}` 是 {code_value!r}，而你这一趟的"
                f"实例级绝对编码是 {str(code)!r} ⇒ 归属两格由调用者身份现盖，"
                "不许写成别的实例。")
    if task and task != str(task_id or ""):
        return (ROW_OWNER_FORGED,
                f"{ROW_OWNER_FORGED}：载荷里的 `{OWNER_TASK}` 是 {task!r}，而你这一趟是 "
                f"{str(task_id or '') or '（没有台账号）'!r} ⇒ 归属格由调用者身份现盖，"
                "不许写成别人那一趟。")
    if instance_value and instance_value != str(instance or ""):
        return (ROW_OWNER_FORGED,
                f"{ROW_OWNER_FORGED}：载荷里的 `{OWNER_INSTANCE}` 是 {instance_value!r}，"
                f"而你这一趟的实例标签是 {str(instance or '') or '（空）'!r} ⇒ 归属格由"
                "调用者身份现盖，不许写成别人的实例。")
    return None


def write_refusal(table: str, row: Mapping[str, Any] | None, *, op: str = "update",
                  role: str = "", task_id: str = "", instance: str = "",
                  code: str = "", store: Any = None) -> tuple[str, str] | None:
    """改 / 删一行的判据：`(理由码, 人话)` 或 `None`（放行）。

    判据键是 `owner_instance_code`（身份）；`task_id` / `instance` 只在"两边都没有
    实例码"的直调 / 老盘兼容层里用。`op` 只用于措辞（`update` / `delete`）。
    """
    if not owned(table):
        return None
    where = f"table.{str(op or 'update')}"
    got = owner_of(row)
    mine = str(role or "")
    if _claim_responsible(table, row, role=mine, code=str(code or ""), store=store):
        return None
    my_task = str(task_id or "")
    my_instance = str(instance or "")
    my_code = str(code or "")
    if not (got["code"] or got["task"] or got["instance"]):
        # 加归属列之前的老行（只有 `created_by` 的角色级归属）：按角色级旧口径。
        if got["legacy_role"] and got["legacy_role"] == mine:
            return None
        if got["legacy_role"]:
            return (ROW_NOT_YOURS,
                    f"{ROW_NOT_YOURS}：这一行的 `created_by` 是 {got['legacy_role']} 那一族"
                    f"（老行没带归属格），你这一趟是 {mine or '（没有角色）'!r} ⇒ 拒。")
        return (ROW_OWNER_UNKNOWN,
                f"{ROW_OWNER_UNKNOWN}：这一行没有归属（`{OWNER_CODE}` / `{OWNER_TASK}` / "
                "`created_by` 都读不出主人）⇒ 受控拒。「判不了是谁的」不是「谁都能改」。")
    if got["code"] or my_code:
        if my_code and got["code"] == my_code:
            return None
        if not got["code"]:
            return (ROW_OWNER_UNKNOWN,
                    f"{ROW_OWNER_UNKNOWN}：这一行没有 `{OWNER_CODE}`（老行只有动作记录 "
                    f"`{OWNER_TASK}`={got['task']!r} 或展示名）⇒ 判不了是不是你那一支笔；"
                    "不拿动作号 / 展示名兜底。「判不了」不是「可以改」。")
        return (ROW_NOT_YOURS,
                f"{ROW_NOT_YOURS}：`{where}(table=\"{table}\")` 的这一行归 "
                f"instance_code={got['code']!r}，你这一趟是 "
                f"{my_code or '（没有实例级绝对编码）'!r} ⇒ 拒。"
                "改 / 删别人的行等于替别人收工：实验证据与稿件的归属只有它那一支笔能处置。")
    # ---- 兼容层：两边都没有实例码（直调 / 老盘）
    if got["task"]:
        # 老 K11 行只有动作记录格：判不了「是不是同一个实例」⇒ 不许改。
        return (ROW_OWNER_UNKNOWN,
                f"{ROW_OWNER_UNKNOWN}：这一行只有动作记录 `{OWNER_TASK}`={got['task']!r}、"
                f"没有实例级绝对编码 ⇒ 判不了是不是你那一支笔；不拿动作号兜底。")
    if got["instance"]:
        if my_instance and got["instance"] == my_instance:
            return None
        return (ROW_NOT_YOURS,
                f"{ROW_NOT_YOURS}：`{where}(table=\"{table}\")` 的这一行归 "
                f"{got['instance']!r}（只有展示名、没有实例码），你这一趟是 "
                f"{my_instance or '（没有实例标签）'!r} ⇒ 拒。")
    if got["legacy_instance"]:
        if my_instance and got["legacy_instance"] == my_instance:
            return None
        return (ROW_NOT_YOURS,
                f"{ROW_NOT_YOURS}：这一行的 `created_by` 指名到实例 "
                f"{got['legacy_instance']!r}，你这一趟是 {my_instance or '（没有实例标签）'!r} ⇒ 拒。")
    if got["legacy_role"]:
        if got["legacy_role"] == mine:
            return None
        return (ROW_NOT_YOURS,
                f"{ROW_NOT_YOURS}：这一行的 `created_by` 是 {got['legacy_role']} 那一族"
                f"（老行没带实例两格），你这一趟是 {mine or '（没有角色）'!r} ⇒ 拒。")
    return (ROW_OWNER_UNKNOWN,
            f"{ROW_OWNER_UNKNOWN}：这一行没有归属（`{OWNER_CODE}` / `{OWNER_TASK}` / "
            "`created_by` 都读不出主人）⇒ 受控拒。「判不了是谁的」不是「谁都能改」。"
            "处置：由这一行的产出角色按正路重建，或先补齐归属（人裁）。")


def same_writer(row: Mapping[str, Any], *, role: str = "", task_id: str = "",
                 instance: str = "", actor: str = "", code: str = "",
                 store: Any = None, table: str = "experiments") -> bool:
    """这一行是不是「我这一支笔」写下的（撤销 / 比对这类会改动别人证据的动作只认它）。

    与 `visible` 的区别不是松紧，而是问的问题不同。判据键同样是 `owner_instance_code`
    （身份）；老行没有实例码 ⇒ False（判不了是不是你的，不许读成"可以撤"）。
    """
    got = owner_of(row)
    my_code = str(code or "")
    my_task = str(task_id or "")
    my_instance = str(instance or "")
    if not (got["code"] or got["task"] or got["instance"]):
        # 加归属列之前的老行（只有 `created_by` 的角色级归属）：按角色级旧口径。
        return bool(actor) and str(row.get("created_by") or "").strip() == str(actor).strip()
    if got["code"] or my_code:
        if got["code"] != my_code and _claim_responsible(
                table, row, role=str(role or ""), code=my_code, store=store):
            return True
        return bool(my_code) and got["code"] == my_code
    # ---- 兼容层：两边都没有实例码（直调 / 老盘）
    if got["task"]:
        return False
    if got["instance"]:
        return bool(my_instance) and got["instance"] == my_instance
    if got["legacy_instance"]:
        return bool(my_instance) and got["legacy_instance"] == my_instance
    if got["legacy_role"]:
        return bool(actor) and str(row.get("created_by") or "").strip() == str(actor).strip()
    return False


def stamp(table: str, payload: dict, *, role: str = "", task_id: str = "",
          instance: str = "", code: str = "") -> dict:
    """给要落盘的行现盖归属三格（非归属表原样返回）。只盖，不校验。"""
    if owned(table):
        payload[OWNER_TASK] = str(task_id or "")       # 记录格
        payload[OWNER_INSTANCE] = str(instance or "")  # 展示格
        payload[OWNER_CODE] = str(code or "")          # 身份格
    return payload
