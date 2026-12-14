# -*- coding: utf-8 -*-
"""六页面接线的判据（裁定 W1 A3）：每页一条 —— 真读数出现 + 空态 + 三态。
## 这一组守的是什么
契约判据 A–D（`tests/test_webui_contracts.py`）守的是「名字层」（端点集合、事件集合、类型键集合、路由集合）。它们全都可能绿着，而页面照样是空壳 ——
只要页面"声明了正确的端点却不读它的任何一栏"。这一组补的正是那一条：页面真的读到了那一栏，而且空态与三态都分得开。
每页一条用例，每条断言三件事（`draft/74 §3` 的矩阵逐行落）：
1. 「真读数出现」：页面声明的端点，在夹具工作区（`tests/conftest.py` 的
`make_artifacts_sample`，裁定 J2/K2）上真的读出东西来，而且页面源码里读的正是那些键（`_page_reads` 把页面源码里出现的契约键集合抓出来）；
2. 「空态」：换一份"合法但空"的工作区，读数仍是"读到了，里面是 0 行"，
页面里有一句空态文案（`EMPTY_WORDS` 逐页登记）；
3. 「三态」：把那一面的源改坏（写一行坏 JSON / 不给 `cap_usd` / 索引没建），
三态必须不是"算出来了"，而页面里必须把那个三态交给 `TriState`。
## 为什么"页面源码 + 后端读数"两头都验
只验后端：页面可以一个字都不读它（本批之前的空壳就是那样）。只验源码：源码里可以写着一个后端不存在的键（`tsc` 抓不到 —— 后端给的是 JSON）。两头一起验，中间那条链（端点 → 键 → 页面读的那一栏）才是通的。
## 负控
每一条判据的检查逻辑都抽成纯函数（`_page_reads` / `_empty_state_problems` /`_tri_state_problems`），负控喂改坏的输入字符串 ⇒ 当场报出来；
另外每条用例都带一个"真机负控"（`test_*_negative_control_*` 里的那几条），证明这个函数真的会红。
"""
from __future__ import annotations

import hashlib
import http.client
import json
import pathlib
import re
import threading
import time
from contextlib import contextmanager
from typing import Any, Iterator, Sequence

import pytest

from agentflow import sessions as SS
from agentflow.store import Store
from agentflow.webui import routes

#: 交付包根（`agentflow/`）。
REPO = pathlib.Path(__file__).resolve().parents[1]
UI_SRC = REPO / "ui" / "src"

#: 页面组件（九个导航页 + `Run` 详情页，共 10 个）的文件名 → 那一页那条（或那几条）端点
#: （2026-10-12：业主的预算窗口与监控加了后三页；2026-10-24：错误动作从首页那一栏独立成页，
#: 独立组件是 `RoleErrorsPage`）。
PAGES: dict[str, tuple[str, ...]] = {
    "Home": ("/api/state",),
    "RoleErrorsPage": ("/api/errors", "/api/errors/categories"),
    # 2026-11-02（业主裁定「甲」）：Run 页两格并排 —— 索引归索引（`/api/run-index`），
    # 未收工的趟另有从事件流现算的档案（`/api/run-digest`），两条是独立读数。
    "Run": ("/api/run/{sid}", "/api/run-index", "/api/run-digest"),
    "Evidence": ("/api/evidence",),
    "Artifacts": ("/api/artifacts",),
    # 2026-11-01（块 4）：这一页改成三块一次读（A 证明 / B 结构 / C 收工）；
    # `/api/acceptance` 仍在（兼容旧消费者），但页面不再用它。
    # 2026-11-21（READFIX-C）：页面重新接上 `/api/acceptance` —— 那一面的 3 条
    # `unknown` 验收格改前在页面上完全看不到（`api.getAcceptance` 全树无调用者）。
    "Acceptance": ("/api/package", "/api/acceptance"),
    "Machine": ("/api/machine",),
    "Budget": ("/api/budget",),
    "Live": ("/api/live", "/api/status-reports", "/api/usage"),
    # Help 页刻意不调端点：它讲的是"其余几页各自在看什么、要动手时该做什么"。
    # 这一格空着是声明，不是漏登记 —— 下面那条正控会把空元组也照常核一遍。
    "Help": (),
}

#: 每页必须读到的键（逐字对着 `draft/74 §3` 那一页的行；写错一个就红）。
PAGE_KEYS: dict[str, tuple[str, ...]] = {
    "Home": ("pending_questions", "sessions", "problems", "bad_lines", "last_kind",
             "ledger", "tables_note", "waiting_on"),
    # 错误动作页是一层薄壳：取数与画法都在 `components/RoleErrors.tsx` 里（一次全量扫描
    # 加一个「重新读」按钮），页面自己不读一个键。那一栏的键与空态由
    # `tests/test_ui_shows_role_error_counts.py` 的 b / d 两条把守。
    "RoleErrorsPage": (),
    # Run 那一页后半段十条是题 T2-a 的逐条事件（`api.getRunEvents` 那一块）：
    # 端点与类型由契约 A/C 钉，这里钉的是"页面真的读了它"。
    # 2026-10-12 追加 `switch_present`：停机那一栏接上了 `/api/live`（它是那一面的键）。
    "Run": ("runs", "report", "checkpoint", "unknown_usd", "drift", "usable",
            "orphans", "stop_reason", "spend", "events_span", "events_owned",
            "task_id", "spend_usd", "unattributed_usd",
            "events", "total", "from_index", "to_index", "truncated",
            "index", "kind", "ts", "shape", "ok", "usd", "switch_present",
            # 2026-11-02（裁定「甲」的档案格）：起止 / 步数 / 派活 / 验签 / 停止理由。
            # 这几格与索引格那几条是两条读数，页面两格并排、各读各的键。
            # 2026-11-02 晚（84 ②）：`signed` 拆成 `signed_proofs` 与 `sign_files`
            # —— 前者是已签证明位，后者是签文件份数，两格不许再共用一格。
            "start_ts", "end_ts", "unfinished", "dispatched", "verified",
            "signed_proofs", "sign_files", "stop_reasons",
            # 2026-11-21（READFIX-E）：步数的两个来源与出处必须上屏 ——
            # 只印一个 348，读的人会拿它当物理步数（实际 339）。
            "steps_source", "steps_physical", "steps_self_reported",
            "steps_self_reported_missing_runs"),
    "Evidence": ("statements", "conjectures", "experiments", "review_findings",
                 "relations", "verifications", "secretary", "quote_verified",
                 "counterexample_experiment_id"),
    "Artifacts": ("ledger", "ledger_verify", "handoffs", "checks", "style",
                  "products", "tasks", "run_dir", "sha_consistency"),
    # 2026-10-23（业主：sha 原文不显示，只显示一致不一致）：这一格原来钉的是
    # `sha256_now`（盘上现在那一版的哈希）。页面现在读的是 `sha_consistency`
    # （match / mismatch / unknown）—— 钉的位置没变，钉的东西换成了那个词。
    # 2026-11-01（块 4）：三块（A/B/C）与它们的行级键。`projectDir` 是块 1 的调用
    # 姿势（页面必须把项目根传下去，否则 aux 三格永远空）。`reportPath` 不在这一格里：
    # 2026-11-22（`draft/197` §十四 ①）起页面不再自算报告缺省，缺省的真身在
    # `cli.DEFAULT_REPORT_REL`（页面抄一份就会在迁移当天把 `report_shape` 读成"没写"）。
    "Acceptance": ("projectDir", "proofs", "structure", "closing",
                   "review_states", "rows", "vsign", "receipt", "c3",
                   "paper", "checks", "ledger", "findings",
                   "gates", "machine", "cost", "runtime", "content",
                   # 2026-11-02（84 ④）：machine_pass=false 的两条来源必须上屏 ——
                   # 格失败与 blocker 分开读、分开画（空 blockers 不等于"门没拦住"）。
                   "blockers", "blocking_cells", "machine_pass_cause",
                   "failed", "unchecked", "source", "sources",
                   # 2026-11-21（READFIX-C）：`/api/acceptance` 那一面重新上屏 ——
                   # `criteria` / `details` / `unchecked` 是用户必须看到的三档。
                   "criteria", "details",
                   # READFIX-B/D-10：pass+warning 与 na 格各有一栏。
                   "warnings", "na_cells"),
    # R90 追加三个：形式化开关本身（`lean_enabled`）、它的来源（`lean_enabled_source`）
    # 与当前模式（`formal_mode`）—— 只看 `lean_ready` 会把"用户关掉了"读成"没装"。
    "Machine": ("provers", "mathlib", "lean_ready", "can_do_formal", "settings",
                "configured", "lean_enabled", "lean_enabled_source", "formal_mode"),
    # 三页新的（2026-10-12）：各钉住"这一页真的读了那一面的哪几栏"。
    "Budget": ("total_usd", "spent_usd", "remaining_usd", "exceeded", "source",
               "added", "added_count", "by_role", "by_scope", "spent_tri",
               "spent_reason", "problem", "entries", "tokens"),
    "Live": ("answer", "running", "live", "unreadable_sessions", "switch_present",
             "switch", "history", "interrupts", "reports", "count", "dir",
             "spent",
             # 2026-11-21（READFIX-A）：未收尾的两档与 tasks 那一格的三态必须上屏。
             "stale_rows", "unclosed_running", "unclosed_stale",
             "tasks_running_tri", "unclosed_loops_tri"),
    "Help": (),
}

#: 逐条事件那一块必须写死的那句话（题 T2-a 的三态纪律：`unreadable` 不许渲染成
#: 一张空列表）。它是这一块的负控唯一抓得住的字符串 —— 抽掉它，页面就把
#: "没查成"与"这一趟没有事件"画成一个样子。
EVENTS_TRI_WORD = "不是一张空列表"

