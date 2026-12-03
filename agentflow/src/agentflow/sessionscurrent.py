# -*- coding: utf-8 -*-
"""当前在跑的会话号（缺省会话号的唯一解析口）。

为什么单独一个模块（2026-12-03）：`sessions.py` 是软基线 800 行盯着的那一类文件
（`tests/test_repo_survey_does_not_get_worse.py` 的 `src_files_gt800_lines`，业主口径
「不许抬任何基线」），把这几件搬到独立模块就能把它拉回线内；判据与实现在这里唯一。

真机现场：`paper-rewrite-4` 22:13 起跑、08:51 收工，会话号一直是 `2026-12-02`；
00:11 在 `--sid` 缺省下发插话，它写进了 `2026-12-03.jsonl`（新文件），正在跑的 M 永远
看不到 —— 缺省不能按"今天"，要按"正在跑的那一场"。
"""
from __future__ import annotations

import pathlib
import re
from typing import Any

from . import sessions as _SESS

_RUN_SID_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")


def running_sids(root: Any) -> tuple[list[str], str]:
    """正在跑的会话号（按 `<工作区>/runs/*-<sid>.pid` 里还活着的进程读）。

    为什么需要它（2026-12-03 真机踩到）：会话号缺省是"当天日期"，而一趟真机可以跨零点
    —— `paper-rewrite-4` 22:13 起跑、08:51 收工，会话号一直是 `2026-12-02`；00:11 我在
    `--sid` 缺省的情况下发插话，它写进了 `2026-12-03.jsonl`（新文件），正在跑的 M 永远
    看不到。缺省不能按"今天"，要按"正在跑的那一场"。

    返回 `(会话号清单, 为什么没查成)`：读不成（runs 目录不存在 / 探活不可用）⇒ 空清单
    加原因；没有在跑的 ⇒ 空清单、原因空串（调用方回落到当天）。
    """
    base = pathlib.Path(str(root or ".")) / "runs"
    if not base.is_dir():
        return [], ""
    try:
        from . import stopctl as _SC
    except Exception as exc:  # noqa: BLE001 —— 探活不可用 = 没查成
        return [], f"探活不可用（{type(exc).__name__}: {exc}）"
    out: list[str] = []
    for pid_file in sorted(base.glob("*.pid")):
        m = _RUN_SID_RE.search(pid_file.stem)
        if not m:
            continue
        # pid 文件是**JSON 记录**（`stopctl` 写的是 {"pid":…, "role":…, "sid":…}），
        # 不是一行裸数字：2026-12-04 实测，按"第一行转 int"读会把每一个 pid 文件都跳过，
        # `running_sids()` 恒返回空 ⇒ 缺省会话号退回"当天"，跨天插话又写错文件。
        # 两种形态都认（老盘 / 手写探针可能就一行数字），读不出才跳过。
        raw = ""
        try:
            raw = pid_file.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        pid = 0
        if raw.startswith("{"):
            try:
                import json as _json

                pid = int((_json.loads(raw) or {}).get("pid") or 0)
            except (ValueError, TypeError):
                pid = 0
        else:
            try:
                pid = int(raw.splitlines()[0])
            except (ValueError, IndexError):
                pid = 0
        if pid <= 0:
            continue
        try:
            alive = bool(_SC.alive(pid))
        except Exception:  # noqa: BLE001 —— 这一个探不成 ⇒ 不算在跑
            alive = False
        if alive and m.group(1) not in out:
            out.append(m.group(1))
    return out, ""


def resolve_sid(root: Any, sid: str | None = None) -> tuple[str, str]:
    """把"缺省会话号"解析成具体值：显式给的优先；否则「正在跑的那一场」；都没有才是当天。

    第三档（多场同时在跑）不出主意：返回空串 + 一句点名清单，让调用方要人显式给 `--sid`
    —— 跨天时选错会话的代价是"写进去没人读"，而它不会报错。
    """
    given = str(sid or "").strip()
    if given:
        return given, ""
    # 经 `sessions` 那个名字取（调用方 / 探针打桩的是 `SS.running_sids`，
    # 直接调本模块的同名函数会让打桩失效 —— 实现在哪一处只有一份，入口保持可打桩）。
    sids, why = _SESS.running_sids(root)
    if why:
        return _SESS.session_id(), why
    if len(sids) == 1:
        return sids[0], ""
    if not sids:
        return _SESS.session_id(), ""
    return "", ("同时有 %d 场会话在跑（%s）：缺省不知道该写进哪一场，请显式给 `--sid`"
                % (len(sids), "、".join(sids)))
