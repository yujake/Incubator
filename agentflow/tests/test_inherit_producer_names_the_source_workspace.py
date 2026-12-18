# -*- coding: utf-8 -*-
"""L2（2026-12-18）继承判据：继承件的「产出者」写成源工作区名，正文 sha / V 签不动。

业主口径（2026-12-18）：「为避免继承工作区导致绝对编码混淆，所有继承得到的稿件或文件
必须将产出者一栏改为源工作区名字」「为避免产出者一栏改变带来 V 签 sha 变更，请确认
凡是计算 sha 的只对稿件正文进行计算」。

## 判据（成对）

- ① 正控（稿件）：继承 `projects/paper-rewrite-2` ⇒ 源稿带 `- 产出者：` 的每一份，
  目标稿那一行 == `source-workspace:paper-rewrite-2`（不是源稿的 `agent-…`）；
  源稿没有这一行的不补。
- ② 正控（sha）：每份继承稿 `proof_sha(目标) == proof_sha(源)`（稿头产出者改掉，
  `## 证明` 正文不动）；带签块且仍 `signed` 的稿，签块 `正文sha` == 目标 `proof_sha`；
  而文件字节 sha 确实变了（改的是另一把尺）。
- ③ 正控（字节 sha 跟随改写后字节）：pending 的 `object_sha256`、签文件的
  `manuscript_write.artifact.sha256/bytes`、`statements.manuscript_sha256` 都等于
  目标盘上改写后那一份的字节 sha（不是源字节）。
- ④ 正控（V 行 / 签文件产出方格）：V 行 `producer_code` 与签文件
  `manuscript_write.artifact.producer` 也写成 `source-workspace:…`，原值进
  `inherit_origin.producer`（与签者格同一形）。
- ⑤ 反真空：把 `producer_label` 摘掉（= 改前继承落盘的样子）⇒ ① 的检查函数必红，
  而 ② 的正文 sha 仍逐字相同（红只红在产出者格）。
- ⑥ 单元（seal_row / seal_sign）：产出方格单独封、原值进 origin、签的 sha 字段不动。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re

import pytest

from agentflow import inherit as INH
from agentflow import inherit_signers as IS
from agentflow import proofregistry as PR
from agentflow import vsigns as VS

REPO = pathlib.Path(__file__).resolve().parents[2]
P2 = REPO / "projects" / "paper-rewrite-2"
SOURCE_LABEL = IS.source_label(P2)
LEDGER_REL = "data/inherit-ledger.json"
PRODUCER_RE = re.compile(r"^(\s*-?\s*产出者[：:]\s*)(.*?)\s*$", re.M)


@pytest.fixture(scope="module")
def inherited(tmp_path_factory):
    """p2 ⇒ 新目录的一次真继承（只写临时工作区，p2 只读）。"""
    if not P2.is_dir():
        pytest.skip(f"{P2} 不在盘上")
    target = tmp_path_factory.mktemp("inherit-producer") / "ws"
    got = INH.inherit_workspace(P2, target)
    assert got["checked"], got["problems"]
    return target


def _ledger(target: pathlib.Path) -> dict[str, str]:
    """目标相对路径 -> 源相对路径（多源取第一份源）。"""
    doc = json.loads((target / LEDGER_REL).read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for _source, view in sorted((doc.get("sources") or {}).items()):
        for src_rel, dest in ((view or {}).get("files") or {}).items():
            out.setdefault(str(dest), str(src_rel))
    return out


def _ms_rels(target: pathlib.Path) -> list[str]:
    return sorted(rel for rel in _ledger(target)
                  if rel.startswith("manuscripts/") and rel.endswith(".md"))


def _producer(text: str) -> str:
    match = PRODUCER_RE.search(str(text or ""))
    return match.group(2) if match else ""


def _producer_problems(target: pathlib.Path) -> list[str]:
    """① 的检查函数：继承稿的产出者 = 源工作区写法；源稿没有该行的不补。"""
    problems: list[str] = []
    ledger = _ledger(target)
    checked = 0
    for rel in _ms_rels(target):
        src = (P2 / ledger[rel]).read_text(encoding="utf-8")
        dst = (target / rel).read_text(encoding="utf-8")
        want = _producer(src)
        got = _producer(dst)
        if want:
            checked += 1
            if got != SOURCE_LABEL:
                problems.append(f"{rel} 的产出者是 {got!r}（应为 {SOURCE_LABEL!r}）")
            if "agent-" in got:
                problems.append(f"{rel} 的产出者仍带演员标签：{got!r}")
        elif got:
            problems.append(f"{rel} 源稿没有产出者行，目标却写了 {got!r}")
    if checked < 20:
        problems.append(f"带产出者的继承稿只有 {checked} 份（p2 夹具前提 25 份）")
    return problems


# ---------------------------------------------------------------- ① 正控：稿件头

def test_a_inherited_producer_lines_name_the_source_workspace(inherited) -> None:
    """① 正控：继承来的稿件头产出者 = `source-workspace:<源工作区名>`。"""
    problems = _producer_problems(inherited)
    assert problems == [], problems


# ---------------------------------------------------------------- ② 正控：sha 两把尺

def test_b_proof_sha_and_sign_stay_while_file_bytes_change(inherited) -> None:
    """② 正控：改产出者不动正文 sha / 签；文件字节 sha 确实变了（另一把尺）。"""
    target = inherited
    ledger = _ledger(target)
    changed_bytes = 0
    signed = 0
    for rel in _ms_rels(target):
        src = (P2 / ledger[rel]).read_text(encoding="utf-8")
        dst = (target / rel).read_text(encoding="utf-8")
        assert PR.proof_sha(dst) == PR.proof_sha(src), rel
        if _producer(src):
            assert (hashlib.sha256(dst.encode("utf-8")).hexdigest()
                    != hashlib.sha256(src.encode("utf-8")).hexdigest()), rel
            changed_bytes += 1
        # 只对「源盘上签块本来就对得上正文」的稿要求继承后仍对得上（p2 有 1 份
        # 旧稿签块与正文本就不符，那是源的既有形态，不是继承改坏的）。
        src_block = VS.manuscript_sign_reading(src)
        if (src_block.get("found") and src_block.get("signed")
                and src_block.get("proof_sha256") == PR.proof_sha(src)):
            dst_block = VS.manuscript_sign_reading(dst)
            assert dst_block.get("proof_sha256") == PR.proof_sha(dst), rel
            assert dst_block.get("signed") is True, rel
            signed += 1
    assert changed_bytes >= 20, changed_bytes
    assert signed >= 20, signed


# ---------------------------------------------------------------- ③ 正控：字节 sha 跟随

def test_c_file_byte_sha_fields_follow_the_rewritten_bytes(inherited) -> None:
    """③ 正控：整份文件字节 sha 的各格都用改写后的字节（不是源字节）。"""
    target = inherited
    byte_sha = {rel: hashlib.sha256((target / rel).read_bytes()).hexdigest()
                for rel in _ledger(target)}

    checked_pending = 0
    for path in sorted((target / "verifications" / "pending").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            rel = str(row.get("manuscript") or row.get("object_path") or "")
            if rel in byte_sha and row.get("object_sha256"):
                assert row["object_sha256"] == byte_sha[rel], (path.name, rel)
                checked_pending += 1

    checked_signs = 0
    for path in sorted((target / "out" / "vsigns").glob("*.json")):
        if path.name == "issued.json":
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        artifact = ((doc.get("manuscript_write") or {}).get("artifact") or {})
        rel = str(doc.get("artifact_path") or "")
        if rel in byte_sha and artifact.get("sha256"):
            assert artifact["sha256"] == byte_sha[rel], (path.name, rel)
            if "bytes" in artifact:
                assert int(artifact["bytes"]) == len((target / rel).read_bytes()), (
                    path.name, rel)
            checked_signs += 1

    checked_stmts = 0
    stmts = json.loads((target / "data" / "statements.json").read_text(
        encoding="utf-8"))["rows"]
    for row in stmts:
        mss = row.get("manuscripts") or {}
        shas = row.get("manuscript_sha256") or {}
        for key, rel in mss.items():
            if rel in byte_sha and key in shas:
                assert shas[key] == byte_sha[rel], (row.get("stmt_id"), rel)
                checked_stmts += 1

    assert checked_pending > 0, "p2 没有 pending 行可核 ⇒ 这一格是真空的"
    assert checked_signs > 0, "p2 没有签文件可核 ⇒ 这一格是真空的"
    assert checked_stmts > 0, "p2 没有 statements.manuscript_sha256 可核 ⇒ 这一格是真空的"


# ---------------------------------------------------------------- ④ V 行 / 签文件

def test_d_v_rows_and_sign_files_name_the_source_workspace(inherited) -> None:
    """④ 正控：继承 V 行的 producer_code 与签文件的 artifact.producer 也是源工作区写法。"""
    target = inherited
    rows_checked = 0
    for path in sorted((target / "verifications").rglob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if not row.get("producer_code"):
                continue
            assert row["producer_code"] == SOURCE_LABEL, (path.name, row.get("verification_id"))
            origin = IS.origin_of(row)
            assert (origin.get("producer") or {}).get("producer_code"), (
                path.name, row.get("verification_id"), origin)
            rows_checked += 1
    assert rows_checked > 0, "没有带 producer_code 的继承行 ⇒ 这一格是真空的"

    signs_checked = 0
    for path in sorted((target / "out" / "vsigns").glob("*.json")):
        if path.name == "issued.json":
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        artifact = ((doc.get("manuscript_write") or {}).get("artifact") or {})
        if not artifact.get("producer"):
            continue
        assert artifact["producer"] == SOURCE_LABEL, path.name
        origin = IS.origin_of(doc)
        assert (origin.get("producer") or {}).get("producer"), (path.name, origin)
        signs_checked += 1
    assert signs_checked > 0, "没有带 artifact.producer 的继承签 ⇒ 这一格是真空的"


# ---------------------------------------------------------------- ⑤ 反真空

def test_e_removing_the_producer_rewrite_goes_red_while_body_sha_stays(
        tmp_path, monkeypatch) -> None:
    """⑤ 反真空：把 `producer_label` 摘掉 ⇒ ① 的检查函数必红；正文 sha 仍逐字不变。"""
    if not P2.is_dir():
        pytest.skip(f"{P2} 不在盘上")
    import agentflow.inheritbaseline as IB

    real = IB.rewrite_manuscript_bytes
    monkeypatch.setattr(
        IB, "rewrite_manuscript_bytes",
        lambda raw, **kw: real(raw, **{**kw, "producer_label": ""}))
    target = tmp_path / "ws"
    got = INH.inherit_workspace(P2, target)
    assert got["checked"], got["problems"]
    problems = _producer_problems(target)
    assert problems, "把产出者改写摘掉后 ① 仍然绿 ⇒ 判据是橡皮图章"
    assert any("产出者" in one for one in problems), problems
    # 红只红在产出者：正文 sha 两端仍然逐字相同（证明 ① 不是靠改正文骗绿）。
    ledger = _ledger(target)
    for rel in _ms_rels(target):
        src = (P2 / ledger[rel]).read_text(encoding="utf-8")
        dst = (target / rel).read_text(encoding="utf-8")
        assert PR.proof_sha(dst) == PR.proof_sha(src), rel


# ---------------------------------------------------------------- ⑥ 单元

def test_f_seal_row_and_sign_rewrite_producer_cells_and_keep_origin() -> None:
    """⑥ 单元：产出方格单独封；原值进 origin；签的 sha 字段一个都不动。"""
    row = {"verification_id": "v-000001", "verifier": "agent-V-V1",
           "reviewer_instance_code": "t-000139", "producer_code": "t-000010",
           "producer_name": "B1"}
    got, cells = IS.seal_row(row, source="A/ws-a", at="2026-01-01T00:00:00+08:00")
    assert set(cells) == {"verifier", "reviewer_instance_code", "producer_code"}, cells
    assert got["producer_code"] == "source-workspace:ws-a", got
    assert got["producer_name"] == "B1", got
    origin = IS.origin_of(got)
    assert (origin.get("producer") or {}).get("producer_code") == "t-000010", origin
    assert (origin.get("producer") or {}).get("producer_name") == "B1", origin

    # 再继承：首源不被后来的源顶掉（与签者格同一口径）。
    again, relayed = IS.seal_row(got, source="B/ws-b", at="2026-02-02T00:00:00+08:00")
    assert again["producer_code"] == "source-workspace:ws-a", again
    origin_of = IS.origin_of(again)
    assert origin_of["relayed"] == [{"workspace": "B/ws-b",
                                     "at": "2026-02-02T00:00:00+08:00"}], origin_of
    assert relayed == ["inherit_origin.relayed"], relayed

    doc = {"artifact_sha": "a" * 64, "artifact_path": "manuscripts/B/b-proof-000001.md",
           "envelope": {"issued_by": "agent-V-V1", "to": "secretary:B"},
           "manuscript_write": {"artifact": {"producer": "agent-B-B1",
                                              "sha256": "b" * 64, "bytes": 123},
                                "body_sha256": "c" * 64}}
    sealed, cells2 = IS.seal_sign(doc, source="A/ws-a", at="2026-01-01T00:00:00+08:00")
    assert "envelope.issued_by" in cells2, cells2
    assert "manuscript_write.artifact.producer" in cells2, cells2
    assert sealed["envelope"]["issued_by"] == "source-workspace:ws-a", sealed
    assert sealed["manuscript_write"]["artifact"]["producer"] == "source-workspace:ws-a"
    # 签的 sha 字段一个不动：artifact.sha256 / bytes / body_sha256 / artifact_sha。
    assert sealed["artifact_sha"] == "a" * 64, sealed
    assert sealed["manuscript_write"]["artifact"]["sha256"] == "b" * 64
    assert sealed["manuscript_write"]["artifact"]["bytes"] == 123
    assert sealed["manuscript_write"]["body_sha256"] == "c" * 64
    origin2 = IS.origin_of(sealed)
    assert (origin2.get("producer") or {}).get("producer") == "agent-B-B1", origin2
