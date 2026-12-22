# -*- coding: utf-8 -*-
"""彩排路 A 的判据：① 收录后自动进二阶段优化 / ② 定义类的良定性档。

对应业主 2026-11-30 的三条要求里的第 1、3 条：

> 「1. B 登记稿进台账后会自动进行二阶段优化。……3. 定义类至少在优化轮会给
>  良定性证明。这些均是已有实现，只需确认畅通并真实地彩排畅通。」

## 这一份钉什么（每条都能单独红）

| # | 判据 | 反真空 |
|---|---|---|
| a | 收录（B 的 `ingest_manuscript(mode=register)`）之后，这条命题在 `closing.statements_optimization_candidates` 里（优化态 false、有原稿、prompt_class 对）—— 不靠人点、不靠人指名 | 把命题台账打桩成空账本 ⇒ 同一把尺子必红 |
| b | 收录后的下一拍（生产里的 `run_once` → `_finish` → `_stage_two_self_drive`）自己开出 B 号优化稿：稿号 / 稿路径 / `prompt_class` 三格齐，稿里 V 签已清，`tasks.artifacts` 有 `kind=polish` | 把二阶段自驱打桩成关掉 ⇒ 一份都不开、盘上不新增 |
| c | 欠优化 ⇒ B 本实例收工受控拒（`b_optimization_pending`，拒信点名命题/稿）；洗完后放行（两端） | 把候选面打桩成 `checked=False` ⇒ 收工仍被拒（fail-closed） |
| d | 定义类（`kind=concept` 的登记行）在优化轮拿到 `well_defined` 档，且提示词逐条要求良定义性证明的四件；开出的副本就是它那份良定义论证、源稿逐字未动 | 把该档退回 `draft_pending` / 塞一句 F 侧的话 ⇒ 红 |
| e | 定义类与非定义类走的档不同（`well_defined` vs `theorem`），且良定义档不拿「每步给出理由」那套硬套 | 把 `kind=definition` 也判成 `theorem` ⇒ 红 |
| f | 幂等：同一命题连打两拍不重复开稿（第二拍 `opened=0`、盘上不新增；直接调开稿口时 `skipped_open` 点名已开的那一份） | 把来源记录读口打桩成空 ⇒ 第二拍又开一份 |
| g | 数值证明类在候选面里（e-num 的真实收录 + e-proof 形态的候选面五格） | — |

全部 tmp 工作区、零模型调用；不读写 `projects/`。判据里的 `run_once` / `run(max_docs=0)`
都是产品自己的入口，不是为判据造的捷径。
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402
import _credential_fixture as CF  # noqa: E402

from agentflow import agent_loop as AL  # noqa: E402
from agentflow import closing as CL  # noqa: E402
from agentflow import evidencebits as EB  # noqa: E402
from agentflow import exhaustionreport as ER  # noqa: E402
from agentflow import manuscriptids as MID  # noqa: E402
from agentflow import proofregistry as PR  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.agent_b import optimize_prompts as OP  # noqa: E402
from agentflow.agent_b import open_polish_copy as OPC  # noqa: E402
from agentflow.conductor import calling_as  # noqa: E402
from agentflow.store import Store  # noqa: E402

TASK_ID = "t-000001"
BODY = "1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n2. δ 只依赖 ε、不依赖点。"
BODY2 = ("1. 取 δ=ε/2：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
         "2. δ 只依赖 ε、不依赖点 ⇒ 按定义即一致连续。")
DEF = "定义（彩排概念）：设 K 是图 G 的一个顶点子集；若 K 中任意两点之间的线段全为红色，则称 K 为红色互连集。"
WELDEF = ("良定义性证明：\n"
          "1. 量词范围是整个顶点集 V，而彩排图 V 非空（至少一个顶点）。\n"
          "2. 判定只依赖边的染色；染色给定后 K 的红色性唯一确定（不依赖代表元的选取）。\n"
          "3. 定义没有用到被定义项本身（无循环），也不引入新的未定义记号。")
NUMERIC_PROOF = ("穷举论证：搜索空间是全部 3 个顶点的 2^3=8 种染色（逐条枚举，"
                 "对称性剪枝不丢解）；穷尽了所有情形；边界 0/3 逐条处理，不漏。")


# ------------------------------------------------------------------ 夹具

class _Run:
    def __init__(self) -> None:
        self.notes: list[str] = []


class _Shell:
    """把 `AgentLoop._final_gate_reading` 挂到一个只有几格属性的壳上。"""

    max_final_refused = 3
    conductor = None

    def __init__(self, st: Store, *, role: str = "B") -> None:
        self.role = role
        self.my_task_id = TASK_ID
        self.store = st
        self.workspace_root = str(st.root)
        self.instance = ""

    def reading(self, run=None) -> dict:
        return AL.AgentLoop._final_gate_reading(self, run)

    def _v_wait_gate_reading(self) -> dict:
        return AL.AgentLoop._v_wait_gate_reading(self)

    def _b_optimization_gate_reading(self) -> dict:
        return AL.AgentLoop._b_optimization_gate_reading(self)


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=TASK_ID, role="B", action="run", called_by="user",
            status="running", input_key="B.run", detail="彩排路 A 的 B 任务行",
            started_at=conftest.TS).to_dict())
    return st


def _b(st: Store) -> AgentB:
    return conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None,
                                          config={}, actor="agent-B"))


def _manuscript(*, manuscript_id: str, body: str, signed: bool,
                prop: str = "夹具命题。", actor: str = "F") -> str:
    lines = [f"# {actor} 的证明手稿：彩排命题", ""]
    if signed:
        lines.append(
            "- V 签：已签=true；判词=成立；连续=3/3；"
            f"正文sha={PR.proof_sha(body)}；时间=2026-11-02T10:00:00+08:00；"
            "签名者=V；台账=verifications/000000.jsonl#v-000003；"
            f"命题号=stmt:；手稿号={manuscript_id}")
    lines += [f"- 依赖面洗稿：已洗=true；洗的人=secretary:{actor}；补写=无", "",
              "## 命题", "", prop, "", "## 证明", "", body, "",
              "## 依赖", "",
              "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |",
              "|---|---|---|",
              "（这一份证明没有引用任何在册命题 —— 空表就是声明。）", ""]
    return "\n".join(lines)


def _ingest_theorem(st: Store) -> tuple[str, str]:
    """F 稿 → V 的未在册签 → B 按稿收录（真跑；未优化）。"""
    (pathlib.Path(st.root) / "manuscripts" / "F").mkdir(parents=True, exist_ok=True)
    mid = MID.next_manuscript_id(st.root)
    rel = MID.canonical_rel(mid)
    (pathlib.Path(st.root) / rel).write_text(
        _manuscript(manuscript_id=mid, body=BODY, signed=True), encoding="utf-8")
    CF.issue_credential(st.root, proof_text=BODY, statement_id="",
                        manuscript=rel, artifact_path=rel)
    conftest.sign_before_registration(st.root, proof_text=BODY)
    ing = _b(st).ingest_manuscript(
        manuscript=rel, mode="register",
        cells=("statement_full", "proof_text", "dependencies"))
    assert ing.get("ok") is True, ing
    return str((ing.get("register") or {}).get("stmt_id") or ""), rel


def _ingest_concept(st: Store) -> tuple[str, str]:
    """概念登记 → B 落 b-稿 → V 签 → B 收录（真跑；未优化）。"""
    b = _b(st)
    reg = b.register_statement(
        kind="concept", label="红色互连集", origin="own_result", self_authored=True,
        statement_full=DEF, statement_text=DEF,
        line_range={"label": "self-defined: 彩排里自立的定义"},
        quote_reason="自产概念：定义就在这一行上，没有引文面可核")
    assert reg.get("ok") is True, reg
    sid = str(reg.get("stmt_id") or "")
    landed = b.land_manuscript(statement_id=sid, proof_text=WELDEF)
    assert landed.get("ok") is True, landed
    rel = str(landed.get("path") or "")
    CF.issue_credential(st.root, proof_text=WELDEF, statement_id=sid,
                        manuscript=rel, proof_no=1)
    ing = b.ingest_manuscript(manuscript=rel, target_stmt_id=sid,
                              cells=["proof_text"], mode="apply")
    assert ing.get("ok") is True, ing
    return sid, rel


def _register_concept_only(st: Store) -> tuple[str, str]:
    """只登记概念（不写/不签良定义证明）：按 2026-12-18 新口径，它仍欠一份
    良定义证明 ⇒ 候选面是 `well_defined` 的空白稿，等 B 在占位处写四件。"""
    b = _b(st)
    reg = b.register_statement(
        kind="concept", label="红色互连集", origin="own_result", self_authored=True,
        statement_full=DEF, statement_text=DEF,
        line_range={"label": "self-defined: 彩排里自立的定义"},
        quote_reason="自产概念：定义就在这一行上，没有引文面可核")
    assert reg.get("ok") is True, reg
    return str(reg.get("stmt_id") or ""), ""


def _cand(st: Store, sid: str) -> dict:
    got = CL.statements_optimization_candidates(st)
    return next(dict(r) for r in (got.get("rows") or [])
                if str(r.get("stmt_id") or "") == sid)


def _candidates(st: Store) -> dict:
    return CL.statements_optimization_candidates(st)


def _gate(st: Store) -> tuple[dict, _Run]:
    run = _Run()
    return _Shell(st).reading(run), run


def _beat(st: Store) -> dict:
    """产品自己那一拍：`run_once`（队列空也走 `_finish` ⇒ 二阶段自驱）。"""
    b = _b(st)
    with calling_as(TASK_ID, "B"):
        res = b.run_once()
    return dict(getattr(res, "stage_two", {}) or {})


def _b_files(st: Store) -> list[str]:
    return sorted(p.name for p in
                  (pathlib.Path(st.root) / "manuscripts" / "B").glob("*.md"))


def _polish_tokens(st: Store) -> list[str]:
    out: list[str] = []
    for row in st.rows("tasks"):
        for token in (row.get("artifacts") or ()):
            text = str(token or "")
            if "kind=polish" in text:
                out.append(text)
    return out


# ------------------------------------------------------------------ 同一把尺子

def _candidate_problems(reading: dict, sid: str) -> list[str]:
    """a 的尺子：这条命题在候选面里，且五格对得上（绿 = 空列表）。"""
    problems: list[str] = []
    if reading.get("checked") is not True:
        problems.append(f"候选面没查成：{reading.get('reason')!r}")
    rows = {str(r.get("stmt_id")): r for r in (reading.get("rows") or [])}
    if sid not in rows:
        problems.append(f"stmt:{sid} 不在候选面里（候选 {sorted(rows)}）")
        return problems
    row = rows[sid]
    if str(row.get("prompt_class") or "") != "theorem":
        problems.append(f"prompt_class 不是 theorem：{row.get('prompt_class')!r}")
    if str(row.get("optimized_state") or "") != "false":
        problems.append(f"优化态不是 false：{row.get('optimized_state')!r}")
    if list(row.get("unoptimized_proofs") or []) != [1]:
        problems.append(f"未优化的证明号不是 [1]：{row.get('unoptimized_proofs')!r}")
    if not (row.get("draft") or {}).get("available"):
        problems.append(f"原稿读成没有：{row.get('draft')!r}")
    return problems


def _auto_open_problems(stage: dict, st: Store) -> list[str]:
    """b 的尺子：这一拍自己开了一份稿，三格齐、签清了、有来源记录（绿 = 空列表）。"""
    problems: list[str] = []
    if stage.get("checked") is not True:
        problems.append(f"二阶段自驱没查成：{stage.get('why')!r}")
    opened = list(stage.get("opened") or [])
    if len(opened) != 1:
        problems.append(f"这一拍自己开的稿不是 1 份：{opened!r}")
        return problems
    rec = opened[0]
    if not rec.get("stmt_id"):
        problems.append("opened 那一格没有 stmt_id")
    if not rec.get("manuscript_id"):
        problems.append("opened 那一格没有 B 稿号")
    path = str(rec.get("path") or "")
    if not path.startswith("manuscripts/B/b-proof-"):
        problems.append(f"稿路径不是 B 的号段：{path!r}")
    if not path or not (pathlib.Path(st.root) / path).is_file():
        problems.append(f"稿不在盘上：{path!r}")
    if str(rec.get("prompt_class") or "") != "theorem":
        problems.append(f"prompt_class 不是 theorem：{rec.get('prompt_class')!r}")
    prompt = dict(rec.get("prompt") or {})
    if prompt.get("status") != "ready" or not str(prompt.get("prompt") or "").strip():
        problems.append(f"提示词不是 ready/非空：{prompt.get('status')!r}")
    if path and (pathlib.Path(st.root) / path).is_file():
        if "- V 签：" in (pathlib.Path(st.root) / path).read_text(encoding="utf-8"):
            problems.append("复制件里的 V 签没有清掉")
    if not _polish_tokens(st):
        problems.append("`tasks.artifacts` 里没有 kind=polish 来源记录")
    return problems


_WELL_DEFINED_REQUIREMENTS = ("存在", "与选择无关", "范围", "无循环")


def _well_defined_problems(prompt: dict) -> list[str]:
    """d 的尺子：良定义档 ready、四件逐条在、与定理那套划界（绿 = 空列表）。"""
    problems: list[str] = []
    if prompt.get("status") != "ready":
        problems.append(f"status 不是 ready：{prompt.get('status')!r}")
    text = str(prompt.get("prompt") or "")
    if not text.strip():
        problems.append("良定义档没有提示词正文")
    for word in _WELL_DEFINED_REQUIREMENTS:
        if word not in text:
            problems.append(f"正文里没有「{word}」这一件")
    if "一个字节不动" not in text:
        problems.append("正文没有写「定义正文一个字节不动」")
    if "不是重证定义" not in text:
        problems.append("正文没有与「重证定义 / 定理证明」划界")
    if "把证明写清楚" in text:
        problems.append("正文里出现了 F 侧「把证明写清楚」那套原话")
    return problems


# ================================================================ a 候选面
def test_a_after_ingest_the_statement_is_a_candidate_without_being_named(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a：收录之后这条自动进「待优化」清单（不靠人点、不靠人指名哪一条）。"""
    st = _ws(tmp_path)
    sid, rel = _ingest_theorem(st)
    row = next(dict(r) for r in st.rows("statements")
               if str(r.get("stmt_id") or "") == sid)
    assert EB.optimized_state(row, 1) == "false", row.get("bits")
    assert _candidate_problems(_candidates(st), sid) == [], \
        _candidate_problems(_candidates(st), sid)
    assert str(_cand(st, sid).get("draft", {}).get("path") or "") == rel


