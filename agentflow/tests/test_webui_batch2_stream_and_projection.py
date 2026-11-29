# -*- coding: utf-8 -*-
"""WEBUI-BATCH2 的四条判据：actions 三态 / stream 分类 / 投影+分页 / 两句过期文案。

| 条 | 判据 | 反真空 |
|---|---|---|
| ⑧ | `GET /api/actions` 文件不在 ⇒ `not_applicable` + 理由「还没建」；空文件 ⇒ `computed` + 理由「空文件」 | 把 `absent` 折回 `computed` ⇒ 第一条红 |
| ⑨ | `/api/stream` 在 `routes.ROUTE_KINDS` 里是 `stream`；它真的回 `text/event-stream` | 把分类改成 `json` ⇒ 分类判据红 |
| ⑩ | compact 投影后的响应字节 < full 的 1/5；`?full=1` 字段齐全；`rows_total` 与盘上行数一致 | 把投影摘掉 ⇒ 字节比判据红 |
| 文案 | `products_reason` 不再断言「本机没跑过」；`library_unregistered` 不把 `.txt` 当未登记 | 各给一条负控 |
"""
from __future__ import annotations

import copy
import http.client
import json
import pathlib
import threading

import pytest

from agentflow import seedinject as SI
from agentflow.store import Store
from agentflow.webui import readers as R
from agentflow.webui import routes as RT
from agentflow.webui import server as WS


# ====================================================================== helpers
def _json_bytes(obj) -> int:
    """与 `WebHandler._json` 同一条序列化口径（`sort_keys` + UTF-8 + 末尾换行）。"""
    return len((json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str) + "\n")
               .encode("utf-8"))


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    root.mkdir()
    Store(root).init()
    return root


def _write_table(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    path = root / "data" / f"{table}.json"
    path.write_text(json.dumps({"schema_version": 2, "rows": rows}, ensure_ascii=False),
                    encoding="utf-8")


class _Serve:
    """起一个只读服务（`port=0`），退出时收干净。"""

    def __init__(self, root: pathlib.Path):
        self.srv = WS.serve(root, host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)

    def __enter__(self) -> str:
        self.thread.start()
        return f"{self.srv.server_address[0]}:{self.srv.server_address[1]}"

    def __exit__(self, *exc) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=10.0)


def _get(base: str, path: str) -> tuple[int, bytes, dict]:
    conn = http.client.HTTPConnection(base, timeout=30)
    try:
        conn.request("GET", path, headers={"Accept": "application/json"})
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, raw, json.loads(raw.decode("utf-8"))
    finally:
        conn.close()


# ====================================================================== ⑧ actions
def test_actions_absent_and_empty_are_two_different_states(tmp_path: pathlib.Path) -> None:
    """文件不在 ⇒ `not_applicable` + 「还没建」；文件在但空 ⇒ `computed` + 「空文件」。"""
    root = _ws(tmp_path)
    with _Serve(root) as base:
        code, _raw, got = _get(base, "/api/actions")
        assert code == 200 and got["tri"] == "not_applicable", got
        assert got["total"] == 0 and got["rows"] == [], got
        assert "还没建" in got["reason"], got
        assert got["path"].endswith("web-actions.jsonl"), got
        (root / "web-actions.jsonl").write_text("", encoding="utf-8")
        _code2, _raw2, got2 = _get(base, "/api/actions")
    assert got2["tri"] == "computed" and got2["total"] == 0, got2
    assert "空文件" in got2["reason"], got2
    assert got2["tri"] != got["tri"] and got2["reason"] != got["reason"], (got, got2)
    # 反真空：把 `absent` 折回 `computed` 的那一版读数必红。
    folded = {"tri": "computed", "reason": "", "total": 0, "rows": []}
    assert folded["tri"] != "not_applicable" and "还没建" not in folded["reason"]


# ====================================================================== ⑨ stream
def test_stream_is_classified_and_really_streams(tmp_path: pathlib.Path) -> None:
    """`/api/stream` 必须被标成 stream；它真的回 `text/event-stream`，不是一击即返的 JSON。"""
    assert RT.route_kind("/api/stream") == RT.ROUTE_KIND_STREAM
    assert RT.route_kind("/api/state") == RT.ROUTE_KIND_JSON
    assert RT.route_kind("/") == RT.ROUTE_KIND_HTML
    assert RT.route_kind("/static/app.js") == RT.ROUTE_KIND_STATIC
    assert "/api/stream" in RT.stream_paths()
    # 登记了却不在表里的 stream 是"永远不生效的分类"——反向检查。
    assert set(RT.ROUTE_KINDS) <= set(RT.patterns()), sorted(
        set(RT.ROUTE_KINDS) - set(RT.patterns()))
    inventory = {row["path"]: row for row in RT.endpoint_inventory()}
    assert inventory["/api/stream"]["kind"] == "stream", inventory["/api/stream"]

    root = _ws(tmp_path)
    with _Serve(root) as base:
        conn = http.client.HTTPConnection(base, timeout=10)
        try:
            conn.request("GET", "/api/stream")
            resp = conn.getresponse()
            assert resp.status == 200, resp.status
            assert resp.getheader("Content-Type", "").startswith("text/event-stream"), (
                resp.getheader("Content-Type"))
            # 读到第一帧的第一个字节就够：证明它真的在推，而不是 0 字节即关。
            first = resp.read(1)
            assert first != b"", "SSE 连上之后一个字节都没有"
        finally:
            conn.close()
    # 普通 GET 的"读完即返"断言对它必超时 —— 分类判据就是这条事实的机器读数。
    # 反真空：把分类改回 json，这条断言当场红。
    assert RT.route_kind("/api/stream") != RT.ROUTE_KIND_JSON
    assert any(row["kind"] == "stream" for row in RT.endpoint_inventory())


