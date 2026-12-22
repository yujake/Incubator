# -*- coding: utf-8 -*-
"""判据：B 的九段工作方式都写在渲染面上，且面向 B 的拒信三格齐、指得到自己的动作。

## 业主的要求（逐字）

> 「请确认 B 侧那些阶段的工作方式都在提示词侧被良好记录，且拒信也充当提示词作用
> 帮 B 回忆工作规范」

## 这一份钉什么（a–g，每条含反真空；读数在 `temp/rehearse-bprompt/REPORT.md`）

| # | 判据 | 反真空 |
|---|---|---|
| a | 九个阶段 × 渲染面锚点：每一段都读得到（`AP.system_prompt("B")`，不是源文件字符串 —— R7） | 逐个阶段摘掉一格锚点 ⇒ 该阶段红（d 把九个都量一遍） |
| b | 二阶段四步（开稿 / 改正文 / 重签 / 优化线收录）各有锚点 | 摘掉「重签」那一步 ⇒ 红 |
| c | 数学错误两条正路（证伪通道 / `abandon_kind="math_error"`）各有锚点，且不教已关的 `table.update(status=refuted)` 短路 | 把该调用形塞回去 ⇒ 红 |
| d | 摘掉任一阶段的任一方锚点 ⇒ 对应用例红（九个阶段逐个量） | 本用例即反真空（逐个阶段） |
| e | 九封面向 B 的拒信三格齐：点名规范 / 说明为什么 / 给了下一步 | 删任一格的那个词 ⇒ 该格红（三格逐个量） |
| f | 拒信里点名的工具/动作 ⊆ B 的动作面（`CAPABILITIES["B"]` + B 的工具面 + B 的边上的角色工具，现算） | 塞一个 B 没有的动作 ⇒ 红 |
| g | 提示词与拒信说同一件事（三对抽拍），且提示词不再写「欠优化不是闸」 | —— |

## 口径

- 拒信不是读源码：本文件经生产入口真触发（`_final_gate_reading` / `statement_scope_gate`
  / `table.update` / `land_manuscript` / `_attach_proofs` / `ingest_manuscript` /
  `manuscriptintake._plan_dependencies` / `depsection.gate_rows`）取返回值原文。
- 零模型调用、零网络；工作区全在 `tmp_path`；不读写 `projects/`。
- R9：渲染面显式把 Lean 档钉成「开」，进 → 断 → 出（退出还原成进来那一档）。
"""
from __future__ import annotations

import os
import pathlib
import re

import pytest

import conftest
from agentflow import agent_prompts as AP
from agentflow import capabilities as C
from agentflow import depsection as DS
from agentflow import manuscriptintake as MI
from agentflow import schema as S
from agentflow import secretary_statement_meta as SSM
from agentflow import settings as SET
from agentflow import v_defect as VD
from agentflow.agent_b import AgentB
from agentflow.store import Store
from agentflow.tools import build_registry