def test_a_stubbing_the_ledger_empty_turns_the_candidate_face_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a 反真空：把命题台账打桩成空账本 ⇒ 同一把尺子必红（绿不是"读了个空集"）。"""
    st = _ws(tmp_path)
    sid, _rel = _ingest_theorem(st)
    monkeypatch.setattr(CL, "_statement_rows", lambda store: ({}, ""))
    empty = _candidates(st)
    assert _candidate_problems(empty, sid), "空账本竟然通过了候选面判据 ⇒ 这条反真空失效"


# ================================================================ b 自动开稿
def test_b_the_next_beat_opens_the_b_draft_by_itself(tmp_path) -> None:
    """b：收录后的下一拍（`run_once` 的 `_finish`）自己开出 B 号优化稿。"""
    st = _ws(tmp_path)
    sid, rel = _ingest_theorem(st)
    stage = _beat(st)
    problems = _auto_open_problems(stage, st)
    assert problems == [], "；".join(problems)
    rec = (stage.get("opened") or [])[0]
    assert str(rec.get("stmt_id")) == sid
    assert str(rec.get("path")) == "manuscripts/B/b-proof-000000.md"
    # 源稿逐字未动（复制、不是改写）
    assert (pathlib.Path(st.root) / rel).read_text(encoding="utf-8").count(BODY) == 1
    # 候选面立刻认出"这条开过稿了"
    row = _cand(st, sid)
    assert (row.get("optimization_open") or {}).get("found") is True, row


def test_b_stubbing_the_self_drive_off_opens_nothing(tmp_path,
                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    """b 反真空：把二阶段自驱打桩成关掉 ⇒ 一份都不开、盘上不新增。"""
    st = _ws(tmp_path)
    _ingest_theorem(st)
    from agentflow.agent_b import stage_two as ST

    monkeypatch.setattr(ST._StageTwoSelfDrive, "_stage_two_self_drive_enabled",
                        staticmethod(lambda: False))
    stage = _beat(st)
    assert stage.get("enabled") is False, stage
    assert stage.get("opened") == [], stage
    assert _b_files(st) == [], _b_files(st)
    assert _auto_open_problems(stage, st), "关掉自驱竟然还绿 ⇒ 这条反真空失效"


# ================================================================ c 收工闸两端
def test_c_unwashed_refuses_the_finish_and_washed_releases_it(tmp_path) -> None:
    """c：欠优化 ⇒ 收工受控拒；洗（改正文 + 重签 + 优化线收录）⇒ 放行。两端。"""
    st = _ws(tmp_path)
    sid, _rel = _ingest_theorem(st)
    # 端 1：拒
    gate, run = _gate(st)
    assert gate.get("applicable") is True, gate
    assert gate.get("complete") is False, gate
    assert gate.get("code") == "b_optimization_pending", gate
    why = str(gate.get("why") or "")
    assert "还没收工" in why and "欠优化" in why, why
    assert f"stmt:{sid}" in why, why
    assert "open_optimization_drafts" in why, why
    assert run.notes and run.notes[0] == why, run.notes
    opt = dict(gate.get("optimization") or {})
    assert opt.get("pending_count") == 1, opt
    assert [x.get("stmt_id") for x in (opt.get("pending") or [])] == [sid], opt

    # 端 2：开稿 → 改正文 → 重签 → 优化线收录
    stage = _beat(st)
    assert stage.get("checked") is True, stage
    copy_rel = str((stage.get("opened") or [{}])[0].get("path") or "")
    assert copy_rel and (pathlib.Path(st.root) / copy_rel).is_file(), stage
    text = (pathlib.Path(st.root) / copy_rel).read_text(encoding="utf-8")
    (pathlib.Path(st.root) / copy_rel).write_text(
        text.replace(BODY, BODY2), encoding="utf-8")
    conftest.sign_for_the_gate(st.root, statement_id=sid, proof_text=BODY2,
                               store=st, manuscript=copy_rel)
    ing2 = _b(st).ingest_manuscript(manuscript=copy_rel, target_stmt_id=sid,
                                    mode="apply", cells=["proof_text"], path_group=1)
    assert ing2.get("ok") is True, ing2
    row2 = next(dict(r) for r in st.rows("statements")
                if str(r.get("stmt_id") or "") == sid)
    assert EB.optimized_state(row2, 1) == "true", row2.get("bits")
    assert _candidates(st).get("count") == 0, _candidates(st)
    gate2, run2 = _gate(st)
    assert gate2.get("complete") is True, gate2
    assert gate2.get("code") in (None, ""), gate2
    assert run2.notes == [], run2.notes


def test_c_unreadable_candidates_still_refuse_the_finish(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c 的第三态：候选面读不出来 ⇒ 收工仍被拒（没查成 ≠ 都优化过了）。"""
    st = _ws(tmp_path)
    _ingest_theorem(st)
    monkeypatch.setattr(CL, "statements_optimization_candidates",
                        lambda store: {"checked": False, "rows": [],
                                       "count": 0, "reason": "夹具：读不出来"})
    gate, _run = _gate(st)
    assert gate.get("complete") is False, gate
    assert gate.get("checked") is False, gate
    assert gate.get("code") == "b_optimization_pending", gate
    assert "没查成" in str(gate.get("why") or ""), gate


