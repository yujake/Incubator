# -*- coding: utf-8 -*-
"""实例身份的单一来源：一个角色的一趟活到底是「谁」。

## 为什么需要这个模块（K1 / K2 的根因）

装配期拿得到 `instance`（`host._actor_for(role, instance)` 的第二个形参），但落盘的
`actor` / `created_by` / `owner` / `producer` / 事件 `actor` / 会话 `instance` 各自
只写角色字面量，或者由某个默认参数把它写死。最硬的一条证据是工具路径：

    `tools/attack_tools._agent_for(store)` 只拿 `store`，不传 `actor`
    ⇒ `AgentF.actor` 恒为 `"agent-F"`（`agent_f/core.py` 的默认值）
    ⇒ claims.owner / events.actor / created_by / ARTIFACTS.producer 全塌成角色级。

于是「两个 F 一起干活」在盘上分不开，而 `_plan_owner` 只能靠名册名补全一格
（`created_by`）—— 那是全仓唯一活下来的实例身份，也是「四套键各写各的」的来源：
tasks.instance、名册名、actor、owner 各说各的（t-000030：tasks.instance=`proof`、
名册=`F1`、actor=`agent-F`）。

## 一套键怎么对（本模块的裁定）

- 规范实例标签（canonical instance）：按下面次序取第一个读得到的：
  1. 名册名（`Secretary.name_of`：名册是「这个实例是谁」的唯一权威读法，它拒重名、
     跨 task 复用同名，`_plan_owner` 的 docstring 已经这样写了）；
  2. 召唤标签（`conductor.current_instance()` / 调用方显式给的 `instance`）；
  3. `tasks.instance`（这一趟台账行上的实例列）；
  4. 台账号 `task_id`（最后的稳定键：一趟活一定有一个台账号；用它当标签既不是
     角色桶，也不会把两个并发实例混在一起）。
- actor = `agent-<角色>-<规范实例标签>`（与 `host._actor_for` 同一个格式，
  `host._actor_for` 现在反过来调 :func:`actor_for`，格式只有一处）。
- owner / created_by / producer 都等于这个 actor（谁写的就是谁）。
- 四套键不一致时不许静默挑一个：`conflict` 写清哪两套不一致、以哪一套为准
  （名册名优先）。读的人据此知道「这一格有争议、争议怎么裁的」。
- 归属判定的键不是上面那个展示标签，也不是 `task_id`：它是 实例级绝对编码
  （`instance_code`）—— 名册项自己的那个号（`out/roster/<父>.jsonl` 的 `add` 行
  `first_task_id`，读口 `Secretary.resolve_roster_item`）。它出生即定、跨 summon /
  唤醒不变；两个同名不同实例（不同父名下的 `F2`）取值不同。`task_id` 只作"这一笔是
  哪一趟写的"记录格，不参与归属判定（2026-12-10 业主口径：「口径中所有说绝对编码的
  地方都不是任务号，而应该是实例级绝对编码」）。

## 读不到实例时（三态纪律，不许折平）

`attributed=False` + `conflict` 非空。两种处置都合规（业主口径：「要么受控拒、
要么记 conflict」）：

- 有台账号时不塌成角色桶：规范标签退到 `task_id`，actor 是 `agent-F-t-000030`
  这样的实例级键；
- 连台账号都没有（直调 / 单测 / 脚本）时保留 `agent-F` 这个兼容值（否则单实例的
  直调全被挡死），但 `conflict` 逐字说明「这一笔没有实例身份，落的是角色桶」——
  写盘面（claims / ARTIFACTS / 计划行）把这份读数一并带上，不是静默。

## 这个模块不做什么

- 不查名册以外的语义（谁是父、这一趟做什么）—— 那些各有各的单一来源；
- 不写盘：只给读数，写由调用方做（`.identity` 这份读数随写口一起落）。
"""
from __future__ import annotations

import contextvars
from typing import Any, Mapping

#: actor 的格式前缀（`agent-<role>` / `agent-<role>-<instance>`）。
ACTOR_PREFIX = "agent-"

#: 「这一笔的实例标签」的挂点。与 `conductor.calling_as` 同一个临界区：
#: 工具调用与循环体都把这一格挂上，退出时复位。空串 = 这一层没拿到。
_CURRENT_INSTANCE: contextvars.ContextVar[str] = contextvars.ContextVar(
    "agentflow_instance_label", default="")


