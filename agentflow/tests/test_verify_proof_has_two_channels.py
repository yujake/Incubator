"""`selfreported_proof`：proof 档两条合法通道（穷举论证 / 形式化通过）。

## 设计口径（不是为某一次真机新增的规则）

`evidence_kind="proof"` 有两条合法通道，两条都表示"绝对正确"：

1. 穷举论证 —— `method="exhaustive_search"`：凭据是那份穷举程序的运行结果
   （程序相对路径 + `exit_code=0` + 正面结论 + 运行日志 + `observations` 里的穷举结论读数）。
   穷举档的检查器从来没有检查过这条命题，所以这一支不要求 `verifier_output` /
   `verifier_subject_key` —— 写侧 `agent_e.run_experiment` 的穷举支根本不写那两格。
2. 形式化通过 —— `method="formal"`：凭据是检查器原话里绑在被检查声明名上的诊断
   （`verifier_output` 里要有 `<声明名> does not depend on any axioms` 那一形）。

两条都不满足的 proof 档才是"自我宣称"（包括 `method="numeric"` 这种既不是穷举、
也不是形式化通过的行）。判据见 `verify.PROOF_CHANNELS` / `verify._exhaustive_proof_missing`
与 `_check_6` 里的 `selfreported` 分支。

## 本文件守的两个方向

- 正控：形式化那一个字不放宽（缺绑定诊断必须报）；
- 正控：穷举那条证据齐全必须不报（这是本次要修的形态）；
- 反真空：穷举五格缺任一格都必须报；把穷举支打桩摘掉 ⇒ 合规行必须红；
- "其余拒"：`method="numeric" + proof` 两通道都不成立 ⇒ 必须报（哪怕它把穷举五格
  全填满、甚至带一份绑名诊断也不行 —— 合法性由 `method` 决定，不由"材料多"决定）。
"""

from __future__ import annotations

import json

import pytest
from conftest import TS, sync_counters
from agentflow import schema as S
from agentflow import verify as V


# ------------------------------------------------------------------ 夹具


def _exhaustive_row(**patch) -> dict:
    """一条证据齐全的 `exhaustive_search` + `proof` 行（五格全齐）。"""
    obs = {
        "exhaustive": True,
        "design": "按 (n,k) 逐个枚举连通 k-正则图，用 SAT 判每个图的边着色",
        "enumeration": "23 对 (n,k) 全部枚举；剪枝只按同构类，不抽样",
        "search_space": {"n_range": [4, 12]},
        "exhaustion_report": {
            "path": "out/experiments/000000/exhaustion.md",
            "bytes": 512,
            "sha256": "a" * 64,
            "ok": True,
            "missing": [],
            "blocks": {"design": 40, "enumeration": 60},
        },
        "e_signature": {"signed_by": "V", "proof_authors": ["E"],
                        "proof_reason": "exhaustion"},
    }
    base = dict(
        experiment_id="000000",
        claim="对每个 (n,k)，f(n,k)=3",
        claim_key="orient-n12-exhaustive",
        method="exhaustive_search",
        evidence_kind="proof",
        result="supports",
        negation_kind="not_proved",
        code_path="code/exp/exp-000000.py",
        code_hash="deadbeefdeadbeef",
        exit_code=0,
        artifact_paths=["out/exp-logs/exp-000000.log"],
        certificate={"kind": "enumeration_bound", "detail": {"pairs": 23}},
        search_bound={"n_range": [4, 12]},
        observations=obs,
        created_at=TS,
    )
    base.update(patch)
    return base


def _formal_row(**patch) -> dict:
    base = dict(
        experiment_id="000000",
        claim="probe-eq 成立",
        claim_key="probe-eq",
        method="formal",
        evidence_kind="proof",
        result="supports",
        negation_kind="not_proved",
        verifier_output="'probe_eq' does not depend on any axioms",
        verifier_subject_key="probe-eq",
        notes="[formal] 检查器状态 'verified'；声明名 probe_eq；脚本 proofs/probe_eq.lean",
        created_at=TS,
    )
    base.update(patch)
    return base


def _add(store, data: dict) -> None:
    """经 schema 校验落一行（正控夹具走这条路：它们在设计内本来就该可写）。"""
    row = S.Experiment(**data)
    row.validate()
    with store.tx("experiments", actor="test", note="两通道夹具") as tx:
        tx.upsert("experiments", row.to_dict())
    sync_counters(store)


def _patch_row(store, experiment_id: str, **patch) -> None:
    """直接改盘上那一行（反真空夹具用：不合规的行写不进 `tx`，只能这样造）。

    写文件用 `open(..., newline="\\n")`：Windows 上缺了它，落盘会变成 CRLF。
    """
    path = store.data / "experiments.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    hit = [r for r in doc["rows"] if r.get("experiment_id") == experiment_id]
    assert hit, f"夹具里没有实验 {experiment_id}"
    hit[0].update(patch)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


