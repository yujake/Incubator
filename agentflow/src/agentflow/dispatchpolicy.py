# -*- coding: utf-8 -*-
"""D 的派活文本里有没有点名它自己登记的猜想号 —— 机械判据。

## 业主口径

那条猜想只是参考意见：D 不能直接把自己的猜想登记到命题台账，也不能命令 E 或 F 必须
把它做出来，这只是研究方向参考。

⇒ 落地成一条可机械核的判据（不是词表判断、也不看语气）：

- 从 D 的派活记录里取文本（`sessions/*.jsonl` 的 `agent_step` 事件：`role="D"`、
  `shape="summon"` / `"summon_many"` 的 `payload` —— 那是 D 真的交给 E/F 的那一段；
  `summon_many` 的顶层 `why` / `notify.body` 与每个 target 的 `brief` / `params` 都算）；
- 若那段文本在「猜想语境」里提到 D 自己登记的某条 `conjecture_id`（且那个号真的在
  `conjectures` 台账里）⇒ 红，逐条点名「哪一次派活、点了哪条猜想」；
- 只写研究方向（不提号）⇒ 绿。

## 为什么裸 6 位号不再自动算点名（2026-12-23 审计 D-1）

`conjectures` / `statements` / `experiments` / `attack_plans` 的主键都形如 `000001`：
裸 6 位号本身不可判。真机 D 派 F 修稿时写 `（experiments 表 000001，…）`、
`现行 sha —— 000004 = …`、`['1253','000005']`，旧 BARE 正则把它们当成猜想号 ⇒
4 次真机拒绝里有 2 次按旧规则仍会误拒。所以判据改为「必须带猜想语境」：

1. 前缀：`conj:000007` / `conj：000007` / `conj-000007` / `conj 000007`；
2. 结构化字段：`conj_id` / `conj_ids` / `conjecture_id` / `conjecture_ids` /
   `problem_key`（`attack_plans.problem_key` 历史上就是它的 `conjecture_id`）；
3. 措辞：`猜想 000007` / `conjecture 000007` / `conjecture_id=000007` /
   `000007 这条猜想`。

其他表/对象的裸号（`experiments 表 000001`、`stmt_id=000001`、`exp:000001`、
`计划 000002`）都不算点名。`_NON_NAMING_KEYS` 继续跳过结构化 id/路径/哈希字段里的
裸号（它们不是自然语言）；`problem_key` 是点名猜想的结构化键，不在跳过集里；任何
字段里明写 `conj:`/`conj-` 前缀的仍算点名（不许借 `refs`/`manuscript` 藏过去）。

## 为什么不判 F 的 `attack_plans.problem`

F 可能自己想证 D 登记的某条猜想（那是 F 的自主选择，不是 D 的命令）。判 F 的计划文本
会把这种合法情形误伤成违规 —— 所以判据的输入是 D 派活的记录。`attack_plans` 只在
"它的问题文本能在某一段 D 派活文本里找到"（`normalize(plan.problem)` 是派活文本的子串，
或 `problem_key` 就是那一段的 `params` 里给的值）时才算"这一条计划是那句派活落成的"，
并在读数里同时点名计划号 —— 认不出归属的计划一律记进 `self_authored_plans`，不算违规。

## 三态

`checked=False` + `reason` = 会话记录读不出来（没查成 ≠ 没有违规）。读得到但没有
`summon` 派活 ⇒ `checked=True` 且 `dispatches=[]`（那是"这一趟没有 D 派活"，不是"绿"；
调用方要看 `dispatches` 才分得开）。
"""
from __future__ import annotations

import re
from typing import Any, Callable, Iterable, Mapping, Sequence

__all__ = [
    "CONJECTURE_PREFIX_RE",
    "conjecture_ids_of",
    "d_dispatch_records",
    "dispatch_text_problems",
]

