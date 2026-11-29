# -*- coding: utf-8 -*-
"""判据（DGWIDE，2026-11-21）：只有用户点名的文献才可入库 —— 四条写口逐一收口。

## 业主裁定（逐字）

「若用户没有说一个文献是可靠参考文献，只可当做研究参考不可入库」
⇒ 入库的判据是用户点名，不是"有没有文件可核"。

## 这一条判据钉的四条绕行口（DECLAREGATE §⑤ 列出、本路堵掉）

| # | 写口 | 改前 | 改后 |
|---|---|---|---|
| ① | `search.register(path=None)` 题录直登 | 声明判据"没有核对对象"⇒ 放行 | `not_declared_reference` 受控拒（`why=no_file_to_check`） |
| ② | `agent_a/run_once.py` 检索队列自动入库（`tx.upsert("literature", …, note="provider:…")`） | 不经任何准入判据 | 过同一份 `declaration_verdict`；未声明 ⇒ 候选行 `rejected` + `registration_failed`，`reject_reason` 点名"只当研究参考" |
| ③ | `table.create(table="literature")` 通用写口造行 | `direct_write_refusal("literature")` 是空串 ⇒ 能造行 | 同一道 `_declaration_refusal`（`path=None` 也拒）；`table.update` 不能造行（未知 id ⇒ `not_found` / 改主键 ⇒ `primary_key_change`） |
| ④ | `search.ingest_local` 的工作区外目录 | `_workspace_pairs` 把外部文件"跳过"⇒ 读成"全被声明覆盖"⇒ 整批收编 | 与 `search.register` 同口径 fail-closed 拒（`declaration_state=outside_workspace`） |

每条都有四格：a（拒 / 受控理由码 / 零写入）、正控（声明点名 ⇒ 通过）、
unchecked（声明读不到 ⇒ 不是"你没声明"）、反真空（把接线或判据打桩掉 ⇒ 必红）。

## 为什么断言不是"绿了就行"

"零写入"逐条从盘上读（`literature` 行数、候选行状态、`library/` 目录、被收编文件
是否还在原处），不读工具自己的返回值；反真空把接线（`_declaration_refusal` /
`_auto_intake_declaration_refusal` / `undeclared_workspace_books`）打桩成放行，
证明 a 的红是那道闸给的，不是别处顺手挡的。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from agentflow import litstage as L
from agentflow import locallib as LL
from agentflow.agent_a import AgentA
from agentflow.agent_a import run_once as A_RUN
from agentflow.fetch import FetchResult
from agentflow.providers import Candidate
from agentflow.store import Store
from agentflow.tools import build_for_role
from agentflow.tools import search_tools as ST
from agentflow.tools import table_tools as TT

from conftest import add_request

_BODY = ("Hyperplane sections of convex bodies and the volume estimate theorem give a "
         "sharp bound for maximal central sections of the unit cube. " * 4)
_NAMED = "source/paper-0.txt"


# --------------------------------------------------------------------------- 夹具


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    (st.root / "source").mkdir(parents=True, exist_ok=True)
    (st.root / _NAMED).write_text(_BODY, encoding="utf-8")
    return st


def _declare(st: Store, paths: list[str], verbatim: str = "用户点名了这些") -> None:
    (st.root / LL.DECLARATION_NAME).write_text(
        json.dumps({"paths": paths, "verbatim": verbatim}, ensure_ascii=False),
        encoding="utf-8")


def _a_registry(st: Store):
    reg = build_for_role("A", store=st, workspace_root=st.root).registry
    reg.bound_role = "A"
    return reg


def _tables(st: Store):
    reg = build_for_role("A", store=st, workspace_root=st.root).registry
    reg.bound_role = "A"
    return reg


def _adopted_dirs(st: Store) -> list[str]:
    return sorted(p.name for p in (st.root / "library").glob("*") if p.is_dir())


# ============================================================ ① search.register(path=None)


def test_one_a_a_pathless_registration_is_refused_and_nothing_lands(tmp_path):
    """① a：没有文件可核的题录直登 ⇒ `not_declared_reference`、零行、零落盘。

    改前这一笔放行（DECLAREGATE 把它划在"声明管的是文件"的适用面之外）；真机
    `lp-ball-12/14` 的 15 次直登里 14 次正是这一档。
    """
    st = _store(tmp_path)
    res = _a_registry(st).call("search.register", role="A", title="题录直登的一篇",
                               type_code="J", summary="题录：没有文件")
    assert res.ok is False, ("没有文件的题录直登竟然进了库", res.data)
    assert (res.meta or {}).get("kind") == "not_declared_reference", res.meta
    assert (res.meta or {}).get("why") == "no_file_to_check", res.meta
    assert (res.meta or {}).get("recorded") is False, res.meta
    assert st.rows("literature") == [], "拒了却写了 literature 行"
    assert _adopted_dirs(st) == [], "拒了却在 library/ 下建了目录"
    for needle in (LL.DECLARATION_NAME, "研究参考", "零写入"):
        assert needle in str(res.error or ""), (needle, res.error)


def test_one_a2_even_a_readable_declaration_cannot_cover_a_pathless_entry(tmp_path):
    """① a'：声明读得出来、也点名了别的文件 ⇒ 题录直登仍拒（没有文件可核）。"""
    st = _store(tmp_path)
    _declare(st, [_NAMED])
    res = _a_registry(st).call("search.register", role="A", title="题录直登的一篇",
                               type_code="J", summary="题录：没有文件")
    assert res.ok is False, res.data
    assert (res.meta or {}).get("kind") == "not_declared_reference", res.meta
    assert (res.meta or {}).get("declaration_state") == LL.DECLARATION_READ, res.meta
    assert st.rows("literature") == []


