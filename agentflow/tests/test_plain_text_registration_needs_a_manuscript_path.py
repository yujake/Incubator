# -*- coding: utf-8 -*-
"""判据：不准纯文本登记，必须要稿（2026-12-09 业主裁定）。

## 为什么这一组存在

`a3b8163f` 之后准入闸按（稿路径, 正文 sha）认签。于是"只交正文"的登记
（`proof_manuscript=<正文>`，没有稿路径）认不到覆盖这一版正文的签 —— 改前它会一路
走到认签失败，报 `proof_without_v_sign` / `proof_sha_mismatch`：读拒信的人分不清
"这一份没有签"与"这一笔根本没给稿"，于是去重签、去改正文，两条都是错的方向。

业主口径（2026-12-09）：不准纯文本登记，必须要稿 —— 不提供"纯文本也能登记"
的放宽路。所以这一组钉的是"在登记入口处受控拒、一个字节不写、拒信给可照抄的正路"，
而不是等下游认签失败。

## 判据（每条都带反真空）

| # | 造什么 | 期望 |
|---|---|---|
| a | `proof_manuscript=<正文>`（纯文本，没有稿路径） | 受控拒 `proof_manuscript_path_required`；拒信点名"必须给定一份稿（稿路径）……正文必须与那份稿一致"与 `fs.write` / `own.land_manuscript` 两条正路；statements / dependencies 0 行，盘上一个字节不写 |
| a2 | `proof_manuscript=<三节齐全的手稿内容>`（`## 证明` 在，但没有稿路径） | 同一档受控拒 `proof_manuscript_path_required`；0 行 0 字节 —— 彻底版：带三节形状也不等于有稿 |
| b | `proof_manuscript=<稿路径>`，正文与稿的 `## 证明` 逐字一致 | 照常登记（正控；反证 a 拒的是"没有稿路径"，不是"证明正文"本身） |
| b2 | 与 a2 逐字相同的内容，写进一份稿、改交路径 | 照常登记（正控；反证 a2 拒的是"没有稿路径"，不是"手稿内容"本身） |
| c | `proof_manuscript=<别条命题的稿路径>`（行上 `manuscript_id` 不是它） | 受控拒 `manuscript_owner_mismatch`；正文不换、依赖 0 行 |
| d | 把"必须给稿"那条打桩成恒 `None` | a 的受控码消失、退回下游的认签失败码 ⇒ a 的绿来自这条判据（不是别处恰好也不通） |
| d2 | 把 foreign 那条打桩成恒 `None` | c 的受控码消失 ⇒ c 的绿来自这条判据 |
| d3 | 把"必须给稿"那条打桩成恒 `None` | a2 的受控码消失 ⇒ a2 的绿来自这条判据（不是别处恰好也不通） |

零模型钱：a / a2 / c / d / d2 / d3 都在任何模型调用之前拒（或走确定性读账）；b / b2
的签是夹具直接写进台账的（`verifications.record_verification`），不经过模型。
"""
from __future__ import annotations

import pathlib
from typing import Any

import pytest

from agentflow import depsection as DS
from agentflow import evidencebits as EB
from agentflow import verifications as VR
from agentflow.agent_b import AgentB
from agentflow.secretary import Secretary
from agentflow.store import Store

STATEMENT = "设 f 连续，则 f 在紧集上一致连续。"
PROOF = "证明。由定义直接得到。∎"
NEW_PROOF = "证明（订正）。由定义与紧性直接得到。∎"
OTHER_STATEMENT = "另一条命题：设 g 可微，则 g 连续。"
TRUNCATED = "旧正文（截断的摘录）。"
OWN_REL = "manuscripts/F/f-proof-000007.md"
FOREIGN_REL = "manuscripts/F/f-proof-000009.md"
TS = "2026-12-09T00:00:00+00:00"


# ------------------------------------------------------------------ 小工具

def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _b(st: Store) -> AgentB:
    return AgentB(st, extractor=None, extract_text=None, config={})


def _own(**kw: Any) -> dict[str, Any]:
    """`B.register_statement` 的一笔自产猜想（形状照既有判据的夹具）。"""
    base: dict[str, Any] = {
        "statement_full": STATEMENT, "origin": "own_result",
        "derived_from": ["999999"], "kind": "conjecture",
        "proof_text": PROOF, "quote_verified": None,
        # 自产命题的出处：`doc_id` 或 `line_range` 至少给一个（既有硬要求）。
        "line_range": {"start": 1, "end": 3},
        "quote_reason": "自产命题：没有第二份文本可比对",
        "evidence_kind": "heuristic",
    }
    base.update(kw)
    return base


