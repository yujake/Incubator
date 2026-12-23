# -*- coding: utf-8 -*-
"""D 的猜想号判据：裸 6 位号必须带猜想语境；summon_many 双盲区（审计 D-1 / D-4）。

## 背景（2026-12-23 审计 lane 3，用户裁定 D-1 / D-4 为真缺陷）

D-1：`conjectures` / `statements` / `experiments` / `attack_plans` 的主键都形如
`000001`，裸 6 位号本身不可判。真机 triangle 的 4 次 `dispatch_names_a_conjecture_id`
拒绝里，按修复前的树重放仍有 2 次会被拒：
`（experiments 表 000001，…`、`现行 sha —— 000004 = …` / `['1253','000005']`。
现在判据要求「猜想语境」（`conj:` 前缀、`conj_id`/`conjecture_id`/`problem_key`
结构化字段、`猜想 000007` 之类的措辞）；其他表的裸号不算。

D-4：`summon_many` 有双盲区 ——
(a) 离线 `_dispatch_rows` 只认 `shape="summon"`，真机 D 的 `summon_many` 一条都
    不进 `d_dispatch_records`；
(b) 运行时 `_dispatch_policy_reading` 只把 `targets` 拆成事件，顶层 `why` /
    `notify.body` 里的 `conj:000007` 抓不到。
现在离线/在线都走 `dispatchpolicy._dispatch_rows` 这一份读法：`summon_many` 按
`targets` 展开，顶层 `why`/`notify` 并入每个 target 行的派活文本。

## 判据（每条都配反真空）

| 条 | 造什么 | 期望 |
|---|---|---|
| a | 4 次真机拒绝的原始 payload（`tests/fixtures/d_dispatch_real_rejections.json`）重放 | 0 violations，6 条派活行都在（2 次 summon_many 共 4 个 target） |
| b | 显式猜想语境（前缀/措辞/结构化字段） | 仍红，逐条点名 |
| c | 非猜想语境的裸号（`experiments 表 000001`、`stmt_id=...`、`计划 ...` 等） | 绿 |
| d | `summon_many` 顶层 `why` / `notify.body` 带 `conj:000007` | 离线记录在、离线/运行时都红 |
| e | 反真空：同一 `summon_many` 的 `targets[].brief` / `params` 带猜想语境 | 仍红（不是只看顶层） |
| f | 反真空：裸号不在 `conjectures` 台账里 | 绿（判据认的是台账） |
"""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import agent_loop as AL  # noqa: E402
from agentflow import dispatchpolicy as DP  # noqa: E402
from agentflow import sessions as SS  # noqa: E402
from agentflow.conductor import Conductor, LocalBackend  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402

CONJ = "000007"
OTHER = "000008"
FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "d_dispatch_real_rejections.json"
REAL = json.loads(FIXTURE.read_text(encoding="utf-8"))


def _conjecture_row(cid: str) -> dict:
    return {
        "conjecture_id": cid,
        "statement": f"猜想 {cid}：某个计数随 n 增长。",
        "form": "universal", "status": "proposed",
        "testable": {"parameters": {}, "criterion": "枚举到 n=6", "falsified_by": "反例"},
        "origin": "report:r-1", "created_by": "agent-D",
    }


def _ws(tmp_path: pathlib.Path, ids: tuple[str, ...] = (CONJ,)) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    with st.tx("conjectures", actor="agent-D") as tx:
        for cid in ids:
            tx.upsert("conjectures", _conjecture_row(cid))
    return st


def _append(st: Store, *, shape: str, payload: dict, index: int = 0,
            sid: str = "t-dispatch") -> None:
    SS.append(st.root, {
        "kind": "agent_step", "role": "D", "index": index, "shape": shape,
        "payload": payload,
    }, sid=sid)


def _dummy_loop(st: Store) -> "AL.AgentLoop":
    """只装 `_dispatch_policy_reading` 要读的三格（role/store/sid）。"""
    loop = object.__new__(AL.AgentLoop)
    loop.role = "D"
    loop.store = st
    loop.sid = "t-runtime"
    return loop