def current_instance() -> str:
    """这一笔调用挂着的实例标签（没挂点 ⇒ 空串 = 「这一层不知道」，不是「没有实例」）。"""
    return _CURRENT_INSTANCE.get()


def set_current_instance(value: Any) -> contextvars.Token:
    """挂上实例标签，返回复位令牌（由 `conductor.calling_as` 的 `finally` 复位）。"""
    return _CURRENT_INSTANCE.set(str(value or ""))


def reset_current_instance(token: contextvars.Token) -> None:
    """把实例标签复位到 `set_current_instance` 之前的那一格。"""
    _CURRENT_INSTANCE.reset(token)


def actor_for(role: Any, instance: Any = "") -> str:
    """角色 + 实例标签 ⇒ actor 名（格式只有这一处）。

    空标签 ⇒ 角色级名（`agent-F`）。这个兼容值刻意保留：`host.get` 的「空串 = 那个
    单例」是既有契约（`tests/test_host_wiring.py`），改它会把单实例装配整个换掉。
    实例身份是否真的读到了，由 :func:`resolve_identity` 的 `attributed` / `conflict` 回答，
    不由这个字符串单独回答。
    """
    role_text = str(role or "").strip()
    inst = str(instance or "").strip()
    return f"{ACTOR_PREFIX}{role_text}-{inst}" if inst else f"{ACTOR_PREFIX}{role_text}"


def split_actor(role: Any, actor: Any) -> dict[str, Any]:
    """actor 名 ⇒ 它的实例标签（`agent-F-F1` ⇒ `F1`）。

    返回 `{matched, role_level, instance}`：
    - `matched=False`：这个 actor 不是这个角色的形态（别的角色 / 自由文本）；
    - `role_level=True`：正好是角色级名（`agent-F`），没有实例标签；
    - 其余：`instance` 是标签（可能为空串只当前缀恰好相等时，见上一条）。
    """
    role_text = str(role or "").strip()
    text = str(actor or "").strip()
    out = {"matched": False, "role_level": False, "instance": ""}
    if not role_text or not text.startswith(f"{ACTOR_PREFIX}{role_text}"):
        return out
    if text == f"{ACTOR_PREFIX}{role_text}":
        out.update(matched=True, role_level=True)
        return out
    prefix = f"{ACTOR_PREFIX}{role_text}-"
    if text.startswith(prefix):
        out.update(matched=True, instance=text[len(prefix):])
    return out


def _now_task_id(explicit: Any) -> str:
    """台账号：显式给的最优先；否则读 `conductor.current_task_id()`（读不到 ⇒ 空串）。"""
    text = str(explicit or "").strip()
    if text:
        return text
    try:
        from . import conductor as _C

        return str(_C.current_task_id() or "") .strip()
    except Exception:  # noqa: BLE001 —— 读不到上下文 ⇒ 这一格没有（不编一个号）
        return ""


def _tasks_row(store: Any, task_id: str) -> tuple[dict[str, Any], bool, str]:
    """读这一趟的 `tasks` 行：`(行, 查成了没有, 为什么没查成)`。

    行不存在 = 查成了、没有这一行（`checked=True`）；台账读不出来才是 `checked=False`
    ——「没查成」不许折成「没有这一行」（三态纪律）。
    """
    if store is None or not task_id:
        return {}, True, ""
    try:
        rows = store.rows("tasks")
    except Exception as exc:  # noqa: BLE001 —— 台账读不出来是「没查成」
        return {}, False, f"`tasks` 读不出来（{type(exc).__name__}: {exc}）"
    for row in rows:
        got = dict(row)
        if str(got.get("task_id") or "") == task_id:
            return got, True, ""
    return {}, True, ""