def test_one_b_a_declared_file_still_registers(tmp_path):
    """① 正控：用户点名了那份文件 ⇒ 带 `path=` 照常入库（不是一刀切封死）。"""
    st = _store(tmp_path)
    _declare(st, [_NAMED])
    res = _a_registry(st).call("search.register", role="A", title="被点名的一篇",
                               type_code="J", summary="题录：用户点名过",
                               path=_NAMED)
    assert res.ok, (res.error, dict(res.meta))
    assert res.data["created"] is True, res.data
    assert len(st.rows("literature")) == 1
    # 2026-11-25 裁定：落点是 `<6位号>/<名>`（推翻 B2a 的扁平落点）。
    row = st.rows("literature")[0]
    assert str(row["path"]).split("/", 1)[0] == row["lit_id"], row["path"]
    assert (st.library / str(row["path"])).is_file(), row["path"]
    assert _adopted_dirs(st) == [row["lit_id"]], _adopted_dirs(st)


def test_one_c_an_unreadable_declaration_is_unchecked_not_undeclared(tmp_path):
    """① unchecked：声明在盘上但读不出来 ⇒ `declaration_unreadable`（不是"你没声明"）。"""
    st = _store(tmp_path)
    (st.root / LL.DECLARATION_NAME).write_text("{not json", encoding="utf-8")
    res = _a_registry(st).call("search.register", role="A", title="题录直登的一篇",
                               type_code="J", summary="题录：没有文件")
    assert res.ok is False, res.data
    assert (res.meta or {}).get("kind") == "declaration_unreadable", res.meta
    assert (res.meta or {}).get("declaration_checked") is False, res.meta
    assert (res.meta or {}).get("kind") != "not_declared_reference", res.meta
    assert st.rows("literature") == []


def test_one_d_stubbing_the_wiring_makes_the_pathless_entry_land(tmp_path, monkeypatch):
    """① 反真空：把 `_declaration_refusal` 从写口摘掉 ⇒ 同一笔照旧进库（a 必红）。"""
    st = _store(tmp_path)
    reg = _a_registry(st)
    assert st.rows("literature") == []
    monkeypatch.setattr(ST, "_declaration_refusal", lambda *a, **k: None)
    res = reg.call("search.register", role="A", title="题录直登的一篇",
                   type_code="J", summary="题录：没有文件")
    assert res.ok is True, ("接线被打桩掉之后仍然拒 —— a 不是这道闸给的", res.error)
    assert st.rows("literature"), "打桩之后应当真的进库（否则反真空打不中）"


# ============================================================ ② agent_a 自动入库


class _StubProvider:
    name = "stub"

    def __init__(self, candidates):
        self.candidates = list(candidates)

    def search(self, topic, mode, description, limit):
        return list(self.candidates)


class _OkDownloader:
    def download(self, url: str, dest_dir: pathlib.Path, filename_hint: str) -> FetchResult:
        dest = pathlib.Path(dest_dir)
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / f"{filename_hint or 'file'}.txt"
        target.write_text(_BODY, encoding="utf-8")
        data = target.read_bytes()
        return FetchResult(ok=True, path=str(target), http_status=200,
                           bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                           error=None)


