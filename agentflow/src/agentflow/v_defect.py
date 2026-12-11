# -*- coding: utf-8 -*-
"""缺陷分类与投票（纯读）。

2026-11-20（VERSPLIT2）：`v_defect.py` 是从 `verifications.py` 搬出的 13 块 / 458 行（块
逐字未动，逐名 AST 全等在 `temp/versplit2/` 可复算）。对 32 个被测试打桩的名字，读
一律写成 `verifications.<name>` —— 门面字典在调用那一刻才查，所以
`monkeypatch.setattr(verifications, ...)` 仍然到得了这里（`from .x import X` 是快照，
补丁到不了）。跨模块 import 放在文件末尾：模块之间有互相引用，定义全跑完再 import
才解得开环。
"""

from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

import datetime as _dt
import hashlib as _hashlib
import json as _json
import re as _re



def _mechanical_gate_of(row: Mapping[str, Any]) -> str:
    """`row_signable` 为假时，点名是哪一道机械闸挡的（只给 :func:`vote_reading` 的 `why`）。"""
    if int(row.get("unresolved_errors") or 0) != 0:
        return "unresolved_errors"
    if signing_gate_problem(row):
        return "citation_gate"
    if citation_blocks(row):
        return "citation_blocks"
    return "row_signable"


def vote_reading(row: Mapping[str, Any]) -> dict[str, Any]:
    """这一行为什么算 / 不算「clean 的那一票」（人读的读数；D3 §5.2）。

    → `{vote, why, axis, kind, cause, report_gap, checked, legacy, kind_source,
         review_call, review_pass, verification_id, at}`

    `why` ∈ `clean` / `no_judgement` / `axis_fault:<kind 或 cause>` /
    `clean_row_carries_fault_kind` / `mechanical_gate:<哪一道>`。

    判据顺序（任一条不成立即 False，fail-closed）：
      ① `secretary_judge.checked=True`（"问过、没判成"不是一票）；
      ② `ledger_axis(row) == "clean"`（fault / 空轴都不是一票）；
      ③ `fault_kind_of(row)["kind"] == ""`（clean 行带 fault_kind = 矛盾行，不采信；
         `cause="report_gap"` 不挡票：它不是缺陷，这正是业主裁定 ① 的落点）；
      ④ `row_signable(row)`（未解决 error / 依赖台账读不成 / 引用核实挡签 —— 机械闸）。

    刻意不做的事（与 D3 §5.2 逐字一致）：不读 `verdict`、不要求 `review_call`、
    不判"签没签"。分组（同一命题 / 证明号 / sha / review_call）与"是不是最近一趟"
    由调用方（D268 的 `sign_reading`）负责；本函数只回答"这一行自己"。

    `legacy` 是 :func:`_is_legacy_row`（没有 `review_call` / `review_pass` 的行）；
    它不是 `kind_source`：98b 的行有 `review_call`（所以 `legacy=False`），
    但没有 `fault_kind` 这一格（所以 `kind_source` 是 `legacy_*`）。两个"legacy"
    在这里指两件事，读数里分开给。
    """
    checked = secretary_judged(row)
    axis = verifications.ledger_axis(row)
    reading = verifications.fault_kind_of(row)
    kind = str(reading.get("kind") or "")
    cause = str(reading.get("cause") or "")
    out: dict[str, Any] = {
        "vote": False,
        "why": "",
        "axis": axis,
        "kind": kind,
        "cause": cause,
        "report_gap": str(reading.get("report_gap") or ""),
        #: 2026-12-09：判「没问题」的那一轮，回复里的措辞 / 记号 / 排版建议属于哪一类
        #: （读数；不参与 vote 的任何一条判据）。判 fault 的行恒空。它不在
        #: `fault_kind_of` 的返回里：那一格只回答"缺陷类别"，clean 行的建议性质是另一根轴。
        "advisory_kind": (
            str((row.get(SECRETARY_JUDGE_KEY) or {}).get("advisory_kind") or "")
            if isinstance(row.get(SECRETARY_JUDGE_KEY), Mapping) else ""),
        "checked": checked,
        "legacy": _is_legacy_row(row),
        "kind_source": str(reading.get("source") or ""),
        "review_call": str(row.get("review_call") or ""),
        "review_pass": row.get("review_pass"),
        "verification_id": str(row.get("verification_id") or ""),
        "at": str(row.get("at") or ""),
    }
    if not checked:
        out["why"] = "no_judgement"
        return out
    if axis != "clean":
        if not axis:
            out["why"] = "no_judgement"
        else:
            out["why"] = f"axis_fault:{kind or cause or 'unknown'}"
        return out
    if kind:
        out["why"] = "clean_row_carries_fault_kind"
        return out
    if not row_signable(row):
        out["why"] = "mechanical_gate:" + _mechanical_gate_of(row)
        return out
    out["vote"] = True
    out["why"] = "clean"
    return out