#: 九个阶段 × 渲染面逐字锚点。锚点全部是整句 / 半句，不是关键词
#: （关键词会在别的段落里撞上，那样"删掉它"就量不出这一段的锚点没了）。
MATRIX: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("登记命题", (
        "**方法学（一条结果怎么登记成可复核的台账条目）**",
        "## 三件式（缺哪件都不算登记完）"),
     "specs/b_ingest_policy.py::B_METHOD_POLICY / agent_skills.py《登记》"),
    ("收录（快录）", (
        "第一阶段是机械录入（快录）",
        "## 收录：位置与格由你指定，工具按块回填"),
     "specs/b_ingest_policy.py::STAGE_TWO_AUTHORITY / agent_skills.py《消化》"),
    ("二阶段（逐个优化）", (
        "`own.open_polish_copy(statement_id=…)` 开 B 号副本",
        "洗法是完整句、步骤间有衔接词",
        "② 重拿 V 签 —— `V.verify_proof`",
        "③ 精准替换 —— `own.ingest_manuscript(mode=\"apply\"",
    ), "specs/b_ingest_policy.py::STAGE_TWO_AUTHORITY"),
    ("数学错误·证伪通道", (
        "① **写证伪论证稿（b-proof）**",
        "② **送 V 拿证伪形态 V 签**",
    ), "specs/b.py（policy：命题本身被判错）"),
    ("数学错误·abandon(math_error)", (
        "`abandon_kind=\"math_error\"`",
        "## 放弃一条命题：七格如实带上"),
     "specs/b.py（policy）/ agent_skills.py《放弃》"),
    ("难以自证如实标注", (
        "如实降到弱等级，并在 `quote_reason` 里写「还没有 V 的签名」",
        "判不了的写「未判」并给出理由"),
     "specs/b.py（policy：等级按凭据）/ specs/b_ingest_policy.py::TIER_AUTHORITY"),
    ("依赖面", (
        "洗的时候顺手核一遍 `## 依赖`",
        "尽力补是义务"),
     "specs/b_ingest_policy.py::STAGE_TWO_AUTHORITY"),
    ("欠优化不能收工", (
        "欠优化不能收工",
        "`b_optimization_pending`"),
     "specs/b_ingest_policy.py::STAGE_TWO_AUTHORITY"),
    ("送审与签", (
        "**签—收录：改写之后先拿签，再入库**",
        "签只认**盖在现行正文上**的那一版"),
     "specs/b_sign_policy.py::SIGN_INGEST_AUTHORITY"),
    ("交稿义务", (
        "**交稿也是你的义务**",
    ), "specs/b_sign_policy.py::SIGN_SUBMIT_POLICY"),
)

#: 二阶段四步：各自都要有一个只属于这一步的锚点（b 单独量）。
STAGE_TWO_STEPS: tuple[tuple[str, str], ...] = (
    ("开 B 侧优化稿", "`own.open_polish_copy(statement_id=…)` 开 B 号副本"),
    ("改正文", "洗法是完整句、步骤间有衔接词"),
    ("重签", "② 重拿 V 签 —— `V.verify_proof`"),
    ("用优化线收录", "③ 精准替换 —— `own.ingest_manuscript(mode=\"apply\""),
)

#: 已关的短路口（负控：提示词里出现这个调用形 ⇒ 红）。
CLOSED_SHORTCUT = re.compile(r"table\.update\s*\(\s*status\s*=\s*[\"']?refuted")


# ---------------------------------------------------------------- 渲染面

@pytest.fixture(scope="module")
def b_face(tmp_path_factory: pytest.TempPathFactory):
    """B 的渲染面（生产同一条路：`AP.system_prompt`；Lean 钉开，退出还原）。"""
    entered = os.environ.get(SET.ENV_LEAN_ENABLED, "1")
    os.environ[SET.ENV_LEAN_ENABLED] = "1"
    AP.reset_toolchain_readings()
    assert AP._lean_switch()[0] is True, "R9：Lean 档没钉住"
    ws = tmp_path_factory.mktemp("bface") / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    reg = build_registry(
        store=st, workspace_root=ws,
        roles=("A", "B", "C", "D", "E", "F", "G", "H", "L", "M", "V"),
        strict=True).registry
    try:
        yield AP.system_prompt("B", registry=reg, workspace_root=str(ws),
                               task="彩排：把这一批证明过一遍")
    finally:
        os.environ[SET.ENV_LEAN_ENABLED] = entered
        AP.reset_toolchain_readings()


def _stage_problems(text: str) -> dict[str, list[str]]:
    """每一段缺了哪些锚点（空列表 = 齐）。"""
    out: dict[str, list[str]] = {}
    for stage, anchors, _where in MATRIX:
        missing = [a for a in anchors if a not in text]
        if missing:
            out[stage] = missing
    return out


def _stage_two_problems(text: str) -> list[str]:
    return [f"二阶段缺「{label}」那一步的锚点" for label, anchor in STAGE_TWO_STEPS
            if anchor not in text]


