# -*- coding: utf-8 -*-
"""GHV8-EDGE（2026-11-28）：`fixghv8/REPORT.md` §⑧ 的两个「已知边界」的判据。

## 两个边界（改前实测在 `temp/fixghv8edge/before-probe.txt`）

1. `doc.write_mapping` 经 `papermapping.write_appendix` 往正文补插 `\\input{mapping-appendix}`
   的那一次 `tex.write_bytes` 不过 `paper_body_gate`：同一个工作区里 `fs.write` 拒
   `body_citations_missing` / `dangling_citation`，这条写口照样改掉 `main.tex` 的字节，
   返回里连 `citations` / `missing` / `anti_vacuum` 三格都没有。
2. `fs.move` 把二进制（`main.pdf`）搬进 `out/package/` 且 `MAPPING.json` 已有行时误拒：
   补丁对源无脑 `_decode_text(...)[0]`，而它对二进制不抛错、返回带替换的文本 ⇒ 0 条记号
   ⇒ `body_citations_missing`（PDF 不是正文）。

## 这一组守什么（每条都有正控 + 反真空/负控）

| 判据 | 造什么 | 期望 |
|---|---|---|
| a | 合法补插：正文是一个 `definition` 环境（正文零台账记号，表 1 行） | `doc.write_mapping` `ok=True`、`\\input` 恰好 1 行；同一道闸按"手写"问 ⇒ 拒 |
| b | 反真空：把"框架补插"与"手写"的区分摘掉（`_framework_appendix_insertion` 恒 False） | a 的那一笔变红 `body_citations_missing`、正文与三份一个字节没写 |
| c | 手写正文塞坏引用（`stmt:999999`）+ 经 `doc.write_mapping` 那条口 | 拒 `dangling_citation`、`main.tex` 字节不变、三份都没落 |
| c' | 同现场把坏引用改回真引用（负控） | 不再拒 `dangling_citation`（红是那个坏引用给的） |
| d | `fs.move` 二进制（`.pdf`）进 `out/package/`（MAPPING 有行） | 放行、字节逐字落盘；`_moved_paper_text` 的理由是 `binary_*` |
| e | `fs.move` 文本（含 `stmt:999999`）进 `out/package/` | 拒 `dangling_citation`、目标不在盘上、源还在（照旧） |
| f | 反真空：把二进制的豁免摘掉（`_moved_paper_text` 恒按文本返回） | d 的那一笔变红 `body_citations_missing` |
| g | 二进制也不能绕过成文门 | 零签零地基的同一笔 `fs.move`（`.pdf`）⇒ 拒 `no_evidence_chain`、目标不在盘上 |

判据只落 `tmp_path`，不碰 `projects/*`。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import papermapping as PM
from agentflow import schema as S
from agentflow.conductor import calling_as
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import doc_tools as DT
from agentflow.tools import fs_tools as FT

TS = "2026-11-28T12:00:00+08:00"
APPENDIX_INPUT = "\\input{mapping-appendix}"

#: 合法的正文形态：一个 `definition` 环境 —— 定义行没有证明稿，正文里因此没有 `stmt:`
#: 记号（这正是反真空那一问会误伤的那一档：真机里定义行的记号只出现在附录里）。
DEF_BODY = ("\\documentclass{article}\n\\begin{document}\n"
            "\\begin{definition}\\label{def:x} 设 $G$ 是一个群。\\end{definition}\n"
            "\\end{document}\n")
DEF_ROW = {"kind": "definition", "label": "def:x", "env_no": 1,
           "ledger_id": "stmt:000001", "proof_no": 1,
           "citation_loc_reason": "我方自产的定义，没有外部引文"}
#: 坏引用形态：正文里写着不存在的命题号（`\\allowbreak` 是真机上 G 的断行写法）。
BOGUS_BODY = ("\\documentclass{article}\n\\begin{document}\n"
              "\\begin{lemma}\\label{lem:x} 由 \\texttt{stmt:\\allowbreak999999} 即得。"
              "\\end{lemma}\n"
              "\\end{document}\n")
REPAIRED_BODY = BOGUS_BODY.replace("stmt:\\allowbreak999999", "stmt:\\allowbreak000001")
LEMMA_ROW = {"kind": "lemma", "label": "lem:x", "env_no": 1,
             "ledger_id": "stmt:000001", "proof_no": 1, "file": "main.tex",
             "citation_loc_reason": "我方自产命题，没有外部引文"}
CLEAN_BODY = ("\\documentclass{article}\n\\begin{document}\n"
              "由 \\texttt{stmt:\\allowbreak000001} 即得。\n"
              "\\end{document}\n")
#: `%PDF` 头 + NUL / 控制字节：真实 PDF 的头部形态（后缀那一档已经先命中）。
PDF_BYTES = (b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<< /Type /Catalog >>\n"
             b"stream\n\x00\x01\x02binary\xff\xfe\nendstream\n%%EOF\n")


# ---------------------------------------------------------------- 夹具


def _statement(st: Store, stmt_id: str, *, kind: str = "lemma", proof: str = "") -> None:
    row = S.Statement(
        stmt_id=stmt_id, origin="own_result", kind=kind, label=f"Item {stmt_id}",
        statement_text="命题短版", statement_full="若假设 A 成立，则结论 B 成立",
        proof_text=proof, quote_verified=None,
        quote_reason="判据夹具：这一条没有可比的全文",
        evidence_kind="cross_check", status="active", created_at=TS)
    row.validate()
    with st.tx("statements", actor="test", note="edge fixture") as tx:
        tx.upsert("statements", row.to_dict(), note="edge fixture")


def _ws(tmp_path: pathlib.Path, *, base: bool = True,
        kind: str = "lemma") -> tuple[Store, pathlib.Path, object]:
    """一个真工作区：`data/`、`out/package/`、`notes/` 都在同一个根下。"""
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    for rel in ("out/package", "notes"):
        (root / rel).mkdir(parents=True, exist_ok=True)
    if base:
        _statement(st, "000001", kind=kind, proof="第一步，由假设 A 逐行推得 B。")
    reg = build_registry(store=st, workspace_root=root).registry
    return st, root, reg


def _call(reg, role: str, tool: str, **params):
    with calling_as("t-ghv8edge", role):
        return reg.call(tool, role=role, **params)


def _put_mapping(root: pathlib.Path, rows: list[dict] | None = None) -> pathlib.Path:
    path = root / "out" / "package" / "MAPPING.json"
    path.write_text(json.dumps({"schema_version": 1, "rows": list(rows or [DEF_ROW])},
                               ensure_ascii=False), encoding="utf-8", newline="\n")
    return path


def _tex(root: pathlib.Path) -> pathlib.Path:
    return root / "out" / "package" / "main.tex"


def _sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _three_absent(root: pathlib.Path) -> None:
    """三份都没落 —— 拒的时候 `write_package` 一次都没被调到。"""
    for name in (PM.MAPPING_JSON_NAME, PM.MAPPING_MD_NAME, PM.APPENDIX_FILE_NAME,
                 PM.AI_DISCLOSURE_FILE_NAME):
        assert not (root / "out" / "package" / name).exists(), f"被拒了却落了 {name}"


# ================================================================ a 合法补插


def test_a_the_frameworks_own_appendix_input_is_not_refused(
        tmp_path: pathlib.Path) -> None:
    """a：正文零记号、这一次调用要写 1 行表 ⇒ 框架补插那一行不算「正文缺引用」。"""
    st, root, reg = _ws(tmp_path, kind="definition")
    body = _tex(root)
    body.write_text(DEF_BODY, encoding="utf-8")

    res = _call(reg, "G", "doc.write_mapping", project=".", rows=[DEF_ROW])
    assert res.ok is True, ("合法补插被自己的闸拦了", res.error, res.meta)
    text = body.read_text(encoding="utf-8")
    assert text == PM.appendix_input_patch(DEF_BODY), (
        "补插只该加框架那两条 \\input、不该动正文别的字节")
    assert text.count(APPENDIX_INPUT) == 1, text
    assert text.count(PM.AI_DISCLOSURE_INPUT) == 1, text
    assert text.index(APPENDIX_INPUT) < text.index(PM.AI_DISCLOSURE_INPUT), (
        "声明要排在唯一对应表之后")
    assert (root / "out" / "package" / PM.MAPPING_JSON_NAME).is_file()
    assert (root / "out" / "package" / PM.AI_DISCLOSURE_FILE_NAME).is_file()

    # 同一道闸、同一份字节，按「手写」问 ⇒ 反真空那一问必须拒（红是那一问给的）
    hand = DT.paper_body_gate(st.rows, root=root, tex=text,
                              rel="out/package/main.tex",
                              package_dir=root / "out" / "package", mapping_rows=1)
    assert hand["checked"] is True and hand["refuse"] is True, hand
    assert hand["kind"] == "body_citations_missing", hand
    assert hand["anti_vacuum"] == "missing", hand
    # 按「框架补插」问 ⇒ 不拒，且读数说清为什么（不是悄悄放过）
    fw = DT.paper_body_gate(st.rows, root=root, tex=text,
                            rel="out/package/main.tex",
                            package_dir=root / "out" / "package",
                            prior=DEF_BODY, mapping_rows=1,
                            origin=DT.BODY_ORIGIN_FRAMEWORK_APPENDIX)
    assert fw["refuse"] is False and fw["checked"] is True, fw
    assert fw["framework_insert"] is True, fw
    assert fw["anti_vacuum"] == "framework_appendix_input", fw


# ================================================================ b 反真空（摘掉区分）


def test_b_removing_the_framework_handwritten_distinction_makes_a_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """b 反真空：把「框架补插 vs 手写」的区分摘掉 ⇒ a 的那一笔变红、一个字节不写。"""
    st, root, reg = _ws(tmp_path, kind="definition")
    body = _tex(root)
    body.write_text(DEF_BODY, encoding="utf-8")
    before = body.read_bytes()

    monkeypatch.setattr(DT, "_framework_appendix_insertion", lambda *a, **k: False)
    res = _call(reg, "G", "doc.write_mapping", project=".", rows=[DEF_ROW])
    assert res.ok is False, ("摘掉区分之后这一笔仍放行 ⇒ a 的绿不是这道闸给的",
                             res.data, res.meta)
    assert res.meta.get("kind") == "body_citations_missing", res.meta
    assert res.meta.get("anti_vacuum") == "missing", res.meta
    assert str(res.meta.get("path")) == "out/package/main.tex", res.meta
    assert body.read_bytes() == before, "被拒的那一笔改了正文的字节"
    _three_absent(root)


# ================================================================ c 手写坏引用经这条口


def test_c_a_handwritten_bad_citation_cannot_ride_the_mapping_port(
        tmp_path: pathlib.Path) -> None:
    """c：正文里手写的 `stmt:999999` 经 `doc.write_mapping` 那条口 ⇒ 仍被拒、零字节。"""
    st, root, reg = _ws(tmp_path)
    body = _tex(root)
    body.write_text(BOGUS_BODY, encoding="utf-8")
    before_sha, before = _sha(body), body.read_bytes()

    res = _call(reg, "G", "doc.write_mapping", project=".", rows=[LEMMA_ROW])
    assert res.ok is False, ("这条写口补插时没核正文 —— 手写的坏引用借它溜过去了",
                             res.data, res.meta)
    assert res.meta.get("kind") == "dangling_citation", res.meta
    assert res.meta.get("written") is False, res.meta
    assert res.meta.get("anti_vacuum") == "ok", res.meta
    missing = res.meta.get("missing") or []
    assert [m.get("citation") for m in missing] == ["stmt:999999"], missing
    error = str(res.error or "")
    assert "statements 表里没有 stmt_id='999999'" in error, error
    assert "一个字节都没写" in error, error
    assert _sha(body) == before_sha and body.read_bytes() == before, (
        "被拒的那一笔改了正文的字节")
    assert body.read_text(encoding="utf-8").count(APPENDIX_INPUT) == 0
    _three_absent(root)


def test_c2_the_same_body_with_a_real_citation_is_not_refused_for_dangling(
        tmp_path: pathlib.Path) -> None:
    """c'（c 的负控）：同一份正文把 `999999` 换成真号 ⇒ 不再拒 `dangling_citation`。"""
    st, root, reg = _ws(tmp_path)
    body = _tex(root)
    body.write_text(REPAIRED_BODY, encoding="utf-8")

    res = _call(reg, "G", "doc.write_mapping", project=".", rows=[LEMMA_ROW])
    assert res.meta.get("kind") != "dangling_citation", (
        "红是那个坏引用给的，不是这条写口逢稿必拒", res.error, res.meta)
    assert body.read_text(encoding="utf-8").count(APPENDIX_INPUT) == 1, (
        "补插没发生 ⇒ c 的拒信也不是它给的", res.error, res.meta)