def is_a_vote(row: Mapping[str, Any]) -> bool:
    """这一行算不算「clean 的那一票」—— D268 的 `sign_reading.votes` 只数它。

    唯一判据在 :func:`vote_reading`（本函数只是它的 `vote` 那一位），
    别处不许再写一遍 `secretary_judge.checked` / `ledger_axis` / `row_signable` 的组合。
    """
    return bool(vote_reading(row)["vote"])


def report_fix_list(root: str | Path, *, statement_id: str,
                    proof_no: int = 1) -> dict[str, Any]:
    """这一条证明上「报告层面的待改项」（纯读，零模型，不写盘；D3 §4.5）。

    → `{checked, items: [{kind, cause, verification_id, at, sha, addressee,
                           quote, requires_rewrite, attempts, last_at, why}], why}`

    ## 收什么、不收什么

    - 收：`fault_kind ∈ {procedural, style}` 的行 —— 程序性（V 自己说没逐行验证 /
      判不了）与文风（依据落在不归 V 判的面上）。这两类不是对证明的判断，待改的
      是 V 的报告，不是这份正文；
    - 不收：`math` / `contract` —— 那是"缺陷清单"，由 findings / 洗过的转达承载
      （业主 2026-11-09 裁定 ④：「若是 math/contract 的项，不进这张表」）；
    - 不收：`report_gap` 那一档（`kind=""`）—— 它已经是 clean 行上的质量读数，
      不是待改项（业主裁定 ①：它不是缺陷）。

    ## `attempts` 与 `last_at`（裁定 ④ 的落点）

    `attempts` = 同一份 sha 上第几趟程序性/文风退回（按台账行序数，1,2,3…）。
    不设趟数上限：反复重送是可见的（M/人据此决定要不要介入），而不是被一个阈值
    静默熔断。`last_at` 是同一份 sha 上最后一趟的时刻（每一条都带同一个值，
    读的人不必自己再扫一遍）。

    ## 三态

    台账读不成 / 命题号不合法 ⇒ `checked=False` + `why`（"没查成"不是"没有待改项"）。
    没有任何待改项 ⇒ `checked=True, items=[]`：那是一条有内容的读数。

    ## 谁读得到

    1. `obligations` 的重送项正文（送审者读到"不用改稿、可原样再送"）；
    2. M 的收工读数（"V 的报告连续 N 趟不合格"）；
    3. 召唤者下一次派 V 时写进 `task` 散文 —— 框架不自动塞进 V 的审阅材料
       （否则"3 次独立判定"会变成"看着上一轮的被点名处补作业"）。
    """
    sid = str(statement_id or "").strip()
    out: dict[str, Any] = {"checked": False, "items": [], "why": ""}
    if not sid:
        out["why"] = "没有命题号 ⇒ 读不到台账（不是「没有待改项」）"
        return out
    try:
        no = int(_read_proof_no(proof_no)) or 1
    except (TypeError, ValueError):
        no = 1
    try:
        rows, bad = verifications.list_verifications(root, statement_id=sid, limit=None)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"没有待改项"
        out["why"] = f"台账读不成（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    if bad:
        out["why"] = f"`{VERIFICATIONS_DIR}/{sid}.jsonl` 有读不出来的行（{bad[:3]}）⇒ 没查成"
        return out
    out["checked"] = True
    attempts: dict[str, int] = {}
    items: list[dict[str, Any]] = []
    last: dict[str, str] = {}
    for row in rows:
        if proof_no_of(row) != no:
            continue
        reading = verifications.fault_kind_of(row)
        kind = str(reading.get("kind") or "")
        if kind not in ("procedural", "style"):
            continue
        sha = str(row.get("proof_sha256") or "")
        at = str(row.get("at") or "")
        attempts[sha] = attempts.get(sha, 0) + 1
        got = row.get(SECRETARY_JUDGE_KEY)
        quote = (str(got.get("reason") or "").strip()
                 if isinstance(got, Mapping) else "")
        items.append({
            "kind": kind,
            "cause": str(reading.get("cause") or ""),
            "verification_id": str(row.get("verification_id") or ""),
            "at": at,
            "sha": sha,
            #: 待改的是 V 的报告；板项收件人仍然是送审者（V 没有台账号）——
            #: 这一格是"该谁看"，不是"投给谁"（红线见 `obligations._recipient_now`）。
            "addressee": "V",
            "quote": quote,
            "requires_rewrite": False,
            "attempts": attempts[sha],
            "last_at": at,
            "why": str(reading.get("why") or ""),
        })
        #: 同一 sha 的"最后一趟"：随追加就地更新，不再回头扫一遍 items。
        last[sha] = at
    for one in items:
        one["last_at"] = last.get(str(one["sha"]), str(one["at"] or ""))
    out["items"] = items
    out["why"] = (f"{proof_label(sid, no)} 上有 {len(items)} 条报告层面的待改项"
                  if items else
                  f"{proof_label(sid, no)} 上没有报告层面的待改项（查过了）")
    return out