def _math_error_problems(text: str) -> list[str]:
    bad: list[str] = []
    if "① **写证伪论证稿（b-proof）**" not in text:
        bad.append("数学错误没有「证伪通道」这条正路")
    if "`abandon_kind=\"math_error\"`" not in text:
        bad.append("数学错误没有「abandon(math_error)」这条正路")
    if CLOSED_SHORTCUT.search(text):
        bad.append("提示词教了已关的短路口 `table.update(status=refuted)`")
    return bad


# ---------------------------------------------------------------- a / b / c / d

def test_a_every_stage_has_a_rendered_anchor(b_face) -> None:
    """a：九个阶段都有渲染面锚点；摘掉任一段的锚点 ⇒ 该段红（d 逐段量）。"""
    assert b_face, "B 的渲染面是空的 ⇒ 这一条没有落脚点"
    assert _stage_problems(b_face) == {}, _stage_problems(b_face)


def test_a2_the_optimization_tier_prompts_carry_the_same_workway() -> None:
    """a2（等价渲染面）：优化稿自带的三档提示词也写着「怎么改」与依赖面。

    二阶段「怎么改」不只在 policy 里：`own.open_polish_copy` 开稿时把对应档的提示词
    一起交回（policy 自己说「B 号副本会连提示词一起交到你手上」）。这一条钉三档共有
    的两句 + 三档各自的入口句；反真空从任一档摘掉依赖面那一句 ⇒ 红。
    """
    from agentflow.agent_b import optimize_prompts as OP

    def problems(tiers: dict) -> list[str]:
        bad: list[str] = []
        for cls in OP.PROMPT_CLASSES:
            one = dict(tiers.get(cls) or {})
            blob = "\n".join(str(one.get(k) or "")
                             for k in ("goal", "prompt", "done_when", "deps"))
            for needle in ("判「优化好了」只看三件可复核的事",
                           "依赖面要尽力补"):
                if needle not in blob:
                    bad.append(f"{cls} 档没有「{needle}」")
        return bad

    assert problems(OP.PROMPTS) == [], problems(OP.PROMPTS)
    for cls, needle in (("theorem", "你在做「证明优化」，不是重证"),
                        ("exhaustive", "你在做「穷举证明的证明栏优化」"),
                        ("well_defined", "你在做「良定义性论证的优化」")):
        one = OP.optimization_prompt(cls)
        blob = "\n".join(str(one.get(k) or "")
                         for k in ("goal", "prompt", "done_when", "deps"))
        assert needle in blob, (cls, needle)
    stub = {k: dict(v) for k, v in OP.PROMPTS.items()}
    stub["exhaustive"].pop("deps", None)
    stub["exhaustive"]["prompt"] = str(
        stub["exhaustive"].get("prompt") or "").replace("依赖面要尽力补", "")
    assert any(p.startswith("exhaustive") for p in problems(stub)), problems(stub)


def test_b_stage_two_has_all_four_steps(b_face) -> None:
    """b：二阶段四步各有锚点；摘掉「重签」⇒ 红。"""
    assert _stage_two_problems(b_face) == [], _stage_two_problems(b_face)
    broke = b_face.replace("② 重拿 V 签 —— `V.verify_proof`", "")
    assert broke != b_face, "反真空没摘到「重签」那一步"
    problems = _stage_two_problems(broke)
    assert any("重签" in one for one in problems), problems


def test_c_both_math_error_paths_are_taught_and_the_shortcut_is_not(b_face) -> None:
    """c：两条数学错误正路都在，且没教 `table.update(status=refuted)`。"""
    assert _math_error_problems(b_face) == [], _math_error_problems(b_face)
    poisoned = b_face + "\n（走捷径：`table.update(status=refuted)`）\n"
    assert CLOSED_SHORTCUT.search(poisoned), "负控没塞进短路口调用形"
    assert _math_error_problems(poisoned), "塞回短路口竟然还绿 ⇒ c 没在量它"


