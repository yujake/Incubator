# -*- coding: utf-8 -*-
"""V 确实知道怎么审概念/定义的良定义证明（专用审阅镜头 + 真实入口接线）。

## 现场（2026-12-18）

B 侧已有四件教法（`agent_skills.定义-良定义证明四件`），但 V 的通用审阅清单是按 F 的
定理证明重剪的（假设关 / 主定理→引理链 / 记号与指数账）。全仓 V 的渲染提示词里
「概念」出现 0 次，「良定义」只作为「假设里的符号有没有定义」出现；`cold_start_prompt`
不带 kind，审概念稿与审定稿逐字同一份题面 ⇒ V 没有被告知要按四件（存在 /
与选择无关 / 范围与类型 / 无循环）审，可能用定理链去凑 finding 或把定义稿当命题证。

## 这一份钉什么

| # | 判据 | 反真空 |
|---|---|---|
| a | `cold_start_prompt(..., review_kind="concept")` 含四件、占位句、命题层缺陷、有毛病/成立两态、概念不是 inadmissible；默认与 `review_kind="theorem"` 逐字不变（不给定理审阅增负担） | 摘掉 review_kind 传参 ⇒ 概念镜头不在（红） |
| b | `AgentV.verify_proof` 对 `kind=concept` 的在册稿真的把 `review_kind="concept"` 传进 `cold_start_prompt`，V 收到的提示词带四件 | 只定义 helper 不接线 ⇒ 捕获到的 review_kind 为空（红） |
| c | 同一入口审定稿（`kind=conjecture`）时不带概念镜头 | 不看 kind 恒开镜头 ⇒ 定理场景也会出现（红） |

零真实模型调用、零网络；秘书/缝均为夹具替身。
"""
from __future__ import annotations

import json
import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
_TESTS = pathlib.Path(__file__).resolve().parent
if str(_TESTS) not in sys.path:
    sys.path.insert(0, str(_TESTS))

import conftest  # noqa: E402

from agentflow import depsection as DS  # noqa: E402
from agentflow import verifications as VR  # noqa: E402
from agentflow.agent_v import AgentV  # noqa: E402
from agentflow.store import Store  # noqa: E402

CONCEPT_STATEMENT = "定义（全局三角定向）：给定有限简单图 G；给每条边恰指定一个方向；若每个顶点都落在某个有向 3-圈里，则称这个定向为 G 的一个全局三角定向。"
CONCEPT_PROOF = ("良定义证明：\n1. 存在：有限简单图的每条边有两个方向可选，有限次选择给出定向。\n"
                 "2. 与选择无关：判定只依赖边方向与有向 3-圈，与枚举顺序无关。\n"
                 "3. 范围与类型：G 取有限简单图；有向 3-圈取长度 3 的有向圈；量词遍历全部顶点。\n"
                 "4. 无循环：只用到简单图、边方向、有向圈三个已给概念，不引用被定义项。")
THEOREM_STATEMENT = "对任意正整数 n，存在一个图 G 满足结论。"
THEOREM_PROOF = "1. 由定义直接得到。\n2. 由第 1 步得到结论。"

FOUR = ("存在", "与选择无关", "范围与类型", "无循环")
LENS = "这一份是概念 / 定义的良定义证明"


def _body() -> str:
    return (f"# B 的证明手稿（夹具）\n\n## 命题\n\n{CONCEPT_STATEMENT}\n\n"
            f"## 证明\n\n{CONCEPT_PROOF}\n\n" + DS.render_dependency_section([]))