def defect_scope_of(row: Mapping[str, Any]) -> str:
    """这一行把缺陷归到哪一层：`statement` / `proof` / `style`；`""` = 没分类（CLAIM-INTEGRITY ②）。

    读 `secretary_judge.defect_scope` 那一格（写侧白名单在 `v_ledger_write.py`，
    词表本体在 `v_vocab.DEFECT_SCOPES`）。老行没有这一格 ⇒ 空串，不是"命题层"：
    重送闸只认「明确写下」的 `statement`（没判过不等于判成命题层）。
    """
    got = row.get(SECRETARY_JUDGE_KEY)
    if not isinstance(got, Mapping):
        return ""
    scope = str(got.get("defect_scope") or "").strip().lower()
    return scope if scope in DEFECT_SCOPES else ""


#: 「命题层缺陷没改就重送」的受控码（`verify_proof` 的 `reason`，见 `agent_v/core.py`）。
REFUSED_STATEMENT_SCOPE = "statement_scope_fault_unamended"

#: 这一次送审自带的 `defect_scope` 里，哪几档算「撤回上一次的命题层归类」。
#:
#: 2026-11-28（FIX3HOLES ②，现场 `temp/audit-ghv/REPORT.md` §6 第 2 条）：闸的出路 (ii)
#: 原文写「V 后续判定的 `defect_scope` 写成 proof / style 即视为撤回」，而要走到那一步
#: 就必须带 `statement_id`，一带就被同一道闸拒（真机 `t-000303` 三次）——
#: 那条出路只能靠"再落一行台账"实现，而落行必须先过闸。死循环。
#:
#: 所以闸现在认「这一次送审自己带的归类」：`verify_proof(defect_scope="proof"|"style")`
#: 就是那条出路的显式入口（词表本体仍是 `v_vocab.DEFECT_SCOPES`，这里只挑出算撤回的两档）。
#: `statement` 不在里面：它说的是「缺陷仍在命题层」，正是闸要挡的那一侧。
RETRACTING_SCOPES: tuple[str, ...] = ("proof", "style")

#: 想查「命题改过没有」而命题台账读不出来（没查成 ≠ 改过了）。
REFUSED_SCOPE_LEDGER = "statement_scope_ledger_unreadable"

#: 算作「命题被 amend 过」的终态（`_statement_amend_history[i]["changes"]["status"]["to"]`）。
#:
#: 只有这三档在说「这条命题不再被当作成立地在册」：`abandoned`（放弃）、
#: `refuted`（判死）、`superseded`（被取代 —— 改对之后重新登记，旧的留作被替代）。
#: `disputed` 不在里面：它仍然断言着那句话（只是有争议），拿它解锁等于"点一下就能过"。
TERMINAL_AMEND_STATUSES: tuple[str, ...] = ("abandoned", "refuted", "superseded")

#: 算作「命题本身被改过」的那几格（正文 / 名字；未来写者若把它们记进 amend 历史也算）。
#:
#: `quote_reason` 不在里面 —— 它是一句注记，改注记不改变命题说的那句话。
#: `kind` 也不在：换个类名（`theorem`→`lemma`）命题一个字没变，拿它解锁等于把闸变成
#: 「改一格不痛不痒的就能过」（`amend_statement_meta` 的白名单里恰好有它）。
AMEND_CELLS: tuple[str, ...] = ("statement_full", "label")


def _amend_cells(entry: Mapping[str, Any]) -> list[str]:
    """一条 amend 历史记录动了哪几格（纯函数；不含「这算不算解锁」的判断）。

    两档任一即命中：
    - `status` 改成 :data:`TERMINAL_AMEND_STATUSES` 之一（这条命题不再在册）；
    - `statement_full` / `label` 变了（命题那句话本身变了）。

    命中只说明"这一格被写过"，不说明"解锁"：终态可以被下一笔改回 `active`
    （真机 17:53:54 superseded → 18:05:18 active 就是这么翻回来的）。解锁的判据
    在 :func:`_amend_unlock_entries`：改回非终态会把先前那条临时终态作废。
    """
    changes = entry.get("changes")
    if not isinstance(changes, Mapping):
        return []
    hit: list[str] = []
    status = changes.get("status")
    if isinstance(status, Mapping):
        to = str(status.get("to") or "").strip()
        if to in TERMINAL_AMEND_STATUSES:
            hit.append(f"status→{to}")
    for cell in AMEND_CELLS:
        if cell in changes:
            hit.append(str(cell))
    return hit


