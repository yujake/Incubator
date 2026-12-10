# -*- coding: utf-8 -*-
"""派活闸拒的留痕流水：闸拒不出实例，所以不写 `tasks` 行、不占号。

## 为什么有这个模块（业主 2026-12-10 裁定）

业主的原话是「闸拒就应该不会出实例，不会出实例就不会进台账」。改前 `Conductor._refuse`
把一次被闸拒绝的召唤写成一条真台账行（`outcome="refused"`、`status="done"`、
`started_at == ended_at`、`tokens=0`），于是：

- 台账里多了一个号（`t-000071`），而那个号对应的子代理从来没被创建过；
- 名册读侧按 `parent_task_id` 把这条行读成"未落名册的子"（`readers._roster_unrostered_children`），
  页面于是报"子 4（其中 1 个未落名册）"—— 那条行本不该存在；
- `roster_repair` 还要专门写一条 `outcome == "refused"` 的排除（否则它会被补成
  phantom 名册项），也就是下游在替上游的错误形态打补丁。

修法是把顺序钉回"先过闸、后建行"：`_refuse` 不再建行，只在这里落一条拒绝流水。
台账行的存在从此只有一个含义 —— 这一趟真的被派出去了（哪怕 handler 没接线、
跑成 `refused`，那也是"派出去过"）。

## 落点与形状

`out/roster/refusals/dispatch/<父>.jsonl`（没有父 ⇒ `_root.jsonl`）。放在
`refusals/` 的子目录里，是因为那层目录的 `*.jsonl` 目录 glob 是「名册写口拒过的号」的
读数面（`secretary_roster_read.registration_refusals` / `roster_repair` 按号对账）；
派活闸拒的这一次根本没有号，混进去会让"按号对账"的读者读到一条没有号的记录。
文件名保持 `<父>.jsonl` 与那份流水同形，人按同一个父找得到两档拒绝。

一行一条，字段：

```text
kind="dispatch_refused", owner, parent_task_id（无父为 null）, by（发起方）,
role, action, reason（受控理由码）, detail（原拒信）, input_key, instance,
depth, at
```

刻意没有 `task_id` 键：这不是"漏写"，是"没有号可写"—— 拒绝发生在取号之前。
读侧要判"这条记录有没有号"时，键不存在与空串是两件事：前者是构造性的"没有"，后者
会被读成一个空号。

写失败不改变拒绝的结论（拒绝本身已经在返回值里）；写没写成由调用方记日志。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from . import jsonlfile as JF
from .schema import now_iso
from .secretary_ledger import append_jsonl

#: 落点相对工作区根的目录。
DISPATCH_REFUSALS_DIR: tuple[str, ...] = ("out", "roster", "refusals", "dispatch")

#: 没有父任务号时用的 owner 名（顶趟自己发起的派活被拒）。
ROOT_OWNER = "_root"


def _safe_owner(owner: str) -> str:
    """owner 变成文件名：空 ⇒ `_root`；路径分隔符等换成 `_`（不许写到子目录里去）。"""
    text = str(owner or "").strip()
    if not text:
        return ROOT_OWNER
    out = []
    for ch in text:
        out.append(ch if (ch.isalnum() or ch in "-_.") else "_")
    return "".join(out) or ROOT_OWNER


def path_for(root: str | Path, owner: str = "") -> Path:
    """这一个父的派活拒绝流水路径。"""
    return Path(root).joinpath(*DISPATCH_REFUSALS_DIR, f"{_safe_owner(owner)}.jsonl")


def record(root: str | Path, *, owner: str = "", role: str, action: str, reason: str,
           detail: str, by: str, input_key: str = "", instance: str = "",
           depth: int = 1) -> tuple[bool, str]:
    """落一条"这次派活被闸拒了"的流水（不占号、不碰 `tasks`）。

    返回 `(写成了吗, 没写成的理由)`。写不成不抛：拒绝的结论已经在调用方的返回值里，
    少一条留痕不该把一次正常的拒绝变成崩溃。
    """
    rec: dict[str, Any] = {
        "kind": "dispatch_refused",
        "owner": _safe_owner(owner),
        "parent_task_id": str(owner or "") or None,
        "by": str(by or ""),
        "role": str(role or ""),
        "action": str(action or ""),
        "reason": str(reason or ""),
        "detail": str(detail or ""),
        "input_key": str(input_key or ""),
        "instance": str(instance or ""),
        "depth": max(1, int(depth or 1)),
        "at": now_iso(),
    }
    return append_jsonl(path_for(root, owner), rec)


def readings(root: str | Path, *, owner: str = "") -> dict[str, Any]:
    """读回拒绝流水（测试、收工门与清理脚本共用的唯一读数面）。

    返回 `{"checked", "count", "items", "bad", "owner", "path"}`，与
    `registration_refusals` 同形：`checked=False` ⇒ 这一份读不出来（坏行见 `bad`），
    不是"没人被拒"。
    """
    base = Path(root).joinpath(*DISPATCH_REFUSALS_DIR)
    paths: list[Path] = [path_for(root, owner)] if str(owner or "") else []
    if not paths:
        try:
            paths = sorted(base.glob("*.jsonl"))
        except OSError:
            paths = []
    items: list[dict[str, Any]] = []
    bad: list[str] = []
    checked = True
    for path in paths:
        rows, bad_rows, state = JF.read_jsonl_state(path)
        if state == "unreadable":
            checked = False
            bad.append(f"{path.name} 读不出来（这一格不是「没人被拒」）")
        bad.extend(str(x) for x in bad_rows)
        items.extend(dict(row) for row in rows if isinstance(row, Mapping))
    return {"checked": checked and not bad, "count": len(items), "items": items,
            "bad": bad, "owner": str(owner or ""),
            "path": str(paths[0]) if len(paths) == 1 else str(base)}

#: 闸拒流水里"哪一档拒绝"的取值只由 `reason` 表达（受控理由码），本模块不另造词表。