#: `conj:` / `conj：` / `conj-` / `conj ` 前缀（模型在派活文本里常这么写；台账里的号
#: 本身是裸 6 位）。`conj:000007` 的 token 保留前缀形态（判据读数按原文点名）。
CONJECTURE_PREFIX_RE = re.compile(
    r"(?<![A-Za-z0-9_])conj\s*[-:：]?\s*(\d{6})(?!\d)", re.IGNORECASE)
#: 猜想语境（关键词在号前）：`猜想 000007` / `conjecture 000007` /
#: `conjecture_id=000007` / `conj_id=000007` / `problem_key=000007`。
_CONJECTURE_KEYWORD_RE = re.compile(
    r"(?:猜想|conjectures?|problem_key|conj)"
    r"(?:\s|_)*(?:ids?|编号|号|no\.?|#)?"
    r"\s*[:：=#\-]?\s*(\d{6})(?!\d)",
    re.IGNORECASE)
#: 猜想语境（关键词在号后）：`000007 这条猜想` / `000007 是一个猜想` /
#: `第000007号 猜想`；中间只放语气/量词/系词，不放别的名词。
_CONJECTURE_AFTER_RE = re.compile(
    r"(?<![\dA-Za-z_\-:/=.])(\d{6})(?!\d)"
    r"(?:\s|#)*(?:(?:这|那|该|本|一|条|个|项|号|是|为|的|作|乃|即)\s*){0,8}"
    r"(?:猜想|conjecture)",
    re.IGNORECASE)
#: 台账里的号就长得这样（`conjecture_ids_of` 用；与上面两条同一种号形）。
_SIX_DIGIT_RE = re.compile(r"\d{6}")

#: 判据射程：D 的研究侧直属只有 E / F（C 是结构读数面，不在这一条上）。
_RESEARCH_TARGETS: tuple[str, ...] = ("E", "F")

#: 只装 id / 路径 / 哈希的结构化参数键：这些值里的 6 位号不是「派活文本点名猜想」。
#: 2026-12-23 真机：D 合理地带 `stmt_id="000001"`、`manuscript=...b-proof-000001.md`、
#: `obligation_task="t-000222"`、`related_exp="exp:000001"` 等；文本面只收自然语言字段
#: （task/brief/why/problem/...），结构化 id 字段不进这条判据的文本。
_NON_NAMING_KEYS: frozenset[str] = frozenset({
    "stmt_id", "statement_id", "manuscript", "proof_manuscript", "related_manuscript",
    "proof_sha256", "manuscript_sha256", "code_hash", "code_path", "obligation_task",
    "task_id", "parent_task_id", "related_exp", "related_task", "verification_ref",
    "verification_id", "input_key", "instance", "id", "plan_id",
    "target_task", "target_stmt_id", "target", "to", "refs", "sha256", "path", "sid",
    "from", "verification", "projection", "key",
    "question_id", "research_question_id", "experiments", "experiment_ids",
    "obligation_key", "statement", "experiment", "experiment_id", "target_exp",
    "stmt_ids", "tier_key", "batch_id",
    # 2026-12-23 审计 §2.2 / 真机 payload 实际出现过的其余非猜想 id 键：
    "stmt", "target_stmt", "dep_stmt", "ref", "cited_definition",
    "verification_pointer", "experiment_row",
    "body_sha256", "current_body_sha256", "previously_judged_sha256",
    "experiment_code_hash", "experiment_code_path", "experiment_log",
    "exhaustion_report", "current_sha256", "current_report_sha256",
    "artifacts_old_sha256", "reports", "report_paths", "owner_instance_codes",
    "v_review_obligations", "predecessor_handoff", "predecessor_task",
})
#: 这些键名本身就把值标成「猜想号」：值是裸 6 位时也算点名（不靠自然语言语境）。
#: `problem_key` 是 D-3：历史上就是 `attack_plans.conjecture_id` 的别名，不能当绕行口。
_CONJECTURE_ID_KEYS: frozenset[str] = frozenset({
    "conj", "conjecture", "conj_id", "conj_ids", "conjecture_id", "conjecture_ids",
    "problem_key",
})


