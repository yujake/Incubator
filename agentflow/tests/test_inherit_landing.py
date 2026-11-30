# -*- coding: utf-8 -*-
"""经验继承判据 ②：落盘后的台账同步、稿头、E 落点、运行时态与端到端 verify。

一次继承在 session 夹具里做一次（`tmp_path_factory`），各条判据只读同一份目标工作区。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from agentflow import inherit as INH
from agentflow import manuscriptfamily as MF
from agentflow import manuscriptids as MIDS
from agentflow import vsigns as VS
from agentflow.store import Store
from agentflow.verify import verify_all

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC = REPO / "projects" / "ode-cdc-p346"


@pytest.fixture(scope="session")
def inherited(tmp_path_factory):
    target = tmp_path_factory.mktemp("inherit-e2e") / "ws"
    got = INH.inherit_workspace(SRC, target)
    assert got["checked"], got["problems"]
    return target, got


def _rows(store: Store, table: str) -> list[dict]:
    return store.rows(table)


def _mapped(plan: dict, rel: str) -> str:
    return str((plan.get("rel_map") or {}).get(rel, rel))


def _id_of(rel: str) -> str:
    return str(MF.classify_manuscript(rel).get("manuscript_id") or "")


def test_statements_five_cells_point_at_new_numbers(inherited):
    """d 台账同步（statements 五格）： manuscripts / manuscript_id / quote_carrier /
    line_range / bits.evidence.numeric.* 全部指向新号。

    对照的是源行（不是目标行）：目标行里的路径若还是旧名，逐格相等断言会当场红。
    """
    target, got = inherited
    plan = got["plan"]
    rel_map = plan["rel_map"]
    source = INH.cited_closure(SRC)["tables"]["statements"]
    store = Store(target)
    by_id = {row["stmt_id"]: row for row in _rows(store, "statements")}
    for src in source:
        sid = src["stmt_id"]
        row = by_id[sid]
        mss = src.get("manuscripts") or {}
        expected = {key: _mapped(plan, rel) for key, rel in mss.items()}
        if mss:
            assert row.get("manuscripts") == expected, sid
        for key, mapped in expected.items():
            assert (target / mapped).is_file(), f"{sid}.manuscripts[{key}] 指向 {mapped}"
            want = hashlib.sha256((target / mapped).read_bytes()).hexdigest()
            assert (row.get("manuscript_sha256") or {})[key] == want
        if expected:
            highest = sorted(expected, key=lambda k: int(k))[-1]
            expected_mid = _id_of(expected[highest])
            assert row.get("manuscript_id") == expected_mid, sid
            assert row.get("manuscript_family") == MF.classify_manuscript(
                expected[highest]).get("family")
        carrier = src.get("quote_carrier")
        if isinstance(carrier, dict) and carrier.get("manuscript"):
            mapped = _mapped(plan, carrier["manuscript"])
            assert row["quote_carrier"]["manuscript"] == mapped
            assert row["quote_carrier"]["manuscript_id"] == _id_of(mapped)
        label = str((src.get("line_range") or {}).get("label") or "")
        if "/" in label:
            expected_label = _mapped(plan, label)
            assert (row.get("line_range") or {}).get("label") == expected_label
            assert (target / expected_label).is_file()
        numeric = ((src.get("bits") or {}).get("evidence") or {}).get("numeric") or {}
        if isinstance(numeric, dict):
            for key in ("script", "manuscript"):
                raw = str(numeric.get(key) or "")
                if "/" in raw:
                    assert row["bits"]["evidence"]["numeric"][key] == _mapped(plan, raw)
                    assert (target / _mapped(plan, raw)).is_file(), (sid, key, raw)
            for index, entry in enumerate(numeric.get("entries") or []):
                raw = str((entry or {}).get("script") or "")
                if "/" in raw:
                    assert row["bits"]["evidence"]["numeric"]["entries"][index]["script"] \
                        == _mapped(plan, raw)
                    assert (target / _mapped(plan, raw)).is_file(), (sid, index)


def test_experiments_and_sign_files_point_at_new_numbers(inherited):
    """d 台账同步（experiments 三格 + 签凭据两类）：路径全部可打开、签名与稿头同号。"""
    target, got = inherited
    plan = got["plan"]
    store = Store(target)
    for row in _rows(store, "experiments"):
        if row.get("code_path"):
            assert (target / row["code_path"]).is_file()
        if row.get("manuscript"):
            assert (target / _mapped(plan, row["manuscript"])).is_file()
        for rel in row.get("artifact_paths") or []:
            assert (target / rel).is_file(), rel
        obs = row.get("observations") or {}
        numeric = obs.get("numeric_manuscript") or {}
        if numeric.get("path"):
            assert (target / numeric["path"]).is_file(), numeric["path"]
            assert numeric["path"] == f"manuscripts/E/e-num-{int(row['experiment_id']):06d}.md"
        if (numeric.get("claim") or {}).get("rel"):
            assert (target / numeric["claim"]["rel"]).is_file()
    # 签文件：artifact_path / manuscript_write.path / artifact.path / reading.manuscript_id
    sign_files = sorted((target / "out/vsigns").glob("*.json"))
    assert len([p for p in sign_files if p.name != "issued.json"]) == 9
    for path in sign_files:
        if path.name == "issued.json":
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        artifact = str(doc.get("artifact_path") or "")
        assert (target / artifact).is_file(), (path.name, artifact)
        write = doc.get("manuscript_write") or {}
        assert write.get("path") == artifact
        assert (write.get("artifact") or {}).get("path") == artifact
        reading = write.get("reading") or {}
        assert reading.get("manuscript_id") == _id_of(artifact)
        mark = str(reading.get("mark") or "")
        assert f"手稿号={_id_of(artifact)}" in mark
        # 反真空：改前那一版签文件指向的是旧名（旧名在新工作区不是这一份稿）
        assert reading.get("identity_state") == "resolved"
    # 复核台账：只留"被继承的稿"的指针；指向未继承稿的那四行被点名，不是静默留空
    verification = (target / "verifications/000039.jsonl").read_text(encoding="utf-8")
    rows = [json.loads(line) for line in verification.splitlines() if line.strip()]
    assert len(rows) == 4
    for row in rows:
        assert row.get("manuscript") == ""
        assert row.get("object_path") == ""
        assert row.get("inherit_reading") == "manuscript_not_inherited"
        assert row.get("inherit_source_path") == "manuscripts/B/b-proof-000010.md"
    # 签索引：只保留继承来的稿（10 个 F 签；B 000010 的 v-000001..4 不在里面）
    issued = json.loads((target / "out/vsigns/issued.json").read_text(encoding="utf-8"))
    paths = {entry["artifact_path"] for entry in issued["signs"]}
    assert len(paths) == 10
    assert all((target / rel).is_file() for rel in paths)
    assert "manuscripts/B/b-proof-000010.md" not in paths


def test_renamed_manuscript_headers_carry_the_new_number(inherited):
    """e 稿头：被改名稿的 `手稿号=` 与新号一致；`命题号`（若在）保持原命题不动。"""
    target, got = inherited
    plan = got["plan"]
    renamed = [pair for pairs in plan["renamed"].values() for pair in pairs]
    assert len(renamed) == 9
    for pair in renamed:
        text = (target / pair["target"]).read_text(encoding="utf-8")
        marking = [line for line in text.splitlines()
                   if line.strip().startswith("- V 签：")]
        if not marking:
            # B 侧稿没有签块（不参与 V 签）；它只按文件名换号
            assert pair["source"].startswith("manuscripts/B/")
            continue
        line = marking[0]
        assert f"手稿号={pair['new']}" in line
        assert f"手稿号={pair['old']}" not in line
        reading = VS.manuscript_sign_reading(text, manuscript_path=pair["target"])
        assert reading["identity_state"] == "resolved", (pair, reading)
        assert reading["manuscript_id"] == pair["new"]
        assert reading["manuscript_key"] == pair["new"]
        # 命题号（老盘第 8 格）若存在，它属于 statements，不是稿号 ⇒ 不许跟着改
        for cell in line.split("；"):
            if cell.startswith("命题号="):
                value = cell.split("=", 1)[1].strip()
                if value not in ("", "未在册"):
                    assert any(row.get("stmt_id") == value
                               for row in Store(target).rows("statements"))


def test_manuscript_header_cells_are_rewritten_and_the_body_is_untouched(tmp_path):
    """e 稿头：`手稿号=` 与 `命题号=stmt:` 一起改；正文一个字节不碰（它是被签的那一份）。

    为什么只改稿头：`正文sha` 是 `## 证明` 那一节的 sha（`depsection.proof_body`），
    改正文会让 V 那一签不再覆盖它 —— 继承没有签发的权力。
    """
    path = tmp_path / "f-proof-000007.md"
    body = "正文第一段\n正文第二段\n"
    sign = ("- V 签：已签=true；判词=成立；连续=3/3；正文sha=" + "a" * 64
            + "；时间=2026-01-01T00:00:00+08:00；签名者=secretary:F；"
            "台账=verifications/pending/" + "a" * 64 + ".jsonl#u-000001；"
            "手稿号=000007；命题号=stmt:000035\n")
    text = ("# 标题\n\n" + sign + "\n## 证明\n\n" + body)
    path.write_text(text, encoding="utf-8")
    data = INH.rewrite_manuscript_bytes(
        path.read_bytes(), old_id="000007", new_id="000005",
        rel_map={}, id_maps={"stmt": {"000035": "000001"}})
    out = data.decode("utf-8").replace("\r\n", "\n")
    head, _sep, proved = out.partition("## 证明")
    assert "手稿号=000005" in head and "手稿号=000007" not in head
    assert "命题号=stmt:000001" in head and "命题号=stmt:000035" not in head
    assert proved == "\n\n" + body          # 正文逐字保留
    # 反真空：没有 `## 证明` 的稿只改 `- ` 起头的稿头行，别的行不碰
    plain = tmp_path / "e-num-000001.md"
    plain.write_text("# 实验稿\n\n- 实验号：exp:000001\n\n结论正文 exp:000001 不变。\n",
                     encoding="utf-8")
    got = INH.rewrite_manuscript_bytes(
        plain.read_bytes(), old_id="000001", new_id="000009",
        rel_map={}, id_maps={"exp": {"000001": "000004"}}).decode("utf-8")
    assert "- 实验号：exp:000004" in got
    assert "结论正文 exp:000001 不变。" in got      # 非稿头行不动


def test_e_numeric_manuscripts_land_in_manuscripts_E(inherited):
    """h E 侧：三份 e-num 落到 `manuscripts/E/`，旧 `work/E` 不再被认。"""
    target, got = inherited
    assert not (target / "work/E").exists()
    for n in (0, 1, 2):
        rel = f"manuscripts/E/e-num-{n:06d}.md"
        assert (target / rel).is_file()
        assert MF.classify_manuscript(rel)["family"] == "e-num"
    assert not (target / "work/E/e-num-000000.md").exists()
    store = Store(target)
    for row in _rows(store, "experiments"):
        numeric = (row.get("observations") or {}).get("numeric_manuscript") or {}
        assert numeric["path"] == f"manuscripts/E/e-num-{int(row['experiment_id']):06d}.md"
        assert numeric["claim"]["rel"] == numeric["path"]
    # 命题侧那两格数值证据也改了落点（work/E → manuscripts/E）
    numeric_rows = [row for row in _rows(store, "statements")
                    if ((row.get("bits") or {}).get("evidence") or {}).get("numeric")]
    assert len(numeric_rows) == 2
    for row in numeric_rows:
        path = row["bits"]["evidence"]["numeric"]["manuscript"]
        assert path.startswith("manuscripts/E/e-num-")
        assert (target / path).is_file()


def test_code_and_lean_keep_their_paths_and_hashes(inherited, tmp_path):
    """g 程序与 Lean：`code_path` / `code_hash` 原样，hash 与内容一致（改一字节 ⇒ 不成立）。"""
    target, got = inherited
    store = Store(target)
    experiments = _rows(store, "experiments")
    assert len(experiments) == 3
    for row in experiments:
        path = target / row["code_path"]
        assert path.is_file(), row["code_path"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest[:16] == row["code_hash"]
        tampered = tmp_path / ("tampered-" + path.name)
        tampered.write_bytes(path.read_bytes() + b"\n# one extra byte\n")
        assert hashlib.sha256(tampered.read_bytes()).hexdigest()[:16] != row["code_hash"]
    # L 侧：本工作区 0 份 Lean —— `code/formal/` 的缺席不是缺陷
    assert not (target / "code/formal").exists()
    assert all(row.get("method") == "numeric" for row in experiments)


def test_runtime_state_is_empty_and_counters_have_no_holes(inherited):
    """i 运行时态：events 空、claims 不存在、ARTIFACTS 空、counters 逐号段 max+1。"""
    target, got = inherited
    assert (target / "data/events.jsonl").stat().st_size == 0
    assert not (target / "runs/manuscript-claims.json").exists()
    assert (target / "ARTIFACTS.jsonl").is_file()
    assert (target / "ARTIFACTS.jsonl").stat().st_size == 0
    counters = json.loads((target / "data/counters.json").read_text(encoding="utf-8"))["counters"]
    store = Store(target)
    # 台账号：逐号段 max+1
    from agentflow import schema as S
    for kind, field in S.ID_COUNTERS.items():
        table = next((t for t in INH.INHERIT_TABLES
                      if S.TABLES[t]["id_field"] == field), None)
        if table is None:
            continue
        rows = _rows(store, table)
        for label, (low, high) in S.counter_bands(kind).items():
            used = [int(row[field]) for row in rows
                    if str(row.get(field) or "").isdigit()
                    and low <= int(str(row[field])) <= high]
            if used:
                assert counters[S.id_counter_key(kind, label)] == max(used) + 1
    # 手稿号：每族 = 新最大号 + 1（分配器发完号自己推的那一格）；空族没有键
    for family in MF.FAMILY_ORDER:
        folder = MF.dir_of(family)
        files = [path for path in (target / folder).rglob("*.md")
                 if MF.classify_manuscript(path.relative_to(target).as_posix())
                 .get("family") == family] if (target / folder).exists() else []
        ids = [int(MF.classify_manuscript(path.relative_to(target).as_posix())["id"])
               for path in files if MF.classify_manuscript(
                   path.relative_to(target).as_posix())["id"].isdigit()]
        key = MIDS.FAMILY_COUNTERS[family]
        assert counters.get(key, 0) == (max(ids) + 1 if ids else 0), (family, counters)
        assert (key in counters) == bool(ids), (family, "空族不该凭空有一条计数器")
    assert counters["stmt"] == 385 and counters["lit"] == 2 and counters["experiment"] == 3


def test_target_has_no_sessions_but_has_assets(inherited):
    """j 新工作区无会话记录但有资产：`sessions/` 空 + 资产清点给实数。"""
    target, got = inherited
    sessions = target / "sessions"
    assert (not sessions.exists()) or not any(sessions.rglob("*"))
    stats = Store(target).stats()
    assert stats["events"]["appended"] == 0
    assert stats["statements"]["count"] == 385
    assert stats["literature"]["count"] == 2
    assert stats["experiments"]["count"] == 3
    assets = INH.manuscript_assets(target)
    assert assets["checked"], assets["why"]
    assert assets["totals"] == {"on_disk": 26, "cited": 26, "signed": 10, "uncited": 0}
    assert [row["on_disk"] for row in assets["by_family"]] == [10, 8, 0, 3, 0, 3, 2]


def test_e2e_verify_reports_only_the_inherited_dangling_concepts(inherited):
    """l 端到端：目标工作区跑 `verify_all`；错误只有源盘既有的 8 条 dangling_concept。"""
    target, got = inherited
    report = verify_all(Store(target))
    errors = [issue for issue in report.issues if issue.level == "error"]
    assert {issue.code for issue in errors} == {"dangling_concept"}
    assert len(errors) == 8
    assert report.checked["statements"] == 385
    assert report.checked["literature"] == 2
    assert report.checked["experiments"] == 3
    # 反真空：计数器的"落后 = error"一条都没有（否则上面会多出 counter_behind）
    assert all(issue.code != "counter_behind" for issue in report.issues)
