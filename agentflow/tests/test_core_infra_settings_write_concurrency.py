# -*- coding: utf-8 -*-
"""core-infra：`settings.write_settings` 的并发写判据（正控 + 反真空）。

真机形态：webui 用 `ThreadingHTTPServer`，两个并发的 `POST /api/settings` 会同时
进入 `write_settings` 的"读盘 → 合并 → 写盘"；旧实现临时名只含 pid、且整段没有锁
⇒ 同进程线程共享同一个 `.settings.json.tmp-<pid>`，实测可把 JSON 写成拼接的两段，
也会互相覆盖掉对方的键。

这里钉两件事：
1. 正控：多线程各写一个合法 key，最终文件必须是合法 JSON 且所有 key 都在；
2. 反真空：把读-改写锁换成 `nullcontext()` 并让两个读者在"读"之后会合，证明
   上面的合并确实依赖那把锁（没有锁时两条写会互相覆盖，只剩一条）。
"""
from __future__ import annotations

import contextlib
import json
import pathlib
import threading

import pytest

from agentflow import settings as SET


def test_concurrent_saves_keep_every_key_in_a_valid_json_file(tmp_path: pathlib.Path) -> None:
    target = tmp_path / "settings.json"
    keys = {"vendor": "v", "api_key": "k", "base_url": "u", "name": "n"}
    barrier = threading.Barrier(len(keys))
    errors: list[str] = []

    def worker(key: str, value: str) -> None:
        try:
            barrier.wait(timeout=10)
            got = SET.write_settings({"model": {key: value}}, path=target)
            if not got.get("ok"):
                errors.append(f"{key}: {got.get('reason')}")
        except Exception as exc:  # noqa: BLE001 - 记录线程里的失败给主线程断言
            errors.append(f"{key}: {type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=worker, args=(k, v)) for k, v in keys.items()]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=15)

    assert not any(th.is_alive() for th in threads), "并发写线程没有在时限内结束"
    assert not errors, errors
    doc = json.loads(target.read_text(encoding="utf-8"))
    assert doc.get("model") == keys, doc


def test_the_lock_is_what_keeps_two_readers_from_overwriting_each_other(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：去掉锁并让两个读者都读到旧值 ⇒ 必须复现丢失更新。"""
    target = tmp_path / "settings.json"
    monkeypatch.setattr(SET, "_WRITE_LOCK", contextlib.nullcontext())
    real_load = SET.load_settings
    barrier = threading.Barrier(2)
    seen: list[dict] = []

    def coordinated_load(path=None, **kwargs):  # noqa: ANN001 - 镜像 load_settings 的入参
        got = real_load(path, **kwargs)
        seen.append(dict(got))
        barrier.wait(timeout=10)
        return got

    monkeypatch.setattr(SET, "load_settings", coordinated_load)
    first = threading.Thread(target=SET.write_settings,
                             args=({"model": {"vendor": "v"}},),
                             kwargs={"path": target})
    second = threading.Thread(target=SET.write_settings,
                              args=({"model": {"base_url": "u"}},),
                              kwargs={"path": target})
    first.start()
    second.start()
    first.join(timeout=15)
    second.join(timeout=15)

    assert not first.is_alive() and not second.is_alive()
    assert len(seen) == 2, seen
    doc = json.loads(target.read_text(encoding="utf-8"))
    assert set(doc.get("model") or {}) in ({"vendor"}, {"base_url"}), doc
