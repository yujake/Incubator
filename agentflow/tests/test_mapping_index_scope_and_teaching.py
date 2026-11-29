# -*- coding: utf-8 -*-
"""判据：同一份证明，索引与 V 签必须用同一把尺（EVIDENCE-CONSISTENCY，2026-11-24）。

## 现场（真机 sylow-4，只读回放 `temp/evidcons/probe_r1_before.py`）

`papermapping.fill_evidence_cells`（MAPPING-EVIDENCE-FIX）按契约把自有证明行的
`evidence_sha256` 填成「那份稿 `## 证明` 正文的 sha」（= V 签的 `正文sha`）。四份稿的
读数（索引记的正文 sha / 盘上文件的字节 sha）：

| 行 | 正文 sha（= V 签） | 文件字节 sha |
|---|---|---|
| `thm:sylow1` | `08de50eb…` | `a6b51695…` |
| `thm:sylow2` | `5afd81fc…` | `98472faa…` |
| `thm:sylow3` | `e4881c4b…` | `f0c87258…` |
| `thm:index` | `25448766…` | `a782d741…` |

把修后的四行喂给 `numericproof.resolve_index` ⇒ 四行全 `found=False`，理由是"索引里的
`evidence_sha256` 与盘上那份对象不符" —— 它比的是文件字节。签块（`- V 签：…`）是签完
之后写回稿里的，写回那一刻文件字节就换了：按字节核，每一份签过的稿都对不上自己。
同一份证据在这条链上有两种核法（索引/写侧按 `## 证明`、`resolve_index` 按文件字节）——
本文件把两边钉在同一把尺上，并钉住工具面那句教法。

## 判据

| # | 判据 | 改前红在哪 |
|---|---|---|
| a | proof 档：`resolve_index` 按 `## 证明` 正文核 ⇒ `found=True`，`sha256` 就是 V 签的正文 sha（四行逐条）；它不是文件字节 sha | 改前四行 `found=False`（字节尺） |
| a2 | 反向：把索引 sha 改成文件字节（两处：索引 + 签）⇒ `found=False`，拒信点名 `## 证明` 正文 | 防"又退回字节尺" |
| b | report 档仍按文件字节核：`object_sha256` 是同一把尺；字节不对 ⇒ 红 | 不能为了 proof 把 report 也换成正文尺 |
| c | 旧盘 body-only 证明文件（`proofs/000009-p1.md`，没有 `## 证明`）仍认（整份正文 = 字节同值） | 历史索引不许集体变红 |
| d | 认签的键按档分：proof 档不把正文 sha 当对象字节 sha 递（`_sign_object_sha_for_index`）；report 档照递 | 把正文 sha 当对象 sha ⇒ 与 V 台账签时字节对不上，真签被判"签的是旧版" |
| e | 工具面（G 的 `tools_lines`）与 `doc.mapping_cells` 的逐格 `sources` 都带那句教法：自有证明行的四格由框架现读现填、别手填；旧句（"只对数值实验定理那一行判 ⇒ 这一行不适用"）不在 | 改前工具面/运行时都说"不适用" |
| f | 反真空：把教法常量改回旧句 ⇒ e 的判据必红（工具面与运行时两处都红）；撤桩 ⇒ 回绿 | e 的绿必须靠那一处教法 |

夹具复用 `tests/test_mapping_evidence_cells.py` 的现场构造（一份 B 的稿 + 一条 statements
行 + 一条 citation 行）—— 另起一份"自有已签证明"的夹具会长出第二套口径。
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

PROJECT = pathlib.Path(__file__).resolve().parents[1]
SRC = PROJECT / "src"
for _entry in (SRC, PROJECT / "tests"):
    if str(_entry) not in sys.path:
        sys.path.insert(0, str(_entry))

import pytest  # noqa: E402

import test_mapping_evidence_cells as EVC  # noqa: E402

from agentflow import agent_prompts as AP  # noqa: E402
from agentflow import numericproof as NP  # noqa: E402
from agentflow import papermapping as PM  # noqa: E402
from agentflow import proofregistry as PR  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402

#: 本判据钉的那句教法（逐字；与 `papermapping.OWN_PROOF_CELLS_NOTE` 同值）。
WANT_NOTE = "自有证明行的索引四格由框架现读现填，你别手填；填了也会被盖"
#: 修前那句（工具面与运行时都说它）。
STALE_NOTE = "索引四格只对数值实验定理那一行判"
#: 四个索引格的名字（列义真身 `numericproof.INDEX_*`）。
INDEX_CELLS = (NP.INDEX_KIND_FIELD, NP.INDEX_PATH_FIELD, NP.INDEX_SHA_FIELD,
               NP.INDEX_SIGN_FIELD)


def _file_sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write(root: pathlib.Path, rel: str, body: str | bytes) -> pathlib.Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    data = body.encode("utf-8") if isinstance(body, str) else body
    path.write_bytes(data)
    return path


def _entry(*, kind: str, path: str, sha: str,
           verdict: str = "成立") -> dict:
    """一条目录行（索引四格；与 D 报告/MAPPING.json 那一行的形状同）。"""
    return {NP.INDEX_KIND_FIELD: kind, NP.INDEX_PATH_FIELD: path,
            NP.INDEX_SHA_FIELD: sha,
            NP.INDEX_SIGN_FIELD: {"verdict": verdict, "sha256": sha}}


# ============================================================ a：proof 档按 `## 证明` 正文核

def _sylow_manuscript() -> tuple[str, str]:
    """(稿的全文, V 签的正文 sha)；稿头带签块（签后写回，文件字节因此不等于正文 sha）。"""
    text = EVC.MANUSCRIPT.format(sha="x", body=EVC.BODY)
    return text, PR.proof_sha(text)


def test_a_proof_index_is_checked_against_the_signed_body_not_the_file_bytes(
        tmp_path: pathlib.Path) -> None:
    """a：proof 档 ⇒ `resolve_index` found=True，sha256 == V 签的正文 sha（!= 文件字节）。"""
    root = tmp_path / "ws"
    root.mkdir()
    text, body_sha = _sylow_manuscript()
    path = _write(root, EVC.MANUSCRIPT_PATH, text)
    file_sha = _file_sha(path)
    # 前提：这正是真机 sylow-4 的形态 —— 签后写回稿里，字节尺与正文尺不同。
    assert file_sha != body_sha, "夹具前提不成立：签块没有改变文件字节"

    got = NP.resolve_index(root, _entry(kind=NP.INDEX_KIND_PROOF,
                                        path=EVC.MANUSCRIPT_PATH, sha=body_sha))
    assert got["checked"] is True and got["found"] is True, got
    assert got["sha256"] == body_sha, got
    assert got["sha256"] != file_sha, "proof 档又退回按文件字节核了"
    assert "## 证明" in got["why"], got["why"]
    # 指针：盘上那一份按尺算出来就是它（不是"索引自己说自己对"）
    assert NP.index_object_sha256(path, NP.INDEX_KIND_PROOF) == body_sha


def test_a2_switching_the_proof_sha_to_the_file_bytes_goes_red(
        tmp_path: pathlib.Path) -> None:
    """a2（反真空）：把索引 sha 改成文件字节 ⇒ 必红；拒信点名 `## 证明` 正文。"""
    root = tmp_path / "ws"
    root.mkdir()
    text, body_sha = _sylow_manuscript()
    path = _write(root, EVC.MANUSCRIPT_PATH, text)
    file_sha = _file_sha(path)

    for label, sha in (("只改索引", file_sha), ("索引与签都改", file_sha)):
        entry = _entry(kind=NP.INDEX_KIND_PROOF, path=EVC.MANUSCRIPT_PATH, sha=sha)
        got = NP.resolve_index(root, entry)
        assert got["checked"] is True and got["found"] is False, (label, got)
        assert any("## 证明" in one for one in got["problems"]), (label, got["problems"])
    # 正面半句：同一现场把 sha 换回正文 sha ⇒ 回绿（红不是恒真的）
    assert NP.resolve_index(root, _entry(kind=NP.INDEX_KIND_PROOF,
                                         path=EVC.MANUSCRIPT_PATH,
                                         sha=body_sha))["found"] is True


# ============================================================ b：report 档仍按字节核

def test_b_a_report_index_is_still_checked_against_the_file_bytes(
        tmp_path: pathlib.Path) -> None:
    """b：E 的报告签后不改写 ⇒ 它的索引指纹仍是文件字节（口径没被 proof 档带走）。"""
    root = tmp_path / "ws"
    root.mkdir()
    rel = "out/experiments/000000/exhaustion.md"
    path = _write(root, rel, "E 的读数：程序设计思路 / 穷举论证 / 运行环境\n")
    file_sha = _file_sha(path)
    assert NP.index_object_sha256(path, NP.INDEX_KIND_REPORT) == file_sha

    ok = NP.resolve_index(root, _entry(kind=NP.INDEX_KIND_REPORT, path=rel, sha=file_sha))
    assert ok["found"] is True and ok["sha256"] == file_sha, ok

    # 反向：把报告那一份的指纹写成"正文文本 sha"（去尾换行）⇒ 红（report 不认正文尺）
    text_sha = _text_sha(path.read_text(encoding="utf-8").rstrip("\n"))
    assert text_sha != file_sha
    bad = NP.resolve_index(root, _entry(kind=NP.INDEX_KIND_REPORT, path=rel, sha=text_sha))
    assert bad["found"] is False, bad
    assert any("盘上那份对象" in one for one in bad["problems"]), bad["problems"]


# ============================================================ c：旧盘 body-only 证明仍认

def test_c_a_body_only_proof_file_keeps_working(tmp_path: pathlib.Path) -> None:
    """c：`proofs/000009-p1.md`（整份文件就是正文）⇒ 仍按整份文本认（= 字节同值）。"""
    root = tmp_path / "ws"
    root.mkdir()
    rel = "proofs/000009-p1.md"
    path = _write(root, rel, EVC.BODY)
    file_sha = _file_sha(path)
    got = NP.resolve_index(root, _entry(kind=NP.INDEX_KIND_PROOF, path=rel, sha=file_sha))
    assert got["found"] is True, got
    assert got["sha256"] == file_sha


# ============================================================ d：认签的键按档分

def test_d_the_sign_object_sha_is_chosen_by_the_index_kind() -> None:
    """d：proof 档不把正文 sha 当对象字节 sha 递；report 档照递（各用各自的尺）。"""
    proof_entry = _entry(kind=NP.INDEX_KIND_PROOF, path=EVC.MANUSCRIPT_PATH, sha="a" * 64)
    report_entry = _entry(kind=NP.INDEX_KIND_REPORT, path="out/x.md", sha="b" * 64)
    indexed = {"sha256": "a" * 64}
    assert NP._sign_object_sha_for_index(proof_entry, indexed) == "", (
        "proof 档把正文 sha 当对象字节 sha 递进去了 ⇒ V 台账签时字节必然对不上")
    assert NP._sign_object_sha_for_index(report_entry, {"sha256": "b" * 64}) == "b" * 64


# ============================================================ e：教法句在工具面里

def _teaching_problems(summary: str, sources: dict[str, str]) -> list[str]:
    """e 的本体：一个函数读两处（工具面摘要 + 运行时逐格 sources），两处都要那句教法。"""
    problems: list[str] = []
    if WANT_NOTE not in summary:
        problems.append("工具面摘要里没有那句教法（自有证明行的四格由框架现读现填）")
    blob = " ".join(str(one) for one in (sources or {}).values())
    if WANT_NOTE not in blob:
        problems.append("逐格 sources 里没有那句教法")
    if STALE_NOTE in summary or STALE_NOTE in blob:
        problems.append("旧教法还在（索引四格只对数值实验定理那一行判 ⇒ 这一行不适用）")
    return problems


def _tool_face_summary() -> str:
    spec = build_registry().registry.get("doc.mapping_cells")
    return str(spec.summary)


def _sylow_workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    root = EVC._workspace(tmp_path / "ws")
    PM.write_mapping(root, EVC._rows(), workspace_root=root)
    return root


def test_e_the_tool_face_and_the_cells_tell_the_own_proof_rule(
        tmp_path: pathlib.Path) -> None:
    """e：工具面（G 的 tools_lines + 工具声明）与 `doc.mapping_cells` 的 sources 都带新教法。"""
    root = _sylow_workspace(tmp_path)
    got = PM.mapping_cells(root, workspace_root=root, statement_id=f"stmt:{EVC.SID}")
    assert got["checked"] is True, got
    # 四格交回的就是写侧会落盘的那一份（框架现读现填），不是空串
    assert all(str(got["cells"].get(name) or "") for name in INDEX_CELLS), got["cells"]
    assert got["cells"][NP.INDEX_SHA_FIELD] == EVC._proof_sha()

    summary = _tool_face_summary()
    assert _teaching_problems(summary, got["sources"]) == []
    # 教法句真的进到 G 的提示词渲染面（不是只住在 returns 里）
    lines = AP.tools_lines("G", build_registry().registry)
    hit = [line for line in lines if line.startswith("- doc.mapping_cells：")]
    assert hit, "G 的工具面上没有 doc.mapping_cells"
    assert WANT_NOTE in hit[0], hit[0]
    # 旧句在任何一处都不在了
    assert STALE_NOTE not in hit[0]

    # citation 那一行：四格空着，sources 说清"不适用"（空 != 已签、也不是"框架会填"）
    other = PM.mapping_cells(root, workspace_root=root,
                             statement_id=f"stmt:{EVC.CITATION_SID}")
    for name in INDEX_CELLS:
        assert other["cells"].get(name) == "", (name, other["cells"])
        assert "不适用" in other["sources"][name], other["sources"][name]
        assert WANT_NOTE not in other["sources"][name], other["sources"][name]


def test_f_the_old_sentence_put_back_turns_e_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f（反真空）：把教法常量改回旧句 ⇒ 工具面与运行时两处都红；撤桩 ⇒ 回绿。"""
    stale = "索引四格只对数值实验定理那一行判（`numerictheorem.evidence_index_problems`）" \
            " ⇒ 这一行不适用"
    with monkeypatch.context() as patch:
        patch.setattr(PM, "OWN_PROOF_CELLS_NOTE", stale, raising=True)
        summary = _tool_face_summary()
        root = _sylow_workspace(tmp_path / "before")
        got = PM.mapping_cells(root, workspace_root=root, statement_id=f"stmt:{EVC.SID}")
        problems = _teaching_problems(summary, got["sources"])
        assert problems, "把教法改回旧句之后 e 仍然绿 ⇒ e 没有真的读那一处文案"
        assert stale in summary, "工具面摘要没有跟着那一处常量走（两处各写了一句）"

    # 撤桩：同一份现场回绿（红的来源只可能是那一处教法）
    summary = _tool_face_summary()
    root = _sylow_workspace(tmp_path / "after")
    got = PM.mapping_cells(root, workspace_root=root, statement_id=f"stmt:{EVC.SID}")
    assert _teaching_problems(summary, got["sources"]) == []


# ============================================================ 只读：mapping_cells 不写盘
def test_the_replay_of_the_real_rows_does_not_write_the_workspace(
        tmp_path: pathlib.Path) -> None:
    """回放（只读）：`mapping_cells` / `resolve_index` 对同一份工作区一个字节都不写。"""
    root = _sylow_workspace(tmp_path)
    before = {path: (path.read_bytes(), path.stat().st_mtime_ns)
              for path in sorted(root.rglob("*")) if path.is_file()}
    row = {**EVC._rows()[0].to_dict()}
    row_path = "manuscripts/B/b-proof-000000.md"
    entry = _entry(kind=NP.INDEX_KIND_PROOF, path=row_path, sha=EVC._proof_sha())
    assert NP.resolve_index(root, entry)["found"] is True
    PM.mapping_cells(root, workspace_root=root, statement_id=f"stmt:{EVC.SID}")
    after = {path: (path.read_bytes(), path.stat().st_mtime_ns)
             for path in sorted(root.rglob("*")) if path.is_file()}
    changed = [str(path) for path in before if before[path] != after.get(path)]
    assert changed == [], f"只读回放改了盘上的东西：{changed}"
    assert set(before) == set(after), (set(before) ^ set(after))
