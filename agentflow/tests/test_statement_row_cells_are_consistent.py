# -*- coding: utf-8 -*-
"""判据：`statements` 一行的两格必须自洽（`proof_text` ↔ `proof_sha256`、`manuscript_id` ↔ 稿号）。

## 这一份守什么（2026-11-30 两处真机脏值）

工作区 A `projects/ode-cdc-p346` 与工作区 B `temp/inherit-impl/target-e2e` 的
`stmt:000039`：行内 `proof_text` 停在第 1 份证明的正文（正文 sha `b66b68d2…`），
而 `proof_sha256` 是第 2 份证明的（`015e6b9a…`）；只有 A 还多一处
`manuscript_id=000013` 指着并不存在的稿（`proof_no=2` 指向
`manuscripts/F/f-proof-000009.md`，号 000009）。

两处都不是「`proof_sha256` 不在 `manuscript_sha256` 里」那种假脏：那一对是
正文 sha（`## 证明` 那一节）与整文件字节 sha，两把尺本来就不同。
夹具把两把尺都记上（`manuscript_sha256` 记字节 sha），a / c 只比正文那一把。

| 判据 | 它钉的事 | 红的样子 |
|---|---|---|
| a | 全表：每一行 `proof_sha256` 非空时，行内 `proof_text` 的正文 sha 必须等于它；改一个字节 ⇒ 红 | 脏行进不了读数 / 改字节后仍绿 |
| b | 全表：`manuscript_id` 必须等于 `proof_no` 指向那份稿的号（号从路径取）；塞一个错号 ⇒ 红 | 只比"有号"不比"是哪个号" |
| c | `proof_sha256` == `proofs[proof_no]` 的正文 sha == 现行稿 `## 证明` 的正文 sha（三处一致） | 两处对拍、第三处不看 |
| d | 修复缺省 dry-run（零写盘）、`--apply` 才写、再跑一次 0 变化且逐字节不变 | dry-run 顺手写 / 第二次又写 |
| e | 反真空：把修复逻辑打桩成"不动" ⇒ a / b 仍红（a / b 不经过修复那条路） | a / b 其实是拿修复结果给自己判卷 |
| f | 三态：`statements` 表读不到 ⇒ `unknown`（不是"0 行、两格都一致"），CLI 退出码 2 | 把"没查成"折成"一致" |

所有写盘只跑在 `tmp_path` 的临时工作区；`projects/` 下的任何文件一个字节都不碰。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from agentflow import cli
from agentflow import depsection as DS
from agentflow import manuscriptfamily as MFAM
from agentflow import proofregistry as PR
from agentflow import statementrowcells as SRC
from agentflow.store import Store

#: 与 `test_repair_backfill_grades` 同一套造行方式（同一个门槛的判据不该有两套夹具）。
from test_fake_proof_review import _row, _write  # noqa: E402

#: 旧版（第 1 份证明）的正文：夹具里它就是"停在行内没更新"的那一段。
OLD_BODY = "1. 旧版：由定义直接得到 c(G) ≤ 1。\n2. 由 1 与 n ≥ 3 得结论。"
#: 新版（第 2 份证明）的正文：`proof_sha256` 与现行稿说的都是它。
NEW_BODY = ("1. 新版：先证引理 A（对每个紧子集取常数 L）。\n"
            "2. 再用引理 A 与逼近列得 c(G) ≤ 1。\n"
            "3. 结论成立。")
OLD_SHA = PR.proof_sha(OLD_BODY)
NEW_SHA = PR.proof_sha(NEW_BODY)
OLD_REL = "manuscripts/F/f-proof-000002.md"
NEW_REL = "manuscripts/F/f-proof-000009.md"
DIRTY_SID = "000039"
CLEAN_SID = "000001"


# ------------------------------------------------------------------ 夹具

def _manuscript_text(body: str) -> str:
    """一份最小的证明稿（有 `## 命题` 与 `## 证明` 两节；正文逐字就是 `body`）。"""
    return ("# 证明稿\n\n"
            "## 命题\n\n"
            "设 G 是 3-正则图；则 c(G) ≤ 1。\n\n"
            "## 证明\n\n"
            f"{body}\n\n"
            "## 依赖\n\n"
            "（无）\n")


def _byte_sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _ws(tmp_path: pathlib.Path, *, dirty: bool) -> tuple[Store, pathlib.Path]:
    """一个临时工作区：两行（一行干净、一行是 `stmt:000039` 那个现场）。

    `dirty=True` 造的是真机那一态：`proof_text` 停在旧版、`proof_sha256` 已是新版，
    且 `manuscript_id` 指着一个不在册的号；`dirty=False` 造的是修好之后的那一态。
    """
    st = Store(tmp_path / "ws")
    st.init()
    root = st.root
    old_path = root / OLD_REL
    new_path = root / NEW_REL
    old_path.parent.mkdir(parents=True, exist_ok=True)
    old_path.write_text(_manuscript_text(OLD_BODY), encoding="utf-8")
    new_path.write_text(_manuscript_text(NEW_BODY), encoding="utf-8")
    shas = {"1": _byte_sha(old_path), "2": _byte_sha(new_path)}
    books = {"1": OLD_REL, "2": NEW_REL}

    # 干净行：第 1 份证明（canonical 就住在 `proof_text`，`proofs` 里没有 #1 那一版）。
    clean = _row(CLEAN_SID, kind="lemma", evidence_kind="heuristic",
                 proof_text=OLD_BODY)
    clean.update(proof_no=1, proof_sha256=OLD_SHA, manuscript_id="000002",
                 manuscripts={"1": OLD_REL}, manuscript_sha256={"1": shas["1"]},
                 manuscript_family="f-proof")
    _write(st, clean)

    # 现场行：第 2 份证明（`proofs` 里那一版与现行稿都是新版）。
    field = _row(DIRTY_SID, kind="lemma", evidence_kind="heuristic",
                 proof_text=OLD_BODY if dirty else NEW_BODY)
    field.update(
        proof_no=2,
        proof_sha256=NEW_SHA,
        manuscript_id="000013" if dirty else "000009",
        manuscripts=dict(books),
        manuscript_sha256=dict(shas),
        manuscript_family="f-proof",
        proofs=[{"proof_no": 2, "text": NEW_BODY, "proof_sha256": NEW_SHA,
                 "created_at": "2026-11-29T17:49:07+08:00"}],
    )
    _write(st, field)
    return st, root


# ------------------------------------------------------------------ 全表扫描（独立于修复逻辑）

def _rows(root: pathlib.Path) -> list[dict]:
    raw = json.loads((root / "data" / "statements.json").read_text(encoding="utf-8"))
    return raw["rows"] if isinstance(raw, dict) else list(raw)


def _proof_text_offenders(root: pathlib.Path) -> list[str]:
    """a 的判据：`proof_sha256` 非空的行，行内 `proof_text` 的正文 sha 必须等于它。"""
    bad: list[str] = []
    for row in _rows(root):
        target = str(row.get("proof_sha256") or "").strip()
        text = str(row.get("proof_text") or "")
        if target and text.strip() and PR.proof_sha(text) != target:
            bad.append(str(row.get("stmt_id") or ""))
    return bad


def _manuscript_id_offenders(root: pathlib.Path) -> list[str]:
    """b 的判据：`manuscript_id` 必须等于 `proof_no` 指向那份稿的号（号从路径取）。"""
    bad: list[str] = []
    for row in _rows(root):
        proof_no = int(row.get("proof_no") or 1)
        rel = str((row.get("manuscripts") or {}).get(str(proof_no)) or "")
        if not rel:
            continue
        want = str(MFAM.parse(rel).get("manuscript_id") or "")
        if want and str(row.get("manuscript_id") or "") != want:
            bad.append(str(row.get("stmt_id") or ""))
    return bad


def _three_way_offenders(root: pathlib.Path) -> list[str]:
    """c 的判据：行上 / `proofs[proof_no]` / 现行稿 `## 证明` 三处正文 sha 必须相等。"""
    bad: list[str] = []
    for row in _rows(root):
        proof_no = int(row.get("proof_no") or 1)
        entries = [e for e in (row.get("proofs") or [])
                   if isinstance(e, dict) and int(e.get("proof_no") or 0) == proof_no]
        if not entries:
            continue
        rel = str((row.get("manuscripts") or {}).get(str(proof_no)) or "")
        if not rel:
            continue
        path = root / rel
        if not path.is_file():
            bad.append(f"{row.get('stmt_id')}（稿不在盘：{rel}）")
            continue
        shas = {
            str(row.get("proof_sha256") or ""),
            PR.proof_sha(str(entries[0].get("text") or "")),
            PR.proof_sha(path.read_text(encoding="utf-8")),
        }
        if len(shas) != 1:
            bad.append(str(row.get("stmt_id") or ""))
    return bad


def _snapshot(root: pathlib.Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted((root / "data").rglob("*")) if p.is_file()}


# ------------------------------------------------------------------ a 正文 sha

def test_a_the_rows_proof_text_matches_its_sha_across_the_table(
        tmp_path: pathlib.Path) -> None:
    """a：全表扫一遍；再把一个字节改掉 ⇒ 同一条判据必须点出那一行。"""
    _st, root = _ws(tmp_path, dirty=False)
    assert _proof_text_offenders(root) == [], "修好的夹具里 a 已经红了"

    # 反真空：改一个字节（不是改整段）——判据必须红，并点名那一行。
    rows = _rows(root)
    victim = next(r for r in rows if str(r.get("stmt_id")) == DIRTY_SID)
    victim["proof_text"] = victim["proof_text"] + " "     # 尾部补一个空格（1 字节）
    (root / "data" / "statements.json").write_text(
        json.dumps({"rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    assert _proof_text_offenders(root) == [DIRTY_SID], "改了一个字节，a 却没红"


# ------------------------------------------------------------------ b 稿号

def test_b_the_rows_manuscript_id_matches_the_current_manuscript(
        tmp_path: pathlib.Path) -> None:
    """b：全表扫一遍（号从路径取）；塞一个错号 ⇒ 红。"""
    _st, root = _ws(tmp_path, dirty=False)
    assert _manuscript_id_offenders(root) == [], "修好的夹具里 b 已经红了"

    rows = _rows(root)
    victim = next(r for r in rows if str(r.get("stmt_id")) == DIRTY_SID)
    victim["manuscript_id"] = "000013"          # 真机 A 的那个旧号
    (root / "data" / "statements.json").write_text(
        json.dumps({"rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    assert _manuscript_id_offenders(root) == [DIRTY_SID], "塞了错号，b 却没红"


# ------------------------------------------------------------------ c 三处一致

def test_c_the_three_proof_shas_agree(tmp_path: pathlib.Path) -> None:
    """c：`proof_sha256` / `proofs[proof_no]` 正文 / 现行稿 `## 证明` 三处同 sha。"""
    _st, root = _ws(tmp_path, dirty=False)
    assert _three_way_offenders(root) == [], "修好的夹具里 c 已经红了"

    # 反真空：把现行稿的证明正文改一个字节（行与 `proofs` 不动）⇒ 第三处对不上。
    new_path = root / NEW_REL
    text = new_path.read_text(encoding="utf-8")
    new_path.write_text(text.replace(NEW_BODY, NEW_BODY + "\n补一句。"),
                        encoding="utf-8")
    assert _three_way_offenders(root) == [DIRTY_SID], "第三处改了一个字节，c 却没红"


# ------------------------------------------------------------------ d dry-run / apply / 幂等

def test_d_repair_is_dry_by_default_then_idempotent(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """d：dirty 现场 ⇒ dry-run 报 2 格且零写盘；`--apply` 写对且再跑一次 0 变化。"""
    st, root = _ws(tmp_path, dirty=True)
    before = _snapshot(root)

    out = SRC.repair_cells(root, st, cells=SRC.REPAIR_CELLS)
    assert out["checked"] is True and out["state"] == "checked", out
    assert sorted((c["cell"], c["before"], c["after"]) for c in out["changes"]) == [
        ("manuscript_id", "000013", "000009"),
    ] + [("proof_text", OLD_BODY, NEW_BODY)], out
    assert out["unresolved"] == [] and out["written"] == [], out
    assert _snapshot(root) == before, "dry-run 动了盘"

    # CLI dry-run：同一份读数，退出码 0，盘上零变化。
    code = cli.main(["--root", str(root), "repair",
                     "--fix-proof-text", "--fix-manuscript-id"])
    text = capsys.readouterr().out
    assert code == 0, text
    assert "会动 2 格" in text, text
    assert f"{OLD_SHA[:12]}… → {NEW_SHA[:12]}…" in text, text
    assert "manuscript_id  000013 → 000009" in text, text
    assert _snapshot(root) == before, "CLI dry-run 动了盘"

    # 真写：CLI `--apply`。
    code = cli.main(["--root", str(root), "repair", "--fix-proof-text",
                     "--fix-manuscript-id", "--apply"])
    text = capsys.readouterr().out
    assert code == 0, text
    assert "已写 2 格" in text, text
    assert _proof_text_offenders(root) == [], "apply 之后 a 还红"
    assert _manuscript_id_offenders(root) == [], "apply 之后 b 还红"
    field = next(r for r in _rows(root) if str(r.get("stmt_id")) == DIRTY_SID)
    assert field["proof_text"] == NEW_BODY
    assert field["manuscript_id"] == "000009"
    assert PR.proof_sha(field["proof_text"]) == field["proof_sha256"] == NEW_SHA
    after_first = (root / "data" / "statements.json").read_bytes()

    # 幂等：第二次 apply 0 变化、逐字节不变。
    second = SRC.repair_cells(root, st, cells=SRC.REPAIR_CELLS, apply=True)
    assert second["changes"] == [] and second["written"] == [], second
    assert second["unmoved"] == [] and second["failed"] == [], second
    assert (root / "data" / "statements.json").read_bytes() == after_first, "第二次又写了"

    # 干净行没有被顺手改：它的两个格仍是原值。
    clean = next(r for r in _rows(root) if str(r.get("stmt_id")) == CLEAN_SID)
    assert clean["proof_text"] == OLD_BODY and clean["manuscript_id"] == "000002"


# ------------------------------------------------------------------ e 反真空

def test_e_stubbing_the_repair_leaves_a_and_b_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：把修复逻辑打桩成"不动" ⇒ a / b 仍红 —— 它们不拿修复结果给自己判卷。"""
    _st, root = _ws(tmp_path, dirty=True)
    assert _proof_text_offenders(root) == [DIRTY_SID]
    assert _manuscript_id_offenders(root) == [DIRTY_SID]

    def _frozen(*_a, **_k):
        return {"changes": [], "unresolved": [], "readings": {}}

    monkeypatch.setattr(SRC, "plan_cell_fixes", _frozen)
    out = SRC.repair_cells(root, Store(root), cells=SRC.REPAIR_CELLS, apply=True)
    assert out["changes"] == [] and out["written"] == [], out

    # 反真空的两端：修复没动 ⇒ 盘上仍是脏的；而 a / b 自己点得出来。
    assert _proof_text_offenders(root) == [DIRTY_SID], "修复被打桩后 a 反而绿了"
    assert _manuscript_id_offenders(root) == [DIRTY_SID], "修复被打桩后 b 反而绿了"


# ------------------------------------------------------------------ f 三态

def test_f_an_unreadable_table_is_unknown_not_consistent(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """f：表不在盘上 / 表是坏 JSON ⇒ `unknown`（不是"0 行、两格都一致"），CLI 退 2。"""
    missing = tmp_path / "no-table"
    missing.mkdir()
    out = SRC.repair_cells(missing, Store(missing), cells=SRC.REPAIR_CELLS)
    assert out["checked"] is False and out["state"] == "unknown", out
    assert out["why"] and "不在盘上" in out["why"], out
    assert out["changes"] == [] and out["written"] == [], out

    broken = tmp_path / "broken"
    (broken / "data").mkdir(parents=True)
    (broken / "data" / "statements.json").write_text("{not json", encoding="utf-8")
    out = SRC.repair_cells(broken, Store(broken), cells=SRC.REPAIR_CELLS)
    assert out["checked"] is False and out["state"] == "unknown", out
    assert out["why"] and "读不出来" in out["why"], out

    code = cli.main(["--root", str(missing), "repair", "--fix-proof-text"])
    captured = capsys.readouterr()
    assert code == 2, captured
    assert "没查成" in captured.err, captured
    assert "一致" not in captured.out, "没查成被印成了「一致」"
