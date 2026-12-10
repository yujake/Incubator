# -*- coding: utf-8 -*-
"""判据：二阶段（逐个优化）不只挂在 `run_once` 上 —— 收录落成那一刻也算一拍。

## 缺陷现场（审计 `temp/audit-mabc/REPORT.md` §3.3 B-3，逐字读数）

    stage_two 自驱只挂在 run_once（stage_two.py:45-49），而 V 签后的自动唤醒是以
    "收录"任务、空动作叫 B（obligations.py:1730-1734）⇒ B 只做 register_statement 时
    不算 stage_two、不开优化稿（stage_two.py:12-16 自记：真机 run_once 19 /
    open_polish_copy 0）。

真机 `projects/lp-ball-15`：`own.run_once` 19 次、`own.register_statement` 19 次、
`own.open_polish_copy` 0 次 —— 最常见的自动唤醒路径（V 签 → `_wake_registrar` 以
"收录"任务叫 B）根本不经过 `run_once`，于是二阶段一次都没发生。

## 这一份钉什么

| # | 判据 | 反真空 |
|---|---|---|
| a | 正控：`ingest_manuscript(mode="register")` 收录成功 ⇒ 回执带 `stage_two`，`unwashed` 点名刚收录的那条命题，`opened` 里它真的被开出一份 `manuscripts/B/b-proof-*.md` | 改前：收录回执里没有 `stage_two`、盘上 0 份副本 |
| b | 三态：自驱被打桩成关 ⇒ 读数仍点名欠账（`unwashed` 非空）但一份稿都不开 —— "点名"不是"开稿" | —— |
| c | 反真空（钉现状为病）：让收录这一拍只做快录（`_stage_two_self_drive` 打桩成"查过、没有欠账"）⇒ 回执里的读数是空、盘上没有副本；同一个读法在 a 上必须非空 | 若 c 也绿（没算二阶段也开了稿），说明 a 的读数不是收录这一拍给的 |

零模型调用：开稿以外的写盘只发生在夹具（`write_proof_manuscript` 落一份 F 稿）。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402

from agentflow import conductor as CND  # noqa: E402
from agentflow import evidencebits as EB  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.agent_b.stage_two import _StageTwoSelfDrive  # noqa: E402
from agentflow.store import Store  # noqa: E402

from _proof_manuscript_fixture import write_proof_manuscript  # noqa: E402
from _same_statement_stub import wire_for_secretary  # noqa: E402

TASK_ID = "t-000001"
FULL = "命题（夹具）：对任意正整数 n≥3，弦长函数不是常值。"
OLD = "1. 原证明：由定义直接得到。\n2. 结论成立。"
NEW_FULL = "命题（夹具）：对任意正整数 n≥4，弦长函数取至少三个值。"
NEW_PROOF = "1. 先把假设写全：n≥4。\n2. 由定义得至少三个取值。\n3. 结论成立。"


def _ws(tmp_path: pathlib.Path) -> Store:
    """一条已在册、带证明、未优化的定理 + B 自己的任务行（收录落点的前置现场）。"""
    st = Store(tmp_path / "ws")
    st.init()
    (pathlib.Path(st.root) / "manuscripts" / "B").mkdir(parents=True, exist_ok=True)
    row = conftest.seed_statement_row(
        st, stmt_id="000000", kind="theorem", origin="own_result",
        statement_full=FULL, proof_text=OLD)
    bits = dict(row.get("bits") or {})
    ev = dict(bits.get("evidence") or {})
    ev[EB.OPTIMIZED_BY_PROOF_KEY] = {"1": False}
    ev["proof_source"] = "own"
    bits["evidence"] = ev
    with st.tx("statements", actor="test") as tx:
        cur = dict(next(r for r in st.rows("statements")
                        if str(r.get("stmt_id")) == "000000"))
        cur["bits"] = EB.normalize_raw(bits, origin="own_result", kind="theorem")
        tx.upsert("statements", cur)
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=TASK_ID, role="B", action="register_statement", called_by="user",
            status="running", input_key="B.register_statement",
            detail="夹具：B 被叫醒做收录（V 签后的自动唤醒形态）",
            started_at=conftest.TS).to_dict())
    return st


def _agent(st: Store) -> AgentB:
    return conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None, config={}))


def _copies(st: Store) -> list[str]:
    return sorted(p.name for p in
                  (pathlib.Path(st.root) / "manuscripts" / "B").glob("b-proof-*.md"))


def _ingest(st: Store) -> dict:
    """按手稿路径收录一条新命题（`mode=register`：B 最常见的自动唤醒那一趟）。"""
    rel = write_proof_manuscript(st.root, "000001", NEW_PROOF,
                                 statement_full=NEW_FULL, manuscript_id="000001")
    with CND.calling_as(TASK_ID, "B"):
        return _agent(st).ingest_manuscript(
            manuscript=rel, mode="register", cells=(), conflict="refuse",
            reason="夹具：V 签后的自动唤醒收录")


def _second_stage_reading(got: dict) -> list[str]:
    """这一笔收录有没有算二阶段、有没有真的开稿（空 = 做了）。"""
    st2 = dict((got or {}).get("stage_two") or {})
    gaps: list[str] = []
    if not st2:
        return ["收录回执里没有 stage_two —— 收录这一拍没算二阶段"]
    if st2.get("checked") is not True:
        gaps.append(f"stage_two 没查成：{st2.get('why')}")
    if not st2.get("unwashed"):
        gaps.append("stage_two.unwashed 没有点名任何一条（欠账清单是空的）")
    if not (st2.get("opened") or []):
        gaps.append("stage_two.opened 是空的 —— 没有开出任何优化稿")
    return gaps


@pytest.fixture(autouse=True)
def _relaxed_intake(monkeypatch: pytest.MonkeyPatch):
    """夹具前提：这份 F 稿还没有 V 签（本判据测的是收录落成之后的二阶段那一拍）。

    严格档（默认）下"没有签的证明正文"会被整笔拒在收录入口上 —— 那是另一条闸，
    本判据不测它。`strict` 档自己的判据在 `test_b_unsigned_proof_is_refused`。
    """
    monkeypatch.setenv("AGENTFLOW_UNSIGNED_PROOF_INTAKE", "relaxed")
    # 同一性那一问（"台账里有没有同一条"）要秘书；没有缝时它 fail-closed
    # （`same_statement_unjudged`），会把本判据量到另一条闸上。这里给"查过了、
    # 不是同一条"的离线替身 —— 检索面与两档判定仍走真实现。
    wire_for_secretary(monkeypatch)
    yield


# ============================================================ a 正控
def test_a_ingest_opens_the_polish_copy_and_says_so(tmp_path: pathlib.Path) -> None:
    """a：收录成功 ⇒ 回执带 `stage_two`、点名刚收录的命题、并当场开出优化稿。"""
    st = _ws(tmp_path)
    assert _copies(st) == [], "夹具前提：收录之前一份优化稿都不该有"

    got = _ingest(st)
    assert got.get("ok") is True, got
    new_id = str((got.get("register") or {}).get("stmt_id") or "")
    assert new_id, got

    stage_two = dict(got.get("stage_two") or {})
    assert stage_two.get("checked") is True, stage_two
    assert stage_two.get("enabled") is True, stage_two
    unwashed_ids = [str(one.get("stmt_id") or "") for one in (stage_two.get("unwashed") or [])]
    assert new_id in unwashed_ids, (new_id, unwashed_ids, stage_two)
    opened_ids = [str(one.get("stmt_id") or "") for one in (stage_two.get("opened") or [])
                  if one.get("ok")]
    assert new_id in opened_ids, (new_id, opened_ids, stage_two)

    # 动作那一半：盘上真的多出了 B 号副本（写盘只在 `open_polish_copy` 的四步里）。
    files = _copies(st)
    assert files, "回执说开了稿，盘上一份 b-proof-*.md 都没有 ⇒ 读数不是写盘给的"
    # 副本的来历记在 tasks.artifacts 上（幂等的唯一依据）。
    row = next(dict(r) for r in st.rows("tasks") if str(r.get("task_id")) == TASK_ID)
    assert any("kind=polish" in str(tok) for tok in (row.get("artifacts") or [])), \
        row.get("artifacts")


# ============================================================ b 三态：点名 ≠ 开稿
def test_b_stubbing_the_self_drive_still_names_the_debt(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：自驱打桩成关 ⇒ 欠账照常点名、一份稿都不开（"点名"不是"开稿"）。"""
    monkeypatch.setattr(_StageTwoSelfDrive, "_stage_two_self_drive_enabled",
                        staticmethod(lambda: False))
    st = _ws(tmp_path)
    got = _ingest(st)
    assert got.get("ok") is True, got
    stage_two = dict(got.get("stage_two") or {})
    assert stage_two.get("checked") is True, stage_two
    assert stage_two.get("enabled") is False, stage_two
    assert stage_two.get("unwashed"), "关掉的是动作，不是读数：欠账仍须逐条点名"
    assert stage_two.get("opened") == [], stage_two
    assert _copies(st) == [], "自驱被打桩成关之后仍然开了稿 ⇒ a 的读数不是这条自驱给的"


# ============================================================ c 反真空：钉现状为病
def test_c_an_ingest_without_the_second_stage_opens_nothing(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：收录这一拍若只做快录 ⇒ 读数里没有欠账、盘上也没有副本。

    这就是改前的形态（真机 19 / 19 / 0 的第三格）：同一份 `_second_stage_reading`
    在 a 上必须为空，在这里必须非空 —— 否则 a 的"开了稿"不是收录这一拍给的。
    """
    st = _ws(tmp_path)
    monkeypatch.setattr(
        _StageTwoSelfDrive, "_stage_two_self_drive",
        lambda self: {"checked": True, "enabled": True, "in_task": True,
                      "candidates": 0, "debt_count": 0, "debt": [],
                      "unwashed_count": 0, "unwashed": [], "opened": [],
                      "skipped_open": [], "skipped_no_draft": [], "refused": [],
                      "next_action": "", "why": "夹具：收录只做快录"})
    got = _ingest(st)
    assert got.get("ok") is True, got
    assert _second_stage_reading(got) != [], "没有二阶段那一拍却给出非空读数 ⇒ a 不是它给的"
    assert _copies(st) == [], "没有二阶段那一拍却开了稿 ⇒ c 证明不了任何事"