# ================================================================ d 定义类
def test_d_definition_class_gets_the_well_defined_tier_and_the_four_requirements(
        tmp_path) -> None:
    """d：概念（定义类）在优化轮拿到 `well_defined` 档，且开出的副本就是它那份论证。"""
    st = _ws(tmp_path)
    sid, _rel = _register_concept_only(st)
    cand = _cand(st, sid)
    assert str(cand.get("kind")) == "concept", cand
    assert str(cand.get("prompt_class")) == "well_defined", cand
    assert (cand.get("draft") or {}).get("available") is True, cand
    assert str((cand.get("draft") or {}).get("source")) == "blank", cand
    assert str((cand.get("draft") or {}).get("path")) == "", cand

    stage = _beat(st)
    opened = list(stage.get("opened") or [])
    assert len(opened) == 1, stage
    rec = opened[0]
    assert str(rec.get("prompt_class")) == "well_defined", rec
    assert str(rec.get("path")) == "manuscripts/B/b-proof-000000.md", rec
    prompt = dict(rec.get("prompt") or {})
    problems = _well_defined_problems(prompt)
    assert problems == [], "；".join(problems)
    # 开出的空白 b 稿：命题原文取台账定义、证明是四件占位句（不是旧证明文本）
    copy_rel = str(rec.get("path") or "")
    copy_text = (pathlib.Path(st.root) / copy_rel).read_text(encoding="utf-8")
    assert DEF in copy_text, copy_text[:400]
    assert "待写：良定性证明（存在 / 与选择无关 / 范围与类型 / 无循环）" in copy_text, copy_text[:400]


