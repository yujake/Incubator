# -*- coding: utf-8 -*-
"""FIXCROSS 的三条修路判据（2026-11-28）。

三条都来自 `temp/audit-cross/REPORT.md` 的现场读数，每条都配反真空：

| # | 判据 | 反真空（摘掉修复 ⇒ 红） |
|---|---|---|
| a | `table.create(experiments, method="formal")` 受控拒，拒信点名 `formal.record` | b |
| c | `created_by` 写的是写这一行的那支笔（L 造 ⇒ L，不是 schema 缺省 `agent-E`） | —— |
| d | 11 份模型可见渲染面里没有 `work/C/<…>` 旧落点 | e |
| f | 提示词里说的 C 落点 == `persist()` 的真实返回（现算） | —— |
| g | 生产装配（不传 `actor`）下 C 写自己的稿不被保留表误拒，写别人的仍拒 | —— |
| h | `COLLAB_BOARD` 的"收口方式"数量 == `len(schema.ITEM_CLOSES)`（现算、不写死） | 词表加到 4 ⇒ 文字必须跟着变 |
| i | `LOOP_SHAPE_10` 对 C 的解释是 `edges=()`（不再用"只读那一档"） | 旧句塞回 ⇒ 红 |
| j | C 的 §10「手」在渲染面与声明面同一份、且列出 4 条写口 | 旧绝对句塞回 ⇒ 红 |

现场复算（R1）与彩排读数在 `temp/fixcross/REPORT.md`；
探针 `temp/fixcross/probe_baseline.py` / `probe_rehearsal.py`（产物 `_baseline.json` /
`_rehearsal.json`）。
"""
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from agentflow import agent_prompts as AP
from agentflow import conductor as CD
from agentflow import manuscriptfamily as MFAM
from agentflow import schema as S
from agentflow.agent_c._support import AnalysisReport
from agentflow.agentspec import builtin_registry
from agentflow.promptkit import Scope
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import fs_tools as FT
from agentflow.tools import table_tools as TT

ALL_ROLES = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: 能召唤 C 的角色（= 伙伴表里抄了 C 的 `deliverable` 的那些）；现算，不手抄。
C_PARTNER_ROLES = frozenset(AP.partners_in("C"))

#: 审计探针用的那一份伪造行（`temp/audit-cross/probe_runtime.py` 逐字同形）。
FORMAL_ROW = {
    "claim": "probe", "claim_key": "probe", "method": "formal",
    "evidence_kind": "proof", "result": "supports", "negation_kind": "not_proved",
    "verifier_output": "fake output", "verifier_subject_key": "probe",
    "code_path": "code/formal/x.lean", "code_hash": "0" * 64,
}

#: 同一形状的合法（非形式化）行：这道闸只该拦 `formal`。
NUMERIC_ROW = {
    "claim": "probe", "claim_key": "probe", "method": "numeric",
    "evidence_kind": "cross_check", "result": "inconclusive",
    "negation_kind": "not_searched_here", "verifier_output": "", "verifier_subject_key": "",
    "code_path": "code/numeric/x.py", "code_hash": "0" * 64,
}


def _ws(tmp_path: Path) -> tuple[Store, Path]:
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    return st, root


def _faces(st: Store, root: Path, *, actor: str = "") -> dict[str, str]:
    """11 份模型可见渲染面（与审计同一读法：`role_prompt_registry(...).render`）。"""
    build = build_registry(store=st, workspace_root=root, strict=True,
                           **({"actor": actor} if actor else {}))
    return {
        role: AP.role_prompt_registry(role, registry=build.registry).render(
            Scope(role=role))
        for role in ALL_ROLES
    }


def _bound_ctx(reg, tool_name: str, ctx_cls):
    """注册表里某个工具被绑定的 ctx（用来读装配期真的注入了什么）。"""
    spec = reg.get(tool_name)
    for arg in getattr(spec.handler, "args", ()) or ():
        if isinstance(arg, ctx_cls):
            return arg
    raise AssertionError(f"{tool_name} 的 handler 上没有绑 {ctx_cls.__name__}")