def _candidate() -> Candidate:
    return Candidate(
        title="Commutativity in abelian groups", year=1930, doi="10.1000/dgwide.abelian",
        authors=["A. Author"], venue="Probe Journal", type_code="J",
        summary="满足交换律的群。", pdf_url="http://example.invalid/abelian.pdf",
        landing_url=None, language="en", provider="stub", raw={"provider": "stub"})


def _admit_the_first_slot(store, *, request_id=None, slots=None, **kwargs):
    """把这一轮暂存的第一个槽位当成"已判收" —— 只替换判据输入，不绕过被测的写口。"""
    return {"ok": True,
            "admitted": [{"slot": str((slots or [""])[0]),
                          "row": {"title": "probe", "relevance": "探针：已判收"}}],
            "refused": [], "cleared": []}


def _run_auto(store, monkeypatch, *, admit: bool = True):
    add_request(store, "r-0001")
    agent = AgentA(store, providers=[_StubProvider([_candidate()])],
                   downloader=_OkDownloader(),
                   config={"download": True, "lease_seconds": 900, "max_attempts": 3})
    if admit:
        monkeypatch.setattr(L, "admission_plan", _admit_the_first_slot)
    # 收尾自驱（`_finish`）会再走一遍候选链的 `lit.admit_all` —— 那是另一条准入
    # 依据（候选行 + 读过正文），不在本路范围。这里只量"自动入库"那一笔，
    # 所以把收尾自驱摘掉，免得它替被测写口把行造出来。
    monkeypatch.setattr(A_RUN, "_finish", lambda _agent, res: res)
    return agent.run_once()


def _candidate_row(store) -> dict:
    rows = list(store.rows("lit_candidates"))
    assert len(rows) == 1, rows
    return dict(rows[0])


def test_two_a_the_auto_chain_does_not_ingest_an_undeclared_entry(tmp_path, monkeypatch):
    """② a：检索队列自动入库也过声明判据 ⇒ 未声明 ⇒ 零 literature 行、候选被结算。"""
    st = _store(tmp_path)
    res = _run_auto(st, monkeypatch)
    assert res.registered == 0, res.to_dict()
    assert st.rows("literature") == [], "自动链路把未声明的候选写进了 literature"
    assert _adopted_dirs(st) == [], "自动链路把未声明的字节搬进了 library/"
    row = _candidate_row(st)
    assert row["status"] == "rejected", row
    assert row["reason_code"] == "registration_failed", row
    reject = str(row.get("reject_reason") or "")
    assert "not_declared_reference" in reject, reject
    assert "研究参考" in reject, reject


def test_two_b_a_declared_library_entry_is_admitted(tmp_path, monkeypatch):
    """② 正控：用户点名了 `library/` ⇒ 同一条自动链路照常入库（红不是因为它永远红）。

    B2a-2（2026-11-22）曾把落点改成扁平、不建 `<lit_id>/`；2026-11-25 业主裁定
    「`<6位号>/<名>` 回归正确形态」，于是这一条回到"字节真的搬进那一条号目录"：
    读 `row["path"]` 与盘上那份文件，并断言顶层目录恰是这一行的号。
    """
    st = _store(tmp_path)
    _declare(st, ["library/"])
    res = _run_auto(st, monkeypatch)
    assert res.registered == 1, res.to_dict()
    assert len(st.rows("literature")) == 1, st.rows("literature")
    row = st.rows("literature")[0]
    assert row["path"] and (st.library / row["path"]).is_file(), row
    assert row["path"].split("/", 1)[0] == row["lit_id"], row
    assert _adopted_dirs(st) == [row["lit_id"]], "自动链路必须建这一行的号目录"


def test_two_c_an_unreadable_declaration_is_unchecked_not_undeclared(tmp_path, monkeypatch):
    """② unchecked：声明读不出来 ⇒ 拒因写 `declaration_unreadable`，不是"未声明"。"""
    st = _store(tmp_path)
    (st.root / LL.DECLARATION_NAME).write_text("{not json", encoding="utf-8")
    _run_auto(st, monkeypatch)
    assert st.rows("literature") == []
    row = _candidate_row(st)
    reject = str(row.get("reject_reason") or "")
    assert "declaration_unreadable" in reject, reject
    assert "not_declared_reference" not in reject, (
        "把「声明读不出来」折成了「你没声明」", reject)


