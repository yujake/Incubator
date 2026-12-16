# -*- coding: utf-8 -*-
"""错误动作页真机超时（2026-12-16）：`/api/errors` 按盘缓存 + 前端冷调用超时放宽。

## 现场

真机 demo 工作区（sessions 26 MB / events 5 千行）：`readouts.errors_readout(root)` 实测
20.3 s（profile：25.9 s 里 24.2 s 在 `closing.check_closing` —— errorstats 为了
`closing.blocker` 那一格每次现算整道收工门）。前端 `REQUEST_TIMEOUT_MS = 15000`，15 s 一到
`AbortController` 就把请求掐了 ⇒ 错误动作页整页「没查成」；还会自动重试 2 次（每次又让后端
现算 20 s）。工作区越大越慢（projects/my-research-6 实测 22.4 s）。

## 修法（两侧各一半，缺一不可）

1. 后端 `handle_errors` 走 `facecache.cached_face("errors", …)`：与 `/api/package`、
   `/api/artifacts` 同一层按盘失效缓存（整棵工作区 mtime_ns/size + events 最后 seq，无 TTL）。
   盘没动第二次起命中（<1 s）；盘一动（事件追加 / 会话改写 / 文件落盘）立刻作废现算。
   响应仍是 `errors_readout` 的五键 —— `cache` 元数据不进响应（那一格的判据钉死五键）。
2. 前端 `getErrors` 单独用 `ERRORS_READOUT_TIMEOUT_MS = 60000`，重试上限 1 次；其余读请求
   仍 15000。冷调用（第一次）20–26 s 等得起，热调用 <1 s。

## 这一条钉住什么

- 正控：同一份盘连打两次 `handle_errors`，`readouts.errors_readout` 只被调用一次（第二次
  命中缓存），两次响应逐键相等、且都是五键；
- 反真空：盘上追加一条事件（事件 seq 变）后第三次必须重新现算（缓存不是 TTL / 不是永久），
  并看到新读数；
- 前端：`getErrors` 走的是自己的超时常量（> 15 s）且带 `retryLimit`，别的端点不跟着放宽。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import readouts as RO
from agentflow.webui import facecache
from agentflow.webui import server as WS

REPO = pathlib.Path(__file__).resolve().parents[1]
API_TS = REPO / "ui" / "src" / "api.ts"


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True)
    (root / "sessions").mkdir()
    rows = [
        {"seq": 1, "ts": "2026-12-16T00:00:01+08:00", "batch": "b1", "op": "upsert",
         "table": "tasks",
         "row": {"task_id": "t-000001", "role": "B", "called_by": "M",
                 "outcome": "refused", "refusal_reason": "forbidden_edge"}},
        {"seq": 2, "ts": "2026-12-16T00:00:02+08:00", "batch": "b1", "op": "commit",
         "table": None, "row": None},
    ]
    (root / "data" / "events.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return root


class _Handler:
    def __init__(self, root: pathlib.Path) -> None:
        self.root = root
        self.got: list[tuple[int, dict]] = []

    def _json(self, code: int, obj: dict) -> None:
        self.got.append((code, obj))


def _call(root: pathlib.Path) -> tuple[int, dict]:
    handler = _Handler(root)
    WS.WebHandler.handle_errors(handler, {}, {})
    assert handler.got, "handle_errors 没有回 JSON"
    return handler.got[-1]


def test_errors_face_is_cached_by_disk_state_not_by_time(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    root = _ws(tmp_path)
    facecache.clear_cache()
    calls: list[int] = []
    original = RO.errors_readout

    def counted(target, **kw):
        calls.append(1)
        return original(target, **kw)

    monkeypatch.setattr(RO, "errors_readout", counted)
    try:
        code1, first = _call(root)
        code2, second = _call(root)
        assert code1 == code2 == 200
        assert len(calls) == 1, (
            f"同一份盘连打两次应命中缓存（现算次数 {len(calls)}）—— 缓存没接上，"
            "大工作区第二次仍要等 20 s")
        assert second == first, "缓存命中回的读数必须与第一次现算逐键相等"
        assert set(first) == set(RO.READOUT_KEYS), (
            f"响应键集被 cache 元数据污染了：{sorted(set(first) - set(RO.READOUT_KEYS))}")

        # 反真空：盘上追加一条事件（events 尾行 seq 变）⇒ 必须重新现算，不能吃旧缓存。
        with (root / "data" / "events.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({
                "seq": 3, "ts": "2026-12-16T00:00:03+08:00", "batch": "b2",
                "op": "upsert", "table": "tasks",
                "row": {"task_id": "t-000002", "role": "B", "called_by": "M",
                        "outcome": "refused", "refusal_reason": "forbidden_edge"},
            }, ensure_ascii=False) + "\n")
        code3, third = _call(root)
        assert code3 == 200
        assert len(calls) == 2, "盘变了还在吃旧缓存（events seq 没进失效键）"
        assert third != first, "现算出的新读数应随新事件变化（反真空：钉住缓存会真失效）"
    finally:
        facecache.clear_cache()


def test_the_errors_page_has_its_own_timeout_and_other_reads_keep_theirs() -> None:
    text = API_TS.read_text(encoding="utf-8")
    assert "export const REQUEST_TIMEOUT_MS = 15000;" in text, "读请求缺省 15 s 被改掉了"
    assert "export const ERRORS_READOUT_TIMEOUT_MS = 60000;" in text, (
        "缺错误动作页自己的冷调用超时常量")
    assert "getErrors:" in text and "ERRORS_READOUT_TIMEOUT_MS" in text
    tail = text.split("getErrors:", 1)[1][:420]
    assert "ERRORS_READOUT_TIMEOUT_MS" in tail and "retryLimit" in tail, (
        "getErrors 没把放宽后的超时与重试上限传给 getJSON")
    assert "opts.timeoutMs ?? REQUEST_TIMEOUT_MS" in text, (
        "getJSON 没有可传的 timeoutMs（只改了注释不够）")
    assert "opts.retryLimit ?? RETRY_LIMIT" in text, "getJSON 没有可传的 retryLimit"