def _conjecture_field_strings(key: str, value: Any) -> list[str]:
    """猜想 id 字段的值 ⇒ 带键名的文本（交给同一套语境判子读，不另写一套匹配）。"""
    if isinstance(value, str):
        text = value.strip()
        return [f"{key}={text}"] if text else []
    if isinstance(value, (list, tuple)):
        out: list[str] = []
        for item in value:
            out.extend(_conjecture_field_strings(key, item))
        return out
    if isinstance(value, Mapping):
        out = []
        for k, item in value.items():
            out.extend(_conjecture_field_strings(f"{key}.{k}", item))
        return out
    text = "" if value is None else str(value)
    return [f"{key}={text}"] if text else []


def _naming_strings(value: Any, *, key: str = "") -> list[str]:
    """派活载荷里用于「有没有点名猜想号」这一问的文本（结构化 id 字段只留明写猜想前缀的）。"""
    k = str(key or "")
    if k in _CONJECTURE_ID_KEYS:
        return _conjecture_field_strings(k, value)
    if k in _NON_NAMING_KEYS:
        # 结构化 id/路径/哈希字段里的裸号不判；但字段里明写 `conj:000007` 这种
        # 猜想前缀时，那是明确的猜想点名、不是撞号 ⇒ 仍交给同一判子（不许用 refs /
        # manuscript 之类参数把 `conj:` 藏过去）。
        return [s for s in _strings_of(value) if CONJECTURE_PREFIX_RE.search(s)]
    out: list[str] = []
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, Mapping):
        for kk, item in value.items():
            out.extend(_naming_strings(item, key=str(kk)))
    elif isinstance(value, (list, tuple)):
        for item in value:
            out.extend(_naming_strings(item, key=key))
    return out


def conjecture_ids_of(rows: Iterable[Mapping[str, Any]]) -> set[str]:
    """`conjectures` 台账里的号集合（只认 6 位；形状不对的不进判据）。"""
    out: set[str] = set()
    for row in rows or ():
        if not isinstance(row, Mapping):
            continue
        cid = str(row.get("conjecture_id") or "").strip()
        if _SIX_DIGIT_RE.fullmatch(cid):
            out.add(cid)
    return out


def _strings_of(value: Any) -> list[str]:
    """把一段 payload 里的所有字符串摊平（判据只看"文本里有没有那个号"）。"""
    out: list[str] = []
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, Mapping):
        for key, item in value.items():
            out.extend(_strings_of(item))
    elif isinstance(value, (list, tuple)):
        for item in value:
            out.extend(_strings_of(item))
    return out


