# -*- coding: utf-8 -*-
"""审稿验收的「成本上限」实现半（`reviewaccept.py` 拆出）。

2026-12-01（SPLIT4）：`reviewaccept.py` 到 843 行，越过 800 行软基线（业主铁律：
体量基线一格不许抬 ⇒ 只能拆）。把成本那一族整块搬到本模块：会话事件里的花销读数
`_session_spend_usd` 与上限判据 `_c_cost` —— 两个函数连同它们的判据、三态口径与
注释逐字未动；宿主末尾按名字回引，`reviewaccept._c_cost` /
`reviewaccept._session_spend_usd` 仍取得到（`check_review` 的调用点一个字没改）。

口径与宿主同一份：跨模块引用放在文件末尾（宿主 import 本模块也在末尾）——
这样「宿主先被导入」与「本模块先被导入」两种次序都解得开。
"""

from __future__ import annotations

from typing import Any


def _session_spend_usd(session_root: Any, sid: str | None) -> tuple[float | None, int, int]:
    """会话事件里这一趟的花销：返回 `(合计 usd, 算不出价钱的调用数, llm_call 条数)`。

    `None` 的合计 = 「没查成」（没有会话根 / 没有 sid / 读不出来），不是"花了零"。

    ## 为什么本判据需要第二个数源

    `within_cost_cap` 原先只读 `usage_ledger`。而 `run-agent` 这条路
    「一次调用都没往账本里记过」：会话事件里有花销、账本是零 —— 于是这一格
    报"没超上限"，而真花销可能是上限的几倍。钱一直都在会话事件的
    `llm_call.usd` 里，所以判据必须两头都看：账本说多少、这一趟实际花了多少。

    ## 同一 idem_key 的重复调用不计（2026-12-16，真机读数）

    写侧给每条 `llm_call` 都带了 `ledger`（`llmseam._land` 落，见
    `llmseam._charge_ledger`）：真正新落账的调用 `reason="charged"`；同一
    `idem_key` 早已记过、本次没有新落账的调用 `reason="duplicate"`
    （`tokenmeter.charge_once` 判重那一支）。两者都带着这次调用的 `usd`，
    所以「把全部 llm_call 的 usd 加起来」会把重复调用当成新花销：真机 836 条
    里 819 条 charged 合计 2.407238 与账本逐位相等，17 条 duplicate 合计
    0.100953 是同一笔的重复，全加就得 2.508191，凭空多出 0.100953。
    因此这里按 `ledger.idem_key` 去重（同一键只算第一次），并直接跳过
    `ledger.reason == "duplicate"` 的条目（它的钱已经记在账本既有行上）。

    注意：这不是「只算 charged」。`ledger.reason` 为 `no_meter` /
    `charge_lost` / `charge_pending` 的调用是 `charged=False` 的真没新落账，
    它们的 `usd` 仍要计进会话花销 —— 否则"漏记"会被这一格放行。
    """
    if session_root is None or sid is None:
        return None, 0, 0
    from . import sessions as SS

    events, _problems = SS.read_session(session_root, sid=sid)
    total = 0.0
    unknown = 0
    calls = 0
    seen_keys: set[str] = set()
    for e in events:
        if str(e.get("kind") or "") != "llm_call":
            continue
        calls += 1
        ledger = e.get("ledger")
        ledger = ledger if isinstance(ledger, dict) else {}
        idem_key = str(ledger.get("idem_key") or "").strip()
        if str(ledger.get("reason") or "") == "duplicate" or (
                idem_key and idem_key in seen_keys):
            continue
        if idem_key:
            seen_keys.add(idem_key)
        usd = e.get("usd")
        if usd is None:
            unknown += 1
        else:
            total += float(usd or 0.0)
    return round(total, 6), unknown, calls


