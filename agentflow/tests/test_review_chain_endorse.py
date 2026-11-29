# -*- coding: utf-8 -*-
"""R13 的最后一跳：E 的背书让收工门从"拦住"变成"放行"（离线，照剧本）。

## 为什么这一条比"再写一跳"值钱

R13 的整链要证明的是"这条线走得通"，而"走得通"最终要落到能不能交上 ——
收工门（§22）里最贵的那一条是 `load_bearing`：正文里 `evidence_kind="proof"` 的断言
必须有 T3 背书。所以这一组不满足于"E 写了一行实验"，而是断言：

1. 背书之前：门说 `load_bearing = fail`（承重结论缺 T3）；
2. 背书之后：同一份工作区，门说 `pass` —— 这一跳真的把门关上了；
3. 空口背书不算：E 想写一条 `evidence_kind="proof"` 而没有检查器原话 ⇒
   数据层当场拒（FC-22 的机械落地），门也不会因此变绿。

这三条合起来才是"E 的背书"这个动作的完整语义：它必须是一个能被验证器说的话撑住的产物。

## 2026-11-28（FIXCROSS ①）：夹具里"造 formal 实验行"那一步换成正路 `formal.record`

改前这组夹具用 `table.create(table="experiments", row={method="formal", …})` 造那一行 ——
那正是审计实测的野路形态（`temp/audit-cross/_runtime.json`：L 用通用写口落了
`experiment_id=500000`，`verifier_output="fake output"` 也照收）。2026-11-28 起
`table.tools.table_tools._formal_evidence_refusal` 把这条路堵死：`experiments` 的
`method="formal"` 行只经 `formal.record` 落（拒信码 `formal_evidence_via_record`，
判据 `tests/test_fixcross_c_l_table_formal_shared_partners.py`）。

于是夹具必须换路，而不是把门放宽：

| 改前 | 改后 | 为什么 |
|---|---|---|
| 剧本第一步喊 `table.create(experiments, method="formal")` | 夹具调 `formal.record`（L 的唯一写口，真跑检查器） | 通用写口是野路，`formal.record` 是正路；门一个字没动 |
| 那一行的号 = E 号段起点 `000000` | 那一行的号 = L 号段起点 `500000`（`schema.ID_SEGMENTS`） | 发号按角色分格（K13），formal 行归 L 那一段 |
| 断言只需 schema 校验通过 | 断言 `recorded is True` / `status == "verified"` / 检查器原话非空 | 正路会现跑检查器 ⇒ 这一行从此要真 Lean（本机 `_env/lean470`） |
| `table.create` 的野路没有判据 | 新增"野路仍被拒、零写入"的断言（同一份工作区） | 改这一条时顺手把门钉在它旁边（反真空） |

断言一条都没有删、也没有放宽：改的只是"那一行从哪来"与"它拿哪个号"，
`method == "formal"` / `evidence_kind == "proof"` / `verifier_output` 非空 /
门 fail → pass / 空口背书不落库 全部逐字保留。
"""
from __future__ import annotations

import json
import pathlib

from conftest import TS, sync_counters
from agentflow import closing as CL
from agentflow import conductor as CD
from agentflow import exhaustionreport as ER
from agentflow import schema as S
from agentflow.agent_loop import LlmBackend, run_role
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import table_tools as TT

LOOPS: dict[tuple[str, str], dict] = {("E", "run_experiment"): {}}

#: 被形式化的那条命题（`formal.record` 的绑定对象必须是台账里一条有正文的命题）。
CLAIM = "Theorem 1.5 的形式化"
#: 命题台账里那一行的编号（`formal.record(statement_id=…)` 按它读正文）。
STMT_ID = "000001"
#: 盘上那份 Lean 源码：一条真定理（`rfl` 收尾，`#print axioms` 会说不依赖公理）。
LEAN_REL = "code/formal/thm_1_5.lean"
DECL_SHORT = "thm_1_5"
LEAN_SOURCE = (
    "import Init.Data.Nat.Basic\n"
    "\n"
    "namespace Thm15\n"
    "\n"
    "theorem thm_1_5 (n : Nat) : n + 0 = n := by\n"
    "  rfl\n"
    "\n"
    "end Thm15\n"
)