def _dispatch_rows(events: Iterable[Any]) -> list[dict[str, Any]]:
    """会话事件里 D 的派活事件 ⇒ 读数行（唯一一份形状）。

    `d_dispatch_records` 与 `dispatch_text_problems(events=…)` 两支读的是同一批事件、
    同一组过滤条件 ⇒ 行怎么长只能有一处说；各写一遍就是"同一件事两个实现"。

    `summon` 一条事件 ⇒ 一行；`summon_many` 按 `targets` 每个 target 一行（`role` /
    `task` / `brief` / `params` 取该 target，`shape="summon_many"`、`target_index` 给
    下标）。顶层 `why` / `notify` 是这一次派活写给收件人的文本 => 并进每个 target 行的
    `text`，否则 `summon_many` 的顶层点名整类漏判（审计 D-4）。
    """
    rows: list[dict[str, Any]] = []
    for event in events or ():
        if not isinstance(event, Mapping):
            continue
        if str(event.get("kind") or "") != "agent_step":
            continue
        if str(event.get("role") or "") != "D":
            continue
        payload = event.get("payload") if isinstance(event.get("payload"), Mapping) else {}
        shape = str(event.get("shape") or "")
        targets = payload.get("targets")
        is_many = (shape == "summon_many" or (
            shape != "summon" and isinstance(targets, (list, tuple))
            and not ("role" in payload and "task" in payload)))
        if is_many:
            top = {k: v for k, v in payload.items() if k != "targets"}
            top_text = "\n".join(_naming_strings(top))
            top_why = str(payload.get("why") or "")
            for t_index, target in enumerate(
                    [dict(x) for x in (targets or []) if isinstance(x, Mapping)]):
                target_text = "\n".join(_naming_strings(target))
                rows.append({
                    "sid": str(event.get("sid") or ""),
                    "index": int(event.get("index") or 0),
                    "target_index": t_index,
                    "shape": "summon_many",
                    "role": str(target.get("role") or ""),
                    "action": str(target.get("action") or ""),
                    "task": str(target.get("task") or ""),
                    "why": top_why or str(target.get("why") or ""),
                    "text": "\n".join(x for x in (target_text, top_text) if x),
                    "payload": {**top, **target},
                })
            continue
        if shape != "summon" and not (
                isinstance(payload, Mapping) and "role" in payload and "task" in payload):
            continue
        rows.append({
            "sid": str(event.get("sid") or ""),
            "index": int(event.get("index") or 0),
            "target_index": 0,
            "shape": shape or "summon",
            "role": str(payload.get("role") or ""),
            "action": str(payload.get("action") or ""),
            "task": str(payload.get("task") or ""),
            "why": str(payload.get("why") or ""),
            "text": "\n".join(_naming_strings(payload)),
            "payload": dict(payload),
        })
    return rows


def d_dispatch_records(root: Any) -> dict:
    """D 的派活记录（唯一读口）⇒ `{checked, sessions, dispatches, reason}`。

    每一条 `dispatches` 是 `{sid, index, target_index, shape, role, action, task, why,
    text, payload}`：`summon` 一条；`summon_many` 按每个 target 一条（`shape` 与
    `target_index` 区分）。`text` 是那一次派活载荷里自然语言字段的拼接（跳过
    `stmt_id`/`manuscript`/`proof_sha256` 等结构化 id/路径/哈希键；判据的输入；
    `summon_many` 另含顶层 `why`/`notify`），`role` 是收件角色。
    """
    from . import sessions as _SS

    out: dict[str, Any] = {"checked": False, "sessions": 0, "dispatches": [],
                           "reason": "", "problems": []}
    try:
        events, problems = _SS.read_all_sessions(root)
    except Exception as exc:  # noqa: BLE001 —— 读不到要说出来，不许当成"没有派活"
        out["reason"] = f"会话记录读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        return out
    out["problems"] = [str(x) for x in ((problems or {}).get("unreadable_files") or [])]
    out["sessions"] = int((problems or {}).get("files") or 0)
    if isinstance(problems, Mapping) and not problems.get("checked", True):
        out["reason"] = (f"会话记录只读了一部分（{problems.get('reason') or '没有理由'}）"
                         "⇒ 这一格没查成")
        return out
    out["checked"] = True
    rows = _dispatch_rows(events or ())
    out["dispatches"] = rows
    if not rows:
        out["reason"] = ("会话记录里没有 D 的 `summon` / `summon_many` 事件 ⇒ 这一趟没有可判的派活文本"
                         "（不是「绿」：绿要有一段真的派活、且其中没有猜想号）")
    return out


def _normalize(text: Any) -> str:
    return " ".join(str(text or "").split())


