# -*- coding: utf-8 -*-
"""判据：凡「签 ↔ 册里那一行」的配对，一律按（稿路径 + 正文 sha），不许退化到稿号/命题号。

## 病根（2026-12-13，真机 `projects/my-research-4`，只读取证）

| # | 落点 | 盘上症状 |
|---|---|---|
| R2a | `manuscriptretire.statement_of_manuscript` 在已经给了 `rel` 时仍按裸 `manuscript_id` 命中；`obligations.sweep_registrations` 同时传 `rel` 与 `manuscript_id=sid` | 稿 `f-proof-000003` 的裸号 `000003` 撞上另一族稿 `B/b-proof-000003.md` 的 `manuscript_id` ⇒ 义务通知到 `stmt:000064`，而按正文对上的活行是 `000067`（同类 136/138/139） |
| R2b | `obligations._register_body` 在认不出归属时把 `label` 里的稿号当命题号念（`detail.get("statement_id") or label.split("#")[0]`） | 义务正文写「命题 000009#p1」而 000009 是稿号（盘上同号是一条 concept 行）⇒ B 照着这个号收，当然收不进（140/141/142/144/310） |
| R2c | `closing._v_obligation_registration_item` 已经把 `rel` 算出来了，主调用却没把它传给 `registration_gap` | 同一个正文 sha 落在 F 与 B 两份稿上（`01f0cafa…`）⇒ 认稿判二义、回落同号的 concept 行 000010，`why` 写成「000010#p1 还没入库」 |

## 判据（每条两向）

| # | 造什么 | 期望 |
|---|---|---|
| a | 稿 `f-proof-000003`（正文 sha 已登记在 000067 上）+ `stmt:000064.manuscript_id="000003"` | 反查给 `rel` ⇒ `000067`；不给 `rel`（= 改前那个退化形态）⇒ `000064` |
| a2 | 同上走收口判据 `registration_gap`（按正文 sha 认稿） | `gap=False`、`matched_by="manuscript_id"`、`resolved=000067` |
| b | 未在册的稿开收录义务（认不出归属） | 正文写「稿号 000009（未找到归属命题…）」、不出现「命题 000009#p1」 |
| b2 | 反真空：把 `statement_id` 直接给成稿号（= 改前 `rid or sid` 的净效果） | 正文就写成「命题 000009#p1」—— b 量到的正是那一格 |
| c | 同一个正文 sha 同时在 F/B 两份稿上，活行 000169 登记的是 F 那份 | 收工读数按稿路径认到 000169，不回落同号的 concept 000010 |
| c2 | 反真空：同一条 `registration_gap` 不传 `manuscript`（= 改前 closing 的调用） | 回落到 000010，理由写成「000010#p1 还没入库」 |

零模型调用；`tmp_path` 工作区，不读写 `projects/`。
"""
from __future__ import annotations

import pathlib

from agentflow import closing as CL
from agentflow import conductor as CND
from agentflow import evidencebits as EB
from agentflow import manuscriptretire as MR
from agentflow import obligations as OBL
from agentflow import store as ST
from agentflow.tools.conductor_tools import conductor_for

TS = "2026-12-13T07:00:00+08:00"
SHA12 = "a1" * 32
REL_F3 = "manuscripts/F/f-proof-000003.md"
REL_B3 = "manuscripts/B/b-proof-000003.md"
PROOF = "1. 取 δ=ε；逐点验证，故一致连续。"
FULL = "设 f 在 [0,1] 上连续，则 f 一致连续。"


def _ws(tmp_path: pathlib.Path) -> ST.Store:
    st = ST.Store(tmp_path / "ws")
    st.init()
    conductor_for(st)
    return st


def _bits(sha: str, *, sid: str = "000067") -> dict:
    return EB.bits_of(proof=True, proof_process=PROOF, kind="theorem", reviewed=True,
                      reviewed_by={"verifier": "V", "verification_id": "v-000001",
                                   "verdict": "成立",
                                   "evidence": f"verifications/{sid}.jsonl#v-000001",
                                   "proof_no": 1, "proof_sha256": sha})


