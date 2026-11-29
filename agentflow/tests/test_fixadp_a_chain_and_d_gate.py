# -*- coding: utf-8 -*-
"""FIXADP：A 的候选链教法（先回读 + 抽读给 path）与 D 的 `research_questions` 侧门。

## 这一份钉什么（审计 `temp/audit-mad/REPORT.md` §2.2 A6、§2.3 A11、§3.3 D13）

| # | 守什么 | 改前红的样子（审计实测） |
|---|---|---|
| a | 模型可见面（A 的渲染提示词 + 工具面）里没有 `s-0001` 形态；每一条示例槽位都与台账现发的形状一致（形状现算，不手抄） | 工具面示例写着 `slots=["s-0003"]`，而 `lit.stage_add` 发的是裸六位 `000000` ⇒ 照抄示例吃 `all_refused` / `unknown_slot` |
| b | 反真空：把示例改回 `s-0001`（或写成七位 `0000000`）⇒ a 的检查器必须当场报 | 一个恒绿的检查器守不住任何东西 |
| c | A 的三处（政策 / 边界 / 手册）逐处写着「先 `lit.stage_list` 回读」，且口径逐字一致 | 政策的三段没有回读 ⇒ 照政策走必吃整批 `no_readback` |
| d | 同上三处逐处写着 `text.extract` 要给 `path`、且说清相对谁（`library/`） | 缺 `path` ⇒ `no_target`；相对工作区路径 ⇒ `legacy_layout` |
| e | `table.create(table="research_questions")` ⇒ 受控拒，拒信点名 `propose_question` | 不带主键号 + 合法 `kind` ⇒ `ok=True`、台账发号、`list_gaps` 多两行 |
| e2 | 同一洞的口②：`table.update` 也不接这张表，拒信点名 `research.set_status` / `research.write_note` | 手改 `question` / `kind` 能落盘，绕过立行那一刻的校验与状态机 |
| e3 | 同一洞的口③：`table.delete` 也不接，拒信点名 `dropped` | 删一行让 `search_requests.for_question_id` 变悬空引用，而问题台账没有删除这一档 |
| f | 既有合法路径不误伤：`D.propose_question` 照旧落一行，`research.list_gaps` 读得到 | 把闸写成"这张表谁都不许写"会把正路一起关掉 |
| g | 反真空：把三个口共用的那一闸打桩成 `None` ⇒ create / update / delete 必须全部又能落 | 拒可能来自别的参数门，那就不是这条闸在起作用 |
| h | D 的政策（渲染面）点名 `propose_question`，并说"不是 `table.create`" | 政策写着"写进 `research_questions.question` 与 `kind`"，工具面却没有这个写口 |

## 口径为什么不写死"逐字一致"三份字面量

政策 / 边界 / 手册共用 `specs.a.LIT_CHAIN_READBACK_AND_EXTRACT` 一个字面量：一旦有人
只改一处（哪怕只是措辞），c/d 两格就至少有一处命中不到 —— 这正是要红的那件事。
本文件不 import 那句话（import 会让判据跟着字面量一起漂），而是按片段逐处命中；
片段是"这句教了什么"的下限，不是全文快照。

## 为什么 a 要现算槽位形状

`lit.stage_add` 发的是"裸六位"这件事由 `litstage` 决定（`cand_ref` 那一族）。判据若把
`\\d{6}` 抄进来，改号段的人会看到两条读法分家而没有任何东西拦他。所以这里真跑一次
`stage_add`，拿回执里的槽位当形状（`_shape_of`），再拿示例去比 —— 示例是死的、账是活的。
"""
from __future__ import annotations

import pathlib
import re
import sys
import tempfile

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import agentflow.tools.table_tools as TT                          # noqa: E402
from agentflow import agent_prompts as AP                         # noqa: E402
from agentflow.agent_d import AgentD                              # noqa: E402
from agentflow.promptkit import Scope                             # noqa: E402
from agentflow.store import Store                                 # noqa: E402
from agentflow.tools import ROLES, build_for_role, build_registry  # noqa: E402