def _id_hits(text: str, ids: set[str]) -> list[dict[str, str]]:
    """这段文本在猜想语境里点名了哪几个猜想号（只认台账里真有的号）⇒ `[{conjecture_id, token}]`。

    裸 6 位号只有在明确语境里才算：`conj:` 前缀、猜想关键词前后、或结构化猜想 id 键
    （`_naming_strings` 把它渲染成 `conjecture_id=…` 文本）。`experiments 表 000001`、
    `stmt_id=000001`、`000004 = <sha>` 里的号不是猜想号。
    """
    hits: dict[str, str] = {}
    if not ids:
        return []
    text = str(text or "")
    for match in CONJECTURE_PREFIX_RE.finditer(text):
        cid = match.group(1)
        if cid in ids:
            hits.setdefault(cid, match.group(0))
    for regex in (_CONJECTURE_KEYWORD_RE, _CONJECTURE_AFTER_RE):
        for match in regex.finditer(text):
            cid = match.group(1)
            if cid in ids:
                hits.setdefault(cid, cid)
    return [{"conjecture_id": cid, "token": hits[cid]} for cid in sorted(hits)]


def dispatch_text_problems(root: Any, *, conjectures: Sequence[Mapping[str, Any]] | None = None,
                           events: Sequence[Mapping[str, Any]] | None = None,
                           token_match: Callable[[str, set[str]], list[dict[str, str]]] | None = None
                           ) -> dict:
    """D 的派活文本点名了它自己的猜想号没有 ⇒ 判据读数（红 = `violations` 非空）。

    参数
    ----
    conjectures : `conjectures` 台账行（不给 ⇒ 从 `store.rows("conjectures")` 现读）。
    events : 已经读出来的会话事件（不给 ⇒ 走 `sessions.read_all_sessions`）。
    token_match : 判子（反真空用：把它换成恒返回 `[]` 的那一个 ⇒ 红必须变绿）。

    返回 `{checked, dispatches, violations, self_authored_plans, named_plans, conjectures,
    reason}`。`violations` 每条是
    `{kind: "dispatch"|"plan", conjecture_id, token, sid, index, role, task, plan_id, problem}`。
    """
    from .store import Store

    match = token_match or _id_hits
    out: dict[str, Any] = {"checked": False, "dispatches": 0, "violations": [],
                           "self_authored_plans": 0, "named_plans": [],
                           "conjectures": [], "reason": "", "events_error": ""}
    if conjectures is None:
        try:
            conjectures = [dict(r) for r in Store(str(root)).rows("conjectures")]
        except Exception as exc:  # noqa: BLE001 —— 读不到台账 ⇒ 没查成
            out["reason"] = (f"`conjectures` 台账读不出来（{type(exc).__name__}: {exc}）"
                             "⇒ 这一格没查成（不是「没有违规」）")
            return out
    ids = conjecture_ids_of(conjectures or ())
    out["conjectures"] = sorted(ids)
    if events is not None:
        try:
            reading = {"checked": True, "dispatches": _dispatch_rows(events)}
        except Exception as exc:  # noqa: BLE001
            out["reason"] = f"会话事件读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
            return out
    else:
        reading = d_dispatch_records(root)
        if not reading.get("checked"):
            out["reason"] = str(reading.get("reason") or "会话记录没查成")
            return out
    out["checked"] = True
    dispatches = [dict(x) for x in (reading.get("dispatches") or [])]
    out["dispatches"] = len(dispatches)
    # 判据只射向 E / F：先筛一次、文本先归一一次 —— 下面两段都要按同一顺序看同一批行，
    # 每段各筛一遍、每计划每行各 `_normalize` 一遍只是白算（首次命中相同）。
    research = [one for one in dispatches
                if str(one.get("role") or "") in _RESEARCH_TARGETS]
    dispatch_texts = [(one, _normalize(one.get("text"))) for one in research]
    # ---- ① D 的派活文本本身点名了猜想号 ----------------------------------------
    for one in research:
        for hit in match(str(one.get("text") or ""), ids):
            out["violations"].append({
                "kind": "dispatch",
                "conjecture_id": str(hit.get("conjecture_id") or ""),
                "token": str(hit.get("token") or ""),
                "sid": str(one.get("sid") or ""),
                "index": int(one.get("index") or 0),
                "role": str(one.get("role") or ""),
                "task": str(one.get("task") or ""),
                "plan_id": "",
                "problem": "",
            })
    # ---- ② 归属到某一段 D 派活文本的 attack_plans（F 自主写的不算） -------------
    try:
        plans = [dict(r) for r in Store(str(root)).rows("attack_plans")]
    except Exception as exc:  # noqa: BLE001 —— 计划表读不到 ⇒ 这一半没查成
        out["reason"] = (f"`attack_plans` 读不出来（{type(exc).__name__}: {exc}）"
                         "⇒ 计划归属这一半没查成")
        plans = []
    for plan in plans:
        problem = _normalize(plan.get("problem"))
        key = _normalize(plan.get("problem_key"))
        attributed = None
        if problem:
            for one, text in dispatch_texts:
                if problem in text:
                    attributed = one
                    break
        if attributed is None and key:
            for one in research:
                if key in {_normalize(v) for v in _strings_of(one.get("payload"))}:
                    attributed = one
                    break
        if attributed is None:
            out["self_authored_plans"] = int(out["self_authored_plans"]) + 1
            continue
        hits = match(problem, ids)
        if not hits:
            continue
        entry = {"plan_id": str(plan.get("plan_id") or ""), "problem": problem,
                 "problem_key": str(plan.get("problem_key") or ""),
                 "sid": str(attributed.get("sid") or ""),
                 "index": int(attributed.get("index") or 0),
                 "role": str(attributed.get("role") or "")}
        out["named_plans"].append(entry)
        for hit in hits:
            out["violations"].append({
                "kind": "plan",
                "conjecture_id": str(hit.get("conjecture_id") or ""),
                "token": str(hit.get("token") or ""),
                "sid": entry["sid"], "index": entry["index"], "role": entry["role"],
                "task": str(attributed.get("task") or ""),
                "plan_id": entry["plan_id"], "problem": problem,
            })
    if not out["violations"]:
        out["reason"] = ("D 的派活文本里没有点名任何一条它自己登记的猜想号"
                         "（方向由文本给，号不作为命令）")
    return out