def test_d_reverting_the_tier_to_draft_pending_turns_it_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d 反真空：把该档退回 `draft_pending` ⇒ 优化轮拿到的就是空提示词、同一把尺子红。"""
    st = _ws(tmp_path)
    _register_concept_only(st)
    monkeypatch.setitem(OP.PROMPTS, "well_defined",
                        {**OP.PROMPTS["well_defined"],
                         "status": "draft_pending", "prompt": ""})
    stage = _beat(st)
    opened = list(stage.get("opened") or [])
    assert len(opened) == 1, stage
    prompt = dict(opened[0].get("prompt") or {})
    assert prompt.get("status") == "draft_pending", prompt
    assert _well_defined_problems(prompt), "退回草案竟然还绿 ⇒ 这条反真空失效"


# ================================================================ e 档不同
def test_e_definition_and_theorem_take_different_tiers(tmp_path) -> None:
    """e：定义类走 `well_defined`，非定义类走 `theorem`；两档正文不是同一套。"""
    st = _ws(tmp_path)
    concept_sid, _rel = _register_concept_only(st)
    theorem_sid, _rel2 = _ingest_theorem(st)
    assert str(_cand(st, concept_sid).get("prompt_class")) == "well_defined"
    assert str(_cand(st, theorem_sid).get("prompt_class")) == "theorem"
    welldef = OP.optimization_prompt("well_defined")
    theorem = OP.optimization_prompt("theorem")
    assert welldef["prompt"] != theorem["prompt"]
    assert "每步给出理由" not in str(welldef["prompt"])
    assert "每步给出理由" in str(theorem["prompt"])
    assert _well_defined_problems(welldef) == []


def test_e_a_definition_kind_row_is_not_forced_through_the_theorem_drill(tmp_path) -> None:
    """e 的第二半：`kind="definition"`（受控词表里的另一档非命题）也走良定义档。"""
    st = _ws(tmp_path)
    conftest.seed_statement_row(
        st, stmt_id="000000", kind="definition", origin="own_result",
        statement_full="定义（夹具）：夹具定义正文。",
        proof_text="良定义性论证：范围非空、与代表元无关、无循环。")
    row = _cand(st, "000000")
    assert str(row.get("prompt_class")) == "well_defined", row
    assert _well_defined_problems(OP.optimization_prompt("well_defined")) == []


# ================================================================ f 幂等
def test_f_two_beats_do_not_open_a_second_draft(tmp_path) -> None:
    """f：同一命题连打两拍不重复开稿（第二拍 `skipped_open` 点名已开的那一份）。"""
    st = _ws(tmp_path)
    sid, _rel = _ingest_theorem(st)
    first = _beat(st)
    assert len(first.get("opened") or []) == 1, first
    files_after_first = _b_files(st)
    second = _beat(st)
    assert second.get("opened") == [], second
    assert _b_files(st) == files_after_first, (_b_files(st), files_after_first)
    # 第二拍连 `open_optimization_drafts` 都不再调（debt 已被来源记录清空）；
    # 直接调那一笔时要能点名"已开过"的那一份。
    direct = _b(st).open_optimization_drafts()
    assert direct.get("count") == 0, direct
    assert [x.get("stmt_id") for x in (direct.get("skipped_open") or [])] == [sid], direct
    assert _b_files(st) == files_after_first, (_b_files(st), files_after_first)
    assert len(_polish_tokens(st)) == 1, _polish_tokens(st)


def test_f_without_the_source_record_the_second_beat_opens_again(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f 反真空：把来源记录读口打桩成空 ⇒ 第二拍又开一份（幂等靠那枚记录）。"""
    st = _ws(tmp_path)
    _ingest_theorem(st)
    assert len((_beat(st).get("opened") or [])) == 1
    monkeypatch.setattr(OPC, "opened_polish_sources",
                        lambda store: {"checked": True, "by_source": {},
                                       "count": 0, "why": ""})
    again = _beat(st)
    assert len(again.get("opened") or []) == 1, again
    assert len(_b_files(st)) == 2, _b_files(st)


