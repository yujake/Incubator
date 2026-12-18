# -*- coding: utf-8 -*-
"""经验继承判据 ⑤：继承 V 签时，签者格写成源工作区（业主 2026-12-12 裁定）。

业主原话（逐字）：

> 「继承 V 签时，签者一律写成源工作区以防签者名与当前工作区角色混淆」

## 现场

真机 `projects/my-research-3` 的 21 份签继承自 `projects/my-research-2`：签文件的
`envelope.issued_by` 与复核行的 `verifier` 原样留着源工作区的演员标签
（`agent-V-V1` / `agent-V-V2` / `agent-V-V-mid-s1` …），`reviewer_instance_code`
是源工作区的台账号。目标工作区自己这一趟也跑过同名的 `agent-V-V2`（12 行 pending），
`tasks` 里也有同号的 `t-000139` / `t-000182`（都是本工作区自己的 V 任务）
⇒ 读侧只凭这一格分不清「这一签是源工作区签的还是本趟签的」。

## 四条判据（成对）

- ① 正控：继承 `projects/paper-rewrite-2`（真机源，25 份签 / 92 行复核行）
  ⇒ 目标签者格是 `source-workspace:paper-rewrite-2`；签的正文 sha 逐字未变；
- ② 正控：原签者 / 源工作区路径 / 继承时刻在 `inherit_origin` 与悬停读数里读得到；
- ③ 反真空：把 `seal_rows` / `seal_sign` 打桩成不改 ⇒ ① 的检查函数必红，
  而正文 sha 仍然逐字未变（红只红在签者格上）；
- ④ 真机只读复核不在这里跑（它要读两份 `projects/` 真机 + 一次 repair）：
  读数留在 `temp/signs-source-ws/REPORT.md`，产品判据只钉行为。

## 为什么用 p2 而不是 my-research-2 做源

`my-research-2` 现在过不了当前 schema 的继承前守卫（14 行旧 experiment 的
`evidence_kind=proof` 与穷举口径冲突）⇒ 继承会在写盘前受控拒。p2 是既有判据
（`test_inherit_sign_contract.py`）已经钉住的真机源，用它才能同时钉「真 V 签」与
「正文 sha 不变」。
"""
from __future__ import annotations

import json
import pathlib
import shutil

import pytest

from agentflow import inherit as INH
from agentflow import inherit_signers as IS
from agentflow import vsigns as VS
from agentflow.webui import signercell as SC

REPO = pathlib.Path(__file__).resolve().parents[2]
P2 = REPO / "projects" / "paper-rewrite-2"
SOURCE_NAME = "paper-rewrite-2"
SOURCE_LABEL = f"source-workspace:{SOURCE_NAME}"
LEDGER_REL = "data/inherit-ledger.json"


# ---------------------------------------------------------------- 夹具

@pytest.fixture(scope="module")
def inherited(tmp_path_factory):
    """p2 ⇒ 一个新目录的真继承（只写临时工作区，p2 只读）。"""
    if not P2.is_dir():
        pytest.skip(f"{P2} 不在盘上")
    target = tmp_path_factory.mktemp("inherit-signers") / "ws"
    got = INH.inherit_workspace(P2, target)
    assert got["checked"], got["problems"]
    return target, got


