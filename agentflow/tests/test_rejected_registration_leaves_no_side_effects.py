# -*- coding: utf-8 -*-
"""判据：受控拒收不许留下落稿副作用（D1 治本，2026-12-13）。

## 现场（`agentflow/temp/sign-then-fault/REPORT.md` §6 D1）

06:08:37 那次 `own.ingest_manuscript(mode=register)` 被秘书闸受控拒
（`proof_text_needs_a_manuscript_sign`），但同一段正文已经写进
`manuscripts/B/b-proof-000043.md`、并留下写权占用：

- 稿的 mtime / `ARTIFACTS.jsonl` 新行 / `runs/manuscript-claims.json` 新键
  三处都是 06:08:37，task_id=t-000230；
- 06:08:38 拒信才回来。

改前顺序是 `register_statement.py:5844 过闸 → :5925 落稿 → :6122 秘书受控拒`。

## 这一组钉住四件事

| # | 造什么 | 期望 |
|---|---|---|
| a | 一次"落稿之后才被秘书拒"的登记 | 稿字节与 mtime 未变、claims 无新增、ARTIFACTS 无新行、statements 无新行 |
| b | 反真空：同时摘掉预检与回滚 | a 的四个面至少三个变红（证明 a 的绿来自这一修） |
| c | 回滚本身失败（释放占用抛） | 留一行 audit（ok=false + problems），任务仍判受控拒、不静默吞 |
| d | 正控：正常回滚 | `manuscript_rollback.ok=true`，四个面全恢复 |

判据不复制：预检调的就是秘书那一个 `proof_text_manuscript_sign_gate`；回滚只恢复
快照（字节 / mtime / claim / ARTIFACTS 行数）。
"""
from __future__ import annotations

import json
import os
import pathlib

from agentflow import manuscriptids as MID
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import secretary as SEC
from agentflow.agent_b import AgentB
import agentflow.agent_b.register_statement as RS
from agentflow.store import Store

TEXT = "设 f 连续，则 f 在紧集上一致连续。"
OLD = "证明。由定义直接得到。∎"
NEW = "证明。由紧性直接得到。∎"
REL = "manuscripts/B/b-proof-000001.md"
MTIME_NS = 1_700_000_000_000_000_000


def _setup(tmp_path: pathlib.Path):
    st = Store(tmp_path / "ws")
    st.init()
    sec = SEC.Secretary("B", root=st.root, store=st)
    b = AgentB(st, extractor=None, extract_text=None, config={}, secretary=sec)
    got = sec.record_statement(
        {"origin": "own_result", "kind": "conjecture", "label": "X",
         "statement_full": TEXT, "proof_text": "",
         "line_range": {"start": 1, "end": 3}, "quote_verified": None,
         "quote_reason": "我方自证"}, role="B")
    sid = str(got["stmt_id"])
    path = pathlib.Path(st.root) / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# B 的证明手稿\n\n## 命题\n\n" + TEXT
                    + "\n\n## 证明\n\n" + OLD + "\n", encoding="utf-8")
    os.utime(path, ns=(MTIME_NS, MTIME_NS))
    with st.tx("statements", actor="test", note="fixture") as tx:
        row = tx.find("statements", stmt_id=sid)
        row["proof_text"] = OLD
        row["proof_sha256"] = PR.proof_sha(OLD)
        row["proof_no"] = 1
        row["manuscript_id"] = "000001"
        row["manuscript_family"] = "b-proof"
        row["manuscripts"] = {"1": REL}
        tx.upsert("statements", row, note="fixture")
    return st, b, sid, path


def _readings(st: Store, path: pathlib.Path, before: bytes, mt: int) -> dict:
    claims_path = pathlib.Path(st.root) / MID.CLAIMS_REL
    claims = (json.loads(claims_path.read_text(encoding="utf-8")).get("claims") or {}
              if claims_path.is_file() else {})
    artifacts = pathlib.Path(st.root) / "ARTIFACTS.jsonl"
    lines = (artifacts.read_text(encoding="utf-8").splitlines()
             if artifacts.is_file() else [])
    return {"file_same": path.read_bytes() == before,
            "mtime_same": path.stat().st_mtime_ns == mt,
            "claims": sorted(claims),
            "artifacts": len([x for x in lines if x.strip()]),
            "statements": len(st.rows("statements"))}


def _register(b: AgentB) -> dict:
    return b.register_statement(
        statement_full=TEXT, kind="conjecture", label="X", origin="own_result",
        proof_text=NEW, line_range={"start": 1, "end": 3},
        quote_verified=None, quote_reason="我方自证")


