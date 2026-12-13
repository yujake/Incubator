# -*- coding: utf-8 -*-
"""判据：收工读数里的「签而无行」必须收进 `sign_without_row`，且四个桶的口径写在读数里。

## 病根（2026-12-13，真机 `projects/my-research-4`，只读取证）

07:32:34 的 `v_sign_obligations` 里 `sign_without_row` 是 0 条，而盘上有 8 条
「签在、册里没有登记记录」（t-000135/136/138/139/140/142/144/310）。原因只在两行：

    no_row = (not gap.get("matched_by") and not gap.get("resolved_statement_id")
              and bool(gap.get("gap")))

`obligations.registration_gap` 在"按正文 sha 认出的稿不在任何一行"那一支把
`matched_by` 置成 `"manuscript"` —— 那是"这一问是按什么认的"，不是"认到了哪一行"。
于是这 8 条只进了 `open_owed`，它专门的那个桶永远是空的；blocker 的措辞也因此读成
「还有待办」，而不是「签而无行」。

## 判据（每条两向）

| # | 造什么 | 期望 |
|---|---|---|
| a | 板项开着 + 一份签（稿 `f-proof-000003`）+ 册里没有一行登记这份稿（同号的 concept 在册） | `open_owed` 1 条 且 `sign_without_row` 1 条；`no_row=True` |
| a2 | 反真空：用改前那个谓词（`not matched_by and …`）读同一条 `gap` | 判 `False` ⇒ 桶空 —— a 量到的正是那一格 |
| b | 分桶口径（四个桶的判据）写在 `v_sign_obligations_reading` 的 docstring 里 | 四段都在；`open_owed` 与 `sign_without_row` 的交集写明 |
| b2 | 反真空：喂一段没有这些段的 docstring | 扫描器判缺（不是恒真） |
| c | 三态：板项还开着而事实已了结 | 进 `stale_open`、不进 `open_owed`；`sign_without_row` 也不收（它是"事实已清"那一档） |

零模型调用；`tmp_path` 工作区，不读写 `projects/`。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import closing as CL
from agentflow import evidencebits as EB
from agentflow import obligations as OBL
from agentflow import store as ST
from agentflow.tools.conductor_tools import conductor_for

TS = "2026-12-13T07:00:00+08:00"
SHA = "d1" * 32
REL = "manuscripts/F/f-proof-000003.md"
FULL = "设 f 在 [0,1] 上连续，则 f 一致连续。"

#: 分桶口径必须写清的四段（判据 b 的靶）。
BUCKET_LINES: tuple[str, ...] = (
    "| `open_owed` |",
    "| `sign_without_row` |",
    "| `sign_after_abandon` |",
    "| `voided_after_sign` |",
)


def _ws(tmp_path: pathlib.Path) -> ST.Store:
    st = ST.Store(tmp_path / "ws")
    st.init()
    conductor_for(st)
    return st


def _signed_but_unregistered(tmp_path: pathlib.Path) -> ST.Store:
    """签在、册里没有登记记录（真机那 8 条的形态）：同号的 concept 在册。"""
    st = _ws(tmp_path)
    path = pathlib.Path(st.root) / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 证明手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n"
                    "1. 取 δ=ε。\n", encoding="utf-8")
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", {
            "stmt_id": "000003", "kind": "concept", "label": "x:000003",
            "status": "active", "statement_full": FULL, "statement_text": FULL,
            "origin": "own_result", "quote_verified": False,
            "quote_reason": "夹具：同号的 concept 行（与这份稿无关）",
            "manuscripts": {}, "manuscript_id": "",
            "proof_text": "", "bits": EB.bits_of(proof=True, proof_process="x",
                                                 kind="concept")})
    pending = pathlib.Path(st.root) / "verifications" / "pending"
    pending.mkdir(parents=True, exist_ok=True)
    (pending / f"{SHA}.jsonl").write_text(json.dumps(
        {"verification_id": "u-000117", "statement_id": "", "proof_sha256": SHA,
         "verdict": "成立", "object_path": REL, "at": TS}, ensure_ascii=False) + "\n",
        encoding="utf-8")
    conductor_for(st).open_item(
        kind="notice", role="B", expects="work", action="notice",
        summary="待收录：000003#p1", called_by="obligations.sweep",
        parent_task_id=None, depth=1,
        input_key=OBL.register_key("000003#p1", SHA))
    return st


# ============================================================ a 那个桶
def test_a_a_sign_without_a_registered_row_enters_its_own_bucket(tmp_path):
    """a：签在、册里没有登记记录 ⇒ `open_owed` 一条 + `sign_without_row` 一条。"""
    st = _signed_but_unregistered(tmp_path)
    out = CL.v_sign_obligations_reading(st, ".")
    assert out["checked"] is True, out
    assert [e["task_id"] for e in out["open_owed"]] == ["t-000001"], out["open_owed"]
    assert [e["task_id"] for e in out["sign_without_row"]] == ["t-000001"], out
    entry = out["open_owed"][0]
    assert entry["sign_without_row"] is True, entry
    assert entry["matched_by"] == "not_this_manuscript", entry
    assert out["gate"]["state"] == "fail", out["gate"]
    hard = str(out["gate"]["why"])
    assert "签而无行" in hard and "t-000001" in hard, hard
    assert "还没有登记进任何命题" in str(entry["why"]), entry["why"]


def test_a2_anti_vacuum_the_old_predicate_would_drop_it(tmp_path):
    """a2 反真空：改前那个谓词（`not matched_by and …`）在同一条 `gap` 上判 False。"""
    st = _signed_but_unregistered(tmp_path)
    gap = OBL.registration_gap(store=st, label="000003#p1", proof_sha=SHA,
                               root=str(st.root))
    assert gap["gap"] is True and gap["resolved_statement_id"] == "", gap
    assert gap["matched_by"] == "not_this_manuscript", gap
    old_no_row = (not gap.get("matched_by") and not gap.get("resolved_statement_id")
                  and bool(gap.get("gap")))
    new_no_row = (not gap.get("resolved_statement_id") and bool(gap.get("gap")))
    assert old_no_row is False and new_no_row is True, (old_no_row, new_no_row)


# ============================================================ b 口径写清
def _bucket_lines(doc: str) -> list[str]:
    """`doc` 里缺席的分桶定义（空列表 = 四段都在）。"""
    return [one for one in BUCKET_LINES if one not in doc]


def test_b_the_bucket_definitions_are_written_in_the_reading():
    """b：四个桶的判据都写在读数函数的 docstring 里（读的人不必翻实现）。"""
    doc = str(CL.v_sign_obligations_reading.__doc__ or "")
    assert _bucket_lines(doc) == [], _bucket_lines(doc)
    assert "分桶口径" in doc, doc[:200]
    # 交集那一句是 R6 的口径：同一行同时出现在 open_owed 与 sign_without_row 是故意的。
    assert "交集" in doc, doc[:200]


def test_b2_the_bucket_scan_is_not_vacuous():
    """b2 反真空：喂一段没有这些段的 docstring ⇒ 扫描器判缺。"""
    assert _bucket_lines("只说两句话的 docstring。") == list(BUCKET_LINES)


# ============================================================ c 事实已清
def test_c_a_settled_fact_does_not_enter_the_sign_without_row_bucket(tmp_path):
    """c：板项还开着而事实已了结 ⇒ 进 `stale_open`，两个桶都不收（三态分得开）。"""
    st = _signed_but_unregistered(tmp_path)
    with st.tx("statements", actor="test") as tx:
        row = dict(next(r for r in st.rows("statements") if r["stmt_id"] == "000003"))
        # 行上登记这份稿的 #1，并把正文与 reviewed 补齐（= 事实已清）
        from agentflow import proofregistry as PR

        body = "1. 取 δ=ε；逐点验证。"
        tx.upsert("statements", {
            **row, "proof_text": body,
            "manuscripts": {"1": REL}, "manuscript_id": "000003",
            "manuscript_sha256": {"1": PR.proof_sha(body)},
            "bits": EB.bits_of(proof=True, proof_process=body, kind="concept",
                               reviewed=True,
                               reviewed_by={"verifier": "V",
                                            "verification_id": "v-000001",
                                            "verdict": "成立",
                                            "evidence": "verifications/000003.jsonl#v-000001",
                                            "proof_no": 1,
                                            "proof_sha256": PR.proof_sha(body)})})
    out = CL.v_sign_obligations_reading(st, ".")
    assert out["open_owed"] == [], out
    assert out["sign_without_row"] == [], out
    assert [e["task_id"] for e in out["stale_open"]] == ["t-000001"], out