# ---------------------------------------------------------------- 派了几个 F、各自方向
#
# 业主 2026-11-13（R1）：「plan由F自己决定，所以D不可能做出按plan个数派F，于是D只能按
# 研究方向开多个F而非把一堆方向委托给一个F」。这一条只要读数：这一趟 D 派了几个 F、
# 各自的方向是什么 —— 一个字段都不新造，全从既有数据现算：
#
#   ① 名册（`out/roster/D.jsonl` 折叠后）：有几个 F、各自的 `brief` 与 `task_text`；
#   ② `tasks` 行（`role=F`、`called_by=D`）：派过几趟（对拍用）；
#   ③ D 派活原文（:func:`d_dispatch_records` 的 `agent_step` payload）：方向的正本。
#
# 为什么不从 `attack_plans.problem_key` 读方向：派了方向但还没立计划的 F 会漏掉
# （R1 的口径：D 按方向开 F，F 自己决定 plan）—— 那一格是 F 落成计划之后的产物，
# 不是派活的读数。


def _bigrams(text: Any) -> set[str]:
    """连续两字（去空白后）。只用来给"brief 与该方向是不是同一件事"一个机械读数。"""
    s = "".join(str(text or "").split())
    return {s[i:i + 2] for i in range(len(s) - 1)}


def _flat(text: Any) -> str:
    return " ".join(str(text or "").split())


