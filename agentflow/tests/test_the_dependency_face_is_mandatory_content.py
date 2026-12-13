# -*- coding: utf-8 -*-
"""落稿时 `## 依赖` 是必做内容：抄源为空就按正文 sha 找非空同 sha 稿，找不到受控拒。

业主 2026-12-06：「依赖不是可选参数，是和正文同级的必做的内容」。

改前现场（真机某条 lemma）：B 落优化副本时 `source_manuscript` 给的是自己刚生成的那份
B 稿（`## 依赖` 已空），于是"抄依赖"抄到 0 行，渲染器写出空表 + 「表与正文对不上」，
而正文 sha 只盖正文 ⇒ 后面四道口都发现不了。

判据形状：
* 正控：抄源依赖面空、盘上有同正文 sha 且依赖非空的稿 ⇒ 落下来的稿依赖行 = 2、正文 sha 不变；
* 负控：抄源依赖面空、盘上没有那样的稿 ⇒ 受控拒、一个字节不写；
* 反真空：抄源依赖面本来就非空 ⇒ 原样抄（行为与改前一致，不许被新逻辑打乱）。
"""
from __future__ import annotations

import json
import pathlib
import re

from agentflow import proofregistry as PR
from agentflow import vsigns as VS
from agentflow.agent_b import AgentB
from agentflow.store import Store

from conftest import seed_statement_row

SID = "000000"
BODY = "1. 由定义直接得到（依据：stmt:000148）。\n2. 由 1 得结论（依据：stmt:000153）。"
DEP_TABLE = ("## 依赖\n\n| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |\n"
             "|---|---|---|\n"
             "| 前提清单 | stmt:000148 | 第 1 步 |\n"
             "| 记法约定 | stmt:000153 | 第 2 步 |\n")
EMPTY_DEP = ("## 依赖\n\n| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |\n"
             "|---|---|---|\n\n（这一张表是空的，而证明正文里点了 2 条 `stmt:` 引用）\n")


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    seed_statement_row(st, stmt_id=SID, statement_full="夹具命题。", kind="lemma")
    # 依赖边要落台账 ⇒ 被引的两条命题得在册（产品既有规则，不是本判据的口径）
    for _sid in ("000148", "000153"):
        seed_statement_row(st, stmt_id=_sid, statement_full=f"被引命题 {_sid}。", kind="lemma")
    return st


def _manuscript(root: pathlib.Path, rel: str, dep: str) -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# 证明手稿（夹具）\n\n## 命题\n\n夹具命题。\n\n## 证明\n\n{BODY}\n\n{dep}",
                    encoding="utf-8")
    return rel


def _land(st: Store, source: str) -> dict:
    b = AgentB(st, extractor=None, extract_text=None, config={})
    return b._land_b_manuscript(  # noqa: SLF001 —— 判据直接量这一层
        statement_id=SID, statement_full="夹具命题。", proof_text=BODY,
        source_manuscript=source, write_dependency_edges=False)


def _dep_rows(text: str) -> int:
    m = re.search(r"##\s*依赖\s*\n(.*?)(?=\n## |\Z)", text, re.S)
    sec = m.group(1) if m else ""
    return max(0, len([l for l in sec.splitlines() if l.strip().startswith("|")]) - 2)


def test_positive_a_same_sha_manuscript_supplies_the_dependency_face(
        tmp_path: pathlib.Path) -> None:
    """正控：抄源空、盘上有同 sha 非空稿 ⇒ 落下来的稿依赖 2 行、正文 sha 不变。"""
    st = _ws(tmp_path)
    root = pathlib.Path(str(st.root))
    empty = _manuscript(root, "manuscripts/B/b-proof-000001.md", EMPTY_DEP)
    _manuscript(root, "manuscripts/F/f-proof-000001.md", DEP_TABLE)

    out = _land(st, empty)

    assert out.get("ok") is True, out
    written = (root / str(out.get("path") or "")).read_text(encoding="utf-8")
    assert _dep_rows(written) == 2, written
    assert PR.proof_sha(VS.manuscript_proof_body(written)) == PR.proof_sha(BODY), written


def test_negative_control_without_a_same_sha_source_it_refuses(
        tmp_path: pathlib.Path) -> None:
    """负控：抄源空、盘上没有同 sha 且依赖非空的稿 ⇒ 受控拒、零写入。"""
    st = _ws(tmp_path)
    root = pathlib.Path(str(st.root))
    empty = _manuscript(root, "manuscripts/B/b-proof-000001.md", EMPTY_DEP)
    before = (root / empty).read_text(encoding="utf-8")

    out = _land(st, empty)

    assert out.get("ok") is not True, out
    assert "依赖面" in str(out.get("why") or "") or "依赖" in str(out.get("why") or ""), out
    assert (root / empty).read_text(encoding="utf-8") == before, "受控拒却改了文件"


def test_anti_vacuum_a_non_empty_source_is_carried_unchanged(
        tmp_path: pathlib.Path) -> None:
    """反真空：抄源依赖面本来就非空 ⇒ 原样抄（新逻辑不许打乱老路径）。"""
    st = _ws(tmp_path)
    root = pathlib.Path(str(st.root))
    full = _manuscript(root, "manuscripts/B/b-proof-000002.md", DEP_TABLE)

    out = _land(st, full)

    assert out.get("ok") is True, out
    written = (root / str(out.get("path") or "")).read_text(encoding="utf-8")
    assert _dep_rows(written) == 2, written