#: 审计 A12 里那个不存在的形态（`s-` 前缀 + 3–6 位数字）。`s-` 单写（例如"别拼前缀"）
#: 不命中它 —— 判的是"号长什么样"，不是"出现过这个字母"。
S_PREFIX_SLOT = re.compile(r"(?<![A-Za-z0-9])s-\d{3,6}(?![A-Za-z0-9])")

#: 示例里"槽位"那一格：`slot="…"` / `slots=["…","…"]` / `"slot": "…"`。
#: 前导字符要收 `(`（`lit.stage_withdraw(slot=…` 那种），否则整件工具被静默漏量。
_SLOT_FIELD = re.compile(
    r"""(?:^|[\s,{\(\[])(?:slot|slots)\s*[=:]\s*(\[[^\]]*\]|"(?:[^"\\]|\\.)*")""")
_QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"')

#: A 的三处落点（渲染后的段名）：政策 / 边界 / 手册。
THREE_PLACES = ("ROLE_POLICY", "ROLE_BOUNDARY", "SKILLS_INDEX")

#: c 格的口径片段（"先回读"那件事的三样读数：动作、全表视图不记回执、缺了会怎样）。
READBACK_FRAGMENTS = (
    "先回读：`lit.stage_list(request_id=<委托号>, status=\"pending\")`",
    "不记回执",
    "`no_readback`",
)

#: d 格的口径片段（抽读那一格：必填 `path`、相对谁、缺/错各自吃哪个受控码）。
EXTRACT_PATH_FRAGMENTS = (
    "`text.extract(lit_id=\"cand:000000\", path=<那份文件的绝对路径>)`",
    "`path` 必填",
    "相对路径按 `library/` 解",
    "`legacy_layout`",
)


# ====================================================================== 夹具


def _fresh_workspace(prefix: str) -> tuple[pathlib.Path, Store]:
    ws = pathlib.Path(tempfile.mkdtemp(prefix=prefix)) / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    store = Store(ws)
    store.init()
    return ws, store


@pytest.fixture(scope="module")
def registry():
    """A 的工具面（与 `_specs_for` / `tools_lines` 同一个 `for_role` 口径）。"""
    ws, store = _fresh_workspace("fixadp-face-")
    return build_registry(store=store, workspace_root=ws, roles=tuple(ROLES),
                          strict=True).registry


def _a_sections(registry) -> dict[str, str]:
    """A 的渲染面按段取文本（三处落点逐处判，不拿整份提示词糊过去）。"""
    asm = AP.role_prompt_registry("A", registry=registry).assemble(Scope(role="A"))
    return {s.name: s.render(asm.scope) for s in asm.sections}


def _lit_example_codes(registry) -> list[tuple[str, str]]:
    """A 的工具面上每一件工具的 `example_code`（按名字排序；同一件只算一次）。"""
    seen: dict[str, str] = {}
    for role in ("A",):
        for spec in AP._specs_for(role, registry):
            seen.setdefault(str(spec.name), str(getattr(spec, "example_code", "") or ""))
    return sorted(seen.items())


def _slot_values(example_code: str) -> list[str]:
    """一条示例里"槽位"那几格的字面值（`slot=` / `slots=[…]` / `"slot": …`）。"""
    out: list[str] = []
    for m in _SLOT_FIELD.finditer(example_code):
        out.extend(_QUOTED.findall(m.group(1)))
    return out


def _shape_of(slot: str) -> re.Pattern[str]:
    """台账现发的槽位形状 ⇒ 正则（数字位换成 `\\d`，其余原样转义）。"""
    return re.compile("^" + re.sub(r"\d", lambda m: r"\d", re.escape(slot)) + "$")