def _c_cost(acc: ReviewAcceptance, store: Any, cap_usd: float | None, *,
            session_root: Any = None, sid: str | None = None) -> None:
    """④ 成本上限：账本合计与会话事件两头看，取「看得见的最大花销」判上限。

 这一条此前有一个盲区（写在读数里，不是藏起来）：
    `tokenmeter._row_for` 永远写 `round(c.usd_total, 6)`（一个 float），
    而"这次调用算不出花销"这件事记在 spend 的 `unknown_usd_calls` 里、
    不进账本行 ⇒ 一次算不出价钱的调用在账本上看起来就是零元。
    所以本判据只能说"账本上的合计没超上限"，说不出"这一轮没有漏记的花销"。
    补法：把 `unknown_usd_calls` 也落进账本（或给它一列），或者让 `usage_ledger`
    允许 `usd=None` 这一档 —— 两者都要动 `schema.py`/`tokenmeter.py`，留给人裁。

  处置（这一轮没有动 `schema.py`，理由如下）：
    真正被撞破的不是"算不出价钱"这一档，而是「账本整条路没记账」
    （`LlmSeam` 根本没有 meter ⇒ 30 次调用 0 行）。修法是把缝接上账本
    （`llmseam.LlmSeam.meter`），于是账本对新运行不再说谎；
    而为了让"任何一条忘了记账的路"都能被抓住，这里加上第三个读数：
    会话事件里的花销。三条口径：
      ① 上限判据用 `max(账本, 会话)` —— 保守，绝不按小的那个放行；
      ② 会话里花得比账本多 ⇒ 「fail」（"账本没跟上这一趟"，处置是修记账，不是改上限）；
      ③ 会话里有算不出价钱的调用 ⇒ 「unknown」（说不清花了多少，不是通过）。
    为什么不给 `usage_ledger.usd` 加 `None` 档：每一个读者都写着
    `float(r.get("usd") or 0.0)` —— 加一个 `None` 只会多出一条「新的」静默零路径，
    而不是消掉旧的。所以"算不出来"留在 `note` 里（写入方如实写），
    由这条判据判成 `unknown`。这一条要动 `schema.py`（FC-27），不动。
    """
    if store is None:
        acc.criteria["within_cost_cap"] = "unknown"
        acc.details["within_cost_cap"] = "没有 store ⇒ 没查成"
        return
    rows = store.rows("usage_ledger")
    total = sum(float(r.get("usd") or 0.0) for r in rows)
    seen, unpriced, calls = _session_spend_usd(session_root, sid)
    # ---- 2026-12-01（R12）：上限不再只看调用方传没传 ---------------------------
    #
    # 现场：真机 paper-rewrite-2 04:06 那次 `review_acceptance.cost={"cap_usd": null}`
    # ⇒ 这一格记 unknown（"没给成本上限"），而同一份收工读数的
    # `readings.acceptance.budget` 里写着 `usd: 20.0`（`budget.json`，03:16 由 cli 写入）。
    # 业主口径：预算寄存器里有，就该现读。口径只有一处（`budget.cost_cap_reading`）：
    # 入参优先；没传 ⇒ 现读寄存器；寄存器也没有 / 读不懂 ⇒ 才是 unknown。
    from . import budget as _BUDGET

    cap_reading = _BUDGET.cost_cap_reading(getattr(store, "root", "") or "", cap_usd)
    eff_cap = cap_reading.get("cap_usd")
    acc.readings["cost"] = {"rows": len(rows), "usd": round(total, 6),
                            "cap_usd": eff_cap,
                            "cap_source": str(cap_reading.get("source") or ""),
                            "cap_checked": bool(cap_reading.get("checked")),
                            "cap_why": str(cap_reading.get("why") or ""),
                            "cap_given": cap_usd,
                            "session_usd": seen, "session_calls": calls,
                            "session_dedup": "按 ledger.idem_key 去重；"
                                             "ledger.reason=duplicate（同键已记过、"
                                             "本次没有新落账）不计入 session_usd",
                            "unpriced_calls": unpriced,
                            "blind_spot": "账本行永远是 float（`usd_total`）⇒ "
                                          "「这次调用算不出花销」在账本上看不见"
                                          "（它在 spend 的 unknown_usd_calls 里）"}
    if eff_cap is None:
        # 「没给上限 / 寄存器里也没有」是调用方那一侧的缺口，不是"读不成"：
        # 它不折成通过（`passed` 仍为假），但也不该把整份交付判成 unknown ——
        # 收工门按 `unknown_kind="input"` 只列交付风险（见 `closing.check_closing`）。
        acc._unknown(
            "within_cost_cap",
            f"{cap_reading.get('why') or '成本上限读不到'}（不是通过）",
            kind="input")
        return
    cap_usd = float(eff_cap)
    spent = max(total, float(seen or 0.0))
    if spent > float(cap_usd):
        acc.criteria["within_cost_cap"] = "fail"
        acc.details["within_cost_cap"] = (
            f"花了 {spent:.6f} > 上限 {float(cap_usd):.6f}"
            f"（账本 {total:.6f} / 会话事件 {seen if seen is not None else '没查成'}）")
    elif unpriced:
        acc.criteria["within_cost_cap"] = "unknown"
        acc.details["within_cost_cap"] = (
            f"会话里有 {unpriced} 次调用算不出价钱（价格表不可用）⇒ "
            f"「花了多少」说不清，这一格不是通过（账本合计 {total:.6f}）")
    elif seen is not None and float(seen) > total + 1e-9:
        acc.criteria["within_cost_cap"] = "fail"
        acc.details["within_cost_cap"] = (
            f"账本没跟上这一趟：账本合计 {total:.6f} < 会话事件里的花销 {float(seen):.6f}"
            f"（{calls} 次调用；同一 idem_key 的 duplicate 不含在内）"
            "⇒ 有调用没记账。处置是修记账那条路"
            "（`llmseam.LlmSeam.meter` / 调用点的 meter 接线），不是改成本上限")
    else:
        acc.criteria["within_cost_cap"] = "pass"

# 跨模块引用放在文件末尾：宿主在末尾 import 本模块的名字，本模块在末尾回引宿主的
# 类型（只用于注解解析；函数体不依赖宿主 —— `acc` 是鸭子类型）。
from .reviewaccept import ReviewAcceptance  # noqa: F401 — 注解解析用