def test_d_each_stage_turns_red_when_one_of_its_anchors_is_removed(b_face) -> None:
    """d：逐个阶段摘锚点 ⇒ 对应阶段红（九个阶段都量一遍）。"""
    total = 0
    for stage, anchors, _where in MATRIX:
        anchor = anchors[0]
        broken = b_face.replace(anchor, "")
        assert broken != b_face, f"反真空没摘到「{stage}」的锚点：{anchor!r}"
        problems = _stage_problems(broken)
        assert stage in problems, (stage, problems)
        total += 1
    assert total >= 3, total


# ---------------------------------------------------------------- 拒信语料

@pytest.fixture(scope="module")
def refusals(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict]:
    """面向 B 的九封拒信：经生产入口真触发一次（零模型 / 零网络）。"""
    base = tmp_path_factory.mktemp("refusals")
    out: dict[str, dict] = {}

    # ---- 1 收工闸（欠优化）：真跑一遍「登记 → 收工读」 -------------------
    import test_optalign_optimization_is_the_b_closing_blocker as OPT
    st = OPT._ws(base / "opt")
    sid, rel, _mid = OPT._register(st)
    OPT._seed_task(st)
    import agentflow.closing as _CL
    _orig_auto = _CL._optimization_auto_required
    _CL._optimization_auto_required = lambda *a, **k: True
    try:
        gate = OPT._Shell(st).reading(OPT._Run())
    finally:
        _CL._optimization_auto_required = _orig_auto
    out["optimization_gate"] = {
        "code": str(gate.get("code") or ""), "text": str(gate.get("why") or ""),
        "人话名": "收工闸（欠优化）",
        "spec": "欠优化", "why": "还欠优化", "next": "own.ingest_manuscript"}

    # ---- 2 重送闸（B / E / V 三档尾） ------------------------------------
    import test_refuted_shortcut_is_closed as RS
    st = RS._ws(base / "scope")
    RS._put(st, RS.P, full=RS.P_FULL, proof=RS.P_PROOF)
    RS._verdict(st, at="2030-01-01T00:00:00+08:00")
    tails = {}
    for aud in ("B", "E", "V"):
        g = VD.statement_scope_gate(st.root, statement_id=RS.P, store=st,
                                    audience=aud)
        tails[aud] = str(g.get("why") or "")
    out["scope_B"] = {
        "code": str(VD.REFUSED_STATEMENT_SCOPE),
        "text": tails["B"], "人话名": "重送闸（命题层未改）",
        "spec": "命题层", "why": "改证明改不掉它", "next": "own.refute_by_sign"}
    out["scope_tails"] = {"code": str(VD.REFUSED_STATEMENT_SCOPE),
                          "text": "", "人话名": "重送闸三档尾", "tails": tails}

    # ---- 3 开副本窄闸 ----------------------------------------------------
    import test_b_open_polish_copy as PC
    st = PC._ws(base / "polish")
    row = dict(st.rows("statements")[0])
    row["manuscripts"] = {"1": PC.REL_F}
    row["manuscript_id"] = "000000"
    with st.tx("statements", actor="fixture") as tx:
        tx.upsert("statements", row)
    got = PC._b(st).land_manuscript(statement_id=PC.SID, proof_text=PC.BODY)
    route = dict(got.get("polish_route") or {})
    out["polish_copy"] = {
        "code": str(route.get("refused") or ""), "text": str(route.get("why") or ""),
        "人话名": "开副本窄闸",
        "spec": "优化副本只有一个入口", "why": "别人产出的", "next": "own.open_polish_copy"}

    # ---- 4 短路口 --------------------------------------------------------
    st = RS._ws(base / "shortcut")
    RS._put(st, RS.P, full=RS.P_FULL, proof=RS.P_PROOF)
    reg = RS._registry(st)
    got = RS._call_update(
        reg, table="statements", id=RS.P,
        patch={"status": "refuted", "construction": "取 n=1：1 不是偶数。"},
        abandon_basis="命题是假的：n=1 时结论不成立。")
    out["refute_shortcut"] = {
        "code": str(got.error or "").split("：", 1)[0], "text": str(got.error or ""),
        "人话名": "短路口（refuted）",
        "spec": "证伪通道", "why": "不是它的入口", "next": "own.refute_by_sign"}

    # ---- 5 挂第二份稿 ----------------------------------------------------
    st = RS._ws(base / "attach")
    RS._put(st, RS.P, full=RS.P_FULL, proof=RS.P_PROOF)
    RS._verdict(st, at="2030-01-01T00:00:00+08:00")
    got = AgentB(st, extractor=None, extract_text=None)._attach_proofs(
        RS.P, [{"proof_no": 2, "text": RS.P2}], canonical="")
    out["attach_second"] = {
        "code": str(got.get("refused") or ""), "text": str(got.get("reason") or ""),
        "人话名": "挂第二份稿",
        "spec": "不能再用「另挂一份稿」", "why": "换证明或换稿都改不掉它",
        "next": "own.refute_by_sign"}

    # ---- 6 依赖面：缺节 --------------------------------------------------
    plan = MI._plan_dependencies(
        {"outcome": MI.EXTRACT_ABSENT, "refs": ["000001"]}, {},
        definition_supplement=0)
    out["dep_missing"] = {
        "code": str(plan.get("code") or ""), "text": str(plan.get("reason") or ""),
        "人话名": "依赖面·缺节",
        "spec": "`## 依赖` 那一节", "why": "证明正文引了在册命题", "next": "改法："}

    # ---- 7 依赖面：未在册 / 等级不够 -------------------------------------
    st = Store(base / "depgate")
    st.init()
    conftest.seed_statement_row(st, stmt_id="000001", kind="conjecture",
                                statement_full="夹具命题", proof_text="夹具证明")
    rows = [dict(r) for r in st.rows("statements")]
    unknown = DS.gate_rows(
        [{"stmt_id": "000099", "quote": "某个不存在的号", "line": 1, "step": "1"}],
        rows, definition_face=True)
    out["dep_unknown"] = {
        "code": str(unknown.get("refused") or ""),
        "text": str(unknown.get("reason") or ""), "人话名": "依赖面·未在册",
        "spec": "dependency_source_not_registered", "why": "F 读不到它",
        "next": "改号："}
    low = DS.gate_rows(
        [{"stmt_id": "000001", "quote": "夹具命题", "line": 1, "step": "1"}],
        rows, definition_face=True)
    out["dep_below"] = {
        "code": str(low.get("refused") or ""), "text": str(low.get("reason") or ""),
        "人话名": "依赖面·等级不够",
        "spec": "citation_below_proof_review", "why": "等级 conjecture",
        "next": "先让它过签"}

    # ---- 8 依赖面：路径号不存在 ------------------------------------------
    #
    # 这一格不用 `test_b_deps_in_optimization` 的私有夹具：那个文件与优化批同时在改
    # （`_drafts` 的签名当轮变过），判据不该跟着别人的夹具签名漂。这里只用优化批
    # 已经稳定在用的 `_register` + 生产口 `open_optimization_drafts` / `ingest_manuscript`。
    import test_optalign_optimization_is_the_b_closing_blocker as OPT
    st = OPT._ws(base / "path")
    sid, _rel, _mid = OPT._register(st)
    OPT._seed_task(st)
    import agentflow.closing as _CL
    _orig_auto = _CL._optimization_auto_required
    _CL._optimization_auto_required = lambda *a, **k: True
    try:
        drafts = OPT._b(st).open_optimization_drafts(limit=0)
    finally:
        _CL._optimization_auto_required = _orig_auto
    assert drafts.get("count") == 1, drafts
    copy_rel = str(drafts["opened"][0].get("path") or "")
    copy_path = pathlib.Path(st.root) / copy_rel
    copy_path.write_text(
        copy_path.read_text(encoding="utf-8").replace(OPT.BODY, OPT.BODY2),
        encoding="utf-8")
    conftest.sign_for_the_gate(st.root, statement_id=sid, proof_text=OPT.BODY2,
                               store=st, manuscript=copy_rel)
    ing = OPT._b(st).ingest_manuscript(
        manuscript=copy_rel, target_stmt_id=sid, mode="apply",
        cells=["proof_text"], path_group=99)
    out["path_not_found"] = {
        "code": str(ing.get("refused") or ""), "text": str(ing.get("reason") or ""),
        "人话名": "依赖面·路径号不存在",
        "spec": "路径号只能指已存在的路径", "why": "还没在册", "next": "改法："}
    return out