def _many(targets: list[dict], *, why: str = "方向由文本给", body: str = "派活留痕",
          summary: str = "派活") -> dict:
    return {"why": why, "notify": {"to": "M", "summary": summary, "body": body},
            "targets": targets}


# ============================================================ a：4 次真机拒绝重放
def test_a_four_real_rejections_are_green_and_all_kept(tmp_path: pathlib.Path) -> None:
    """a：真机 4 次误拒的原始 payload 重放 ⇒ 0 violations；summon_many 不再丢行。"""
    ids = tuple(REAL["conjecture_ids"])
    assert {"000001", "000004", "000005", "000006", "000007"} <= set(ids), ids
    raw = json.dumps([c["payload"] for c in REAL["cases"]], ensure_ascii=False)
    # 非真空：这些被旧规则命中的裸号确实还在文本里。
    assert "experiments 表 000001" in raw
    assert "000004 = 47e36acb" in raw
    assert "['1253','000005']" in raw
    st = _ws(tmp_path, ids)
    for case in REAL["cases"]:
        _append(st, shape=case["shape"], payload=case["payload"],
                index=int(case["index"]), sid="triangle-close")
    rec = DP.d_dispatch_records(st.root)
    assert rec.get("checked") is True, rec
    rows = rec.get("dispatches") or []
    # 2 条 summon_many（各 2 个 target）+ 2 条 summon = 6 行（旧实现只有 2 行 summon）。
    assert len(rows) == 6, [(r["shape"], r["role"], r["target_index"]) for r in rows]
    assert sorted(r["shape"] for r in rows) == ["summon", "summon", "summon_many",
                                                "summon_many", "summon_many", "summon_many"]
    got = DP.dispatch_text_problems(st.root)
    assert got.get("checked") is True, got
    assert got.get("dispatches") == 6, got
    assert got.get("violations") == [], got


def test_b_real_replay_is_not_vacuous_after_adding_conjecture_context(
        tmp_path: pathlib.Path) -> None:
    """a 的反真空：给同一条 summon_many 的 notify.body 加上 `conj:000007` ⇒ 必红。"""
    st = _ws(tmp_path, tuple(REAL["conjecture_ids"]))
    case = next(c for c in REAL["cases"] if c["shape"] == "summon_many")
    payload = json.loads(json.dumps(case["payload"], ensure_ascii=False))
    payload.setdefault("notify", {})["body"] = "请攻 conj:000007 这条"
    _append(st, shape="summon_many", payload=payload, index=int(case["index"]))
    got = DP.dispatch_text_problems(st.root)
    assert got.get("checked") is True, got
    hits = [v for v in (got.get("violations") or []) if v["conjecture_id"] == CONJ]
    assert hits, got
    assert all(v["token"] == f"conj:{CONJ}" for v in hits), hits
    assert {v["role"] for v in hits} == {"F"}, hits


# ============================================================ b：显式猜想语境仍红
@pytest.mark.parametrize("text, token", [
    (f"证明 conj:{CONJ}（零点检测器 / 两枚饱和见证）", f"conj:{CONJ}"),
    (f"请攻 conj：{CONJ} 这条", f"conj：{CONJ}"),
    (f"请攻 conj-{CONJ} 这条", f"conj-{CONJ}"),
    (f"请攻 conj {CONJ} 这条", f"conj {CONJ}"),
    (f"攻坚猜想 {CONJ}（D 登记）：把它的否定也写出来", CONJ),
    (f"证明 conjecture {CONJ}：D 让我攻这一条", CONJ),
    (f"conj_id={CONJ}", CONJ),
    (f"conjecture_id={CONJ}", CONJ),
    (f"conjecture_id: {CONJ}", CONJ),
    (f"把 {CONJ} 这条猜想证出来（必须做）", CONJ),
    (f"请攻 第{CONJ}号 猜想", CONJ),
    (f"{CONJ} 是一个猜想", CONJ),
])
def test_c_explicit_conjecture_context_is_still_caught(text: str, token: str) -> None:
    """b：前缀 / 措辞 / 键值形态都是猜想语境 ⇒ 仍点名（token 保留原文形态）。"""
    got = DP._id_hits(text, {CONJ})
    assert [h["conjecture_id"] for h in got] == [CONJ], (text, got)
    assert got[0]["token"] == token, (text, got)