# ================================================================ g 数值证明类
def _seed_numeric_experiment(st: Store) -> str:
    script = pathlib.Path(st.root) / "work" / "E" / "enum_probe.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("# 彩排用数值脚本（不是产品代码）\nprint('n=1..6 ok')\n",
                      encoding="utf-8")
    code_hash = hashlib.sha256(script.read_bytes()).hexdigest()
    with st.tx("experiments", actor="fixture") as tx:
        tx.upsert("experiments", S.Experiment(
            experiment_id="000000",
            claim="命题（彩排）：n≤6 时约束成立。",
            claim_key="rehearse2-num",
            method="numeric", evidence_kind="cross_check",
            result="supports", negation_kind="not_proved",
            code_path="work/E/enum_probe.py", code_hash=code_hash,
            params={"n_max": 6}, observations={"design": "枚举 n=1..6"},
            exit_code=0, runtime_sec=0.01).to_dict())
    landed = ER.land_numeric_manuscript(
        st.root, experiment_id="000000",
        claim="命题（彩排）：n≤6 时约束成立。", claim_key="rehearse2-num",
        method="numeric", observations={"design": "枚举 n=1..6"},
        result="supports", evidence_kind="cross_check", exit_code=0, owner="E")
    assert landed.get("ok") is True, landed
    return str(landed.get("path") or "")


