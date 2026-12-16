# -*- coding: utf-8 -*-
"""会话号的写法与落点（`sessions/` 目录、`<sid>.jsonl` 文件名）。

## 为什么单独一个模块

2026-11-22 业主裁定「旧工作区不必兼容」之后，会话号的写法从两种收成一种
（ISO `2026-11-21`），而"哪种写法算旧、旧文件怎么点名"这件事需要一个可判定的名字。
它与会话的读写（事件、索引、锁）是两件事，所以分开：
:mod:`agentflow.sessions` 只往这里取"号长什么样、文件在哪"。

## 三态纪律

- 新写法：`YYYY-MM-DD`（写侧唯一一种）；
- 旧写法：`YYYYMMDD`（`is_legacy_sid` 认得出，`legacy_session_files` 逐个点名）——
  不读，但也不折成"盘上没有这个文件"；
- 别的号（`real11` / `r34c` / `s1`）：不是日期，原样当文件名。
"""

from __future__ import annotations

import os
import pathlib
import re
from datetime import datetime, timezone
from typing import Any

#: 会话记录目录名（工作区根下）。
SESSIONS_DIR_NAME = "sessions"
#: 缺省会话号的环境变量。
ENV_SESSION = "AGENTFLOW_SESSION"

#: 旧的紧凑日期写法（`20261030`）：只用于"报旧布局"，不用于读。
_LEGACY_SID = re.compile(r"^\d{8}$")

#: 会话号允许的字符集（它会被拼进文件名，必须挡目录穿越）；唯一判据在 `sid_ok`。
_SID_OK = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.")


def sid_ok(sid: Any) -> bool:
    """会话号是不是一个安全的文件名主干（唯一实现；挡 `../` 与路径分隔符）。"""
    text = str(sid or "")
    return bool(text) and all(ch in _SID_OK for ch in text) and ".." not in text


def sid_problem(sid: Any) -> str:
    """不安全会话号的受控拒绝理由；空串 = 安全。"""
    text = str(sid or "")
    if sid_ok(text):
        return ""
    return (f"sid 不是安全的会话号（{text!r}）—— "
            "只许字母、数字与 - _ .，且不许含 ..")


def sessions_dir(root: Any) -> pathlib.Path:
    """`<项目根>/sessions/`（只算路径，不建目录）。"""
    return pathlib.Path(str(root)) / SESSIONS_DIR_NAME


def session_id() -> str:
    """本次会话号：环境变量优先，否则当天日期（ISO 写法 `YYYY-MM-DD`）。

    2026-11-22（业主裁定「旧工作区不必兼容」）：缺省写法从紧凑 `%Y%m%d` 收成 ISO ——
    读侧只认带连字符的写法；紧凑名（`20261030.jsonl` 这类）不再被读。
    """
    env = str(os.environ.get(ENV_SESSION) or "").strip()
    if env:
        return env
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")


def resolved_sid(sid: str | None = None) -> str:
    """实际会用于拼 `<sid>.jsonl` 的会话号（显式优先；否则 env/当天）。"""
    return str(sid) if sid else session_id()


def session_path(root: Any, sid: str | None = None) -> pathlib.Path:
    """会话文件路径（纯路径构造；读写前的安全校验在 `checked_session_path`）。"""
    return sessions_dir(root) / f"{resolved_sid(sid)}.jsonl"


def checked_session_path(root: Any, sid: str | None = None
                         ) -> tuple[pathlib.Path | None, str]:
    """读写入口的中央兜底：校验「实际使用的 sid」；不安全返回 `(None, 理由)`，不碰盘。

    显式 sid 为空时按 `env/当天` 解析后再校验 —— `AGENTFLOW_SESSION` 也是
    同一口径的入口，不能只挡 HTTP 那几处。
    """
    actual = resolved_sid(sid)
    problem = sid_problem(actual)
    if problem:
        return None, f"{problem}；拒绝读写 sessions/ 之外"
    return session_path(root, actual), ""


def is_legacy_sid(sid: Any) -> bool:
    """这个会话号是不是旧紧凑写法（`20261030`）—— 只用于"报旧布局"，不用于读。"""
    return bool(_LEGACY_SID.match(str(sid or "").strip()))


def legacy_session_files(root: Any) -> list[str]:
    """盘上那些不再读的旧写法会话文件名（读侧只认 ISO；这里只报，不读）。"""
    d = sessions_dir(root)
    if not d.is_dir():
        return []
    try:
        return sorted(p.name for p in d.glob("*.jsonl") if is_legacy_sid(p.stem))
    except OSError:
        return []