def _d_roster(root: Any, owners: Sequence[str]) -> tuple[list[dict[str, Any]], list[str]]:
    """D 各趟的名册折叠后状态（读口；只读 root）。

    `owners` 是 D 自己的台账号（`tasks` 里 `role="D"` 的行）：名册按父分片
    （`out/roster/<父>.jsonl`），所以"D 派了几个 F"要把 D 每一趟的名册并起来。
    重复的名字不算两个 F（同一个名字 = 同一个实例）；不同父名册里的同名项是不同实例。
    判据要能打桩这一处（反真空：打桩成空 ⇒ 调用方必须报"没读成"）。
    """
    from . import secretary as SEC

    sec = SEC.Secretary("D", root=str(root))
    # 构造之后只绑一档只读口径（名册折叠是纯读：`roster_rows` 只读 jsonl、不判命题）：
    # 装配护栏按"构造点紧跟着只读调用"认这一处（`test_secretary_adjudication_is_wired`）。
    read_roster = sec.roster_rows
    items: list[dict[str, Any]] = []
    bad: list[str] = []
    for owner in owners:
        got, bad_rows = read_roster(str(owner))
        for row in got:
            one = dict(row)
            one["owner"] = str(owner)
            items.append(one)
        bad += [str(x) for x in bad_rows]
    return items, bad


