# -*- coding: utf-8 -*-
"""B-OWED：签落 ⇒ B 的收录义务（可读）· 收录 ⇒ 义务按正文 sha 认行收口 ·
已签未收录 ⇒ B 自己的收工被拦。

## 现场（真机 `projects/paper-rewrite-2`，2026-12-01 18:54 → 12-02 01:35，$15.38）

收工时 `can_close=false`，头一条 blocker 是「6 条收录/重送义务还开着」。取证读数：

| 任务 | 键 | 板项状态 | 收件人 | 盘上的事实 |
|---|---|---|---|---|
| t-000344 | `v-resubmit@000017@a4f847da…` | `seen`（t-000311 第 18 步） | `b-reg-l1` | 000017 台账只有 1 行「有毛病」，从未重送 |
| t-000618 | `v-resubmit@000024@dc424d78…` | `seen`（t-000559 第 15 步） | `b-reg-mid` | 该实例 23:23:51 `failed` 之后再没起过 |
| t-000902 | `b-register@000001@c2924780…` | `seen`（t-000560 第 48 步） | `b-reg-diss` | 000010#p1 早在 20:16:14 就收录了 |
| t-000915/935/959 | `v-resubmit@000026@…` | `seen`（t-000910 第 15/23/34 步） | `b-reg-018` | 同一命题连打回 3 次，每次开出新 sha 的义务 |

t-000902 是"清账条件写错"的那一条：键里那个 `000001` 是稿号，而 `statements` 里也真有
一条 `stmt_id=000001` 的行 ⇒ 只给号时两个号段都命中 ⇒ `registration_gap` 判
`ambiguous` + `gap=True`（这一档本身是对的），而收工对账恰好只给号、不给稿路径
⇒ 这条义务永远清不掉。号会撞，正文 sha 不会。

## 判据（先红后绿；每条的"红端"都说明它量的是哪一个动作）

| # | 造什么 | 期望 |
|---|---|---|
| a | V 真入口签发（`statements` 无正文） | 签落那一刻板上就有 `b-register@<号>@<sha>`：`role=B` / `expects=work` / 收件地址可读 / 签发读数里 `wake` 有落点 |
| e | 反真空：把「签落 ⇒ 开义务」那一笔摘掉 | a 红（板上 0 条），而"还没入库"这个事实仍在（`gap=True`） |
| b | 稿号与在册命题号撞车，事实已收录，板项还开着 | `reconcile_registrations` 按正文 sha 认到那一行 ⇒ 板项 `done`；读数 `claim_source="proof_sha256"` |
| b′ | 反真空：把「按正文 sha 认稿」那一笔摘掉 | b 红（义务留在板上，`claim_source` 为空） |
| c | 已签未收录，B 的实例收工 | B 自己的 `_final_gate_reading` 受控拒（`b_registration_owed`）+ 逐条点名 |
| c′ | 反真空：只让 M 那侧报（把 B 这道门摘掉） | c 红（B 的收工变成放行） |
| d | 签在废止之后 / 签之后才废止 | 前者进 `sign_after_abandon`（缺陷，列交付风险）；后者进 `voided_after_sign`（合法作废，仍列风险） |
| f | 三态：`statements` 读不出来 | `checked=False`（不折成"已收录"）；对账记 `left`，B 的门照样挡 |
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import agent_loop as AL
from agentflow import closing as CL
from agentflow import conductor as CND
from agentflow import depsection as _DS
from agentflow import evidencebits as EB
from agentflow import obligations as OBL
from agentflow import secretary as SEC
from agentflow import statementabandon as SA
from agentflow import verifications as VR
from agentflow.agent_v import AgentV
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for

TS = "2026-12-02T00:36:11+08:00"
SID = "000001"        # 撞车的那一行（在册、没有正文）：号段之一
SID2 = "000010"       # 真正收录了这份稿的那一行：号段之二
MID = "000001"        # 稿号（与 SID 逐字相同 —— 真机就是这个形态）
REL = f"manuscripts/B/b-proof-{MID}.md"
FULL = "设 f 在 [0,1] 上连续；则 f 在该区间上一致连续。"
PROOF = ("1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
         "2. 第 1 步的 δ 只依赖 ε、不依赖点 ⇒ 按定义即一致连续。")
CLEAN_REPLY = json.dumps({"verdict": "成立", "why": "试了几种反例构造都失败，未发现问题。",
                          "findings": []}, ensure_ascii=False)


class _Call:
    ok = True
    problem = ""
    detail = ""
    text = ""
    model = "fake"
    prompt_version = "t"
    prompt_sha256 = "0" * 64


class _ReviewSeam:
    wired = True

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)

    def ask(self, prompt: str = "", **_kw) -> _Call:
        call = _Call()
        call.text = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return call


class _Seam:
    wired = True

    def __init__(self, answers: dict[str, list] | None = None) -> None:
        self.answers = {k: list(v) for k, v in (answers or {}).items()}

    def ask_json(self, prompt: str, *, system: str = "", task_id: str = "",
                 note: str = "") -> tuple[dict, _Call]:
        kind = note.split(":", 1)[-1]
        queue = self.answers.get(kind) or [{}]
        doc = queue.pop(0) if len(queue) > 1 else queue[0]
        return dict(doc), _Call()


def _axis(answer: str) -> dict:
    return {"checked": True, "decision": answer, "reason": "夹具：照规则判", "basis": ["夹具"]}


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    conductor_for(st)
    return st


def _manuscript(st: Store, sid: str, *, statement: str = FULL, proof: str = PROOF) -> str:
    rel = f"manuscripts/F/f-proof-{sid}.md"
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# F 的证明手稿\n\n"
                    f"- 计划：{sid} · 子目标：S3\n\n"
                    f"## 命题\n\n{statement}\n\n## 证明\n\n{proof}\n\n"
                    + _DS.render_dependency_section([]), encoding="utf-8")
    return rel


def _put(st: Store, sid: str = SID, *, proof_text: str = "", statement: str = FULL,
         proof: str = PROOF) -> dict:
    """一行在册命题：没有正文、`reviewed=false`（义务"还没清"的那一态）。"""
    row = {"stmt_id": sid, "origin": "own_result", "kind": "theorem",
           "label": f"探针命题 {sid}", "statement_full": statement,
           "statement_text": statement,
           "proof_text": proof_text, "evidence_kind": "heuristic", "status": "active",
           "quote_verified": None, "quote_reason": "夹具：还没有收录证明正文",
           "created_at": TS, "created_by": "secretary-B",
           "bits": EB.bits_of(proof=True, proof_process=proof, kind="theorem"),
           "proof_authors": ["F"]}
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)
    return row


def _agent_row(st: Store, *, role: str = "B", status: str = "running") -> str:
    from agentflow.conductor import Conductor

    cond = conductor_for(st)
    tid = Conductor._write_new_row(
        cond, {
            "task_id": "", "role": role, "action": "", "called_by": "M",
            "parent_task_id": "t-root", "depth": 2,
            "input_key": f"@t:{role}:{TS}:{status}", "status": status,
            "outcome": "ok" if status == "done" else None, "refusal_reason": None,
            "instance": f"{role}#1", "detail": "夹具", "error": None,
            "started_at": TS, "ended_at": TS if status == "done" else None,
            "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
        }, note="probe:agent")
    # 2026-12-10（实例级绝对编码）：真机里子代理由 `Conductor.summon` 的 [5b] 登记进父的
    # 名册，收工门读的「我名下」就是这个名册项自己的号（`first_task_id`）。夹具只写台账行
    # 会让这一趟「没有出生号」⇒ 门按『判不了』挡（`checked=False`）。这里走同一条漏斗。
    if cond.roster_sink is None and cond.secretary is None:
        cond.roster_sink = SEC.Secretary("M", root=st.root, store=st, enable_model=False)
    cond._register_roster(task_id=tid, role=role, owner="t-root",
                          meta={"brief": f"夹具：{role} 子代理", "task": "夹具：收录一份稿"})
    return tid


def _verify_v(st: Store, sid: str, *, proof: str = PROOF, manuscript: str | None = None) -> dict:
    """走 V 的真入口：一转 clean ⇒ 秘书发签 / 落块 / 开义务。"""
    sec = SEC.Secretary("V", root=st.root, store=st,
                        seam=_Seam({"v_reply_defect": [_axis(SEC.V_REPLY_CLEAN)],
                                    "sign_issuance": [_axis(SEC.SIGN_ISSUE)]}),
                        enable_model=True)
    agent = AgentV(st, workspace_root=st.root, llm=_ReviewSeam(CLEAN_REPLY), secretary=sec)
    rel = manuscript or _manuscript(st, sid, proof=proof)
    with CND.calling_as("t-v1", "V", parent_task_id="t-f1", parent_role="F"):
        return agent.verify_proof(sid, proof_text=proof, proof_manuscript=rel)


def _register_items(st: Store) -> list[dict]:
    return [dict(r) for r in st.rows("tasks")
            if str(r.get("input_key") or "").startswith(OBL.REGISTER_PREFIX)]


def _sign_row_of(st: Store, sid: str) -> dict:
    rows, problems = VR.list_verifications(st.root, statement_id=sid, limit=None)
    assert not problems, problems
    return dict(rows[-1])


def _open_duty(st: Store, *, label: str, sha: str) -> str:
    """在板上开一条「必须收录」义务（收件地址按角色：`instance` 空 ⇒ 角色 B 都能领）。"""
    return conductor_for(st).open_item(
        kind="notice", role="B", expects="work", action="notice",
        summary=f"待收录：{label}", called_by="obligations.sweep",
        parent_task_id=None, depth=1, input_key=OBL.register_key(label, sha))


# ============================================================ a / e：签落 ⇒ 义务

def test_a_a_landed_sign_leaves_a_readable_registration_duty(tmp_path):
    """a：签落那一刻 B 侧就有一条可读的收录义务（义务行 + 收件人 + 唤醒读数）。"""
    st = _ws(tmp_path)
    _put(st)
    owner = _agent_row(st)
    assert owner  # B 那一刻在飞（收件地址按角色落到角色 B 上）
    got = _verify_v(st, SID)
    assert got.get("checked") is True, got

    sha = str(_sign_row_of(st, SID)["proof_sha256"])
    items = _register_items(st)
    assert len(items) == 1, [r.get("input_key") for r in items]
    one = items[0]
    # ① 义务行：键尾是被签正文的 sha；这是一件"活"，不是"知道了"
    assert one["input_key"] == OBL.register_key(f"{SID}#p1", sha), one
    assert str(one.get("role")) == "B" and str(one.get("expects")) == "work", one
    assert str(one.get("item_state")) != "done", one
    assert sha in str(one.get("detail") or ""), one.get("detail")
    # ② 收件人：角色地址（`created_by` 是角色级 ⇒ 没有可判定的收件实例）
    assert str(one.get("instance") or "") == "", one
    assert [r["task_id"] for r in conductor_for(st).open_items_for("B", "B#1")] == [
        one["task_id"]], conductor_for(st).open_items_for("B", "B#1")
    # ③ 通知：签落那一笔自己的读数说"开了、并叫了"
    reg = ((got.get("sign_issuance") or {}).get("writeback") or {}).get("registration") or {}
    assert str(reg.get("state")) == "opened", reg
    assert str((reg.get("wake") or {}).get("state") or ""), reg
    # 而盘上确实还没收录（义务不是凭空开的）：判据唯一实现那句
    gap = OBL.registration_gap(store=st, root=st.root, label=f"{SID}#p1")
    assert gap["checked"] is True and gap["gap"] is True, gap


def test_e_anti_vacuum_without_the_sign_hook_the_duty_never_appears(tmp_path, monkeypatch):
    """e（反真空）：把「签落 ⇒ 开义务」那一笔摘掉 ⇒ a 红，而事实仍是"没收录"。"""
    st = _ws(tmp_path)
    _put(st)
    _agent_row(st)

    def _no_duty(**_kw):
        return {"checked": True, "state": "skipped", "key": "", "item_id": "",
                "reason": "反真空：签落 ⇒ 开义务那一笔被摘掉了"}

    monkeypatch.setattr(OBL, "ensure_registration", _no_duty)
    _verify_v(st, SID)
    assert _register_items(st) == [], [r.get("input_key") for r in _register_items(st)]
    # 事实这一端没变：稿上的签落成了，`statements` 那一行仍然没有正文
    rows, problems = VR.list_verifications(st.root, statement_id=SID, limit=None)
    assert rows and not problems, (rows, problems)
    gap = OBL.registration_gap(store=st, root=st.root, label=f"{SID}#p1",
                               proof_sha=str(rows[-1]["proof_sha256"]))
    assert gap["checked"] is True and gap["gap"] is True, gap


# ============================================================ b / b′：按正文 sha 收口

def _reviewed_bits(sha: str, *, sid: str = SID2, proof: str = PROOF) -> dict:
    """收录完成那一态的五元位：正文 + `reviewed=true` + V 的三态凭据（缺凭据会被 schema 拒）。"""
    return EB.bits_of(proof=True, proof_process=proof, kind="theorem", reviewed=True,
                      reviewed_by={"verifier": "V", "verification_id": "v-000001",
                                   "verdict": "成立",
                                   "evidence": f"verifications/{sid}.jsonl#v-000001",
                                   "proof_no": 1, "proof_sha256": sha})


def _collided_workspace(tmp_path: pathlib.Path) -> tuple[Store, str]:
    """t-000902 的形态：稿号与在册命题号撞车，事实已收录，板项还开着。

    - `statements:000001` 在册、没有正文（撞车的那一行；`by_id` 会命中它）；
    - `statements:000010` 的 `manuscript_id=000001`、`manuscripts={"1": 那份 B 稿}`、
      正文 + `reviewed=true`（真机 000010#p1 的形态）；
    - V 台账 `verifications/000010.jsonl` 有一行盖着那份正文的 sha（并记着稿路径）；
    - 板上开着 `b-register@000001@<sha>`（扫盘按稿名开的键）。
    """
    st = _ws(tmp_path)
    _put(st, SID)                                  # 撞车的那一行（无正文）
    sha = VR.text_sha(PROOF)
    # 真正的目标行：000010，manuscript_id 是稿号 000001
    row = _put(st, SID2)
    rel = REL
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# B 的证明稿\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n" + PROOF + "\n",
                    encoding="utf-8")
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", {
            **dict(row), "proof_text": PROOF, "proof_sha256": sha,
            "manuscript_id": MID, "manuscripts": {"1": rel},
            "bits": _reviewed_bits(sha), "status": "active"})
    # V 台账：那一行盖着这份正文（读侧只认 `proof_sha256` / `manuscript` 两格）
    ledger = pathlib.Path(st.root) / "verifications" / f"{SID2}.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(json.dumps({"verification_id": "v-000001", "at": TS,
                                  "stmt_id": SID2, "statement_id": SID2,
                                  "proof_no": 1, "proof_sha256": sha,
                                  "manuscript": rel, "verdict": "成立"},
                                 ensure_ascii=False) + "\n", encoding="utf-8")
    _open_duty(st, label=f"{MID}#p1", sha=sha)
    return st, sha


def test_b_the_duty_closes_when_the_row_is_recognised_by_the_body_sha(tmp_path):
    """b：只给号会撞车，而正文 sha 认得出那一行 ⇒ 对账把义务收口（板项 done）。"""
    st, sha = _collided_workspace(tmp_path)
    # 先钉"改前为什么清不掉"：只给号 ⇒ 两个号段都命中 ⇒ ambiguous + gap=True
    blind = OBL.registration_gap(store=st, label=f"{MID}#p1", proof_sha=sha)
    assert blind["matched_by"] == "ambiguous" and blind["gap"] is True, blind
    # 给了工作区根 ⇒ 按正文 sha 认稿，再按稿认行（唯一实现仍是 `_manuscript_owner_row`）
    got = OBL.registration_gap(store=st, root=st.root, label=f"{MID}#p1", proof_sha=sha)
    assert got["checked"] is True and got["gap"] is False, got
    assert got["claim_source"] == OBL.CLAIM_BY_SHA, got
    assert got["resolved_statement_id"] == SID2, got
    assert got["body"] is True and got["reviewed"] is True, got
    # 收工对账：这一条义务按证据收口（completed），不靠 ack
    out = OBL.reconcile_registrations(store=st, root=st.root)
    assert out["checked"] is True, out
    assert out["left"] == [], out
    assert [r for r in _register_items(st)
            if str(r.get("item_state") or "") != "done"] == [], _register_items(st)
    done = _register_items(st)
    assert len(done) == 1, done
    assert str(done[0].get("item_state")) == "done", done[0]
    assert str(done[0].get("item_close")) == "completed", done[0]


def test_b_prime_anti_vacuum_without_the_sha_claim_the_duty_stays_open(
        tmp_path, monkeypatch):
    """b′（反真空）：把「按正文 sha 认稿」摘掉 ⇒ b 红（义务留在板上）。"""
    st, sha = _collided_workspace(tmp_path)
    monkeypatch.setattr(OBL, "_manuscript_of_body_sha",
                        lambda **_kw: {"checked": True, "found": False, "manuscript": "",
                                       "stmt_id": "", "proof_no": None,
                                       "why": "反真空：按正文 sha 认稿那一格被摘掉了"})
    got = OBL.registration_gap(store=st, root=st.root, label=f"{MID}#p1", proof_sha=sha)
    assert got["gap"] is True and got["claim_source"] == "", got
    out = OBL.reconcile_registrations(store=st, root=st.root)
    assert out["closed"] == [], out
    assert [one["key"] for one in out["left"]], out


# ============================================================ c / c′：B 自己的收工门

class _Run:
    def __init__(self) -> None:
        self.notes: list[str] = []


class _Shell:
    """把 `AgentLoop._final_gate_reading` 挂到一个只有几格属性的壳上。

    取法与 `test_optalign_optimization_is_the_b_closing_blocker._Shell` 相同；差别是
    这里不额外挂 `b_owed_registration_reading` —— 那道门是模块级函数
    （`b_owed_registration_reading`），壳不需要替它实现任何东西。
    """

    max_final_refused = 3
    conductor = None

    def __init__(self, st: Store, *, role: str = "B", instance: str = "B#1") -> None:
        self.role = role
        self.my_task_id = "t-000001"
        self.store = st
        self.workspace_root = str(st.root)
        self.instance = instance

    def reading(self, run=None) -> dict:
        return AL.AgentLoop._final_gate_reading(self, run)

    def _v_wait_gate_reading(self) -> dict:
        return AL.AgentLoop._v_wait_gate_reading(self)

    def _b_optimization_gate_reading(self) -> dict:
        return AL.AgentLoop._b_optimization_gate_reading(self)


def _signed_but_unregistered(tmp_path: pathlib.Path) -> tuple[Store, str]:
    """已签未收录：`statements` 那一行没有正文，板上开着 role=B 的收录义务。"""
    st = _ws(tmp_path)
    _put(st, SID)
    _agent_row(st)
    _verify_v(st, SID)
    sha = str(_sign_row_of(st, SID)["proof_sha256"])
    assert [r["input_key"] for r in _register_items(st)] == [
        OBL.register_key(f"{SID}#p1", sha)]
    return st, sha


def test_c_b_cannot_finish_while_its_own_registration_duty_is_open(tmp_path):
    """c：已签未收录 ⇒ B 自己的收工被拦（不是只有 M 的收工门报），并逐条点名。"""
    st, sha = _signed_but_unregistered(tmp_path)
    item = _register_items(st)[0]
    run = _Run()
    gate = _Shell(st).reading(run)
    assert gate.get("applicable") is True and gate.get("complete") is False, gate
    assert gate.get("code") == AL.B_REGISTRATION_OWED_CODE, gate
    assert gate.get("checked") is True, gate
    why = str(gate.get("why") or "")
    assert str(item["task_id"]) in why, why
    assert f"{SID}#p1" in why and sha[:12] in why, why
    # 点名到动作（模型照它就能办）
    for needle in ("own.register_statement", "own.ingest_manuscript", "abandoned"):
        assert needle in why, (needle, why)
    # 读数常驻（形状稳定），且这一条被算成"欠着"而不是"已了结"
    reg = dict(gate.get("registration_owed") or {})
    assert [one["task_id"] for one in reg.get("owed") or []] == [item["task_id"]], reg
    assert reg.get("cleared") == [], reg
    assert any(str(item["task_id"]) in str(n) for n in run.notes), run.notes

    # 正控：盘上的事实了结之后同一道门放行（不是"只要板上有行就拦"）
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", {
            **dict(next(dict(r) for r in st.rows("statements") if r["stmt_id"] == SID)),
            "proof_text": PROOF, "proof_sha256": sha,
            "bits": _reviewed_bits(sha, sid=SID)})
    ok = _Shell(st).reading(_Run())
    assert ok.get("complete") is True, ok
    assert str(ok.get("code") or "") == "", ok


def test_c_prime_anti_vacuum_if_only_m_reports_b_walks_out(tmp_path, monkeypatch):
    """c′（反真空）：把 B 这道门摘掉（= 只在 M 那侧报）⇒ c 红（同一现场变成放行）。"""
    st, _sha = _signed_but_unregistered(tmp_path)
    monkeypatch.setattr(AL, "b_owed_registration_reading",
                        lambda _loop: {"applicable": False, "checked": True,
                                       "complete": True, "code": "", "why": "",
                                       "reason": "反真空：这道门只在 M 那一侧报",
                                       "owed": [], "cleared": [], "unknown": [],
                                       "open": 0, "role": "B", "instance": ""})
    gate = _Shell(st).reading(_Run())
    assert str(gate.get("code") or "") != AL.B_REGISTRATION_OWED_CODE, gate
    assert not (gate.get("applicable") and not gate.get("complete")), (
        "把 B 那道门摘掉之后同一现场变成放行 ⇒ c 量到的正是那一格", gate)


# ============================================================ d：签在废止之后

def _abandoned_workspace(tmp_path: pathlib.Path, *, abandon_at: str) -> tuple[Store, str]:
    st = _ws(tmp_path)
    sha = VR.text_sha(PROOF)
    row = _put(st, SID)
    rel = REL
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# B 的证明稿\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n" + PROOF + "\n",
                    encoding="utf-8")
    parsed = SA.abandon_marker(at=abandon_at, reason="这一条做不下去（夹具）")
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", {**dict(row), "status": "abandoned",
                                 "quote_reason": parsed})
    # 板项已作废（expired）：门的另一条出口是"作废了，而按盘上事实义务还在吗"
    item = conductor_for(st).open_item(
        kind="notice", role="B", expects="work", action="notice",
        summary="待收录", called_by="V", parent_task_id=None, depth=1,
        input_key=OBL.register_key(f"{MID}#p1", sha))
    conductor_for(st).close_item_by_evidence(item, close="expired",
                                            why="夹具：命题被明确放弃")
    return st, sha


@pytest.mark.parametrize("abandon_at,sign_at,bucket", [
    ("2026-12-01T20:00:00+08:00", "2026-12-01T20:15:09+08:00", "sign_after_abandon"),
    ("2026-12-01T21:00:00+08:00", "2026-12-01T20:15:09+08:00", "voided_after_sign"),
])
def test_d_sign_after_abandon_is_still_a_delivery_risk(
        tmp_path, monkeypatch, abandon_at, sign_at, bucket):
    """d：签在废止之后 ⇒ 缺陷（不是静默 expired）；签之后才废止 ⇒ 合法作废但仍列风险。"""
    st, _sha = _abandoned_workspace(tmp_path, abandon_at=abandon_at)
    # 只打桩"签盖在哪一刻"（签块的读法由 `vsigns` 自己的判据守）；其余全走真路径。
    monkeypatch.setattr(CL, "_sign_at_of_manuscript", lambda _root, _label: sign_at)
    vo = CL.v_sign_obligations_reading(st, ".")
    assert vo["checked"] is True, vo
    assert [e["task_id"] for e in vo[bucket]], vo
    other = "voided_after_sign" if bucket == "sign_after_abandon" else "sign_after_abandon"
    assert vo[other] == [], vo
    assert any(str(vo[bucket][0]["task_id"]) in str(x) for x in vo["delivery_risk"]), \
        vo["delivery_risk"]
    if bucket == "sign_after_abandon":
        assert vo["gate"]["state"] == "fail", vo["gate"]


# ============================================================ f：三态

class _BrokenStatements:
    """`tasks` 读得到、`statements` 读不出来（三态的那一端）。"""

    def __init__(self, store: Store) -> None:
        self._store = store
        self.root = store.root

    def rows(self, name: str):
        if name == "statements":
            raise RuntimeError("夹具：statements 读不出来")
        return self._store.rows(name)

    def __getattr__(self, name):
        return getattr(self._store, name)


def test_f_an_unreadable_duty_state_is_unknown_not_cleared(tmp_path):
    """f：义务状态读不到 ⇒ unknown（不折成清）：对账记 left，B 的门照样挡。"""
    st, sha = _signed_but_unregistered(tmp_path)
    broken = _BrokenStatements(st)
    gap = OBL.registration_gap(store=broken, root=st.root, label=f"{SID}#p1",
                               proof_sha=sha)
    assert gap["checked"] is False and gap["gap"] is None, gap
    out = OBL.reconcile_registrations(store=st, root=st.root)
    # 真 store 这一端能读 ⇒ 义务仍开着（正控：不是"查不成"折成了"清了"）
    assert [one["key"] for one in out["left"]], out
    assert out["closed"] == [], out
    # 门那一端：读不成 ⇒ 挡，且 `checked=False` 说得出"没查成"
    gate = AL.b_owed_registration_reading(_Shell(broken))
    assert gate.get("applicable") is True and gate.get("complete") is False, gate
    assert gate.get("checked") is False, gate
    assert str(gate.get("code") or "") == AL.B_REGISTRATION_OWED_CODE, gate
    assert "没查成" in str(gate.get("why") or ""), gate