#: 这一条实验的号：`formal.record` 是 L 的写口，而 `experiment` 这一类号按角色分格
#: （`schema.ID_SEGMENTS`：E 拿 0 起的那半段、L 拿 500000 起的那半段，K13）。
#: 所以本工作区里第一条 formal 行的号是 L 那一段的起点。不写死字面量：
#: 与发号器读同一份号段表 ⇒ 号段若再拆，这里跟着走（文档里那条引用的就是它）。
T3_EXPERIMENT_ID = S.format_id(S.ID_SEGMENTS["experiment"]["L"])

#: 改前夹具造那一行用的载荷（原样留着，现在只用来做负控：通用写口必须拒它）。
#: 形状与 `temp/audit-cross/_runtime.json` 的伪造形态同一个口径。
_T3_ROW_BY_THE_GENERIC_MOUTH: dict = {
    "claim": CLAIM, "claim_key": "thm:1.5",
    "method": "formal", "evidence_kind": "proof", "result": "supports",
    "negation_kind": "not_proved", "code_path": LEAN_REL,
    "code_hash": "deadbeefdeadbeef", "exit_code": 0,
    "verifier_output": "'thm_1_5' does not depend on any axioms",
    "verifier_subject_key": "thm:1.5", "created_at": TS,
}


class _Scripted:
    """照剧本回答的替身模型。"""

    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None, **kw):
        """记下这一问，回剧本里的下一条。"""
        self.prompts.append(prompt)
        text = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 10, "tokens_out": 10,
                                  "error_detail": "", "error_kind": ""})()


def _lean_on(monkeypatch) -> None:
    """打开 Lean 开关并把检查器指到本机那一版；同时清掉两处读数缓存。

    为什么这一段在 `formal.record` 走正路之后才需要：正路会现跑检查器
    （`agent_l.record` 第 3 步），没有可用的 lean 就落 `status="unknown"`、
    `evidence_kind="heuristic"` —— 那正是"空口背书不许当 T3"要拦的形态，
    本组的正控也就无从成立。取路径的口径与 `tests/conftest.py::lean_path()` 同源
    （`AGENTFLOW_LEAN_BIN` 优先、没设才退回本机那一版），不另抄绝对路径。
    """
    from agentflow import agent_prompts as AP
    from agentflow import leantoolchain as LT
    from conftest import lean_path

    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")
    lean = lean_path()
    if lean.is_file():
        monkeypatch.setenv("AGENTFLOW_LEAN_BIN", str(lean))
    LT.reset_reading_cache()
    AP.reset_toolchain_readings()