def test_two_d_stubbing_the_wiring_makes_the_undeclared_entry_land(tmp_path, monkeypatch):
    """② 反真空：把自动链路的接线打桩成放行 ⇒ 同一笔照旧进库（a 必红）。"""
    st = _store(tmp_path)
    monkeypatch.setattr(A_RUN, "_auto_intake_declaration_refusal", lambda *a, **k: "")
    res = _run_auto(st, monkeypatch)
    assert res.registered == 1, ("接线被打桩掉之后仍然拒 —— a 不是这道闸给的",
                                 res.to_dict())
    assert len(st.rows("literature")) == 1, "打桩之后应当真的进库（否则反真空打不中）"


# ============================================================ ③ table.create(literature)


def test_three_a_table_create_cannot_make_a_row_without_a_named_file(tmp_path):
    """③ a：`table.create(table="literature")` 的 `path=None` / 未声明路径 ⇒ 受控拒、零行。"""
    st = _store(tmp_path)
    reg = _tables(st)
    for label, path in (("path=None", None), ("未声明路径", "000000/undeclared.pdf")):
        res = reg.call("table.create", table="literature",
                       row={"title": f"表口直写（{label}）", "type": "J",
                            "summary": "题录：通用写口造的行", "path": path})
        assert res.ok is False, (label, "通用写口造出了文献行", res.data)
        assert (res.meta or {}).get("kind") == "not_declared_reference", (label, res.meta)
        assert (res.meta or {}).get("recorded") is False, (label, res.meta)
        assert st.rows("literature") == [], (label, "拒了却写了行")


def test_three_b_a_declared_path_is_still_accepted(tmp_path):
    """③ 正控：声明点名了那份文件 ⇒ 照常造行（这一闸不是把通用写口封死）。"""
    st = _store(tmp_path)
    _declare(st, [_NAMED, "000000/paper-0.txt"])
    res = _tables(st).call("table.create", table="literature",
                           row={"title": "被点名的一行", "type": "J",
                                "summary": "题录：用户点名过", "path": "000000/paper-0.txt"})
    assert res.ok, (res.error, dict(res.meta))
    assert len(st.rows("literature")) == 1


def test_three_c_an_unreadable_declaration_is_unchecked_not_undeclared(tmp_path):
    """③ unchecked：声明读不出来 ⇒ `declaration_unreadable` + `declaration_checked=False`。"""
    st = _store(tmp_path)
    (st.root / LL.DECLARATION_NAME).write_text("{not json", encoding="utf-8")
    res = _tables(st).call("table.create", table="literature",
                           row={"title": "行", "type": "J", "summary": "s",
                                "path": "000000/paper-0.txt"})
    assert res.ok is False, res.data
    assert (res.meta or {}).get("kind") == "declaration_unreadable", res.meta
    assert (res.meta or {}).get("declaration_checked") is False, res.meta
    assert st.rows("literature") == []


def test_three_d_stubbing_the_wiring_lets_the_row_land(tmp_path, monkeypatch):
    """③ 反真空：把 `_declaration_refusal` 打桩成放行 ⇒ 同一笔照旧造行（a 必红）。"""
    st = _store(tmp_path)
    monkeypatch.setattr(ST, "_declaration_refusal", lambda *a, **k: None)
    res = _tables(st).call("table.create", table="literature",
                           row={"title": "打桩后造的行", "type": "J",
                                "summary": "题录：通用写口造的行", "path": None})
    assert res.ok is True, ("接线被打桩掉之后仍然拒 —— a 不是这道闸给的", res.error)
    assert len(st.rows("literature")) == 1, "打桩之后应当真的进库"


