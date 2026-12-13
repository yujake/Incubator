# -*- coding: utf-8 -*-
"""证据面全字段档（`?table=<栏>&full=1`）按页取的判据：四条成对。

## 现场（真机 `projects/my-research-3`，2026-12-12 12:49 只读取证）

「取全部（整表，慢）」点下去之后整面 11/11 栏已回，其中两栏是「未读出」：
命题台账那一栏抬头写着 `0 条 · 共 0 条`、三态 `statements：未读出`。

改前这一档发的就是 `?table=<栏>&full=1`：后端在一次请求里把整表 + 全字段算完。
代价只取决于行数 —— 同一份读口在 `my-research-3` 的 185 行「命题」上是 1.42 s，在
`task-hw-loc-1` 的 582 行上是 40.6 s（同一台机、同一条代码路径）。8 s 时限到点，
重栏就被判成「这一栏没查成」，于是"取全部"只对小栏可用 —— 用户点它想看完，实际
只对小栏成立。

## 选的分页档与理由

选分页：`?table=<栏>&full=1` 现在按页给行（缺省一页 `FULL_PAGE_ROWS` 行，
`?offset=` 接着取）。理由有没有落点的判据就是下面 ③ 与 ① 的一对读数：分页之后
单请求的代价被页大小钉住（与行数无关），而"一次算完整表"在同一份盘上会跨过同一条
时限。另外两档不行：调大预算治不了根（行数再涨还会超，`task-hw-loc-1` 已经 40.6 s），
后台算 + 轮询让用户等（这一面本来就是"点一下要看见"的读数面）。

## 四条判据

| 判据 | 读数 |
|---|---|
| ① 正控 | 全字段档第一页：`rows` 是前 `FULL_PAGE_ROWS` 行、`rows_total` 是真实总数（不是 0）、`rows_mode="page"`，且在 8 s 预算内；逐行读数那一层只被交到 50 行（不是 185） |
| ② 正控 | 接着取：`offset` 与上一页的 `rows_offset + rows.length` 对得上；四页拼起来与全量逐行相等、无重复（185 = 50 + 50 + 50 + 35） |
| ③ 反真空 | 把分页摘掉（`FULL_PAGE_ROWS = 0` ⇒ 一次全量）⇒ 同一份盘、同一请求到点红；正控侧（同一时限下一页）仍绿 |
| ④ 三态 | 某一页真读不出来 ⇒ 只有那一页的 `unreadable`（`rows_offset` 说出是哪一页、`rows_total` 是 `null` 不是 0）；已取到的行在页面上留着（前端那一半在转轮里数行） |

## 计时为什么这么写（AGENTS R5）

① 的页在夹具上是几十毫秒，断言 `< 8 s` 只是"没到点"；真正有牙齿的是 ③：
同一份盘、同一批行，摘掉分页就跨过同一条时限。③ 里的每行代价用 `time.sleep`
造（`0.02 s/行`：介于真机实测的两端 —— `my-research-3` 的 7.7 ms/行与
`task-hw-loc-1` 一页 50 行折出来的约 47 ms/行），时限取 2 s（真机 8 s 的 1/4）。
判的是"一次算完 185 行会跨过同一条时限、而一页不会"这条关系，不是某个绝对秒数；
真机 8 s 下的实测读数（582 行 40.6 s > 8 s）在交付报告里。

造慢必须用 `sleep` 不能忙等：纯 Python 忙等持 GIL，同进程里那台服务的 `join(budget)`
会被饿住，超时面根本回不来（`test_webui_evidence_columns` 的同一课）。
"""
from __future__ import annotations

import http.client
import json
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import pytest

import nodejs as NODE

from agentflow.store import Store
from agentflow.webui import readers as RD

#: 真机规模：`projects/my-research-3` 的命题台账在事故那一刻是 185 行（同一次只读取证）。
FULL_TOTAL = 185

#: ③ 里每行的代价（秒）：介于真机实测的 7.7 ms/行与约 47 ms/行之间（见模块头）。
PER_ROW_SEC = 0.02

