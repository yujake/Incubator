# -*- coding: utf-8 -*-
"""证据面分栏端点（`GET /api/evidence?table=<栏>`）的三条判据。

## 现场（真机 `projects/my-research-2`，只读取证）

改前 `/api/evidence` 在一次请求里把十一栏全算完：实测 4.3–5.1 s
（`temp/evidence-split/before.json`）。页面 `REQUEST_TIMEOUT_MS` 是 15 s —— 慢盘或
并发时那一条请求跨过 15 s，整面变成「证据面 未读出」：一栏慢，十一栏全没。

分栏之后每一栏一条请求，页面先画骨架；单栏到点（后端 8 s）只把它自己判成
`unreadable`，其余栏照常出。

## 三条判据（成对：正控 + 反真空）

| 判据 | 查什么 |
|---|---|
| ① 首屏每栏在预算内 | 十一栏各一条 HTTP，逐条计时 < 1 s；且与整面同一页逐行相等 |
| ② 单栏慢只坏那一栏 | 一栏用 `time.sleep` 造慢超过时限 ⇒ 只它 `unreadable`，其余栏照常 `computed` |
| ③ 反真空 | 把十一栏退回"一次请求全算" ⇒ 同一份工作区、同一批忙等 ⇒ 超过 1 s 预算 |

计时断言不拿 `sleep` 当"准时"（AGENTS R5）：③ 的忙等用 `time.perf_counter()` 真的过线。
② 里造慢必须用 `time.sleep()`：纯 Python 忙等持 GIL，会把同进程里下一栏的读口也拖过
时限（clean HEAD 实测 617–643 ms > 0.6 s），把"别栏照常"判成假红。那只负责制造慢，
先后仍由服务端的 `join(budget)` 与 `elapsed < 1.5` 判 —— 2.0 s 对 0.6 s / 1.5 s 留足余量。
"""
from __future__ import annotations

import http.client
import json
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable, Iterator

import pytest

from agentflow.webui import readers as RD

#: 首屏预算（秒）：一栏一条请求，页面先画骨架，这一栏必须在这之内回来。
#: 真机最慢的一栏（命题，首屏 20 行）实测 0.36 s（`temp/evidence-split/after.json`），
#: 1 s 是它的约 3 倍 —— 夹具工作区更小，正常在几十毫秒内。
FIRST_SCREEN_BUDGET_SEC = 1.0

#: 反真空里每一处假忙等的长度：11 处加起来必须越过首屏预算，而单栏一处不许越过。
BUSY_SEC = 0.12


def _busy(seconds: float) -> None:
    """忙等到真的过线（不许 `time.sleep`：本机实测会早醒，见 AGENTS R5）。"""
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        pass


@contextmanager
def _server(root: Any) -> Iterator[str]:
    """在临时端口上起一个真实的 web 服务（判据走 HTTP，不走函数调用）。"""
    from agentflow import webui as W

    srv = W.serve(root, host="127.0.0.1", port=0, csrf_token="evidencetoken0123456789")
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"{srv.server_address[0]}:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5.0)


def _get(base: str, path: str) -> tuple[int, dict[str, Any], float]:
    """一次 GET：返回 `(状态码, JSON, 墙钟秒数)`（耗时就花在 `request→read` 上）。"""
    conn = http.client.HTTPConnection(base, timeout=20)
    try:
        started = time.perf_counter()
        conn.request("GET", path, headers={"Accept": "application/json"})
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        sec = time.perf_counter() - started
        try:
            body = json.loads(raw)
        except ValueError:
            body = {}
        return resp.status, body if isinstance(body, dict) else {"_list": body}, sec
    finally:
        conn.close()


def _column_path(key: str) -> str:
    return f"/api/evidence?table={key}&summary=1"