def test_g_a_numeric_manuscript_is_on_the_candidate_face(tmp_path) -> None:
    """g：E 的普通数值档（e-num，真收录）在候选面里；没有可复制正文 ⇒ 不自动开稿。"""
    st = _ws(tmp_path)
    rel = _seed_numeric_experiment(st)
    ing = _b(st).ingest_manuscript(manuscript=rel, mode="register",
                                   cells=("statement_full", "numeric_evidence"))
    assert ing.get("ok") is True, ing
    sid = str((ing.get("register") or {}).get("stmt_id") or "")
    row = _cand(st, sid)
    assert str(row.get("kind")) == "conjecture", row
    assert str(row.get("prompt_class")) == "theorem", row
    assert (row.get("draft") or {}).get("available") is False, row
    assert int(_candidates(st).get("count") or 0) == 1, _candidates(st)
    stage = _beat(st)
    assert stage.get("opened") == [], stage
    direct = _b(st).open_optimization_drafts()
    assert [x.get("stmt_id") for x in (direct.get("skipped_no_draft") or [])] == [sid], direct


def test_g_a_numeric_proof_row_is_on_the_candidate_face_and_opens_as_exhaustive(
        tmp_path) -> None:
    """g 的第二半：证明栏是数值/穷举论证的行 ⇒ 候选面 `exhaustive` 档、自动开稿。"""
    st = _ws(tmp_path)
    emid = MID.next_manuscript_id(st.root, family="e-proof")
    erel = MID.canonical_rel(emid, family="e-proof")
    target = pathlib.Path(st.root) / erel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        f"# E 的证明手稿：彩排数值命题\n\n- 实验号：exp:000000\n"
        "- 依赖面洗稿：已洗=true；洗的人=secretary:E\n\n"
        "## 命题\n\n命题（彩排）：3 个顶点的染色共 8 种，全部可 2-着色。\n\n"
        f"## 证明\n\n{NUMERIC_PROOF}\n\n## 依赖\n\n"
        "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |\n"
        "|---|---|---|\n（这一份证明没有引用任何在册命题 —— 空表就是声明。）\n",
        encoding="utf-8")
    conftest.seed_statement_row(
        st, stmt_id="000000", kind="theorem", origin="own_result",
        statement_full="命题（彩排）：3 个顶点的染色共 8 种，全部可 2-着色。",
        proof_text=NUMERIC_PROOF, manuscript_id=emid, manuscripts={"1": erel})
    row = _cand(st, "000000")
    assert str(row.get("prompt_class")) == "exhaustive", row
    assert (row.get("draft") or {}).get("available") is True, row
    stage = _beat(st)
    opened = list(stage.get("opened") or [])
    assert len(opened) == 1, stage
    assert str(opened[0].get("prompt_class")) == "exhaustive", opened[0]
    assert "搜索空间" in str((opened[0].get("prompt") or {}).get("prompt") or "")

@pytest.fixture(autouse=True)
def _auto_obligation_fixture_has_no_real_v_sign(monkeypatch):
    """2026-12-22 新口径：自动二阶段只保留给「无真 V 签」的稿（占位签/未签/概念）；
    本文件原有自动路径判据的夹具都按无真签读，真 V 签自产稿的免自动判据见
    tests/test_optimization_targeted_policy.py。"""
    import agentflow.closing as _CL
    monkeypatch.setattr(_CL, "_optimization_auto_required", lambda *a, **k: True)
