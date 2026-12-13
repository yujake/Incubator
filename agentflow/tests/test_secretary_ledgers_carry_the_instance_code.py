# -*- coding: utf-8 -*-
"""判据（成对）：判断面 / 档位行的实例码，以及读档位台账的那一条义务。

## 现场（取证报告 `temp/audit-hvls/REPORT.md` §5③，勿重查）

- `statements.created_by` 已改实例码，但盘上 5142 行全是角色名；
- 判断台账（`out/secretary/<角色>[-<实例>].jsonl`）与档位台账
  （`out/secretary/nontriviality.jsonl`）只有 `role` + `task_id`：4218 行档位里
  `task_id` 非空 13、实例码 0；
- `obligations.py` 里没有任何义务读这两本账 ⇒ 即便补上实例码也"无人收"。

## 判据表（每条都成对：绿的那一条要能指到被摘掉的那一步）

| # | 判据 | 反真空（红） |
|---|---|---|
| 1 | 判断台账新行带 `instance_code`（= 名册项出生号） | 5 |
| 2 | 档位台账新行带 `instance_code`，老行读成 `legacy` | 5 |
| 3 | 义务能开，且板项行指向正确的判档实例（实例名 + 在飞台账号） | 5 |
| 4 | 反真空：摘掉写侧的码 ⇒ 同一笔义务的收件人是空的（按角色地址） | —— |
| 5 | 页面的三个白名单 + `types.ts` 都放行 `task_id` / 实例码 | 6 |

边界：全部 `tmp_path` 工作区、零真实模型调用、不碰 `projects/`。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import obligations as OBL
from agentflow import secretary as SEC
from agentflow import store as ST
from agentflow import secretary_tier_ledger as TL
from agentflow.conductor import Conductor
from agentflow.secretary import Secretary
from agentflow.tools.conductor_tools import conductor_for
from agentflow.webui import readers as R

TS = "2026-12-10T10:00:00+08:00"
PARENT = "t-root"
SID = "000071"
REL = f"manuscripts/B/b-proof-{SID}.md"
REPO = pathlib.Path(__file__).resolve().parents[1]
TYPES_TS = REPO / "ui" / "src" / "types.ts"


# ---------------------------------------------------------------- 夹具
def _ws(tmp_path: pathlib.Path) -> ST.Store:
    st = ST.Store(tmp_path / "ws")
    st.init()
    conductor_for(st)
    return st


def _b_task(st: ST.Store, *, name: str = "B1", status: str = "running") -> str:
    """一个 B 实例：台账行 + 父名册登记（出生号 = 这一号）。返回台账号。"""
    cond = conductor_for(st)
    tid = Conductor._write_new_row(cond, {
        "task_id": "", "role": "B", "action": "", "called_by": "M",
        "parent_task_id": PARENT, "depth": 2, "input_key": f"@t:B:{name}:{status}",
        "status": status, "outcome": "ok" if status == "done" else None,
        "refusal_reason": None, "instance": name, "detail": "夹具",
        "error": None, "started_at": TS,
        "ended_at": TS if status == "done" else None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="probe:tier")
    if cond.roster_sink is None and cond.secretary is None:
        cond.roster_sink = SEC.Secretary("M", root=st.root, store=st,
                                         enable_model=False)
    reg = cond._register_roster(task_id=tid, role="B", owner=PARENT,
                                meta={"name": name, "brief": f"夹具：{name}",
                                      "task": "夹具：判一次档位"})
    assert str(reg.get("state") or "") == "written", reg
    return tid


def _secretary(st: ST.Store, *, code: str, name: str = "B1") -> Secretary:
    sec = Secretary("B", root=st.root, store=st, instance=name, enable_model=False)
    sec.bind_task(code, mark_alive=False)
    return sec


def _statement_row(st: ST.Store, *, created_by: str = "") -> None:
    """一行在册命题：只带这条义务要读的几格（不造整行 schema）。"""
    row = {"stmt_id": SID, "origin": "own_result", "kind": "theorem",
           "label": f"夹具命题 {SID}", "statement_full": "夹具命题",
           "statement_text": "夹具命题", "proof_text": "",
           "manuscripts": {"1": REL}, "derived_from": [],
           "evidence_kind": "heuristic", "status": "active",
           "quote_verified": None, "quote_reason": "夹具",
           "created_at": TS, "created_by": created_by, "bits": {}}
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)


def _dependency_row(st: ST.Store, *, sid: str = "000002") -> None:
    """一条依赖（判档之后才登记的 —— 这正是 `needs_rejudge` 的现场）。"""
    row = {"dep_id": "000001", "kind": "theorem", "source_stmt_id": sid,
           "used_by": f"stmt:{SID}", "path_group": 1, "label": "夹具依赖",
           "status": "closed"}
    with st.tx("dependencies", actor="test") as tx:
        tx.upsert("dependencies", row)


def _record_tier(sec: Secretary, *, level: int = 2) -> dict:
    return sec.record_nontriviality(
        {"nontriviality": level, "nontriviality_tri": "computed",
         "basis": "夹具：体量大"},
        stmt_id=SID, path_group=1, statement_full="夹具命题")


def _duty(st: ST.Store) -> dict:
    rows = [dict(r) for r in st.rows("tasks")
            if str(r.get("input_key") or "").startswith(OBL.TIER_PREFIX)]
    assert len(rows) == 1, [r.get("input_key") for r in st.rows("tasks")]
    return rows[0]


# ===================================================== 1 判断台账：写入带码
def test_1_the_decision_ledger_records_the_instance_code(tmp_path):
    st = _ws(tmp_path)
    code = _b_task(st)
    sec = _secretary(st, code=code)
    row = sec.note_decision(duty=1, decision="可派", reason="夹具样本")
    assert row.get("instance_code") == code, row
    assert row.get("instance_why") == "", row
    assert row.get("task_id") == code, row
    disk = json.loads(sec.decisions_path().read_text(encoding="utf-8").splitlines()[-1])
    assert disk["instance_code"] == code and disk["task_id"] == code, disk
    # 页面那一份真读数（evidence_chain → _IDENTITY_CELL_COLUMNS）也读得出码与三态。
    ev = R.evidence_chain(st.root, st)
    mine = [r for r in ev.get("secretary") or [] if r.get("decision") == "可派"]
    assert len(mine) == 1, ev.get("secretary")
    assert mine[0]["instance_code"] == code, mine[0]
    assert mine[0]["instance_code_tri"] == "recorded", mine[0]
    assert mine[0]["instance_code_word"] == code, mine[0]


# ===================================================== 2 档位台账：写入带码 / 老行 unknown
def test_2_the_tier_ledger_records_the_instance_code_and_old_rows_read_unknown(tmp_path):
    st = _ws(tmp_path)
    code = _b_task(st)
    sec = _secretary(st, code=code)
    _statement_row(st)                       # 让判档时的依赖指纹读得到那一行
    assert _record_tier(sec).get("recorded") is True
    rows = TL.nontriviality_rows(st.root, stmt_id=SID)["rows"]
    assert len(rows) == 1, rows
    assert rows[0]["instance_code"] == code, rows[0]
    gap = OBL.tier_judgement_gap(store=st, root=st.root, statement_id=SID)
    assert gap["checked"] is True and gap["instance_tri"] == "recorded", gap
    assert gap["instance_code"] == code and gap["instance"] == "B1", gap

    # 老行：2026-12-11 之前写的那一种（没有 instance_code 这一格）。
    path = TL.nontriviality_path(st.root)
    old = {"at": TS, "stmt_id": "000072", "statement_sha256": "0" * 64,
           "scale": "T0..T4", "nontriviality": 2, "label": "T2",
           "applicable": True, "path_group": 1, "role": "B", "task_id": ""}
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(old, ensure_ascii=False) + "\n")
    assert OBL._tier_row_identity(old)["tri"] == "legacy"
    # 页面那一侧：老行印「未记（老行）」，而不是空串。
    cells = R._code_cell_fields({"role": "B"}, "instance_code")
    assert cells["instance_code_tri"] == "legacy", cells
    assert cells["instance_code_word"] == R._CODE_WORD_LEGACY, cells


# ===================================================== 3 义务能开且指向正确实例
def test_3_the_obligation_opens_and_points_at_the_judging_instance(tmp_path):
    st = _ws(tmp_path)
    code = _b_task(st)
    sec = _secretary(st, code=code)
    _statement_row(st)
    assert _record_tier(sec).get("recorded") is True
    _dependency_row(st)                      # 判档之后依赖集变了 ⇒ 要重判
    gap = OBL.tier_judgement_gap(store=st, root=st.root, statement_id=SID)
    assert gap["gap"] is True and gap["kind"] == "needs_rejudge", gap
    got = OBL.ensure_tier_judgement(store=st, root=st.root, statement_id=SID)
    assert got["state"] == "opened", got
    item = _duty(st)
    assert str(item.get("instance") or "") == "B1", item
    assert str(item.get("parent_task_id") or "") == code, item
    assert str(item.get("input_key") or "") == OBL.tier_key(SID), item
    detail = str(item.get("detail") or "")
    assert "重判" in detail and SID in detail, detail


# ===================================================== 4 反真空：摘掉码 ⇒ 收件人空
def test_4_removing_the_code_makes_the_obligation_target_empty(tmp_path, monkeypatch):
    """反真空：写侧不再写实例码 ⇒ 同一笔义务的收件人是空的（按角色地址）。"""
    st = _ws(tmp_path)
    code = _b_task(st)
    monkeypatch.setattr(
        SEC.StatementMixin, "_writer_identity_cells",
        lambda self: {"checked": False, "instance_code": "",
                      "role_actor": f"secretary-{self.role}",
                      "why": "反真空：写侧不再写实例码"})
    sec = _secretary(st, code=code)
    _statement_row(st)
    assert _record_tier(sec).get("recorded") is True
    row = TL.nontriviality_rows(st.root, stmt_id=SID)["rows"][-1]
    assert row["instance_code"] == "", row
    assert "反真空" in str(row.get("instance_why") or ""), row
    _dependency_row(st)
    gap = OBL.tier_judgement_gap(store=st, root=st.root, statement_id=SID)
    assert gap["gap"] is True, gap
    assert gap["instance_tri"] == "not_recorded" and gap["instance_code"] == "", gap
    got = OBL.ensure_tier_judgement(store=st, root=st.root, statement_id=SID)
    assert got["state"] == "opened", got
    item = _duty(st)
    # 收件人两轴都空：不拿角色名 / 登记实例 / 台账号顶。
    assert str(item.get("instance") or "") == "", item
    assert str(item.get("parent_task_id") or "") == "", item
    assert code  # 实例码本身是存在的（空的是写侧那一格，不是夹具）


# ===================================================== 5 页面三处白名单 + types.ts
_PAGE_KEYS = ("task_id", "instance_code", "instance_code_tri", "instance_code_word")


def _missing_page_fields(evidence: dict, artifacts: dict, identity: dict) -> list[str]:
    """页面放行面的缺项（纯函数：负控能喂一份缺项的进去）。"""
    missing = [f"evidence.{k}" for k in _PAGE_KEYS if k not in tuple(evidence or ())]
    missing += [f"artifacts.{k}" for k in _PAGE_KEYS if k not in tuple(artifacts or ())]
    if str((identity or {}).get("secretary") or "") != "instance_code":
        missing.append("identity.secretary")
    return missing


def test_5_the_page_and_types_let_the_identity_cells_through():
    missing = _missing_page_fields(R._EVIDENCE_COMPACT_FIELDS["secretary"],
                                   R._ARTIFACTS_COMPACT_FIELDS["secretary"],
                                   R._IDENTITY_CELL_COLUMNS)
    assert missing == [], missing
    ts = TYPES_TS.read_text(encoding="utf-8")
    block = ts.split("export interface SecretaryDecision {", 1)[1].split("}", 1)[0]
    for name in ("task_id?", "instance_code:", "instance_why:",
                 "instance_code_tri:", "instance_code_word:"):
        assert name in block, (name, block)
    # 反真空：把两组白名单与身份表换成缺项的那一种 ⇒ 上面那条当场红。
    broke = _missing_page_fields({"role": "B"}, {"role": "B"}, {})
    assert broke and "instance_code" in " ".join(broke), broke


# ===================================================== 6 reconcile 接上了这一族
def test_6_reconcile_reads_the_tier_ledger(tmp_path):
    st = _ws(tmp_path)
    code = _b_task(st)
    _statement_row(st)
    assert _record_tier(_secretary(st, code=code)).get("recorded") is True
    _dependency_row(st)
    got = OBL.reconcile(store=st, root=st.root)
    assert got["checked"] is True, got
    assert "tier" in got, sorted(got)
    assert got["tier"]["checked"] is True, got["tier"]
    assert len(got["tier"]["opened"]) == 1, got["tier"]
    assert "新开 1 条" in str(got["tier"]["reason"]), got["tier"]["reason"]
    assert str(got["tier"]["opened"][0]), got["tier"]


if __name__ == "__main__":
    raise pytest.main([__file__, "-q"])
