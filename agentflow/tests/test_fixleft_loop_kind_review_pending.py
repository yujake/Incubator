# -*- coding: utf-8 -*-
"""修路批（2026-11-28）的四条：无出边角色的 LOOP_SHAPE 残桩 / C 的 kind 枚举 /
H 的 `review.scan_text_integrity` 摘件 / pending 文件名取正文 sha。

来源是两份只读审计的现场读数（每条都先复算过，读数在 `temp/fixleft/REPORT.md`）：

| 条 | 审计依据 | 改后口径 | 本文件判据 |
|---|---|---|---|
| ① | `temp/audit-cross/REPORT.md` §七 第 7 条：`agent_prompts.loop_protocol_for` 只处理 2/2b，C/V 读到 1,896 字的 8) / 9) / 10)（名册 / 停下级 / 销下级 + "在飞 ⇒ 等它收工"），而 C/V 的 `edges=()` | 出边为空的角色把 8/9/10 换成"这一档你用不到 + 没有下级时你怎么收工"的三段残桩（块数仍 15） | a（无派活/等下级指令）、b（字数下降）、c（反真空：换回完整协议 ⇒ a 红） |
| ② | 同报告 §七 第 8 条：`specs/c.py` 边界第 2 条的 `kind` 枚举写死四个，缺 C 自己的主战 `proof_chain` | 枚举从 `schema.REPORT_KINDS` 现算（`analysis_tools.REPORT_KINDS` 是同一份） | d（枚举 == `REPORT_KINDS`，现算）、e（反真空：漏一个 ⇒ d 红） |
| ③ | `temp/audit-ghv/REPORT.md` §6 第 5 条：L68「别一件一件去要旧工具」与面内 `review.scan_text_integrity` 打架（真机 15 次、正文教法 0 次），而 `review.scan` 的 `kinds` 已含 `text_integrity` | 摘件（声明 + 装配清单一起摘），教法改成统一入口 | f（H 面无该件、面没被删空）、g（真跑一次 `review.scan(kinds=["text_integrity"])`，六类读数与旧实现逐格相同） |
| ④ | 同报告 §6 第 1 条后半：`v_pending_write.py` 的 `key = obj or sha` ⇒ 只改抬头就换一叠台账（真机 `bc95f478…` / `e2374d07…`；34 份 pending 台账全部按载体 sha 命名） | 文件名取正文 sha（`proofregistry.proof_sha`，与 V 签同一把）；载体 sha 只写进行里 | h（只改抬头 ⇒ 同一文件）、i（正文改一字 ⇒ 换文件）、j（反真空：换回载体 sha 命名 ⇒ h 红） |

## 三态与三条纪律

- 每条判据都先断言读数拿得到（面非空 / 文件在盘 / 调用 `ok`），拿不到不许当通过；
- 每条"某某不出现"都配一条反真空（c / e / j 把旧形态塞回，或者先把"该在的"钉住）；
- 刻意不读被测常量当判据的两端：`a` 的禁用句逐字另写（不从 `agent_prompts` 拼），
  `d` 的期望值从 `analysis_tools.REPORT_KINDS` 现算（不抄 `hottest|paths|…`）。
"""
from __future__ import annotations

import dataclasses
import json
import pathlib
import re
from typing import Any

import pytest

from agentflow import agent_prompts as AP
from agentflow import capabilities as C
from agentflow import leanscope as LS
from agentflow import schema as S
from agentflow import verifications as VR
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import analysis_tools as AT
from agentflow.tools import review_tools as RT

ALL_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: ① 的禁用句：旧 8) / 9) / 10) 三段里"派给下级 / 等下级的收工"的指令。
#:
#: 逐字另写（不 import `agent_prompts._LOOP_EDGELESS_SHAPE_BLOCKS`）：读被测常量的判据
#: 会跟着被测文本一起变好。每一条在改前都出现在 C/V 的整份渲染面里（9 条断言里
#: 至少 8 条），所以整面扫是有效的，不是只扫循环协议那一段。
FORBIDDEN_SUBORDINATE = (
    "父决定",
    "等它收工",
    "销号是父的决定",
    "第一道闸是",
    "名册名来自",
    "看自己的名册（**只读**",
    "让一个子代理**停下当前那一轮**",
    "让一个子代理退役（**父决定**",
    "每个父只看得到",
)
#: 改后残桩里必须读到的那一句（"没有下级时你怎么收工"）。
WORK_WITHOUT_CHILD = "没有下级时你怎么收工"