def test_three_e_table_update_cannot_make_a_row(tmp_path):
    """③ 边界（取证）：`table.update` 不是造行口 —— 未知 id 是 `not_found`，改主键是
    `primary_key_change`。所以声明闸只需接在 `create`（造行）那一笔上。

    真机读数（`temp/dgwide/ports.txt`）：`projects/*` 的 `literature` 上
    `tool:table.create` 0 次、`tool:table.update` 26 次（全是对既有行的维护）。
    """
    st = _store(tmp_path)
    _declare(st, [_NAMED, "000000/paper-0.txt"])
    reg = _tables(st)
    made = reg.call("table.create", table="literature",
                    row={"title": "已声明的一行", "type": "J", "summary": "s",
                         "path": "000000/paper-0.txt"})
    assert made.ok, made.error
    missing = reg.call("table.update", table="literature", id="9999",
                       patch={"title": "想造一行"})
    assert missing.ok is False and (missing.meta or {}).get("kind") == "not_found", missing.meta
    pk = reg.call("table.update", table="literature", id=made.data,
                  patch={"lit_id": "9999"})
    assert pk.ok is False and (pk.meta or {}).get("kind") == "primary_key_change", pk.meta
    assert len(st.rows("literature")) == 1, "update 竟然造出了第二行"


# ============================================================ ④ ingest_local 工作区外


def _outside_book(tmp_path: pathlib.Path) -> pathlib.Path:
    outside = tmp_path / "outside"
    outside.mkdir(parents=True, exist_ok=True)
    (outside / "book.txt").write_text(_BODY, encoding="utf-8")
    return outside


def test_four_a_an_outside_directory_is_refused_not_silently_ingested(tmp_path):
    """④ a：工作区外的目录 ⇒ 与 `search.register` 同口径 fail-closed 拒、零写入。

    改前 `_workspace_pairs` 把工作区外的文件"跳过" ⇒ `undeclared` 为空 ⇒ 调用方读成
    "全被声明覆盖" ⇒ 整批外部书被收编进 `literature`（DECLAREGATE 第 ④ 条绕行口）。
    """
    st = _store(tmp_path)
    outside = _outside_book(tmp_path)
    res = _a_registry(st).call("search.ingest_local", role="A",
                               books_dir=str(outside), pattern="*.txt")
    assert res.ok is False, ("工作区外的目录被整批收编了", res.data)
    assert (res.meta or {}).get("kind") == "not_declared_reference", res.meta
    assert (res.meta or {}).get("recorded") is False, res.meta
    assert (res.meta or {}).get("declaration_state") == "outside_workspace", res.meta
    assert (res.meta or {}).get("declaration_checked") is False, res.meta
    assert st.rows("literature") == [], "拒了却写了 literature 行"
    assert (outside / "book.txt").is_file(), "拒了却把外部文件搬走了"


def test_four_b_a_declared_inside_directory_is_still_ingested(tmp_path):
    """④ 正控：工作区内、用户点名 ⇒ 照常登记（不是把 ingest_local 封死）。"""
    st = _store(tmp_path)
    _declare(st, ["source/"])
    res = _a_registry(st).call("search.ingest_local", role="A",
                               books_dir="source", pattern="*.txt")
    assert res.ok, (res.error, dict(res.meta))
    assert res.data["ingested"] == 1, res.data
    assert len(st.rows("literature")) == 1


def test_four_c_an_unreadable_declaration_is_not_read_as_undeclared(tmp_path):
    """④ unchecked：工作区内 + 声明读不出来 ⇒ 拒信说"声明读不出来"，不是"你没点名"。"""
    st = _store(tmp_path)
    (st.root / LL.DECLARATION_NAME).write_text("{not json", encoding="utf-8")
    res = _a_registry(st).call("search.ingest_local", role="A",
                               books_dir="source", pattern="*.txt")
    assert res.ok is False, res.data
    assert (res.meta or {}).get("recorded") is False, res.meta
    error = str(res.error or "")
    assert "声明读不出来" in error, error
    assert "未被用户点名" not in error, ("把「声明读不出来」折成了「你没声明」", error)
    assert st.rows("literature") == []


def test_four_d_stubbing_the_declaration_check_lets_the_outside_batch_in(tmp_path, monkeypatch):
    """④ 反真空：把 `undeclared_workspace_books` 打桩成"全放行" ⇒ 外部书照旧进库。"""
    st = _store(tmp_path)
    outside = _outside_book(tmp_path)
    reg = _a_registry(st)
    monkeypatch.setattr(LL, "undeclared_workspace_books", lambda *a, **k: ([], ""))
    res = reg.call("search.ingest_local", role="A", books_dir=str(outside),
                   pattern="*.txt")
    assert res.ok is True, ("声明核被打桩成全放行之后仍然拒 —— a 不是这道闸给的",
                            res.error)
    assert len(st.rows("literature")) == 1, "打桩之后应当真的进库（否则反真空打不中）"
