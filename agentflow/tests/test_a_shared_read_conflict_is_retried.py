# -*- coding: utf-8 -*-
"""读表撞上窗口期共享冲突（Windows `PermissionError`）时退避重试几次。

现场读数（2026-12-06，b2 全量 #143，8 片满载）：

    tests/test_a_and_d_do_not_queue_behind_each_other.py::test_d_stubbing_either_half_reddens_its_criterion
      src/agentflow/store.py:1285 in _read_doc
        doc = json.loads(p.read_text(encoding="utf-8"))
      E  PermissionError: [Errno 13] Permission denied:
         ...\\Temp\\agentflow-pytest\\shard-7-b2-20261206-135902\\test_d_stubbing_...

同一条判据单独跑 `1 passed`。写侧是 `_atomic_write` 的 `os.replace`，读侧按 `R3-1`
的既有裁定不加锁 —— 于是"另一个句柄正在替换这一份"可以让读侧短暂拿到 errno 13。
这不是数据问题，也不是"读不到"。

判据形状：

* 正控：前几次读抛 `PermissionError`、随后可读 ⇒ `store.read` 照样返回那份文档；
* 负控（反真空）：一直抛 ⇒ 异常照旧抛出去（预算用完不许吞、"读不到"必须看得见）；
* 反真空②：坏 JSON 仍按原来的受控错报（这一改只接了 `PermissionError`）。
"""
from __future__ import annotations

import json
import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import pytest

from agentflow import schema as S
from agentflow import store as STORE
from agentflow.store import Store, StoreError


def _ws(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    store = Store(tmp_path / "ws")
    store.init()
    target = store.data / str(S.TABLES["statements"]["file"])
    return store, target


def test_positive_a_transient_share_conflict_is_retried(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """正控：前三次抛 PermissionError，随后读得到 ⇒ 读表成功。"""
    store, target = _ws(tmp_path)
    real = pathlib.Path.read_text
    calls = {"n": 0}

    def flaky(self, *args, **kwargs):  # noqa: ANN001, ANN003 - 替身签名随被替者
        if str(self) == str(target):
            calls["n"] += 1
            if calls["n"] <= 3:
                raise PermissionError(13, "Permission denied", str(self))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", flaky)

    doc = store.read("statements")

    assert isinstance(doc, dict), doc
    assert calls["n"] >= 4, f"没有重试：只读了 {calls['n']} 次"


def test_negative_control_a_persistent_conflict_still_raises(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """负控：一直抛 ⇒ 照样抛出去（预算用完不许吞）。"""
    store, target = _ws(tmp_path)

    real = pathlib.Path.read_text

    def always2(self, *args, **kwargs):  # noqa: ANN001, ANN003 - 替身签名随被替者
        if str(self) == str(target):
            raise PermissionError(13, "Permission denied", str(self))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", always2)

    with pytest.raises(PermissionError):
        store.read("statements")


def test_anti_vacuum_broken_json_is_still_a_controlled_error(
    tmp_path: pathlib.Path,
) -> None:
    """反真空②：坏 JSON 仍是受控错（这一改只接 `PermissionError`）。"""
    store, target = _ws(tmp_path)
    target.write_text("{ this is not json", encoding="utf-8")

    with pytest.raises(StoreError):
        store.read("statements")


def test_anti_vacuum_the_retry_budget_is_bounded() -> None:
    """反真空③：重试预算是一个小的有界常数（不是"一直重试"）。"""
    assert 0 < STORE._READ_SHARE_RETRIES <= 100, STORE._READ_SHARE_RETRIES
    assert 0 < STORE._READ_SHARE_BUDGET_S <= 0.2, STORE._READ_SHARE_BUDGET_S