# ====================================================================== ① 首屏
def test_each_column_arrives_within_the_first_screen_budget(
        artifacts_ws) -> None:
    """① 正控：十一栏各一条请求，逐条计时都在 1 s 内；行与整面同一页逐行相等。

    为什么要同时对行：分栏是"同一份读模型的十一条请求"，不是第二套读法。
    两条路在夹具上必须给出同一批行（同一串补格、同一次分页窗口、同一套 compact
    投影）—— 只量时间不比对账，分栏可以把某一栏悄悄算少而计时照样漂亮。
    """
    whole = RD.evidence_chain(artifacts_ws, limit=RD.SUMMARY_ROWS, compact=True)
    with _server(artifacts_ws) as base:
        slowest = 0.0
        for key in RD.EVIDENCE_COLUMN_KEYS:
            code, got, sec = _get(base, _column_path(key))
            assert code == 200, (key, code, got)
            assert got["table"] == key, got
            assert got["tri"] in {"computed", "not_applicable"}, (key, got["tri"])
            assert isinstance(got["rows"], list), (key, got["rows"])
            assert got["rows"] == whole.get(key), (
                f"{key} 的分栏行与整面同一页不一致：分栏 {got['rows']} / 整面 {whole.get(key)}")
            assert got["rows_total"] == (whole.get("rows_total") or {}).get(key), (
                f"{key} 的真实总行数与整面不一致：分栏 {got['rows_total']} / "
                f"整面 {(whole.get('rows_total') or {}).get(key)}")
            slowest = max(slowest, sec)
            assert sec < FIRST_SCREEN_BUDGET_SEC, (
                f"{key} 这一栏 {sec:.3f}s，超过首屏预算 {FIRST_SCREEN_BUDGET_SEC}s")
        assert slowest < FIRST_SCREEN_BUDGET_SEC, slowest


def test_the_column_payload_carries_its_own_deadline_and_cost(artifacts_ws) -> None:
    """① 附带：一栏的响应自己带 `elapsed_ms` / `deadline_sec`（页面印 N 秒时有出处）。"""
    with _server(artifacts_ws) as base:
        code, got, _sec = _get(base, _column_path("statements"))
        assert code == 200, code
        assert got["deadline_sec"] == RD.EVIDENCE_COLUMN_TIMEOUT_SEC, got
        assert got["elapsed_ms"] >= 0, got
        # 未知栏 ⇒ 400 且把可选的十一栏列出来（不是静默回一份空面）
        bad_code, bad, _bad_sec = _get(base, "/api/evidence?table=not_a_column")
        assert bad_code == 400, (bad_code, bad)
        assert bad["columns"] == list(RD.EVIDENCE_COLUMN_KEYS), bad


# ====================================================================== ② 单栏慢
def test_a_slow_column_is_unknown_while_the_others_still_render(
        artifacts_ws, monkeypatch: pytest.MonkeyPatch) -> None:
    """② 正控：一栏慢超过时限 ⇒ 只它 `unreadable`，其余栏照常 `computed`。

    为什么钉这一条：改前整面只有一份 `tri`，一栏慢就把"证据面"写成未读出 ——
    读的人分不清是哪一栏、也不知道别的栏其实读到了。分栏之后"这一栏没查成"
    必须是一栏自己的事。
    """
    original = RD._column_page_readings

    def slow(root_p, store, key, rows):
        if key == "experiments":
            # 造慢用 sleep：它不持 GIL，别栏的读口才不会被同进程的忙等拖过时限。
            # 这里不判先后（R5）——到点回话由服务端的 join(budget) 保证。
            time.sleep(2.0)
        return original(root_p, store, key, rows)

    monkeypatch.setattr(RD, "_column_page_readings", slow)
    monkeypatch.setattr(RD, "EVIDENCE_COLUMN_TIMEOUT_SEC", 0.6)

    with _server(artifacts_ws) as base:
        started = time.perf_counter()
        code, slow_col, _sec = _get(base, _column_path("experiments"))
        elapsed = time.perf_counter() - started
        assert code == 200, (code, slow_col)
        assert slow_col["tri"] == "unreadable", slow_col
        assert slow_col["rows"] == [], slow_col
        assert slow_col["rows_total"] is None, (
            "超时那一栏的 rows_total 必须是 null（不是 0）", slow_col)
        assert "这一栏没查成" in slow_col["reason"], slow_col
        assert "耗时 > 0.6 秒" in slow_col["reason"], slow_col
        # 时限是 0.6 s、慢栏睡 2.0 s ⇒ 回话必须早于慢栏结束（真的到点就回）
        assert elapsed < 1.5, f"超时那一栏拖了 {elapsed:.3f}s（时限 0.6s / 慢栏 2.0s）"

        # 其余栏照常：验证台账那 1 行还在，三态是 computed
        code_v, verifications, sec_v = _get(base, _column_path("verifications"))
        assert code_v == 200, (code_v, verifications)
        assert verifications["tri"] == "computed", verifications
        assert len(verifications["rows"]) == 1, verifications["rows"]
        assert sec_v < FIRST_SCREEN_BUDGET_SEC, sec_v

        # 整面那条老端点不受影响（兼容面照旧）
        code_w, whole, _sec_w = _get(base, "/api/evidence?summary=1")
        assert code_w == 200, code_w
        assert whole["tri"] == "computed", whole["tri"]


