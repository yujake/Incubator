# -*- coding: utf-8 -*-
"""产物归属的唯一入口：一件事归哪个实例，只认绝对编码，名字只作展示。

业主口径（2026-12-09，逐字）：「凡是要识别产物归属哪个实例的地方都要用绝对编码」。

## 为什么另起一个口子

改前「这一份东西归谁」散在七处、各用各的键：
`runs/manuscript-claims.json` 的 `owner`（actor 字符串）、`ARTIFACTS.jsonl` 的
`producer`（角色桶）、`tasks.artifacts` 的 `mss:` 记号（扫到哪份签就记哪份）、
`statements.proof_authors`（角色名）、`bits.evidence.reviewed_by`（verifier 名）、
`experiments` 的 `owner_instance`（名册名）、`documents` / `dependencies` 的
`created_by`（actor）。同一个现场在七个角色眼里可以是七个人 —— 两个父各自名下的
第二个 F 都叫 `F2`，actor 逐字相同，只有台账号分得开（真机读数：
`temp/probe-duplicate-reviewer/REPORT.md`）。

本模块不另造身份源：它只把 `identity.absolute_identity()` 的读数收成一格
（`code`），并把「读一行 / 读一份登记」翻成同一个形状。判定两条 task 是不是同一条
一律走 `identity.same_task()`（本模块的 :func:`same` 只是转发，不写第二套）。

## 三态（不许折平）

- `checked=True, code="t-000123"`：读到了绝对编码；
- `checked=True, code=""`：查过了、这一格没有绝对编码（老行 / 直调 / 手写产物）——
  它不等于「不属于任何人」，也不许拿名册名 / actor 兜底；
- `checked=False`：这一格没查成（行读不出来 / 身份入口坏了）。

## 反驳真空（判据的靶子）

把 :func:`row_cells` 的 `CODE_KEYS` 扩成「先看 `instance` / `owner_instance` 这些
展示格」⇒ 同名 actor 的两条 task 又互认，`tests/test_ownership_codes_are_absolute.py`
的 b 条必红。名字永远不在 `CODE_KEYS` 里，这是本模块唯一的硬约束。
"""
from __future__ import annotations

from typing import Any, Mapping

from . import identity as _ID

#: 一行上「绝对编码」可能住的那几格（按优先级）。
#:
#: 2026-12-10 业主口径：「口径中所有说绝对编码的地方都不是任务号，而应该是实例级
#: 绝对编码」。所以这里只收实例级编码格：`instance_code`（本版唯一写格）以及
#: 各表将来可能分开记的 `*_instance_code`。
#:
#: 旧的动作级格（`created_by_task` / `owner_task` / `task_id` / `producer_task_id` /
#: `reviewer_task_id` / `writer_task_id`）不在这里：它们是"这一笔是哪一趟写的"
#: 记录格，不参与归属判定。老行没有 `instance_code` ⇒ :func:`row_cells` 给
#: `code=""`（unknown），不拿记录格兜底。
#:
#: `instance` / `owner_instance` / `roster_name` / `producer` / `created_by` 都是展示名，
#: 故意不在这里 —— 它们进 `CODE_KEYS` 的那一刻，「两个父的第二个 F 都叫 F2」就重新
#: 变成互认。
CODE_KEYS: tuple[str, ...] = (
    "instance_code",           # 本版写格：计划 / 产物 / 归属行共用
    "owner_instance_code",     # experiments / documents / dependencies（若分开记）
    "producer_instance_code",  # 产物台账（若分开记）
    "reviewer_instance_code",  # 审校（若分开记）
    "writer_instance_code",    # 写者（若分开记）
)