def _write_manuscript(st: Store, rel: str, proposition: str,
                      proof: str) -> str:
    """落一份三节齐全的稿（写文件用 `newline="\\n"`，口径与产品一致）。"""
    path = pathlib.Path(str(st.root)) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    text = ("# F 的证明手稿\n\n## 命题\n\n" + proposition
            + "\n\n## 证明\n\n" + proof + "\n\n"
            + DS.render_dependency_section([]))
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return rel


def _tree(root: pathlib.Path) -> list[tuple[str, str]]:
    """盘上文件清单（相对路径 + 字节 sha）；锁文件 / 缓存不算"写了一个字节"。"""
    out: list[tuple[str, str]] = []
    base = pathlib.Path(str(root))
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(base).as_posix()
        if rel.startswith("data/.locks/") or "__pycache__" in rel:
            continue
        out.append((rel, str(path.stat().st_size)))
    return out


def _empty_conjecture(st: Store) -> str:
    """先登一条空壳猜想（b 的正控需要一个在册行来挂签）。"""
    got = Secretary("B", root=st.root, store=st).record_statement(
        {"origin": "own_result", "derived_from": ["999999"], "kind": "conjecture",
         "label": "X", "statement_full": STATEMENT, "proof_text": "",
         "line_range": {"start": 1, "end": 3}, "quote_verified": None,
         "quote_reason": "我方自证"}, role="B")
    assert got.get("created") is True, got
    return str(got["stmt_id"])


def _sign_on(st: Store, sid: str, text: str, rel: str) -> None:
    """签证：`SIGN_STREAK_NEED` 次「成立」，签的载体就是 `rel` 那一份稿。"""
    for _ in range(int(VR.SIGN_STREAK_NEED)):
        VR.record_verification(
            str(st.root), statement_id=sid, proof_text=text,
            verdict={"verdict": "成立"},
            secretary_judge={"axis": "clean", "checked": True},
            proof_no=1, store=st, manuscript=rel)


def _row(st: Store, sid: str) -> dict[str, Any]:
    return next(dict(r) for r in st.rows("statements")
                if str(r.get("stmt_id") or "") == sid)


def _seed_registered(st: Store, *, sid: str = "000008") -> str:
    """在册一行（自己的稿是 `OWN_REL`；`manuscript_id=000007`）。

    照 `test_b_supersedes_a_registered_statement._own` 的现场：`foreign` 的判据要
    行上记着"这一条自己的稿"才成立，所以这一行必须真有 `manuscript_id` 与逐路径记录。
    """
    row = {
        "stmt_id": sid, "origin": "own_result", "derived_from": ["999999"],
        "kind": "conjecture", "label": "紧集上一致连续",
        "statement_full": STATEMENT, "statement_text": STATEMENT,
        "proof_text": TRUNCATED, "evidence_kind": "heuristic", "status": "active",
        "quote_verified": None,
        "quote_reason": "自产结果，没有外部出处可逐字回验",
        "line_range": {"start": None, "end": None, "label": "派活 t-000001 交付的手稿"},
        "manuscript_id": "000007", "manuscript_family": "f-proof",
        "manuscripts": {"1": OWN_REL},
        "created_at": TS, "created_by": "secretary-B",
        "bits": EB.bits_of(proof=True, proof_process=TRUNCATED, kind="conjecture"),
    }
    with st.tx("statements") as tx:
        tx.upsert("statements", row, note="seed:plain-text-gate")
    return sid


def _normalise(value: Any) -> str:
    return str(value or "").replace("\\", "/")


# ============================================================ a 纯文本 ⇒ 受控拒