def _world(tmp_path: pathlib.Path, replies: list[str]):
    """一个"承重结论缺 T3"的工作区 + 一个能收工的 E 循环。

    与改前的差别只有一处：台账里多了一条命题行（`formal.record` 必须绑定到它）。
    `documents` 那条承重断言引用的 `exp:<号>` 就是 :data:`T3_EXPERIMENT_ID` ——
    这与"那一行真的落在哪个号上"是否一致，由下面那条 `experiment_id` 断言现核。
    """
    st = Store(tmp_path / "ws")
    st.init()
    doc = S.Document(doc_id="0001", kind="paper", title="未发表的论文", status="in_review",
                     claims=[{"claim_id": "c1", "text": "已证明定理 1.5",
                              # 举证的那一条是 L 号段的起点（见 `T3_EXPERIMENT_ID`）——
                              # 这一行与 `formal.record` 落库后拿到的号必须同一个。
                              "citations": [f"exp:{T3_EXPERIMENT_ID}"], "evidence_kind": "proof",
                              "section": "§2"}], created_at=TS)
    doc.validate()
    with st.tx("documents", actor="test") as tx:
        tx.upsert("documents", doc.to_dict())
    # ---- 台账里那条命题：`formal.record` 读正文、按号绑定（没有它就只能拒）----
    # 夹具用 `store.tx("statements")` 直写（B 的登记正路 `own.register_statement`
    # 在 `test_review_chain_hop.py` / `test_review_chain_loop.py` 已经各有一条判据）；
    # 这里要的只是"一条有正文的命题"，不是再测一遍 B 的入口。
    with st.tx("statements", actor="agent-B") as tx:
        tx.upsert("statements", {
            "stmt_id": STMT_ID, "statement": CLAIM, "statement_full": CLAIM,
            "proof_text": "证明：对任意自然数 n，n + 0 = n 由 rfl 即得。",
            "evidence_kind": "heuristic", "status": "active", "origin": "own_result",
            "quote_reason": "自产命题（这一组判据不涉及外部原文）",
        }, note="probe:statement")
    sync_counters(st)
    gw = _Scripted(replies)
    inner = LocalBackend({})
    backend = LlmBackend(inner=inner, loops=LOOPS, session_root=st.root,
                         seam_factory=lambda role: LlmSeam(role=role, session_root=st.root,
                                                           gateway=gw, price=(0.0, 0.0), sid="t"),
                         max_steps=4, store=st, sid="t")
    cond = Conductor(st, policy=None, backend=backend)
    backend.conductor = cond
    built = build_registry(store=st, conductor=cond, workspace_root=str(st.root))
    backend.registry = built.registry
    return st, cond, built.registry, gw


def _gate(st: Store) -> str:
    """只跑承重那一条（其余四条与这一跳无关）。"""
    return CL.check_closing(st, checks=("load_bearing",)).status["load_bearing"]


def _endorse_formally(st: Store, reg) -> dict:
    """正路：写那份 `.lean`，再经 `formal.record`（L 的唯一写口）落一行 formal 实验。

    为什么必须是它而不是 `table.create`：`experiments` 的 `method="formal"` 是
    "机器核验的证明证据"，它的全部价值来自"那句话是检查器说的"——
    `formal.record` 会现跑检查器、对账 `code_hash` / 检查器原话、并由调用者身份盖
    `created_by`；通用写口三件都不做（详见 `table_tools._formal_evidence_refusal`
    的 docstring 与 `temp/audit-cross/_runtime.json` 的实测）。

    返回 `formal.record` 的 data（键集合见 `agent_l/record.py::_RECORD_KEYS`）。
    """
    target = pathlib.Path(st.root) / LEAN_REL
    target.parent.mkdir(parents=True, exist_ok=True)
    # `newline=""`：落盘字节就是源码字节（仓库 R012：写文件显式给 LF）。
    target.write_text(LEAN_SOURCE, encoding="utf-8", newline="")
    got = reg.call("formal.record", role="L", statement_id=STMT_ID, code_path=LEAN_REL,
                   declaration_name=DECL_SHORT)
    assert got.ok, ("`formal.record` 这次调用本身不成立（不是受控拒绝）：", got.error)
    return dict(got.data or {})


def _recorded_row(st: Store) -> dict:
    """刚才 `formal.record` 落下的那一行（工作区里应当只有它）。"""
    rows = st.rows("experiments")
    assert len(rows) == 1, rows
    return dict(rows[0])