#: 动作级记录格（只许读来展示 / 记账，不许参与归属判定）。
#:
#: 今天在各表上的记录格是：`created_by_task`（attack_plans：哪一趟写了那一行）、
#: `owner_task`（experiments / documents / dependencies）、`task_id`
#: （ARTIFACTS.jsonl / manuscript-claims.json）、`producer_task_id`（V 台账的产出方
#: 那一趟）、`reviewer_task_id`（审校那一趟）、`writer_task_id`（写稿那一趟），
#: 以及老读数里可能用过的 `reviewed_by_task`。它们都不在 `CODE_KEYS` 里，也不许被
#: 判据读成身份 —— 有人拿 `created_by_task` 判"我的"时，会先撞上这段说明与
#: `CODE_KEYS` 的缺席。

#: 展示格（只许进读数，不许参与判定）。
NAME_KEYS: tuple[str, ...] = (
    "roster_name", "owner_instance", "instance", "display_name", "producer",
    "created_by", "voided_by",
)


def cells(store: Any = None, role: Any = "", *, task_id: Any = None,
          instance: Any = None, actor: Any = "") -> dict[str, Any]:
    """「这一笔是谁」的读数（所有写口共用这一处）。

    返回 `{checked, code, instance_code, task_code, task_id, actor, instance,
    roster_name, identity_conflict, why}`：

    - `code` / `instance_code`：实例级绝对编码（名册项自己的号，见
      `identity.INSTANCE_CODE_SOURCE`）。它是归属判定的唯一键；
    - `task_code` / `task_id`：这一趟动作的台账号 —— 记录格（"哪一趟写的"），
      不参与归属判定；
    - `instance`：与 `code` 同值（兼容既有读者）；`roster_name`：名册名 / 召唤标签，
      只作展示；
    - `actor`：`agent-<角色>-<展示名>`，只作展示（`identity.actor_for` 的一处格式）。
    """
    got = _ID.absolute_identity(store, role, task_id=task_id, instance=instance,
                                actor=actor)
    disp = dict(got.get("display") or {})
    code = str(got.get("code") or "").strip()
    task_code = str(got.get("task_code") or "").strip()
    return {
        "checked": bool(got.get("checked")),
        "code": code,
        "instance_code": code,
        "task_code": task_code,
        "task_id": task_code,
        "actor": str(disp.get("actor") or ""),
        "instance": code,
        "roster_name": str(disp.get("instance") or ""),
        "identity_conflict": str(disp.get("conflict") or ""),
        "why": str(got.get("why") or ""),
    }


def _first_name(row: Mapping[str, Any]) -> str:
    """这一行上的展示名（第一个非空的）。只作读数，不参与判定。"""
    for key in NAME_KEYS:
        value = str(row.get(key) or "").strip()
        if value:
            return value
    return ""


def row_cells(row: Mapping[str, Any], *, extra_code_keys: Any = ()) -> dict[str, Any]:
    """读一行：这一行归哪个绝对编码（`{checked, code, source, roster_name, why}`）。

    `CODE_KEYS` 之外只允许调用方显式补键（`extra_code_keys`）—— 补进来的键仍然必须是
    绝对编码字段。展示名（`instance` / `owner_instance` / `created_by` …）永远不读：
    老行只带名册名的那些行在这里得到 `checked=True, code=""`（查过了、没有绝对编码），
    调用方按自己的口径受控拒或记 `unknown`。
    """
    got = dict(row or {})
    for key in tuple(extra_code_keys) + CODE_KEYS:
        value = str(got.get(key) or "").strip()
        if value:
            return {"checked": True, "code": value, "source": key,
                    "roster_name": _first_name(got), "why": ""}
    return {"checked": True, "code": "", "source": "",
            "roster_name": _first_name(got),
            "why": ("这一行没有绝对编码格（" + " / ".join(
                tuple(extra_code_keys) + CODE_KEYS) + "）⇒ 归属判不了；"
                "不拿展示名兜底")}


def same(a: Any, b: Any) -> str:
    """两条绝对编码是不是同一条：`same` / `foreign` / `unknown`（转发唯一判据）。"""
    return _ID.same_task(a, b)