def _slot_format_problems(items: list[tuple[str, str]], *, real_slot: str) -> list[str]:
    """a 的检查器：每条示例（名字, example_code）⇒ 逐条问题（空 = 全对得上）。"""
    if not real_slot:
        raise AssertionError("没有现算的槽位 ⇒ 这一条判不了（不许把'读不到'当'没问题'）")
    shape = _shape_of(real_slot)
    problems: list[str] = []
    for name, code in items:
        for bad in S_PREFIX_SLOT.findall(code):
            problems.append(f"{name}：示例里出现 {bad!r} —— `s-` 前缀在实现里不存在")
        for value in _slot_values(code):
            if not shape.match(value):
                problems.append(
                    f"{name}：示例槽位 {value!r} 不是台账现发的形状（{real_slot!r}）")
    return problems


def _allocated_slot() -> str:
    """真跑一次 `lit.stage_add`，拿回执里的槽位（形状的唯一来源）。"""
    ws, store = _fresh_workspace("fixadp-slot-")
    (ws / "source").mkdir(parents=True, exist_ok=True)
    (ws / "source" / "probe.pdf").write_bytes(b"%PDF-1.4\n" + b"x" * 64)
    reg = build_for_role("A", store=store, workspace_root=ws).registry
    reg.bound_role = "A"
    res = reg.call("lit.stage_add", request_id="r-000001",
                   entries=[{"title": "槽位形状现算", "url": "source/probe.pdf",
                             "relevance": "探针"}])
    assert res.ok, res.error
    staged = (res.unwrap() or {}).get("staged") or []
    assert staged, f"stage_add 没回 staged[] ⇒ 形状读不到：{res.data!r}"
    return str(staged[0]["slot"])


def _missing_fragments(bodies: dict[str, str], fragments: tuple[str, ...]) -> list[str]:
    """逐处命中：每个落点都必须含每一个片段（空 = 三处口径一致）。"""
    out: list[str] = []
    for place in THREE_PLACES:
        body = bodies.get(place)
        if body is None:
            out.append(f"{place}：渲染面里没有这一段")
            continue
        for frag in fragments:
            if frag not in body:
                out.append(f"{place}：缺「{frag}」")
    return out


def _d_surface(store: Store):
    reg = build_for_role("D", store=store, workspace_root=store.root).registry
    reg.bound_role = "D"
    return reg


#: 审计 D13 那一笔"不带主键号 + 合法 kind"的载荷（改前 ok=True 的那一份）。
RQ_ROW = {"question": "手写一行", "kind": "gap", "status": "open", "priority": "medium"}


# ====================================================================== a / b


def test_a_the_slot_examples_carry_the_shape_the_ledger_hands_out(registry) -> None:
    """a. 渲染面/工具面没有 `s-0001` 形态；示例槽位 == 台账现发的形状（现算）。"""
    real = _allocated_slot()
    prompt = AP.system_prompt("A", registry=registry)
    assert not S_PREFIX_SLOT.search(prompt), (
        f"A 的渲染面上还有 {S_PREFIX_SLOT.findall(prompt)} —— 照抄示例 = 抄一个不存在的号")
    items = _lit_example_codes(registry)
    assert _slot_format_problems(items, real_slot=real) == []
    # 非真空：这一条真的量到了示例（否则"没红"只是"没看"）。
    with_slots = [(n, c) for n, c in items if _slot_values(c)]
    assert len(with_slots) >= 4, with_slots
    # 教的那一句也在面上（"号由谁发、长什么样、别拼前缀"）。
    assert "槽位号由 `lit.stage_add` 分配，形如 `000000`" in prompt
    assert "别自己拼前缀" in prompt


def test_b_a_hand_written_prefix_turns_the_slot_check_red() -> None:
    """b. 反真空：示例改回 `s-0001` ⇒ a 的检查器当场报；写错位数同样报（不是只认前缀）。"""
    real = _allocated_slot()
    assert _slot_format_problems(
        [("lit.stage_reject",
          'lit.stage_reject(slots=["s-0003"], reason_code="rejected_off_topic")')],
        real_slot=real)
    assert _slot_format_problems(
        [("lit.stage_reject",
          'lit.stage_reject(slots=["000003"], reason_code="rejected_off_topic")')],
        real_slot=real) == []
    assert _slot_format_problems(
        [("lit.stage_reject",
          'lit.stage_reject(slots=["0000000"], reason_code="rejected_off_topic")')],
        real_slot=real)