#: e / f 只看真正面向 B 的那几封（三档尾单独量）。
B_FACING = ("optimization_gate", "scope_B", "polish_copy", "refute_shortcut",
            "attach_second", "dep_missing", "dep_unknown", "dep_below",
            "path_not_found")


def _cells(text: str, one: dict) -> dict[str, bool]:
    """三格：点名规范 / 说明为什么 / 给了下一步。"""
    return {"spec": str(one["spec"]) in text,
            "why": str(one["why"]) in text,
            "next": str(one["next"]) in text}


def test_e_every_b_refusal_has_three_cells(refusals) -> None:
    """e：九封 B 的拒信三格齐；三格逐个删词 ⇒ 对应格红。"""
    bad: list[str] = []
    for key in B_FACING:
        one = refusals[key]
        assert one["text"], f"{one['人话名']} 没取到原文"
        got = _cells(one["text"], one)
        if not all(got.values()):
            bad.append(f"{one['人话名']}（{one['code']}）缺格：{got}")
    assert not bad, "\n".join(bad)

    for key in B_FACING:
        one = refusals[key]
        for cell, marker in (("spec", one["spec"]), ("why", one["why"]),
                             ("next", one["next"])):
            stripped = str(one["text"]).replace(str(marker), "")
            assert stripped != one["text"], (one["人话名"], cell, marker)
            assert not _cells(stripped, one)[cell], (
                f"删掉「{cell}」那一句之后 {one['人话名']} 仍然判齐 ⇒ e 没在量它")