def test_a_a_rejected_registration_leaves_no_landing_side_effects(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """a（正控）：被拒之后稿 / mtime / claims / ARTIFACTS / statements 全都没变。"""
    st, b, sid, path = _setup(tmp_path)
    before = path.read_bytes()
    baseline = _readings(st, path, before, MTIME_NS)
    # 把 B 自己的无签闸关掉：这一条量的是"秘书闸在落稿之后才拒"那一档。
    monkeypatch.setattr(RS, "unsigned_proof_intake_is_strict", lambda: False)

    out = _register(b)

    assert out.get("ok") is False, out
    now = _readings(st, path, before, MTIME_NS)
    assert now["file_same"] is True, "被拒之后稿的字节变了（落稿发生在拒收之前）"
    assert now["mtime_same"] is True, "被拒之后稿的 mtime 变了（等于稿被动过）"
    assert now["claims"] == baseline["claims"], (baseline["claims"], now["claims"])
    assert now["artifacts"] == baseline["artifacts"], (baseline["artifacts"], now["artifacts"])
    assert now["statements"] == baseline["statements"], (baseline["statements"], now["statements"])


def test_b_without_the_fix_the_side_effects_come_back(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """b（反真空）：同时摘掉预检与回滚 ⇒ a 的四个面至少三个变红。"""
    st, b, sid, path = _setup(tmp_path)
    before = path.read_bytes()
    baseline = _readings(st, path, before, MTIME_NS)
    monkeypatch.setattr(RS, "unsigned_proof_intake_is_strict", lambda: False)
    monkeypatch.setattr(RS._RegisterStatement, "_preflight_proof_text_gate",
                        staticmethod(lambda **kw: None))
    monkeypatch.setattr(RS._LandingRollback, "rollback",
                        lambda self, *, reason="": {"ok": False, "checked": False,
                                                    "problems": ["夹具：回滚被打桩掉"]})

    out = _register(b)

    assert out.get("ok") is False, out
    now = _readings(st, path, before, MTIME_NS)
    red = [name for name, ok in (("file_same", now["file_same"]),
                                 ("mtime_same", now["mtime_same"]),
                                 ("claims", now["claims"] == baseline["claims"]),
                                 ("artifacts", now["artifacts"] == baseline["artifacts"]),
                                 ("statements", now["statements"] == baseline["statements"]))
           if not ok]
    assert len(red) >= 3, (
        "摘掉预检与回滚之后，被拒的登记应当在四个面里留下至少三处副作用；"
        f"实际只有 {red} —— a 的绿证明不了这一修在承重", now)


def test_c_a_rollback_failure_is_audited_and_still_refused(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """c：回滚本身失败 ⇒ 留一行 audit（ok=false + problems），任务仍判受控拒。"""
    st, b, sid, path = _setup(tmp_path)
    before = path.read_bytes()
    monkeypatch.setattr(RS, "unsigned_proof_intake_is_strict", lambda: False)
    monkeypatch.setattr(RS._RegisterStatement, "_preflight_proof_text_gate",
                        staticmethod(lambda **kw: None))

    def _boom(*a, **k):
        raise RuntimeError("夹具：释放占用抛了")

    monkeypatch.setattr(MID, "release_claims_for", _boom)

    out = _register(b)

    assert out.get("ok") is False, out
    rb = dict(out.get("manuscript_rollback") or {})
    assert rb.get("ok") is False, rb
    assert any("释放" in str(p) or "占用" in str(p) for p in (rb.get("problems") or [])), rb
    audit = pathlib.Path(st.root) / "runs" / "landing-rollbacks.jsonl"
    assert audit.is_file(), "回滚失败也必须留一行 audit"
    row = json.loads(audit.read_text(encoding="utf-8").splitlines()[0])
    assert row.get("ok") is False and row.get("problems"), row


def test_d_a_normal_rollback_restores_all_four_faces(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """d：正常回滚的读数（ok=true、file/mtime/claim/artifacts 都恢复）。"""
    st, b, sid, path = _setup(tmp_path)
    before = path.read_bytes()
    baseline = _readings(st, path, before, MTIME_NS)
    monkeypatch.setattr(RS, "unsigned_proof_intake_is_strict", lambda: False)
    monkeypatch.setattr(RS._RegisterStatement, "_preflight_proof_text_gate",
                        staticmethod(lambda **kw: None))

    out = _register(b)

    rb = dict(out.get("manuscript_rollback") or {})
    assert rb.get("ok") is True, rb
    assert rb.get("file_restored") is True and rb.get("mtime_restored") is True, rb
    now = _readings(st, path, before, MTIME_NS)
    assert now["claims"] == baseline["claims"], (baseline["claims"], now["claims"])
    assert now["artifacts"] == baseline["artifacts"], (baseline["artifacts"], now["artifacts"])