def roster_name(store: Any, role: str, task_id: str, *, checked: bool = True) -> dict[str, Any]:
    """用台账号向名册问「这个实例叫什么」：`{checked, name, why}`。

    名册的读法只有一处（`Secretary.name_of`）：它拒「一个号两个名字」的歧义、
    读全历史而不是折叠视图。这里只做「有父行才问」这一步，不另写一份解析。
    """
    out = {"checked": False, "name": "", "why": ""}
    if store is None or not str(task_id or "").strip():
        out.update(checked=True, why="没有台账号 ⇒ 问不到名册名")
        return out
    if not checked:
        out["why"] = "`tasks` 行没查成 ⇒ 不知道这一趟挂在哪个父的名册下"
        return out
    row, rows_ok, why = _tasks_row(store, str(task_id))
    if not rows_ok:
        out["why"] = why
        return out
    parent = str(row.get("parent_task_id") or "").strip()
    if not parent:
        out.update(checked=True,
                   why="这一行没有父台账号 ⇒ 它不在别人的名册里（顶层发起）")
        return out
    try:
        from . import secretary as _SEC

        name, problem = _SEC.Secretary(role, root=getattr(store, "root", "")).name_of(
            owner=parent, task_id=str(task_id))
    except Exception as exc:  # noqa: BLE001 —— 名册读不成是「没查成」
        out["why"] = f"名册读不成（{type(exc).__name__}: {exc}）"
        return out
    out.update(checked=True, name=str(name or "").strip(), why=str(problem or ""))
    return out


def _reading(role: str, *, task_id: str = "", instance: str = "", actor: str = "",
             source: str = "", attributed: bool = False, conflict: str = "",
             tasks_instance: str = "", roster: Mapping[str, Any] | None = None,
             checked: bool = True) -> dict[str, Any]:
    """把各格收成统一形状（键集合固定；本模块内部只走这一个出口）。"""
    return {
        "checked": bool(checked),
        "role": str(role or ""),
        "task_id": str(task_id or ""),
        "instance": str(instance or ""),
        "actor": str(actor or ""),
        "source": str(source or ""),
        "attributed": bool(attributed),
        "conflict": str(conflict or ""),
        "tasks_instance": str(tasks_instance or ""),
        "roster_name": str((roster or {}).get("name") or ""),
        "roster_checked": bool((roster or {}).get("checked")),
        "roster_why": str((roster or {}).get("why") or ""),
        # 实例级绝对编码四格（`_instance_code_fields` 填；`from_actor` 这类廉价读数
        # 保持"没查成"的初值，形状固定 —— 读的人不必判这一格在不在）。
        "instance_checked": False,
        "instance_code": "",
        "instance_source": "",
        "instance_name": "",
        "instance_why": "",
    }


# ---------------------------------------------------------------- 实例级绝对编码

#: 实例级绝对编码的出处（报告 / 读数共用这一句）。
#:
#: 复用已有的那一套，不另造：名册机制里「这个名册项自己的那个号」就是它 ——
#: `out/roster/<父>.jsonl` 的 `add` 行（缺 `add` 时是第一条 `bind`）上的
#: `first_task_id`，读口是 `Secretary.resolve_roster_item`。它出生即定、跨 summon /
#: 唤醒不变；两个同名不同实例（不同父名下的 `F2`）取值不同；名册名只作展示。
INSTANCE_CODE_SOURCE = ("out/roster/<父>.jsonl 的 add 行 first_task_id"
                        "（Secretary.resolve_roster_item）")