# ================================================================ d 二进制搬入


def test_d_a_binary_moved_into_the_package_is_not_judged_as_a_body(
        tmp_path: pathlib.Path) -> None:
    """d：`fs.move` 一份 `.pdf` 进 `out/package/`（MAPPING 已有行）⇒ 不因正文核被拒。"""
    st, root, reg = _ws(tmp_path)
    _put_mapping(root)
    src = root / "notes" / "main.pdf"
    src.write_bytes(PDF_BYTES)
    dst = root / "out" / "package" / "main.pdf"

    text, why = FT._moved_paper_text(src)
    assert why.startswith("binary_"), (
        "判据前提：这一份必须被判成二进制（否则 d 测的不是豁免那一刀）", why)
    assert text == "", why

    res = _call(reg, "G", "fs.move", src="notes/main.pdf", dst="out/package/main.pdf")
    assert res.ok is True, ("二进制不是正文 ⇒ 不许因 body_citations_missing 误伤",
                            res.error, res.meta)
    assert dst.is_file() and dst.read_bytes() == PDF_BYTES, "搬进来的字节变了"
    assert not src.exists()


# ================================================================ e 文本搬入（照旧）


def test_e_a_text_with_a_bad_citation_is_still_refused_on_move(
        tmp_path: pathlib.Path) -> None:
    """e：`fs.move` 一份带 `stmt:999999` 的 `.tex` 进 `out/package/` ⇒ 照旧拒。"""
    st, root, reg = _ws(tmp_path)
    _put_mapping(root)
    src = root / "notes" / "main.tex"
    src.write_bytes(BOGUS_BODY.encode("utf-8"))
    dst = root / "out" / "package" / "main.tex"

    res = _call(reg, "G", "fs.move", src="notes/main.tex", dst="out/package/main.tex")
    assert res.ok is False, ("文本进论文包仍要过正文核", res.data, res.meta)
    assert res.meta.get("kind") == "dangling_citation", res.meta
    assert res.meta.get("written") is False, res.meta
    assert not dst.exists(), "被拒了却仍落盘"
    assert src.read_bytes() == BOGUS_BODY.encode("utf-8"), "被拒的那一笔把源挪走了"

    # 正控：同一现场换成干净文本 ⇒ 放行（e 的红不是"搬文本一律拒"）
    src_ok = root / "notes" / "clean.tex"
    src_ok.write_bytes(CLEAN_BODY.encode("utf-8"))
    res_ok = _call(reg, "G", "fs.move", src="notes/clean.tex",
                   dst="out/package/clean.tex")
    assert res_ok.ok is True, (res_ok.error, res_ok.meta)