def _status_to(entry: Mapping[str, Any]) -> str:
    """一条 amend 记录把 `status` 改成了什么（没动 status ⇒ 空串）。"""
    changes = entry.get("changes")
    if not isinstance(changes, Mapping):
        return ""
    got = changes.get("status")
    return str(got.get("to") or "").strip() if isinstance(got, Mapping) else ""


def _amend_unlock_entries(history: list[Mapping[str, Any]],
                          trigger_at: Any) -> tuple[list[dict[str, Any]],
                                                     list[dict[str, Any]]]:
    """触发之后真正解开闸的 amend 记录 / 被翻回去的那些（纯函数）。

    ## 为什么不能只看「有没有出现过终态」

    真机现场（`projects/ode-cdc-p346` 的 `stmt:000039`）：

    - 17:53:54 `active → superseded`（B 自述是为了"解开 V 的重送闸"）；
    - 18:05:18 `superseded → active`（同一行又回来了）。

    改前 `statement_scope_gate` 只扫「判定之后有没有一条 `status→终态`」⇒ 17:53
    那条永远算数，18:05 把状态翻回 active 也不撤销它。于是"点一下状态"就能永久
    解锁 —— 与 `TERMINAL_AMEND_STATUSES` 注释里"`disputed` 不算：点一下就能过"
    要防的是同一类形状，只是这次翻的是另一格。

    ## 判据

    按 `_statement_amend_history` 的写入序（不是 `at` 排序：同一毫秒不猜先后）重放，
    只看判定时刻之后的记录：

    - 动了 `statement_full` / `label` ⇒ 命题那句话真的变了，永久解锁；
    - `status → abandoned / refuted / superseded` ⇒ 记一条临时解锁；
    - `status →` 任何非终态（`active` / `disputed` / …）⇒ 把此前所有临时解锁
      作废（题注：`disputed` 仍然断言着那句话，翻回 `active` 更是把它重新在册）；
    - 没有任何一格命中（`quote_reason` / `kind` 这类）⇒ 不算解锁。

    返回 `(解锁记录, 被翻回去的记录)`；两条都带 `{at, by, cells}`，供拒信 / 读数
    逐条点名。被翻回去的那条不会消失（它是"翻过烧饼"的证据），只是不再解锁。
    """
    unlocked: list[dict[str, Any]] = []
    revoked: list[dict[str, Any]] = []
    for entry in history:
        if not isinstance(entry, Mapping):
            continue
        if not _iso_after(entry.get("at"), trigger_at):
            continue
        changes = entry.get("changes")
        if not isinstance(changes, Mapping):
            continue
        cells = _amend_cells(entry)
        one = {"at": str(entry.get("at") or ""), "by": str(entry.get("by") or ""),
               "cells": cells}
        if any(cell in AMEND_CELLS for cell in cells):
            #: 命题正文 / 名字变了 —— 这一笔与状态无关，不会被后续状态翻动撤销。
            unlocked.append(one)
            continue
        to = _status_to(entry)
        if to in TERMINAL_AMEND_STATUSES:
            unlocked.append({**one, "temporary": True})
            continue
        if not isinstance(changes.get("status"), Mapping):
            #: 没动 status、也没动正文 / 名字（`quote_reason` / `kind` 一类）⇒ 不解锁。
            continue
        #: status 被改成了非终态（`active` / `disputed` / …）：此前那些靠临时终态
        #: 解锁的记录全部作废 —— "改回 active"不撤销锁（真机 17:53→18:05 的翻烧饼）。
        keep: list[dict[str, Any]] = []
        for cand in unlocked:
            if cand.get("temporary"):
                revoked.append({k: v for k, v in cand.items() if k != "temporary"})
            else:
                keep.append(cand)
        unlocked = keep
    return ([{k: v for k, v in one.items() if k != "temporary"} for one in unlocked],
            revoked)


