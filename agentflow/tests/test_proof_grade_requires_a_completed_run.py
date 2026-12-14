# -*- coding: utf-8 -*-
"""proof 档的入场券：穷举那一趟必须真的跑完（`exit_code == 0` 且 `result == "supports"`）。

## 缺陷现场（上一路已取证，本文件不重复取证）

`projects/my-research-3` 的 `data/experiments.json` 里有 14 条
`method="exhaustive_search"` 且 `evidence_kind="proof"` 的行，它们的 `exit_code` 非 0
（含三条 `None`）、`result` 全是 `inconclusive`。根因是写侧把退出码漏掉了：
`agent_e/_support.build_experiment` 调 `numericproof.sign_experiment` 时不传退出码，
而穷尽判定只看穷尽证据与 `result`（且只拒 `refutes`）⇒ 跑崩的穷举也能升成 proof 档。

业主口径：proof 档 = 穷举论证 或 形式化通过，两者都表示"绝对正确"；跑崩
（exit != 0 / inconclusive）没有验证过任何东西，不构成穷举论证，不许是 proof。

## 五条判据（成对：正控 + 反真空）

| # | 判据 | 改前为什么红 |
|---|---|---|
| ① | 穷举 exit=0 + supports ⇒ 可升 proof（且证明理由 exhaustion） | 没有这一条时"升 proof"就只剩材料齐不齐，跑没跑完不进判定 |
| ② | 穷举 exit!=0 ⇒ 拒升，档位落 cross_check，拒信点名 exit_code 的值 | 改前 `sign_experiment` 根本不收退出码，跑崩照升 proof（本次要修的缺陷） |
| ③ | 穷举 result=inconclusive ⇒ 拒升，拒信点名 result | 改前只拒 `refutes`，`inconclusive` 与 `supports` 在升档判定里同形 |
| ④ | 反真空：把 exit_code 判据摘掉 ⇒ ② 那一幕重新变成 proof（② 的红确实来自它） | 只断言"② 落 cross_check"时，一段恒 refuse 的实现也能让它绿 |
| ⑤ | 存量 repair：dry-run 零写盘；apply 只动待降的行并逐条回读；再跑 0 改动 | 改前没有这条 repair，14 条错误读数只能靠手工改 |

判据 ⑤ 的夹具是一份"历史工作区"：那两条待降的行按旧写侧的形状直接落进表文件
（新写侧已经写不出这种行了 —— 硬约束会把它们拒在提交之前），这正是存量数据的形态。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
from typing import Any

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
REPO = pathlib.Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from agentflow import numericproof as NP  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.store import Store  # noqa: E402
from scripts import repair_exhaustion_proof_exit_code as REP  # noqa: E402

TS = "2026-12-12T00:00:00+08:00"


def _report_facts(experiment_id: str = "000004") -> dict:
    """一行"②③ 已落盘"的行上事实（形状与 `exhaustionreport.land_report` 的返回同形）。"""
    return {"path": f"out/experiments/{experiment_id}/exhaustion.md",
            "bytes": 1832, "sha256": "a" * 64, "ok": True, "problems": [],
            "blocks": {"design": 42, "enumeration": 120, "environment": 30},
            "missing": [], "experiment_id": experiment_id, "at": TS}


def _observations(experiment_id: str = "000004") -> dict:
    """穷尽三件套齐备的 observations（②③ 的落盘读数也在）。"""
    return {"exhaustive": True,
            "design": "把结论归约成 K_9 的二染色穷举：按 4-子集布尔赋值编码，逐点检查",
            "enumeration": "枚举 K_9 全部 2^36 个二染色，按顶点置换取规范形去重，"
                           "按 3-子集 / 4-子集对称性剪枝；K_9 的每个染色都落在枚举里，"
                           "边界 n=9 是上界侧的全部",
            "search_space": {"graph": "K_9", "colourings": 68719476736},
            "exhaustion_report": _report_facts(experiment_id)}


def _sign(*, exit_code: Any, result: str, experiment_id: str = "000004",
          evidence_kind: str = "cross_check") -> dict:
    """按写侧那一条路径签一次（不经过 store）。"""
    return NP.sign_experiment(
        method="exhaustive_search",
        derived={"result": result, "evidence_kind": evidence_kind,
                 "negation_kind": "not_proved" if result == "supports" else "no_local_evidence",
                 "observations": _observations(experiment_id)},
        code_path="code/enum.py", code_hash="deadbeef",
        experiment_id=experiment_id, exit_code=exit_code)


def _sig_of(signed: dict) -> dict:
    return NP.signature_of({"observations": signed["observations"]})


# ------------------------------------------------------------------ ① 正控：跑完 + supports

def test_1_a_completed_exhaustive_run_can_be_proof() -> None:
    """① 穷举 exit=0 且 supports ⇒ 可升 proof（签名岗位 V、理由 exhaustion、证明栏非空）。

    2026-12-14：写侧不再写 `signed_by="V"`（业主裁定「穷举证明找不到签是缺陷」）；
    "该由 V 签"写在 `signer_required`，`signed_by` 留给 V 的真签。这一条测的是
    "这一行够不够升 proof"，不是"V 签没签"（后者只有 `exhaustion_backing` 回答）。
    """
    signed = _sign(exit_code=0, result="supports")
    assert signed["evidence_kind"] == "proof", signed
    sig = _sig_of(signed)
    assert sig["proof_reason"] == NP.PROOF_REASON_EXHAUSTION, sig
    assert sig["signed_by"] == "", sig
    assert sig[NP.SIGNER_REQUIRED_KEY] == NP.PROOF_SIGNER == "V", sig
    assert sig[NP.REVIEW_STATE_KEY] == NP.REVIEW_PENDING, sig
    assert sig["problems"] == [], sig["problems"]
    assert NP.parse_proof_column(sig["proof_text"],
                                 code_path="code/enum.py")["script"] == "code/enum.py"


# ------------------------------------------------------------------ ② 正控：跑崩 ⇒ 拒升

def test_2_a_crashed_run_is_refused_and_the_refusal_names_exit_code() -> None:
    """② 穷举 exit!=0 ⇒ 只许 cross_check，拒信点名 exit_code 的值（本次要修的缺陷）。"""
    signed = _sign(exit_code=1, result="supports")
    assert signed["evidence_kind"] == NP.SUPPORTED_ONLY_KIND == "cross_check", signed
    sig = _sig_of(signed)
    assert sig["proof_reason"] == "", sig
    assert sig["proof_text"] == "", sig
    problems = "；".join(str(p) for p in sig["problems"])
    assert "exit_code=1" in problems, sig["problems"]
    # 没有退出码读数的那一档同样是"跑没跑完判不了"，不许读成 0。
    missing = _sign(exit_code=None, result="supports")
    assert missing["evidence_kind"] == "cross_check", missing
    assert "exit_code=None" in "；".join(
        str(p) for p in _sig_of(missing)["problems"]), _sig_of(missing)["problems"]


# ------------------------------------------------------------------ ③ 正控：没结论 ⇒ 拒升

def test_3_an_inconclusive_run_is_refused_and_the_refusal_names_result() -> None:
    """③ 穷举 result=inconclusive ⇒ 只许 cross_check，拒信点名 result。"""
    signed = _sign(exit_code=0, result="inconclusive")
    assert signed["evidence_kind"] == "cross_check", signed
    problems = "；".join(str(p) for p in _sig_of(signed)["problems"])
    assert "result='inconclusive'" in problems, problems
    assert "supports" in problems, problems


# ------------------------------------------------------------------ ④ 反真空

def test_4_without_the_exit_code_criterion_the_crash_slips_back_to_proof(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """④ 把 exit_code 判据摘掉 ⇒ ② 那一幕重新变成 proof（证明 ② 的红来自这条判据）。

    只断言"② 落 cross_check"是不够的：一个恒 refuse 的实现也能让它绿。摘掉判据之后
    同一次调用必须变成 proof；它若仍是 cross_check，说明 ② 压的不是退出码这一格。
    """
    real = NP._exit_code_problems
    monkeypatch.setattr(NP, "_exit_code_problems", lambda **kw: [], raising=True)
    signed = _sign(exit_code=1, result="supports")
    assert signed["evidence_kind"] == "proof", (
        "摘掉 exit_code 判据之后它仍是 cross_check ⇒ ② 压的不是退出码这一格："
        f"{_sig_of(signed)['problems']}")
    # 断开：把判据装回来，同一次调用必须再次被拒（否则打桩没生效 / 判据没接上）。
    monkeypatch.setattr(NP, "_exit_code_problems", real, raising=True)
    assert _sign(exit_code=1, result="supports")["evidence_kind"] == "cross_check"


# ------------------------------------------------------------------ ⑤ 存量 repair

def _legit_row(experiment_id: str, key: str) -> dict:
    """一条真的跑完了的穷举 proof 行（repair 不许动它）。"""
    signed = _sign(exit_code=0, result="supports", experiment_id=experiment_id)
    row = S.Experiment(
        experiment_id=experiment_id, claim=f"命题 {key}", claim_key=key,
        method="exhaustive_search", evidence_kind=signed["evidence_kind"],
        result="supports", negation_kind="not_proved",
        code_path="code/enum.py", code_hash="deadbeef", exit_code=0,
        observations=signed["observations"],
        certificate={"kind": "enumeration_bound", "detail": {"exhaustive": True}},
        search_bound={"space": "K_9"}, created_at=TS)
    row.validate()
    return row.to_dict()


def _historical_crashed_row(experiment_id: str, key: str, *, exit_code: Any) -> dict:
    """按旧写侧的形状造一条"跑崩却记成 proof"的行（新写侧已经写不出它了）。

    签名那一格保留旧实现写下的 proof（这正是存量的形态：签名早于这次修复）；
    repair 只降行上的 `evidence_kind`，不重写那一份历史签名。
    """
    row = _legit_row(experiment_id, key)
    row.update({"exit_code": exit_code, "result": "inconclusive",
                "negation_kind": "no_local_evidence"})
    return row


def _elsewhere_row(experiment_id: str, key: str) -> dict:
    """一条普通的数值实验行（repair 不许动它）。"""
    row = S.Experiment(
        experiment_id=experiment_id, claim=f"命题 {key}", claim_key=key,
        method="numeric", evidence_kind="cross_check", result="supports",
        negation_kind="not_proved", code_path="code/scan.py", code_hash="deadbeef",
        exit_code=0, observations={"points": 100000}, created_at=TS)
    row.validate()
    return row.to_dict()


def _write_history(root: pathlib.Path, rows: list[dict]) -> None:
    """把行当成历史数据直接落进表文件（绕开新写侧的硬约束，这就是存量的来源）。"""
    doc = {"schema_version": S.SCHEMA_VERSION, "rows": rows}
    with open(root / "data" / "experiments.json", "w",
              encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


def _snapshot(root: pathlib.Path) -> dict[str, tuple[bytes, int]]:
    """data/ 下每个文件的字节与 mtime（dry-run 的零写盘判据）。"""
    out: dict[str, tuple[bytes, int]] = {}
    for path in sorted((root / "data").rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = (
                path.read_bytes(), path.stat().st_mtime_ns)
    return out


BAD_IDS = ("000101", "000102")


def _world(tmp_path: pathlib.Path) -> tuple[pathlib.Path, list[dict]]:
    """一份带 2 条待降行 + 2 条不许动行的历史工作区。"""
    root = tmp_path / "ws"
    Store(root).init()
    rows = [
        _historical_crashed_row(BAD_IDS[0], "crashed-exit1", exit_code=1),
        _legit_row("000201", "completed"),
        _historical_crashed_row(BAD_IDS[1], "crashed-no-exit", exit_code=None),
        _elsewhere_row("000202", "numeric"),
    ]
    _write_history(root, rows)
    return root, rows


def test_5_repair_dry_run_writes_nothing_and_apply_touches_only_the_crashed_rows(
        tmp_path: pathlib.Path) -> None:
    """⑤ 存量 repair：dry-run 零写盘，apply 只动待降行并回读，再跑 0 改动。"""
    root, before_rows = _world(tmp_path)
    before = _snapshot(root)

    # ---- dry-run：计划两条，盘上一个字节都不许动。
    code, plan = REP.run(root, apply=False, backup_dir=None)
    assert code == REP.EXIT_REQUIRES_ACTION, plan
    assert [item["experiment_id"] for item in plan["plan"]] == list(BAD_IDS), plan["plan"]
    assert _snapshot(root) == before, "dry-run 动了盘（计划里不许写任何东西）"
    # 计划要能直接读出"为什么"：点名 exit_code 与 result 的实际值。
    first = plan["plan"][0]
    assert first["exit_code"] == 1 and first["result"] == "inconclusive", first
    assert "exit_code=1" in first["why"] and "inconclusive" in first["why"], first["why"]
    assert "exit_code=None" in plan["plan"][1]["why"], plan["plan"][1]["why"]
    # 没有备份目录的 apply 是受控拒绝（不写盘）。
    refused_code, refused = REP.run(root, apply=True, backup_dir=None)
    assert refused_code == REP.EXIT_REQUIRES_ACTION, refused
    assert "backup-dir" in refused["note"], refused
    assert _snapshot(root) == before, "缺备份目录的 apply 动了盘"

    # ---- apply：备份 + 一笔事务 + 逐条回读。
    backup_dir = tmp_path / "backup"
    code, done = REP.run(root, apply=True, backup_dir=backup_dir)
    assert code == REP.EXIT_CLEAN, done
    assert done["readback"]["changed_ids"] == list(BAD_IDS), done["readback"]
    assert done["readback"]["validate_table"] == "OK", done["readback"]
    backup_bytes = (backup_dir / "experiments.json").read_bytes()
    assert backup_bytes == before["data/experiments.json"][0], "备份不是降档前那一份字节"

    after_rows = json.loads((root / "data" / "experiments.json").read_text(encoding="utf-8"))["rows"]
    by_id = {str(row.get("experiment_id")): row for row in after_rows}
    before_by_id = {str(row.get("experiment_id")): row for row in before_rows}
    changed = [eid for eid in before_by_id if by_id.get(eid) != before_by_id[eid]]
    assert changed == list(BAD_IDS), f"改动面超出计划：{changed}"
    for eid in BAD_IDS:
        row = by_id[eid]
        assert row["evidence_kind"] == "cross_check", row
        obs = row["observations"]
        assert obs["evidence_downgraded_from"] == "proof", obs.get("evidence_downgraded_from")
        assert "exit_code" in obs["evidence_downgraded_why"], obs["evidence_downgraded_why"]
        assert obs["evidence_downgraded_at"], obs
        # 结果与退出码本身不许被改写：降的是档位，不是那一趟的读数。
        assert row["result"] == "inconclusive", row
    # 那两条真的跑完 / 普通数值行一个字段都没动。
    for eid in ("000201", "000202"):
        assert by_id[eid] == before_by_id[eid], f"{eid} 被 repair 动了"
    # 写后整表能通过 schema（降档这一笔把表从"写不进去"救回可写）。
    S.validate_table("experiments", {"schema_version": S.SCHEMA_VERSION, "rows": after_rows})

    # ---- 再跑：0 改动，且盘上一个字节都不动。
    settled = _snapshot(root)
    code, again = REP.run(root, apply=True, backup_dir=tmp_path / "backup2")
    assert code == REP.EXIT_CLEAN, again
    assert again["planned"] == 0, again
    assert _snapshot(root) == settled, "第二次 apply 不做任何事，但盘变了"
    assert not (tmp_path / "backup2").exists(), "没有待降的行时不该建备份目录"


def test_5b_the_repair_keeps_an_empty_plan_clean_on_a_fresh_workspace(
        tmp_path: pathlib.Path) -> None:
    """⑤ 的负控：一条待降行都没有的工作区 ⇒ clean（0），不是"没查成"（2）。"""
    root = tmp_path / "ws"
    Store(root).init()
    _write_history(root, [_legit_row("000301", "completed")])
    code, result = REP.run(root, apply=False, backup_dir=None)
    assert code == REP.EXIT_CLEAN, result
    assert result["planned"] == 0, result
    # 表文件读不到 ⇒ unknown（2），绝不折成 0（走 CLI 那一层，三态由 main 给）。
    (root / "data" / "experiments.json").unlink()
    assert REP.main(["--root", str(root), "--json"]) == REP.EXIT_UNKNOWN


def test_5c_the_readback_rejects_a_write_that_missed_the_why_cell(
        monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
    """⑤ 反真空：只改档位、不写 `evidence_downgraded_why` 的"修复"必须被判红。"""
    root, _rows = _world(tmp_path)
    real = REP._downgraded_row

    def _no_why(row: dict, *, why: str, at: str) -> dict:
        out = real(row, why=why, at=at)
        out["observations"].pop(REP.WHY_KEY, None)
        return out

    monkeypatch.setattr(REP, "_downgraded_row", _no_why, raising=True)
    with pytest.raises(REP.UnknownError) as exc:
        REP.run(root, apply=True, backup_dir=tmp_path / "backup")
    assert REP.WHY_KEY in str(exc.value), str(exc.value)