#: 每页必须出现的那句空态文案（"读到了，里面是 0"那一档，不是"没查成"）。
EMPTY_WORDS: dict[str, str] = {
    "Home": "暂无待回答的问题（合法初态",
    "Run": "这一段会话里一趟都没有",
    "Evidence": "暂无命题（已读出）",
    "Artifacts": "暂无产物台账行",
    "Acceptance": "还没有可查的正文",
    "Machine": "探测读数里一格都没有",
    "Budget": "暂无追加或重设记录",
    "Live": "会话面：没有在跑的循环",
    # Help 页没有读数，也就没有空态文案（那一格对它不适用）。
    "Help": "",
}

#: 每页必须把三态交给组件的证据：`TriState` 这个标识符必须出现在页面源码里。
TRI_TOKEN = "TriState"


# ====================================================================== 读源码
def _page_text(name: str) -> str:
    """一页的源码（不在盘上就 skip —— 理由里写明）。"""
    path = UI_SRC / "pages" / f"{name}.tsx"
    if not path.is_file():
        pytest.skip(f"前端那一页还没落地：{path.name} 不在盘上")
    return path.read_text(encoding="utf-8")


#: 块注释与整行注释（这一组判据只处理这两种；行尾注释在这一批的六个页面里没有）。
#: 为什么不用"逐字符扫引号"的那一版（`test_webui_contracts.py` 里那一种）：页面的
#: JSX 正文里有中文引号对（`标明"夹具样本"`），逐字符扫会把正文里的一对引号当成
#: 一段字符串，于是代码被整段吞掉，判据会以"页面什么都没读"的形态假红。
#: 实测：Artifacts 页 10413 字节被吞成 2179 字节（2026-10-07）。
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_LINE_COMMENT = re.compile(r"^[ \t]*//.*$", re.M)


def _strip_js_comments(text: str) -> str:
    """剥掉块注释与整行注释（理由见上一条注释）。"""
    return _LINE_COMMENT.sub("", _BLOCK_COMMENT.sub("", text))


#: 一次字段访问：`x.key` / `x?.key` / `x["key"]` 都算。
_READ = re.compile(r"[.?\[]\s*[\"']?([A-Za-z_][A-Za-z0-9_]*)[\"']?\s*\]?")
#: 表格列声明：`{ key: "events_span", ... }` 也算"这一页读了那一栏"。
_READ_COLUMN = re.compile(r"\bkey:\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']")
#: 对象字面量的属性名：`api.getAcceptance({ capUsd: cap })` 那一档。
_READ_PROP = re.compile(r"[\{,]\s*([A-Za-z_][A-Za-z0-9_]*)\s*:")


def _page_reads(text: str) -> set[str]:
    """页面源码里出现过的字段名集合（剥注释后）。"""
    body = _strip_js_comments(text)
    return ({m.group(1) for m in _READ.finditer(body)}
            | {m.group(1) for m in _READ_COLUMN.finditer(body)}
            | {m.group(1) for m in _READ_PROP.finditer(body)})


def _read_problems(page: str, text: str, keys: Sequence[str]) -> list[str]:
    """页面没读到某些契约键 ⇒ 逐条报出来。"""
    got = _page_reads(text)
    return [f"{page} 页没有读 {key}" for key in keys if key not in got]


def _empty_state_problems(page: str, text: str, words: str) -> list[str]:
    """页面里没有那句空态文案 ⇒ 报出来（空态与"没查成"必须各有一句话）。"""
    if words not in _strip_js_comments(text):
        return [f"{page} 页没有那句空态文案：{words!r}"]
    return []


def _tri_state_problems(page: str, text: str) -> list[str]:
    """页面没有把三态交给 `TriState` ⇒ 报出来。"""
    body = _strip_js_comments(text)
    if TRI_TOKEN not in body:
        return [f"{page} 页里没有 {TRI_TOKEN}（三态没有落点）"]
    return []


def _events_unreadable_problems(page: str, text: str) -> list[str]:
    """逐条事件那一块有没有把"没查成"与"一张空列表"分开（题 T2-a 的三态纪律）。

    两件事一起查：那句写在三态分支里的说明（`EVENTS_TRI_WORD`）在不在，以及这一块
    读没读 `events` 这一栏。只查前者会被"别处也写了这句话"蒙过去，只查后者会被
    "把读数当数组直接渲染"蒙过去 —— 两条一起才说明得了问题。
    """
    problems: list[str] = []
    body = _strip_js_comments(text)
    if EVENTS_TRI_WORD not in body:
        problems.append(f"{page} 页的逐条事件那一块没有"
                        f"「{EVENTS_TRI_WORD}」这句（三态会被画成一档）")
    if "events" not in _page_reads(text):
        problems.append(f"{page} 页的逐条事件那一块没有读 events")
    return problems


# ====================================================================== 夹具
def _bare_workspace(tmp: pathlib.Path) -> pathlib.Path:
    """一份"合法但空"的工作区：表文件都在盘上（`init` 建的），一行数据都没有。"""
    root = tmp / "bare"
    root.mkdir()
    Store(root).init()
    return root


def _broken_workspace(tmp: pathlib.Path, artifacts_ws: pathlib.Path) -> pathlib.Path:
    """把夹具工作区抄一份，再往一场会话里写一行坏 JSON。"""
    import shutil

    root = tmp / "broken"
    shutil.copytree(artifacts_ws, root)
    sess = sorted((root / "sessions").glob("*.jsonl"))[0]
    with open(sess, "a", encoding="utf-8") as fh:
        fh.write("{ 这一行不是 JSON\n")
    return root


def _workspace_with_a_paper(tmp: pathlib.Path, artifacts_ws: pathlib.Path) -> pathlib.Path:
    """夹具工作区 + 一份真的论文包（`main.tex` / `main.pdf` / 编译回执）。

    为什么要造这一份：`reviewaccept._auxiliary` 的 `tex_sha256` / `pdf_pages` /
    `receipt_matches_tex` 三格只有在给到项目根时才读得出值。块 1 修的正是
    "页面没把项目根传下去"，所以判据必须有一份"传了就该有五格"的现场；
    原来的 `artifacts_ws` 没有主稿，只能证明"没传时是空"，证明不了另一半。
    """
    import shutil

    import fitz  # PyMuPDF：只用来造一页合法 PDF（读页数走 `extract.page_count`）

    root = tmp / "paper-ws"
    shutil.copytree(artifacts_ws, root)
    # 论文包落点从 `papercompile.package_dir` 取（2026-11-22 从 `out/paper/` 挪到
    # `out/package/`）：夹具抄一份旧字面量，`receipt_matches_tex` 就永远是 unknown。
    from agentflow import papercompile as PC

    pkg = PC.package_dir(root)
    pkg.mkdir(parents=True, exist_ok=True)
    tex = pkg / "main.tex"
    tex.write_text(
        "\\documentclass{article}\n\\begin{document}\n"
        "\\section{夹具}\n\\begin{theorem}夹具定理。\\end{theorem}\n"
        "\\begin{proof}夹具证明。\\end{proof}\n\\end{document}\n",
        encoding="utf-8")
    pdf = pkg / "main.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(str(pdf))
    doc.close()
    (pkg / "COMPILE-RECEIPT.json").write_text(
        json.dumps({"tex_sha256": hashlib.sha256(tex.read_bytes()).hexdigest(),
                    "pages": 1, "engine": "fixture", "exit_codes": [0, 0]},
                   ensure_ascii=False), encoding="utf-8")
    return root


@contextmanager
def _server(root: pathlib.Path) -> Iterator[str]:
    """在临时端口上起一个真实的 web 服务（判据走 HTTP，不走函数调用）。

    为什么必须走 HTTP：页面读的是端点，不是 Python 函数。只调 `readers.*` 的话，
    "端点没登记进 ROUTES"这一类缺陷（B 线六面最初就是这样）会被判据整片漏掉。
    """
    from agentflow import webui as W

    srv = W.serve(root, host="127.0.0.1", port=0, csrf_token="pagestoken0123456789")
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"{srv.server_address[0]}:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5.0)


def _get(base: str, path: str) -> tuple[int, dict[str, Any], str]:
    """一次 GET：返回 `(状态码, 解出来的 JSON（不是 JSON 就是空 dict）, 正文)`。"""
    conn = http.client.HTTPConnection(base, timeout=20)
    try:
        conn.request("GET", path, headers={"Accept": "application/json"})
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except ValueError:
            body = {}
        return resp.status, body if isinstance(body, dict) else {"_list": body}, raw
    finally:
        conn.close()


