# -*- coding: utf-8 -*-
"""GHV8-8 判据 A 组：`out/package/**` 的写口与 `doc.build_document` 同门。

## 现场（`temp/ghv8/REPORT.md` ①，本路复算在 `temp/fixghv8/`）

`out/package/main.tex` 是 `main.pdf` 的源文件，能写到它的口有五条
（`fs.write` / `fs.edit` / `fs.move` / `doc.write_mapping` 补插 `\\input` /
`doc.build_document` 的 `out_path`）。核引用存在性与证据锚的只有 `doc.build_document`，
而它被自己的覆盖守卫（`out_path_would_clobber`）挡在 `main.tex` 之外 ⇒ 门与写口错位。
更硬的一处：`fs.edit` 连成文门都没有（零签零地基下 `fs.edit(main.tex)` 实测改字节成功）。

## 这一组守什么（每条都有正控 + 反真空/负控）

| 判据 | 造什么 | 期望 |
|---|---|---|
| a1 | 正文含 `\\texttt{stmt:\\allowbreak999999}` | 拒 `dangling_citation`、零字节、拒信点名那句原话 |
| a2 | 正文两条记号都指向真行（`\\allowbreak` 与裸写各一） | 放行（不误伤合规稿） |
| a3 | `MAPPING.json` 有行 + 正文零记号 | 拒 `body_citations_missing`、零字节；没有 MAPPING ⇒ 同一份正文放行 |
| a4 | 直接问 `check_citations([], …)` | `checked=True`、`missing=[]`（"零条"不是"都对"）⇒ 写口侧必须给 `anti_vacuum="no_mapping_yet"` |
| a5 | `documents` 里 `kind=paper` 的 proof 断言证据不成立 | 拒 `proof_evidence_not_found`；改成 `proof_review` ⇒ 放行（红是"proof 档"给的） |
| a6 | `fs.edit` 把一处真引用改成坏引用 | 拒、盘上字节与改前完全一致；再改一处措辞 ⇒ 放行 |
| a7 | `M` 写 `out/package/ACCEPTANCE-TARGETS.json` | 放行（机器可判产物豁免面没被吃掉） |
| a8 | 把 `fs_tools._paper_body_refusal` 打桩成恒空 | a1 / a3 必须变绿（红是这道闸给的，不是别的闸顺手拦的） |
| a9 | 没有 store 的装配 / `rows_of=None` | 不拒，且 `paper_body_gate` 返回 `checked=False`（"没查"不是"都对"） |
| a10 | 零签零地基下 `fs.edit(main.tex)` | 拒 `no_evidence_chain`、字节不动（补齐成文门，与 `fs.write` 同门） |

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

from agentflow import schema as S
from agentflow.conductor import calling_as
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import doc_tools as DT
from agentflow.tools import fs_tools as FT

from conftest import add_literature

TS = "2026-11-28T12:00:00+08:00"

CLEAN_BODY = ("\\documentclass{article}\n\\begin{document}\n"
              "\\begin{lemma}\\label{lem:x} 由 \\texttt{stmt:\\allowbreak000001} 即得。"
              "\\end{lemma}\n"
              "\\end{document}\n")
BOGUS_BODY = CLEAN_BODY.replace("stmt:\\allowbreak000001", "stmt:\\allowbreak999999")
EMPTY_BODY = "\\documentclass{article}\n\\begin{document}\n没有引用。\n\\end{document}\n"
MAPPING_ROW = {"kind": "lemma", "label": "lem:x", "env_no": 1,
               "ledger_id": "stmt:000001", "proof_no": 1, "file": "main.tex"}


# ---------------------------------------------------------------- 夹具


def _statement(st: Store, stmt_id: str, *, proof: str = "") -> None:
    stmt = S.Statement(
        stmt_id=stmt_id, origin="own_result", kind="lemma", label=f"Lemma {stmt_id}",
        statement_text="命题短版", statement_full="若假设 A 成立，则结论 B 成立",
        proof_text=proof, quote_verified=None,
        quote_reason="还没校验：这一条没有可比的全文",
        evidence_kind="cross_check", status="active", created_at=TS)
    stmt.validate()
    with st.tx("statements", actor="test", note="stmt fixture") as tx:
        tx.upsert("statements", stmt.to_dict(), note="stmt fixture")


def _ws(tmp_path: pathlib.Path, *, statement: bool = True) -> tuple[Store, pathlib.Path, object]:
    """一个真工作区：`data/`、`out/package/` 都在同一个根下（与真机同口径）。"""
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    (root / "out" / "package").mkdir(parents=True, exist_ok=True)
    if statement:
        _statement(st, "000001", proof="第一步，由假设 A 逐行推得 B。")
    reg = build_registry(store=st, workspace_root=root).registry
    return st, root, reg


def _call(reg, role: str, tool: str, **params):
    with calling_as("t-ghv8-a", role):
        return reg.call(tool, role=role, **params)


def _put_mapping(root: pathlib.Path, rows: list[dict] | None = None) -> pathlib.Path:
    path = root / "out" / "package" / "MAPPING.json"
    path.write_text(json.dumps({"schema_version": 1, "rows": list(rows or [MAPPING_ROW])},
                               ensure_ascii=False), encoding="utf-8", newline="\n")
    return path


def _paper_row(*, evidence_kind: str) -> dict:
    """一条 `kind=paper` 的 documents 行（`paper_body_gate` 的证据锚那一支读它）。"""
    return {
        "doc_id": "000000", "kind": "paper", "title": "探针论文",
        "markdown_path": "manuscripts/G/000000.md",
        "sections": [{"heading": "1", "body": "正文"}],
        "claims": [{"claim_id": "claim-1", "text": "若 A 则 B",
                    "citations": ["stmt:000001"], "evidence_kind": evidence_kind,
                    "proof_location": "work/proof-does-not-exist.lean:1",
                    "disclaimer": "逐行审阅过的证明，未经机器检查",
                    "section": "1"}],
        "open_problems": [], "status": "draft", "review_rounds": 0, "revision": 1,
        "created_at": TS, "updated_at": TS, "created_by": "agent-G",
    }


def _seed_paper_row(st: Store, row: dict) -> None:
    with st.tx("documents", actor="fixture", note="fixture paper row") as tx:
        tx.upsert("documents", row, note="fixture paper row")


def _sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ================================================================ a1 坏引用


def test_a1_a_dangling_body_citation_is_refused_with_zero_bytes(
        tmp_path: pathlib.Path) -> None:
    """a1（审计判据 9 的正控）：正文引一个不存在的 `stmt:999999` ⇒ 拒、零字节。"""
    st, root, reg = _ws(tmp_path)
    res = _call(reg, "G", "fs.write", path="out/package/main.tex", content=BOGUS_BODY)

    assert res.ok is False, ("改前这里 ok=True 并真落盘（审计原话「现在是写成功」）",
                             res.data, res.meta)
    assert res.meta.get("kind") == "dangling_citation", res.meta
    assert res.meta.get("written") is False, res.meta
    error = str(res.error or "")
    assert "statements 表里没有 stmt_id='999999'" in error, error
    assert "一个字节都没写" in error, error
    assert not (root / "out" / "package" / "main.tex").exists(), "被拒了却仍落盘"
    missing = res.meta.get("missing") or []
    assert [m.get("citation") for m in missing] == ["stmt:999999"], missing


# ================================================================ a2 正控：真稿放行


def test_a2_a_clean_manuscript_passes_in_both_spellings(tmp_path: pathlib.Path) -> None:
    """a2 正控：记号都指向真行 ⇒ 放行；`\\allowbreak` 与裸写两种形态都认。"""
    st, root, reg = _ws(tmp_path)
    add_literature(st, "000001", title="真文献", processed=True)
    body = ("\\documentclass{article}\n\\begin{document}\n"
            "由 \\texttt{stmt:\\allowbreak000001} 与 \\texttt{lit:000001} 即得。\n"
            "\\end{document}\n")
    res = _call(reg, "G", "fs.write", path="out/package/main.tex", content=body)
    assert res.ok is True, (res.error, res.meta)
    written = root / "out" / "package" / "main.tex"
    assert written.is_file() and written.read_text(encoding="utf-8") == body

    # 同一个工作区里再覆盖一次：改成不带 `\allowbreak` 的裸写，仍须放行
    plain = body.replace("stmt:\\allowbreak000001", "stmt:000001")
    res2 = _call(reg, "G", "fs.write", path="out/package/main.tex", content=plain,
                 overwrite=True)
    assert res2.ok is True, ("只认一种写法会让另一个方向的稿被拒", res2.error, res2.meta)


# ================================================================ a3 反真空：表有行、正文零记号


def test_a3_mapping_without_body_citations_is_allowed(tmp_path: pathlib.Path) -> None:
    """a3（2026-12-21 口径）：台账引用只在 MAPPING 和附录 —— 正文零记号是正确的。

    旧反真空 `body_citations_missing` 已废（它逼 G 把台账锚点塞进正文/注释，与 H
    的 B① 冲突）。现在 MAPPING 有行 + 正文零记号 ⇒ 放行，anti_vacuum 记
    `mapping_only`；没有 MAPPING 时记 `no_mapping_yet`。
    """
    st, root, reg = _ws(tmp_path)
    _put_mapping(root)
    res = _call(reg, "G", "fs.write", path="out/package/main.tex", content=EMPTY_BODY)
    assert res.ok is True, ("新口径：正文零台账引用 + MAPPING 有行 ⇒ 应该放行",
                            res.error, res.meta)
    assert (root / "out" / "package" / "main.tex").is_file()
    gate = DT.paper_body_gate(st.rows, root=root, tex=EMPTY_BODY,
                              package_dir=root / "out" / "package", mapping_rows=1)
    assert gate["checked"] is True and gate["refuse"] is False, gate
    assert gate["anti_vacuum"] == "mapping_only", gate

    # 没有 MAPPING 时同一份正文照旧放行，读数记 no_mapping_yet。
    st2, root2, reg2 = _ws(tmp_path / "no_mapping")
    res2 = _call(reg2, "G", "fs.write", path="out/package/main.tex", content=EMPTY_BODY)
    assert res2.ok is True, ("把「还没到写表那一步」判红 = 误伤早期成文",
                             res2.error, res2.meta)
    gate2 = DT.paper_body_gate(st2.rows, root=root2, tex=EMPTY_BODY,
                               package_dir=root2 / "out" / "package")
    assert gate2["anti_vacuum"] == "no_mapping_yet", gate2


# ================================================================ a4 反真空的读数那一格


def test_a4_zero_citations_is_not_all_green(tmp_path: pathlib.Path) -> None:
    """a4：`check_citations([], …)` 本身就是真空通过 —— 写口侧必须另给 `no_mapping_yet`。"""
    st, root, reg = _ws(tmp_path)
    got = DT.check_citations(st.rows, [{"claim_id": "x", "citations": []}])
    assert got["checked"] is True and got["missing"] == [], got
    gate = DT.paper_body_gate(st.rows, root=root, tex=EMPTY_BODY,
                              package_dir=root / "out" / "package")
    assert gate["checked"] is True and gate["refuse"] is False, gate
    assert gate["anti_vacuum"] == "no_mapping_yet", (
        "零记号 + 没有表必须记 no_mapping_yet；记成 ok 就等于把「没查」说成「都对」", gate)


# ================================================================ a5 证据锚


def test_a5_a_proof_claim_without_evidence_blocks_the_write(
        tmp_path: pathlib.Path) -> None:
    """a5：`documents` 里 `kind=paper` 的 proof 断言证据不成立 ⇒ 拒；降成 proof_review ⇒ 放行。"""
    st, root, reg = _ws(tmp_path)
    row = _paper_row(evidence_kind="proof")
    _seed_paper_row(st, row)

    res = _call(reg, "G", "fs.write", path="out/package/main.tex", content=CLEAN_BODY)
    assert res.ok is False, (res.data, res.meta)
    assert res.meta.get("kind") == "proof_evidence_not_found", res.meta
    assert not (root / "out" / "package" / "main.tex").exists()
    problems = res.meta.get("problems") or []
    assert problems, "拒了却没给 problems —— 模型不知道该改哪一条"

    # 负控：把 evidence_kind 降成 proof_review ⇒ 同一份正文放行（红是"proof 档"给的）
    row["claims"][0]["evidence_kind"] = "proof_review"
    _seed_paper_row(st, row)
    res2 = _call(reg, "G", "fs.write", path="out/package/main.tex", content=CLEAN_BODY)
    assert res2.ok is True, (res2.error, res2.meta)


# ================================================================ a6 fs.edit 同门


def test_a6_fs_edit_shares_the_body_gate_and_leaves_bytes_untouched(
        tmp_path: pathlib.Path) -> None:
    """a6：`fs.edit` 塞坏引用 ⇒ 拒、落盘字节完全一致；改措辞 ⇒ 放行。"""
    st, root, reg = _ws(tmp_path)
    body = root / "out" / "package" / "main.tex"
    assert _call(reg, "G", "fs.write", path="out/package/main.tex",
                 content=CLEAN_BODY).ok
    before_sha, before_bytes = _sha(body), body.read_bytes()
    assert _call(reg, "G", "fs.read", path="out/package/main.tex").ok

    bad = _call(reg, "G", "fs.edit", path="out/package/main.tex",
                old_string="stmt:\\allowbreak000001", new_string="stmt:\\allowbreak999999")
    assert bad.ok is False, ("fs.edit 是同一条写口，不能在这里绕过引用核对",
                             bad.data, bad.meta)
    assert bad.meta.get("kind") == "dangling_citation", bad.meta
    assert _sha(body) == before_sha and body.read_bytes() == before_bytes, (
        "被拒的编辑改动了盘上的字节")

    assert _call(reg, "G", "fs.read", path="out/package/main.tex").ok
    good = _call(reg, "G", "fs.edit", path="out/package/main.tex",
                 old_string="即得。", new_string="即得（这一处只改措辞）。")
    assert good.ok is True, (good.error, good.meta)
    assert "这一处只改措辞" in body.read_text(encoding="utf-8")


# ================================================================ a7 M 的豁免面


def test_a7_the_acceptance_table_is_still_exempt(tmp_path: pathlib.Path) -> None:
    """a7：`out/package/ACCEPTANCE-TARGETS.json` 不是正文 ⇒ 新闸不吃它（M 的收工必需物）。"""
    st, root, reg = _ws(tmp_path)
    _put_mapping(root)
    res = _call(reg, "M", "fs.write", path="out/package/ACCEPTANCE-TARGETS.json",
                content='{"checks": []}\n')
    assert res.ok is True, ("收工必需物被这道闸挡住 —— 与 paperwork-first 口径相反",
                            res.error, res.meta)
    assert (root / "out" / "package" / "ACCEPTANCE-TARGETS.json").is_file()


# ================================================================ a8 负控：摘掉闸


def test_a8_removing_the_gate_makes_the_reds_green(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """a8 反真空：把 `_paper_body_refusal` 摘掉 ⇒ a1 / a3 必须变绿（红是这道闸给的）。"""
    st, root, reg = _ws(tmp_path)
    res = _call(reg, "G", "fs.write", path="out/package/main.tex", content=BOGUS_BODY)
    assert res.ok is False, "前提：不摘闸时这条必须红"

    monkeypatch.setattr(FT, "_paper_body_refusal", lambda *a, **k: None)
    res2 = _call(reg, "G", "fs.write", path="out/package/main.tex", content=BOGUS_BODY)
    assert res2.ok is True, ("摘掉闸之后这条应该写得进去 —— 否则 a1 的红不是它给的",
                             res2.error, res2.meta)

    st3, root3, reg3 = _ws(tmp_path / "vacuum")
    _put_mapping(root3)
    res3 = _call(reg3, "G", "fs.write", path="out/package/main.tex", content=EMPTY_BODY)
    assert res3.ok is True, (res3.error, res3.meta)


# ================================================================ a9 三态


def test_a9_without_a_store_nothing_is_claimed_to_be_checked(tmp_path: pathlib.Path) -> None:
    """a9：`rows_of=None` ⇒ `checked=False`；只绑 root 的装配整组不装这道闸（边界，不是豁免）。"""
    st, root, reg = _ws(tmp_path)
    gate = DT.paper_body_gate(None, root=root, tex=BOGUS_BODY,
                              package_dir=root / "out" / "package")
    assert gate["checked"] is False and gate["refuse"] is False, gate
    assert gate["anti_vacuum"] == "no_store", gate

    no_store = FT.FsContext(root=root)          # 只绑 root 的旧装配：`store=None`
    assert no_store.store is None
    assert FT._paper_body_refusal(no_store, "out/package/main.tex", BOGUS_BODY) is None, (
        "没有台账就整组不装这道闸（边界与 `_paper_writing_refusal` 同一条；"
        "生产装配 `build_registry(store=…)` 一定带 store）")


# ================================================================ a10 fs.edit 的成文门


def test_a10_fs_edit_needs_a_sign_or_a_base_like_fs_write(tmp_path: pathlib.Path) -> None:
    """a10：零签零地基下 `fs.edit(main.tex)` 不再能改字节（补上那道空着的成文门）。"""
    st, root, reg = _ws(tmp_path, statement=False)
    body = root / "out" / "package" / "main.tex"
    body.write_text(CLEAN_BODY, encoding="utf-8")
    before = body.read_bytes()
    assert _call(reg, "G", "fs.read", path="out/package/main.tex").ok

    res = _call(reg, "G", "fs.edit", path="out/package/main.tex",
                old_string="即得。", new_string="即得（零签改的）。")
    assert res.ok is False, ("零签零地基下 `fs.edit` 改了正文 = 成文门还有一条侧门",
                             res.data, res.meta)
    assert res.meta.get("kind") == "no_evidence_chain", res.meta
    assert body.read_bytes() == before, "被拒的编辑改动了盘上的字节"

    # 正控：补一条有效地基 ⇒ 同一笔编辑放行
    st2, root2, reg2 = _ws(tmp_path / "with_base", statement=True)
    body2 = root2 / "out" / "package" / "main.tex"
    body2.write_text(CLEAN_BODY, encoding="utf-8")
    assert _call(reg2, "G", "fs.read", path="out/package/main.tex").ok
    res2 = _call(reg2, "G", "fs.edit", path="out/package/main.tex",
                 old_string="即得。", new_string="即得（有地基改的）。")
    assert res2.ok is True, (res2.error, res2.meta)