def _instance_code_fields(store: Any, role: str, *, row: Mapping[str, Any],
                          tasks_ok: bool, tasks_why: str, tid: str,
                          roster: Mapping[str, Any], chosen: str,
                          read_roster: bool) -> dict[str, Any]:
    """这一笔的实例级绝对编码：`{instance_checked, instance_code, instance_source,
    instance_name, instance_why}`。

    只走名册已有的读口，不造第二套编码：

    1. 先定位「这一趟挂在哪个父名下」——`tasks.<task_id>.parent_task_id`；
    2. 再问「这个父的名册里，这一趟是哪个名册项」——`Secretary.name_of`（经由
       `roster_name` 的结果，调用方已经读过一次）；
    3. 最后取「那个名册项自己的号」——`Secretary.resolve_roster_item` 的
       `first_task_id`（`add` 行 / 第一条 `bind`）。

    三态（不许折平）：

    - `instance_checked=True, instance_code="t-…"`：读到了；
    - `instance_checked=True, instance_code=""`：查过了、这一笔没有实例编码
      （顶层发起 / 名册里没有它 / 名册项缺号）—— 它不等于「不属于任何人」，
      也不许拿台账号或名册名兜底；
    - `instance_checked=False`：没查成（没有 store / 没有台账号 / 台账读不出来 /
      调用方显式 `read_roster=False`）。
    """
    out: dict[str, Any] = {"instance_checked": False, "instance_code": "",
                           "instance_source": "", "instance_name": "",
                           "instance_why": ""}
    if not read_roster:
        out["instance_why"] = ("调用方显式关掉了名册读（read_roster=False）⇒ "
                               "实例级绝对编码没查成")
        return out
    if not str(tid or "").strip():
        out["instance_why"] = ("这一笔没有台账号 ⇒ 问不到名册项（先有这一趟的号，"
                               "才读得到它属于哪个实例）")
        return out
    if store is None:
        out["instance_why"] = ("没有 store ⇒ 名册读不到（实例级绝对编码没查成，"
                               "不是「这一笔没有实例」）")
        return out
    if not tasks_ok:
        out["instance_why"] = f"{tasks_why} ⇒ 不知道这一趟挂在哪个父名下"
        return out
    parent = str((row or {}).get("parent_task_id") or "").strip()
    if not parent:
        # 顶层发起（没有父台账号）：它不在任何名册里，这一趟就是它自己的实例 ——
        # 出生号 = 本趟台账号。这不是"拿动作号兜底"：顶层 run 只有这一趟，
        # 没有别的出生事件；有父的实例一律走名册项的 `first_task_id`。
        out.update(instance_checked=True, instance_code=str(tid),
                   instance_source=(INSTANCE_CODE_SOURCE
                                    + " / 顶层发起：出生号 = 本趟台账号"),
                   instance_why=("这一趟是顶层发起（没有父台账号）⇒ 它不在任何名册里，"
                                 "本趟台账号就是它自己的出生号"))
        return out
    name = str((roster or {}).get("name") or "").strip()
    if not name:
        label = str(chosen or "").strip()
        if label and label != str(tid):
            name = label
    if not name:
        out.update(instance_checked=True,
                   instance_why=(f"父 {parent} 的名册里没有这一趟（{tid}）的名字 ⇒ "
                                 "实例级绝对编码判不了（不拿台账号顶成编码）"))
        return out
    try:
        from . import secretary as _SEC

        sec = _SEC.Secretary(str(role or ""), root=getattr(store, "root", ""))
        code, why = sec.resolve_roster_item(owner=parent, name=name)
    except Exception as exc:  # noqa: BLE001 —— 名册读不成是「没查成」
        out["instance_why"] = (f"名册项编码读不成（{type(exc).__name__}: {exc}）"
                               " ⇒ 实例级绝对编码没查成")
        return out
    code = str(code or "").strip()
    if not code:
        out.update(instance_checked=True, instance_name=name,
                   instance_why=(f"名册项 {name!r}（父 {parent}）读不到它自己的号："
                                 f"{why or '未给理由'} ⇒ 实例级绝对编码判不了"))
        return out
    out.update(instance_checked=True, instance_code=code, instance_name=name,
               instance_source=INSTANCE_CODE_SOURCE,
               instance_why=(f"实例级绝对编码 = 名册项 {name!r}（父 {parent}）"
                             f"的出生号 {code}；它出生即定、跨 summon / 唤醒不变，"
                             "两个同名不同实例（不同父）取值不同"))
    return out