# ====================================================================== c / d


def test_c_the_three_places_all_teach_the_stage_list_readback(registry) -> None:
    """c. 政策 / 边界 / 手册逐处写着「先 `lit.stage_list` 回读」（含全表视图不记回执）。"""
    bodies = _a_sections(registry)
    assert _missing_fragments(bodies, READBACK_FRAGMENTS) == []


def test_d_the_three_places_all_teach_the_extract_path_and_its_base(registry) -> None:
    """d. 同上三处逐处写着 `text.extract` 要给 `path`、且说清相对谁（`library/`）。"""
    bodies = _a_sections(registry)
    assert _missing_fragments(bodies, EXTRACT_PATH_FRAGMENTS) == []


def test_c2_dropping_the_sentence_from_one_place_turns_the_place_check_red(registry) -> None:
    """c/d 的反真空：从任一落点抽掉那一句 ⇒ 同一个逐处检查器必须点名那一处。"""
    bodies = _a_sections(registry)
    readback = "先回读：`lit.stage_list(request_id=<委托号>, status=\"pending\")`"
    extract = "`text.extract(lit_id=\"cand:000000\", path=<那份文件的绝对路径>)`"
    for place in THREE_PLACES:
        mutated = dict(bodies)
        mutated[place] = mutated[place].replace(readback, "")
        missing = _missing_fragments(mutated, READBACK_FRAGMENTS)
        assert any(place in line for line in missing), (place, missing)
        mutated_d = dict(bodies)
        mutated_d[place] = mutated_d[place].replace(extract, "")
        missing_d = _missing_fragments(mutated_d, EXTRACT_PATH_FRAGMENTS)
        assert any(place in line for line in missing_d), (place, missing_d)


def test_c3_the_shared_sentence_is_one_literal_not_three_paraphrases(registry) -> None:
    """三处口径逐字一致：整份渲染面上，那句共用的字面量恰好出现三次（每处一次）。"""
    prompt = AP.system_prompt("A", registry=registry)
    marker = ("先回读：`lit.stage_list(request_id=<委托号>, status=\"pending\")` 把自己刚写进"
              "列表的那一份清单读回来")
    assert prompt.count(marker) == 3, prompt.count(marker)


# ====================================================================== e / f / g


def test_e_table_create_on_research_questions_is_refused_by_name(tmp_path: pathlib.Path) -> None:
    """e. 侧门关上（口① `table.create`）：受控拒，拒信点名 `propose_question`。"""
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    store = Store(ws)
    store.init()
    reg = _d_surface(store)
    got = reg.call("table.create", table="research_questions", row=dict(RQ_ROW))
    assert not got.ok, got
    assert (got.meta or {}).get("kind") == TT.RESEARCH_QUESTIONS_ARE_PROPOSED_BY_ACTION, got.meta
    text = str(got.error or "")
    assert "propose_question" in text, text
    assert "table.create" in text, text
    assert store.rows("research_questions") == [], "被拒的一笔不许留下半行"


def test_e2_table_update_on_research_questions_is_refused_by_name(tmp_path: pathlib.Path) -> None:
    """e2. 同一洞的口②：`table.update` 也不接这张表，拒信点名 `research.set_status`。"""
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    store = Store(ws)
    store.init()
    reg = _d_surface(store)
    # 先经正路立一行，再试通用改行（否则"改不动"可能只是"那一行不存在"）。
    assert AgentD(store).propose_question(question="群为什么可交换？", kind="gap")["ok"]
    got = reg.call("table.update", table="research_questions", id="000000",
                   patch={"question": "手改成另一条", "kind": "conjecture"})
    assert not got.ok, got
    assert (got.meta or {}).get("kind") == TT.RESEARCH_QUESTIONS_ARE_PROPOSED_BY_ACTION, got.meta
    text = str(got.error or "")
    assert "research.set_status" in text and "research.write_note" in text, text
    row = store.rows("research_questions")[0]
    assert row["question"] == "群为什么可交换？", "被拒的一笔不许改到盘上那一行"
    assert row["kind"] == "gap", row