#: ③ 用的时限（秒）：真机 8 s 的 1/4，配合 185 行 / 50 行两档 ⇒ 一次全量 3.7 s 红、
#: 一页 1.0 s 绿。真机那 8 s 的数在这里：模块头（582 行 40.6 s）。
TIGHT_BUDGET_SEC = 2.0

#: 被测模块（页面 `Evidence.tsx` 调的就是它这一份）。
COLUMNS_MODULE = NODE.UI / "src" / "evidenceColumns.ts"


# ====================================================================== 装置：真机规模的工作区
def _seed_workspace(root: Path) -> Path:
    """造一份"命题台账 185 行"的工作区（夹具里唯一要的规模）。

    为什么铺真机那个行数：这条缺陷的形状是"代价随行数涨"，20 行的小夹具上
    一次全量与一页都很快 —— 判据就没有落脚点。铺行只写形状与真机历史行同形的
    字段（`bits={}`、没有台账），读侧照常按现算判它未签。
    """
    from agentflow import schema as S

    st = Store(root)
    st.init()
    with st.tx("statements", actor="secretary-B") as tx:
        for i in range(FULL_TOTAL):
            sid = tx.alloc_id(S.TABLES["statements"]["id_kind"])
            tx.upsert("statements", {
                "stmt_id": sid,
                "origin": "own_result",
                "kind": "conjecture",
                "statement_full": f"夹具命题 {i}：任给一个群，它的阶整除某个数。",
                "statement_text": f"夹具命题 {i}",
                "proof_text": f"夹具证明 {i}",
                "status": "active",
                "created_at": S.now_iso(),
                "created_by": "secretary-B",
                "quote_verified": None,
                "quote_reason": "夹具：直接铺行（历史形态：无 V 签）",
                "bits": {},
            })
    return root


@pytest.fixture
def full_ws(tmp_path: Path) -> Path:
    """真机规模（185 行命题）的临时工作区。"""
    return _seed_workspace(tmp_path / "ws")


@contextmanager
def _server(root: Path) -> Iterator[str]:
    """在临时端口上起一个真实的 web 服务（判据走 HTTP，不走函数调用）。"""
    from agentflow import webui as W

    srv = W.serve(root, host="127.0.0.1", port=0, csrf_token="fullpage0123456789")
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"{srv.server_address[0]}:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5.0)


def _get(base: str, path: str) -> tuple[int, dict[str, Any], float]:
    """一次 GET：返回 `(状态码, JSON, 墙钟秒数)`。"""
    conn = http.client.HTTPConnection(base, timeout=60)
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


@contextmanager
def _record_handed_rows(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[int]]:
    """记下逐行读数那一层每次被交到几行（分页真正生效的地方）。

    这条读数是"一次只算一页"的唯一机器证据：只看响应的行数，把切片挪到读数之后
    也能得到同样的响应（代价却还是整表）。所以 ① 与 ③ 都读它。
    """
    seen: list[int] = []
    original = RD._column_page_readings

    def wrapper(root_p, store, key, rows):
        seen.append(len(rows))
        return original(root_p, store, key, rows)

    monkeypatch.setattr(RD, "_column_page_readings", wrapper)
    yield seen


def _full_rows(root: Path) -> list[dict]:
    """全量（不分页）那一份：判据拿它当"同一批行"的对照。"""
    return list(RD.evidence_column(root, "statements")["rows"])


def _ids(rows: list[dict]) -> list[str]:
    return [str(row.get("stmt_id") or "") for row in rows]