#: ① 的三个块名（块数 15 的块名表里那三个）。
SHAPE_NAMES = ("LOOP_SHAPE_08", "LOOP_SHAPE_09", "LOOP_SHAPE_10")

#: ② 的那一句在渲染面里的形态（`kind` 从 `a|b|c` 里挑）。
_KIND_ENUM = re.compile(r"`kind` 从 `([a-z_|]+)` 里挑")


@pytest.fixture(scope="module")
def env(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """生产同形装配 + 真渲染（Lean 开档：关档时 L 不在 `for_role` 里，面会变窄）。"""
    assert LS.lean_on() is True, (
        "这一套判据要 Lean 开着（L 只在开档存在）；套件基线见 conftest.py 导入期那行")
    root = tmp_path_factory.mktemp("fixleft") / "ws"
    store = Store(root)
    store.init()
    build = build_registry(store=store, workspace_root=root, strict=True)
    return {"root": root, "store": store, "registry": build.registry}


def _render(role: str, reg: Any) -> str:
    """这个角色这一趟的渲染面（与 `agent_loop` 同一条 `system_prompt` 路径）。"""
    return AP.system_prompt(
        role, registry=reg,
        toolchain_facts=AP.toolchain_facts_text(),
        toolchain_formal=AP.toolchain_formal_text(),
    )


def _edgeless(roles: tuple[str, ...] = ALL_ROLES) -> list[str]:
    """一个伙伴都唤不动的角色（从 `capabilities.ALLOWED_EDGES` 现算，不写死名字）。"""
    return [r for r in roles if not C.ALLOWED_EDGES.get(r, ())]


def _sections(role: str) -> dict[str, str]:
    """`loop_protocol_for(role)` 按空行切出的 15 块（名字 → 正文）。"""
    return {name: text for name, text in
            ((s.name, s.text) for s in AP._block_sections(
                AP.loop_protocol_for(role), AP._LOOP_BLOCK_NAMES))}


def _forbidden_hits(text: str) -> dict[str, int]:
    return {ph: text.count(ph) for ph in FORBIDDEN_SUBORDINATE if text.count(ph)}


# ============================================================ ① a / b / c 无出边残桩


def test_a_an_edgeless_role_reads_no_subordinate_instructions(env: dict[str, Any]) -> None:
    """a：C / V 的渲染面里不出现"派给下级 / 等下级收工"的指令，且保留"用不到"的残桩。

    反真空：先断言"有出边的角色里这些句子还在"（H 今天有 A/E 两条出边）—— 否则
    "C/V 里没有"可以被"这段文本被全局删掉了"骗过。
    """
    edgeless = _edgeless()
    assert edgeless, "没有任何出边为空的角色 ⇒ 这一条判据没有对象（真空）"
    capable = [r for r in ALL_ROLES if C.ALLOWED_EDGES.get(r, ())]
    assert capable, "没有任何有出边的角色 ⇒ 反真空那一半没有对象"

    # 反真空：旧 8/9/10 的正文仍在有出边角色的协议里（H 拿的是完整那三块）。
    h_sections = _sections("H")
    for name in SHAPE_NAMES:
        assert _forbidden_hits(h_sections[name]), (
            f"反真空失效：H 的 {name} 里已经读不到旧指令句 ⇒ 「C/V 里没有」证明不了什么")

    for role in edgeless:
        text = _render(role, env["registry"])
        assert _forbidden_hits(text) == {}, (
            f"{role} 的渲染面里还有「派给下级 / 等下级」的指令：{_forbidden_hits(text)}")
        sections = _sections(role)
        for name in SHAPE_NAMES:
            assert "这一档你用不到" in sections[name], (
                f"{role} 的 {name} 不是残桩（改回完整协议了？）：{sections[name][:80]!r}")
        assert WORK_WITHOUT_CHILD in sections["LOOP_SHAPE_10"], (
            f"{role} 的 10) 残桩里没有「{WORK_WITHOUT_CHILD}」—— 删了派活段落却没教怎么收工")
        assert "十一种形状" in text, f"{role} 的表头「十一种形状」没了（残桩不该动表头）"


def test_b_the_edgeless_loop_protocol_really_shrinks(env: dict[str, Any]) -> None:
    """b：C / V 那一版协议的总字数下降，且两端都钉住（旧三块 ≥ 1800、残桩 ≤ 500）。

    为什么不写死"改后 == 6769"：那个数字会随任何一段文本漂；这里钉的是结构——
    旧三块仍是 `LOOP_PROTOCOL` 里那 1,896 字（有出边的角色还在读），而 C/V 那一版
    把它们换成了 ≤500 字，于是总长至少少 1,500。
    """
    old = AP._LOOP_EDGELESS_SHAPE_BLOCKS
    assert len(old) == 3, old
    old_chars = sum(len(b) for b in old)
    assert old_chars >= 1800, f"旧 8/9/10 只有 {old_chars} 字 ⇒ 这条判据的基数不对"
    stub = AP._LOOP_EDGELESS_SHAPES_STUB
    assert len(stub) <= 500, f"残桩 {len(stub)} 字，比它替掉的 1,896 字没少多少"
    assert old_chars - len(stub) >= 1500, (old_chars, len(stub))

    full = len(AP.LOOP_PROTOCOL)
    for role in _edgeless():
        got = len(AP.loop_protocol_for(role))
        assert got <= full - 1500, (
            f"{role} 那一版协议 {got} 字（完整版 {full}）—— 8/9/10 没换成残桩")


def test_c_reverting_the_stub_turns_a_red(
        env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """c（反真空）：把残桩换回完整协议 ⇒ a 必须红。

    走真的渲染路径（打桩 `loop_protocol_for`，与 `test_agent_prompts.py` 的反负控同形）：
    不是拿字符串做减法，而是再渲染一次 C 的提示词。
    """
    role = _edgeless()[0]
    live = _render(role, env["registry"])
    assert _forbidden_hits(live) == {}, "改后的面本来就不该有这些句子（先钉住）"
    monkeypatch.setattr(AP, "loop_protocol_for", lambda _role: AP.LOOP_PROTOCOL)
    reverted = _render(role, env["registry"])
    assert len(reverted) > len(live), (
        "换回完整协议之后渲染面没有变长 ⇒ 打桩没生效，这一端不可达")
    assert _forbidden_hits(reverted), (
        "把完整协议塞回去之后 a 仍然是绿的 ⇒ a 读的不是循环协议那一段")


# ============================================================ ② d / e kind 枚举


def _kind_enum(text: str) -> list[str] | None:
    """渲染面里那句 `kind` 从 `…` 里挑的枚举（按 `|` 拆开，保持原顺序）。"""
    hits = _KIND_ENUM.findall(text)
    assert len(hits) == 1, f"渲染面里 `kind` 枚举命中 {len(hits)} 处（应当恰好 1 处）"
    return hits[0].split("|")


def test_d_the_kind_enum_equals_report_kinds(env: dict[str, Any]) -> None:
    """d：C 的渲染面里那个 `kind` 枚举 == `analysis_tools.REPORT_KINDS`（现算）。

    两侧都现算：期望值取自 `analysis_tools`（它自己就是 `schema.REPORT_KINDS` 同一份），
    真值取自渲染后的那一行（不是 `specs/c.py` 的源码文本）。
    """
    kinds = list(AT.REPORT_KINDS)
    assert kinds, "REPORT_KINDS 是空的 ⇒ 这条判据在空集上跑"
    assert AT.REPORT_KINDS is S.REPORT_KINDS, (
        "`analysis_tools.REPORT_KINDS` 不再是 `schema.REPORT_KINDS` 同一份 —— "
        "那说明有人抄了第二份词表")
    got = _kind_enum(_render("C", env["registry"]))
    assert got == kinds, (
        f"C 的渲染面里 kind 枚举是 {got}，而 REPORT_KINDS 是 {kinds} —— "
        f"缺 {[k for k in kinds if k not in got]}，多 {[k for k in got if k not in kinds]}")


def test_e_dropping_one_kind_turns_d_red(
        env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """e（反真空）：把枚举换回改前那四个（漏掉 `proof_chain`）⇒ d 必须红。

    改的是真渲染路径上的那一份 brief（`AP.ROLE_BRIEFS["C"]`），于是 d 用的同一个
    读法（`_kind_enum`）在渲染面上读到旧枚举 ⇒ 与 `REPORT_KINDS` 不等。
    """
    brief = AP.ROLE_BRIEFS["C"]
    old_enum = "hottest|paths|cold|gaps"
    patched_lines = []
    hit = 0
    for line in brief.boundary:
        if "`kind` 从 `" in line:
            hit += 1
            line = re.sub(r"`kind` 从 `[a-z_|]+` 里挑", f"`kind` 从 `{old_enum}` 里挑", line)
        patched_lines.append(line)
    assert hit == 1, f"边界里 `kind` 那一句找到 {hit} 处（应当恰好 1 处）"
    monkeypatch.setitem(AP.ROLE_BRIEFS, "C",
                        dataclasses.replace(brief, boundary=tuple(patched_lines)))
    got = _kind_enum(_render("C", env["registry"]))
    assert got != list(AT.REPORT_KINDS), (
        "把枚举换回四个之后 d 仍然相等 ⇒ d 读的不是渲染面")
    assert "proof_chain" not in got, got


# ============================================================ ③ f / g H 的扫描面


def test_f_h_face_has_no_scan_text_integrity(env: dict[str, Any]) -> None:
    """f：H 面上不含 `review.scan_text_integrity`（且面没被删空、教法不再点名它）。"""
    reg = env["registry"]
    h_face = {s.name for s in reg.for_role("H")}
    assert h_face, "H 的工具面是空的 ⇒ 这一条在真空上跑"
    assert "review.scan_text_integrity" not in h_face, (
        "摘掉的那件旧扫描工具还在 H 面上（声明或装配清单漏摘）")
    # 反真空：两件真正的扫描入口仍在（摘的是那一件，不是整条扫描面）。
    assert {"review.scan", "review.scan_document"} <= h_face, (
        f"H 的扫描面被删空了：{sorted(n for n in h_face if n.startswith('review.'))}")
    others = {r for r in ALL_ROLES
              if "review.scan_text_integrity" in {s.name for s in reg.for_role(r)}}
    assert others == set(), f"这些角色的面上还有它：{sorted(others)}"
    # 教法与面同一份口径：H 的渲染面不再点名它。
    text = _render("H", reg)
    assert "review.scan_text_integrity" not in text, (
        "H 的渲染面还在教一件它面上没有的工具")
    # 也不许把 `kinds` 教到 `scan_document` 头上：带 `kinds` 的是 `review.scan`，
    # 而 `scan_document` 吃 `documents` 行对象（参数只有 doc / dependencies）。
    # 这一条钉的是"教法指对入口"，与 f 的"面不含旧名"是同一件事的两半。
    assert "scan_document(kinds" not in text, (
        "H 的渲染面把 `kinds` 教给了 `scan_document` —— 它没有这个参数")


def test_g_the_unified_entry_really_scans_text_integrity(
        env: dict[str, Any], tmp_path: pathlib.Path) -> None:
    """g：真跑一次 `review.scan(kinds=["text_integrity"])` —— 六类读数与旧实现逐格相同。

    「摘了件」不等于「判据没了」：这一条把 H 现在唯一的字符层入口真跑一遍，
    再把同一个文件喂给 `review_tools.scan_text_integrity()`（保留的实现），
    两边的六档计数必须逐格相等 —— 少查一档、折一档都会红。
    """
    root = pathlib.Path(env["root"])
    target = root / "out" / "package" / "main.tex"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("zero\u200bwidth and \u202ebidi\u202c control\n",
                      encoding="utf-8", newline="\n")
    res = env["registry"].call(
        "review.scan", role="H",
        kinds=["text_integrity"], paths=["out/package/main.tex"])
    assert res.ok, f"`review.scan` 调用失败（{res.meta.get('kind')}）：{res.error}"
    data = res.data
    assert data.get("checked") is True, data.get("reason")
    assert data.get("bad") == [], data.get("bad")
    assert (data.get("counts") or {}).get("by_kind") == {"text_integrity": 3}, (
        data.get("counts"))
    facts = dict((data.get("counts") or {}).get("facts") or {})
    assert sorted(facts) == sorted(RT.TEXT_INTEGRITY_KINDS), facts
    assert facts["zero_width"] == 1 and facts["bidi"] == 2, facts

    legacy = RT.scan_text_integrity(str(root), ["out/package/main.tex"])
    assert legacy.get("checked") is True, legacy.get("reason")
    assert dict(legacy.get("counts") or {}) == facts, (
        f"统一入口与保留的实现读数不同：{facts} vs {legacy.get('counts')}")


# ============================================================ ④ h / i / j pending 文件名


#: 同一份正文；两个载体（只改抬头时载体字节变、正文一个字节不动）。
PROOF_TEXT = ("## 证明\n\n"
              "第 1 步：由定义直接得到。\n"
              "第 2 步：对 n 归纳，基例成立，归纳步用第 1 步。\n"
              "□\n")
CARRIER_A = "a" * 64
CARRIER_B = "b" * 64
VERDICT = {"verdict": "成立", "findings": [],
           "secretary_judge": {"checked": True, "axis": "clean", "decision": "没问题",
                               "reason": "夹具"}}


def _workspace(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    (root / "manuscripts" / "B").mkdir(parents=True, exist_ok=True)
    return st, root


def _sign(st: Store, proof_text: str, carrier: str) -> dict[str, Any]:
    return VR.record_pending_sign(
        st.root, proof_text=proof_text,
        verdict={"verdict": VERDICT["verdict"], "findings": []},
        object_sha256=carrier, object_path="manuscripts/B/b-proof-000002.md",
        secretary_judge=dict(VERDICT["secretary_judge"]), manuscript="", legacy_inline=True)


def _ledgers(st: Store) -> list[pathlib.Path]:
    return sorted(VR.pending_dir(st.root).glob("*.jsonl"))


def _where(st: Store, row: dict[str, Any]) -> str:
    """这一行住哪一份台账（按 `verification_id` 逐份找，不信文件名口径）。"""
    hits = []
    for path in _ledgers(st):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            got = json.loads(line)
            if str(got.get("verification_id") or "") == str(row.get("verification_id") or ""):
                hits.append(path.name)
    assert len(hits) == 1, f"这一行住在 {len(hits)} 份台账里：{hits}"
    return hits[0]


def test_h_rewriting_only_the_header_keeps_the_same_pending_file(
        tmp_path: pathlib.Path) -> None:
    """h：同一份正文 + 两个载体 sha（模拟只改抬头）⇒ 仍落在同一份 pending 台账。"""
    st, _root = _workspace(tmp_path)
    first = _sign(st, PROOF_TEXT, CARRIER_A)
    second = _sign(st, PROOF_TEXT, CARRIER_B)
    files = _ledgers(st)
    assert len(files) == 1, [p.name for p in files]
    assert _where(st, first) == _where(st, second) == files[0].name
    # 文件名 = 正文 sha（`proofregistry.proof_sha`，与 V 签同一把）。
    from agentflow import proofregistry as PR

    assert files[0].name == f"{PR.proof_sha(PROOF_TEXT)}.jsonl", files[0].name
    # 载体 sha 仍写进行里（两行不同）—— 它不决定文件名，但没有丢。
    assert first["object_sha256"] == CARRIER_A and second["object_sha256"] == CARRIER_B
    rows = [line for line in files[0].read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 2, rows


def test_i_changing_one_character_in_the_body_makes_a_new_pending_file(
        tmp_path: pathlib.Path) -> None:
    """i：正文改一个字 ⇒ 必须换一份 pending 台账（文件名的键变了）。"""
    st, _root = _workspace(tmp_path)
    first = _sign(st, PROOF_TEXT, CARRIER_A)
    changed = PROOF_TEXT.replace("基例成立", "基例不成立")
    assert changed != PROOF_TEXT
    second = _sign(st, changed, CARRIER_A)      # 同一个载体，正文变了
    files = _ledgers(st)
    assert len(files) == 2, [p.name for p in files]
    assert _where(st, first) != _where(st, second), (
        "正文改了一个字，两行仍落在同一份台账里 ⇒ 文件名没有跟正文 sha 走")


def test_j_reverting_to_the_carrier_key_turns_h_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """j（反真空）：把文件名键换回改前的 `object_sha or proof_sha` ⇒ h 的格局当场红。

    打的是写入侧那一格（`v_pending_write.pending_file_key`）：同一个夹具（同正文、
    两个载体）在旧口径下落成两份台账 —— 正是 h 断言"恰好一份"要挡的形态。
    """
    from agentflow import v_pending_write as VPW

    def _old_rule(proof_sha: str, object_sha: str = "") -> str:
        return str(object_sha or proof_sha or "").strip().lower()

    monkeypatch.setattr(VPW, "pending_file_key", _old_rule)
    st, _root = _workspace(tmp_path)
    first = _sign(st, PROOF_TEXT, CARRIER_A)
    second = _sign(st, PROOF_TEXT, CARRIER_B)
    files = _ledgers(st)
    assert len(files) == 2, (
        "换回载体 sha 命名之后同一份正文仍只落一份台账 ⇒ h 的绿灯不是压在这一格上")
    assert {p.name for p in files} == {f"{CARRIER_A}.jsonl", f"{CARRIER_B}.jsonl"}
    assert _where(st, first) != _where(st, second)
