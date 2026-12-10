# -*- coding: utf-8 -*-
"""系统计数落签：发签之前那一个「连续几次过审」的计数（2026-11-17 业主裁定）。

## 业主逐字（本模块存在的唯一理由）

    「三次连续过审才能签…不存在 V 秘书判一次审过后直接落签，不存在 V 秘书
      自己拿着工具落签（是系统计数落签）」

## 2026-11-28 更正：计数单位是「同一份正文」，按时间跨送审累计

业主逐字（经主线转达）：

    「三次会审就是三次 V→V秘书→V秘书分析为没问题则计数+1，有毛病终止并打回」

每一轮的判定就是 V 秘书分析后的断言（`secretary_judge.axis` 的 clean / fault），
不是"工具自己的判定"另立一套。计数的单位是（稿相对路径, 正文 sha），按 `at`
时间顺序跨 `review_call` 累计：

- clean ⇒ +1；
- fault ⇒ 立即终止：streak 归零、不发签，并把这一轮的 finding 交回作者（打回）；
- 读不到（unknown）⇒ 不算 clean、不发签（三态不许折平）。

改前（2026-11-17 到 2026-11-28）按「同一 `review_call` 内 `review_pass=1..need`」
分组：别的 `review_call` 里的 fault 既不终止计数、也不进分组，于是同一份正文在
送审之前已经被判过「有毛病」，签照样发得出来（真机 `projects/ode-cdc` 14:06:04
的 `e4dde6b1…` 就是这一形态）。:func:`count_manuscript_history` 是改后的唯一决定口；
:func:`count_rows` 退为「这一趟自己的读数」。

## 这一层是谁数、数什么、不数什么

数：只数台账行，单位是同一份正文（`manuscript` + `proof_sha256`），按 `at` 时间序
累计。同一 `review_call` 的同一 `review_pass` 多了几行（同号重放）不增加计数：
轮号是这一趟的身份，不是"再投一票"的机会；同一 `review_call` 里出现机械会审
（确定性判词）⇒ 那一组最多算 1 轮。

不数：不数任何调用方递进来的整数。`within_call` / `len(judged)` / 台账尾部
那三个数（`agent_v/core.py` 的 `pass_no`、`3437`/`3791` 的 `len(judged)`、
`sign_counting.py::legacy_tail` 读的旧盘台账尾数）在改前各自决定过发不发签；改后它们只是读数。
决定只有一个来源：本模块从盘上那几本台账现数出来的 `count` 与 `fault`。

不落：本模块一个字节都不写（纯读）。写签是 :func:`vsigns.issue`，落签是收方
秘书的 :meth:`Secretary.land_unregistered_sign` / `vsigns.land`。三件事分三层：
谁数（这里）／谁决定（`vsigns.issue` 只认这里的 `ok` 与 `fault`）／谁落（收方秘书）。

## 老数据：显式 legacy，不许静默等价

没有 `review_call` 的行是 2026-11-02 之前的形态（当时一次调用只判一轮、靠台账尾部
凑次数）。它们仍读得出（`legacy_tail`），但：

- 返回值带 `legacy=True` 与 `counted_by="legacy:ledger_tail"`；
- 这样数出来的签，签文件里也写 `legacy=true` + 同一个 `counted_by`（不是"看起来
  和新签一样"）；
- 它们不进新组的计数：新组只看同一个 `review_call` 的那些行（`legacy_rows`
  是它们的条数，只作读数）。

## 一处刻意登记的例外（不是静默等价）

在册穷举型证据（`agent_v/core.py` 的 `_numeric` 支）一次送审只落一行
（`review_pass=1`，机械七项会审）。那一档的行带 `review_scope="single_round"`，
读侧按 `legacy:single_round_review` 显式标出来 —— 它仍然是"一次会审"，不是三轮；
把它读成"三轮"才是本模块要挡的那种谎。

## 机械会审整组只算 1 轮（2026-11-17 业主裁定）

业主逐字：「因为实验侧报告不承重（承重的是程序），E 这条路的过审门槛从三次降成一次
（need=1）」；同一份确定性判词（`exhaustionreport.review`：同一份输入跑几遍都是同一份
判词）复制成多行不构成多轮。所以本模块收一道判据 :func:`real_judgment`：

- 同一组里出现机械会审的行（`review_scope="single_round"` / 判词来路
  `exhaustion_report`）⇒ 整组只算 1 轮（`terminated="not_real_judgment"` 作读数）；
- 那一轮算不算够，仍由 `need` 决定：E 这一档 `need=1` ⇒ 一次机械过审即达门槛；
  F / B 的 `need` 仍是 3 ⇒ 机械行永远不够（负控）；
- legacy 尾部复算同样只给机械行 1 轮 —— 「一次机械审 × 三次送审」凑不出三轮。

那一格是显式的、可打桩的：反真空判据把它打桩成恒真，"同一份判词复制三份"立刻
被数成 3 轮（`tests/test_no_mechanical_review_counts_as_three.py` 的 d）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import reviewplan
from .sign_rows import (  # noqa: F401 — 实现在 sign_rows.py
    COUNTED_BY, COUNT_UNIT, DECIDED_BY, LEGACY_SINGLE_ROUND, LEGACY_TAIL,
    MECHANICAL_SOURCE, NON_STANDING_FAULT_KINDS, NOT_REAL_JUDGMENT, SINGLE_ROUND,
    _axis, _out, _signable, _text, fault_stands, mechanical_judgment, real_judgment,
    row_call, row_pass, row_sha, ticket,
)



def count_rows(rows: Sequence[Mapping[str, Any]], *, review_call: Any,
               proof_sha256: Any, need: Any) -> dict[str, Any]:
    """同一趟送审（一个 `review_call`）里连续 clean 的轮数（唯一计数实现）。

    ## 计数规则（每条都能单独钉住）

    - 只取同一份正文（`proof_sha256` 逐字相同）且 `review_call` 相同的行；
    - 轮号必须恰好是 `1..need`：缺号 ⇒ 这一组不成立（`terminated=missing_pass`）；
    - 同号重放（同一个 `review_pass` 有多行）不增加计数（`replayed` 记条数）；
    - 轴是 `fault` ⇒ 这一组当场终止（`count` 停在 fault 之前那几轮）；
    - 轴不是 clean（没查成 / 读不出来）或那一行自己签不住 ⇒ 同样终止；
    - 机械会审的行（:func:`real_judgment` 为假）⇒ 整组只算 1 轮（`:func:`real_judgment`
      的同一份判词复制成多行不算多轮）；够不够仍看 `need`（E 档 need=1 ⇒ 够；
      F / B 的 need=3 ⇒ 永远不够）；
    - 只有 `count >= need` 且 1..need 全齐才 `ok=True`。

    `legacy_rows` 是同一份正文里没有 `review_call` 的行数（只作读数：它们不进这里
    的计数，也不改变 `ok`）。
    """
    call = str(review_call or "").strip()
    sha = str(proof_sha256 or "").strip().lower()
    out = _out(review_call=call, proof_sha256=sha, need=need)
    out["checked"] = True
    same_sha = [dict(r) for r in rows if row_sha(r) == sha]
    out["legacy_rows"] = sum(1 for r in same_sha if not row_call(r))
    if not call:
        out.update(terminated="no_call",
                   why=("这一组没有 `review_call` ⇒ 不是新形态：老行只能按台账尾部数"
                        "（legacy），不许静默当成这一趟的轮号"))
        return out
    group: dict[int, list[dict[str, Any]]] = {}
    for row in same_sha:
        if row_call(row) != call:
            continue
        n = row_pass(row)
        if n >= 1:
            group.setdefault(n, []).append(row)
    out["replayed"] = sum(len(v) - 1 for v in group.values())
    count = 0
    for n in range(1, out["need"] + 1):
        got = group.get(n)
        if not got:
            out["terminated"] = "missing_pass"
            break
        #: 同号重放取第一行：轮号是这一趟的身份，重放不构成新的一轮。
        row = got[0]
        axis = _axis(row)
        if axis == "fault":
            out["terminated"] = "fault"
            break
        if axis != "clean" or not _signable(row):
            out["terminated"] = "not_signable"
            break
        #: 机械会审整组只算 1 轮：同一份确定性判词复制成多行不构成多轮。够不够仍看
        #: `need` —— E 这一档 need=1（业主 2026-11-17：实验侧报告不承重，承重的是程序），
        #: F / B 的 need=3 因此永远数不满（负控）。
        if not real_judgment(row):
            out["count"] = max(count, 1)
            out["passes"] = [ticket(row)]
            out["counted_by"] = COUNTED_BY
            out["terminated"] = NOT_REAL_JUDGMENT
            out["mechanical_rows"] = len(got)
            out["ok"] = bool(out["count"] >= out["need"])
            out["why"] = (
                f"系统计数：`{call}` 这一趟的判词来自机械会审（确定性核对，同一份输入"
                f"跑几遍都是同一份判词）⇒ 整组只算 1 轮；{out['count']}/{out['need']}"
                + ("，已达门槛" if out["ok"] else "，不够发签"))
            return out
        count += 1
        out["passes"].append(ticket(row))
    out["count"] = count
    out["ok"] = bool(count >= out["need"])
    out["counted_by"] = COUNTED_BY
    out["why"] = (
        f"系统计数：`{call}` 这一趟连续 clean {count}/{out['need']} 轮"
        f"（同号重放 {out['replayed']} 条不计；老行 {out['legacy_rows']} 条不进这一组）"
        if out["ok"] else
        f"系统计数：`{call}` 这一趟连续 clean {count}/{out['need']} 轮"
        f"（停在 {out['terminated'] or '没齐'}）⇒ 不够发签")
    return out


def legacy_tail(rows: Sequence[Mapping[str, Any]], *, proof_sha256: Any,
                need: Any, why: str = "", include_calls: bool = False) -> dict[str, Any]:
    """老形态（没有 `review_call` 的行）按台账尾部连续数 —— 显式 legacy。

    规则与 `verifications.consecutive_holds` 的历史读法同一条：同一份正文，fault /
    签不住 ⇒ 清零；没有轴的行不清零也不计入；clean 且签得住 ⇒ +1。区别只有一个：
    默认只数 `review_call` 为空的行（新形态的行不进这一条复算），并且返回值把
    "这是 legacy"写在 `legacy` / `counted_by` 上。

    `include_calls=True` 是给登记在册的单轮会审那一档用的（`review_scope=
    single_round`）：那几行本来就带 `review_call`（每一趟一个），而那一档的门槛一直是
    "同一份正文尾部连续几行 clean"—— 它按定义不是"同一趟内的 1..need 轮"。

    2026-11-17（业主：E 的过审门槛从三次降成一次）：机械会审的行在尾部复算里
    整组只算 1 轮（多出来的只进 `mechanical_rows` 读数），所以「一次机械审 ×
    三次送审」不会凑成 3 行；那一档的 `need=1` 由单轮会审的两个入口传进来。
    """
    sha = str(proof_sha256 or "").strip().lower()
    out = _out(review_call="", proof_sha256=sha, need=need)
    out.update(checked=True, legacy=True, counted_by=LEGACY_TAIL)
    same_sha = [dict(r) for r in rows
                if row_sha(r) == sha and (include_calls or not row_call(r))]
    out["legacy_rows"] = sum(1 for r in same_sha if not row_call(r))
    run = 0
    counted: list[dict[str, Any]] = []
    mech_counted = False
    for row in same_sha:
        #: 机械会审的行整组只算 1 轮（放在轴分支之前：机械行的轴往往是 clean）。
        if not real_judgment(row):
            out["mechanical_rows"] = int(out.get("mechanical_rows") or 0) + 1
            if not mech_counted:
                run += 1
                counted.append(row)
                mech_counted = True
            continue
        axis = _axis(row)
        if axis == "fault":
            run, counted = 0, []
        elif not axis:
            #: 没查成 / 老行轴读不出来：不清零、也不计入（与 `_hold_runs` 同一条）。
            continue
        elif not _signable(row):
            run, counted = 0, []
        else:
            run += 1
            counted.append(row)
    out["count"] = run
    out["passes"] = [ticket(r) for r in counted[-out["need"]:]]
    out["ok"] = bool(run >= out["need"])
    out["why"] = (why or (
        f"legacy 复算（台账尾部）：同一份正文连续 {run}/{out['need']} 行 clean，"
        f"老行 {out['legacy_rows']} 条没有 `review_call`"
        + (f"、机械会审 {out['mechanical_rows']} 条只算 1 轮"
           if out["mechanical_rows"] else "")
        + " ⇒ 这是历史形态，不是这一趟的轮号"))
    return out


def read_rows(path: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """读一本 jsonl 台账（坏行照实报出，不静默跳过）。"""
    target = Path(str(path))
    if not target.is_file():
        return [], [f"`{target}` 不在盘上"]
    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    #: 行界只有 `\n`（与 `jsonlfile` 同一口径，R10FIX-D1）：台账里的判词文本可能带
    #: U+0085 一类 Unicode 行界，`splitlines()` 会把一行切碎、票数当场数成 0。
    for n, line in enumerate(target.read_text(encoding="utf-8").split("\n"), 1):
        if not line.strip():
            continue
        try:
            one = json.loads(line)
        except (ValueError, TypeError) as exc:
            problems.append(f"第 {n} 行读不出来（{exc}）")
            continue
        if not isinstance(one, dict):
            problems.append(f"第 {n} 行不是一个对象")
            continue
        rows.append(dict(one))
    return rows, problems


def _find_anchor(rows: Sequence[Mapping[str, Any]], vid: str) -> dict[str, Any] | None:
    for row in rows:
        if _text(row, "verification_id") == vid:
            return dict(row)
    return None


def _is_single_round(row: Mapping[str, Any]) -> bool:
    """这一行是不是"登记在册的单轮会审"（穷举型证据那一档，显式登记过）。"""
    return _text(row, "review_scope") == SINGLE_ROUND


def _apply_plan(row: Mapping[str, Any], out: dict[str, Any],
                fallback: Any) -> int:
    """把锚点行上 V 记的计划写进读数，返回这一签该数的门槛。

    2026-12-10（业主：「V 侧根据待审的稿件类型判断该怎么审、审几趟」）：门槛的唯一
    来源是 V 在那一行上记的 `rounds_planned`（`reviewplan.plan_of_row` 的三个来路：
    新行 / `review_scope=single_round` 的历史标记 / 老行 ⇒ 没有计划）。
    行上读得出计划 ⇒ 以它为准（并把 `manuscript_kind` / `review_mode` / `plan_source`
    一起写进读数，让"这一签是哪个通道的"可读）；读不出 ⇒ 用调用方传进来的
    `fallback`（既有行为逐字不变，不是拿 3 猜）。
    """
    plan = reviewplan.plan_of_row(row)
    if not plan.get("checked"):
        return int(fallback)
    rounds = int(plan["rounds_planned"])
    out.update(need=rounds, rounds_planned=rounds,
               manuscript_kind=str(plan.get("manuscript_kind") or ""),
               review_mode=str(plan.get("review_mode") or ""),
               plan_source=str(plan.get("source") or ""))
    return rounds


# ---------------------------------------------------------------- 2026-11-28：同一份正文的时间序
#
# 这一节的计数单位是「同一份正文」= (稿相对路径, 正文 sha)，按 `at` 时间顺序跨
# `review_call` 累计；fault 立即终止。见模块头那段业主逐字。


def _norm_rel(value: Any) -> str:
    """稿相对路径归一（`\\` → `/`、去 `./`）；空串原样。"""
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def manuscript_of(row: Mapping[str, Any]) -> str:
    """这一行的稿相对路径（`manuscript` → `object_path` → `artifact_path`）。

    三个键是同一件事在不同写口的名字（在册行写 `manuscript`，pending 行写
    `object_path`，签文件与夹具可能写 `artifact_path`）。读不出来 ⇒ 空串
    （计数时按"只凭 sha 归属"，见 :func:`count_manuscript_history`）。
    """
    return _norm_rel(row.get("manuscript") or row.get("object_path")
                     or row.get("artifact_path"))


def verifications_root(path: Any) -> Any:
    """从一本台账路径反推工作区根（`<root>/verifications/<…>.jsonl`）。

    找不到 `verifications` 这一层 ⇒ `None`（调用方退回只读那一本台账的旧路）。
    """
    for parent in Path(str(path)).resolve().parents:
        if parent.name == "verifications":
            return parent.parent
    return None


def all_ledger_rows(root: Any) -> tuple[list[tuple[str, int, dict[str, Any]]], list[str]]:
    """读工作区里全部 V 台账（`verifications/*.jsonl` + `verifications/pending/*.jsonl`）。

    为什么必须读全部：fault 可能落在另一本台账里（在册那本记 clean、pending 那本记
    fault 是真机 `ode-cdc` 的形态）。只读锚点那一本 = `ode-cdc` 14:06:04 那一次误签。

    返回 `[(相对路径, 行下标, 行), …]` 与坏行读数（坏行不静默跳过）。
    `verifications/reviews/` 不在射程：那是 review 索引，不是判定行。
    """
    base = Path(str(root or "")) / "verifications"
    files = sorted(base.glob("*.jsonl"))
    pending = base / "pending"
    if pending.is_dir():
        files += sorted(pending.glob("*.jsonl"))
    out: list[tuple[str, int, dict[str, Any]]] = []
    problems: list[str] = []
    for path in files:
        rows, bad = read_rows(path)
        problems += [f"{path.name}：{one}" for one in bad]
        rel = str(path.relative_to(Path(str(root)))).replace("\\", "/")
        for index, row in enumerate(rows):
            out.append((rel, index, row))
    return out, problems


def _row_at(row: Mapping[str, Any]) -> str:
    return _text(row, "at")


def _fault_reading(source: str, row: Mapping[str, Any]) -> dict[str, Any]:
    """把终止计数的那一条 fault 记成可读的一格（文件 / 时刻 / 行号 / 要改的那一步 / findings）。

    这就是"把这一轮的 finding 交回作者"的材料：发签被拦时 `vsigns.issue` 与
    `Secretary.decide_sign_issuance` 原样把它放进拒信，不另造通道。
    """
    findings = row.get("findings")
    if isinstance(findings, list):
        got_findings = [dict(one) for one in findings if isinstance(one, Mapping)][:3]
        count = len(findings)
    else:
        got_findings = []
        try:
            count = int(findings or 0)
        except (TypeError, ValueError):
            count = 0
    judge = row.get("secretary_judge")
    judge = dict(judge) if isinstance(judge, Mapping) else {}
    return {
        "ledger": f"{source}#{_text(row, 'verification_id')}",
        "path": source,
        "verification_id": _text(row, "verification_id"),
        "at": _row_at(row),
        "review_call": row_call(row),
        "review_pass": row.get("review_pass"),
        "statement_id": _text(row, "statement_id") or _text(row, "stmt_id"),
        "manuscript": manuscript_of(row),
        "proof_sha256": row_sha(row),
        "defect_step": row.get("defect_step"),
        "defect_scope": judge.get("defect_scope") or "",
        "fault_kind": judge.get("fault_kind") or "",
        "fault_cause": judge.get("fault_cause") or "",
        "findings": count,
        "finding_rows": got_findings,
        "quote": _text(row, "quote"),
        "why": _text(row, "why"),
        "axis": _axis(row),
    }


def count_manuscript_history(root: Any, *, manuscript: Any, proof_sha256: Any,
                             need: Any, until: Any = "",
                             anchor_vid: Any = "") -> dict[str, Any]:
    """同一份正文的连续 clean 轮数（2026-11-28 业主裁定的唯一决定口）。

    ## 计数规则（每条都能单独钉住）

    - 单位 =（稿相对路径, 正文 sha）：只取 `proof_sha256` 逐字相同、且稿路径相同
      （或该行根本没写稿路径）的行；不同稿路径即使正文 sha 相同也不算同一份；
    - 按 `at` 时间顺序跨 `review_call` 累计（改前按 `review_call` 分组，别的
      `review_call` 里的 fault 不进分组 —— 那正是这次要修的洞）；
    - 每一轮的 clean / fault 只取自秘书分析后的断言（`secretary_judge.axis`）；
    - fault ⇒ 立即终止：`count=0`、`ok=False`、`fault` 记下文件 / 时刻 / 行号 /
      `defect_step` / findings（打回材料）；终止之后不再数；
    - 读不到（unknown：有那一格但 `checked=False` / 轴读不出来，或没有那一格）⇒
      不算 clean，并打断连续（`count` 归零）；它不加一票，也不冒充 fault；
    - clean 但这一行自己签不住（未解决 error / 引用挡签）⇒ 终止（`not_signable`）；
    - 同一 `review_call` 的同一 `review_pass` 重放不增加（`replayed` 记条数）；
    - 同一 `review_call` 里出现机械会审（:func:`mechanical_judgment`）⇒ 那一组
      最多算 1 轮（只作读数，F / B 的 need=3 永远数不满）；
    - 老形态（没有 `review_call`）的行只进 `legacy_rows` 读数，不进这里的计数
      （历史行不许静默等价成新签，见模块头「老数据」）。
    - `until` 非空 ⇒ 只看到那一刻为止（发签时的锚点行 `at`）：之后的 fault 不算
      "发签前出现过"，本模块也不新增签失效 / 撤销通道。
    """
    sha = str(proof_sha256 or "").strip().lower()
    unit = _norm_rel(manuscript)
    until_text = str(until or "").strip()
    out = _out(review_call="", proof_sha256=sha, need=need)
    out.update(checked=False, decided_by=DECIDED_BY, count_unit=COUNT_UNIT,
               counted_by=COUNTED_BY, unit_manuscript=unit)
    rows, problems = all_ledger_rows(root)
    if problems:
        out["why"] = ("台账读不出来 ⇒ 这一签的计数没查成（不是「0 次」，也不是「够」）："
                      + "；".join(problems[:3]))
        return out
    picked: list[tuple[str, str, int, dict[str, Any]]] = []
    for source, index, row in rows:
        if row_sha(row) != sha:
            continue
        if not row_call(row):
            out["legacy_rows"] = int(out.get("legacy_rows") or 0) + 1
            continue
        path = manuscript_of(row)
        if not path:
            out["unattributed_rows"] = int(out.get("unattributed_rows") or 0) + 1
        elif unit and path != unit:
            # 另一份稿（尽管正文 sha 相同）：不是同一个计数单位。
            continue
        at_text = _row_at(row)
        if until_text and at_text and at_text > until_text:
            continue
        picked.append((at_text or "~", source, index, row))
    picked.sort(key=lambda one: (one[0], one[1], one[2]))
    out["checked"] = True
    count = 0
    counted: list[dict[str, Any]] = []
    calls: list[str] = []
    seen_passes: set[tuple[str, int]] = set()
    mechanical_calls: set[str] = set()
    counted_mechanical: set[str] = set()
    for _at, source, _index, row in picked:
        call = row_call(row)
        if mechanical_judgment(row):
            out["mechanical_rows"] = int(out.get("mechanical_rows") or 0) + 1
            mechanical_calls.add(call)
        pass_no = row_pass(row)
        if call in mechanical_calls:
            # 整组只算 1 轮（确定性的同一份判词复制成多行不构成多轮）。
            if call in counted_mechanical:
                out["replayed"] = int(out.get("replayed") or 0) + 1
                continue
            counted_mechanical.add(call)
        elif pass_no >= 1:
            key = (call, pass_no)
            if key in seen_passes:
                out["replayed"] = int(out.get("replayed") or 0) + 1
                continue
            seen_passes.add(key)
        axis = _axis(row)
        if axis == "fault":
            if not fault_stands(row):
                # 程序性 / 文风 fault：不是对正文的否定 ⇒ 打断这一串 clean，但不永久拦住
                # （既有出路：同一份正文原样再送，新的一趟从 0 起算）。只作读数。
                count = 0
                out["passes"] = []
                out["non_standing_faults"] = int(
                    out.get("non_standing_faults") or 0) + 1
                out["non_standing_note"] = (
                    f"`{source}#{_text(row, 'verification_id')}` 是"
                    f"{str((row.get('secretary_judge') or {}).get('fault_kind') or '') or '旧行'}"
                    " fault（程序性 / 文风）：不是对正文的判定 ⇒ 打断连续、不永久拦住")
                continue
            out["count"] = 0
            out["passes"] = []
            out["clean_before_fault"] = count
            out["faults"] = 1
            out["fault"] = _fault_reading(source, row)
            out["terminated"] = "fault"
            out["ok"] = False
            out["why"] = (
                f"秘书断言终止计数：同一份正文在发签之前已经被判过「有毛病」"
                f"（`{source}#{_text(row, 'verification_id')}` @ {_row_at(row) or '（没记时刻）'}"
                f"，defect_step={row.get('defect_step')}）⇒ streak 归零、不发签，"
                "把这一轮的 finding 交回作者（打回）；改稿换正文 sha 之后重新起算")
            out["crossed_calls"] = len(set(calls))
            out["calls"] = list(dict.fromkeys(calls))
            return out
        if axis != "clean":
            # 读不到 ⇒ 不算 clean，并打断连续（三态不许折平）。
            count = 0
            out["unknown_rows_note"] = (f"`{source}#{_text(row, 'verification_id')}` "
                                        "读不到秘书断言（unknown）：不算 clean")
            out["unknown_rows"] = int(out.get("unknown_rows") or 0) + 1
            continue
        if not _signable(row):
            out["count"] = count
            out["passes"] = [ticket(one) for one in counted]
            out["terminated"] = "not_signable"
            out["why"] = (f"`{source}#{_text(row, 'verification_id')}` 的秘书断言是 clean，"
                          "但这一行自己签不住（未解决 error / 引用挡签）⇒ 连续终止")
            out["crossed_calls"] = len(set(calls))
            out["calls"] = list(dict.fromkeys(calls))
            return out
        count += 1
        counted.append(row)
        calls.append(call)
    out["count"] = count
    out["ok"] = bool(count >= out["need"])
    out["crossed_calls"] = len(set(calls))
    out["calls"] = list(dict.fromkeys(calls))
    out["passes"] = [ticket(one) for one in counted[-out["need"]:]] if counted else []
    anchor_key = None
    for at_text, source, index, row in picked:
        if _text(row, "verification_id") == str(anchor_vid or ""):
            anchor_key = (at_text, source, index)
            break
    out["anchor_is_last"] = (anchor_key is None or anchor_key == max(
        ((one[0], one[1], one[2]) for one in picked), default=anchor_key))
    if not out["terminated"]:
        out["terminated"] = "" if out["ok"] else "short"
        out["why"] = (
            f"秘书断言累计：同一份正文（`{unit or '（没记稿路径）'}` / {sha[:12]}…）"
            f"按时间跨送审连续 clean {count}/{out['need']} 轮"
            f"（跨 {out['crossed_calls']} 个 review_call；同号重放 {out['replayed']} 条不计；"
            f"老行 {out['legacy_rows']} 条不进这一组）"
            + ("，已达门槛" if out["ok"]
               else "⇒ 不够发签：读不到的那几轮不算 clean"))
    return out


def fault_before(root: Any, *, manuscript: Any, proof_sha256: Any,
                 until: Any = "") -> dict[str, Any]:
    """同一份正文在 `until` 之前有没有任一 fault（只读；空 dict = 没有 / 没读成）。

    给 legacy 那两档（没有 `review_call` / 登记在册的单轮会审）补一条与新时代同口径的
    闸：老形态仍按老办法数 clean，但"发签前出现过 fault"在任何形态下都必须拦住。
    """
    got = count_manuscript_history(root, manuscript=manuscript, proof_sha256=proof_sha256,
                                   need=1, until=until)
    return dict(got.get("fault") or {})



def count_ledger_file(path: Any, *, anchor_vid: Any, proof_sha256: Any,
                      need: Any) -> dict[str, Any]:
    """从一本台账现数这一签够不够（`vsigns.issue` 的唯一门槛来源）。

    三种形态各走各的路，但都在返回值上写清是哪一种：

    | 锚点那一行 | 走哪条 | `counted_by` |
    |---|---|---|
    | 带 `review_call` | :func:`count_manuscript_history`（同一份正文、按时间跨送审；fault 立即终止） | `sign_counting`（另带 `decided_by=secretary_judge`） |
    | 带 `review_scope="single_round"` | :func:`legacy_tail`（登记在册的单轮会审） | `legacy:single_round_review` |
    | 没有 `review_call` | :func:`legacy_tail`（历史形态；另有 fault 扫描） | `legacy:ledger_tail` |

    台账读不出来 / 锚点行不在 ⇒ `checked=False`（"没查成"不是"0 次"，也不是"够"）。
    """
    sha = str(proof_sha256 or "").strip().lower()
    vid = str(anchor_vid or "").strip()
    out = _out(review_call="", proof_sha256=sha, need=need)
    rows, problems = read_rows(path)
    if problems:
        out["why"] = ("台账读不出来 ⇒ 这一签的计数没查成（不是「0 次」，也不是「够」）："
                      + "；".join(problems[:3]))
        return out
    anchor = _find_anchor(rows, vid)
    if anchor is None:
        out["why"] = f"台账里没有锚点那一行 `{vid}` ⇒ 这一签的计数没查成"
        return out
    out["review_call"] = row_call(anchor)
    #: 锚点那一行自己的身份（`review_pass` / `review_call`）：写签前核它是不是这一份
    #: 正文的最后一条断言（时间序，见 `count_manuscript_history`）。
    out["anchor_pass"] = row_pass(anchor)
    out["anchor_call"] = row_call(anchor)
    # ---- 2026-12-10（业主：「V 侧根据待审的稿件类型判断该怎么审、审几趟」）---------
    #
    # 门槛取"V 在锚点那一行上记的计划"（`reviewplan.plan_of_row`），不取调用方手
    # 里那个外层常数。老行没有计划格 ⇒ 照旧用调用方传进来的 `need`（既有行为逐字
    # 不变）；计划在 ⇒ 以计划为准（E 的 1 趟、证明稿的 3 趟都由 V 那一行说了算）。
    need = _apply_plan(anchor, out, need)
    _meta = {k: out[k] for k in ("rounds_planned", "manuscript_kind",
                                 "review_mode", "plan_source") if k in out}

    def _with_plan(read: dict[str, Any]) -> dict[str, Any]:
        """把"这一签是哪个通道的"三格带到每一种返回形态上（不丢计划读数）。"""
        if _meta:
            read.update(_meta)
        return read

    root = verifications_root(path)
    if _is_single_round(anchor):
        #: 2026-11-17（业主）：E 这一档的过审门槛是 1（实验侧报告不承重，承重的是
        #: 程序）—— 单轮会审按 `EXHAUSTION_SIGN_STREAK_NEED` 数，不拿 F/B 的 3 去卡它。
        got = legacy_tail(rows, proof_sha256=sha,
                          need=int(need),
                          include_calls=True, why=(
            f"legacy 复算（登记在册的单轮会审）：`{vid}` 那一趟只有一行"
            f"（`review_scope={SINGLE_ROUND}`）⇒ 这是「一次会审」；E 的过审门槛是 1"
            "（业主 2026-11-17：实验侧报告不承重，承重的是程序）"))
        got["counted_by"] = LEGACY_SINGLE_ROUND
        got["terminated"] = "single_round"
        got["review_call"] = out["review_call"]
        return _with_plan(got)
    if not out["review_call"]:
        got = legacy_tail(rows, proof_sha256=sha, need=need)
        if root is not None:
            #: 2026-11-28：老形态仍按尾部数 clean，但"发签前出现过 fault"照样拦住。
            fault = fault_before(root, manuscript=manuscript_of(anchor),
                                 proof_sha256=sha, until=_row_at(anchor))
            if fault:
                got.update(count=0, ok=False, terminated="fault", fault=fault,
                           why=("同一份正文在发签之前已经被判过「有毛病」（"
                                f"`{fault.get('ledger')}` @ {fault.get('at')}）"
                                "⇒ 不发签，把 finding 交回作者"))
        return _with_plan(got)
    #: 2026-11-28（业主裁定）：决定口 = 同一份正文按时间跨送审累计的秘书断言；
    #: `count_rows` 退为「这一趟自己的读数」（`review_call_count` 那一格）。
    call_readout = count_rows(rows, review_call=out["review_call"],
                              proof_sha256=sha, need=need)
    if root is not None:
        got = count_manuscript_history(
            root, manuscript=manuscript_of(anchor), proof_sha256=sha, need=need,
            until=_row_at(anchor), anchor_vid=vid)
        if got.get("checked"):
            got["review_call_count"] = dict(call_readout)
            got["anchor_pass"] = out["anchor_pass"]
            got["anchor_call"] = out["anchor_call"]
            got["review_call"] = out["review_call"]
            return _with_plan(got)
        #: 读不出来 ⇒ 没查成（不是退回旧口径）。
        return _with_plan(got)
    #: 反推不到工作区根（夹具只给了一本台账）：保留改前那一档，读数显式标出来。
    got = call_readout
    got["anchor_pass"] = out["anchor_pass"]
    got["anchor_call"] = out["anchor_call"]
    got["count_unit"] = ""
    got["why"] = (str(got.get("why") or "") + "（只读到这一本台账："
                  "反推不到工作区根，按这一趟的读数作数）")
    return _with_plan(got)


def count_registered(root: Any, *, statement_id: Any, proof_no: Any,
                     proof_sha256: Any, review_call: Any = "",
                     need: Any) -> dict[str, Any]:
    """在册台账（`verifications/<命题号>.jsonl`）里这一签的计数（`#proof_no` 分组）。

    `review_call` 没给 ⇒ 从"这一份证明的最后一行"读（调用方手里通常就是刚落的
    那一行）。没有 `review_call` 的老行 ⇒ :func:`legacy_tail`（显式 legacy）。

    2026-11-28（业主裁定）：新形态不再按 `review_call` 分组 —— 委托
    :func:`count_manuscript_history` 读全部台账（含 `pending/`），单位是同一份
    正文、按时间跨送审累计；fault 立即终止。`count_rows` 只作这一趟的读数
    （`review_call_count`）。在册台账里没有这一份的行时，用同一本台账里最后一行
    的稿路径 / 时刻作锚。
    """
    from . import verifications as _VR

    sid = str(statement_id or "").strip()
    sha = str(proof_sha256 or "").strip().lower()
    out = _out(review_call=str(review_call or ""), proof_sha256=sha, need=need)
    try:
        no = int(proof_no or 1)
        path = _VR.verification_ledger_path(root, sid)
    except (TypeError, ValueError, _VR.VerificationError) as exc:
        out["why"] = f"台账读不出来（{type(exc).__name__}: {exc}）⇒ 这一签的计数没查成"
        return out
    rows, problems = read_rows(path)
    if problems:
        out["why"] = ("台账读不出来 ⇒ 这一签的计数没查成（不是「0 次」）："
                      + "；".join(problems[:3]))
        return out
    mine = [r for r in rows if _VR.proof_no_of(r) == no]
    out["legacy_rows"] = sum(1 for r in mine if not row_call(r))
    # ---- 2026-12-10（业主：「V 按稿件类型决定怎么审、审几趟」）--------------------
    #
    # 门槛取这一签自己那一行上 V 记的计划（`reviewplan.plan_of_row`）：新行读
    # `rounds_planned`，历史 `review_scope=single_round` 的行按穷举档（1 趟），
    # 两样都没有的老行才用调用方传进来的 `need`（既有行为）。
    need = _apply_plan(mine[-1] if mine else {}, out, need)
    _meta = {k: out[k] for k in ("rounds_planned", "manuscript_kind",
                                 "review_mode", "plan_source") if k in out}

    def _with_plan(read: dict[str, Any]) -> dict[str, Any]:
        if _meta:
            read.update(_meta)
        return read

    call = str(review_call or "").strip()
    if not call and mine:
        call = row_call(mine[-1])
    if not call:
        if mine and _is_single_round(mine[-1]):
            got = legacy_tail(mine, proof_sha256=sha,
                              need=int(need),
                              include_calls=True, why=(
                f"legacy 复算（登记在册的单轮会审）：`{sid}#p{no}` 只有一行"
                f"（`review_scope={SINGLE_ROUND}`）⇒ 一次会审；E 的过审门槛是 1"
                "（业主 2026-11-17：实验侧报告不承重，承重的是程序）"))
            got["counted_by"] = LEGACY_SINGLE_ROUND
            got["terminated"] = "single_round"
            return _with_plan(got)
        return _with_plan(legacy_tail(mine, proof_sha256=sha, need=need))
    if mine and _is_single_round(mine[-1]):
        got = legacy_tail(mine, proof_sha256=sha,
                          need=int(need),
                          include_calls=True, why=(
            f"legacy 复算（登记在册的单轮会审）：`{sid}#p{no}` 那一趟只有一行"
            f"（`review_scope={SINGLE_ROUND}`）⇒ 一次会审；E 的过审门槛是 1"
            "（业主 2026-11-17：实验侧报告不承重，承重的是程序）"))
        got["counted_by"] = LEGACY_SINGLE_ROUND
        got["terminated"] = "single_round"
        got["review_call"] = call
        return _with_plan(got)
    anchor = next((r for r in reversed(mine) if row_sha(r) == sha), None)
    if anchor is None:
        anchor = mine[-1] if mine else {}
    call_readout = count_rows(mine, review_call=call, proof_sha256=sha, need=need)
    got = count_manuscript_history(
        root, manuscript=manuscript_of(anchor), proof_sha256=sha, need=need,
        until=_row_at(anchor) if anchor else "",
        anchor_vid=_text(anchor, "verification_id") if anchor else "")
    if got.get("checked"):
        got["review_call_count"] = dict(call_readout)
        got["anchor_pass"] = row_pass(anchor) if anchor else 0
        got["anchor_call"] = call
        got["review_call"] = call
        return _with_plan(got)
    return _with_plan(got)

# 送审轮数读数（实现在 sign_rounds.py；入口按名字回引，公开面不变）。
from .sign_rounds import submission_rounds  # noqa: F401,E402