def test_the_timeout_face_is_not_folded_into_no_data(artifacts_ws,
                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    """② 负控（反真空）：把"超时"折成"0 行 / 空"必须被抓住。

    直接喂一份把 `rows_total` 写成 0、把 `tri` 写成 computed 的"超时回话"给页面
    口径 —— 这里钉的是后端那一格：真超时那一份必须是 `unreadable` + `None`。
    """
    face = RD._column_timeout_face("statements", limit=RD.SUMMARY_ROWS, offset=0,
                                   compact=True, budget=0.15, elapsed_ms=151.0)
    assert face["tri"] == "unreadable", face
    assert face["rows_total"] is None, face
    assert face["rows"] == [], face
    assert set(face) == set(RD.evidence_column(artifacts_ws, "statements", limit=1,
                                               compact=True)), (
        "超时那一份与正常那一份的键集合必须同一批（页面只写一套读法）")


# ====================================================================== ③ 反真空
def test_putting_all_columns_back_into_one_request_blows_the_budget(
        artifacts_ws, monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 反真空：同一份工作区、同一批忙等，退回"一次请求全算"就必须越过预算。

    忙等挂在两路共用的三个读口上（`_table_state` 8 次 / `list_verifications` 1 次 /
    `_secretary_rows` 1 次）：一次性全算要过 10 道，分栏每条请求最多过 1 道。
    所以这条判据量的是"分栏这件事本身有没有把一次请求的代价摊开"，而不是某个数。
    """
    from agentflow import verifications as VR

    original_table = RD._table_state
    original_secretary = RD._secretary_rows
    original_list = VR.list_verifications

    def slow_table(store, table):
        _busy(BUSY_SEC)
        return original_table(store, table)

    def slow_secretary(root):
        _busy(BUSY_SEC)
        return original_secretary(root)

    def slow_list(root, **kwargs):
        _busy(BUSY_SEC)
        return original_list(root, **kwargs)

    monkeypatch.setattr(RD, "_table_state", slow_table)
    monkeypatch.setattr(RD, "_secretary_rows", slow_secretary)
    monkeypatch.setattr(VR, "list_verifications", slow_list)

    with _server(artifacts_ws) as base:
        # 分栏：每条请求最多过一道忙等 ⇒ 仍在预算内
        for key in RD.EVIDENCE_COLUMN_KEYS:
            code, got, sec = _get(base, _column_path(key))
            assert code == 200, (key, code, got)
            assert sec < FIRST_SCREEN_BUDGET_SEC, (
                f"{key} 分栏请求 {sec:.3f}s，超过 {FIRST_SCREEN_BUDGET_SEC}s")
        # 一次性全算：十道忙等 = 1.2 s + 基础耗时 ⇒ 越过同一个预算（旧路的现场）
        code, whole, whole_sec = _get(base, "/api/evidence?summary=1")
        assert code == 200, (code, whole)
        assert whole_sec > FIRST_SCREEN_BUDGET_SEC, (
            f"退回一次性全算只花了 {whole_sec:.3f}s —— 这条反真空没有落脚点"
            f"（忙等 {BUSY_SEC}s × 10 道）")


# ====================================================================== 前端骨架
def test_the_page_asks_per_column_and_draws_a_skeleton() -> None:
    """前端那一半：页面按栏取数、先画骨架、单栏失败只坏那一栏。

    这条钉的是加载形状（不是视觉）：十一栏各一条 `getEvidenceColumn`；骨架先出
    （「正在读这一栏」）；单栏失败有自己的那句话；旧的一次性 `getEvidence` 不再是
    页面主路径 —— 把它退回去，这条判据必须红。
    """
    from pathlib import Path

    page = (Path(__file__).resolve().parents[1] / "ui" / "src" / "pages"
            / "Evidence.tsx").read_text(encoding="utf-8")
    assert "getEvidenceColumn" in page, "页面没有走分栏端点"
    assert "正在读这一栏" in page, "页面没有先画骨架"
    assert "这一栏没查成" in page, "单栏失败没有被单独说出来"
    assert "useEvidenceColumns" in page, "十一栏不是各取一条的加载形状"
    # 旧的一次性取数不许再是主路径（`getEvidence` 只允许出现在注释/类型说明里）
    body = "\n".join(line for line in page.splitlines()
                     if not line.lstrip().startswith("*")
                     and not line.lstrip().startswith("//"))
    assert "api.getEvidence(" not in body, "页面还在一次性取整面（分栏被退回去了）"