def test_e3_table_delete_on_research_questions_is_refused_by_name(
        tmp_path: pathlib.Path) -> None:
    """e3. 同一洞的口③：`table.delete` 也不接，拒信点名 `dropped`（问题没有删除这一档）。"""
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    store = Store(ws)
    store.init()
    reg = _d_surface(store)
    assert AgentD(store).propose_question(question="群为什么可交换？", kind="gap")["ok"]
    got = reg.call("table.delete", table="research_questions", id="000000")
    assert not got.ok, got
    assert (got.meta or {}).get("kind") == TT.RESEARCH_QUESTIONS_ARE_PROPOSED_BY_ACTION, got.meta
    assert "dropped" in str(got.error or ""), got.error
    assert len(store.rows("research_questions")) == 1, "被拒的一笔不许删掉那一行"


def test_f_the_sanctioned_action_still_writes_a_question_row(tmp_path: pathlib.Path) -> None:
    """f. 不误伤：`D.propose_question` 照旧落一行，`research.list_gaps` 当场读得到。"""
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    store = Store(ws)
    store.init()
    agent = AgentD(store)
    got = agent.propose_question(question="哪些 (m,k) 存在无限 R(m,k)-例子？",
                                kind="gap", priority="high",
                                gap_reason="本地书架上还没有这一族关系")
    row = got if isinstance(got, dict) else got.to_dict()
    assert row.get("ok") is True, row
    assert row.get("question_id"), row
    reg = _d_surface(store)
    gaps = reg.call("research.list_gaps")
    assert gaps.ok, gaps.error
    assert (gaps.data or {}).get("count") == 1, gaps.data
    assert reg.call("table.count", table="research_questions").data == 1


def test_g_lifting_the_side_gate_makes_the_same_writes_succeed(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g. 反真空：把三个口共用的那一闸打桩成 `None` ⇒ create / update / delete 全部又能落。

    一次打桩覆盖三个口，是因为三个口共用同一处判据（`_research_questions_write_refusal`）：
    任一口的"拒"若另有来路，这里就会红。
    """
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    store = Store(ws)
    store.init()
    reg = _d_surface(store)
    assert not reg.call("table.create", table="research_questions", row=dict(RQ_ROW)).ok
    monkeypatch.setattr(TT, "_research_questions_write_refusal", lambda **kw: None)
    created = reg.call("table.create", table="research_questions", row=dict(RQ_ROW))
    assert created.ok, created.error
    assert store.rows("research_questions"), "打桩之后必须真的落一行（否则 e 的'拒'另有来路）"
    updated = reg.call("table.update", table="research_questions", id=str(created.data),
                       patch={"question": "打桩之后改一行"})
    assert updated.ok, updated.error
    deleted = reg.call("table.delete", table="research_questions", id=str(created.data))
    assert deleted.ok, deleted.error
    assert store.rows("research_questions") == [], "打桩之后 delete 也必须真的删掉"


# ====================================================================== h


def test_h_d_policy_names_propose_question_on_the_rendered_face() -> None:
    """h. D 的政策（渲染面）点名 `propose_question`，并说清「不是 `table.create`」。"""
    ws, store = _fresh_workspace("fixadp-d-")
    reg = build_registry(store=store, workspace_root=ws, roles=tuple(ROLES),
                         strict=True).registry
    asm = AP.role_prompt_registry("D", registry=reg).assemble(Scope(role="D"))
    bodies = {s.name: s.render(asm.scope) for s in asm.sections}
    policy = bodies.get("ROLE_POLICY")
    assert policy, "D 的渲染面里没有 ROLE_POLICY 段"
    assert "`D.propose_question`" in policy, "D 的政策没点名 propose_question"
    assert "不是 `table.create`" in policy, "D 的政策没把 table.create 这条侧门说清"