def _statement(sid: str, *, kind: str = "theorem", status: str = "active",
               manuscript_id: str = "", manuscripts: dict | None = None,
               sha: str = "", proof_text: str = "", reviewed: bool = False,
               quote_reason: str = "夹具") -> dict:
    return {"stmt_id": sid, "kind": kind, "label": f"x:{sid}", "status": status,
            "statement_full": FULL, "statement_text": FULL, "origin": "own_result",
            "quote_verified": False, "quote_reason": quote_reason,
            "manuscripts": manuscripts or {}, "manuscript_id": manuscript_id,
            "manuscript_sha256": ({"1": sha} if sha else {}),
            "proof_text": proof_text,
            "bits": (_bits(sha, sid=sid) if reviewed and sha
                     else EB.bits_of(proof=True, proof_process=PROOF, kind=kind))}


def _put_rows(st: ST.Store, rows: list[dict]) -> None:
    with st.tx("statements", actor="test") as tx:
        for row in rows:
            tx.upsert("statements", row)


def _manuscript(st: ST.Store, rel: str, proof: str = PROOF) -> None:
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 证明手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n" + proof + "\n",
                    encoding="utf-8")


def _pending(st: ST.Store, sha: str = SHA12, *, object_path: str = REL_F3) -> None:
    base = pathlib.Path(st.root) / "verifications" / "pending"
    base.mkdir(parents=True, exist_ok=True)
    line = {"verification_id": "u-000001", "statement_id": "", "proof_sha256": sha,
            "verdict": "成立", "object_path": object_path,
            "secretary_judge": {"checked": True, "axis": "clean", "decision": "没问题"},
            "at": TS}
    import json

    (base / f"{sha}.jsonl").write_text(json.dumps(line, ensure_ascii=False) + "\n",
                                       encoding="utf-8")


# ============================================================ a 反查（R2a）
def _collided(tmp_path: pathlib.Path) -> ST.Store:
    """真机形态：000064 的 `manuscript_id` 是稿号 000003（另一族稿），
    而按正文对上的活行是 000067（它登记的是 F/f-proof-000003.md + 同一正文 sha）。"""
    st = _ws(tmp_path)
    _manuscript(st, REL_F3)
    _manuscript(st, REL_B3)
    _put_rows(st, [
        _statement("000064", kind="corollary", manuscript_id="000003",
                   manuscripts={"1": "manuscripts/B/b-proof-000001.md", "2": REL_B3},
                   proof_text="另一条命题的证明正文"),
        #: 同号的那一行：`stmt:000003` 的第 1 份证明登记的是另一族稿
        #: `B/b-proof-000003.md`（真机里稿 `f-proof-000003` 撞上的就是这一类行）。
        _statement("000003", kind="theorem", manuscripts={"1": REL_B3},
                   proof_text="另一份稿的证明正文"),
        _statement("000067", manuscript_id="000004", manuscripts={"1": REL_F3},
                   sha=SHA12, proof_text=PROOF, reviewed=True),
    ])
    return st


def test_a_a_path_carrying_call_finds_the_row_the_body_belongs_to(tmp_path):
    """a：给了稿路径 ⇒ 000067；不给（只给裸稿号，= 改前退化的形态）⇒ 000064。"""
    st = _collided(tmp_path)
    got = MR.statement_of_manuscript(st, rel=REL_F3, manuscript_id="000003")
    assert got["checked"] is True and got["found"] is True, got
    assert got["stmt_id"] == "000067", got
    assert "000064" not in str(got.get("why") or ""), got.get("why")
    # 反真空：同一份册、只给裸稿号（改前 `rel` 没给时的那一支）⇒ 撞号的那一行
    blind = MR.statement_of_manuscript(st, manuscript_id="000003")
    assert blind["stmt_id"] == "000064", blind
    # 同一把尺的直接入口（收口判据唯一换算口）也是 000067
    owner = OBL._manuscript_owner_row(store=st, rel=REL_F3, manuscript_id="000003",
                                      proof_sha=SHA12)
    assert owner["found"] is True and owner["stmt_id"] == "000067", owner