@pytest.mark.parametrize("payload", [
    {"role": "F", "task": "沿计数增长方向找可判定命题", "brief": f"请攻 conj:{CONJ} 这条"},
    {"role": "F", "task": "沿计数增长方向找可判定命题",
     "params": {"problem": f"证明 conjecture {CONJ}"}},
    {"role": "F", "task": "沿计数增长方向找可判定命题",
     "params": {"problem": f"把 {CONJ} 这条猜想做出来"}},
    {"role": "F", "task": "沿计数增长方向找可判定命题",
     "params": {"conj_id": CONJ}},
    {"role": "F", "task": "沿计数增长方向找可判定命题",
     "params": {"conjecture_id": CONJ}},
    {"role": "F", "task": "沿计数增长方向找可判定命题",
     "params": {"conjecture_ids": [CONJ]}},
    {"role": "F", "task": "沿计数增长方向找可判定命题",
     "params": {"conj": CONJ}},
    {"role": "F", "task": "沿计数增长方向找可判定命题",
     "params": {"problem_key": CONJ}},
    # 结构化 id 字段跳过的是裸号；明写 `conj:` 前缀不能借 refs 之类键藏过去。
    {"role": "F", "task": "沿计数增长方向找可判定命题",
     "params": {"refs": [f"conj:{CONJ}"]}},
])
def test_d_structured_and_prose_conjecture_references_are_caught(
        tmp_path: pathlib.Path, payload: dict) -> None:
    """b（端到端）：D 派 F 的文本/结构化字段以猜想语境点名 ⇒ dispatch 违规。"""
    st = _ws(tmp_path)
    _append(st, shape="summon", payload=payload)
    got = DP.dispatch_text_problems(st.root)
    assert got.get("checked") is True, got
    assert [(v["kind"], v["conjecture_id"]) for v in (got.get("violations") or [])] \
        == [("dispatch", CONJ)], got


# ============================================================ c：非猜想语境的裸号绿
def test_e_non_conjecture_bare_numbers_are_not_naming(tmp_path: pathlib.Path) -> None:
    """c：其他表的裸号与 id 键（含真机原句）不算点名猜想。"""
    st = _ws(tmp_path, ("000001", "000004", "000005", "000006", "000007"))
    task = (
        "已知事实（现读）：exp:000001 行存在（experiments 表 000001，method=numeric）；"
        "现行 sha —— 000004 = 47e36acb…；第 92 行 000004 = ebf06e33…；"
        "报告里的数字 ['1253','000005'] 在 code/exp/exp-000001.py 里找不到对应循环；"
        "stmt_id=000007、stmt=000007、target_stmt=000007、ref=000007、path=000007、"
        "experiment_id=000007、exp=000007、task_id=000007；"
        "计划 000006（方向二）不再需要了；b-proof-000007.md 的依赖表待补。"
    )
    _append(st, shape="summon", payload={
        "role": "F", "task": task,
        "params": {"stmt_id": CONJ, "statement": "000001#p1",
                   "experiments": ["000004", "000006"],
                   "experiment_ids": ["000004"], "dep_stmt": "stmt:000007",
                   "cited_definition": "stmt:000007",
                   "verification_pointer": "verifications/000007.jsonl#v-000001",
                   "experiment_row": "exp:000007",
                   "proof_sha256": "26d3a2cf8591c8356a63f5d1a0a85a7b03124b5c6e284852c9d7f6dbf7deab0f"},
    })
    got = DP.dispatch_text_problems(st.root)
    assert got.get("checked") is True, got
    assert got.get("violations") == [], got