def dispatch_directions(root: Any, *, roster: Sequence[Mapping[str, Any]] | None = None,
                        tasks: Sequence[Mapping[str, Any]] | None = None,
                        dispatches: Sequence[Mapping[str, Any]] | None = None) -> dict:
    """D 派了几个 F、各自方向（唯一读数口；只从既有数据现算，不新造字段）。

    返回 `{checked, reason, count, fs, directions, unmatched, roster_f, tasks_f, problems}`：

    - `count`：名册上（未退役的）F 的个数 —— "派了几个 F"；
    - `fs`：每个 F 一项 `{name, owner, task_id, brief, brief_source, direction,
      direction_source, roster_task_text, dispatch_task, direction_agrees, brief_overlap}`；
      `direction` 的正本是D 派活那一刻写下的原文（③）；名册的 `task_text` 只是同一段
      原文的副本（它按 `TASK_TEXT_MAX` 截断），两处都有时 `direction_agrees` 给一个读数；
    - `directions`：非空的那些方向（逐条原文）；
    - `unmatched`：有派活原文、但对不上任何在册 F 的条数（不许静默丢）；
    - `checked`：这一格读成了没有。三态：名册有坏行 / `tasks` 里有 F 的派活行而名册里
      一个 F 都没有（两处对不上）/ 派活记录读不出来 ⇒ `False` + `reason` ——
      "没读成"绝不许读成"0 个 F"。

    `roster` / `tasks` / `dispatches` 三个形参是给判据打桩用的（反真空）；生产调用不给。
    """
    out: dict[str, Any] = {"checked": False, "reason": "", "count": 0, "fs": [],
                           "directions": [], "unmatched": 0, "roster_f": 0,
                           "tasks_f": 0, "problems": []}
    if tasks is None:
        try:
            from .store import Store

            task_rows = [dict(r) for r in Store(str(root)).rows("tasks")]
        except Exception as exc:  # noqa: BLE001
            out["reason"] = f"`tasks` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
            return out
    else:
        task_rows = [dict(r) for r in tasks]
    owners = sorted({str(r.get("task_id") or "") for r in task_rows
                     if str(r.get("role") or "") == "D"
                     and str(r.get("task_id") or "")})
    if roster is None:
        try:
            items, bad = _d_roster(root, owners)
        except Exception as exc:  # noqa: BLE001 —— 读不成如实报（不是"0 个 F"）
            out["reason"] = (f"名册读不出来（{type(exc).__name__}: {exc}）"
                             "⇒ 这一格没查成（不是「0 个 F」）")
            return out
    else:
        items, bad = [dict(r) for r in roster], []
    if dispatches is None:
        reading = d_dispatch_records(root)
        if not reading.get("checked"):
            out["reason"] = str(reading.get("reason") or "D 的派活记录没查成")
            return out
        recs = [dict(x) for x in (reading.get("dispatches") or [])]
    else:
        recs = [dict(x) for x in dispatches]
    out["problems"] = [str(x) for x in bad]

    f_items = [r for r in items
               if str(r.get("role") or "") == "F" and not bool(r.get("retired"))]
    out["roster_f"] = len(f_items)
    f_tasks = [r for r in task_rows
               if str(r.get("role") or "") == "F"
               and str(r.get("called_by") or "") == "D"]
    out["tasks_f"] = len({str(r.get("task_id") or "") for r in f_tasks})
    # ---- 派活原文按 F 归位：先按点名（name / reuse），再按原文对得上 ----
    unmatched: list[str] = []
    for rec in recs:
        if str(rec.get("role") or "") != "F":
            continue
        text = _flat(rec.get("task"))
        if not text:
            continue
        payload = dict(rec.get("payload") or {}) if isinstance(rec.get("payload"), Mapping) else {}
        want = {str(payload.get("name") or ""), str(payload.get("reuse") or "")} - {""}
        hit = next((it for it in f_items
                    if want and str(it.get("name") or "") in want), None)
        if hit is None:
            hit = next((it for it in f_items
                        if _flat(it.get("task_text")) and
                        (text in _flat(it.get("task_text"))
                         or _flat(it.get("task_text")) in text)), None)
        if hit is None:
            unmatched.append(text)
            continue
        if not str(hit.get("dispatch_task") or ""):
            hit["dispatch_task"] = str(rec.get("task") or "")
            hit["dispatch_sid"] = str(rec.get("sid") or "")
    out["unmatched"] = len(unmatched)
    # ---- 每个 F 的方向与两处读数 ----
    for it in f_items:
        name = str(it.get("name") or "")
        roster_text = str(it.get("task_text") or "")
        dispatch_text = str(it.get("dispatch_task") or "")
        direction = dispatch_text or roster_text
        source = "dispatch" if dispatch_text else ("roster_task_text" if roster_text else "")
        both = bool(dispatch_text and roster_text)
        agrees: bool | None
        if both:
            a, b = _flat(dispatch_text), _flat(roster_text)
            # 名册那一段会被 `TASK_TEXT_MAX` 截断 ⇒ 只问"是不是同一段原文的开头"
            agrees = bool(a == b or b in a or a in b)
        else:
            agrees = None
        brief = str(it.get("brief") or "")
        g1, g2 = _bigrams(brief), _bigrams(direction)
        overlap = (round(len(g1 & g2) / len(g1), 3) if g1 and g2 else None)
        entry = {"name": name, "owner": str(it.get("owner") or ""),
                 "task_id": str(it.get("task_id") or ""),
                 "brief": brief, "brief_source": str(it.get("brief_source") or ""),
                 "direction": direction, "direction_source": source,
                 "roster_task_text": roster_text, "dispatch_task": dispatch_text,
                 "direction_agrees": agrees, "brief_overlap": overlap}
        out["fs"].append(entry)
        if direction:
            out["directions"].append(direction)
    out["count"] = len(f_items)
    # ---- 三态：两处对不上 / 名册有坏行 ⇒ 没读成 ----
    if bad:
        out["reason"] = (f"名册有 {len(bad)} 行读不出来 ⇒ 这一格没查成"
                         "（不是「0 个 F」）")
        return out
    if out["roster_f"] == 0 and out["tasks_f"] > 0:
        out["reason"] = ("`tasks` 里有 F 的派活行，而名册里一个（未退役的）F 都没有 "
                         f"（{out['tasks_f']} 趟）⇒ 两处对不上：这一格没查成，"
                         "不是「0 个 F」")
        return out
    out["checked"] = True
    if not f_items:
        out["reason"] = "这一趟 D 没派过 F（名册上一个 F 都没有，`tasks` 也没有 F 的行）"
    elif out["unmatched"]:
        out["reason"] = (f"派了 {out['count']} 个 F；另有 {out['unmatched']} 条派活原文"
                         "对不上任何在册 F（没丢，见 problems / 调用方读数）")
    else:
        out["reason"] = f"派了 {out['count']} 个 F，各自方向都读得到"
    return out