def _create_handler(build):
    """`table.create` 的 handler（已绑 ctx）。

    为什么判据要能直接调 handler：2026-11-28 并发路（FIXCONN-7）把 L 的通用表写口
    整组移出了 L 的面（`NO_GENERIC_TABLE_WRITE_ROLES`）。于是"L 走 registry 调
    `table.create`"这一条已经不成立（受控拒是 `role_denied`，不是我们这道闸）。
    这道闸仍然必须存在，且要对"面上还有 `table.create` 的角色"（E/F/G/A/B/D）生效；
    判据同时钉两端：L 的 handler 身份调用 + E 的 registry 调用都必须被同一道闸拒。
    """
    return build.registry.get("table.create").handler


# ---------------------------------------------------------------- a / b


def test_a_table_create_refuses_formal_evidence(tmp_path):
    """a：`table.create(experiments, method=formal)` 伪造 ⇒ 受控拒、点名 `formal.record`。

    两端：
    ① L 的 handler（面的移除是另一条路，handler 仍不许造 formal 行）；
    ② E 走 registry（E 面上确实还有 `table.create`）—— 同一道闸必须也拦得住。
    """
    st, root = _ws(tmp_path)
    # 生产口径：不传 actor（actor 缺省 "tool"；身份由 calling_as 挂）
    build = build_registry(store=st, workspace_root=root, strict=True)
    with CD.calling_as("t-000001", "L"):
        got = _create_handler(build)(table="experiments", row=dict(FORMAL_ROW))
    assert got.ok is False, ("这是审计实测的伪造形态（`_runtime.json`）：它必须被拒", got.data)
    assert "formal.record" in str(got.error), (
        "拒信没有点名唯一写口 `formal.record` —— 模型只会换个写法重试", got.error)
    assert (got.meta or {}).get("kind") == TT.FORMAL_EVIDENCE_VIA_RECORD, got.meta

    # E 面上有 `table.create`（实测），同一笔伪造也必须被同一道闸拒。
    with CD.calling_as("t-000001", "E"):
        forged_e = build.registry.call("table.create", role="E", table="experiments",
                                      row=dict(FORMAL_ROW))
    assert forged_e.ok is False, ("E 面上的 table.create 也能造 formal 行 ⇒ 闸只堵了 L",
                                  forged_e.data)
    assert "formal.record" in str(forged_e.error), forged_e.error
    # 零写入：一个字节都不该落，连号都不该发
    assert st.rows("experiments") == [], "被拒的这一笔仍然落了一行"


def test_b_anti_vacuum_removing_the_refusal_lets_the_forgery_through(tmp_path, monkeypatch):
    """b：把这道拒摘掉 ⇒ 同一次伪造又 `ok=True`（a 当场红）。"""
    st, root = _ws(tmp_path)
    monkeypatch.setattr(TT, "_formal_evidence_refusal", lambda table, payload: None)
    build = build_registry(store=st, workspace_root=root, strict=True)
    with CD.calling_as("t-000001", "L"):
        got = _create_handler(build)(table="experiments", row=dict(FORMAL_ROW))
    assert got.ok is True, ("摘掉闸之后仍然被拒 ⇒ b 不是反真空（另有东西在拦）", got.error)
    assert len(st.rows("experiments")) == 1, "摘掉闸之后没落行 ⇒ 这一格测的不是那道闸"


# ---------------------------------------------------------------- c


def test_c_created_by_is_the_writer_not_the_schema_default(tmp_path):
    """c：用 L 的身份造一行 ⇒ `created_by` 写 L，不是 schema 缺省 `agent-E`。

    生产口径：装配不传 actor，身份由 `calling_as(instance="L1")` 挂 —— 改前这一格
    会落成 schema 缺省 `agent-E`（审计实测）。
    """
    st, root = _ws(tmp_path)
    build = build_registry(store=st, workspace_root=root, strict=True)
    with CD.calling_as("t-000001", "L", instance="L1"):
        got = _create_handler(build)(table="experiments", row=dict(NUMERIC_ROW))
    assert got.ok is True, got.error
    row = st.rows("experiments")[0]
    assert row["created_by"].startswith("agent-L"), (
        "写这一行的是 L，`created_by` 却写成了别人（改前是 schema 缺省 agent-E）",
        row["created_by"])
    assert row["created_by"] != "agent-E", row
    assert row["owner_task"] == "t-000001", row