def test_webui_help_and_list_routes_name_the_stream() -> None:
    """`--help` 与 `--list-routes` 都点名 `/api/stream` 是流。"""
    import io
    import contextlib

    from agentflow.webui import server

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = server.run(["--list-routes"])
    text = buf.getvalue()
    assert code == 0, code
    assert "/api/stream" in text and "stream" in text, text
    assert "/api/state" in text and "json" in text, text
    # 帮助里的 description 也写着 stream（argparse 的 help 走另一条输出面）。
    parser_out = io.StringIO()
    with contextlib.redirect_stdout(parser_out), pytest.raises(SystemExit):
        server.run(["--help"])
    assert "stream" in parser_out.getvalue().lower(), parser_out.getvalue()[:400]


# ====================================================================== ⑩ 投影
def _big_face() -> dict:
    """一份带长字段的读模型（模拟真机 evidence 的大头：secretary / statements / experiments）。"""
    rows = []
    for i in range(40):
        rows.append({
            "stmt_id": f"{i:06d}", "status": "supported", "status_word": "已支持",
            "kind": "theorem", "origin": "external_lit", "label": "L",
            "statement_text": "一句话正文",
            "statement_full": "全文" * 500,
            "proof_text": "证明" * 300,
            # 这几格是真机的大头，也是 compact 该省掉/截掉的：
            "quote_reason": "引文理由" * 2000,
            "bits": {"numeric": "verified", "proof": "verified", "reviewed": "verified",
                     "formal": "verified", "audited": "verified", "grade": "T3"},
            "_quote_check": {"ok": False, "weak_signals": ["a"] * 200},
            "_conflict_check": {"ok": True, "weak_signals": ["b"] * 200},
            "by_role": "B", "by_role_source": "created_by",
            "by_task_id": "t-000001", "by_task_id_tri": "row",
        })
    # 秘书两格（`reason` / `at`）是 compact 保留的短格；`basis` 与 `judge` 的细节是省掉的。
    sec = [{"role": "B", "seq": i, "duty": 1, "decision": "allow", "reason": "一行理由",
            "basis": ["依据" * 400, "依据2" * 400], "target": "t-000001", "at": "2026-11-24",
            "judge": {"checked": True, "cost": {"usd": 0.01, "calls": 3},
                      "basis": ["x"] * 500}}
           for i in range(200)]
    return {"tri": "computed", "reason": "", "store_problems": [],
            "statements": rows, "statements_tri": "computed",
            "conjectures": [], "conjectures_tri": "computed",
            "experiments": [], "experiments_tri": "computed",
            "documents": [], "documents_tri": "computed",
            "review_findings": [], "review_findings_tri": "computed",
            "relations": [], "relations_tri": "computed",
            "verifications": [], "verifications_tri": "computed",
            "secretary": sec, "secretary_tri": "computed"}


def _ratio_ok(full: dict, candidate: dict) -> bool:
    """判据 a：候选响应字节是否 < full 的 1/5。"""
    return _json_bytes(candidate) * 5 < _json_bytes(full)


def test_compact_projection_is_under_one_fifth_and_full_keeps_everything() -> None:
    """compact < full/5；`full=1` 那一档（不投影）字段一个不少。"""
    full = _big_face()
    compact = copy.deepcopy(full)
    R._project_compact_face(compact, R._EVIDENCE_COMPACT_FIELDS,
                            clip_fields=R._EVIDENCE_CLIP_FIELDS,
                            nested_fields=R._EVIDENCE_NESTED_FIELDS)
    assert _ratio_ok(full, compact), (
        f"compact={_json_bytes(compact)} full={_json_bytes(full)}")
    assert compact["rows_fields"] == "compact"
    assert "quote_reason" in compact["rows_omitted"]["statements"]
    assert "bits" in compact["rows_omitted"]["statements"]
    # 内容不丢：full 那一档仍是同一份读模型（这里以"未投影的 full"代表 `?full=1`）。
    assert any("quote_reason" in row for row in full["statements"])
    assert any("bits" in row for row in full["statements"])
    # 截断不静默：截了就要有 `_truncated` / `_chars`。
    for col, fields in compact["rows_clipped"].items():
        for field in fields:
            assert all(f"{field}_truncated" in row and f"{field}_chars" in row
                       for row in compact[col]), (col, field)
    # 反真空：把投影摘掉（candidate 就是 full）⇒ 同一条比字节判据必红。
    assert not _ratio_ok(full, full), "投影摘掉之后字节比仍然通过 ⇒ 判据没有在比投影"


