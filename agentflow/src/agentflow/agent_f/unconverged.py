# -*- coding: utf-8 -*-
"""同一份正文被反复送审：读数与受控停机（从 `agent_f/step.py` 搬出）。

为什么单独成文件：`step.py` 顶在 800 行软基线上（业主口径：不许抬体量软基线）⇒
把这三件搬出来：从计划台账找现行稿、把这一轮的送审读数落进 history、以及
"超过门槛仍没签 ⇒ stalled + 请人裁定"。

判据（`tests/test_the_review_round_is_counted.py`）：

- 第 N 次送审必须数得出来、留得下来（`review_rounds` 进 history 与返回值）；
- 同一份正文送审超过 `verifications.SIGN_STREAK_NEED` 次、稿还没签 ⇒ 受控停机；
- 摘掉计数 ⇒ 停机不再发生（反真空）。
"""
from __future__ import annotations

from typing import Any, Mapping

from .. import verifications as _VR
from ._support import _budget_left, _history_round


def review_rounds(step: Any, row: Mapping[str, Any]) -> dict:
    """这一条计划的现行稿（稿路径 + 正文 sha）已经被送审过几次、每轮什么性质。

    纯读：计数实现只有 :func:`sign_counting.submission_rounds` 一处。这里只负责
    从计划台账的 history 里找出"现行稿是哪一份、正文 sha 是哪一个"（最近一轮落了
    `manuscript_path` / `proof_sha256` 的那一行）。

    读不到（history 里没有稿路径或 sha）⇒ `checked=False` 与 `why`：
    "不知道"不是"0 次送审"。
    """
    path = ""
    sha = ""
    for h in reversed(list(row.get("history") or [])):
        if not isinstance(h, Mapping):
            continue
        if not path:
            path = str(h.get("manuscript_path") or "")
        if not sha:
            sha = str(h.get("proof_sha256") or "")
        if path and sha:
            break
    if not path or not sha:
        return {"checked": False, "submissions": None, "rounds": None,
                "items": [], "kinds": {},
                "why": "计划台账里没有现行稿的路径/正文 sha ⇒ 读不出这是第几次送审"}
    from .. import sign_counting as _SC

    root = (step.cfg.get("workspace_root")
            or getattr(step.store, "root", "") or ".")
    return _SC.submission_rounds(root, manuscript=path, proof_sha256=sha)


def stamp_round_reading(step: Any, history_row: dict, history: list) -> None:
    """把这一轮送审的读数落进这一行 history（返回值那一侧由调用方抄同一格）。"""
    history_row["review_rounds"] = review_rounds(step, {"history": history})


def stop_unconverged(step: Any, row: dict, *, base_row: Mapping[str, Any],
                     budget: Mapping[str, Any], rounds: int,
                     reading: Mapping[str, Any], gate: Any,
                     subgoals: list, history: list,
                     review_rounds: Mapping[str, Any]) -> dict | None:
    """同一份正文送审超过门槛、稿还没签 ⇒ 写 stalled 并交出 best_partial。

    返回 None = 这一条不成立（门槛没到 / 稿已签 / 读数没查成），调用方照常推进。
    返回 dict = 这一趟的收工读数（`action="stop"`、`unconverged=True`）。

    门槛不另造常数：`verifications.SIGN_STREAK_NEED` 就是发签要的连续 clean 轮数
    （2026-12-05 起可经 `settings.sign_streak_need` 设成 1/2/3）。
    """
    need = int(_VR.SIGN_STREAK_NEED)
    if need <= 0 or not review_rounds.get("checked"):
        return None
    n = int(review_rounds.get("submissions") or 0)
    if n <= need:
        return None
    if gate is None:
        gate = step._finish_gate(row)
    if gate.get("finished"):
        return None
    detail = (
        f"同一份稿（{review_rounds.get('manuscript')}，正文 sha "
        f"{str(review_rounds.get('proof_sha256') or '')[:12]}…）"
        f"已经送审 {n} 次仍未拿签（门槛 {need} 次）⇒ {n} 轮未收敛，"
        "请人裁定：换路线 / 拆引理 / 减弱断言 / 明确放弃，"
        "或由人确认继续送。逐轮性质："
        f"{review_rounds.get('kinds') or '（没有轮）'}"
    )
    row["status"] = "stalled"
    row["best_partial"] = (
        f"[未收敛] {detail}\n" + step._compose_best_partial(subgoals, rounds))
    hist_cap = int(budget.get("max_rounds", 0)) * max(1, len(subgoals) or 1) + 1
    if len(history) + 1 <= hist_cap:
        history.append({
            "round": _history_round(rounds + 1, history),
            "sid": None,
            "action": "stop",
            "outcome": "no_change",
            "detail": detail,
            "evidence": [],
            "at": step._stamp(),
            "review_rounds": dict(review_rounds),
        })
        row["history"] = history
    row["updated_at"] = step._stamp()
    step._write_plan(row, base=base_row, note="f.step:unconverged")
    step._log(f"plan {row.get('plan_id')} 同一份正文送审 {n} 次未收敛 ⇒ 受控停机")
    out = step._close_reading({
        "plan_id": row.get("plan_id"),
        "round": rounds,
        "sid": None,
        "action": "stop",
        "outcome": "no_change",
        "status": "stalled",
        "budget_left": _budget_left(budget, rounds),
        "budget_known": reading["status"] == "known",
        "budget_reading": reading,
        "best_partial": row["best_partial"],
        "reason": detail,
        "review_rounds": dict(review_rounds),
        "unconverged": True,
    }, row)
    out["finish_gate"] = dict(gate)
    return out