def resolve_identity(store: Any = None, role: Any = "", *, task_id: Any = None,
                     instance: Any = None, actor: Any = "", read_roster: bool = True) -> dict[str, Any]:
    """一趟活的实例身份：返回 `{checked, role, task_id, instance, actor, source,
    attributed, conflict, tasks_instance, roster_name, roster_checked, roster_why}`。

    - `task_id` / `instance` 不给（`None`）⇒ 读 `conductor` 的挂点；显式给空串 =
      「这一层明确没有」；
    - `actor` 给了就也当成一个候选来源（`:func:`split_actor``），用于「构造期
      已经把实例折进 actor」的那条路（host 装配 / 直调 `AgentF(actor=…)`）；
    - 规范标签的优先次序见模块 docstring；两套来源不一致 ⇒ `conflict` 非空并说明
      以哪一套为准（名册名 > 召唤标签 > `tasks.instance` > `task_id`）。

    这个函数不抛异常：名册 / 台账读不出来只让 `checked=False`，并留 `conflict`
    说明读不成哪一格 —— 身份格坏了不许把整趟活带走。
    """
    role_text = str(role or "").strip()
    tid = _now_task_id(task_id)
    explicit = str(instance if instance is not None else current_instance() or "").strip()
    from_actor = split_actor(role_text, actor)
    if not explicit and from_actor.get("instance"):
        explicit = str(from_actor["instance"])
    row, tasks_ok, tasks_why = _tasks_row(store, tid)
    tasks_instance = str(row.get("instance") or "").strip()
    roster = {"checked": False, "name": "", "why": ""}
    if read_roster and tasks_ok:
        roster = roster_name(store, role_text, tid)
    elif not tasks_ok:
        roster["why"] = tasks_why

    chosen = ""
    source = ""
    for value, label in ((str(roster.get("name") or "").strip(), "roster"),
                         (explicit, "instance"),
                         (tasks_instance, "tasks.instance"),
                         (tid, "task_id")):
        if value:
            chosen, source = value, label
            break

    conflicts: list[str] = []
    if explicit and roster.get("name") and explicit != roster["name"]:
        conflicts.append(
            f"召唤标签={explicit!r} 与名册名={roster['name']!r} 不一致（以名册名为准）")
    if tasks_instance and chosen and tasks_instance != chosen:
        conflicts.append(
            f"tasks.instance={tasks_instance!r} 与规范标签={chosen!r} 不一致（以{source}为准）")
    if not tasks_ok:
        conflicts.append(f"{tasks_why} ⇒ tasks.instance 这一格没查成")
    if not roster.get("checked") and tid:
        conflicts.append(f"{str(roster.get('why') or '名册没查成')} ⇒ 名册名这一格没查成")
    checked = bool(tasks_ok and roster.get("checked", True))
    if not chosen:
        conflicts.append(
            "实例读不到：名册名 / 召唤标签 / tasks.instance / 台账号四个来源都空 ⇒ "
            "这一笔只能落角色桶（不是「这一笔没有实例问题」）")

    actor_text = actor_for(role_text, chosen) if chosen else (
        str(actor or "").strip() if from_actor.get("matched") else actor_for(role_text, ""))
    reading = _reading(
        role_text, task_id=tid, instance=chosen, actor=actor_text, source=source,
        attributed=bool(chosen), conflict="；".join(conflicts),
        tasks_instance=tasks_instance, roster=roster, checked=checked)
    # 实例级绝对编码（2026-12-10 业主口径：「所有说绝对编码的地方都不是任务号，
    # 而应该是实例级绝对编码」）：同一份读数里多带四格，判据键从 `task_id` 换成
    # `instance_code`。它复用名册机制已有的「名册项自己的号」，不另造编码。
    reading.update(_instance_code_fields(
        store, role_text, row=row, tasks_ok=tasks_ok, tasks_why=tasks_why, tid=tid,
        roster=roster, chosen=chosen, read_roster=read_roster))
    return reading


def from_actor(role: Any, actor: Any, *, task_id: Any = None) -> dict[str, Any]:
    """构造期只拿得到 actor 时的廉价身份读数（不读台账、不读名册）。

    用途：`AgentF.__init__` / `AgentE.__init__` 这类装配期对象留一份可从返回值读到的
    身份。`actor=agent-F-F1` ⇒ `attributed=True`；`actor=agent-F` ⇒ 未归因 + 一句
    `conflict`（真值由调用方在需要时再走 :func:`resolve_identity` 补全）。
    """
    role_text = str(role or "").strip()
    got = split_actor(role_text, actor)
    tid = _now_task_id(task_id)
    if got.get("instance"):
        return _reading(role_text, task_id=tid, instance=got["instance"],
                        actor=str(actor or ""), source="actor", attributed=True)
    return _reading(
        role_text, task_id=tid, actor=actor_for(role_text, ""), source="actor",
        attributed=False,
        conflict=("装配期只拿到角色级 actor（"
                  f"{str(actor or '') or '空'}）⇒ 实例身份未折进来；写盘面会把它当"
                  "未归因读数带上，不静默"))