def test_f_bare_digits_without_conjecture_context_are_green_even_if_registered(
        tmp_path: pathlib.Path) -> None:
    """c（反真空）：同一个台账号，裸写 `000007` 不在猜想语境里 ⇒ 不判。"""
    st = _ws(tmp_path)
    _append(st, shape="summon", payload={
        "role": "F", "task": "核对 experiments 表 000007 那一行与 stmt_id=000007 的依赖",
    })
    got = DP.dispatch_text_problems(st.root)
    assert got.get("checked") is True, got
    assert got.get("violations") == [], got
    # 同一台账、同一号：带 `conj:` 就红（防「号不在台账」之类别的理由蒙混）。
    _append(st, shape="summon", index=1, payload={
        "role": "F", "task": f"请攻 conj:{CONJ} 这条",
    })
    red = DP.dispatch_text_problems(st.root)
    assert [v["conjecture_id"] for v in (red.get("violations") or [])] == [CONJ], red


# ============================================================ d：summon_many 离线读法
def test_g_offline_reader_keeps_summon_many_and_top_level_notify(
        tmp_path: pathlib.Path) -> None:
    """d：离线 `d_dispatch_records` 保留 summon_many 每个 target；顶层 notify/why 进文本。"""
    st = _ws(tmp_path)
    payload = _many([
        {"role": "F", "task": "沿计数增长方向找可证命题，先算小情形",
         "brief": "攻方向一", "params": {"problem": "方向一"}},
        {"role": "F", "task": "沿另一方向找可证命题", "brief": "攻方向二", "params": {}},
    ], why=f"依据 conj:{CONJ} 安排这一批", body=f"请攻 conj:{CONJ} 这条")
    _append(st, shape="summon_many", payload=payload, index=3)
    rec = DP.d_dispatch_records(st.root)
    assert rec.get("checked") is True, rec
    rows = rec.get("dispatches") or []
    assert len(rows) == 2, rows
    assert {r["shape"] for r in rows} == {"summon_many"}, rows
    assert [r["target_index"] for r in rows] == [0, 1], rows
    assert [r["role"] for r in rows] == ["F", "F"], rows
    assert "沿计数增长方向" in rows[0]["task"] and "沿另一方向" in rows[1]["task"], rows
    assert all(f"conj:{CONJ}" in r["text"] for r in rows), rows
    got = DP.dispatch_text_problems(st.root)
    assert got.get("checked") is True, got
    assert got.get("dispatches") == 2, got
    hits = got.get("violations") or []
    assert hits, got
    assert {v["conjecture_id"] for v in hits} == {CONJ}, hits
    assert {v["kind"] for v in hits} == {"dispatch"}, hits


def test_h_offline_summon_many_with_only_top_level_why_is_caught(
        tmp_path: pathlib.Path) -> None:
    """d：只有顶层 `why` 带 `conj:000007`（targets/notify 干净）⇒ 离线仍红。"""
    st = _ws(tmp_path)
    _append(st, shape="summon_many", payload=_many([
        {"role": "F", "task": "沿方向做", "brief": "方向", "params": {}},
    ], why=f"就 conj:{CONJ} 给方向", body="派活留痕"))
    got = DP.dispatch_text_problems(st.root)
    assert got.get("checked") is True, got
    assert [(v["conjecture_id"], v["role"]) for v in (got.get("violations") or [])] \
        == [(CONJ, "F")], got