#: 闸的拒信按发起这次送审的角色分叉：V 保留原话，其余角色给它们真能走的两种。
#:
#: 空串按 `"B"` 读：除 V 之外唯一会走到 `statement_scope_gate` 的入口是 B 的
#: `_attach_proofs`（`agent_b/register_statement.py`）；V 自己的 `verify_proof` 与
#: 派活预判都会显式传 `audience`。
_TAIL_FOR_OTHER = (
    "两条正路（都由 B 落到命题台账上，你负责把证据备齐交给 B）："
    "(i) 判为错误 —— 走证伪通道：写一份证伪论证稿，派 V 对那份正文签（证伪形态），"
    "再把那份稿与这条命题号交给 B 走证伪通道；"
    "(ii) 明确放弃 —— 把「这条命题有实质数学错误」的证据交给 B，由 B 落 "
    "`status=abandoned` + `abandon_kind=\"math_error\"` + `defect_ref`"
    "（`defect_ref` 要指向这一条命题现行正文的「有毛病」判词，`abandon_basis` "
    "点名第 N 步）。改述后的命题是另一条命题，另立一行（旧行先 refuted / abandoned）。")

#: B 的拒信：两条正路都点出 B 自己动作面上的名字（`own.refute_by_sign` / `table.update`）。
_TAIL_FOR_B = (
    "两条正路："
    "(i) 判为错误 —— 走证伪通道：写一份 `manuscripts/B/b-proof-<B稿号>.md` 的证伪论证稿，"
    "派 V 对那份正文签（证伪形态），然后 `own.refute_by_sign(statement_id=…, "
    "manuscript=<那份 b-proof 稿>)`；不许用 `table.update(patch={\"status\":\"refuted\"})` "
    "跳过证伪稿与签；"
    "(ii) 明确放弃 —— `table.update(patch={\"status\":\"abandoned\"}, "
    "abandon_kind=\"math_error\", defect_ref=…, abandon_basis=…)`："
    "`defect_ref` 要指向这一条命题现行正文的「有毛病」判词，`abandon_basis` 点名第 N 步。"
    "改述后的命题是另一条命题，另立一行（旧行先 refuted / abandoned）。")

#: V 的原话（逐字保留；`verify_proof` 是 V 自己的工具，这一档的路它走得到）。
_TAIL_FOR_V = (
    "出路二选一：(i) 先把命题改了再重送 —— 按正确表述重述并重新登记"
    "（在册行的命题正文是只读的；改正文只能「放弃旧的 + 登记新的」，"
    "而只改证明正文、命题原文一字不动地重送，正是这条闸要挡的形状）；"
    "(ii) 收回归类 —— 这一次送审在 `verify_proof` 里显式给 "
    "`defect_scope=\"proof\"`（或 `\"style\"`）就是撤回信号：闸认它、这一趟照常判"
    "（那是 V 自己说「缺陷不在命题层」；改前这条出路只能靠再落一行台账实现，"
    "而落行要先过这道闸，所以它在带号那一侧根本走不通）。")


def refusal_tail(audience: Any = "") -> str:
    """按收件人给拒信里的出路（`audience="V"` 保留原话；其余给两条真走得到的路）。

    为什么必须分叉（真机 `ode-cdc-p346` 的三次受控拒）：改前那一段只写
    "在 `verify_proof` 里给 `defect_scope`"，而 `verify_proof` 的 `roles` 只有 V
    （`tools/verify_tools.py` 的 `_ROLES_V`）—— B 的 10 个动作里没有它。于是
    B 读到一条自己做不到的路，三次按同一形状重撞（其中一次还把它套进
    `verify_proof` 对象里）。拒信是模型面文本：教它做不到的动作，等于让它在原地打转。

    收件人判定只有一处（本函数）：`"V"` 走原话，其余（含空串 ⇒ B 的挂稿口）
    走 :data:`_TAIL_FOR_B` / :data:`_TAIL_FOR_OTHER`。
    """
    who = str(audience or "B").strip()
    if who == "V":
        return _TAIL_FOR_V
    if who == "B":
        return _TAIL_FOR_B
    return _TAIL_FOR_OTHER


def _iso_after(later: Any, earlier: Any) -> bool:
    """`later` 是不是严格晚于 `earlier`（ISO-8601，带不带时区都行，但两边要一致）。

    任何一边读不出来 / 一边有时区一边没有 ⇒ False：算不出先后就不许当"判定之后"。
    这是 fail-closed 的方向（那会让闸保持闭合），不是"没查成"的读数。
    """
    try:
        a = _dt.datetime.fromisoformat(str(later))
        b = _dt.datetime.fromisoformat(str(earlier))
    except (TypeError, ValueError):
        return False
    if (a.tzinfo is None) != (b.tzinfo is None):
        return False
    return a > b


