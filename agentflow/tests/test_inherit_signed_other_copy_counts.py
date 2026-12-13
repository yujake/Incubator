# -*- coding: utf-8 -*-
"""继承判据 ④（续）：`signed_other_copy` 按真签收，且收的判据是「签盖的字节 == 本行稿的字节」。

## 现场（2026-12-12，`projects/my-research-3` ⇒ `projects/my-research-4` 的 dry-run）

两条要命的命题被 `reject_no_real_v_sign` 拒，拒因读数都是 `state=signed_other_copy`：

- `stmt:000065`（上一轮的界 `k ≥ ⌈2n/3⌉` 那条定理）：签
  `out/vsigns/31ecb…json` 的 `artifact_sha = 31ecb…`、`artifact_path` 记的是
  `manuscripts/F/f-proof-000002.md`，而行上 `manuscripts["1"]` 记的是
  `manuscripts/B/b-proof-000002.md`；两份稿的 `## 证明` 正文 sha 逐字相同
  （都是 `31ecb…`，盘上扫描命中两份）。
- `stmt:000169`（k-正则图 2k>n 的邻点交集引理）：签 `c09d…` 记
  `manuscripts/B/b-proof-000044.md`，行上记 `manuscripts/F/f-proof-000008.md`；
  两份正文 sha 也都是 `c09d…`（盘上扫描命中两份）。

丢 `000065` 就丢了"旧界"这个对照；而丢失的原因不是"没有真签"，是签里记的载体路径
与行上记的是同一段正文的两份副本。所以继承这一层要按"签盖的字节"认，不按状态词认。

## 判据（本文件逐条钉）

| 格 | 判据 |
|---|---|
| a | 真签 + 同一段正文的另一份副本 ⇒ 收，单列 `inherit_real_v_sign_other_copy`；行上一个字不改 |
| b | 反真空：把本行稿的正文换成另一段（签盖的字节 ≠ 本行稿的字节） ⇒ 拒（`reject_no_real_v_sign`），新档计数回 0 |
| c | 另一端的反真空：行指回签自己那一份副本身 ⇒ 走的是 `inherit_real_v_sign`（新档不许吞掉普通 signed） |
| d | 整趟继承：目标里真有这条命题与它的稿，且继承台账里那两份路径都点得出名 |

## 为什么不在继承时"改指针"

业主的口径是「正文没改，指针指错 ⇒ 可修（改指针，不改正文）」。这一条判据只做放行，
不改任何一格：既不改 `statements.manuscripts`（继承的承诺是"指针按源映射"，见
`test_inherit_landing.py` 的五格判据），也不改签文件里的 `artifact_path`（那是签自己的
留痕）。要不要把指针改成签里那一份，是目标工作区上的数据修复（repair），归业主批，
不归继承偷偷做 —— 继承没有改签、改指针的权力，只有"搬不搬"的权力。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil

import pytest

from agentflow import inherit as INH
from agentflow import inherit_filter as F
from agentflow import schema as S
from agentflow import vsigns as VS
from agentflow.store import Store
from inherit_signs import make_signed_row


def _dump(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / f"{table}.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _workspace(root: pathlib.Path) -> pathlib.Path:
    if root.exists():
        shutil.rmtree(root)
    Store(root).init()
    (root / "data/events.jsonl").write_text("", encoding="utf-8")
    return root


def _other_copy_source(root: pathlib.Path) -> tuple[pathlib.Path, dict, str, str]:
    """造「真签在 F 副本、行指向正文逐字相同的 B 副本」这一档。

    返回 `(root, row, 签里记的路径, 行上记的路径)`。签文件里的 `statement_id` 清空 ——
    产品 2026-12-06 起不再写它，而认签本身只看（稿路径, 正文 sha）。
    """
    _workspace(root)
    row = make_signed_row(root, stmt_id="000001", ms_id="000001",
                          label="夹具：另一份副本",
                          statement_text="夹具：对任意实数 x，x + 0 = x。",
                          body="夹具正文：同一段正文。\n")
    signed_rel = str(row["manuscripts"]["1"])
    copy_rel = "manuscripts/B/b-proof-000001.md"
    (root / copy_rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / signed_rel, root / copy_rel)
    sha = str(row["proof_sha256"])
    sign_path = root / "out" / "vsigns" / f"{sha}.json"
    sign = json.loads(sign_path.read_text(encoding="utf-8"))
    sign["statement_id"] = ""
    sign_path.write_text(json.dumps(sign, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    row["manuscripts"] = {"1": copy_rel}
    row["manuscript_id"] = "000001"
    row["manuscript_family"] = "b-proof"
    row["manuscript_sha256"] = {
        "1": hashlib.sha256((root / copy_rel).read_bytes()).hexdigest()}
    _dump(root, "statements", [row])
    return root, row, signed_rel, copy_rel


@pytest.fixture()
def other_copy(tmp_path):
    return _other_copy_source(tmp_path / "SRC")


def test_a_signed_other_copy_is_a_real_sign(other_copy):
    """a：状态词是 `signed_other_copy`，但签盖的字节就是本行稿的字节 ⇒ 收。"""
    root, row, signed_rel, copy_rel = other_copy
    reading = VS.sign_reading(root, statement_id="000001", manuscript_path=copy_rel)
    assert reading["state"] == "signed_other_copy", reading
    assert (reading.get("credential") or {}).get("manuscript", {}).get("sha_matched") is True

    tri = F.statement_triage(root, [row])
    assert tri["kept"] == ["000001"], tri["rejected"]
    assert tri["by_reason"][F.KEPT_SIGNED_OTHER_COPY] == 1
    kept_row = tri["kept_rows"]["000001"]
    # 行上一个字都不改：指针还是本行那一份、正文还是一字不差的那一段。
    assert kept_row["manuscripts"] == {"1": copy_rel}
    assert kept_row["proof_text"] == row["proof_text"]
    names = {one["stmt_id"]: one for one in tri["signed_other_copy"]}
    assert names["000001"]["sign_path"] == signed_rel
    assert names["000001"]["row_path"] == copy_rel
    assert names["000001"]["body_sha"] == reading["sha"]
    # 判据本身在受控词表里（不是随手写的字符串）。
    assert F.KEPT_SIGNED_OTHER_COPY in F.REASONS
    assert set(tri["by_reason"]) == set(F.REASONS)


def test_b_a_different_body_in_this_copy_is_rejected(other_copy):
    """b 反真空：把本行稿的正文换成另一段 ⇒ 签盖的字节 ≠ 本行稿的字节 ⇒ 拒。"""
    root, row, _signed_rel, copy_rel = other_copy
    path = root / copy_rel
    path.write_text(path.read_text(encoding="utf-8").replace(
        "同一段正文。", "同一段正文（改过）。"), encoding="utf-8")
    reading = VS.sign_reading(root, statement_id="000001", manuscript_path=copy_rel)
    assert reading["state"] != "signed_other_copy", reading

    tri = F.statement_triage(root, [row])
    assert tri["kept"] == []
    assert [one["reason"] for one in tri["rejected"]] == [F.REJECT_NO_REAL_SIGN]
    assert tri["by_reason"][F.KEPT_SIGNED_OTHER_COPY] == 0
    assert tri["signed_other_copy"] == []


def test_c_the_signed_copy_itself_still_reads_plain_signed(other_copy):
    """c 另一端反真空：行指回签自己那一份副本身 ⇒ 走 `inherit_real_v_sign`。"""
    root, row, signed_rel, _copy_rel = other_copy
    row["manuscripts"] = {"1": signed_rel}
    row["manuscript_family"] = "f-proof"
    row["manuscript_sha256"] = {
        "1": hashlib.sha256((root / signed_rel).read_bytes()).hexdigest()}
    _dump(root, "statements", [row])
    reading = VS.sign_reading(root, statement_id="000001", manuscript_path=signed_rel)
    assert reading["state"] == "signed", reading

    tri = F.statement_triage(root, [row])
    assert tri["kept"] == ["000001"], tri["rejected"]
    assert tri["by_reason"][F.KEPT_SIGNED] == 1
    assert tri["by_reason"][F.KEPT_SIGNED_OTHER_COPY] == 0


def test_d_the_inheritance_carries_it_end_to_end(other_copy, tmp_path):
    """d：整趟继承把这条命题、它的稿与签都搬进目标（不是"筛选里绿、落盘丢"）。"""
    source, row, signed_rel, copy_rel = other_copy
    target = tmp_path / "T"
    got = INH.inherit_workspace(source, target)
    assert got["checked"], got["problems"]
    stored = Store(target).rows("statements")
    assert len(stored) == 1, stored
    kept = stored[0]
    assert kept["label"] == row["label"]
    rel = str((kept.get("manuscripts") or {}).get("1") or "")
    assert rel and (target / rel).is_file(), (rel, sorted(
        p.relative_to(target).as_posix() for p in target.rglob("manuscripts/*")))
    # 正文守恒：目标那一份的 `## 证明` 与源那一份逐字相同。
    from agentflow import proofregistry as PR
    src_body = PR.proof_sha(VS.manuscript_proof_body(
        (source / copy_rel).read_text(encoding="utf-8")))
    dst_body = PR.proof_sha(VS.manuscript_proof_body(
        (target / rel).read_text(encoding="utf-8")))
    assert src_body == dst_body == row["proof_sha256"]
    # 继承台账里逐条点名"签在哪一份副本上"。
    triage = got.get("triage") or {}
    assert triage["by_reason"][F.KEPT_SIGNED_OTHER_COPY] == 1, triage
    named = {one["stmt_id"]: one for one in triage.get("signed_other_copy") or []}
    assert named["000001"]["body_sha"] == row["proof_sha256"]
    assert named["000001"]["sign_path"].endswith("f-proof-000001.md")
    assert named["000001"]["row_path"].endswith("b-proof-000001.md")
    assert (target / "out/vsigns" / f"{row['proof_sha256']}.json").is_file()