def test_a2_the_gap_judgement_uses_path_and_body_sha(tmp_path):
    """a2：按正文 sha 认稿之后，收口判据认到 000067（正文在、reviewed 真 ⇒ 已清）。"""
    st = _collided(tmp_path)
    _pending(st)
    got = OBL.registration_gap(store=st, label="000003#p1", proof_sha=SHA12,
                               root=str(st.root))
    assert got["checked"] is True, got
    assert got["claim_source"] == OBL.CLAIM_BY_SHA, got
    assert got["resolved_statement_id"] == "000067", got
    assert got["matched_by"] == "manuscript_id", got
    assert got["gap"] is False, got


# ============================================================ b 义务正文（R2b）
def _duty(st: ST.Store, *, label: str, sid: str) -> dict:
    return OBL.ensure_registration(
        store=st, root=str(st.root), label=label, proof_sha=SHA12,
        manuscript=REL_F3, called_by="obligations.sweep", statement_id=sid)


def _board(st: ST.Store) -> list[dict]:
    return [dict(r) for r in st.rows("tasks")
            if str(r.get("input_key") or "").startswith(OBL.REGISTER_PREFIX)]


def test_b_a_duty_without_an_owner_row_names_the_manuscript_number(tmp_path):
    """b：认不出归属 ⇒ 正文说「稿号 000009（未找到归属命题）」，不念成「命题 000009#p1」。"""
    st = _ws(tmp_path)
    _manuscript(st, REL_F3)
    _put_rows(st, [_statement("000009", kind="concept")])
    got = _duty(st, label="000009#p1", sid="")
    assert got["state"] == "opened", got
    rows = _board(st)
    assert len(rows) == 1, rows
    detail = str(rows[0].get("detail") or "")
    assert "稿号 000009" in detail, detail
    assert "未找到归属命题" in detail, detail
    assert "命题 000009#p1" not in detail, detail
    # 摘要那一格（`open_item` 先写 summary、随后被 `set_item_detail` 的正文盖掉）单独量：
    # 它同样不许把稿号念成命题号。
    summary, _body = OBL._register_body(
        label="000009#p1", detail={"statement_id": "", "proof_sha256": SHA12},
        manuscript=REL_F3)
    assert "稿 000009" in summary, summary
    assert "命题 000009" not in summary, summary


def test_b2_anti_vacuum_the_old_fallback_renders_the_manuscript_number(tmp_path):
    """b2 反真空：把 `statement_id` 直接给成稿号（= 改前 `rid or sid` 的净效果）⇒
    正文写成「命题 000009#p1」—— b 量到的正是这一格。"""
    summary, body = OBL._register_body(
        label="000009#p1",
        detail={"statement_id": "000009", "proof_sha256": SHA12},
        manuscript=REL_F3)
    assert "命题 000009#p1" in body, body
    assert "待收录：000009#p1" in summary, summary


# ============================================================ c 收工读数（R2c）
def _ambiguous_sha_workspace(tmp_path: pathlib.Path) -> tuple[ST.Store, str]:
    """`01f0cafa…` 的形态：同一份正文在 F/B 两份稿上；同号的 000010 是 concept，
    真正登记了这一份的是 000169（只登记 F 那份）。

    二义来自台账：`_manuscript_of_body_sha` 读的是 V 台账行上的
    `manuscript` / `object_path`，不是扫 `manuscripts/` 目录。所以这里两侧都要有：
    ① 一份 pending 行认 F 稿；② `verifications/000169.jsonl` 里一行认 B 稿
    （真机 `v-000003` 就是那一行：`manuscript=B/b-proof-000043.md`、同一个正文 sha）。
    """
    st = _ws(tmp_path)
    _manuscript(st, "manuscripts/F/f-proof-000010.md")
    _manuscript(st, "manuscripts/B/b-proof-000043.md")
    _put_rows(st, [
        _statement("000010", kind="concept"),
        _statement("000169", kind="lemma",
                   manuscripts={"1": "manuscripts/F/f-proof-000010.md"},
                   sha=SHA12, proof_text=PROOF, reviewed=True),
    ])
    _pending(st, object_path="manuscripts/F/f-proof-000010.md")
    import json

    ledger = pathlib.Path(st.root) / "verifications" / "000169.jsonl"
    ledger.write_text(json.dumps(
        {"verification_id": "v-000003", "at": TS, "stmt_id": "000169",
         "statement_id": "000169", "proof_no": 1, "proof_sha256": SHA12,
         "manuscript": "manuscripts/B/b-proof-000043.md", "verdict": "有毛病"},
        ensure_ascii=False) + "\n", encoding="utf-8")
    conductor_for(st).open_item(
        kind="notice", role="B", expects="work", action="notice",
        summary="待收录：000010#p1", called_by="obligations.sweep",
        parent_task_id=None, depth=1,
        input_key=OBL.register_key("000010#p1", SHA12))
    return st, SHA12