def _reported(store) -> set[str]:
    """判据命中的实验 id 集合（只取 `selfreported_proof` 这一条判据）。"""
    return {i.row_id for i in V.verify_all(store).issues
            if i.code == "selfreported_proof"}


# ------------------------------------------------------------------ 通道与格清单

def test_the_two_channels_and_the_five_cells_are_declared():
    """守卫：两条合法通道与穷举五格是声明面，判据从这里读（不是散在分支里的字面量）。

    改清单就要同时改判据与夹具 —— 这条断言让"清单被悄悄改宽/改窄"至少留下一个红点。
    """
    assert V.PROOF_CHANNELS == ("exhaustive_search", "formal")
    assert V.EXHAUSTIVE_PROOF_CELLS == (
        "code_path", "exit_code", "result", "artifact_paths", "conclusion")


# ------------------------------------------------------------------ ① 形式化通道（不放宽）


def test_formal_proof_with_a_bound_diagnostic_is_clean(store):
    """正控：检查器原话绑在被检查声明名上 ⇒ 不报（这条通道原本就通过，改判据不许碰坏它）。"""
    _add(store, _formal_row())
    assert _reported(store) == set()


def test_formal_proof_without_a_bound_diagnostic_is_reported(store):
    """正控（①）：输出里没有绑定诊断（`Lean4: no goals` 这种自报）⇒ 必须报。"""
    _add(store, _formal_row(verifier_output="Lean4: no goals"))
    hits = _reported(store)
    assert hits == {"000000"}, f"缺绑定诊断的形式化 proof 没有被报：{hits}"


# ------------------------------------------------------------------ ② 穷举通道（本次要修的）

def test_exhaustive_proof_with_all_five_cells_is_clean(store):
    """正控（②，本次要修的形态）：穷举证据齐全 ⇒ 不报 `selfreported_proof`。

    这条行没有 `verifier_output` / `verifier_subject_key`（穷举通道本来就没有检查器
    绑定诊断）。改判据之前它会被判成"自我宣称的证明"。
    """
    _add(store, _exhaustive_row())
    assert _reported(store) == set()


@pytest.mark.parametrize("cell, patch", [
    ("程序路径", {"code_path": None}),
    ("退出码", {"exit_code": 1}),
    ("正面结论", {"result": "inconclusive", "negation_kind": "no_local_evidence"}),
    ("运行日志", {"artifact_paths": []}),
    ("穷举结论读数", {"observations": {}}),
])
def test_exhaustive_proof_missing_any_cell_is_reported(store, cell, patch):
    """反真空（③）：穷举五格缺任一格 ⇒ 仍报（不许放成"proof 档什么都行"）。

    夹具先造一条齐全的合法行再摘掉一格 —— 于是"报"只可能来自被摘掉的那一格。
    """
    _add(store, _exhaustive_row())
    assert _reported(store) == set(), "齐全的穷举行先被误报了，反真空夹具不成立"
    _patch_row(store, "000000", **patch)
    hits = _reported(store)
    assert hits == {"000000"}, f"缺「{cell}」的穷举行没有被报：{hits}"


def test_the_exhaustive_branch_is_load_bearing(store, monkeypatch):
    """反真空（④）：把穷举支的判据打桩成"总有缺" ⇒ ② 那条合规行必须红。

    没有这一条，"合规穷举行不报"可能来自"这一档夹具永远不报"（恒真空），
    而不是来自那五格真的被判过。
    """
    _add(store, _exhaustive_row())
    assert _reported(store) == set()
    monkeypatch.setattr(V, "_exhaustive_proof_missing",
                        lambda _row: ["桩：穷举通道被摘掉"])
    assert "000000" in _reported(store)


# ------------------------------------------------------------------ ③′ "其余拒"


def test_numeric_proof_is_reported_even_with_full_exhaustion_material(store):
    """③′：`method="numeric" + evidence_kind="proof"` ⇒ 必须报。

    它既不是穷举论证（`exhaustive_search`）、也不是形式化通过（`formal`）：
    合法性由 `method` 决定，不由"材料填得多"决定 —— 所以哪怕它把穷举五格全填满
    （`schema` 那一侧也确实允许计算类凭穷尽证据拿 proof），审计仍报。
    """
    _add(store, _exhaustive_row(method="numeric"))
    hits = _reported(store)
    assert hits == {"000000"}, f"numeric+proof 没有被报：{hits}"
    issue = next(i for i in V.verify_all(store).issues
                 if i.code == "selfreported_proof")
    assert "exhaustive_search" in issue.message and "formal" in issue.message, issue.message


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))