# ---------------------------------------------------------------- d / e


def test_d_model_visible_faces_have_no_old_c_landing(tmp_path):
    """d：11 份渲染面里不再出现 `work/C/<…>` 形态的旧落点（7 份曾经抄着它）。"""
    st, root = _ws(tmp_path)
    faces = _faces(st, root)
    assert sum(len(t) for t in faces.values()) > 500_000, (
        "渲染面小得不像 11 个角色的提示词 ⇒ 没渲出来，d 会真空绿")
    hits = {role: re.findall(r"work/C/<[^>]*>", text)
            for role, text in faces.items()}
    assert all(not v for v in hits.values()), (
        "这些渲染面还在教旧落点 `work/C/<report_id>-<kind>.md`：",
        {r: v[:2] for r, v in hits.items() if v})
    # C 的旧落点有三处来源（交付物 / 动作说明 / 手册），一处都不许留
    assert "work/C/" not in faces["C"], faces["C"].count("work/C/")


def test_e_anti_vacuum_putting_the_old_landing_back_turns_d_red(tmp_path, monkeypatch):
    """e：把旧落点塞回一处（`ROLE_BRIEFS["C"].deliverable`）⇒ d 的读法当场点名。"""
    st, root = _ws(tmp_path)
    brief = AP.ROLE_BRIEFS["C"]
    old = ("形态：`analysis_reports` 一行"
           "（你的登记动作 `handle` / `gaps` 落库）+ `work/C/<report_id>-<kind>.md`；")
    monkeypatch.setitem(AP.ROLE_BRIEFS, "C", replace(brief, deliverable=old))
    faces = _faces(st, root)
    flagged = [role for role, text in faces.items() if "work/C/<report_id>" in text]
    # C 自己 + 6 份 PARTNERS 抄了它（B/D/F/G/L/M）—— 一处改动影响 7 份，这条判据
    # 必须能看见"影响面"而不是只看见 C。
    assert "C" in flagged, "塞回旧落点之后 C 自己的渲染面竟然干净 ⇒ e 不是反真空"
    assert len(flagged) >= 2, ("塞回一处却只影响一个角色 ⇒ PARTNERS 的传播面没被读到",
                               flagged)


# ---------------------------------------------------------------- f


def test_f_c_prompt_landing_equals_persist_return(tmp_path):
    """f：提示词里说的 C 落点 == `persist()` 的真实返回（现算，不抄字符串）。"""
    st, root = _ws(tmp_path)
    settled = AnalysisReport(kind="proof_chain", summary="判据", markdown="# 正文\n").persist(
        st, actor="agent-C-C1")
    rel = settled["markdown_path"]
    want = f"{MFAM.dir_of('c-analysis')}/{MFAM.prefix_of('c-analysis')}"
    # ① 真实返回的形状（现算的那一份）
    assert rel.startswith(want), (f"persist() 的落点不是 {want}…", rel)
    assert re.fullmatch(re.escape(want) + r"\d{4,6}\.md", rel), rel
    # ② 提示词里说的落点必须与 ① 同一个目录 + 同一个族前缀
    faces = _faces(st, root)
    assert want in AP.ROLE_BRIEFS["C"].deliverable, (
        f"C 的 deliverable 里读不到 persist() 的真实落点 {want}…",
        AP.ROLE_BRIEFS["C"].deliverable)
    assert want in faces["C"], (
        f"C 的提示词里读不到 persist() 的真实落点 {want}…", rel)
    # PARTNERS 那几份抄的是同一句（2026-11-28 SHAREDDEDUP 起：交付物住
    # `PARTNER_DELIVERABLES` 共用段，伙伴行只留指针）：谁能召唤 C，谁的那一行
    # `- 交付 \`C\`：…` 就必须是同一个落点。
    partners = []
    for role in ALL_ROLES:
        for line in AP.partner_delivery_lines(role):
            if line.startswith("- 交付 `C`："):
                partners.append(role)
                assert want in line, (
                    f"{role} 的伙伴交付段里 C 的落点不是 persist() 的真实落点 {want}", line)
                assert "work/C/" not in line, (role, line)
    assert C_PARTNER_ROLES <= set(partners), (
        "抄 C 交付物的伙伴段少了角色（这条判据的传播面失去对象）",
        sorted(C_PARTNER_ROLES - set(partners)))


