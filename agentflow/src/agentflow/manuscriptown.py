# -*- coding: utf-8 -*-
"""稿的归属：一个角色实例只对自己产出的稿负责，对别的实例产出的稿无写权。

业主口径（2026-11-27，逐字）：「一个角色实例只对自己产出的稿负责，对别的实例产出的稿无写权」。

## 归属记在哪
稿头那一行 `- 产出者：`（各族的写口本来就会写）。这里只读它，不新开归属表 ——
同一件事两处记，迟早漂。

2026-12-18（L2）：新写稿的产出者是实例级绝对编码（`t-…`，名册项出生号；不是
actor / 名册名）；继承件的产出者是 `source-workspace:<源工作区名>`（见
`inherit_signers`）；旧盘仍可能是 `agent-B-B1` 这类名册名。`write_refusal` 的
`instance` 请传实例级绝对编码（`identity.absolute_identity(...)["code"]`）。

## 三态（不折平）
- 稿不在盘上 ⇒ `owner=""`、`checked=True`、`newly_created=True`：这是新建，归属由写它的实例登记；
- 稿在、有 `产出者` ⇒ `checked=True`，比对实例；
- 稿在、没有 `产出者`（旧盘 / 手写）⇒ `checked=False`：归属不明不等于"无主"，写入按受控拒处理，
  要改它得先在稿头补上产出者（或由人裁定），不许把"查不出"读成"我能写"。

## 送审口（2026-12-09，业主口径「每个产出者只送审自己的稿」）

写权之外还有第二个动作：把一份稿送去 V 审。改前那一步只有一句提示词，没有闸 ——
真机读数：同一份正文被两条 F 任务各送一趟 V（`temp/probe-duplicate-reviewer/REPORT.md`）。
:func:`review_dispatch_reading` 就是那道闸，判据是 task 级归属
（:func:`writer_task_reading`：写者登记优先、落稿台账兜底），不是 actor 字符串 ——
两个父各自名下的第二个 F 都叫 `F2`、actor 都是 `agent-F-F2`，只有 task 号分得开。
"上级"指 D / M 代派：允许，但留痕 `dispatched_by`。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping

#: 稿头那一行的前缀（各族写口同一格式；行首可有 `- `）。
OWNER_PREFIX = "产出者："
OWNER_PREFIX_ASCII = "产出者:"

CODE_OWNED_BY_OTHER = "manuscript_owned_by_other_instance"
CODE_OWNER_UNKNOWN = "manuscript_owner_unknown"

#: 送审口的两条受控拒码（与写权那两条分开：读的人要能分清"写不了"与"送不了"）。
CODE_REVIEW_NOT_MINE = "manuscript_not_mine"
CODE_REVIEW_AMBIGUOUS = "manuscript_dispatch_ambiguous"

#: 上级角色：它们代派 V 审别人的稿是允许的（要留痕），口径见模块 docstring。
SUPERIOR_ROLES = ("D", "M")

#: 派活 `params` 里点明"审哪一份稿"的键（与 `v_defect_prior` 的留痕键同源）。
DISPATCH_MS_KEYS = ("proof_manuscript", "manuscript", "proof_path")

#: `task` 文本里的手稿路径（兜底读法：恰好一条才算，零条不适用，两条以上不猜）。
_MS_IN_TEXT = re.compile(r"manuscripts/[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+\.md")


def owner_of_text(text: str) -> str:
    """稿头的产出者格（新写：`t-…`；继承：`source-workspace:<源>`；旧稿：`agent-…`）；没有 ⇒ 空串。"""
    for line in str(text or "").splitlines()[:30]:
        raw = line.strip().lstrip("-").strip()
        if raw.startswith(OWNER_PREFIX):
            return raw[len(OWNER_PREFIX):].strip()
        if raw.startswith(OWNER_PREFIX_ASCII):
            return raw[len(OWNER_PREFIX_ASCII):].strip()
    return ""


def owner_reading(root: Any, rel: str) -> dict[str, Any]:
    """这一份稿归谁：`{checked, rel, exists, owner, why}`（三态，见模块 docstring）。"""
    out: dict[str, Any] = {"checked": True, "rel": str(rel or ""),
                           "exists": False, "owner": "", "why": ""}
    path = Path(str(root or "")) / str(rel or "")
    if not str(root or "") or not str(rel or ""):
        out.update(checked=False, why="没有工作区根或没有稿路径 ⇒ 这一格没查成")
        return out
    if not path.is_file():
        out["why"] = "稿不在盘上 ⇒ 这是新建（归属由写它的实例登记）"
        return out
    out["exists"] = True
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:  # noqa: BLE001 —— 读不成要说清
        out.update(checked=False, why=f"稿读不出来（{type(exc).__name__}: {exc}）⇒ 归属没查成")
        return out
    out["owner"] = owner_of_text(text)
    if not out["owner"]:
        out.update(checked=False,
                   why="稿上没有 `产出者` ⇒ 归属不明（不明不等于无主；要改先补产出者或由人裁定）")
    return out


def write_refusal(root: Any, rel: str, *, instance: str) -> dict[str, Any]:
    """这一笔写入允不允许：`{allowed, code, why, owner, checked}`。

    - 新建（稿不在盘上）⇒ 允许；
    - 归属 == 本实例的实例级绝对编码（`instance`）⇒ 允许；
    - 归属是别的实例 ⇒ 拒（`manuscript_owned_by_other_instance`）；
    - 归属查不出（无 `产出者` / 读不出）⇒ 拒（`manuscript_owner_unknown`），不折成"允许"。

    `instance` 是实例级绝对编码（`t-…`，不是 actor / 名册名）；继承件的
    `source-workspace:<源>` 永不等于任何当前实例码 ⇒ 同样走「别的实例」那条受控拒。
    """
    got = owner_reading(root, rel)
    who = str(instance or "").strip()
    out: dict[str, Any] = {"allowed": False, "code": "", "why": "", "checked": got["checked"],
                           "owner": got["owner"], "rel": got["rel"]}
    if not got["exists"]:
        out.update(allowed=True, why="新建这一份稿（盘上还没有）")
        return out
    if not got["checked"]:
        out.update(code=CODE_OWNER_UNKNOWN, why=got["why"])
        return out
    if got["owner"] == who and who:
        out.update(allowed=True, why=f"归属是本实例（{who}）")
        return out
    out.update(code=CODE_OWNED_BY_OTHER,
               why=(f"这一份稿的产出者是 {got['owner']!r}，而当前实例是 {who!r} ⇒ "
                    "一个实例只对自己产出的稿负责（写别人的稿无权限）"))
    return out


def same_owner(a: str, b: str) -> bool:
    """两个实例标签是不是同一个（`agent-C` 与 `agent-C-C1` 不算同一个实例）。

    归一只去 `agent-` 前缀与空白：实例粒度必须保留 —— 把"同一个角色"当"同一个实例"
    会让一个实例的稿号清单被另一个实例继承（那正是这次要堵的那条）。
    """
    def _k(v: str) -> str:
        s = str(v or "").strip()
        return s[len("agent-"):] if s.startswith("agent-") else s
    return _k(a) == _k(b) and bool(_k(a))


# ---------------------------------------------------------------- 送审口（task 级归属）


def manuscript_rel_path(root: Any, text: Any) -> str:
    """把派活里给的稿路径归一成工作区相对路径（去工作区前缀与 `./`，斜杠统一）。"""
    rel = str(text or "").strip().replace("\\", "/")
    if not rel:
        return ""
    base = str(root or "").strip().replace("\\", "/").rstrip("/")
    if base and rel.startswith(base + "/"):
        rel = rel[len(base) + 1:]
    while rel.startswith("./"):
        rel = rel[2:]
    return rel


def dispatch_manuscript(root: Any, *, params: Any = None, task: Any = "") -> dict[str, Any]:
    """派活里点名要审的那一份稿：`{rel, source, candidates, why}`。

    先读 `params` 的明确键（`proof_manuscript` / `manuscript` / `proof_path`），没有再读
    `task` 文本里的手稿路径。为什么要有文本这一档：真机两条送审的 `params` 是 `{}`，
    稿路径只写在 `task` 里（`temp/probe-duplicate-reviewer/REPORT.md` §5.1）—— 只读
    `params` 的话，那一半重复送审根本进不了闸。

    文本这一档只认"恰好一条"：零条 ⇒ 这一格不适用（`rel=""`）；两条以上 ⇒ 不猜
    （`rel=""` 但 `candidates` 带回来，调用方按 fail-closed 处置）。`source` 三档：
    `params` / `task` / 空串（这一格没读到要审的稿）。
    """
    out: dict[str, Any] = {"rel": "", "source": "", "candidates": [], "why": ""}
    got = params if isinstance(params, Mapping) else {}
    for key in DISPATCH_MS_KEYS:
        rel = manuscript_rel_path(root, got.get(key))
        if rel:
            out.update(rel=rel, source="params", candidates=[rel],
                       why=f"`params.{key}` 点名了这一份稿")
            return out
    found: list[str] = []
    for hit in _MS_IN_TEXT.findall(str(task or "")):
        rel = manuscript_rel_path(root, hit)
        if rel and rel not in found:
            found.append(rel)
    out["candidates"] = found
    if len(found) == 1:
        out.update(rel=found[0], source="task", why="`task` 文本里只点名了这一份稿")
    elif len(found) > 1:
        out["why"] = (f"`task` 文本里点名了 {len(found)} 份稿（" + "、".join(found)
                      + "）⇒ 不猜要审哪一份")
    else:
        out["why"] = "派活里没有可读的稿路径 ⇒ 这一格不在送审归属闸的判据面内"
    return out


def writer_task_reading(root: Any, rel: Any) -> dict[str, Any]:
    """这一份稿是哪个实例写的：`{checked, rel, instance_code, task_id, owner, instance,
    source, identity_conflict, why}`。

    判据键是 `instance_code`（实例级绝对编码，写者登记 / 落稿台账的
    `instance_code` 格）；`task_id` 是记录（哪一趟写的），`owner` / `instance` 是展示。

    两处记、一个口径（写者登记优先，落稿台账兜底）：

    1. `runs/manuscript-claims.json` 的写者登记 —— `manuscriptids.claim_for_write` 是
       唯一的写口（所有落稿口都先过它）；
    2. `ARTIFACTS.jsonl` 的落稿行（`producer` / `task_id` / `instance`）—— 兜底读法，
       用于老盘（登记还没落地时）与直调夹具。

    三态不折平：`checked=False` = 两处都读不出来（没查成）；`checked=True, task_id=""`
    = 查过了、这一份稿没有写者指向（旧盘 / 手写稿）—— 它不等于"不是本 task 写的"，
    放不放由调用方按自己的口径定。
    """
    rel_txt = manuscript_rel_path(root, rel)
    out: dict[str, Any] = {"checked": True, "rel": rel_txt, "instance_code": "",
                           "task_id": "", "owner": "", "instance": "", "source": "",
                           "identity_conflict": "", "why": ""}
    if not rel_txt:
        out.update(checked=False, why="没有稿路径 ⇒ 写者归属没查成")
        return out
    from . import artifacts as _A
    from . import manuscriptids as _MID

    claim = _MID.write_claim_reading(root, rel_txt)
    holder = dict(claim.get("holder") or {})
    if claim.get("checked") and (holder.get("instance_code") or holder.get("task_id")):
        out.update(instance_code=str(holder.get("instance_code") or ""),
                   task_id=str(holder.get("task_id") or ""),
                   owner=str(holder.get("owner") or ""),
                   instance=str(holder.get("instance") or ""),
                   source="claims",
                   identity_conflict=str(holder.get("identity_conflict") or ""),
                   why="写者登记（`runs/manuscript-claims.json`）里这一份稿的 task")
        return out
    try:
        rows = _A.owners_of(root, rel_txt)
    except Exception as exc:  # noqa: BLE001 —— 台账读不出来要如实说，不折成"没有写者"
        rows = []
        out["why"] = f"落稿台账读不出来（{type(exc).__name__}: {exc}）"
    for one in reversed(rows):
        if not isinstance(one, Mapping):
            continue
        owner = str(one.get("producer") or one.get("owner") or "")
        if not owner and not str(one.get("task_id") or ""):
            continue
        out.update(owner=owner, task_id=str(one.get("task_id") or ""),
                   instance_code=str(one.get("instance_code") or ""),
                   instance=str(one.get("instance") or ""), source="artifacts")
        break
    if out["source"]:
        out["why"] = ("写者登记里没有 task 号 ⇒ 按落稿台账（ARTIFACTS.jsonl）读"
                      if claim.get("checked") else
                      f"{claim.get('why') or '写者登记读不出来'} ⇒ 按落稿台账读")
        return out
    if not claim.get("checked"):
        if not out["why"]:
            out["why"] = str(claim.get("why") or "写者登记读不出来")
        out["checked"] = False
        return out
    out["why"] = ("这一份稿没有写者指向（写者登记与落稿台账都没有 task_id）⇒ "
                  "归属不明，不等于「不是本 task 写的」")
    return out


def review_dispatch_reading(root: Any, *, caller: Any = "", target: Any = "V",
                            params: Any = None, task: Any = "",
                            task_id: Any = "",
                            instance_code: Any = "") -> dict[str, Any]:
    """送审口（派 V 审一份稿）的归属判据：这一份稿是不是本 task 写的。

    业主口径（2026-12-09）：「每个产出者只送审自己的稿」。改前这句话只在提示词里，
    真机于是同一份正文被两条 F 任务各送一趟 V（`temp/probe-duplicate-reviewer/REPORT.md`）。

    判据（全部可复算，零模型）：

    - 先读出"这一趟要审哪一份稿"（:func:`dispatch_manuscript`：`params` 优先，
      `task` 文本兜底）；读不到 ⇒ 这一格不适用（`applies=False`）；
    - 再读"这一份稿是哪个 task 写的"（:func:`writer_task_reading`）；
    - 写者 task 与本 task 相同 ⇒ 放行；
    - 写者 task 不同 ⇒ 调用方是上级（`caller in SUPERIOR_ROLES`）⇒ 放行并留痕
      `dispatched_by`；否则受控拒 `manuscript_not_mine`，拒信点名"这份稿归 task=…"；
    - 没有写者指向（旧盘 / 手写稿）⇒ 放行，但把 `unattributed=True` 交回（读数看得见）；
    - `task` 文本里点名了多份稿、又没有 `params` 明确键 ⇒ 受控拒
      `manuscript_dispatch_ambiguous`（不猜；要它用 `params.proof_manuscript` 点名一份）。

    三态：`checked=False` 是"归属没查成"（登记读不出来），照旧放行但读数带回来 ——
    这一步拦错的代价是把整条送审链停摆，而 V 入口还有它自己的签闸。
    """
    out: dict[str, Any] = {
        "applies": False, "allowed": True, "checked": True, "rel": "",
        "rel_source": "", "writer_instance_code": "", "writer_task_id": "",
        "writer_owner": "", "writer_source": "", "identity_conflict": "",
        "mine_instance_code": "", "same_instance": False, "same_task": False,
        "unattributed": False, "dispatched_by": "", "refused": "", "why": "",
        "candidates": [],
    }
    if str(target or "") != "V":
        out["why"] = f"只对派 V 判归属（目标角色是 {target!r}）"
        return out
    who = str(task_id or "").strip()
    scan = dispatch_manuscript(root, params=params, task=task)
    out.update(rel=scan["rel"], rel_source=scan["source"], candidates=scan["candidates"])
    if not scan["rel"]:
        if len(scan["candidates"]) > 1:
            if _is_superior(caller):
                out.update(dispatched_by=str(caller or ""),
                           why=(f"{scan['why']}；上级代派 ⇒ 不据此拦，"
                                f"留痕 dispatched_by={caller}"))
                return out
            out.update(applies=True, allowed=False, refused=CODE_REVIEW_AMBIGUOUS,
                       why=(f"{scan['why']} ⇒ 每个产出者只送审自己的稿：请用 "
                            "`params.proof_manuscript` 点名要审的那一份，不要一次点几份"))
            return out
        out["why"] = scan["why"]
        return out
    out["applies"] = True
    writer = writer_task_reading(root, scan["rel"])
    out.update(checked=bool(writer.get("checked")),
               writer_instance_code=str(writer.get("instance_code") or ""),
               writer_task_id=str(writer.get("task_id") or ""),
               writer_owner=str(writer.get("owner") or ""),
               writer_source=str(writer.get("source") or ""),
               identity_conflict=str(writer.get("identity_conflict") or ""))
    writer_code = out["writer_instance_code"]
    writer_task = out["writer_task_id"]
    # 本趟的实例码：显式给最优先；只给动作号时用 store 解析（动作号是指针，不是键）。
    my_code = str(instance_code or "").strip()
    if not my_code and who:
        try:
            from . import identity as _ID
            from .store import Store as _Store
            my_code = str(_ID.absolute_identity(
                _Store(str(root)), str(caller or ""), task_id=who).get("code") or "")
        except Exception:  # noqa: BLE001 —— 解析不出 ⇒ 下面按 unknown 处理
            my_code = ""
    out["mine_instance_code"] = my_code
    if not writer_code:
        out["unattributed"] = True
        if not out["checked"]:
            out["why"] = (f"`{scan['rel']}` 的写者归属没查成（{writer.get('why') or '没有原因'}）"
                          " ⇒ 不据此拦（送审时 V 入口的闸照旧会判）")
        else:
            out["why"] = (f"`{scan['rel']}` 没有写者实例码（{writer.get('why') or '无'}）"
                          " ⇒ 不据此拦，读数里带 unattributed=true")
        return out
    if my_code and writer_code:
        from . import identity as _ID   # 唯一判据：两个实例码是不是同一个

        relation = _ID.same_task(writer_code, my_code)
        if relation == "same":
            out.update(same_instance=True, same_task=True,
                       why=(f"`{scan['rel']}` 的写者实例码就是本趟（{my_code}）"
                            " ⇒ 放行（动作号只作记录）"))
            return out
    else:
        relation = "unknown"
    if relation == "foreign" and _is_superior(caller):
        out.update(same_instance=False, same_task=False,
                   dispatched_by=str(caller or ""),
                   why=(f"`{scan['rel']}` 归 instance_code={writer_code} 那一支笔；本趟"
                        f"是上级 {caller} 代派 ⇒ 允许，留痕 dispatched_by={caller}"))
        return out
    if relation == "foreign":
        out.update(same_instance=False, same_task=False, allowed=False,
                   refused=CODE_REVIEW_NOT_MINE,
                   why=(f"`{scan['rel']}` 归 instance_code={writer_code} 写（"
                        f"{out['writer_source'] or '写者登记'}），本趟实例码="
                        f"{my_code or '（判不了）'} 没有写过它 ⇒ 每个产出者只送审自己的稿："
                        "这份稿由写它的那个实例送审（若确实是上级代派，由 D/M 派）"))
        return out
    # 有一边没有实例码（直调 / 老行）：判不了「是不是同一个实例」，不拿动作号兜底，
    # 也不拦（拦错的代价是把整条送审链停摆；V 入口还有自己的签闸），读数记 checked=false。
    out.update(checked=False, same_instance=False, same_task=False,
               why=(f"`{scan['rel']}` 的写者实例码={writer_code!r}、本趟={my_code!r}："
                    "有一边没有实例级绝对编码 ⇒ 判不了这一份是不是本实例的；"
                    "不拿动作号 / 名册名兜底，读数里记 checked=false"))
    return out


def _is_superior(role: Any) -> bool:
    """调用方是不是 D / M（上级代派允许，但要留痕）。"""
    return str(role or "").strip() in SUPERIOR_ROLES