# ================================================================ f 反真空（摘掉豁免）


def test_f_removing_the_binary_exemption_makes_d_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """f 反真空：把二进制的豁免摘掉（源一律按文本返回）⇒ d 的那一笔变红。"""
    st, root, reg = _ws(tmp_path)
    _put_mapping(root)
    src = root / "notes" / "main.pdf"
    src.write_bytes(PDF_BYTES)
    dst = root / "out" / "package" / "main.pdf"

    monkeypatch.setattr(
        FT, "_moved_paper_text",
        lambda p: (p.read_bytes().decode("utf-8", errors="replace"), ""))
    res = _call(reg, "G", "fs.move", src="notes/main.pdf", dst="out/package/main.pdf")
    assert res.ok is False, ("摘掉豁免之后这一笔仍放行 ⇒ d 的绿不是那一刀给的",
                             res.data, res.meta)
    assert res.meta.get("kind") == "body_citations_missing", res.meta
    assert not dst.exists(), "被拒了却仍落盘"


# ================================================================ g 门照旧


def test_g_a_binary_still_cannot_bypass_the_writing_gate(tmp_path: pathlib.Path) -> None:
    """g：二进制免的只是"正文核"这一刀；成文门（零签零地基）照旧拦它。"""
    st, root, reg = _ws(tmp_path, base=False)
    src = root / "notes" / "main.pdf"
    src.write_bytes(PDF_BYTES)
    dst = root / "out" / "package" / "main.pdf"

    res = _call(reg, "G", "fs.move", src="notes/main.pdf", dst="out/package/main.pdf")
    assert res.ok is False, ("零签零地基下二进制搬进论文包 ⇒ 成文门仍要拦",
                             res.data, res.meta)
    assert res.meta.get("kind") == "no_evidence_chain", res.meta
    assert not dst.exists(), "被拒了却仍落盘"