# ---------------------------------------------------------------- g


def test_g_c_writes_its_own_manuscript_under_production_assembly(tmp_path):
    """g：生产装配（`build_registry` 不传 `actor`）下，C 写自己的稿能落、写别人的仍拒。

    改前这条闸整条看 `ctx.actor`：生产不传它（缺省 `"tool"`）⇒ 闸不生效。
    修法见 `fs_tools._c_writer_actor`（谁按调用上下文现读）。
    """
    st, root = _ws(tmp_path)
    # 生产口径：不传 actor（与 host.wired_tool_registry / cli.py 同形）
    build = build_registry(store=st, workspace_root=root, strict=True)
    fs_ctx = _bound_ctx(build.registry, "fs.write", FT.FsContext)
    assert fs_ctx.actor == "tool", (
        "夹具前提变了：生产装配现在会传 actor ⇒ 这份判据的前提要重写", fs_ctx.actor)

    own = AnalysisReport(kind="proof_chain", summary="自己的", markdown="# 自己的\n").persist(
        st, actor="agent-C-C1")
    other = AnalysisReport(kind="paths", summary="别人的", markdown="# 别人的\n").persist(
        st, actor="agent-C-C2")
    own_rel, other_rel = own["markdown_path"], other["markdown_path"]

    with CD.calling_as("t-000002", "C", instance="C1"):
        build.registry.call("fs.read", role="C", path=own_rel)
        wrote = build.registry.call("fs.write", role="C", path=own_rel,
                                    content="# 改后\n", overwrite=True)
    assert wrote.ok is True, (
        "生产装配下 C 写自己登记过的稿被拒了（保留表 / 归属闸误伤）", wrote.error)
    assert (root / own_rel).read_text(encoding="utf-8").startswith("# 改后")

    with CD.calling_as("t-000002", "C", instance="C1"):
        build.registry.call("fs.read", role="C", path=other_rel)
        steal = build.registry.call("fs.write", role="C", path=other_rel,
                                    content="# 抢写\n", overwrite=True)
    assert steal.ok is False, ("生产装配下 C 抢写了另一个实例的稿 —— 归属闸没生效",
                               other_rel)
    assert (steal.meta or {}).get("kind") in (FT.C_OWN_MANUSCRIPT_KIND,
                                              "c_may_only_write_its_own_manuscript"), \
        steal.meta
    assert "000002" in str(steal.error) or "不在你的登记清单里" in str(steal.error), \
        steal.error


# ---------------------------------------------------------------- h


def test_h_collab_board_close_count_is_computed(tmp_path, monkeypatch):
    """h：`COLLAB_BOARD` 的"收口方式"数量 == `len(schema.ITEM_CLOSES)`（现算）。"""
    text = AP.collab_board_text()
    n = len(S.ITEM_CLOSES)
    assert n == 3, ("schema.ITEM_CLOSES 的数量变了 ⇒ 这条判据的期望要跟着改", S.ITEM_CLOSES)
    assert f"收口方式有 {n} 种" in text, (
        f"这一段没有按现算的 {n} 种写（改前写死「只有两种」而枚举是 3 个）", text)
    for close in S.ITEM_CLOSES:
        assert f"`{close}`" in text, (f"收口方式 {close} 不在这一段里", close)
    # 反真空：词表长到 4 个 ⇒ 文字必须跟着长（不是抄的）
    monkeypatch.setattr(S, "ITEM_CLOSES", S.ITEM_CLOSES + ("judgefake",))
    grown = AP.collab_board_text()
    assert f"收口方式有 {len(S.ITEM_CLOSES)} 种" in grown, (
        "schema.ITEM_CLOSES 变了而这一段没变 ⇒ 数量是写死的", grown)
    assert "`judgefake`" in grown, grown