def statement_scope_gate(root: Any, *, statement_id: Any, store: Any = None,
                         incoming_scope: str = "", audience: Any = "") -> dict[str, Any]:
    """重送闸：上一次判的是「缺陷在命题层」而命题没改过 ⇒ 这一趟不许重送（CLAIM-INTEGRITY ②）。

    ## 它挡的是什么形状（真机 lp-ball-18 的 000060）

    V 对某一条命题判「有毛病」，`findings` 里给的是「命题本身」的反例（把命题打掉了）。
    B 没有改命题，而是把稿里的命题句改写成一条更弱的命题（把 k=1 也算进"对角方向"），
    再拿改过的证明重送 —— 于是 V 的下一趟审的是一条台账上没有的命题，而
    `contradictions` 那一格只看 `dependencies.status` / `statements.status` / 稿件状态，
    不查"证明证明的是不是台账上那一条"，门照样亮绿。

    结构上的事实是：命题正文在在册行上是只读的（`manuscriptintake._plan_statement`
    的 `CODE_STATEMENT_LOCKED`、`STATEMENT_META_PATCH_KEYS` 的三种格都不含正文）。
    所以"改弱命题"只能发生在稿里，台账那一行原封不动 —— 这一格就是问：
    最后一次把缺陷归到命题层的判定之后，台账那一行有没有被真改过。

    ## 判据（四条，任一成立即放行）

    1. 台账里没有「轴 fault 且 `defect_scope=statement`」的行 ⇒ 闸不适用（老行 / 判的是证明层）；
    2. 那条判定之后有更新的判定把它撤回 / 降级了：后续任一行的轴是 `clean`，
       或 `defect_scope ∈ {proof, style}`（V 自己说缺陷不在命题层）⇒ 放行；
    2b. 这一次送审自己带 `defect_scope ∈ {proof, style}`（`incoming_scope`，
       来自 `verify_proof(defect_scope=…)`）⇒ 放行。这正是出路 (ii) 的可走形态：
       改前它只能靠「再落一行台账」实现，而落行必须先过闸（真机 `t-000303` 三次死循环）。
       `incoming_scope="statement"` 不算撤回 —— 它说的是「缺陷仍在命题层」，照旧挡；
    3. 那条判定之后，命题行的 `_statement_amend_history` 多了一条改「命题本身」的记录
       （`_amend_unlock_entries`：`status` 改成 abandoned / refuted / superseded 且之后
       没有被改回 active 一类非终态，或正文 / 名字变了）⇒ 放行。

    ## 拒信按收件人分叉（`audience`）

    `audience="V"` 保留原话（出路 (ii) 是 `verify_proof(defect_scope=…)`，V 走得到）；
    其余角色（B / E / F）拿到的是 `refusal_tail` 里那两条真走得到的路 —— 它们没有
    `verify_proof`，教它做不到的动作只会让它在原地重撞（真机三次同一个拒信）。
    `audience` 缺省按 B 读（除 V 之外唯一不显式传的入口是 B 的挂稿口）。

    其余 ⇒ `blocked=True` + 受控码 `statement_scope_fault_unamended`（不问模型、不落台账行）。

    ## 三态（不折平）

    - 台账读不出来 / 命题行读不出来 ⇒ `checked=False` + 受控码 `...ledger_unreadable`，
      而且仍然 `blocked=True`：「没查成」不等于「改过了」（这一档只有工作区坏了才走到）；
    - 查成了、闸不适用 ⇒ `checked=True, blocked=False`；
    - 查成了、该挡 ⇒ `checked=True, blocked=True`。

    ## 这一层机器判不了什么（写进报告，别当成判据）

    "稿里的命题句与台账那一句是不是同一条"—— 本闸不判这个（那需要语义比对，
    而真机那次的弱化句与原文是"看起来很像"的一段话）。本闸只判结构：
    「命题层缺陷之后，台账那一行有没有被改过」。判漏仍然可能：
    若 V 的秘书把命题层缺陷归成了 `proof`，闸就不开。这一条的强度取决于
    `defect_scope` 那一格判得准不准，不取决于这里。
    """
    sid = str(statement_id or "").strip()
    #: 这一次送审自带的归类（词表外 / 没给 ⇒ 空串 = 「没分类」，不猜）。
    #: `_scope_cell` 是写行那一侧的同一套归一；这里不 import agent_v（会造环）。
    incoming = str(incoming_scope or "").strip().lower()
    if incoming not in DEFECT_SCOPES:
        incoming = ""
    out: dict[str, Any] = {
        "checked": False, "blocked": False, "refused": "", "why": "",
        "statement_id": sid, "rows": 0, "problems": [],
        "incoming_scope": incoming,
        "trigger": {}, "retraction": {}, "amend": {},
    }
    if not sid:
        out.update(checked=True, why="没有命题号 ⇒ 没有可比的判定（未在册那一支不设这道闸）")
        return out
    try:
        rows, bad = verifications.list_verifications(root, statement_id=sid, limit=None)
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成（下面按 fail-closed 挡）
        out.update(why=f"V 的台账读不出来（{type(exc).__name__}: {exc}）⇒ 没查成",
                   refused=REFUSED_SCOPE_LEDGER, blocked=True)
        return out
    rows = [dict(r) for r in (rows or []) if isinstance(r, Mapping)]
    out["rows"] = len(rows)
    out["problems"] = [str(b) for b in (bad or [])]
    #: 最后一次「判 fault 且缺陷在命题层」的那一行（台账是追加式的，序 = 时间序）。
    at = -1
    for i, row in enumerate(rows):
        if (verifications.ledger_axis(row) == "fault"
                and defect_scope_of(row) == "statement"):
            at = i
    if at < 0:
        out.update(checked=True,
                   why=("台账里没有「判 fault 且 defect_scope=statement」的行 ⇒ "
                        "这道闸不适用（判的是证明层 / 老行没这一格）"))
        return out
    trigger = rows[at]
    out["trigger"] = {
        "verification_id": str(trigger.get("verification_id") or ""),
        "at": str(trigger.get("at") or ""),
        "defect_step": trigger.get("defect_step"),
        "proof_sha256": str(trigger.get("proof_sha256") or ""),
        "detail": str((trigger.get(SECRETARY_JUDGE_KEY) or {}).get("reason") or "")
        if isinstance(trigger.get(SECRETARY_JUDGE_KEY), Mapping) else "",
    }
    # ---- ② 后续判定撤回 / 降级（V 自己说缺陷不在命题层）
    for row in rows[at + 1:]:
        axis = verifications.ledger_axis(row)
        scope = defect_scope_of(row)
        if axis == "clean" or scope in ("proof", "style"):
            out.update(checked=True, retraction={
                "verification_id": str(row.get("verification_id") or ""),
                "at": str(row.get("at") or ""), "axis": axis, "defect_scope": scope,
            }, why=(f"那条命题层判定（{out['trigger']['verification_id'] or '?'}）之后，"
                    f"V 又在 {str(row.get('verification_id') or '?')} 判了 "
                    f"{axis or '（无轴）'} / scope={scope or '（未分类）'} ⇒ 归类已撤回 / 降级"))
            return out
    # ---- ②b 这一次送审自己带的归类（2026-11-28 FIX3HOLES ②：出路 (ii) 的可走形态）
    #
    # 改前这一段不存在：出路 (ii) 只能靠「后续再落一行 proof / style 的判定」实现，
    # 而落行必须先过这道闸（带号就拒）⇒ V 在带号那一侧永远退不了归类（真机 3 次）。
    # 现在把「这一次送审的归类」当成撤回信号：`proof` / `style` 放行，`statement` 照旧挡。
    # 为什么可信：这是 V 自己的声明（它就是判定者），而且它会进返回值
    # （`statement_scope_gate.retraction` / `incoming_scope`），留痕可查；
    # 若它下一趟又判成 statement 层，闸会用那一行重新立 trigger（口径不因此松动）。
    if incoming in RETRACTING_SCOPES:
        out.update(checked=True, retraction={
            "source": "this_submission", "verification_id": "", "at": "",
            "axis": "fault", "defect_scope": incoming,
        }, why=(f"这一次送审自己带 `defect_scope={incoming}`：V 说缺陷不在命题层 ⇒ "
                f"上一次的命题层归类（{out['trigger']['verification_id'] or '?'}）算撤回"
                "（出路 (ii)）；这一趟照常判"))
        return out
    # ---- ③ 命题行在这条判定之后被真改过（`_statement_amend_history`）
    try:
        got = statementledger.by_id(store, stmt_id=sid)
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成（fail-closed 挡）
        out.update(why=(f"命题台账读不出来（{type(exc).__name__}: {exc}）⇒ "
                        "不知道命题改过没有（没查成 ≠ 改过了）"),
                   refused=REFUSED_SCOPE_LEDGER, blocked=True)
        return out
    if not got.get("checked"):
        out.update(why=(f"命题台账读不出来（{got.get('reason') or got.get('why') or '未知原因'}）"
                        "⇒ 不知道命题改过没有（没查成 ≠ 改过了）"),
                   refused=REFUSED_SCOPE_LEDGER, blocked=True)
        return out
    if not got.get("found"):
        # 判定过、而现在这一行不在册（被删 / 换号）⇒ 不再是"同一条命题的重送"。
        out.update(checked=True,
                   why=(f"台账里已经按号读不到 stmt:{sid}（这一行不在册了）⇒ "
                        "没有可 amend 的那一行，也没有可重送的命题"))
        return out
    row_now = dict(got.get("row") or {})
    history = [h for h in (row_now.get("_statement_amend_history") or [])
               if isinstance(h, Mapping)]
    amend_after, amend_revoked = _amend_unlock_entries(history,
                                                      out["trigger"]["at"])
    out["amend"] = {"history": len(history), "after": amend_after,
                    "revoked": amend_revoked}
    if amend_after:
        out.update(checked=True,
                   why=(f"那条命题层判定（{out['trigger']['verification_id'] or '?'}，"
                        f"{out['trigger']['at']}）之后，命题行被改过（"
                        + "；".join(f"{one['at']} 改 {'/'.join(one['cells'])}"
                                    for one in amend_after[:3])
                        + "）⇒ 放行"))
        return out
    tail = refusal_tail(audience)
    if incoming == "statement":
        tail += ("（这一次送审带的就是 `defect_scope=\"statement\"`：它说的是"
                 "「缺陷仍在命题层」，不是撤回 —— 所以照旧按上面挡。）")
    revoked_note = ""
    if amend_revoked:
        revoked_note = (
            "注意：这条判定之后出现过终态、但随后又被改回非终态（"
            + "；".join(f"{one['at']} 改 {'/'.join(one['cells'])}"
                       for one in amend_revoked[:3])
            + "）—— 翻回去不撤销锁：命题若真的不再成立，要走放弃 / 判错的证据路，"
            "不是把状态改回 active。")
    out.update(checked=True, blocked=True, refused=REFUSED_STATEMENT_SCOPE,
               why=(f"V 上一次把缺陷归到了命题层（{out['trigger']['verification_id'] or '?'}，"
                    f"{out['trigger']['at']}）：命题本身不成立 / 表述错 —— 改证明改不掉它。"
                    f"而那条判定之后，这条命题的 `_statement_amend_history` 没有新增一条"
                    f"改命题本身的记录（status→{list(TERMINAL_AMEND_STATUSES)} 或 "
                    f"{list(AMEND_CELLS)} 任一；现有 {len(history)} 条）。"
                    "所以这一趟重送受控拒：不问模型、不落台账行、不签发。"
                    + tail + revoked_note))
    return out