def test_a_a_plain_text_registration_is_refused_and_writes_nothing(
        tmp_path: pathlib.Path) -> None:
    """a：`proof_manuscript` 收的是正文 ⇒ 受控拒、码明确、一个字节不写。"""
    st = _ws(tmp_path)
    before = _tree(st.root)
    out = _b(st).register_statement(**_own(proof_manuscript=PROOF))

    assert out.get("ok") is False, out
    assert str(out.get("kind") or "") == "proof_manuscript_path_required", out
    err = str(out.get("error") or "")
    assert "这一笔必须给定一份稿（稿路径）" in err, err
    assert "正文必须与那份稿一致" in err, err
    # 可照抄的两条正路都要在拒信里（不是只说"去补个稿"）
    assert "fs.write" in err, err
    assert "own.land_manuscript" in err, err
    assert str(out.get("refusal_reason") or "") == "invalid_params", out

    assert st.rows("statements") == [], st.rows("statements")
    assert st.rows("dependencies") == [], st.rows("dependencies")
    assert _tree(st.root) == before, "被拒的纯文本登记在盘上写了字节"


# ============================================== a2 三节齐全但没有路径 ⇒ 同一档受控拒

def test_a2_manuscript_content_without_a_path_is_refused_and_writes_nothing(
        tmp_path: pathlib.Path) -> None:
    """a2（彻底版）：`## 证明` 在、三节齐全，但没有稿路径 ⇒ 同一档受控拒。

    改前这一形态是登记入口放行的（既有参数面把"一份手稿内容"当 `proof_manuscript`）；
    业主 2026-12-09 口径的彻底版：没有稿路径就一律拒，带三节形状也不例外。
    """
    st = _ws(tmp_path)
    rel = _write_manuscript(st, "manuscripts/F/f-proof-000000.md",
                            STATEMENT, PROOF)
    content = (pathlib.Path(str(st.root)) / rel).read_text(encoding="utf-8")
    assert "## 证明" in content and "## 命题" in content, content[:200]
    before = _tree(st.root)

    out = _b(st).register_statement(**_own(proof_manuscript=content))

    assert out.get("ok") is False, out
    assert str(out.get("kind") or "") == "proof_manuscript_path_required", out
    err = str(out.get("error") or "")
    assert "这一笔必须给定一份稿（稿路径）" in err, err
    assert "正文必须与那份稿一致" in err, err
    assert "fs.write" in err and "own.land_manuscript" in err, err
    assert str(out.get("refusal_reason") or "") == "invalid_params", out
    # 正控的"一个字节都不写"：三节内容也一样
    assert st.rows("statements") == [], st.rows("statements")
    assert st.rows("dependencies") == [], st.rows("dependencies")
    assert _tree(st.root) == before, "被拒的三节手稿内容在盘上写了字节"


# ============================================================ b 正控：给定稿 ⇒ 过

def test_b_a_manuscript_path_with_the_same_body_is_accepted(
        tmp_path: pathlib.Path) -> None:
    """b：同一段正文，改由一份稿承载（传稿路径）⇒ 照常登记。"""
    st = _ws(tmp_path)
    sid = _empty_conjecture(st)
    rel = _write_manuscript(st, "manuscripts/F/f-proof-000000.md",
                            STATEMENT, PROOF)
    _sign_on(st, sid, PROOF, rel)

    out = _b(st).register_statement(**_own(proof_manuscript=rel))
    assert out.get("ok") is True, out
    row = _row(st, sid)
    assert _normalise(row.get("proof_text")) == PROOF, row


# ============================ b2 正控：a2 的同一份内容改交路径 ⇒ 过

def test_b2_the_same_manuscript_content_as_a_path_is_accepted(
        tmp_path: pathlib.Path) -> None:
    """b2：与 a2 逐字相同的手稿内容，写进一份稿、改交路径 ⇒ 照常登记。

    反证 a2 拒的是"没有稿路径"，不是"这段手稿内容"本身。
    """
    st = _ws(tmp_path)
    sid = _empty_conjecture(st)
    rel = _write_manuscript(st, "manuscripts/F/f-proof-000000.md",
                            STATEMENT, PROOF)
    _sign_on(st, sid, PROOF, rel)

    out = _b(st).register_statement(**_own(proof_manuscript=rel))
    assert out.get("ok") is True, out
    assert _normalise(_row(st, sid).get("proof_text")) == PROOF, _row(st, sid)


# ============================================================ c foreign ⇒ 受控拒