def _write_e_num_report(st: Store) -> str:
    """给这一条实验补一份 `e-num` 稿（族 `e-num`，无签，正常）。

    ## 为什么夹具必须补稿（改前缺的就是它）

    2026-11-11 业主裁定「按签拦收工」之后，E 的收工门有两条判据
    （`agent_loop._sign_gate_e`）：① `e-proof` 稿要有现行的 V 签；② 每一条没被撤销的
    实验都要有一份 E 稿（缺稿时门逐字写「这一条实验没有落任何 E 稿（`e-num` /
    `e-proof`）⇒ 普通数值实验也必须有稿」）。这一条用例原先只造了一条实验行、
    一份稿都没落 ⇒ 门按第 ② 条拒得对（`stop_reason="final_refused"`）。

    族为什么是 `e-num` 而不是 `e-proof`：`e-proof` 要 V 签（`manuscriptfamily.needs_sign`
    为真），而 `e-num` 这一族本来就不需要签（`needs_sign("e-num") == False`，业主
    2026-11-08）。补稿解决的是「有没有稿」，不是「签没签」—— 后者一个字没动。

    稿由框架自己的渲染口 `compose_numeric_manuscript` 拼（不手写正文），稿头
    `- 实验号：exp:<号>` 正是 `find_manuscript_relpath(family="e-num")` 把稿钉回
    这条实验的唯一依据；所以"这份稿对得上那条 T3 实验"也是一条可核的读数。

    ## 2026-11-28：读数从"那一行"现读，不再从模块常量抄

    改前这里读的是 `_T3_ROW`（夹具自己写死的一份形状）；那一行现在由 `formal.record`
    落，`claim` / `claim_key` / `exit_code` / `result` 都由它现算（`claim_key` 是
    `stmt:<号>`，不再是 `thm:1.5`）。再抄一份常量就等于把"稿写的是哪条实验"
    变成第二个答案，所以这里一律从刚落下的那一行读。
    """
    row = _recorded_row(st)
    eid = str(row.get("experiment_id") or "")
    rel = f"{ER.NUMERIC_DIR}/e-num-{eid}.md"
    text = ER.compose_numeric_manuscript(
        experiment_id=eid, claim=str(row.get("claim") or ""),
        claim_key=str(row.get("claim_key") or ""),
        method=str(row.get("method") or ""), params={}, observations={},
        result=str(row.get("result") or ""), exit_code=row.get("exit_code"),
        evidence_kind=str(row.get("evidence_kind") or ""))
    target = pathlib.Path(st.root) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="")
    return rel


def test_the_gate_blocks_before_e_endorses(tmp_path):
    """起手：正文里那条 proof 级断言没有 T3 背书 ⇒ 门拦。"""
    st, _cond, _reg, _gw = _world(tmp_path, [json.dumps({"final": "noop"})])
    assert _gate(st) == "fail", CL.check_closing(st, checks=("load_bearing",)).to_dict()