def test_a_concept_lens_is_the_four_items_and_does_not_change_other_prompts() -> None:
    default = VR.cold_start_prompt(CONCEPT_STATEMENT, CONCEPT_PROOF, readonly_facts="- 夹具")
    theorem = VR.cold_start_prompt(CONCEPT_STATEMENT, CONCEPT_PROOF, readonly_facts="- 夹具",
                                   review_kind="theorem")
    concept = VR.cold_start_prompt(CONCEPT_STATEMENT, CONCEPT_PROOF, readonly_facts="- 夹具",
                                   review_kind="concept")
    definition = VR.cold_start_prompt(CONCEPT_STATEMENT, CONCEPT_PROOF, readonly_facts="- 夹具",
                                      review_kind="definition")
    assert LENS not in default, "定理/默认真空题面不该多吃概念镜头"
    assert theorem == default, "非概念 kind 必须逐字退回原提示词"
    assert concept == definition, "concept 与 definition 同一镜头"
    assert len(concept) > len(default) + 400, (len(concept), len(default))
    for needle in (*FOUR, "待写：良定性证明", "缺陷在命题层", "有毛病", "成立",
                   "inadmissible", "合法依赖", "不要按定理证明的链条套"):
        assert needle in concept, needle
    # 不能把「概念不是命题」当缺点，也不能教它去查文献/风格
    assert "概念不是命题" in concept and "当缺点" in concept
    # 反真空：把镜头参数摘掉，同一份概念稿就拿不到概念镜头（说明绿来自这条接线）
    assert LENS not in default and "待写：良定性证明" not in default


class _Call:
    ok = True
    problem = ""
    detail = ""
    text = json.dumps({"verdict": "成立", "findings": []}, ensure_ascii=False)
    model = "fake"
    prompt_version = "t"
    prompt_sha256 = "0" * 64


class _Seam:
    wired = True

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def ask(self, prompt: str = "", **_kw) -> _Call:
        self.prompts.append(prompt)
        return _Call()

    def asked(self) -> int:
        return len(self.prompts)


class _Secretary:
    def judge_v_reply(self, **_kw):
        return {"checked": True, "axis": "clean", "decision": "没问题", "reason": "夹具",
                "basis": ["夹具"], "defect_step": None}

    def wash_v_reply(self, **_kw):
        return {"checked": True, "washed": True, "text": "", "findings": [],
                "dropped": [], "refused": ""}

    def decide_sign_issuance(self, *, within_call=None, **_kw):
        return {"checked": True, "issue": True, "issued": False, "decision": "issue",
                "streak": int(within_call or 0), "projected": int(within_call or 0),
                "need": int(VR.SIGN_STREAK_NEED), "streak_ok": True, "reason": "夹具",
                "basis": ["夹具"]}


def _review(tmp_path: pathlib.Path, *, kind: str, statement: str, proof: str) -> tuple[list[str], dict]:
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    sid = "000000"
    rel = f"manuscripts/B/b-proof-{sid}.md"
    conftest.seed_statement_row(
        st, stmt_id=sid, kind=kind, origin="own_result", statement_full=statement,
        label="夹具", manuscripts={"1": rel})
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"# B 的证明手稿（夹具）\n\n## 命题\n\n{statement}\n\n## 证明\n\n{proof}\n\n"
                 + DS.render_dependency_section([]), encoding="utf-8")
    seen: list[str] = []
    orig = VR.cold_start_prompt

    def wrap(*a, **k):
        seen.append(str(k.get("review_kind") or ""))
        return orig(*a, **k)

    VR.cold_start_prompt = wrap
    try:
        seam = _Seam()
        agent = AgentV(st, workspace_root=root, llm=seam, secretary=_Secretary())
        got = agent.verify_proof(sid, proof_manuscript=rel)
    finally:
        VR.cold_start_prompt = orig
    return seen, {"got": got, "prompts": seam.prompts}


def test_b_the_real_verify_entry_passes_the_concept_lens_for_a_concept_manuscript(
        tmp_path: pathlib.Path) -> None:
    seen, out = _review(tmp_path, kind="concept", statement=CONCEPT_STATEMENT, proof=CONCEPT_PROOF)
    assert seen and seen[0] == "concept", seen
    assert out["prompts"], "V 至少收到一份审阅提示词"
    assert any(LENS in x and all(n in x for n in FOUR) for x in out["prompts"]), \
        out["prompts"][0][:400]
    assert str(out["got"].get("verdict") or "") == "成立"


def test_c_a_theorem_manuscript_gets_no_concept_lens(tmp_path: pathlib.Path) -> None:
    seen, out = _review(tmp_path, kind="conjecture", statement=THEOREM_STATEMENT, proof=THEOREM_PROOF)
    assert seen and seen[0] == "", seen
    assert out["prompts"] and all(LENS not in x for x in out["prompts"])