def owner_for(store: Any, role: Any, *, actor: Any = "", task_id: Any = None,
              instance: Any = None) -> dict[str, Any]:
    """归属键（`created_by` / claims.owner / ARTIFACTS.producer）该写谁。

    与 `AgentF._plan_owner` 的既有口径逐条同一：actor 已经带实例标签 ⇒ 原样用它
    （装配期折进来的身份优先）；只有角色级 actor ⇒ 再向名册/台账要一次（读不到就
    保留角色桶，并把 `attributed=False` 与 `conflict` 带回去）。返回形状与
    :func:`resolve_identity` 相同，调用方只需读 `actor` / `attributed` / `conflict`。

    注意：本函数给的是展示 / 归属读数（`created_by` 那一类 string 格），不是
    判据键。判"这一份稿 / 这一条 task 是不是我的"一律走 :func:`absolute_identity`
    与 :func:`same_task`（绝对编码），不许拿这里的 `actor` 当互斥键。
    """
    got = split_actor(role, actor)
    if got.get("instance"):
        base = resolve_identity(store, role, task_id=task_id, instance=got["instance"], actor=actor)
        base["actor"] = str(actor or "").strip()
        base["source"] = "actor"
        return base
    return resolve_identity(store, role, task_id=task_id, instance=instance, actor=actor)


# ---------------------------------------------------------------- 绝对编码（判据的唯一键）


#: 实例级绝对编码的形态：名册项出生号就是一个台账号（`t-…`）。
#:
#: 形态判据只用来把「老行 / 角色名 / actor 名」挡在外面（`secretary-B` /
#: `agent-B-B1` 都不以它开头）；「这个码是谁」由 :func:`absolute_identity` 与
#: :func:`same_task` 判，不靠这一格。
INSTANCE_CODE_PREFIX = "t-"


def looks_like_instance_code(value: Any) -> bool:
    """这一格是不是「实例级绝对编码」的形态（不是角色名 / actor / 名册名）。

    为什么需要它（D6 / R2）：写侧把 `statements.created_by` 从角色级
    `secretary-<角色>` 改成实例级绝对编码之后，读侧必须能区分「这是编码」与
    「这是老行留下的角色名」。老行（`secretary-B` / `agent-B-B1`）一律判
    `unknown`，不拿角色名兜底 —— 两个父各自名下的第二个 F 都叫 `F2`，
    拿名字当身份正是那条旧缺陷。
    """
    return str(value or "").strip().startswith(INSTANCE_CODE_PREFIX)