def test_e_endorsement_turns_the_gate_green(tmp_path, monkeypatch):
    """这一跳的意义：那条 T3 实验真的落下之后，同一份工作区的门从 fail 变 pass。

    改后这条用例的两端由两次真调构成（顺序就是产品里的顺序）：
    ① 野路 `table.create(method="formal")` 受控拒、零写入；
    ② 正路 `formal.record` 真跑检查器、落一行 formal/proof ⇒ 门 pass；
    ③ E 补稿后收工不再被拒（`final_refused_beats == 0`），门仍是 pass。

    读数的归因因此是钉死的：门变绿的那一次调用就是 ②，不是"跑了趟 E"。
    """
    _lean_on(monkeypatch)
    replies = [
        json.dumps({"final": "已给出 T3 背书", "evidence": [f"exp:{T3_EXPERIMENT_ID}"],
                    "notify": {"to": "M", "summary": "收工：见 final",
                               "body": "## 结论\n见 final。\n## 依据\n（见这一趟的步骤）\n"}},
                   ensure_ascii=False),
    ]
    st, cond, reg, gw = _world(tmp_path, replies)
    assert _gate(st) == "fail"

    # ---- ① 野路：改前夹具走的就是它 —— 现在必须受控拒，且一个号都不烧
    #      （与 `tests/test_fixcross_c_l_table_formal_shared_partners.py` 的 a 同一道闸；
    #      放在这里是因为"这一条夹具为什么换路"要能被这条用例自己复算）
    #      身份必须显式挂上：`experiments` 是行级归属表，没有台账号/实例时
    #      `rowscope.create_refusal` 会先以 `row_owner_unknown` 拒掉（那是"不知道是谁"，
    #      与"不许造 formal 行"是两道不同的闸；要让这道闸说话就得给它一个身份）。
    with CD.calling_as("t-000001", "E"):
        forged = reg.call("table.create", role="E", table="experiments",
                          row=dict(_T3_ROW_BY_THE_GENERIC_MOUTH))
    assert forged.ok is False, ("通用写口还能造 formal 行 ⇒ 这条夹具换路的理由不成立",
                                forged.data)
    assert "formal.record" in str(forged.error), (
        "拒信没有点名唯一写口 —— 模型只会换个写法重试", forged.error)
    assert st.rows("experiments") == [], "被拒的那一笔仍然落了行"

    # ---- ② 正路：`formal.record` 现跑检查器、落一行 formal 实验
    endorsed = _endorse_formally(st, reg)
    assert endorsed["recorded"] is True, endorsed
    assert endorsed["status"] == "verified", ("本机要有一台可用的 lean（口径见 `_lean_on`）；"
                                              "它说 unknown ⇒ 这一条没有 T3 可评", endorsed)
    assert str(endorsed["verifier_output"]).strip(), endorsed
    assert str(endorsed["experiment_id"]) == T3_EXPERIMENT_ID, endorsed
    # 门真的被这一行关上了（同一个工作区、同一个判据、就在这次调用之后）
    assert _gate(st) == "pass", CL.check_closing(st, checks=("load_bearing",)).to_dict()

    # ---- ③ E 补稿 → 收工（按签收工门：每一条未撤销的实验都要有 E 稿）
    report = _write_e_num_report(st)
    assert report == f"manuscripts/E/e-num-{T3_EXPERIMENT_ID}.md", report
    found = ER.find_manuscript_relpath(st.root, T3_EXPERIMENT_ID, family="e-num")
    assert found.get("found") is True and found.get("path") == report, found
    run = run_role("E", "给定理 1.5 的形式化做背书", store=st, registry=reg, conductor=cond,
                   seam=LlmSeam(role="E", session_root=st.root, gateway=gw, price=(0.0, 0.0),
                                sid="t"),
                   workspace_root=str(st.root), sid="t", from_env=False, max_steps=4)
    assert run.stop_reason == "final", run.to_dict()
    assert run.final_refused_beats == 0, "有稿 ⇒ 收工门那一格一次都不该拒"
    rows = st.rows("experiments")
    assert len(rows) == 1, rows
    got = rows[0]
    assert got["method"] == "formal" and got["evidence_kind"] == "proof", got
    assert got["verifier_output"].strip(), got
    assert str(got["experiment_id"]) == T3_EXPERIMENT_ID, got
    # 门真的被这一跳关上了（断言的是同一个工作区、同一个判据）
    assert _gate(st) == "pass", CL.check_closing(st, checks=("load_bearing",)).to_dict()


def test_finishing_without_an_e_report_is_refused(tmp_path, monkeypatch):
    """反真空：同一条背书，没有 E 稿时收工被拒（普通数值实验也要有稿）。

    这条与上面那条正控只差一个 `manuscripts/E/e-num-<号>.md`，于是"门是不是真的在看稿"
    不再靠自觉：摘掉稿子，门必须当场红。它钉的是新收工门（2026-11-11 业主裁定
    「按签拦收工」）对 E 的第二条判据 —— 每一条没被撤销的实验都要有一份 E 稿
    （`e-num` / `e-proof`），普通数值实验也不能空着收工。

    2026-11-28：那一行同样改由 `formal.record` 造（与正控同一条正路）。注意
    正控与这条反真空的差别仍然只有"那一份稿"这一个前提：两次都先落 formal 行，
    这条不写稿 ⇒ 收工必须被拒。
    """
    _lean_on(monkeypatch)
    replies = [
        json.dumps({"final": "已给出 T3 背书", "evidence": [f"exp:{T3_EXPERIMENT_ID}"],
                    "notify": {"to": "M", "summary": "收工：见 final",
                               "body": "## 结论\n见 final。\n## 依据\n（见这一趟的步骤）\n"}},
                   ensure_ascii=False),
    ]
    st, cond, reg, gw = _world(tmp_path, replies)
    assert _gate(st) == "fail"
    endorsed = _endorse_formally(st, reg)
    assert endorsed["recorded"] is True, endorsed
    assert not list((pathlib.Path(st.root) / "work" / "E").glob("e-*.md")), \
        "夹具前提：这一趟一份 E 稿都没有"
    run = run_role("E", "给定理 1.5 的形式化做背书", store=st, registry=reg, conductor=cond,
                   seam=LlmSeam(role="E", session_root=st.root, gateway=gw, price=(0.0, 0.0),
                                sid="t"),
                   workspace_root=str(st.root), sid="t", from_env=False, max_steps=4)
    assert run.stop_reason == "final_refused", run.to_dict()
    assert run.final == "", "被拒的收工不记 final"
    assert run.final_refused_beats >= 1, run.final_refused_beats
    assert any("没有落任何 E 稿" in n for n in run.notes), run.notes
    assert any(f"manuscripts/E/e-num-{T3_EXPERIMENT_ID}.md" in n for n in run.notes), run.notes
    rows = st.rows("experiments")
    assert len(rows) == 1 and str(rows[0]["experiment_id"]) == T3_EXPERIMENT_ID, rows
    # 背书本身是成立的（`load_bearing` 已绿）—— 拦它的是"没有稿"，不是"没背书"
    assert _gate(st) == "pass", CL.check_closing(st, checks=("load_bearing",)).to_dict()