def _files_of(target: pathlib.Path) -> dict[str, str]:
    """继承台账里 `目标相对路径 -> 源工作区绝对路径`（多源时取第一份）。"""
    doc = json.loads((target / LEDGER_REL).read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for source, view in sorted((doc.get("sources") or {}).items()):
        for _src_rel, dest_rel in ((view or {}).get("files") or {}).items():
            out.setdefault(str(dest_rel), str(source))
    return out


def _sign_rels(target: pathlib.Path) -> list[str]:
    return sorted(rel for rel in _files_of(target)
                  if rel.startswith("out/vsigns/") and rel.endswith(".json")
                  and not rel.endswith("issued.json"))


def _row_rels(target: pathlib.Path) -> list[str]:
    return sorted(rel for rel in _files_of(target)
                  if rel.startswith("verifications/") and rel.endswith(".jsonl"))


def _rows(path: pathlib.Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def _source_of(target: pathlib.Path, dest_rel: str) -> pathlib.Path:
    """目标文件对应的源文件（继承台账 `files` 的源相对路径）。"""
    doc = json.loads((target / LEDGER_REL).read_text(encoding="utf-8"))
    for source, view in (doc.get("sources") or {}).items():
        for src_rel, dest in ((view or {}).get("files") or {}).items():
            if str(dest) == dest_rel:
                return pathlib.Path(str(source)) / str(src_rel)
    raise AssertionError(f"继承台账里找不到 {dest_rel} 的源")


# ---------------------------------------------------------------- ① 正控

def _signer_problems(target: pathlib.Path) -> list[str]:
    """① 的检查函数：签者格 / 产出方格是源工作区写法，且签绑定的正文 sha 逐字未变。"""
    problems: list[str] = []
    signs = _sign_rels(target)
    rows_files = _row_rels(target)
    if len(signs) != 25:
        problems.append(f"继承来的签是 {len(signs)} 份（夹具前提 25 份）")
    sealed_signs = 0
    for rel in signs:
        doc = json.loads((target / rel).read_text(encoding="utf-8"))
        env = doc.get("envelope") or {}
        if env.get("issued_by") != SOURCE_LABEL:
            problems.append(f"{rel} 的 envelope.issued_by 是 {env.get('issued_by')!r}")
        artifact_producer = ((doc.get("manuscript_write") or {}).get("artifact")
                             or {}).get("producer")
        if artifact_producer != SOURCE_LABEL:
            problems.append(
                f"{rel} 的 manuscript_write.artifact.producer 是 {artifact_producer!r}")
        source_doc = json.loads(_source_of(target, rel).read_text(encoding="utf-8"))
        if doc.get("artifact_sha") != source_doc.get("artifact_sha"):
            problems.append(f"{rel} 的 artifact_sha 变了（签的正文 sha 不许动）")
        want = [str(one.get("proof_sha256") or "")
                for one in (source_doc.get("passes") or []) if isinstance(one, dict)]
        got = [str(one.get("proof_sha256") or "")
               for one in (doc.get("passes") or []) if isinstance(one, dict)]
        if want != got:
            problems.append(f"{rel} 的 passes[*].proof_sha256 变了（签的正文 sha 不许动）")
        sealed_signs += 1
    sealed_rows = 0
    unsealed_rows = 0
    for rel in rows_files:
        for row in _rows(target / rel):
            origin = IS.origin_of(row)
            if not origin:
                # 既没有签者格、也没有 origin 的行不在这条判据的射程内（不是签者格）。
                if (row.get("verifier") or row.get("reviewer_instance_code")
                        or row.get("producer_code")):
                    problems.append(f"{rel} 的 {row.get('verification_id')} "
                                    "有签者格 / 产出方格却没有 origin")
                unsealed_rows += 1
                continue
            if row.get("verifier") != SOURCE_LABEL:
                problems.append(f"{rel} 的 {row.get('verification_id')} verifier="
                                f"{row.get('verifier')!r}")
            if row.get("reviewer_instance_code") != SOURCE_LABEL:
                problems.append(f"{rel} 的 {row.get('verification_id')} "
                                f"reviewer_instance_code="
                                f"{row.get('reviewer_instance_code')!r}")
            if row.get("producer_code") != SOURCE_LABEL:
                problems.append(f"{rel} 的 {row.get('verification_id')} producer_code="
                                f"{row.get('producer_code')!r}")
            sealed_rows += 1
    if not sealed_signs or not sealed_rows:
        problems.append("继承来的签 / 复核行一份都没封 ⇒ 这条判据是真空的")
    if unsealed_rows:
        problems.append(f"{unsealed_rows} 行没有签者格也没有 origin（夹具变了？）")
    return problems


def test_a_inherited_signers_are_the_source_workspace_and_body_sha_is_unchanged(
        inherited) -> None:
    """① 正控：25 份签 + 92 行复核行的签者格都是 `source-workspace:p2`；正文 sha 不变。"""
    target, _got = inherited
    problems = _signer_problems(target)
    assert problems == [], problems
    # 签仍然有效：复算走产品那一口（签者名不是有效性凭据）。
    rows = [row for rel in _row_rels(target) for row in _rows(target / rel)]
    sid = next(str(row.get("statement_id") or row.get("stmt_id") or "")
               for row in rows if row.get("statement_id") or row.get("stmt_id"))
    reading = VS.sign_reading(target, sid)
    assert reading.get("checked"), reading
    assert reading.get("state") == "signed", reading


# ---------------------------------------------------------------- ② 追溯信息

def test_b_original_signer_source_path_and_inherit_time_are_readable(inherited) -> None:
    """② 正控：原签者 / 源路径 / 继承时刻在 `inherit_origin` 与悬停里读得到。"""
    target, got = inherited
    signs = _sign_rels(target)
    assert signs, "没有继承来的签 ⇒ ② 是真空的"
    source_resolved = str(P2.resolve())
    for rel in signs:
        doc = json.loads((target / rel).read_text(encoding="utf-8"))
        origin = IS.origin_of(doc)
        assert origin.get("workspace") == source_resolved, (rel, origin)
        assert origin.get("workspace_name") == SOURCE_NAME, (rel, origin)
        assert origin.get("at_state") == "recorded", (rel, origin)
        assert origin.get("at"), (rel, origin)
        source_doc = json.loads(_source_of(target, rel).read_text(encoding="utf-8"))
        assert (origin.get("signer") or {}).get("issued_by") == \
            (source_doc.get("envelope") or {}).get("issued_by"), (rel, origin)
        assert (origin.get("producer") or {}).get("producer") == \
            ((source_doc.get("manuscript_write") or {}).get("artifact")
             or {}).get("producer"), (rel, origin)
        sentence = IS.origin_reading(doc)
        assert SOURCE_NAME in sentence and source_resolved in sentence, sentence
        assert str((source_doc.get("envelope") or {}).get("issued_by")) in sentence, sentence
        assert "继承时刻" in sentence, sentence
    # 行上的原签者 / 原台账号 / 原审校趟同样进了 origin。
    for rel in _row_rels(target):
        source_rows = _rows(_source_of(target, rel))
        for index, row in enumerate(_rows(target / rel)):
            origin = IS.origin_of(row)
            assert origin, (rel, index)
            signer = origin.get("signer") or {}
            source_row = source_rows[index]
            assert signer.get("verifier") == str(source_row.get("verifier") or ""), (
                rel, index, signer, source_row.get("verifier"))
            if source_row.get("reviewer_instance_code"):
                assert signer.get("reviewer_instance_code") == \
                    str(source_row.get("reviewer_instance_code")), (rel, index)
            if source_row.get("reviewer_task_id"):
                assert signer.get("reviewer_task_id") == \
                    str(source_row.get("reviewer_task_id")), (rel, index)
            producer = origin.get("producer") or {}
            if source_row.get("producer_code"):
                assert producer.get("producer_code") == \
                    str(source_row.get("producer_code")), (rel, index, producer)
            if source_row.get("producer_name"):
                assert producer.get("producer_name") == \
                    str(source_row.get("producer_name")), (rel, index, producer)
    # 继承读数里也有一格（不需要读盘就能看到这一趟封了几份签 / 几行）。
    reading = got["readings"]["signers"]
    assert reading["source"] == SOURCE_LABEL, reading
    assert reading["signs"] == len(signs), reading
    assert reading["rows"] == sum(len(_rows(target / rel)) for rel in _row_rels(target)), reading
    # 2026-12-18 L2：每行多封一格 `producer_code`，每份签多封一格
    # `manuscript_write.artifact.producer` ⇒ 行 2 格 + 签 2 格 + 行 1 格产出方。
    assert reading["cells"] == reading["rows"] * 3 + reading["signs"] * 2, reading
    # 网页「签名者」那一列：主显示源工作区，悬停带原签者与继承时刻。
    row = _rows(target / _row_rels(target)[0])[0]
    cell = SC.verification_identity_rows([row], None)[0]
    assert cell["reviewer_instance_code_word"] == SOURCE_LABEL, cell
    assert cell["reviewer_code_name"] == "", cell
    title = cell["reviewer_code_title"]
    assert SOURCE_NAME in title and "继承时刻" in title, title
    assert str((IS.origin_of(row).get("signer") or {}).get("verifier")) in title, title


# ---------------------------------------------------------------- ③ 反真空

def test_c_reverting_the_seal_goes_red_while_body_sha_stays(tmp_path, monkeypatch) -> None:
    """③ 反真空：seal 打桩成不改 ⇒ ① 的检查函数必红；正文 sha 仍逐字未变。"""
    if not P2.is_dir():
        pytest.skip(f"{P2} 不在盘上")
    monkeypatch.setattr(IS, "seal_rows", lambda rows, **kw: (list(rows), 0, 0))
    monkeypatch.setattr(IS, "seal_sign", lambda doc, **kw: (dict(doc), []))
    target = tmp_path / "ws"
    got = INH.inherit_workspace(P2, target)
    assert got["checked"], got["problems"]
    problems = _signer_problems(target)
    assert problems, "把签者格改回演员标签之后 ① 仍然绿 ⇒ 判据是橡皮图章"
    assert any("envelope.issued_by" in one for one in problems), problems
    # 红只红在签者格：正文 sha 两端仍然逐字相同（证明 ① 不是靠改签骗绿的）。
    for rel in _sign_rels(target):
        doc = json.loads((target / rel).read_text(encoding="utf-8"))
        source_doc = json.loads(_source_of(target, rel).read_text(encoding="utf-8"))
        assert doc.get("artifact_sha") == source_doc.get("artifact_sha"), rel


# ---------------------------------------------------------------- ④ 老行 repair

def _copy_inherited(target: pathlib.Path, dest: pathlib.Path) -> pathlib.Path:
    """只拷 repair 要读的那几样（台账 + 签 + 复核台账），不搬整份工作区。"""
    (dest / "data").mkdir(parents=True)
    shutil.copy2(target / LEDGER_REL, dest / LEDGER_REL)
    for rel in _sign_rels(target) + _row_rels(target):
        source = target / rel
        if not source.is_file():
            continue
        to = dest / rel
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, to)
    return dest


def _unseal(target: pathlib.Path) -> None:
    """把继承后的签者格退回演员标签（= 改前继承落盘的样子），并删掉 origin。"""
    for rel in _sign_rels(target):
        path = target / rel
        doc = json.loads(path.read_text(encoding="utf-8"))
        origin = IS.origin_of(doc)
        issuer = (origin.get("signer") or {}).get("issued_by")
        if issuer:
            doc["envelope"]["issued_by"] = issuer
        doc.pop(IS.ORIGIN_CELL, None)
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")
    for rel in _row_rels(target):
        path = target / rel
        rows = _rows(path)
        for row in rows:
            signer = (IS.origin_of(row).get("signer") or {})
            if signer.get("verifier"):
                row["verifier"] = signer["verifier"]
            if signer.get("reviewer_instance_code"):
                row["reviewer_instance_code"] = signer["reviewer_instance_code"]
            else:
                row.pop("reviewer_instance_code", None)
            row.pop(IS.ORIGIN_CELL, None)
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n"
                                for row in rows), encoding="utf-8", newline="\n")


