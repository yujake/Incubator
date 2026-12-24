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
from agentflow import schema as S
from agentflow import vsigns as VS
from agentflow.store import INHERIT_BASELINE_OP, Store
from agentflow.verify import verify_all

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC = REPO / "projects" / "ode-cdc-p346"

pytestmark = pytest.mark.skipif(
    not SRC.is_dir(),
    reason="本地夹具 projects/ode-cdc-p346 不在盘上（projects/ 为本地、不入库；继承判据依赖该真机项目），本文件跳过（不计 pass）。",
)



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
    mapping = (plan.get("by_table") or {}).get("statements") or {}
    source = INH.cited_closure(SRC)["tables"]["statements"]
    store = Store(target)
    by_id = {row["stmt_id"]: row for row in _rows(store, "statements")}
    kept = 0
    for src in source:
        sid = src["stmt_id"]
        new_sid = str(mapping.get(sid) or "")
        if not new_sid:
            # 2026-12-02 筛选：没有真 V 签的命题（猜想 / 假签占位 / 无签）不继承
            continue
        kept += 1
        row = by_id[new_sid]
        mss = src.get("manuscripts") or {}
        expected = {key: rel_map.get(rel, rel) for key, rel in mss.items()}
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
    assert kept == len(mapping) and kept == len(got["closure"]["tables"]["statements"]), (
        kept, len(mapping))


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
    #
    # 2026-12-02 的两条口径一起改了这一段的读数：① 只继承有真 V 签的命题（385→374），
    # 被拒命题的稿与签不跟来；② `issued.json` 不再按文件复制，改为从搬过来的侧文件
    # 重建（`inherit_land._rebuild_sign_index`）。所以这里不钉一个绝对份数，钉的是
    # "侧文件 ↔ 索引"逐份闭合、且每一份签的载体路径在目标里都打得开。
    sign_files = sorted(p for p in (target / "out/vsigns").glob("*.json")
                        if p.name != "issued.json")
    assert len(sign_files) == 8, [p.name for p in sign_files]
    for path in sign_files:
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
    # 被拒命题（000039 是 conjecture）的复核台账不跟来：它不是"指针被清空"，
    # 而是整条命题没进目标；留下来的每一本复核台账，指针都必须打得开。
    assert not (target / "verifications/000039.jsonl").exists()
    for path in (target / "verifications").glob("*.jsonl"):
        if "pending" in path.parts:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            target_rel = str(row.get("object_path") or row.get("manuscript") or "")
            assert not target_rel or (target / target_rel).is_file(), (path.name, target_rel)
    # 签索引：从侧文件重建 ⇒ 逐份闭合（不多一行幽灵、不少一行）
    issued = json.loads((target / "out/vsigns/issued.json").read_text(encoding="utf-8"))
    paths = {entry["artifact_path"] for entry in issued["signs"]}
    wanted = {str(json.loads(p.read_text(encoding="utf-8")).get("artifact_path") or "")
              for p in sign_files}
    assert paths == wanted and len(paths) == 8, (sorted(paths), sorted(wanted))
    assert all((target / rel).is_file() for rel in paths)
    for entry in issued["signs"]:
        sha = str(entry.get("artifact_sha") or "")
        assert sha and (target / "out/vsigns" / f"{sha}.json").is_file(), entry


def test_renamed_manuscript_headers_carry_the_new_number(inherited):
    """e 稿头：被改名稿的 `手稿号=` 与新号一致；`命题号`（若在）保持原命题不动。"""
    target, got = inherited
    plan = got["plan"]
    renamed = [pair for pairs in plan["renamed"].values() for pair in pairs]
    # 2026-12-02：只继承有真 V 签的命题 ⇒ 改名份数从 9 降到 7（另外两份属于被拒命题）
    # 2026-12-06：C 的分析报告不再被继承 ⇒ 少一份稿参与重编号
    assert len(renamed) == 6
    for pair in renamed:
        text = (target / pair["target"]).read_text(encoding="utf-8")
        marking = [line for line in text.splitlines()
                   if line.strip().startswith("- V 签：")]
        if not marking:
            # B 侧稿 / C 的分析报告稿不参与 V 签：它们只按文件名换号
            assert MF.classify_manuscript(pair["source"]).get("family") in (
                "b-proof", "c-analysis", "d-research"), pair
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
    # 命题侧那两格数值证据的原主是两条 conjecture（0039 / 0044 一类）——它们按
    # 2026-12-02 的口径不继承 ⇒ 目标里没有"引着 E 数值稿的命题行"。稿本身仍从
    # `experiments.observations.numeric_manuscript` 那一路进来（上面几格已核过）。
    numeric_rows = [row for row in _rows(store, "statements")
                    if ((row.get("bits") or {}).get("evidence") or {}).get("numeric")]
    assert numeric_rows == []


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


