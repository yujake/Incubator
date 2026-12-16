# -*- coding: utf-8 -*-
"""判据：L 改一版再验时用 `script_path` 复用同一份 Lean 程序（与 E 的路径身份同口径）。

真机 2026-12-16（projects/my-research-6，stmt:000165）：L 的 `formal.formalize` 调了三次
（07:51:42、07:52:15、07:52:58；两次 `failed`、一次 `verified`），每次只改了一两行源码 ⇒
留下 `code/formal/formal-000000/1/2.lean` 三份近同文件 —— 因为程序号按"内容逐字相同才复用"
认，改了字节就是新号。E 的 `run_experiment(script_path=…)` 是路径身份（同一份程序可以原地
改、不改号）；业主口径：「L侧应大部分与E侧同形」。

- a 复用：首次 `formalize`（不传 `script_path`）发一个号；改一处源码后把上一版返回的
  `path` 以 `script_path` 传回 ⇒ 同一个 `path`、同一个号（`formal` 计数器不前进）、盘上
  仍只有一份 `.lean`、内容是新版；
- b 反真空（不传 `script_path` 时确实是新号）：两次同 statement、源码不同、都不传
  `script_path` ⇒ 两个号两份文件 —— 证明"同号"来自 `script_path` 这一格；
- c 受控拒：`script_path` 不是规范形状（`code/formal/formal-<6位>.lean`）或那份程序
  已经绑了实验行 ⇒ 拒 `script_path_not_reusable`、一个字节都不写。
"""
from __future__ import annotations

import json
import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import programpaths as PP  # noqa: E402
from agentflow.store import Store  # noqa: E402

CLAIM = "forall n : Nat, n + 0 = n"

LEAN_A = """import Init.Data.Nat.Basic

namespace LProbe

theorem add_zero_probe (n : Nat) : n + 0 = n := by
  rfl

-- step 1

end LProbe
"""

#: 与 LEAN_A 只差一处（真机上 L 的三版就是这样：只改了失败的那一行）。
LEAN_B = LEAN_A.replace("  rfl", "  simp")


def _store(root: pathlib.Path) -> Store:
    st = Store(root)
    st.init()
    return st


def _agent(st: Store):
    from agentflow.agent_l import AgentL

    return AgentL(st, workspace_root=st.root)


def _seed_statement(st: Store) -> None:
    with st.tx("statements", actor="agent-B") as tx:
        tx.upsert("statements", {
            "stmt_id": "000001", "label": "加零", "statement": CLAIM,
            "statement_full": CLAIM, "proof_text": "第 1 步：化简。",
            "evidence_kind": "heuristic", "status": "active",
            "origin": "own_result", "quote_reason": "自产命题（判据夹具）",
        }, note="probe:statement")


def test_a_retry_with_script_path_reuses_the_same_program(tmp_path: pathlib.Path) -> None:
    st = _store(tmp_path / "ws")
    _seed_statement(st)
    agent = _agent(st)
    first = agent.formalize(CLAIM, source=LEAN_A, statement_id="000001")
    assert first["written"] is True, first
    rel = str(first["path"])
    first_bytes = (st.root / rel).read_bytes()
    counter_after_first = PP.peek_formal_counter(st.root)

    again = agent.formalize(CLAIM, source=LEAN_B, statement_id="000001",
                            script_path=rel)
    assert again["written"] is True, again
    assert str(again["path"]) == rel, (again["path"], rel)
    assert (st.root / rel).read_bytes() == LEAN_B.encode("utf-8")
    assert (st.root / rel).read_bytes() != first_bytes
    assert PP.peek_formal_counter(st.root) == counter_after_first, "复用不该再发号"
    lean_files = sorted(p.name for p in (st.root / "code" / "formal").glob("*.lean"))
    assert lean_files == [pathlib.Path(rel).name], lean_files


def test_b_without_script_path_a_changed_source_gets_a_new_number(tmp_path: pathlib.Path) -> None:
    st = _store(tmp_path / "ws")
    _seed_statement(st)
    agent = _agent(st)
    first = agent.formalize(CLAIM, source=LEAN_A, statement_id="000001")
    second = agent.formalize(CLAIM, source=LEAN_B, statement_id="000001")
    assert first["path"] != second["path"], (first["path"], second["path"])
    assert PP.peek_formal_counter(st.root) == 2
    assert len(list((st.root / "code" / "formal").glob("*.lean"))) == 2


def test_c_a_script_path_that_is_not_reusable_is_refused(tmp_path: pathlib.Path) -> None:
    st = _store(tmp_path / "ws")
    _seed_statement(st)
    agent = _agent(st)
    first = agent.formalize(CLAIM, source=LEAN_A, statement_id="000001")
    rel = str(first["path"])
    # ① 不是规范形状
    bad = agent.formalize(CLAIM, source=LEAN_B, statement_id="000001",
                          script_path="code/formal/my_proof.lean")
    assert bad.get("written") is False, bad
    assert bad.get("reason") == "script_path_not_reusable", bad
    assert not (st.root / "code/formal/my_proof.lean").exists()
    # ② 那份程序已绑了实验行
    with st.tx("experiments", actor="test") as tx:
        tx.upsert("experiments", {
            "experiment_id": "500000", "claim": CLAIM, "claim_key": "stmt:000001",
            "method": "formal", "result": "supports", "evidence_kind": "proof",
            "negation_kind": "not_proved",
            "code_path": rel, "code_hash": "a" * 64, "exit_code": 0,
            "verifier_output": "no goals", "verifier_subject_key": "stmt:000001",
            "created_at": "2026-12-16T00:00:00+08:00", "created_by": "agent-L",
            "observations": {"status": "verified", "proof_no": 1},
            "params": {"statement_id": "000001", "proof_no": 1},
        }, note="probe:formal")
    before = (st.root / rel).read_bytes()
    blocked = agent.formalize(CLAIM, source=LEAN_B, statement_id="000001",
                              script_path=rel)
    assert blocked.get("written") is False, blocked
    assert blocked.get("reason") == "script_path_not_reusable", blocked
    assert (st.root / rel).read_bytes() == before, "拒了就不许动已绑实验的那份程序"