def banned_markers_in(proof_text: str) -> list[str]:
    """这份证明里命中了哪些硬禁令短语（I10 的机械那一半，可离线复算）。"""
    text = str(proof_text or "")
    return [m for m in HARD_BAN_MARKERS if m in text]


# 跨模块引用放在文件末尾：这些名字的实现在别的模块里，而两个模块可能互相
# 引用（顶层 `from .x import y` 在环里会在对方还没定义完时执行）。引用点
# 全部在函数体里，所以只要定义都跑完了，谁先被导入都拿得到。
from .v_defect_faultkind import (  # noqa: F401 — 实现在 v_defect_faultkind.py
    _fault_kind_text,
    _findings_of,
    _has_math_evidence,
    _looks_like_report_gap,
    _looks_like_self_declared,
    _looks_like_style,
    fault_kind_of,
    says_only_a_report_gap,
)
from . import verifications  # 门面字典：被打桩的名字经它取
from . import statementledger  # 命题台账的取数口（`statement_scope_gate` 读 amend 留痕）
from .v_vocab import (  # noqa: F401 — 实现在 v_vocab.py
    DEFECT_SCOPES,
    FAULT_CAUSES,
    FAULT_KIND_VALUES,
    HARD_BAN_MARKERS,
    SECRETARY_JUDGE_KEY,
    VERIFICATIONS_DIR,
    _REPORT_GAP_MARKERS,
    _SELF_DECLARED_MARKERS,
    _STYLE_MARKERS,
)
from .v_citation import (  # noqa: F401 — 实现在 v_citation.py
    citation_blocks,
)
from .v_paths import (  # noqa: F401 — 实现在 v_paths.py
    _read_proof_no,
    proof_label,
    proof_no_of,
)
from .v_rowread import (  # noqa: F401 — 实现在 v_rowread.py
    _is_legacy_row,
    list_verifications,
    row_signable,
    secretary_judged,
    signing_gate_problem,
)
from .v_defect_prior import (  # noqa: F401 — 实现在 v_defect_prior.py
    REUSABLE_VERDICTS, _DISPATCH_SID_KEYS, _DISPATCH_SID_PATTERNS, _ledger_label,
    dispatch_precheck, findings_fingerprint, previous_judgment, statement_id_in_dispatch,
)