def test_runtime_state_keeps_replayable_events_and_counters_have_no_holes(inherited):
    """i 运行时态（决策 11）：事件日志保留可重放批 + 一条锚点；claims 不存在、ARTIFACTS 空、counters 逐号段 max+1。"""
    target, got = inherited
    events = Store(target).read_events()
    # 旧口径是"继承后 events.jsonl 0 字节"——那正是 rebuild 一跑就清空继承行的根因。
    # 现在保留事务写下的 upsert/counters 批，并在同一批末尾带一条 inherit_baseline 锚点。
    assert (target / "data/events.jsonl").stat().st_size > 0
    anchors = [e for e in events if e.get("op") == INHERIT_BASELINE_OP]
    assert len(anchors) == 1, [e.get("op") for e in events[-5:]]
    anchor = anchors[0]
    assert anchor.get("schema_version") == S.SCHEMA_VERSION, anchor.get("schema_version")
    assert anchor.get("source") == str(SRC.resolve()), anchor.get("source")
    assert set(anchor.get("tables") or {}) == set(INH.INHERIT_TABLES)
    assert anchor["tables"]["statements"] == sorted(
        row["stmt_id"] for row in _rows(Store(target), "statements"))
    assert len(anchor["tables"]["statements"]) == len(got["plan"]["by_table"]["statements"])
    counters = json.loads((target / "data/counters.json").read_text(encoding="utf-8"))["counters"]
    # 锚点 counters 就是落盘那一刻的完整 counters（手稿族 / formal 也在这里，事件里没有）
    assert anchor.get("counters") == counters
    assert anchor["counters"].get("manuscript", 0) > 0, anchor["counters"]
    assert not (target / "runs/manuscript-claims.json").exists()
    assert (target / "ARTIFACTS.jsonl").is_file()
    assert (target / "ARTIFACTS.jsonl").stat().st_size == 0
    store = Store(target)
    # 台账号：逐号段 max+1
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
    # 2026-12-19 概念同一把尺：未签概念不进（除非在依赖面里）；stmt 计数按本趟实进条数核。
    assert counters["stmt"] == len(got["plan"]["by_table"]["statements"]), counters
    assert counters["lit"] == 2 and counters["experiment"] == 3


def test_target_has_no_sessions_but_has_assets(inherited):
    """j 新工作区无会话记录但有资产：`sessions/` 空 + 资产清点给实数。"""
    target, got = inherited
    sessions = target / "sessions"
    assert (not sessions.exists()) or not any(sessions.rglob("*"))
    stats = Store(target).stats()
    # 继承写入的事件现在是目标当前纪元的一部分（可重放），不再被截断成 0。
    assert stats["events"]["appended"] == len(Store(target).read_events()) > 0
    assert any(e.get("op") == INHERIT_BASELINE_OP for e in Store(target).read_events())
    assert stats["statements"]["count"] == len(got["plan"]["by_table"]["statements"])
    assert stats["literature"]["count"] == 2
    assert stats["experiments"]["count"] == 3
    assets = INH.manuscript_assets(target)
    assert assets["checked"], assets["why"]
    # 2026-12-02：被拒命题的稿不跟来 ⇒ 14 份（原 26 份），其中 8 份有真签
    # 只被 documents / analysis_reports 引用的稿不再算"被引"（仍在盘上，记 uncited）
    assert assets["totals"] == {"on_disk": 11, "cited": 11, "signed": 8, "uncited": 0}
    # 2026-12-06：documents / analysis_reports 不继承 ⇒ d-research 那一族不再有稿进来
    assert [row["on_disk"] for row in assets["by_family"]] == [8, 0, 0, 3, 0, 0, 0]


def test_e2e_verify_reports_no_dangling_after_the_statement_filter(inherited):
    """l 端到端：目标工作区跑 `verify_all` —— 「0 条 error」。

    2026-12-02 两条一起生效：① 命题只搬有真 V 签的（385→374）；② 因此
    `relations.concept_ids` / `dependencies` 的两端都要跟着重编号 —— 改前
    `concept_ids` 不在 `BARE_ID_CELLS` 里，号一漂就留下 17 条 `dangling_concept`。
    现在引用被拒命题的 relations 整条不继承（349/354），留下的边逐条解析得到。
    这条判据同时把"依赖面 0 悬挂"从 dependencies 扩到 relations。
    """
    target, got = inherited
    report = verify_all(Store(target))
    errors = [issue for issue in report.issues if issue.level == "error"]
    assert errors == [], [(one.table, one.row_id, one.code, one.message) for one in errors]
    assert report.checked["statements"] == len(got["plan"]["by_table"]["statements"])
    assert report.checked["literature"] == 2
    assert report.checked["experiments"] == 3
    # 反真空：计数器的"落后 = error"一条都没有（否则上面会多出 counter_behind）
    assert all(issue.code != "counter_behind" for issue in report.issues)