def same_bucket(a: Any, b: Any) -> bool:
    """缺号兼容分桶：只回答"这两条该不该算进同一个桶"。

    - 两号都非空 ⇒ 只比号（名字不参与）；
    - 两号都空 ⇒ 同一个"未归因"桶（老行 / 直调）。这是兼容分支，不声称两条属于
      同一条 task —— 归属判定仍走 :func:`same`（它会给 `unknown`）；
    - 一空一有 ⇒ 不同桶：有号的行不许与无号的行互相计数。

    今天只有两处读者：`attack_plans` 的判重与并发上限（`create_plan` /
    `lifecycle.active_plans`）。它们要的是"按谁计数"，不是"是不是同一个实例"。
    """
    left = str(a or "").strip()
    right = str(b or "").strip()
    if left and right:
        return left == right
    return not left and not right


def is_absolute_code(value: Any) -> bool:
    """这个字符串像不像绝对编码（台账号 `t-000123`）。

    只用于读侧把「老行里被误写进 code 格的名册名」认出来 —— 它不判身份，也不放宽
    :func:`row_cells`：形状不像 ⇒ 仍算「没有绝对编码」。
    """
    text = str(value or "").strip()
    return bool(text.startswith("t-") and len(text) > 2 and text[2:].isdigit())


def claim_cells(root: Any, rel: Any) -> dict[str, Any]:
    """读一份稿的写者登记：`{checked, code, source, roster_name, task_code, task_id, why}`。

    `code` 只取 holder 的 `instance_code` 一格 —— 它是写侧
    （`manuscriptids.claim_for_write`）用 `identity.absolute_identity` 定出来的
    实例级绝对编码（名册项出生号，`identity.INSTANCE_CODE_SOURCE`；同一实例跨 summon /
    两个动作不变），不是动作号。`task_id` / `task_code` 只把「这份登记是哪一趟写的」
    带回去作记录，永远不进 `code`。

    三态（与 :func:`row_cells` 同一套，不许折平）：

    - `checked=True, code="t-…"`：读到了实例级编码；
    - `checked=True, code=""`：查过了、这一份没有实例级编码（老行只带 `task_id` /
      名册名，或压根没有写者登记）⇒ unknown，不拿 `task_id` / 名册名兜底；
    - `checked=False`：这一格没查成（登记读不出来）。

    唯一读法是 `manuscriptids.write_claim_reading`（登记文件的读侧一处）；
    `instance` 即便写着名册名也不算编码 —— 本函数不读 `instance` / `owner`。
    """
    from . import manuscriptids as _MID

    got = _MID.write_claim_reading(root, rel)
    holder = dict(got.get("holder") or {})
    code = str(holder.get("instance_code") or "").strip()
    task_code = str(holder.get("task_id") or "").strip()
    disp = str(holder.get("roster_name") or "").strip()
    if not disp:
        # 兼容读：老 holder 只有 `instance` 一格，而它可能是名册名、也可能是写侧新口径
        # 下的码 —— 只有"不像码"的那个才当展示名，码不回填进展示格。
        legacy = str(holder.get("instance") or "").strip()
        disp = legacy if legacy and legacy != code else ""
    out: dict[str, Any] = {"checked": bool(got.get("checked")), "code": code,
                           "source": "claims.instance_code" if code else "",
                           "roster_name": disp, "task_code": task_code,
                           "task_id": task_code, "why": ""}
    if code:
        return out
    if not out["checked"]:
        out["why"] = str(got.get("why") or
                         "写者登记读不出来 ⇒ 实例级绝对编码没查成")
        return out
    if not holder:
        out["why"] = ("这一份稿没有写者登记 ⇒ 没有实例级绝对编码（unknown）；"
                      "不拿动作号 / 名册名兜底")
        return out
    out["why"] = ("写者登记里没有实例级绝对编码（`instance_code`；老行 / 手写登记）"
                  "⇒ unknown；`task_id` 只是记录格，不拿它兜底")
    return out
