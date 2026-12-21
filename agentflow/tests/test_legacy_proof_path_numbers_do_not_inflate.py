# -*- coding: utf-8 -*-
"""回归：遗留高号证明路径/同正文 alias 不得把新证明号顶成 p62（2026-12-21）。

现场：O7→O9 的 stmt:000019 继承来 verifications path_group=58/60（proofs 已压成
1..3）与 manuscripts[61]（p3 的同正文副本）；`assign_path_group` 取 max+1，把 O9
第一条新证明排成 p62（随后 B 的副本又落成 63..66）。修复：canonical 组之外的
旧高号按正文 sha / 稿路径并回 canonical；同正文/同稿的 manuscript alias 不造新组；
继承重写 verifications 时 path_group 随 proof_no 一起重排。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import inherit_land as LAND
from agentflow import manuscriptpaths as MP
from agentflow import proofregistry as PR
from agentflow.store import Store


def _legacy_ws(tmp_path):
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True)
    (root / "manuscripts/B").mkdir(parents=True)
    (root / "verifications").mkdir()

    def mk(rel, body):
        p = root / rel
        p.write_text("# F 的证明手稿：测试\n\n- 稿族：b-proof\n\n## 命题\n\nP\n\n"
                     "## 证明\n\n" + body + "\n", encoding="utf-8")
        return rel

    b1 = "1. 设 m=1。\n2. 得结论。"
    b2 = "1. 另法：设 m=2。\n2. 得结论。"
    b3 = "1. 第三法：对 n 归纳。\n2. 得结论。"
    r1 = mk("manuscripts/B/b-proof-000001.md", b1)
    r2 = mk("manuscripts/B/b-proof-000002.md", b2)
    r3 = mk("manuscripts/B/b-proof-000003.md", b3)
    r61 = mk("manuscripts/B/b-proof-000061.md", b3)      # p3 的同正文副本（旧 alias）
    r63 = mk("manuscripts/B/b-proof-000063.md", b3)      # 再来一份同正文 B 副本
    sh1 = PR.proof_sha((root / r1).read_text(encoding="utf-8"))
    sh3 = PR.proof_sha((root / r3).read_text(encoding="utf-8"))
    row = {
        "stmt_id": "000019", "kind": "proposition", "label": "p",
        "statement_text": "P", "statement_full": "P", "proof_text": b1,
        "proof_no": 3,
        "proofs": [{"proof_no": 1, "text": b1}, {"proof_no": 2, "text": b2},
                   {"proof_no": 3, "text": b3}],
        "manuscripts": {"1": r1, "2": r2, "3": r3, "61": r61, "63": r63},
        "manuscript_sha256": {"1": "a", "2": "b", "3": "c", "61": "d", "63": "e"},
    }
    (root / "data/statements.json").write_text(
        json.dumps({"schema_version": 2, "rows": [row]}), encoding="utf-8")
    (root / "data/dependencies.json").write_text(
        json.dumps({"schema_version": 2, "rows": []}), encoding="utf-8")
    (root / "verifications/000019.jsonl").write_text("\n".join(json.dumps(x) for x in [
        {"statement_id": "000019", "verdict": "成立", "proof_sha256": sh1,
         "path_group": 58, "manuscript": r1, "at": "2026-12-20T01:36:38+08:00"},
        {"statement_id": "000019", "verdict": "成立", "proof_sha256": sh3,
         "path_group": 60, "manuscript": r3, "at": "2026-12-20T06:02:32+08:00"},
    ]) + "\n", encoding="utf-8")
    return root, {"r1": r1, "r2": r2, "r3": r3, "r61": r61, "r63": r63, "sh3": sh3}


def test_legacy_high_groups_and_same_body_aliases_do_not_inflate_paths(tmp_path):
    root, info = _legacy_ws(tmp_path)
    st = Store(root)
    rd = MP.path_reading(st, root, statement_id="000019")
    assert rd.get("checked") is True and rd.get("count") == 3, rd
    assert [p["path_group"] for p in rd["paths"]] == [1, 2, 3], rd["paths"]
    assert rd["paths"][2]["manuscript"] == info["r3"], rd["paths"][2]
    # 新证明（正文不同于已有三条）应排第 4 条，而不是 62。
    ng = MP.assign_path_group(store=st, root=root, statement_id="000019",
                              manuscript="manuscripts/B/b-proof-000099.md",
                              body_sha="f" * 64)
    assert ng.get("path_group") == 4, ng
    assert ng.get("existing") is False, ng


def test_inherit_rewrites_verification_path_group_with_proof_no(tmp_path):
    root, info = _legacy_ws(tmp_path)
    path = root / "verifications/000019.jsonl"
    proof_rows = {"000019": {"stmt_id": "000019", "proof_no": 3,
                              "manuscripts": {"1": info["r1"], "2": info["r2"],
                                              "3": info["r3"]}}}
    rows = LAND._rewrite_verification(
        path, {}, {}, {info["r3"]: info["r3"]}, [], proof_rows=proof_rows,
        statement_hint="000019")
    got = [r for r in rows if r.get("manuscript") == info["r3"]]
    assert got and str(got[0].get("proof_no")) == "3", rows
    assert int(got[0].get("path_group")) == 3, got