def test_c_a_foreign_manuscript_is_refused(tmp_path: pathlib.Path) -> None:
    """c：别条命题的稿（行上 `manuscript_id` 不是它）⇒ 受控拒、正文不换、依赖 0 行。"""
    st = _ws(tmp_path)
    sid = _seed_registered(st)
    _write_manuscript(st, OWN_REL, STATEMENT, TRUNCATED)
    _write_manuscript(st, FOREIGN_REL, OTHER_STATEMENT,
                      "另一份证明：由可微定义直接得到。")

    out = _b(st).register_statement(
        **_own(proof_text=NEW_PROOF, proof_manuscript=FOREIGN_REL))
    assert out.get("ok") is False, out
    assert str(out.get("kind") or "") == "manuscript_owner_mismatch", out
    assert str(out.get("stmt_id") or "") == sid, out
    assert str(out.get("manuscript_owner") or "") == "000009", out
    assert str(_row(st, sid).get("proof_text") or "") == TRUNCATED, (
        "拒了却把这一条的正文换了")
    assert st.rows("dependencies") == [], st.rows("dependencies")


# ============================================================ d 反真空：摘掉"必须给稿"

def test_d_without_the_must_give_a_manuscript_check_a_falls_back_to_a_sign_error(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（反真空）：把"必须给稿"那条打桩成恒 `None` ⇒ a 的受控码消失。

    这是 a 的反真空：a 的绿必须来自 `_plain_text_manuscript_refusal` 这条判据，
    而不是"别处恰好也走不通"。摘掉它之后同一笔回到下游的认签失败码
    （`proof_without_v_sign` / `proof_text_needs_a_manuscript_sign`）—— 那正是
    改前那种诊断不清的形态。
    """
    import agentflow.agent_b.register_statement as RS

    monkeypatch.setattr(RS, "_plain_text_manuscript_refusal",
                        lambda **_kw: None)
    st = _ws(tmp_path)
    out = _b(st).register_statement(**_own(proof_manuscript=PROOF))
    assert out.get("ok") is False, out
    assert str(out.get("kind") or "") != "proof_manuscript_path_required", (
        "判据被打桩了，受控码却还是它 ⇒ a 的绿不是这条判据给的", out)
    assert str(out.get("kind") or "") in (
        "proof_without_v_sign", "proof_text_needs_a_manuscript_sign"), out


# ============================================================ d3 反真空：摘掉"必须给稿"（三节形态）

def test_d3_without_the_must_give_a_manuscript_check_a2_falls_back_to_a_sign_error(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d3（反真空）：把"必须给稿"那条打桩成恒 `None` ⇒ a2 的受控码消失。

    这是 a2 的反真空：摘掉判据之后，同一份三节内容回到改前那条路（下游认签失败），
    证明 a2 的绿来自 `_plain_text_manuscript_refusal`，不是别处恰好也不通。
    """
    import agentflow.agent_b.register_statement as RS

    monkeypatch.setattr(RS, "_plain_text_manuscript_refusal",
                        lambda **_kw: None)
    st = _ws(tmp_path)
    rel = _write_manuscript(st, "manuscripts/F/f-proof-000000.md",
                            STATEMENT, PROOF)
    content = (pathlib.Path(str(st.root)) / rel).read_text(encoding="utf-8")

    out = _b(st).register_statement(**_own(proof_manuscript=content))
    assert out.get("ok") is False, out
    assert str(out.get("kind") or "") != "proof_manuscript_path_required", (
        "判据被打桩了，受控码却还是它 ⇒ a2 的绿不是这条判据给的", out)
    assert str(out.get("kind") or "") in (
        "proof_without_v_sign", "proof_text_needs_a_manuscript_sign"), out


# ============================================================ d2 反真空：摘掉 foreign

def test_d2_without_the_foreign_check_c_falls_through_to_another_refusal(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d2（反真空）：把 foreign 那条打桩成恒 `None` ⇒ c 的 `manuscript_owner_mismatch` 消失。"""
    import agentflow.agent_b.register_statement as RS

    monkeypatch.setattr(RS, "_foreign_manuscript_refusal", lambda **_kw: None)
    st = _ws(tmp_path)
    _seed_registered(st)
    _write_manuscript(st, OWN_REL, STATEMENT, TRUNCATED)
    _write_manuscript(st, FOREIGN_REL, OTHER_STATEMENT,
                      "另一份证明：由可微定义直接得到。")

    out = _b(st).register_statement(
        **_own(proof_text=NEW_PROOF, proof_manuscript=FOREIGN_REL))
    assert str(out.get("kind") or "") != "manuscript_owner_mismatch", (
        "判据被打桩了，foreign 的受控码却还在 ⇒ c 的绿不是这条判据给的", out)
    assert out.get("ok") is False, out