# ====================================================================== 1 Home
def test_home_page_reads_the_global_pending_panel(
        artifacts_ws: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """Home：真读数（待答 1 条 + 一段会话 + 台账）· 空态 · 三态（坏行 ⇒ unreadable）。

    正控读的是端点：`GET /api/state` 在夹具工作区上必须给出
    `pending_questions`（全局，不按会话过滤）与 `sessions` 的真行；负控读的是
    `_read_problems` 的输入（页面源码少读一个契约键 ⇒ 必须报）。
    """
    text = _page_text("Home")
    assert _read_problems("Home", text, PAGE_KEYS["Home"]) == [], (
        _read_problems("Home", text, PAGE_KEYS["Home"]))
    assert _empty_state_problems("Home", text, EMPTY_WORDS["Home"]) == []
    assert _tri_state_problems("Home", text) == []

    with _server(artifacts_ws) as base:
        code, snap, _raw = _get(base, "/api/state")
        assert code == 200, code
        pending = snap["pending_questions"]
        assert len(pending) >= 1, "夹具里那条没答的提问没读出来"
        assert pending[0]["sid"] and pending[0]["qid"], pending[0]
        assert set(pending[0]) >= {"qid", "sid", "role", "text", "options", "multi",
                                  "ts", "timeout_sec", "index"}, sorted(pending[0])
        assert len(snap["sessions"]) >= 1, snap["sessions"]
        assert snap["sessions"][0]["bad_lines"] == 0, snap["sessions"][0]
        assert snap["problems"] == [], snap["problems"]
        assert snap["ledger"]["events"] is not None, snap["ledger"]
        assert snap["ledger"]["tables_note"] != "", snap["ledger"]

        empty = _bare_workspace(tmp_path)
    with _server(empty) as base:
        _code, snap0, _raw = _get(base, "/api/state")
        assert snap0["pending_questions"] == [], snap0["pending_questions"]
        assert snap0["problems"] == [], (
            "空工作区是「读到了，里面是空的」—— 不许被读成「没查成」")

    broken = _broken_workspace(tmp_path, artifacts_ws)
    with _server(broken) as base:
        _code, snap1, _raw = _get(base, "/api/state")
        assert snap1["problems"], "写坏一行之后 problems 必须非空（没查成不是「没有」）"
        assert snap1["sessions"][0]["bad_lines"] == 1, snap1["sessions"][0]


def test_home_negative_control_catches_a_page_that_reads_nothing() -> None:
    """负控（Home）：把页面源码抽成"只声明端点、不读任何键"的样子 ⇒ 三类都必须报。"""
    shell = 'const ENDPOINTS = { state: "/api/state" };\nexport function Home() { return null; }\n'
    assert _read_problems("Home", shell, PAGE_KEYS["Home"]), "少读键却没报"
    assert _empty_state_problems("Home", shell, EMPTY_WORDS["Home"]), "少空态却没报"
    assert _tri_state_problems("Home", shell), "没有三态落点却没报"


# ====================================================================== 2 Run
def test_run_page_reads_the_timeline_and_the_index(
        artifacts_ws: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """Run：真读数（一趟 + 检查点 + 交付说明）· 索引对账 · 空态 · 三态。

    索引那一栏是裁定 O2 的页面消费端：索引建好且与事件一致 ⇒ `tri=computed`；
    手改索引一个字节 ⇒ `drift` 非空且 `tri != computed`（页面据此显红）。
    """
    text = _page_text("Run")
    assert _read_problems("Run", text, PAGE_KEYS["Run"]) == [], (
        _read_problems("Run", text, PAGE_KEYS["Run"]))
    assert _empty_state_problems("Run", text, EMPTY_WORDS["Run"]) == []
    assert _tri_state_problems("Run", text) == []

    sid = "fix-sid"
    with _server(artifacts_ws) as base:
        code, view, _raw = _get(base, f"/api/run/{sid}")
        assert code == 200, code
        assert view["tri"] == "computed", view
        assert len(view["runs"]) == 1, view["runs"]
        run = view["runs"][0]
        assert {"steps", "llm_calls", "usd", "unknown_usd", "stop_reason",
                "waiting_on", "events_span", "events_owned"} <= set(run), sorted(run)
        assert view["report"]["status"] == "ok", view["report"]["status"]
        assert view["report"]["text"] != "", "夹具的交付说明有正文，读出来是空的"
        ck = view["checkpoint"]
        assert isinstance(ck, dict), ck
        assert ck["spend"]["usd"] == 0.25, ck["spend"]

        # 索引还没建 ⇒ unreadable（不是「对上了」，也不是「0 处不一致」）
        code_i, idx, _raw = _get(base, "/api/run-index")
        assert code_i == 200, code_i
        assert idx["tri"] == "unreadable" and idx["usable"] is False, idx
        assert idx["index"] is None, idx

        # 建好索引 ⇒ computed 且 drift 为空
        SS.rebuild_run_index(artifacts_ws)
        _code, idx2, _raw = _get(base, "/api/run-index")
        assert idx2["tri"] == "computed", idx2
        assert idx2["usable"] is True and idx2["drift"] == [], idx2
        assert idx2["index"]["sessions"][sid]["last_end_index"] == 2, idx2["index"]

        # 手改索引一个字节 ⇒ drift 非空 + tri 不是 computed（页面显红的那一格）
        path = SS.run_index_path(artifacts_ws)
        path.write_text(path.read_text(encoding="utf-8").replace('"steps": 1', '"steps": 99'),
                        encoding="utf-8")
        _code, idx3, _raw = _get(base, "/api/run-index")
        assert idx3["tri"] != "computed", idx3
        assert idx3["drift"], idx3
        assert idx3["usable"] is False, idx3

    # 空态：会话不在盘上 ⇒ run_view 是 unreadable（sid 是调用方给的，找不到就是没查成）
    empty = _bare_workspace(tmp_path)
    with _server(empty) as base:
        _code, none_view, _raw = _get(base, f"/api/run/{sid}")
        assert none_view["tri"] == "unreadable", none_view
        assert none_view["runs"] == [] and none_view["checkpoint"] is None, none_view
        assert none_view["report"]["status"] == "missing", none_view["report"]

    # 三态：坏行 ⇒ 整面 unreadable，而读得出来的那几栏照常给行
    broken = _broken_workspace(tmp_path, artifacts_ws)
    with _server(broken) as base:
        _code, bad_view, _raw = _get(base, f"/api/run/{sid}")
        assert bad_view["tri"] == "unreadable", bad_view
        assert bad_view["reason"] != "", bad_view
        assert len(bad_view["runs"]) == 1, bad_view["runs"]


def test_run_negative_control_catches_a_page_without_the_index_column() -> None:
    """负控（Run）：页面不读索引那两栏 / 不读报告那一栏 ⇒ 必须报。"""
    shell = 'api.getRun(sid); // 只取一趟详情\n'
    assert _read_problems("Run", shell, PAGE_KEYS["Run"]), "少读键却没报"
    assert _read_problems("Run", shell, ("drift",)) == ["Run 页没有读 drift"]
    assert _tri_state_problems("Run", shell), "没有 TriState 却没报"


def test_run_page_replays_the_events_one_by_one(
        artifacts_ws: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """Run（题 T2-a）：逐条事件那一块读真数据 · 分页 · 三态。

    正控三半：① 页面源码真的读了那一块的键（`PAGE_KEYS["Run"]` 后半段）；
    ② 端点走真实 HTTP 给出四条事件与自洽的游标区间；③ 续取那一页确实接得上
    （`since_index` 用上一页的 `to_index`）。三态那一半在下面那条负控里。
    """
    text = _page_text("Run")
    assert _read_problems("Run", text, PAGE_KEYS["Run"]) == [], (
        _read_problems("Run", text, PAGE_KEYS["Run"]))
    assert _events_unreadable_problems("Run", text) == [], (
        _events_unreadable_problems("Run", text))

    with _server(artifacts_ws) as base:
        code, got, _raw = _get(base, "/api/run/fix-sid/events")
        assert code == 200, code
        assert got["tri"] == "computed", got
        assert got["total"] == 4 and (got["from_index"], got["to_index"]) == (0, 4), got
        assert [e["index"] for e in got["events"]] == [0, 1, 2, 3], got["events"]
        assert got["events"][1]["shape"] == "fs.write", got["events"][1]
        assert got["truncated"] is False, got
        # 续取：拿上一页的 `to_index` 当 `since_index`，区间必须接着
        code2, page2, _raw2 = _get(
            base, f"/api/run/fix-sid/events?since_index={got['to_index']}&limit=2")
        assert code2 == 200, code2
        assert page2["events"] == [] and page2["from_index"] == 4, page2
        code3, page3, _raw3 = _get(base, "/api/run/fix-sid/events?since_index=2&limit=1")
        assert code3 == 200, code3
        assert [e["index"] for e in page3["events"]] == [2], page3["events"]
        assert page3["to_index"] == 3 and page3["truncated"] is True, page3

    # 空工作区：那一栏是 unreadable（sid 是调用方给的，找不到就是没查成），
    # 而且它给的不是"读到了 0 条"—— 计数栏是 None。
    empty = _bare_workspace(tmp_path)
    with _server(empty) as base:
        code_none, none_got, _raw = _get(base, "/api/run/fix-sid/events")
        assert code_none == 200, code_none
        assert none_got["tri"] == "unreadable" and none_got["reason"] != "", none_got
        assert none_got["total"] is None and none_got["events"] == [], none_got


def test_run_negative_control_catches_the_events_rendered_as_an_empty_list(
        tmp_path: pathlib.Path) -> None:
    """负控（Run 的逐条事件）：三态被画平 ⇒ 必须报（红前绿后）。

    两半：① 把页面源码抽成"只把 `events` 当数组渲染"的样子（`shell`）⇒ 纯函数
    必须报出"少了那句三态说明"；② 真机那一半：会话不在盘上 ⇒ 读数是
    `unreadable` + 理由、计数栏 `None` —— 页面据此显"没查成"而不是一张空列表。
    """
    shell = 'const rows = ev.events;\n'
    assert _events_unreadable_problems("Run", shell), "三态被画平却没报"
    assert _events_unreadable_problems("Run", f"const rows = ev.events;\n// {EVENTS_TRI_WORD}\n"), (
        "写在注释里的那句话不该算数（注释会被剥掉）")
    assert EVENTS_TRI_WORD not in _strip_js_comments(f"// {EVENTS_TRI_WORD}\n")
    # 反面：真页面上这两条都不报（上面那条正控已经断言过，这里再钉一次口径）
    real = _page_text("Run")
    assert _events_unreadable_problems("Run", real) == []

    root = _bare_workspace(tmp_path)
    with _server(root) as base:
        code, got, _raw = _get(base, "/api/run/nope/events")
        assert code == 200, code
        assert got["tri"] == "unreadable", got
        assert got["reason"] != "" and got["total"] is None, got
        assert got["events"] == [], got


# ====================================================================== 3 Evidence
def test_evidence_page_reads_the_seven_columns(artifacts_ws: pathlib.Path) -> None:
    """Evidence：真读数（验证台账 1 行 + 秘书 2 行 + 五张表读到 0 行）· 三态。"""
    text = _page_text("Evidence")
    assert _read_problems("Evidence", text, PAGE_KEYS["Evidence"]) == [], (
        _read_problems("Evidence", text, PAGE_KEYS["Evidence"]))
    assert _empty_state_problems("Evidence", text, EMPTY_WORDS["Evidence"]) == []
    assert _tri_state_problems("Evidence", text) == []

    with _server(artifacts_ws) as base:
        code, ev, _raw = _get(base, "/api/evidence")
        assert code == 200, code
        assert ev["tri"] == "computed", ev
        for column in ("statements", "conjectures", "experiments", "review_findings",
                       "relations"):
            assert ev[column] == [], f"{column} 夹具里没有行"
            assert ev[column + "_tri"] == "computed", (
                f"{column} 的表文件在盘上 ⇒ 那是「读到了，里面是 0 行」，"
                f"不是「还没写过」：{ev[column + '_tri']}")
        assert len(ev["verifications"]) == 1, ev["verifications"]
        assert ev["verifications"][0]["verdict"] != "", ev["verifications"][0]
        assert ev["verifications_tri"] == "computed", ev["verifications_tri"]
        assert len(ev["secretary"]) == 2, ev["secretary"]
        assert ev["secretary_tri"] == "computed", ev["secretary_tri"]
        # 默认是 compact 档：面板会画的列在，长字段 `basis` 省掉（`full=1` 带回来）。
        assert set(ev["secretary"][0]) >= {"role", "duty", "decision", "reason",
                                           "fail_open"}, sorted(ev["secretary"][0])
        assert "basis" in ev["rows_omitted"].get("secretary", []), ev["rows_omitted"]
        _code_f, ev_full, _raw_f = _get(base, "/api/evidence?full=1")
        assert _code_f == 200, _code_f
        assert set(ev_full["secretary"][0]) >= {"role", "duty", "decision", "reason",
                                                "basis", "fail_open"}, (
            sorted(ev_full["secretary"][0]))
        assert ev["store_problems"] == [], ev["store_problems"]


def test_evidence_negative_control_catches_a_column_swallowing_its_tri() -> None:
    """负控（Evidence）：三态不逐栏读（只读整面的 `tri`）⇒ 必须报出来。"""
    shell = 'const t = ev.tri;\n'
    assert _read_problems("Evidence", shell, ("statements_tri",)) == [
        "Evidence 页没有读 statements_tri"]
    assert _read_problems("Evidence", shell, PAGE_KEYS["Evidence"]), "少读键却没报"


# ====================================================================== 4 Artifacts
def test_artifacts_page_reads_the_seven_columns(artifacts_ws: pathlib.Path,
                                                tmp_path: pathlib.Path) -> None:
    """Artifacts：真读数（台账 5 行 / 交接 1 / 验收 4 / 六件 6 / 任务 1）· 空态 · 三态。"""
    text = _page_text("Artifacts")
    assert _read_problems("Artifacts", text, PAGE_KEYS["Artifacts"]) == [], (
        _read_problems("Artifacts", text, PAGE_KEYS["Artifacts"]))
    assert _empty_state_problems("Artifacts", text, EMPTY_WORDS["Artifacts"]) == []
    assert _tri_state_problems("Artifacts", text) == []

    with _server(artifacts_ws) as base:
        code, art, _raw = _get(base, "/api/artifacts")
        assert code == 200, code
        assert art["tri"] == "computed", art
        assert len(art["ledger"]) == 5, art["ledger"]
        assert art["ledger_tri"] == "computed", art["ledger_tri"]
        assert len(art["ledger_verify"]) == 5, art["ledger_verify"]
        assert {row["status"] for row in art["ledger_verify"]} == {"ok"}, (
            "夹具刚落盘，每一条的 sha 都该对得上：" + str(art["ledger_verify"]))
        assert len(art["handoffs"]) == 1, art["handoffs"]
        assert art["handoffs"][0]["sha256"] != "", art["handoffs"][0]
        assert len(art["checks"]) == 4, art["checks"]  # 夹具样本 4 行（第 4 行是 max-only；真机 8 行）
        assert len(art["style"]["sections"]) == 4, art["style"]
        assert len(art["secretary"]) == 2, art["secretary"]
        assert len(art["products"]) == 6, art["products"]
        assert {p["tri"] for p in art["products"]} == {"computed"}, art["products"]
        assert art["products"][1]["lines"] == 2, art["products"][1]
        assert art["run_dir"] != "", art["run_dir"]
        assert len(art["tasks"]) == 1, art["tasks"]

    # 空态：七栏全是 not_applicable（"还没写过"），页面据各自的 tri 显示
    empty = _bare_workspace(tmp_path)
    with _server(empty) as base:
        _code, art0, _raw = _get(base, "/api/artifacts")
        assert art0["ledger_tri"] == "not_applicable", art0["ledger_tri"]
        assert art0["handoffs_tri"] == "not_applicable", art0["handoffs_tri"]
        assert art0["products_tri"] == "not_applicable", art0["products_tri"]
        assert art0["products_reason"] != "", art0["products_reason"]
        assert all(p["exists"] is False for p in art0["products"]), art0["products"]


def test_artifacts_negative_control_catches_a_page_that_hides_the_ledger_tri() -> None:
    """负控（Artifacts）：页面只读整面 tri、不读逐栏 tri ⇒ 必须报出来。"""
    shell = 'const rows = art.ledger;\n'
    assert _read_problems("Artifacts", shell, ("ledger_verify",)) == [
        "Artifacts 页没有读 ledger_verify"]
    assert _read_problems("Artifacts", shell, PAGE_KEYS["Artifacts"]), "少读键却没报"


# ====================================================================== 5 Acceptance
def test_acceptance_page_reads_the_three_package_blocks(
        artifacts_ws: pathlib.Path) -> None:
    """Acceptance：三块真读数（A/B/C）· 四态/三态 · 每格带 source · failed/unchecked 分开。

    这一条钉的是块 4 的三条硬口径：

    1. 页面读的是 `/api/package` 的三块（不是旧的 `/api/acceptance` 十格）；
    2. 八格是四态（`pass` / `fail` / `unknown` / `na`），每格都带 `source.path`；
    3. 内容级五条的 `failed`（真不过）与 `unchecked`（没查成）不重不漏，且页面
       把 `unknown` 说成"没查成（不是通过）"，不许写成"通过"。
    """
    text = _page_text("Acceptance")
    assert _read_problems("Acceptance", text, PAGE_KEYS["Acceptance"]) == [], (
        _read_problems("Acceptance", text, PAGE_KEYS["Acceptance"]))
    assert _empty_state_problems("Acceptance", text, EMPTY_WORDS["Acceptance"]) == []
    assert _tri_state_problems("Acceptance", text) == []

    with _server(artifacts_ws) as base:
        code, pkg, raw = _get(
            base, "/api/package?project_dir=.")
        assert code == 200, (code, raw[:400])
        assert pkg["tri"] == "computed", pkg
        # 2026-11-02：按盘失效缓存落地的当笔，`/api/package` 顶层多一格 `cache`
        # （`hit` / `key_sha` / `built_at`）。这里仍然逐键比，只是把那一格算进契约；
        # `cache` 只在外壳上，读模型里没有它（见 `tests/test_webui_face_cache.py`）。
        assert set(pkg) == {"tri", "reason", "generated_at", "proofs",
                            "structure", "closing", "cache"}, set(pkg)
        assert set(pkg["cache"]) == {"hit", "key_sha", "built_at"}, pkg["cache"]
        assert pkg["structure"]["tri"] == "not_applicable", pkg["structure"]
        gates = pkg["closing"]["gates"]
        # 2026-11-14（业主裁定）：`paper` 退出收工判定 ⇒ 格表 8 → 7。
        # 2026-11-16（Q1，业主口径「清空待入库文献表及文献 ⇒ 真正收工」）：加第八格
        # `literature_pending` ⇒ 7 → 8。这里仍钉硬数字（不改 `>=`、不删断言）：
        # 格数是契约，页面少一格/多一格都要红。
        assert len(gates["cells"]) == 8, gates["cells"]
        # 反真空：硬数字只说明"现在是几格"。若有人把 `paper` 塞回
        # `closing.DEFAULT_CHECKS`，那一条裁定就被静默推翻了 ——
        # 这里逐格点名，必须红。`cells` 的顺序与名字都取自 `readouts.gate_cells`
        # （它遍历 `closing.DEFAULT_CHECKS`），所以这一条量的就是门的格表本身。
        from agentflow import closing as _CL   # 门的真身：反真空那一条要与它逐格同名
        names = [cell["name"] for cell in gates["cells"]]
        assert "paper" not in names, (
            f"`paper` 又回到了收工门的格表里（2026-11-14 业主裁定它退出收工判定）：{names}")
        assert set(names) == set(_CL.DEFAULT_CHECKS), (
            f"页面那八格与 `closing.DEFAULT_CHECKS` 不是同一张表：{names} vs "
            f"{list(_CL.DEFAULT_CHECKS)}")
        # 状态集从产品现取（2026-12-13 起了第五档 blocked_pending_fix：缺陷待修）；写死四档会让新增一档必红。
        assert set(gates["counts"]) == set(_CL.CELL_STATUSES), gates["counts"]
        for cell in gates["cells"]:
            assert cell["source"]["path"], cell
        content = pkg["closing"]["content"]
        assert set(content["criteria"]) == {
            "statements_have_assumptions_and_source", "triage_branch_recorded",
            "within_cost_cap", "hops_have_readable_prompts", "attachment_is_honest"}
        assert set(content["failed"]) & set(content["unchecked"]) == set()
        assert content["criteria"]["within_cost_cap"] == "unknown", content["criteria"]

        # 给了 cap_usd ⇒ 那一格真的算出结论（正控：三态不是恒 unknown）
        _code, capped, _raw = _get(
            base, "/api/package?project_dir=.&cap_usd=0.5")
        assert capped["closing"]["content"]["criteria"]["within_cost_cap"] in (
            "pass", "fail"), capped["closing"]["content"]["criteria"]

    # 查询参数的名字在 api.ts 那一层（页面用的是 TS 那边的 `capUsd`）
    api_ts = (UI_SRC / "api.ts").read_text(encoding="utf-8")
    assert '"cap_usd"' in api_ts, "api.ts 没把 capUsd 拼成后端的 ?cap_usd="
    assert '"/api/package"' in api_ts, "api.ts 没声明 /api/package"
    assert '"/api/source"' in api_ts, "api.ts 没声明 /api/source"
    # 每一格都能点开原文（没有出处的数字不许上屏）
    assert "SourceLink" in _strip_js_comments(text), "Acceptance 页没有 SourceLink"
    # 这一页的三态落点：`unknown` 必须被说成"没查成（不是通过）"，不许写成"通过"
    assert "没查成（不是通过）" in _strip_js_comments(text), (
        "Acceptance 页没有把 unknown 那一档说成「没查成（不是通过）」")


def test_acceptance_negative_control_catches_a_page_that_writes_unknown_as_pass() -> None:
    """负控（Acceptance）：页面里把 `unknown` 写成"通过" ⇒ `_page_reads` 之外还得靠文案。"""
    shell = 'const pkg = face.data;\n'
    assert _read_problems("Acceptance", shell, ("proofs",)) == [
        "Acceptance 页没有读 proofs"]
    # 空态文案与三态落点都得在
    assert _empty_state_problems("Acceptance", shell, EMPTY_WORDS["Acceptance"])
    assert _tri_state_problems("Acceptance", shell)


def test_acceptance_page_passes_the_project_root_and_the_backend_defaults_the_report(
        artifacts_ws: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """块 1：页面把 `project_dir` 传下去；报告路径不再是门的缺省输入。

    改前现场（2026-11-01 实测）：页面只拼 `capUsd` ⇒ `acceptance_face` 的
    `project_dir` 恒为空 ⇒ `_auxiliary` 的 `tex_sha256` / `pdf_pages` /
    `receipt_matches_tex` 三格按构造永远空/unknown，连一份有 24 页 PDF 的成品
    工作区也一样。块 4 之后页面走 `/api/package`，同一个调用姿势必须传
    `project_dir`；`report_path` 不由页面传。

    2026-11-30（align-m-delivery）：`report_shape` 那一格作废（"M 每趟写一份报告"的
    约定作废，交付 = 这一趟的 `final`）⇒ 这里改钉三件事：① 格表里没有 `report_shape`、
    有 `delivery`；② `delivery` 那一格的 `source.path` 不为空（页面点得开"交付在哪" ——
    它指会话，交付记录住在那里）；③ 报告文件在盘上时，`attachment_is_honest` 仍读得到它
    （老工作区不回退：那一份文件仍然算交付本体里的一件）。

    - 正控：页面源码读了 `projectDir` 且没有抄 `reportPath`；两个端点只带
      `project_dir` 时 aux 五格都有值、附件诚实那一格 `pass`；
    - 负控：同一对端点不带 `project_dir` ⇒ aux 三格回到空/unknown（证明有值不是
      夹具自带的）。
    """
    text = _page_text("Acceptance")
    reads = _page_reads(text)
    assert "projectDir" in reads, "Acceptance 页没把 projectDir 传给 api.getPackage"
    assert "reportPath" not in reads, (
        "Acceptance 页又自算报告路径了：缺省的真身在 `cli.DEFAULT_REPORT_REL`，"
        "页面抄一份就会在迁移当天读一个退役目录（`draft/197` §十四 ①）")

    root = _workspace_with_a_paper(tmp_path, artifacts_ws)
    with _server(root) as base:
        code, acc, raw = _get(base, "/api/acceptance?project_dir=.")
        assert code == 200, (code, raw[:400])
        aux = acc["auxiliary"]
        # 五格都有值：三格是块 1 修的那三格，另两格原本就有。
        assert aux["tex_sha256"], aux
        assert aux["pdf_pages"] == "1", aux
        assert aux["receipt_matches_tex"] == "consistent", aux
        assert aux["task_rows"].isdigit(), aux
        assert aux["concept_graph_rows"].isdigit(), aux
        # 报告在盘上（缺省 = 新落点）⇒ 附件诚实那一格从 unknown 变成 pass
        assert acc["criteria"]["attachment_is_honest"] == "pass", acc["criteria"]
        # 同一个页面姿势打 `/api/package`
        code, pkg, raw = _get(base, "/api/package?project_dir=.")
        assert code == 200, (code, raw[:400])
        # 2026-11-30（align-m-delivery）：`report_shape` 那一格作废，换成 `delivery`
        # （交付 = 这一趟的 `final`，收件人/投递/已读三格读数 + 交付本体）。
        cells = {c["name"]: c["status"] for c in pkg["closing"]["gates"]["cells"]}
        assert "report_shape" not in cells and "delivery" in cells, cells
        # 每一格都必须有出处（页面那栏点得开原文）：`delivery` 指到会话，不是空串。
        src = {c["name"]: c["source"]["path"] for c in pkg["closing"]["gates"]["cells"]}
        assert src["delivery"], src

    with _server(root) as base:
        code, bare, raw = _get(base, "/api/acceptance")
        assert code == 200, (code, raw[:400])
        assert bare["auxiliary"]["tex_sha256"] == "", bare["auxiliary"]
        assert bare["auxiliary"]["pdf_pages"] == "", bare["auxiliary"]
        assert bare["auxiliary"]["receipt_matches_tex"] == "unknown", bare["auxiliary"]


# ====================================================================== 6 Machine
def test_machine_page_reads_the_probers_mathlib_and_settings(
        artifacts_ws: pathlib.Path) -> None:
    """Machine：真读数（探测结论 / Mathlib / 设置三段）· 三态（key 只有布尔位）。"""
    text = _page_text("Machine")
    assert _read_problems("Machine", text, PAGE_KEYS["Machine"]) == [], (
        _read_problems("Machine", text, PAGE_KEYS["Machine"]))
    assert _empty_state_problems("Machine", text, EMPTY_WORDS["Machine"]) == []
    assert _tri_state_problems("Machine", text) == []

    with _server(artifacts_ws) as base:
        code, mac, _raw = _get(base, "/api/machine")
        assert code == 200, code
        assert mac["tri"] in ("computed", "unreadable"), mac["tri"]
        assert set(mac["provers"]) >= {"checked", "available", "available_names",
                                      "looked_in", "probe_errors", "reason"}, sorted(mac["provers"])
        assert mac["provers"]["checked"] is True, mac["provers"]
        assert set(mac["mathlib"]) >= {"checked", "root", "reason"}, sorted(mac["mathlib"])
        settings = mac["settings"]
        assert set(settings) >= {"path", "exists", "toolchain", "model", "workspace"}, sorted(settings)
        assert settings["model"]["configured"] is False, settings["model"]
        # 判据的机器读数侧："key 只写不读"在这里的形态是"读数里没有真 key"
        # （`tests/test_webui_readers.py` 有一条逐字符断言，这里只钉"有这一栏"）
        assert "api_key" in settings["model"], settings["model"]
        assert mac["settings_tri"] in ("not_applicable", "unreadable"), mac["settings_tri"]
        assert mac["lean_ready"] is False or mac["lean_ready"] is None, mac["lean_ready"]


def test_machine_negative_control_catches_a_page_that_drops_the_source_column() -> None:
    """负控（Machine）：页面不读"从哪一档找到的"（`provers`）⇒ 必须报出来。"""
    shell = 'const ok = mac.lean_ready;\n'
    assert _read_problems("Machine", shell, ("provers",)) == ["Machine 页没有读 provers"]
    assert _read_problems("Machine", shell, PAGE_KEYS["Machine"]), "少读键却没报"


# ====================================================================== 反真空
#: 三态落点不在本页源文件里的那两页（各自的理由见下）。
#: - `Help`：静态说明页，没有读数；
#: - `RoleErrorsPage`：薄壳，读与三态都在 `components/RoleErrors.tsx` 里 —— 那一栏的
#:   unknown 形态（`UnreadableBand` + 「读不到」）由
#:   `tests/test_ui_shows_role_error_counts.py` 的 c 条逐字把守。
_TRI_STATE_LIVES_ELSEWHERE = {"Help", "RoleErrorsPage"}


def test_every_page_is_registered_and_every_page_source_exists() -> None:
    """反真空：九个导航页与 Run 详情页（页面组件共 10 个）都在这一组里，源码都在盘上，而且每页都有三态落点。

    没有这一条，"页面改名/被删"会让上面几条以 skip 的形态静默变绿 —— 绿得毫无内容。
    2026-10-12：`Help` 页刻意不调端点（它是说明页），但"在盘上 + 不自己 fetch"
    这两条照旧核 —— 空端点表是声明，不是免检。
    """
    expected = {"Home", "RoleErrorsPage", "Run", "Evidence", "Artifacts", "Acceptance",
                "Machine", "Budget", "Live", "Help"}
    assert set(PAGES) == expected, sorted(PAGES)
    assert set(PAGE_KEYS) == expected, sorted(PAGE_KEYS)
    for name in sorted(expected):
        path = UI_SRC / "pages" / f"{name}.tsx"
        assert path.is_file(), f"{path} 不在盘上"
        body = path.read_text(encoding="utf-8")
        if name not in _TRI_STATE_LIVES_ELSEWHERE:
            # 其余每一页都必须在源码里出现 `TriState`，否则"没查成"与"读到 0"
            # 在那一页上会长成一个样子。
            assert TRI_TOKEN in body, f"{name} 页没有用 {TRI_TOKEN}"
        # 页面必须走 api.ts 的那一层，不许自己 fetch 一个裸地址（端点的唯一出口）
        assert "fetch(" not in _strip_js_comments(body), (
            f"{name} 页自己 fetch 了 —— 端点必须只从 api.ts 走")


def test_the_error_actions_page_is_a_thin_shell_around_the_band() -> None:
    """错误动作页：薄壳（渲染 `RoleErrors`），不自己取数、不自己画一份读数。

    为什么单列一条：这一页的读与画都在组件里，通用那套"页面读了哪些键"的判据对它是
    空的 —— 空的检查会让"页面被换成一片空白"也照样绿。这里钉住它真的挂着那一栏，
    而那一栏的源码仍带着自己的取数与三态（组件那一侧由
    `tests/test_ui_shows_role_error_counts.py` 逐条核）。
    """
    text = _page_text("RoleErrorsPage")
    body = _strip_js_comments(text)
    assert 'from "../components/RoleErrors"' in body, "这一页没有 import RoleErrors"
    assert "<RoleErrors />" in body, "这一页没有渲染 <RoleErrors />"
    band = (UI_SRC / "components" / "RoleErrors.tsx").read_text(encoding="utf-8")
    # 2026-11-01 扩面：抬头从「总错误动作」一个数变成「角色侧 / 系统侧 / 状态读数」三个数
    # （三种单位，刻意不相加）。三个名字都要在那一栏的落点里 —— 少一个就说明有一段被搬走了。
    for key in ("getErrors(", "getErrorCategories(", "角色侧", "系统侧", "状态读数"):
        assert key in band, f"那一栏的落点里没有 {key}（读与画不该被搬到别处）"


#: 渲染正文里的 markdown 强调记号：JSX 不解析 markdown，写进去就原样印在网页上。
_MD_BOLD = re.compile(r"\*\*[^*\n]+\*\*")


def _markdown_marker_problems(label: str, text: str) -> list[str]:
    """源码剥掉注释后仍留着 markdown 记号 ⇒ 逐条报出来（2026-10-13 R87）。"""
    body = _strip_js_comments(text)
    return [f"{label} 的渲染正文里留着 markdown 记号：{m.group(0)!r}"
            for m in _MD_BOLD.finditer(body)]


def test_no_page_prints_markdown_markers_to_the_screen() -> None:
    """各页面组件与各组件的渲染正文里不许有 markdown 记号（`粗` 会被原样印出来）。

    为什么单列一条：这一批实测漏过两处 —— Help 页的「验收」、预算页重设按钮的
    `impact`（`会把总额覆盖成 $…`）。两处都不是 JSX 能消化的语法，用户看到的是
    多出来的星号。注释里的记号不算（注释不上屏），所以先剥注释再扫。

    负控：同一段正文里塞一个记号必须报出来；只写在注释里必须不报。
    """
    assert _markdown_marker_problems("样本", "正常一句话，没有记号。\n") == []
    assert _markdown_marker_problems("样本", "const a = <b>**加粗**</b>;\n") != []
    assert _markdown_marker_problems("样本", "/* **注释里的** */\n") == []
    assert _markdown_marker_problems("样本", "  // **整行注释里的**\n") == []

    problems: list[str] = []
    for name in sorted(PAGES):
        path = UI_SRC / "pages" / f"{name}.tsx"
        problems += _markdown_marker_problems(f"{name} 页", path.read_text(encoding="utf-8"))
    for comp in sorted((UI_SRC / "components").glob("*.tsx")):
        problems += _markdown_marker_problems(f"{comp.stem} 组件",
                                              comp.read_text(encoding="utf-8"))
    assert problems == [], problems


def test_the_run_index_endpoint_is_really_in_the_route_table() -> None:
    """反真空（裁定 O2 的消费端）：`/api/run-index` 在总表里，且 handler 找得到。"""
    assert "/api/run-index" in routes.patterns(), routes.patterns()
    name, params = routes.match("GET", "/api/run-index") or ("", {})
    assert name == "handle_run_index", name
    assert params == {}, params
    from agentflow import webui as W

    assert hasattr(W.WebHandler, name), "handler 不在 WebHandler 上"
    assert routes.match("GET", "/api/run/a/b") is None, "`{sid}` 只许匹配一段路径"
    assert routes.match("POST", "/api/run-index") is None, "它是 GET，不是 POST"


# ====================================================================== 装配（裁定 1a）
# B 线交付的是"钩子 + 广播器"（`sse.attach/detach/begin_serving/close_all`），
# 生产路径上得有人接 —— 接的地方是 `webui/server.py` 的 `serve()` 与 `run()`。
# 下面两条守的就是那一次装配：它既不能没接（流永远沉默），也不能接重（回调叠加）。

def _stream_frames(resp: Any, *, want: int, timeout: float = 8.0) -> list[tuple[str, str]]:
    """读 SSE 帧：返回 `[(kind, data), ...]`（读够 `want` 帧或超时收手）。

    这是本文件自己的小读端（B 的 `tests/test_webui_sse.py` 里有它自己那一份）：
    走真实 HTTP、按线上的 `event:` / `data:` 两行解析，于是"服务端真的发出去了"
    这件事不靠猜。
    """
    out: list[tuple[str, str]] = []
    buf = b""
    resp.fp.raw._sock.settimeout(timeout)  # noqa: SLF001 - 超时收手，判据不许挂死
    deadline = time.monotonic() + timeout
    while len(out) < want and time.monotonic() < deadline:
        try:
            chunk = resp.fp.read1(4096)  # noqa: SLF001
        except (OSError, TimeoutError):
            break
        if not chunk:
            break
        buf += chunk
        while b"\n\n" in buf:
            raw, buf = buf.split(b"\n\n", 1)
            kind = ""
            data = ""
            for line in raw.decode("utf-8", errors="replace").splitlines():
                if line.startswith("event: "):
                    kind = line[len("event: "):]
                elif line.startswith("data: "):
                    data = line[len("data: "):]
            if kind:
                out.append((kind, data))
    return out


@contextmanager
def _live_server(root: pathlib.Path, *, heartbeat_sec: float = 0.2) -> Iterator[str]:
    """起一个真的在跑的 web 服务（`serve()` + 后台 `serve_forever`），返回 `host:port`。"""
    from agentflow import webui as W
    from agentflow.webui import sse

    sse.close_all()   # 先把上一代关掉，于是下面那条"serve() 开了一代"说明得了问题
    sse.detach()
    srv = W.serve(root, host="127.0.0.1", port=0, heartbeat_sec=heartbeat_sec)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"{srv.server_address[0]}:{srv.server_address[1]}"
    finally:
        sse.close_all()          # 先关流（否则开着的流会占住请求线程）
        srv.shutdown()
        srv.server_close()
        sse.detach()
        thread.join(timeout=5.0)


def test_serve_opens_a_broadcaster_generation_and_attaches_the_four_hooks(
        tmp_path: pathlib.Path) -> None:
    """正控（裁定 1a 的装配）：`serve()` 开一代广播器，并把四个写路径钩子接上。

    怎么读"接上了"：`detach()` 是公开入口（`sse.__all__` 里有它），它报出撤掉了哪
    几个槽 —— 四个槽都非空就说明 `serve()` 真的调过 `attach()`。这里不用私有名
    （`sse._ATTACHED`）读它，免得判据钉在两个模块之间的实现细节上。
    """
    from agentflow import webui as W
    from agentflow.webui import sse

    root = tmp_path / "wired"
    root.mkdir()
    sse.close_all()
    sse.detach()
    assert sse.serving() is False, "前提：这一代是关着的（否则下面说明不了问题）"
    srv = W.serve(root, host="127.0.0.1", port=0, heartbeat_sec=0.2)
    try:
        assert sse.serving() is True, "serve() 没有开一代广播器（心跳与流循环都靠它）"
        assert sse.default_broadcaster().heartbeat_sec == pytest.approx(0.2), (
            "serve(heartbeat_sec=...) 没有透传到广播器上")
        got = sse.detach()
        assert got["detached"] == ("answered", "append", "question", "stop"), got
        assert sse.detach() == {"detached": ()}, "detach() 必须幂等"
    finally:
        sse.close_all()
        srv.server_close()
        sse.detach()


def test_a_session_write_reaches_the_stream_through_serve(tmp_path: pathlib.Path) -> None:
    """端到端（"盘上新增 ⇒ 流里出现"）：经由 `serve()` 起的服务，写一次会话就走通。

    两条断言缺一不可：
    - 正控：`SS.append(...)` 之后流里出现 `state` 帧（装配真的通了）；
    - 负控（红前绿后）：`detach()` 之后同样写一次，流里只剩心跳、没有 `state`
      （证明上一条不是因为别的东西在发）。
    """
    from agentflow import webui as W
    from agentflow.webui import sse

    del W
    root = tmp_path / "live"
    root.mkdir()
    sid = "live"
    with _live_server(root) as base:
        conn = http.client.HTTPConnection(base, timeout=10)
        conn.request("GET", "/api/stream")
        resp = conn.getresponse()
        try:
            assert resp.status == 200, resp.status
            assert (resp.getheader("Content-Type") or "").startswith("text/event-stream"), (
                resp.getheader("Content-Type"))
            # 2026-11-20（WEBCLEAN）：连上会先收到一帧「当前快照」（首帧不等心跳，
            # `draft/187` P3-3）。它是起流那一帧、不是广播事件 —— 先把它读掉，
            # 下面那次写产生的 `state` 才是"装配真的通了"的证据（否则这一条会被
            # 起流快照蒙过去：钩子断了也照样看到一帧 state）。
            opening = _stream_frames(resp, want=1, timeout=8.0)
            assert [k for k, _d in opening] == ["state"], opening
            assert "snapshot" in opening[0][1], opening[0][1][:200]
            SS.append(root, {"kind": "agent_run_start", "role": "M", "task": "装配判据"},
                      sid=sid)
            frames = _stream_frames(resp, want=1, timeout=8.0)
            kinds = [k for k, _d in frames]
            assert "state" in kinds, f"写了一次会话，流里却没有 state：{kinds}"
            payload = next(d for k, d in frames if k == "state")
            assert "snapshot" in payload, payload[:200]
        finally:
            resp.close()
            conn.close()

        # 负控：撤掉钩子之后，同样的写操作不再发 state（只会有心跳）
        sse.detach()
        conn2 = http.client.HTTPConnection(base, timeout=10)
        conn2.request("GET", "/api/stream")
        resp2 = conn2.getresponse()
        try:
            # 同上：先读掉起流快照，负控测的是"写一次会话不再产生 state 广播"。
            assert [k for k, _d in _stream_frames(resp2, want=1, timeout=2.0)] == ["state"]
            SS.append(root, {"kind": "agent_step", "role": "M", "index": 0,
                             "shape": "fs.write"}, sid=sid)
            later = _stream_frames(resp2, want=1, timeout=2.0)
            assert all(k == "heartbeat" for k, _d in later), (
                f"detach() 之后还在发事件：{[k for k, _d in later]}")
        finally:
            resp2.close()
            conn2.close()

# ====================================================================== 设置窗口的回填（R81）

def test_the_budget_page_has_two_explicit_buttons_and_no_dead_select() -> None:
    """预算页的「追加 / 重设」两个动作各自一个按钮，且没有"不接线的选择器"。

    业主 2026-10-13 报的是「预算页『重设金额』用不了」。取证结论：坏在前端 ——
    原先只有一个按钮、动作靠原生 `select` 切换，选完再按那一下在浏览器里切不过去。
    R81 改成两个各自带 action 的 `ConfirmButton`，R89 把那个 `select` 彻底删掉：
    它已经不接任何线（改它什么也不会发生），留着就是一个会骗人的控件。

    这一条钉三件事：两个动作各有一个按钮（`onConfirm` 里分别 `submit("add")` /
    `submit("set")`）、页面上不再有 `select`、追加历史里"没写说明"的那一格显
    「（没写说明）」而不是 `unknown`（`Table.cell()` 的空串口径是"没读到"，
    而这里读到的是一个空说明 —— 两件事不许折成一个词）。
    """
    src = _page_text("Budget")
    assert 'submit("add")' in src and 'submit("set")' in src, "两个动作没有各自的按钮"
    assert "action=\"追加额度\"" in src and "action=\"重设总额\"" in src, src[:200]
    assert "<select" not in src, "那个不接线的动作选择器又回来了"
    assert "setAction" not in src, "动作状态又回来了 —— 两个按钮各带 action，不需要它"
    assert "（没写说明）" in src, "空说明那一格会显成 unknown（把\"没写说明\"读成\"没读到\"）"


def test_the_machine_page_really_has_a_lean_switch() -> None:
    """判据（业主 2026-10-13：「lean 开关网页上没法真的开关」）：这一页要能看、能翻。取证（本机实测）：后端一直在给这一格 —— `GET /api/machine` 有`lean_enabled`（开关）=
    `false`、`lean_enabled_source`（谁定的 = 缺省）、`formal_mode`（走了哪一档 = `prose_review`）；`POST /api/settings`
    写`toolchain.lean_enabled=true` 也一直是好的（写完 `settings.lean_enabled()`立刻回 `(True, "settings")`）。缺的是台面：这一页原先只画 `lean_ready`（这台机器装没装
    Lean）与 `can_do_formal`，既不画开关本身，也没有一个能按的开关 —— 改它只能去「设置窗口」那个自由文本框里手打 `true` / `false`。所以这一条钉三件事：
    - 开关那一格真的读了（`lean_enabled` / `lean_enabled_source` / `formal_mode`，
    见 `PAGE_KEYS["Machine"]`）；
    - 有两个各自带动作的按钮（「打开形式化」/「关闭形式化」），确认里写的是
    `toolchain.lean_enabled` 那一格；
    - 环境变量压着设置文件时（`lean_enabled_source === "env"`）页面上要说出来 ——
    否则用户改了设置文件、读数不动，只会以为开关坏了。
    """
    src = _page_text("Machine")
    assert "SWITCH_SOURCES" in src, "开关的来源没有词表（'谁定的'会显成一串机器字）"
    assert 'action="打开形式化"' in src and 'action="关闭形式化"' in src, src[:200]
    assert '"toolchain.lean_enabled": want ? "true" : "false"' in src, \
        "开关那两个按钮没有写 toolchain.lean_enabled 这一格"
    assert 'm.lean_enabled_source === "env"' in src, "环境变量压着设置文件时，页面上不说"


def test_the_evidence_and_artifacts_pages_drop_the_dead_readings() -> None:
    """R93 体检（业主逐条点出来的那几格）：该拿的拿、该撤的撤、该改档的改档。

    业主 2026-10-13 在跑着的 T1 上逐页看了一遍，点名六处"永远是 unknown / 不适用"。逐条对着盘上真数据定过性（读数记在那一轮的提交信息里），这一条把结论钉在源码上：

    1. 命题台账「正文」：盘上 `statement_text`（短版）常为空，而 `statement_full`（含假设的全文）有字 ⇒ 短版优先、缺席退回全文（旧版整列 `unknown`）；2.
    「引文回验」：`quote_verified` 的比对对象是 `proof_text`，而概念行结构上没有逐字摘录 ⇒ 那一档是不适用，不是「未查」（旧版把两者印成同一个词）；3. 秘书决策「判据」：
    盘上它是整份判定记录（对象）或 `null` ⇒ 只读"经不经判据、判过没有"，不把对象 `cell()` 出去、也不把 `null` 印成 `unknown`；4. 产物台账「退出码」：格式里有这一栏，但真机登记的
    `out/tasks/*.json` 没有退出码⇒ 整列恒 `unknown`，撤掉（真落点在「证据链 → 实验」那张表）；5. 「验收表的机器可判行」/「报告体例兑现」：没有那份文件时一句话说清它是谁写的、什么时候会有，
    不铺一屏"不适用"；6. 「六件产物」：那是 `project run` 那条流水线的产物面，没跑过那条流水线的工作区里恒 `不适用`⇒ 整卡换成一句导引（真有 `out/run-N/` 时照旧画表；卡片文案不再断言"本项目是审阅型"—— 2026-12-01 拆掉那套项目类型之后，那句话对任何没跑过 `project run` 的工作区都是错的）；7. 叫停按钮：`Live` 与
    `Run` 两页共用同一份实现（此前只长在 Run 页，而人要叫停时待的是「在飞」）。
    """
    ev = _page_text("Evidence")
    art = _page_text("Artifacts")
    live = _page_text("Live")
    run = _page_text("Run")

    # 2026-12-11：正文的短版 / 全文兜底搬到 `statementLedger.bodyText()`（与列宽同一处），
    # 页面只要真的走那个函数，就不是整列 `unknown`。
    ledger = (UI_SRC / "statementLedger.ts").read_text(encoding="utf-8")
    assert "bodyText(" in ev, "正文列没有走 bodyText()（短版 / 全文兜底没接线）"
    assert "row.statement_full" in ledger and "短版没写" in ledger, (
        "正文没有退回 statement_full")
    assert "这一行没有逐字摘录" in ev, "没有逐字摘录的行仍会被印成「未查」"
    assert "cell(r.judge)" not in ev, "判据那一栏还在把整份判定记录 String()"
    assert "这一行不经判据" in ev, "不经判据的行没说清那一档"
    assert '"exit_code"' not in art, "产物台账里那一列退出码还在（真机恒 unknown）"
    assert "还没走到那一步就没有它" in art, "验收表缺席时没有说清那是哪一步的产物"
    assert "M 还没声明交付说明的体例" in art, "体例缺席时没有说清那是谁写的"
    assert "属于另一条流水线" in art, "六件产物整卡不见了（那是另一条流水线的产物面）"
    assert "本项目是审阅型" not in art, (
        "页面又按「项目类型」给了一句断言 —— 2026-12-01 拆掉那套特化之后，"
        "没跑过 `project run` 的工作区都会被告知同一句假话")
    assert "StopButtons" in live and "StopButtons" in run, \
        "叫停按钮没有共用一份实现（Live / Run 两页）"


def test_no_rendered_text_carries_a_stray_block_comment_opener() -> None:
    """渲染文本里不许出现裸的 `/*`（R93 踩过的那个坑）。

    为什么这是一条真判据：本文件（以及契约判据）读前端源码靠
    `_strip_js_comments()` —— 它是 `re.compile(r"/\\*.*?\\*/", re.S)`，
    不认 JSX 文本。于是页面正文里只要有一个 `/*`（本机实测：产物页那行
    `out/secretary/*.jsonl`），它就会和后面任意一个 `*/` 配成一对，把中间
    整段代码当成注释吃掉 —— 判据随之以"这一页什么都没读"的形态假红（本次实测：
    产物台账、台账对账、交接手稿三张卡一起消失）。注释里的 `/*` 不算（那是真注释）。

    判据：每个 `/*` 都必须是一个注释的开头 —— 行首（可有缩进），或紧跟 `{`。
    """
    bad: list[str] = []
    for path in sorted(list((UI_SRC / "pages").glob("*.tsx"))
                       + list((UI_SRC / "components").glob("*.tsx"))
                       + [UI_SRC / "main.tsx", UI_SRC / "live.tsx", UI_SRC / "api.ts",
                          UI_SRC / "sse.ts"]):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"/\*", text):
            line_no = text.count("\n", 0, m.start()) + 1
            head = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
            if head.strip() != "" and not head.rstrip().endswith("{"):
                bad.append(f"{path.name}:{line_no}: {text.splitlines()[line_no - 1].strip()[:70]}")
    assert bad == [], "这些 `/*` 会把剥注释器带偏（渲染文本里请拆开写）：" + "；".join(bad)


def test_the_home_page_is_a_chat_box_that_picks_the_right_endpoint() -> None:
    """R94（业主：「要把前端做成对话框」）：首页那一个输入框按当刻状态走对的那条路。

    静态这一半钉两件事：页面真的读了对话面那几栏（`GET /api/chat` 的 `lines` / `who`
    / `sessions`），以及四条路各自那条写端点都在源码里（起一趟 `postRun`、续跑
    `postRun` + `resume: true`、插话 `postInterject`、回答 `postAnswer`）。
    真浏览器那一半在 `tests/test_webui_browser.py` 的
    `test_the_chat_box_routes_the_message_by_state`（四条路各发到对的那条端点，
    回答那一条真落盘）。
    """
    src = _page_text("Home")
    reads = _page_reads(src)
    for key in ("lines", "who", "sessions", "pending_questions", "waiting_on"):
        assert key in reads, f"Home 没有读对话面的 {key}"
    for call in ("getChat(", "postAnswer(", "postInterject(", "postRun("):
        assert call in src, f"Home 里没有 {call}"
    assert "resume: true" in src, "续跑那一支没有带 resume"
    assert "MODE_WORDS" in src, "没有把'这一下会做什么'写出来"


def test_the_settings_panel_prefills_from_the_reading() -> None:
    """判据（业主 2026-10-13 起，2026-12-11 改口径）：设置窗口每一格的初值来自 `GET /api/machine` 的 `settings`。

    按源码读（与这一组其余判据同一条路）：页面是客户端渲染的，Python 判据看不到 DOM，
    但这件事实在源码里是结构可见的。两向都钉：

    - 正向：`value` 用 `presetOf(settings, …)`（读数为底）；普通格的 `presetOf` 落到
      `effectiveOf`（当前生效值，不是盘上原样 —— 业主 2026-12-11：「设置窗口里一堆
      空的，用户看着觉得自己没设置过」）；来源与可否改走 `originOf`
      （`sourceOf` / `sourceEnvOf`）。
    - 反向：`model.api_key` 不许把空值编出来（未配置就是空串，配置了才是掩码）。

    2026-10-13（R88）再加一条：key 那一格必须是 `type=password`（输入时不上屏）。
    2026-12-11 起 `input` 的值还要求 `f.key === "model.api_key"` 这一支。
    """
    src = _page_text("Machine")
    assert re.search(r"presetOf\(settings, \w+\.key\)", src), "设置窗口的输入框没有按读数回填"
    assert "function effectiveOf(" in src and "function presetOf(" in src, "取值帮手不在"
    assert "function originOf(" in src and "sourceEnvOf(settings, key)" in src, \
        "每格没有「来源 + 可否改」那行小字"
    for phrase in ("来自设置文件", "来自环境变量", "来自默认", "这一格没有任何来源"):
        assert phrase in src, f"来源小字缺了「{phrase}」"
    assert 'f.key === "model.api_key" ? "password" : "text"' in src, \
        "key 那一格不是 password（输入的 key 会明文上屏）"
    # R90：输入框初值不许走 `cell()` —— 它的口径是"空串 ⇒ unknown"，于是盘上没写的
    # 那几格会被填上字面量 `unknown`，一按「写这些设置」就把它写进盘上（`lean_enabled`
    # 就此读不出来）。这条负控钉住那一行别再回来。
    assert "return field(seg, leaf)" not in src, (
        "输入框初值又走回 cell() 了 —— 盘上没写的格子会被填成字面量 unknown")
    i = src.index("function presetOf(")
    body = src[i:i + 500]
    assert 'key === "model.api_key"' in body and 'return ""' in body, body


# ====================================================================== 格内解释（2026-12-12）
#: 这些是「把解释塞进单元格」的旧形态：格内只该留三态词，原因进 `title`。
#: 清单只收业主点名的两类（`不适用（…）` / `未记（…）` / `判不了（…）` 一族），
#: 以及同一次扫出来的同形格；不把带编号 / 路径的读数当成解释（那是证据，留着）。
OLD_CELL_EXPLANATIONS: tuple[str, ...] = (
    "不适用（自产结果没有引文）",
    "不适用（这一行没有逐字摘录）",
    "不适用（文献命题没有自产稿）",
    "没查成（这一份报告读不出来，不是「无」）",
    "无（{why}）",
    "（三态判不了：status 不在词表里，不折成活跃）",
    "没有（未反驳 / 未记）",
    "—（盘上没写）",
    "unknown（没记行号）",
    "（这一行没记稿）",
    "（这一行没写正文）",
    "无稿（台账没记稿路径）",
    "判不了（宿主登记与会话都读不成）",
    "未收口（进程在但这一趟已无活动；宿主进程 ",
    "在飞（宿主进程 ",
    "顶趟还在跑（这一趟确实还没收尾）",
    "（没有）",
)

#: 这些三态词必须还在（只移解释，不许把词折成空串 / 含糊的布尔）。
KEPT_CELL_WORDS: tuple[str, ...] = (
    "不适用", "没查成", "unknown", "未记", "没有",
    "判不了", "未收口", "在飞", "已不在跑", "顶趟还在跑", "未记录",
)


def _cell_explanation_problems(evidence: str, live: str, loops: str) -> list[str]:
    """③ 的判据本体（纯函数：正控与反真空共用）。

    只看会渲染的源码（注释已剥）：旧形态不许留在格内；三态词必须仍在。
    带编号 / 路径 / 两个 sha 的括号是读数（如 `已撤销（脚本已改：…）`、
    `已取代（被 000123）`、`有稿（reports/…）`），不在本清单里 —— 它们不是解释。
    """
    text = evidence + "\n" + live + "\n" + loops
    problems: list[str] = []
    for old in OLD_CELL_EXPLANATIONS:
        if old in text:
            problems.append(f"格内还留着解释形态：{old!r}")
    for word in KEPT_CELL_WORDS:
        if word not in text:
            problems.append(f"三态词 {word!r} 不见了（解释搬走时把词也折掉了？）")
    return problems


def test_cells_keep_the_state_word_and_move_the_explanation_to_the_title() -> None:
    """③ 正控：`/evidence` 与 `/live` 的格内只留三态词，解释进悬停。"""
    ev = _strip_js_comments(_page_text("Evidence"))
    live = _strip_js_comments(_page_text("Live"))
    loops = _strip_js_comments((UI_SRC / "liveLoops.ts").read_text(encoding="utf-8"))
    problems = _cell_explanation_problems(ev, live, loops)
    assert problems == [], "\n".join(problems)
    # 两个页面都真的把原因放进了 title（不是删掉解释）。
    assert "title=\"不适用：自产结果没有引文" in ev
    assert "判不了" in loops and "宿主进程登记读不成" in loops
    assert "未收口（进程在但这一趟已无活动）" in loops
    assert "未记录" in ev, "「未记录」被折掉了（它是三态词，不是解释）"
    assert "unknown（没得比）" in ev, "「unknown（没得比）」是第三态的名字，不该被缩掉"


def test_putting_the_explanation_back_into_the_cell_is_reported() -> None:
    """③ 反真空：把一条解释搬回格内 ⇒ 检查必须报。"""
    ev = _strip_js_comments(_page_text("Evidence"))
    live = _strip_js_comments(_page_text("Live"))
    loops = _strip_js_comments((UI_SRC / "liveLoops.ts").read_text(encoding="utf-8"))
    assert _cell_explanation_problems(ev, live, loops) == []

    doctored = ev.replace(
        "title=\"不适用：自产结果没有引文（这一格对它不成立，不是「未查」）\">",
        ">不适用（自产结果没有引文）</span><span title=\"",
        1)
    assert doctored != ev, "反真空打桩点不在盘上（判据自己过期了）"
    problems = _cell_explanation_problems(doctored, live, loops)
    assert problems, "把解释搬回格内之后检查居然还是绿的"
    assert any("不适用（自产结果没有引文）" in p for p in problems), problems