def test_i_offline_summon_many_is_not_vacuous_with_benign_numbers(
        tmp_path: pathlib.Path) -> None:
    """d（反真空）：记录在 ≠ 一定红；targets 里的非猜想裸号仍是绿的。"""
    st = _ws(tmp_path, ("000001", "000004"))
    _append(st, shape="summon_many", payload=_many([
        {"role": "F", "task": "修 b-proof-000001（experiments 表 000001），参考现行 sha —— 000004",
         "brief": "修稿", "params": {"stmt_id": "000001", "experiments": ["000004"]}},
    ], why="两条 acceptance 待修义务各指一份手稿", body="收尾清账：修稿并重送 V"))
    rec = DP.d_dispatch_records(st.root)
    assert rec.get("checked") is True, rec
    assert len(rec.get("dispatches") or []) == 1, rec
    got = DP.dispatch_text_problems(st.root)
    assert got.get("checked") is True and got.get("dispatches") == 1, got
    assert got.get("violations") == [], got


# ============================================================ e：summon_many 运行时读法
@pytest.mark.parametrize("label, payload", [
    ("notify.body", _many([
        {"role": "F", "task": "沿方向做", "brief": "方向", "params": {}},
    ], body=f"请攻 conj:{CONJ} 这条")),
    ("top why", _many([
        {"role": "F", "task": "沿方向做", "brief": "方向", "params": {}},
    ], why=f"依据 conj:{CONJ} 安排这一批")),
    ("target brief", _many([
        {"role": "F", "task": "沿方向做", "brief": f"请攻 conj:{CONJ}", "params": {}},
    ])),
    ("target params", _many([
        {"role": "F", "task": "沿方向做", "brief": "方向",
         "params": {"problem": f"请攻 conj:{CONJ}"}},
    ])),
])
def test_j_runtime_reading_scans_summon_many_top_level_and_targets(
        tmp_path: pathlib.Path, label: str, payload: dict) -> None:
    """e：运行期 `_dispatch_policy_reading` 对 summon_many 的顶层与 target 都扫。"""
    st = _ws(tmp_path)
    got = _dummy_loop(st)._dispatch_policy_reading("summon_many", payload)
    assert got.get("checked") is True, (label, got)
    hits = [v for v in (got.get("violations") or []) if v["conjecture_id"] == CONJ]
    assert hits, (label, got)
    assert {v["role"] for v in hits} == {"F"}, (label, hits)
    assert got.get("dispatches") >= 1, (label, got)


def test_k_runtime_reading_of_summon_many_benign_is_green(
        tmp_path: pathlib.Path) -> None:
    """e（反真空）：同形的 summon_many 只写其他表的裸号/方向 ⇒ 运行期不红。"""
    st = _ws(tmp_path, ("000001", "000004"))
    payload = _many([
        {"role": "F", "task": "修 b-proof-000001（experiments 表 000001）并重送 V",
         "brief": "修稿", "params": {"stmt_id": "000001", "experiments": ["000004"]}},
    ], why="两条 acceptance 待修义务", body="收尾清账：修稿并重送 V")
    got = _dummy_loop(st)._dispatch_policy_reading("summon_many", payload)
    assert got.get("checked") is True, got
    assert got.get("violations") == [], got
    assert got.get("dispatches") == 1, got


def test_l_runtime_reading_of_summon_still_scans_whole_payload(
        tmp_path: pathlib.Path) -> None:
    """e：summon 形态（单件）不受影响：顶层 why 的猜想语境仍红。"""
    st = _ws(tmp_path)
    got = _dummy_loop(st)._dispatch_policy_reading("summon", {
        "role": "F", "task": "沿方向做", "why": f"依据 conj:{CONJ} 安排",
    })
    assert got.get("checked") is True, got
    assert [v["conjecture_id"] for v in (got.get("violations") or [])] == [CONJ], got


# ============================================================ e：真循环里的 summon_many 闸
class _Scripted:
    """照剧本回答的替身模型：每次取一条，取完重复最后一条。"""

    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None, **kw):
        self.prompts.append(prompt)
        text = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 10, "tokens_out": 10,
                                  "error_detail": "", "error_kind": ""})()