# ====================================================================== ① 第一页
def test_the_full_fields_first_page_is_one_page_and_says_the_real_total(
        full_ws: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """① 正控：全字段档第一页是一页、总数是真的、逐行读数只被交到这一页。

    三个读数缺一都不算钉住：`rows` 是前 50 行（不是随机 50 行）、`rows_total` 是
    185（不是 0、也不是"这一页几行"）、`_column_page_readings` 只收到 50 行
    （切片在读数之前 —— 否则响应一样而代价仍是整表）。
    """
    everything = _full_rows(full_ws)
    assert len(everything) == FULL_TOTAL, len(everything)
    with _record_handed_rows(monkeypatch) as handed:
        with _server(full_ws) as base:
            code, got, sec = _get(base, "/api/evidence?table=statements&full=1")
    assert code == 200, (code, got)
    assert got["table"] == "statements", got
    assert got["tri"] == "computed", got
    assert got["rows_fields"] == "full", got
    assert got["rows_mode"] == "page", got
    assert got["rows_limit"] == RD.FULL_PAGE_ROWS, got
    assert got["rows_offset"] == 0, got
    assert len(got["rows"]) == RD.FULL_PAGE_ROWS, len(got["rows"])
    assert _ids(got["rows"]) == _ids(everything[:RD.FULL_PAGE_ROWS]), (
        "第一页不是全量那一份的前 N 行 —— 页与全量不是同一批行")
    assert got["rows_total"] == FULL_TOTAL, (
        f"`rows_total` 是这一栏的真实总行数（{FULL_TOTAL}），不是 0 / 也不是这一页几行："
        f"{got['rows_total']!r}")
    assert handed == [RD.FULL_PAGE_ROWS], (
        f"逐行读数被交到的行数应是 {RD.FULL_PAGE_ROWS}（一次只算一页），实际 {handed}")
    assert sec < RD.EVIDENCE_COLUMN_TIMEOUT_SEC, (
        f"第一页 {sec:.3f}s 超过了这一栏的预算 {RD.EVIDENCE_COLUMN_TIMEOUT_SEC}s")
    # 显式 `limit=0` 不再是"一次算完整表"的入口（这一档没有那个档）。
    with _record_handed_rows(monkeypatch) as handed_zero:
        with _server(full_ws) as base:
            code0, got0, _sec0 = _get(base, "/api/evidence?table=statements&full=1&limit=0")
    assert code0 == 200, code0
    assert len(got0["rows"]) == RD.FULL_PAGE_ROWS, len(got0["rows"])
    assert got0["rows_total"] == FULL_TOTAL, got0["rows_total"]
    assert handed_zero == [RD.FULL_PAGE_ROWS], handed_zero


# ====================================================================== ② 加载更多
def test_each_next_page_continues_the_window_with_no_duplicates(full_ws: Path) -> None:
    """② 正控：一页一页取完 —— `offset` 对得上、四页拼起来与全量逐行相等、无重复。

    页起点由服务端回的 `rows_offset + rows.length` 推（前端同一个口径），所以这里
    按那条口径走：0 → 50 → 100 → 150，最后一页 35 行。任何一页错位（少给、重给、
    顺序变）都会在"拼起来与全量逐行相等"上红。
    """
    everything = _full_rows(full_ws)
    pages: list[dict[str, Any]] = []
    with _server(full_ws) as base:
        offset = 0
        code, first, _sec = _get(base, "/api/evidence?table=statements&full=1")
        assert code == 200 and first["tri"] == "computed", (code, first)
        pages.append(first)
        offset = first["rows_offset"] + len(first["rows"])
        while offset < first["rows_total"]:
            code, got, _sec = _get(
                base, f"/api/evidence?table=statements&full=1&offset={offset}")
            assert code == 200, (code, got)
            assert got["tri"] == "computed", got
            assert got["rows_offset"] == offset, (
                f"这一页的起点应是 {offset}，服务端说是 {got['rows_offset']}")
            assert got["rows_total"] == FULL_TOTAL, got["rows_total"]
            assert got["rows"], f"offset={offset} 这一页空了，而 total 是 {FULL_TOTAL}"
            pages.append(got)
            offset = got["rows_offset"] + len(got["rows"])
    assert [len(page["rows"]) for page in pages] == [50, 50, 50, 35], (
        f"四页的行数应是 50/50/50/35，实际 {[len(page['rows']) for page in pages]}")
    joined = [row for page in pages for row in page["rows"]]
    assert len(joined) == FULL_TOTAL, len(joined)
    assert _ids(joined) == _ids(everything), "拼起来与全量不是逐行相等（错位/漏行/顺序变）"
    assert len(set(_ids(joined))) == FULL_TOTAL, (
        f"拼起来有重复行：{FULL_TOTAL} 行里只有 {len(set(_ids(joined)))} 个不同的命题号")
    # 越界那一页：合法结果（0 行），`rows_total` 照旧说真话 —— 不许折算成"这一栏是空的"。
    with _server(full_ws) as base:
        code, beyond, _sec = _get(
            base, f"/api/evidence?table=statements&full=1&offset={FULL_TOTAL}")
    assert code == 200, code
    assert beyond["rows"] == [], beyond["rows"]
    assert beyond["rows_total"] == FULL_TOTAL, beyond["rows_total"]
    assert beyond["tri"] == "computed", beyond


# ====================================================================== ③ 反真空
def test_taking_the_page_out_turns_the_first_page_criterion_red(
        full_ws: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 反真空：摘掉分页（`FULL_PAGE_ROWS = 0`）⇒ 同一请求到点红；正控侧仍绿。

    两侧同盘、同一批行、同一个时限（`TIGHT_BUDGET_SEC`）、同一份每行代价：
    一页 50 行算得完，一次 185 行算不完。这就是"分页是这一改的落点"的那条读数 ——
    只看响应形状的话，把切片挪到读数之后也能骗过去（`_record_handed_rows` 同时看
    交到逐行读数那一层的行数）。
    """
    original = RD._column_page_readings

    def slow(root_p, store, key, rows):
        # 造慢用 sleep（不持 GIL）：服务端那个 `join(budget)` 才到得了点。
        time.sleep(PER_ROW_SEC * len(rows))
        return original(root_p, store, key, rows)

    monkeypatch.setattr(RD, "_column_page_readings", slow)
    monkeypatch.setattr(RD, "EVIDENCE_COLUMN_TIMEOUT_SEC", TIGHT_BUDGET_SEC)
    with _server(full_ws) as base:
        code, page, sec = _get(base, "/api/evidence?table=statements&full=1")
        assert code == 200, (code, page)
        assert page["tri"] == "computed", (
            f"正控侧（一页 {RD.FULL_PAGE_ROWS} 行）在 {TIGHT_BUDGET_SEC}s 内没算完：{page}")
        assert len(page["rows"]) == RD.FULL_PAGE_ROWS, len(page["rows"])
        assert page["rows_total"] == FULL_TOTAL, page["rows_total"]
        assert sec < TIGHT_BUDGET_SEC, f"一页花了 {sec:.3f}s（时限 {TIGHT_BUDGET_SEC}s）"
        # 摘掉分页：这一档退回"一次把整表全字段算完"（旧形态）。
        monkeypatch.setattr(RD, "FULL_PAGE_ROWS", 0)
        code2, one_shot, sec2 = _get(base, "/api/evidence?table=statements&full=1")
    assert code2 == 200, (code2, one_shot)
    assert one_shot["tri"] == "unreadable", (
        f"一次算完 {FULL_TOTAL} 行（每行 {PER_ROW_SEC}s、时限 {TIGHT_BUDGET_SEC}s）"
        f"却没有被到点抓住：tri={one_shot['tri']} 用时 {sec2:.3f}s")
    assert one_shot["rows"] == [], one_shot["rows"]
    assert one_shot["rows_total"] is None, (
        f"到点那一份的 `rows_total` 必须是 null（不是 0）：{one_shot['rows_total']!r}")
    assert "这一栏没查成" in one_shot["reason"], one_shot["reason"]
    assert f"耗时 > {TIGHT_BUDGET_SEC:g} 秒" in one_shot["reason"], one_shot["reason"]


# ====================================================================== ④ 三态（服务端那一半）
def test_a_page_that_cannot_be_read_is_only_that_page(
        full_ws: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """④ 三态：某一页读不出来 ⇒ 只有那一页 `unreadable`，且点得出是哪一页。

    服务端那一半钉两件事：`rows_offset` 原样回显请求的那一页（页面据此知道该重试
    哪一页），`rows_total` 是 `null` 而不是 0（"这一页没查成"不等于"这一栏没有
    数据"）。已取到的行留在页面上是前端那一半，见转轮那条用例。
    """
    original = RD._column_page_readings

    def slow(root_p, store, key, rows):
        if rows and str(rows[0].get("stmt_id") or "") == "000050":
            # 只让"第二页"慢：它到点就是"这一页没查成"。
            time.sleep(PER_ROW_SEC * len(rows) * 20)
        return original(root_p, store, key, rows)

    monkeypatch.setattr(RD, "_column_page_readings", slow)
    monkeypatch.setattr(RD, "EVIDENCE_COLUMN_TIMEOUT_SEC", TIGHT_BUDGET_SEC)
    with _server(full_ws) as base:
        code_first, first, _sec_first = _get(
            base, "/api/evidence?table=statements&full=1")
        code_bad, bad, bad_sec = _get(
            base, f"/api/evidence?table=statements&full=1&offset={RD.FULL_PAGE_ROWS}")
        code_third, third, _sec_third = _get(
            base, f"/api/evidence?table=statements&full=1&offset={RD.FULL_PAGE_ROWS * 2}")
    assert code_first == 200 and first["tri"] == "computed", (code_first, first)
    assert len(first["rows"]) == RD.FULL_PAGE_ROWS, len(first["rows"])
    assert first["rows_total"] == FULL_TOTAL, first["rows_total"]
    assert code_bad == 200, (code_bad, bad)
    assert bad["tri"] == "unreadable", bad
    assert bad["rows"] == [], bad["rows"]
    assert bad["rows_offset"] == RD.FULL_PAGE_ROWS, (
        f"到点那一页要把 `rows_offset` 原样回显（{RD.FULL_PAGE_ROWS}），"
        f"实际 {bad['rows_offset']!r}")
    assert bad["rows_total"] is None, bad["rows_total"]
    assert "这一栏没查成" in bad["reason"], bad["reason"]
    assert bad_sec < TIGHT_BUDGET_SEC + 0.5, (
        f"到点那一页拖了 {bad_sec:.3f}s（时限 {TIGHT_BUDGET_SEC}s）")
    # 另一页照常：它自己的窗口与行都在（"只有那一页"不是"这一栏从此废了"）。
    assert code_third == 200 and third["tri"] == "computed", (code_third, third)
    assert third["rows_offset"] == RD.FULL_PAGE_ROWS * 2, third["rows_offset"]
    assert third["rows_total"] == FULL_TOTAL, third["rows_total"]
    assert third["rows"], third


# ====================================================================== 前端那一半
#: 假 hooks 运行时：只实现被测模块用到的那四个 hook。
#:
#: 语义按 React 的公开契约来（状态槽按调用顺序、依赖浅比较、effect 在提交后跑），
#: 渲染由判据同步驱动 —— 转轮自己决定什么时候再 `__render()`。
_FAKE_HOOKS = r"""
let hooks = [];
let cursor = 0;
let component = null;
let pending = [];
let dirty = false;

const depsEqual = (a, b) => {
  if (!Array.isArray(a) || !Array.isArray(b)) return false;
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 1) {
    if (!Object.is(a[i], b[i])) return false;
  }
  return true;
};

export function __setComponent(fn) {
  component = fn;
}

export function __render() {
  if (component === null) throw new Error("__setComponent 没被调用");
  let guard = 0;
  let out;
  do {
    dirty = false;
    cursor = 0;
    pending = [];
    out = component();
    for (const effect of pending) {
      const slot = hooks[effect.slot];
      if (slot.deps !== undefined && effect.deps !== null && depsEqual(slot.deps, effect.deps)) {
        continue;
      }
      if (typeof slot.cleanup === "function") slot.cleanup();
      slot.deps = effect.deps;
      slot.cleanup = null;
      const cleanup = effect.fn();
      slot.cleanup = typeof cleanup === "function" ? cleanup : null;
    }
    renderCount += 1;
    if (guard >= 200) throw new Error("渲染循环没落定");
    guard += 1;
  } while (dirty);
  return out;
}

let renderCount = 0;

export function __renderCount() {
  return renderCount;
}

function setAt(slot, value) {
  const next = typeof value === "function" ? value(slot.value) : value;
  if (Object.is(next, slot.value)) return;
  slot.value = next;
  dirty = true;
}

export function useState(initial) {
  const i = cursor;
  cursor += 1;
  if (hooks[i] === undefined) {
    hooks[i] = { kind: "state", value: typeof initial === "function" ? initial() : initial };
  }
  return [hooks[i].value, (value) => setAt(hooks[i], value)];
}

export function useRef(initial) {
  const i = cursor;
  cursor += 1;
  if (hooks[i] === undefined) {
    hooks[i] = { kind: "ref", value: { current: initial } };
  }
  return hooks[i].value;
}

export function useCallback(fn) {
  cursor += 1;
  return fn;
}

export function useEffect(fn, deps) {
  const i = cursor;
  cursor += 1;
  if (hooks[i] === undefined) {
    hooks[i] = { kind: "effect", deps: undefined, cleanup: null };
  }
  pending.push({ slot: i, fn, deps: Array.isArray(deps) ? deps.slice() : null });
}
"""

#: 转轮：`node runner.mjs <模块> <总行数> <页大小>`，往 stdout 打一份 JSON。
#:
#: 它做三件判据要用的事：数每一次取数的窗口（`offset` / `limit`）、按窗口回一页行、
#: 让指定的那一页"读不出来"。页面口径（`rows_total` / `rows_offset`）与后端一致。
_RUNNER = r"""
import * as H from "./fakeHooks.mjs";

const target = process.argv[2];
const TOTAL = Number(process.argv[3]);
const PAGE = Number(process.argv[4]);
const mod = await import(new URL(target, import.meta.url));

const calls = [];
const badOffset = { value: -1 };
const TIGHT = 8;

const row = (i) => ({ stmt_id: String(i).padStart(6, "0") });

const fetchColumn = (key, req) => {
  calls.push({ key, offset: req.offset, limit: req.limit, full: req.full });
  if (req.offset === badOffset.value) {
    return Promise.resolve({
      table: key, tri: "unreadable",
      reason: `这一栏没查成（耗时 > ${TIGHT} 秒）—— 只这一栏停在 unknown，其余栏照常出；这不是「没有数据」`,
      rows: [], rows_total: null, rows_mode: "page", rows_limit: req.limit,
      rows_offset: req.offset, rows_fields: "full", rows_omitted: {}, rows_clipped: {},
      rows_nested: {}, store_problems: [], elapsed_ms: 9999, deadline_sec: TIGHT,
    });
  }
  const end = Math.min(req.offset + req.limit, TOTAL);
  const rows = [];
  for (let i = req.offset; i < end; i += 1) rows.push(row(i));
  return Promise.resolve({
    table: key, tri: "computed", reason: "", rows,
    rows_total: TOTAL, rows_mode: "page", rows_limit: req.limit,
    rows_offset: req.offset, rows_fields: "full", rows_omitted: {}, rows_clipped: {},
    rows_nested: {}, store_problems: [], elapsed_ms: 1, deadline_sec: TIGHT,
  });
};

const describeFailure = (exc) => `没查成：${String((exc && exc.message) || exc)}`;

let version = 0;
H.__setComponent(() => mod.useEvidenceColumns(true, version, fetchColumn, describeFailure));

const flush = async () => {
  for (let i = 0; i < 64; i += 1) await Promise.resolve();
};
const settle = async () => {
  let out = H.__render();
  for (let round = 0; round < 4; round += 1) {
    await flush();
    out = H.__render();
  }
  return out;
};

const idsOf = (out) => Array.from(out.ev.statements).map((r) => r.stmt_id);
const unique = (list) => new Set(list).size;
const page = (out, key) => out.pages[key];

let out = await settle();
const firstWave = calls.slice();

const result = {
  firstWave,
  firstRows: idsOf(out).length,
  firstPage: { ...page(out, "statements") },
  firstTotal: out.ev.rows_total.statements,
};

// ① 加载更多：一页一次，起点由服务端窗口推。
out.loadMore("statements");
out = await settle();
const afterOne = calls.slice();
result.afterOneCalls = afterOne.slice(firstWave.length);
result.afterOneRows = idsOf(out).length;
result.afterOnePage = { ...page(out, "statements") };
result.afterOneIds = idsOf(out);

out.loadMore("statements");
out = await settle();
result.afterTwoCalls = calls.slice(afterOne.length);
result.afterTwoRows = idsOf(out).length;
result.afterTwoPage = { ...page(out, "statements") };
result.afterTwoIds = idsOf(out);

// ④ 某一页真读不出来：只记这一页，已取到的行一个不动、总数不清。
badOffset.value = page(out, "statements").next;
out.loadMore("statements");
out = await settle();
result.badPageCalls = calls.slice(afterOne.length + result.afterTwoCalls.length);
result.badPageRows = idsOf(out).length;
result.badPageIds = idsOf(out);
result.badPagePage = { ...page(out, "statements") };
result.badPageFlags = { ...out.flags.statements };
result.badPageTri = out.ev.statements_tri;

// 再点一次（那一页已经好了）：接着取完。
badOffset.value = -1;
out.loadMore("statements");
out = await settle();
result.afterFixRows = idsOf(out).length;
result.afterFixPage = { ...page(out, "statements") };
result.afterFixIds = idsOf(out);

result.uniqueIds = unique(idsOf(out));
result.statusCalls = calls.filter((c) => c.key === "statements").length;
process.stdout.write(JSON.stringify(result));
"""


def _run_paging(tmp: Path) -> dict[str, Any]:
    """转译被测模块、装上假 hooks，跑一遍"加载更多"的场景。"""
    tmp.mkdir(parents=True, exist_ok=True)
    NODE.write_module(tmp / "fakeHooks.mjs", _FAKE_HOOKS)
    NODE.write_module(tmp / "runner.mjs", _RUNNER)
    source = COLUMNS_MODULE.read_text(encoding="utf-8")
    src = tmp / "evidenceColumns.ts"
    src.write_text(source, encoding="utf-8", newline="\n")
    out = NODE.transpile(src, tmp / "evidenceColumns.mjs")
    js = out.read_text(encoding="utf-8")
    js = re.sub(r'from\s+["\']preact/hooks["\']', 'from "./fakeHooks.mjs"', js)
    assert 'from "./fakeHooks.mjs"' in js, (
        "转译后的模块没有换成假 hooks（装置漂了）：" + js[:400])
    out.write_text(js, encoding="utf-8", newline="\n")
    return NODE.run_json(
        tmp / "runner.mjs", out.name, str(FULL_TOTAL), str(RD.FULL_PAGE_ROWS),
        what="证据面全字段档的分页转轮没跑起来",
    )


def test_clicking_load_more_appends_the_next_page_and_keeps_the_rows_on_a_bad_page(
        tmp_path: Path) -> None:
    """②④ 前端那一半：点「加载更多」取下一页；某一页读不出来时已取到的行留着。

    读数：第一次的点法（每栏 `offset=0`、`limit=页大小`）、第二次的 `offset`、
    拼起来不重复；坏页之后行数不掉、总数不清、整栏 `flags.problem` 不变
    （坏的是那一页，不是这一栏）。
    """
    got = _run_paging(tmp_path)
    keys = got["firstWave"]
    assert len(keys) == len(RD.EVIDENCE_COLUMN_KEYS), keys
    assert all(call["offset"] == 0 and call["full"] is True for call in keys), keys
    assert all(call["limit"] == RD.FULL_PAGE_ROWS for call in keys), keys
    page = got["firstPage"]
    assert page["total"] == FULL_TOTAL, page
    assert page["next"] == RD.FULL_PAGE_ROWS, page
    assert page["hasMore"] is True, page
    assert got["firstRows"] == RD.FULL_PAGE_ROWS, got["firstRows"]
    assert got["firstTotal"] == FULL_TOTAL, got["firstTotal"]

    # ① 第一次「加载更多」：起点 == 上一页的窗口末尾，行数 +50。
    assert got["afterOneCalls"] == [
        {"key": "statements", "offset": RD.FULL_PAGE_ROWS,
         "limit": RD.FULL_PAGE_ROWS, "full": True},
    ], got["afterOneCalls"]
    assert got["afterOneRows"] == RD.FULL_PAGE_ROWS * 2, got["afterOneRows"]
    assert got["afterOnePage"]["next"] == RD.FULL_PAGE_ROWS * 2, got["afterOnePage"]
    assert len(set(got["afterOneIds"])) == len(got["afterOneIds"]), "第二页有重复行"

    # ② 第二次：起点继续往后，拼起来仍是全量那一份的顺序。
    assert got["afterTwoCalls"] == [
        {"key": "statements", "offset": RD.FULL_PAGE_ROWS * 2,
         "limit": RD.FULL_PAGE_ROWS, "full": True},
    ], got["afterTwoCalls"]
    assert got["afterTwoRows"] == RD.FULL_PAGE_ROWS * 3, got["afterTwoRows"]
    assert got["afterTwoIds"] == [f"{i:06d}" for i in range(RD.FULL_PAGE_ROWS * 3)], (
        "三页拼起来不是 000000…000149 的顺序")
    assert len(set(got["afterTwoIds"])) == len(got["afterTwoIds"]), "三页里有重复行"

    # ④ 坏页：那一页真读不出来 —— 只那一页红，已取到的 150 行一个不动。
    assert got["badPageCalls"] == [
        {"key": "statements", "offset": RD.FULL_PAGE_ROWS * 3,
         "limit": RD.FULL_PAGE_ROWS, "full": True},
    ], got["badPageCalls"]
    assert got["badPageRows"] == RD.FULL_PAGE_ROWS * 3, (
        f"某一页没查成却动了已取到的行：现在 {got['badPageRows']} 行")
    assert got["badPageIds"] == got["afterTwoIds"], "坏页之后已取到的行变了"
    bad = got["badPagePage"]
    assert bad["total"] == FULL_TOTAL, f"坏页把真实总数清掉了：{bad}"
    assert bad["next"] == RD.FULL_PAGE_ROWS * 3, f"坏页把下一页的起点推走了：{bad}"
    assert bad["hasMore"] is True, bad
    assert "这一栏没查成" in bad["problem"], bad
    assert bad["loading"] is False, bad
    assert got["badPageFlags"]["problem"] == "", (
        f"整栏被写成没查成（坏的是那一页，不是这一栏）：{got['badPageFlags']}")
    assert got["badPageTri"] == "computed", got["badPageTri"]

    # 那一页好了之后接着取完：185 = 50 x 3 + 35，且没有重复。
    assert got["afterFixRows"] == FULL_TOTAL, got["afterFixRows"]
    assert got["afterFixIds"] == [f"{i:06d}" for i in range(FULL_TOTAL)], (
        "取完之后拼起来不是 000000…000184 的顺序")
    assert got["uniqueIds"] == FULL_TOTAL, got["uniqueIds"]
    fixed = got["afterFixPage"]
    assert fixed["hasMore"] is False, fixed
    assert fixed["problem"] == "", fixed
    # 一共点了 4 次「加载更多」（每页一次），没有多取。
    assert got["statusCalls"] == 5, (
        f"命题那一栏一共取了 {got['statusCalls']} 次（首屏 1 + 加载更多 4）")
