# -*- coding: utf-8 -*-
"""命题层缺陷（`defect_scope=statement`）放弃时，不该按"证明正文换过版"判陈旧。

## 现场（2026-12-04 真机 `projects/task-hw-loc-1`）

```text
90 分钟里：statement_scope_fault_unamended 19 次 · abandon_defect_ref_stale 14 次
台账实证：000530#v-000011（verdict=有毛病，defect_scope=statement，proof_sha=b519eac0a4…）
          000560#v-000001（verdict=有毛病，defect_scope=statement，proof_sha=d5f5e9cfdb…）
```

链条：V 判「命题层有缺陷」→ B 按提示改稿并重落（正文 sha 变新）→ 再走"放弃这条命题"，
被 `abandon_defect_ref_stale` 拒（判词压的是旧 sha）；而重送闸
`v_defect.statement_scope_gate` 又按 `statement_scope_fault_unamended` 挡着重送
（命题没被改过）⇒ 两条出口互相锁死。

口径：命题层缺陷说的是「这条命题不成立 / 前提面有洞」，它不随证明换版失效；
而命题正文在册行上是只读的，所以"命题改没改过"由重送闸的 `_statement_amend_history`
回答，不该拿证明的 sha 回答。

## 判据

a 命题层缺陷 + 正文已换版 ⇒ 放弃放行（`refused` 空）；
b 反真空：证明层缺陷（`defect_scope=proof`）+ 正文换过 ⇒ 仍按 stale 拒；
c 引用另一条命题的判词 ⇒ 仍按 `abandon_defect_ref_other_statement` 拒（不放宽）；
d 判词不是「有毛病」也不是 fault 轴 ⇒ 仍拒。
"""

from __future__ import annotations

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import proofregistry as PR  # noqa: E402
from agentflow import statementabandon as SA  # noqa: E402
from agentflow import store as ST  # noqa: E402

_OLD = "旧正文：设 α=1，则结论成立。"
_NEW = "新正文：设 α=1 且前提面补一条，则结论成立。"


def _ws(tmp_path: pathlib.Path, *, scope: str, verdict: str = "有毛病",
        target: str = "000530", ref_target: str = "000530") -> pathlib.Path:
    root = tmp_path / "ws"
    st = ST.Store(root)
    st.init()
    with st.tx("statements", actor="test", note="fixture") as tx:
        tx.upsert("statements", {"stmt_id": target, "kind": "lemma", "label": "lem:x",
                                 "status": "active", "statement_full": "夹具命题",
                                 "proof_text": _NEW, "proof_sha256": PR.proof_sha(_NEW),
                                 "manuscripts": {}, "origin": "own_result",
                                 "quote_verified": False, "quote_reason": "夹具"})
    path = root / "verifications" / f"{ref_target}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"verification_id": "v-000011", "statement_id": ref_target, "verdict": verdict,
           "axis": "fault" if verdict == "有毛病" else "clean",
           "proof_sha256": PR.proof_sha(_OLD), "proof_chars": len(_OLD),
           "defect_step": 7, "findings": [], "round": 1,
           "secretary_judge": {"checked": True, "axis": "fault" if verdict == "有毛病" else "clean",
                               "decision": verdict, "reason": "夹具",
                               "defect_scope": scope},
           "at": "2026-12-04T10:00:00+08:00"}
    path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    return root


def _abandon(root: pathlib.Path, *, ref: str, target: str):
    st = ST.Store(root)
    got = st.rows("statements")
    statement = next(dict(r) for r in got if str(r.get("stmt_id")) == target)
    return SA._defect_refusal(st, str(root), ref, "math_error",
                              statement_id=target, statement=statement)


def test_a_a_statement_scope_defect_survives_a_new_proof_body(tmp_path):
    root = _ws(tmp_path, scope="statement")
    detail, code, why = _abandon(root, ref="verifications/000530.jsonl#v-000011",
                                 target="000530")
    assert code == "", (code, why, detail)
    assert detail.get("defect_scope") == "statement", detail
    assert detail.get("defect_proof_sha256") != detail.get("current_proof_sha256"), detail


def test_b_a_proof_scope_defect_still_goes_stale(tmp_path):
    root = _ws(tmp_path, scope="proof")
    detail, code, why = _abandon(root, ref="verifications/000530.jsonl#v-000011",
                                 target="000530")
    assert code == "abandon_defect_ref_stale", (code, why, detail)


def test_c_citing_another_statements_defect_is_still_refused(tmp_path):
    root = _ws(tmp_path, scope="statement", target="000530", ref_target="000560")
    detail, code, why = _abandon(root, ref="verifications/000560.jsonl#v-000011",
                                 target="000530")
    assert code == "abandon_defect_ref_other_statement", (code, why, detail)


def test_d_a_clean_verdict_is_not_a_defect(tmp_path):
    root = _ws(tmp_path, scope="statement", verdict="成立")
    detail, code, why = _abandon(root, ref="verifications/000530.jsonl#v-000011",
                                 target="000530")
    assert code == "abandon_defect_ref_not_fault", (code, why, detail)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