def test_an_endorsement_without_the_checker_output_is_refused(tmp_path):
    """反真空：空口背书写不进去（`evidence_kind="proof"` 必须有检查器原话）。

    这一条挡的是"E 说它证明了"这类产物：数据层不让它落库，
    所以门也不可能因为一句空话变绿 —— 三态纪律在这里是结构性的，不靠自觉。

    ## 2026-11-28：这道负控的第一道闸换了，判据不换

    改前拦这一笔的是 schema 的 `Experiment.validate()`（"`evidence_kind='proof'` 时
    必须给出 `verifier_output`"）；改后 `table.create(experiments, method="formal")`
    在更前面就被 `_formal_evidence_refusal` 拒掉（理由码
    `formal_evidence_via_record`）—— 如果这里只断言"一行都没落"，它会因为别的原因
    变绿（真空绿）。所以这里把两件事分开钉住：
    ① 野路被拒的原因码必须是那道"formal 只经 `formal.record`"的闸；
    ② schema 那条"空口 proof 不成立"的校验仍然在（直接喂 `Experiment` 现核），
       它不会因为通用写口被封而失效。
    """
    st, cond, reg, gw = _world(tmp_path, [json.dumps({"final": "写不进去就如实说",
                                                      "evidence": []},
                                                     ensure_ascii=False)])
    bad = dict(_T3_ROW_BY_THE_GENERIC_MOUTH)
    bad["verifier_output"] = ""
    with CD.calling_as("t-000001", "E"):
        got = reg.call("table.create", role="E", table="experiments", row=bad)
    assert got.ok is False, ("空口背书经通用写口落库了", got.data)
    # ① 拒它的必须是那道闸（不是"恰好被别的东西拦下"⇒ 真空绿）
    assert (got.meta or {}).get("kind") == TT.FORMAL_EVIDENCE_VIA_RECORD, got.meta
    assert st.rows("experiments") == [], "空口背书不许落库"
    # ② 数据层那条"没有检查器原话就不许主张 proof"仍在（不随通用写口封死而失效）
    naked = S.Experiment(
        experiment_id=T3_EXPERIMENT_ID, claim=CLAIM, claim_key=f"stmt:{STMT_ID}",
        method="formal", evidence_kind="proof", result="supports",
        negation_kind="not_proved", code_path=LEAN_REL, code_hash="0" * 64,
        verifier_output="", exit_code=0, created_at=TS)
    problems = []
    try:
        naked.validate()
    except ValueError as exc:            # schema 的校验失败是 ValueError（逐条问题串）
        problems = [str(exc)]
    assert any("verifier_output" in p for p in problems), (
        "schema 不再要求 proof 行必须有检查器原话 ⇒ 空口背书在数据层也能落了",
        problems)
    assert _gate(st) == "fail", "一句空话不许把门变成绿的"