# ---------------------------------------------------------------- i


#: `LOOP_SHAPE_10`（"让一个子代理退役"那一条）在 `LOOP_PROTOCOL` 里的块。
def _shape_10() -> str:
    text = AP.LOOP_PROTOCOL
    start = text.index("10) 让一个子代理退役")
    end = text.index("\n\n规则：", start)
    return text[start:end]


def _shape_10_problems(text: str) -> list[str]:
    """这段对"谁没有 `retire_child`"的解释与实现不一致的地方（空 = 一致）。"""
    out: list[str] = []
    if "只读那一档" in text:
        out.append("还在用「只读那一档」解释 C 没有 retire_child：C 有 4 条登记写口，"
                   "真正原因是 edges=()（`conductor_tools._parent_roles`）")
    if "edges=()" not in text and "没有出边" not in text:
        out.append("没有写出 C/V 的真正原因：没有出边（edges=()）⇒ 当不了父")
    if "C" not in text or "V" not in text:
        out.append("没有点名没有出边的两个角色（C / V）")
    return out


def test_i_loop_shape_10_explains_c_by_no_out_edges():
    """i：`LOOP_SHAPE_10` 对 C 的解释与 `edges=()` 一致（11/11 都渲染这一段）。"""
    got = _shape_10()
    assert _shape_10_problems(got) == [], _shape_10_problems(got)
    # 反真空：把旧句塞回 ⇒ 读法必须点名
    old = got.replace("**C 与 V 没有出边**（`edges=()`）",
                      "（只读那一档：C / H / V）")
    assert old != got, "夹具前提：新正文里有那一句可回灌"
    assert _shape_10_problems(old), "旧句塞回之后读法还是空的 ⇒ i 是橡皮图章"


# ---------------------------------------------------------------- j（追加：C 的 #10）


def test_j_c_hand_line_matches_the_four_write_mouths(tmp_path):
    """j：C 的 §10「手」在渲染面（`FACULTY_LOCAL`）与声明面（`specs/c.py`）同一份，
    且口径与 4 条写口一致（自己的稿能写 / 别人的受控拒 / 数据表不许写）。

    这一条是 FIXCROSS ② 的第二半：改前 `agent_prompts.FACULTY_LOCAL[("C","手")]` 是
    `specs/c.py` 的第二份副本，只改声明面到不了模型（FIXCONN-7 报的漏改）。
    """
    spec = builtin_registry().get("C")
    hand = str(spec.local_notes["手"])
    assert AP.FACULTY_LOCAL[("C", "手")] == hand, (
        "渲染面那一份与声明面逐字不等（模型读的还是旧口径）",
        AP.FACULTY_LOCAL[("C", "手")], hand)
    assert "数据面写是结构禁止的" not in hand, hand
    assert "数据面上没有写工具" in hand, hand
    for mouth in ("analysis.register_report", "analysis.edit_report", "fs.write", "fs.edit"):
        assert f"`{mouth}`" in hand, (f"#10 没列 C 的写口 {mouth}", hand)
    assert "别人的稿" in hand and "数据表" in hand, hand

    st, root = _ws(tmp_path)
    face = _faces(st, root)["C"]
    assert "数据面写是结构禁止的" not in face, "渲染面里旧绝对句还在"
    assert AP.FACULTY_LOCAL[("C", "手")] in face, "渲染面里读不到 #10 的新口径"