def test_e2_the_scope_gate_tail_is_split_by_audience(refusals) -> None:
    """e 的按 audience 尾：B 的尾不给 `defect_scope`（那是 V 的工具），V 的尾留原话。"""
    tails = dict((refusals["scope_tails"] or {}).get("tails") or {})
    assert set(tails) == {"B", "E", "V"}, tails
    assert "defect_scope" in tails["V"], tails["V"]
    assert "defect_scope" not in tails["B"], tails["B"]
    assert "own.refute_by_sign" in tails["B"], tails["B"]
    # 其余角色（E / F）拿到的是「把证据备齐交给 B」那一档 —— 它们没有 B 的写口。
    assert "交给 B" in tails["E"], tails["E"]


# ---------------------------------------------------------------- f 工具面

#: 工具命名空间（`own.` 单独判：它是动作面，不是工具面）。
TOOL_NS = frozenset({
    "table", "clock", "conductor", "fs", "doc", "review", "graph", "ledger",
    "manuscripts", "ocr", "search", "text", "trace", "verify", "attack",
    "analysis", "lit", "program", "formal"})


def _tool_tokens(text: str) -> list[str]:
    """拒信里点名的工具 / 动作（只认反引号里带命名空间的那些词）。"""
    out: list[str] = []
    for m in re.finditer(
            r"`([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+)", text):
        tok = m.group(1)
        head = tok.split(".", 1)[0]
        if tok.startswith("own.") or head in TOOL_NS:
            out.append(tok)
    return out