def _drive_many(tmp_path: pathlib.Path, *, payload: dict,
                ids: tuple[str, ...] = (CONJ,)) -> tuple[Store, dict]:
    """走真 `run_role("D", …)` 一步 `summon_many`；替身模型只回剧本。"""
    st = _ws(tmp_path, ids)
    gw = _Scripted([json.dumps(payload, ensure_ascii=False),
                    json.dumps({"final": "这一步试过了，见读数", "evidence": []},
                               ensure_ascii=False)])
    backend = AL.LlmBackend(inner=LocalBackend({}), loops={},
                            session_root=st.root, store=st, sid="t")
    cond = Conductor(st, policy=None, backend=backend)
    backend.conductor = cond
    reg = build_registry(store=st, conductor=cond).registry
    run = AL.run_role("D", "派活：把一个研究方向交给 F", store=st, registry=reg,
                      conductor=cond, gateway=gw, session_root=st.root, sid="t",
                      from_env=False, max_steps=3)
    step = next((s for s in run.steps if s.shape == "summon_many"), None)
    assert step is not None, [s.shape for s in run.steps]
    return st, dict(step.result)


@pytest.mark.parametrize("where", ["notify.body", "why"])
def test_n_end_to_end_summon_many_naming_conjecture_in_top_level_is_refused(
        tmp_path: pathlib.Path, where: str) -> None:
    """e（真循环）：顶层 notify.body / why 的 `conj:000007` ⇒ 这一步受控拒。"""
    payload = {"summon_many": {
        "targets": [{"role": "F", "task": "沿计数增长方向找可证命题，先算小情形"}],
        "why": f"依据 conj:{CONJ} 安排这一批" if where == "why" else "方向由文本给",
        "notify": {"to": "M", "body": f"请攻 conj:{CONJ} 这条" if where == "notify.body"
                   else "派活留痕"},
    }}
    st, got = _drive_many(tmp_path, payload=payload)
    assert got.get("ok") is False, (where, got)
    assert got.get("refused") == "dispatch_names_a_conjecture_id", (where, got)
    assert got.get("refusal_reason") == "invalid_params", (where, got)
    assert CONJ in str(got.get("detail") or ""), (where, got)
    pol = dict(got.get("dispatch_policy") or {})
    assert pol.get("checked") is True, (where, pol)
    assert [v["conjecture_id"] for v in (pol.get("violations") or [])] == [CONJ], (where, pol)
    assert [r for r in st.rows("tasks") if str(r.get("role") or "") == "F"] == [], (
        where, [r.get("task_id") for r in st.rows("tasks")])


def test_o_end_to_end_summon_many_with_non_conjecture_numbers_lands(
        tmp_path: pathlib.Path) -> None:
    """e（反真空）：同形 summon_many 只写 `experiments 表 000001` 等裸号 ⇒ 放行。"""
    payload = {"summon_many": {
        "targets": [{"role": "F", "task": "修 b-proof-000001（experiments 表 000001）并重送 V"}],
        "why": "两条 acceptance 待修义务各指一份手稿",
        "notify": {"to": "M", "body": "收尾清账：修稿并重送 V"},
    }}
    st, got = _drive_many(tmp_path, payload=payload, ids=("000001",))
    assert got.get("ok") is True, got
    assert got.get("refused") is None, got
    pol = dict(got.get("dispatch_policy") or {})
    assert pol.get("checked") is True and pol.get("violations") == [], pol
    assert [r for r in st.rows("tasks") if str(r.get("role") or "") == "F"], (
        "反真空：这一段本该真的派出 F，否则‘放行’只是没跑到")


# ============================================================ 反真空：判据读台账
def test_m_conjecture_context_for_an_unregistered_id_is_green(
        tmp_path: pathlib.Path) -> None:
    """反真空：同一段 `conj:000008` 文本，台账里没有 000008 ⇒ 不红。"""
    st = _ws(tmp_path, (CONJ,))
    _append(st, shape="summon", payload={
        "role": "F", "task": f"请攻 conj:{OTHER} 这条",
    })
    got = DP.dispatch_text_problems(st.root)
    assert got.get("checked") is True, got
    assert got.get("violations") == [], got
    assert got.get("conjectures") == [CONJ], got


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