def test_d_old_rows_repair_is_dry_run_by_default_and_keep_the_body_sha(
        inherited, tmp_path) -> None:
    """④ 老行 repair：缺省 dry-run 列清单、一个字节不写；--apply 后签者格与 origin 对上。"""
    target, _got = inherited
    copy = _copy_inherited(target, tmp_path / "repair-copy")
    _unseal(copy)
    before_signs = {rel: (copy / rel).read_bytes() for rel in _sign_rels(copy)}
    before_rows = {rel: (copy / rel).read_bytes() for rel in _row_rels(copy)}

    dry = IS.repair_workspace_signers(copy, apply=False)
    assert dry["checked"], dry["problems"]
    assert dry["state"] == "would_change", dry
    assert dry["changed_signs"] == len(before_signs), dry
    assert dry["changed_rows"] > 0, dry
    for rel, data in before_signs.items():
        assert (copy / rel).read_bytes() == data, f"干跑写了盘：{rel}"
    for rel, data in before_rows.items():
        assert (copy / rel).read_bytes() == data, f"干跑写了盘：{rel}"

    applied = IS.repair_workspace_signers(copy, apply=True)
    assert applied["checked"], applied["problems"]
    assert applied["state"] == "applied", applied
    assert applied["verified"]["signs"] == len(before_signs), applied["verified"]
    assert applied["verified"]["rows"] == len(before_rows), applied["verified"]
    assert applied["snapshot"], applied
    assert (copy / applied["ledger"]).is_file(), applied
    for rel in _sign_rels(copy):
        doc = json.loads((copy / rel).read_text(encoding="utf-8"))
        assert (doc.get("envelope") or {}).get("issued_by") == SOURCE_LABEL, rel
        origin = IS.origin_of(doc)
        assert origin.get("at_state") == "not_recorded", (rel, origin)
        assert origin.get("at") == "", (rel, origin)
        assert "没有记继承时刻" in str(origin.get("at_why") or ""), (rel, origin)
        source_doc = json.loads(_source_of(target, rel).read_text(encoding="utf-8"))
        assert doc.get("artifact_sha") == source_doc.get("artifact_sha"), rel
    for rel in _row_rels(copy):
        for row in _rows(copy / rel):
            assert row.get("verifier") == SOURCE_LABEL, (rel, row.get("verification_id"))
            assert row.get("reviewer_instance_code") == SOURCE_LABEL, (
                rel, row.get("verification_id"))
    # 幂等：再跑一次没有可改的。
    again = IS.repair_workspace_signers(copy, apply=False)
    assert again["state"] == "nothing_to_do", again


def test_e_reinheritance_keeps_the_first_source_and_records_the_chain() -> None:
    """再继承（C 从 B、B 从 A）：首签的源不被后来的源顶掉，链进 `relayed`。"""
    row = {"verifier": "agent-V-V1", "reviewer_task_id": "t-000182"}
    first, cells = IS.seal_row(row, source="A/ws-a", at="2026-01-01T00:00:00+08:00")
    assert cells == ["verifier", "reviewer_instance_code"], cells
    assert first["verifier"] == "source-workspace:ws-a", first
    second, _cells = IS.seal_row(first, source="B/ws-b", at="2026-02-02T00:00:00+08:00")
    origin = IS.origin_of(second)
    assert second["verifier"] == "source-workspace:ws-a", second
    assert origin["workspace"] == "A/ws-a", origin
    assert origin["relayed"] == [{"workspace": "B/ws-b",
                                  "at": "2026-02-02T00:00:00+08:00"}], origin
    sentence = IS.origin_reading(second)
    assert "再继承链" in sentence and "ws-b" in sentence, sentence