def _action_face() -> dict[str, set[str]]:
    """B 的动作面现算（不读源码字符串）：动作 + 工具 + 边上角色的工具。

    工具面必须按 `ToolSpec.roles` 过一遍：`build_registry` 交回来的注册表装着全部
    角色的工具（`roles=` 只影响装配元数据），直接拿 `_specs` 当 B 的面会把 V 的
    `verify.verify_proof` 也算成 B 能直接调的 —— 那样这一条就量不出差了。
    """
    actions = {str(spec.action) for spec in C.CAPABILITIES["B"]}
    reg = build_registry(roles=("B",)).registry
    specs = dict(getattr(reg, "_specs", {}) or {})
    tools = {name for name, spec in specs.items()
             if "B" in tuple(getattr(spec, "roles", ()) or ())}
    edges = set(C.ALLOWED_EDGES.get("B") or ())
    delegated: dict[str, set[str]] = {
        role: {name for name, spec in specs.items()
               if role in tuple(getattr(spec, "roles", ()) or ())}
        for role in edges}
    return {"actions": actions, "tools": tools, "delegated": delegated}


def _tool_problems(texts: list[str]) -> list[str]:
    face = _action_face()
    bad: list[str] = []
    for text in texts:
        for tok in _tool_tokens(text):
            if tok.startswith("own."):
                if tok[4:] not in face["actions"]:
                    bad.append(f"`{tok}` 不在 B 的动作表里")
                continue
            head, _, tail = tok.partition(".")
            if tok in face["tools"]:
                continue
            if tail in face["delegated"].get(head, set()):
                continue
            bad.append(f"`{tok}` 不在 B 的动作面（工具 / 动作 / 边上的角色工具）里")
    return bad


def test_f_refusal_tools_are_inside_bs_action_face(refusals) -> None:
    """f：拒信里点名的工具/动作 ⊆ B 的动作面；塞一个 B 没有的 ⇒ 红。"""
    texts = [refusals[key]["text"] for key in B_FACING]
    assert _tool_problems(texts) == [], _tool_problems(texts)
    # 反真空：一个 B 没有的动作 / 工具都必须当场红
    assert _tool_problems(texts + ["用 `own.no_such_action(...)` 收工"]), \
        "塞入 B 没有的动作之后仍然绿 ⇒ f 没在量动作面"
    assert _tool_problems(texts + ["用 `table.drop(...)` 收尾"]), \
        "塞入 B 没有的工具之后仍然绿 ⇒ f 没在量动作面"


# ---------------------------------------------------------------- g 对拍

def test_g_prompt_and_refusals_tell_the_same_story(b_face, refusals) -> None:
    """g：三对抽拍 —— 同一条规范在提示词与拒信里不冲突。"""
    pairs = (
        ("refuted 只有证伪通道这一条正路",
         ("证伪通道", "own.refute_by_sign"),
         b_face, refusals["refute_shortcut"]["text"]),
        ("优化副本只有一个入口",
         ("own.open_polish_copy",),
         b_face, refusals["polish_copy"]["text"]),
        ("欠优化不能收工",
         ("欠优化", "收工"),
         b_face, refusals["optimization_gate"]["text"]),
    )
    bad: list[str] = []
    for label, needles, prompt, refusal in pairs:
        for needle in needles:
            if needle not in prompt:
                bad.append(f"{label}：提示词里没有「{needle}」")
            if needle not in refusal:
                bad.append(f"{label}：拒信里没有「{needle}」")
    assert not bad, "\n".join(bad)
    # 冲突面：提示词不许再说「欠优化不是闸」（拒信按闸拦，两处必须同一件事）。
    assert "不是闸" not in b_face, "提示词里还写着「不是闸」—— 与欠优化收工闸冲突"

@pytest.fixture(autouse=True)
def _auto_obligation_fixture_has_no_real_v_sign(monkeypatch):
    """2026-12-22 新口径：自动二阶段只保留给「无真 V 签」的稿（占位签/未签/概念）；
    本文件原有自动路径判据的夹具都按无真签读，真 V 签自产稿的免自动判据见
    tests/test_optimization_targeted_policy.py。"""
    import agentflow.closing as _CL
    monkeypatch.setattr(_CL, "_optimization_auto_required", lambda *a, **k: True)