def absolute_identity(store: Any = None, role: Any = "", *, task_id: Any = None,
                      instance: Any = None, actor: Any = "",
                      read_roster: bool = True) -> dict[str, Any]:
    """所有角色「我是谁」的唯一判据入口：只把实例级绝对编码当身份，名字只作展示。

    业主口径（2026-12-10，逐字）：「口径中所有说绝对编码的地方都不是任务号，而应该是
    实例级绝对编码」。`resolve_identity` 仍然按名册名优先定出展示标签（那是名册机制，
    是设计），但"这一份稿 / 这一条计划 / 这一条 task 是不是我的"只能比实例级绝对编码
    —— 两个父各自名下的第二个 F 都叫 `F2`，名册名相同、actor 相同；同一实例跨 summon
    的两个台账号也不同。能同时分开这两件事的只有 :data:`INSTANCE_CODE_SOURCE`
    那一格（名册项自己的号）。

    返回 `{checked, code, instance_code, code_kind, code_source, task_code, task_id,
    role, display, why}`：

    - `code` / `instance_code` = 实例级绝对编码：名册项自己的号（`first_task_id`），
      出生即定、跨 summon / 唤醒不变；不是 `task_id`、也不是名册名；
    - `task_code` / `task_id` = 这一趟动作的台账号：记录格（这一笔是哪一趟写的），
      不参与归属判定；需要"哪一趟"语义的调用方显式读这一格；
    - `checked=False` + `code=""` = 没查成（直调 / 没有 store / `read_roster=False`）；
    - `checked=True` + `code=""` = 查过了、这一笔没有实例级绝对编码（顶层发起 /
      名册里没有它）：判不了，调用方按自己的口径受控拒或记 `unknown`，不许拿
      `task_id` / 名册名 / `display.instance` 兜底；
    - `display` = `{instance, actor, roster_name, attributed, conflict}`，只许展示 /
      留痕，不许参与判定。

    为什么收敛成一格：改前每个角色各自认定"我是谁"（`actor` / 名册名 / `created_by` /
    claims 的 `owner` / ARTIFACTS 的 `producer`），于是同一个现场在不同角色眼里是
    不同的人。所有判据都从这里取号、用 :func:`same_task` 比号。
    """
    got = resolve_identity(store, role, task_id=task_id, instance=instance,
                           actor=actor, read_roster=read_roster)
    tid = str(got.get("task_id") or "").strip()
    code = str(got.get("instance_code") or "").strip()
    checked = bool(got.get("instance_checked"))
    roster = dict(got.get("roster") or {})
    out: dict[str, Any] = {
        "checked": checked,
        "code": code,
        "instance_code": code,
        "code_kind": "roster_item",
        "code_source": str(got.get("instance_source") or ""),
        "task_code": tid,
        "role": str(got.get("role") or ""),
        "task_id": tid,
        "display": {"instance": str(got.get("instance") or ""),
                    "actor": str(got.get("actor") or ""),
                    "roster_name": str(got.get("roster_name")
                                       or roster.get("name") or ""),
                    "attributed": bool(got.get("attributed")),
                    "conflict": str(got.get("conflict") or "")},
        "why": "",
    }
    if code:
        out["why"] = str(got.get("instance_why") or "")
    elif checked:
        out["why"] = (str(got.get("instance_why") or "")
                      or ("查过了：这一笔没有实例级绝对编码 ⇒ 判不了「我是谁」，"
                          "不拿台账号 / 名册名 / actor 字符串兜底"))
    else:
        out["why"] = ("这一笔的实例级绝对编码没查成（"
                      + (str(got.get("instance_why") or "") or "没有台账号 / 没有 store")
                      + "）⇒ 判不了「我是谁」，不拿台账号 / 名册名兜底")
    return out


def fill_statement_identity(data: dict, secretary: Any) -> dict:
    """给一行 statements 的 created_by_role / created_by 补上实例级出生号（2026-12-18）。

    B 的 own.* 动作走 LocalBackend 的确定性 AgentB（秘书不 bind_task，以免台账改分片），
    `_writer_identity_cells` 读不到台账号；这里现读同一笔调用挂着的任务号补 `created_by`。
    读不到就保持空串（unknown，不拿角色名兜底）。只在缺 `created_by` 时补。
    """
    try:
        cells = secretary._writer_identity_cells()
        data["created_by_role"] = str(cells.get("role_actor") or "")
    except Exception:  # noqa: BLE001
        pass
    if str(data.get("created_by") or ""):
        return data
    try:
        from .conductor import current_task_id as _cur_tid

        tid = str(_cur_tid() or "")
        if tid:
            got = absolute_identity(getattr(secretary, "store", None),
                                    getattr(secretary, "role", ""), task_id=tid)
            if str(got.get("code") or ""):
                data["created_by"] = str(got.get("code") or "")
    except Exception:  # noqa: BLE001 —— 读不到只是少一格归属，不挡这一笔
        pass
    return data


def same_task(a: Any, b: Any) -> str:
    """两条绝对编码是不是同一个：`same` / `foreign` / `unknown`（只比编码本身）。

    - 两边都有码 ⇒ 相等 `same`、不等 `foreign`；
    - 有一边没有码 ⇒ `unknown`：判不了，而名册名 / actor 字符串不许拿来兜底
      （两个父各自名下的第二个 F 都叫 `F2`，拿名字比正是真机那次两条 task 互认的成因）。

    本函数不关心码是哪一类（实例级 / 动作级都只是字符串）：归属判定的两个入参
    都必须是 :func:`absolute_identity` 的 `instance_code` —— 一处拿 `task_id` 来比，
    "同一实例跨 summon"就会被判成 `foreign`（这次要修的那条）。
    """
    left = str(a or "").strip()
    right = str(b or "").strip()
    if left and right:
        return "same" if left == right else "foreign"
    return "unknown"

