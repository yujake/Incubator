# -*- coding: utf-8 -*-
"""清扫路（SWEEP）：把本批各修复路报告里"看到但没改"的机械残留钉住。

对应报告：`agentflow/temp/sweep/REPORT.md`。

本文件钉三类东西：
  * a/b：`F` 已从 `doc.*` 三件的角色面摘掉 ⇒ 注释里不许再把它写成消费者；
  * c：`review.scan_text_integrity` 已摘件 ⇒ 必须登记进 `read_usage.RETIRED_FROM_MODEL_FACE`，
    且不许在任何角色的 `for_role` 面上出现；
  * d：注释 / docstring 里点名的测试文件必须真的在盘上（曾经写在 review_tools.py 里的那个
  悬空私名同理）；
  * e：报告条目的逐条判类（M/H/D）可以从 `temp/sweep/residuals.json` 复算，
    且 (H) 清单的 id 集合有钉住的摘要。

每条都有反真空：把修复回退（在内存里改字符串 / monkeypatch 集合）⇒ 对应检查必须红。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import re
import tempfile
from typing import Any, Iterable

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
SWEEP = REPO / "temp" / "sweep"

# ============================================================ 读文件（不缓存：反真空要读改后的那份）


def _read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


# ============================================================ a：doc.* 三件的消费者注释与角色面一致


def doc_consumer_problems(g_text: str, doc_text: str, roles: Iterable[str]) -> list[str]:
    """`specs/g.py` / `doc_tools.py` 里描述 `doc.list_documents` 消费者的注释。

    口径：消费者名单必须与 `doc_tools._ROLES` 现算一致 —— 2026-11-28 FIXFUSAGE 已把
    F 从 `doc.compose_claim` / `doc.scan_claim` / `doc.list_documents` 三件摘掉，
    注释若还写 F，读代码的人会以为那三件还在 F 面上。
    """
    problems: list[str] = []
    if "D / H / F" in g_text:
        problems.append("specs/g.py 的 `doc.list_documents` 消费者仍写 D / H / F（F 已摘）")
    if "F/D 是消费者" in doc_text:
        problems.append("doc_tools.py 的写集常量注释仍写 F/D 是消费者（F 已摘）")
    if "D / H / F 也拿这个工具" in doc_text:
        problems.append("doc_tools.py 的 BUILDABLE 注释仍写 D / H / F（F 已摘）")
    if tuple(roles) != ("G", "H", "D"):
        problems.append(f"doc_tools._ROLES 实测 {tuple(roles)!r}，与注释口径 (G,H,D) 不符")
    return problems


def test_doc_tools_comments_match_their_role_surface() -> None:
    from agentflow.tools import doc_tools as DT

    got = doc_consumer_problems(
        _read("src/agentflow/specs/g.py"),
        _read("src/agentflow/tools/doc_tools.py"),
        DT._ROLES,
    )
    assert got == [], "注释与角色面脱节：\n" + "\n".join(got)


def test_anti_vacuum_reintroduced_f_consumer_is_caught() -> None:
    """反真空：把 F 塞回注释 ⇒ 同一条检查必须红（两个文件各一处）。"""
    from agentflow.tools import doc_tools as DT

    g = _read("src/agentflow/specs/g.py")
    doc = _read("src/agentflow/tools/doc_tools.py")
    bad_g = g.replace("D / H", "D / H / F", 1)
    bad_doc = doc.replace("D 是消费者（F 已摘，见上）", "F/D 是消费者", 1)
    assert bad_g != g and bad_doc != doc, "反真空的替换没命中，换一个锚点"
    assert doc_consumer_problems(bad_g, doc, DT._ROLES), "回退 g.py 注释后判据没红"
    assert doc_consumer_problems(g, bad_doc, DT._ROLES), "回退 doc_tools 注释后判据没红"


# ============================================================ b：摘件必须登记、且不在任何角色面上


@pytest.fixture(scope="module")
def faces() -> dict[str, set[str]]:
    """生产同形装配（`strict=True`）下每个角色的实测工具面。"""
    from agentflow import schema as S
    from agentflow.store import Store
    from agentflow.tools import build_registry

    root = pathlib.Path(tempfile.mkdtemp(prefix="sweep-faces-"))
    store = Store(root)
    store.init()
    build = build_registry(store=store, workspace_root=root, strict=True)
    assert build.ok, f"装配没成功：{build.summary}"
    return {role: {str(spec.name) for spec in build.registry.for_role(role)}
            for role in S.ROLES}


def retired_problems(ru: Any, faces_map: dict[str, set[str]],
                     name: str = "review.scan_text_integrity") -> list[str]:
    problems: list[str] = []
    if name not in ru.RETIRED_FROM_MODEL_FACE:
        problems.append(f"{name} 没登记进 RETIRED_FROM_MODEL_FACE")
    for role, names in faces_map.items():
        if name in names:
            problems.append(f"{name} 仍在角色 {role} 的 for_role 面上（登记为已摘却还在）")
    return problems


def test_scan_text_integrity_is_registered_and_gone_from_every_face(
    faces: dict[str, set[str]],
) -> None:
    from agentflow import read_usage as RU

    got = retired_problems(RU, faces)
    assert got == [], "摘件登记与面不一致：\n" + "\n".join(got)


def test_anti_vacuum_unregistered_retired_tool_is_caught(
    faces: dict[str, set[str]], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """反真空：把登记清空 ⇒ 同一条检查必须红。"""
    from agentflow import read_usage as RU

    monkeypatch.setattr(RU, "RETIRED_FROM_MODEL_FACE", frozenset())
    assert retired_problems(RU, faces), "登记清空后判据没红"


# ============================================================ c：注释指路的测试文件必须存在


#: 报告 §③ 修的三处指路（改前指向不存在的文件名）。
POINTERS: tuple[tuple[str, str], ...] = (
    ("src/agentflow/capabilities.py", "tests/test_b_e_f_text_contracts.py"),
    ("src/agentflow/specs/c.py",
     "tests/test_fixcross_c_l_table_formal_shared_partners.py"),
    ("src/agentflow/tools/table_tools.py",
     "tests/test_fixcross_c_l_table_formal_shared_partners.py"),
)


def pointer_problems(texts: dict[str, str]) -> list[str]:
    problems: list[str] = []
    for rel, target in POINTERS:
        if target not in texts.get(rel, ""):
            problems.append(f"{rel} 没指向 {target}")
        if not (REPO / target).exists():
            problems.append(f"{rel} 指向的 {target} 不在盘上")
    return problems


def test_comments_point_at_test_files_that_exist() -> None:
    texts = {rel: _read(rel) for rel, _ in POINTERS}
    got = pointer_problems(texts)
    assert got == [], "注释指路不对：\n" + "\n".join(got)


def test_anti_vacuum_pointer_to_a_missing_test_file_is_caught() -> None:
    texts = {rel: _read(rel) for rel, _ in POINTERS}
    bad = dict(texts)
    bad["src/agentflow/capabilities.py"] = texts["src/agentflow/capabilities.py"].replace(
        "tests/test_b_e_f_text_contracts.py", "tests/test_bef_text_contracts.py", 1)
    assert bad["src/agentflow/capabilities.py"] != texts["src/agentflow/capabilities.py"]
    assert pointer_problems(bad), "把指路改回不存在的文件名后判据没红"


# ============================================================ d：不许出现悬空私有符号（r5 反例）


def dangling_symbol_problems(text: str) -> list[str]:
    """那个私名曾写在 review_tools.py 的注释里，但全树没有这个符号。"""
    return ["review_tools.py 注释里仍有不存在的旧私名"] if (
        "_teach_levels" in text) else []


def test_review_tools_comment_has_no_dangling_private_symbol() -> None:
    got = dangling_symbol_problems(_read("src/agentflow/tools/review_tools.py"))
    assert got == [], "\n".join(got)


def test_anti_vacuum_reintroduced_dangling_symbol_is_caught() -> None:
    text = _read("src/agentflow/tools/review_tools.py")
    tick = chr(96)
    assert dangling_symbol_problems(text + "\n#: 教档（" + tick + "_teach_levels" + tick + "）。\n")


# ============================================================ f：修好的欠账必须从登记表删掉


#: `test_model_face_has_no_impl_names.KNOWN_DEBT` 里这三条已被后来的改修好
#: （渲染面已不含该 token）⇒ 登记必须删掉，否则那条判据会永久红、登记会腐烂。
FIXED_DEBT: tuple[str, ...] = (
    "numericproof._space_reading",
    "evidencebits.optimized_signature",
    "evidencebits.optimized_state",
)


def fixed_debt_problems(text: str) -> list[str]:
    return [f"`{tok}` 已不在渲染面，却仍在 KNOWN_DEBT 里"
            for tok in FIXED_DEBT if tok in text]


def test_known_debt_entries_that_were_fixed_are_gone() -> None:
    got = fixed_debt_problems(_read("tests/test_model_face_has_no_impl_names.py"))
    assert got == [], "\n".join(got)


def test_anti_vacuum_reinserted_fixed_debt_is_caught() -> None:
    text = _read("tests/test_model_face_has_no_impl_names.py")
    assert fixed_debt_problems(text + "\n    " + repr(FIXED_DEBT[0]) + ":\n")


# ============================================================ e：判类清单可复算 + H 清单钉住


def _load_sweep(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(f"sweep_{name}", SWEEP / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sweep_json(name: str) -> dict:
    return json.loads((SWEEP / f"{name}.json").read_text(encoding="utf-8"))


def test_every_residual_has_one_decision_and_the_h_list_is_pinned() -> None:
    residuals = _sweep_json("residuals")
    decisions = _sweep_json("decisions")
    ids = [it["id"] for it in residuals["items"]]
    got_ids = [d["id"] for d in decisions["items"]]
    assert got_ids == ids, "逐条判类与抽取清单不一一对应（多/少/顺序变）"
    assert decisions["total"] == len(ids) == 306, decisions["total"]
    classes = {d["class"] for d in decisions["items"]}
    assert classes <= {"M", "H", "D"}, classes
    h = sorted(d["id"] for d in decisions["items"] if d["class"] == "H")
    assert len(h) == 215, f"H 清单条数变了：{len(h)}（报告里写的是 215）"
    digest = hashlib.sha256(json.dumps(h, ensure_ascii=False).encode()).hexdigest()
    assert digest == decisions["h_digest"], "H 清单摘要不符（清单被改过）"
    for d in decisions["items"]:
        if d["class"] == "H":
            assert d["evidence"].strip(), f"{d['id']} 的 H 判类没有依据"


def test_decisions_are_recomputable_from_residuals_plus_the_rules() -> None:
    """同一份抽取清单 + 同一份规则 ⇒ 同一份判类（(c) 的判据面）。"""
    residuals = _sweep_json("residuals")
    decisions = _sweep_json("decisions")
    mod = _load_sweep("classify")
    stored = {d["id"]: d for d in decisions["items"]}
    for n, it in enumerate(residuals["items"], 1):
        got = mod.classify_item(n, it)
        want = stored[it["id"]]
        assert got["class"] == want["class"], it["id"]
        assert got.get("category") == want.get("category"), it["id"]
        assert got.get("fix") == want.get("fix"), it["id"]