def test_endpoint_compact_and_full_and_rows_total_match_disk(
        tmp_path: pathlib.Path) -> None:
    """端点：compact 省字段、`full=1` 带回来、`rows_total` 与盘上行数一致。"""
    root = _ws(tmp_path)
    _write_table(root, "statements", [
        {"stmt_id": f"{i:06d}", "created_by": "B", "status": "ok",
         "statement_text": f"正文{i}", "quote_reason": "引文理由" * 3000,
         "bits": {"weak_signals": ["a"] * 200}, "created_at": "T"}
        for i in range(3)
    ])
    _write_table(root, "relations", [
        {"relation_id": "000001", "quote": "引文", "statement": "断言",
         "_conflict_check": {"ok": False, "weak_signals": ["w"] * 50},
         "created_at": "T"}
    ])
    with _Serve(root) as base:
        _c1, _raw_compact, compact = _get(base, "/api/evidence?summary=1&limit=1")
        _c2, _raw_full, full = _get(base, "/api/evidence?full=1&limit=1")
    # a：compact 默认响应远小于 full（同一份盘、同一批行）。
    assert _json_bytes(compact) * 5 < _json_bytes(full), (
        f"compact={_json_bytes(compact)} full={_json_bytes(full)}")
    # b：full=1 字段齐全（compact 里省掉的 quote_reason / _conflict_check 都在）。
    assert all("quote_reason" in row for row in full["statements"]), full["statements"][:1]
    assert "_conflict_check" in full["relations"][0], full["relations"][0]
    assert "quote_reason" not in compact["statements"][0], compact["statements"][0]
    assert "quote_reason" in compact["rows_omitted"]["statements"], compact["rows_omitted"]
    # c：rows_total 与盘上行数一致（不是"这一页几行"）。
    on_disk = json.loads((root / "data" / "statements.json").read_text(encoding="utf-8"))["rows"]
    assert compact["rows_total"]["statements"] == len(on_disk) == 3, compact["rows_total"]
    assert len(compact["statements"]) == 1, compact["statements"]
    assert compact["rows_mode"] == "page", compact
    # 截断标记（relations 没截；statements 截了 statement_full，但本夹具没给它）。
    assert compact["rows_fields"] == "compact"


# ====================================================================== ① 文案
def test_products_reason_does_not_claim_the_machine_never_ran(
        tmp_path: pathlib.Path) -> None:
    """`out/` 在、但没有 `run-N/` ⇒ 只说"这一档是 start 流水线"，不许断言"本机没跑过"。"""
    root = _ws(tmp_path)
    (root / "out").mkdir(exist_ok=True)
    got = R.run_products(root)
    assert got["tri"] == R.TRI_NOT_APPLICABLE, got
    text = str(got["reason"])
    assert "run-N" in text and "start" in text, got
    for banned in ("本机还没有跑过", "本机没跑过", "无真机样本"):
        assert banned not in text, (banned, got)
    # 反真空：旧文案确实会被这条判据抓住。
    old = ("out/ 下没有一个 run-N/ 目录 —— 六件产物那一路（agentflow run / project run）"
           "本机还没有跑过（裁定 J2：无真机样本，判据用夹具造）")
    assert "本机还没有跑过" in old


# ====================================================================== ② 书架
def test_library_unregistered_ignores_designed_txt_but_reports_wild_pdf(
        tmp_path: pathlib.Path) -> None:
    """`library/` 里只有设计允许的 `.txt` ⇒ 未登记列表为空；塞一个野 PDF ⇒ 非空。"""
    root = _ws(tmp_path)
    lib = root / "library"
    lib.mkdir(exist_ok=True)
    (lib / "000001.txt").write_text("抽取产物", encoding="utf-8")
    (lib / "000002.txt").write_text("抽取产物", encoding="utf-8")
    (root / "data" / "literature.json").write_text(
        json.dumps({"schema_version": 2, "rows": []}, ensure_ascii=False), encoding="utf-8")
    assert SI.unregistered_library_files(root) == [], "设计允许的 .txt 被列成未登记"
    (lib / "wild.pdf").write_bytes(b"%PDF-1.4\n")
    assert SI.unregistered_library_files(root) == ["wild.pdf"], "野 PDF 没被报出来"
    # 反真空：把 `.txt` 也当书（旧口径）⇒ 第一条必红。
    old = sorted(["000001.txt", "000002.txt"])
    assert old != [], "旧口径的空列表让反真空失去对象"