def test_c_the_closing_reading_pairs_by_path_when_the_sha_is_ambiguous(tmp_path):
    """c：收工读数按稿路径认到 000169，理由里不再出现「000010#p1 还没入库」。"""
    st, sha = _ambiguous_sha_workspace(tmp_path)
    out = CL.v_sign_obligations_reading(st, ".")
    assert out["checked"] is True, out
    entries = (out["open_owed"] + out["stale_open"] + out["settled"]
               + out["voided_after_sign"] + out["sign_without_row"])
    assert len(entries) == 1, out
    one = entries[0]
    assert one.get("manuscript") == "manuscripts/F/f-proof-000010.md", one
    why = str(one.get("why") or "")
    assert "000169#p1" in why, why
    assert "000010#p1 还没入库" not in why, why
    assert out["open_owed"] == [], out          # 事实已清（正文 + reviewed 都在 000169 上）


def test_c2_anti_vacuum_without_the_path_the_reading_falls_back_to_the_number(tmp_path):
    """c2 反真空：同一条 `registration_gap` 不传 `manuscript`（= 改前 closing 的调用）
    ⇒ 认稿判二义、认不到 000169（那一条才登记了这份稿），读数掉回"未在册"。

    改前那一档还会把同号的 concept 000010 当收口对象、理由写成「000010#p1 还没入库」；
    2026-12-13 的 R2b/R6 也堵了那条错载体（`_same_number_row_blocks`），所以这里钉的是
    配对结果：带路径 ⇒ 000169；不带 ⇒ 认不到 000169（差别只在那一格）。
    """
    st, sha = _ambiguous_sha_workspace(tmp_path)
    old = OBL.registration_gap(store=st, label="000010#p1", proof_sha=sha,
                               root=str(st.root))
    assert old["gap"] is True, old
    assert old["resolved_statement_id"] != "000169", old
    assert "000169" not in str(old.get("reason") or ""), old.get("reason")
    # 判据的正控（带路径）在同一份盘上给的是另一个结论 —— 差别只在那一格。
    new = OBL.registration_gap(store=st, label="000010#p1", proof_sha=sha,
                               root=str(st.root),
                               manuscript="manuscripts/F/f-proof-000010.md")
    assert new["gap"] is False, new
    assert new["resolved_statement_id"] == "000169", new


def test_c3_a_same_numbered_proposition_row_is_not_used_for_another_manuscript(tmp_path):
    """c3：同号的命题行如果登记的是另一份稿，也不许当收口对象（R2a 在判据那一层的堵口）。"""
    st = _collided(tmp_path)          # 000064 的 #2 登记的是 B/b-proof-000003.md
    got = OBL.registration_gap(store=st, label="000003#p1", proof_sha=SHA12,
                               root=str(st.root), manuscript=REL_F3)
    assert got["resolved_statement_id"] == "000067", got
    # 反真空：把 F 稿的登记从 000067 上摘掉 ⇒ 只剩"同号"这一条路，必须落空（不指 000064）。
    from agentflow import store as _ST  # noqa: F401

    with st.tx("statements", actor="test") as tx:
        row = dict(next(r for r in st.rows("statements") if r["stmt_id"] == "000067"))
        tx.upsert("statements", {**row, "manuscripts": {}, "manuscript_id": "",
                                 "manuscript_sha256": {}})
    bare = OBL.registration_gap(store=st, label="000003#p1", proof_sha=SHA12,
                                root=str(st.root), manuscript=REL_F3)
    assert bare["gap"] is True, bare
    assert bare["resolved_statement_id"] == "", bare
    assert bare["matched_by"] == "not_this_manuscript", bare
    assert "000064" not in str(bare.get("reason")), bare.get("reason")
