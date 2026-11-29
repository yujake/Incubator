# -*- coding: utf-8 -*-
"""判据：E 侧落稿从 `work/` 迁到 `manuscripts/E/`（2026-11-29 业主裁定）。

## 业主原话（逐字）

> 「歪的只有 E 侧落稿这一路，歪进了 work 文件夹，请将落点迁移到 manuscripts」

以及后续口径：「E 侧不做兼容，做对齐」——旧落点不读成 legacy、不双源读取；
旧盘上的文件先跑一次性迁移（`temp/moveenum/migrate_enum_landing.py`），迁移前它们
不是 e-num 稿（`manuscriptfamily.classify_manuscript` 读成 `unrecognized`）。

## 判据

| # | 判据 |
|---|---|
| a | 真跑一次普通数值实验 ⇒ 稿落在 `manuscripts/E/e-num-*.md`；`work/E` 下一份都不落 |
| b | 留在旧落点的 e-num 名不被认成 e-num（`tier=unrecognized`，`why` 写明原因）；反真空：把旧目录加回族表识别规则 ⇒ 这条判据红 |
| c | e-num 与 e-proof 同住 `manuscripts/E/` 不相撞：分类、号源、目录判定逐条对 |
| d | `experiments` 行带 `manuscript` + `manuscript_sha256`，且 sha 与盘上文件对得上（真跑） |
| e | 反真空：落回 `work/E` ⇒ a 用的那条落点判据必红 |
| f | 族表是唯一来源：`src/` 下 `work/E` / `reports/e-num` 字面量 = 0 |
| g | 幂等迁移脚本：dry-run 默认不写；搬完再跑一次 = 0 差异；冲突不覆盖 |
| h | 文档/读图与现盘一致（READING-MAP 四格 + 当前态文档不教旧落点） |

## 边界

全部用例在 `tmp_path` 里自建工作区；不读写 `projects/`（真机 `ode-cdc-p346` 还在跑）。
"""
from __future__ import annotations

import hashlib
import importlib.util
import pathlib
import sys
from dataclasses import replace
from types import MappingProxyType

import pytest

PROJ = pathlib.Path(__file__).resolve().parents[1]
SRC = PROJ / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from conftest import e_form_gate_ok  # noqa: E402
from agentflow import exhaustionreport as ER  # noqa: E402
from agentflow import manuscriptfamily as MF  # noqa: E402
from agentflow import manuscriptids as MID  # noqa: E402
from agentflow.agent_e import AgentE  # noqa: E402
from agentflow.store import Store  # noqa: E402

CLAIM = "设 n<=10，则扫描全部 100 个点都满足 P(n)。"
CLAIM_KEY = "moveenum-scan=100"
SCRIPT_REL = "code/scan_moveenum.py"
PROBE = """
import json
print("REPRO_RESULT: " + json.dumps({
    "result": "supports", "evidence_kind": "cross_check",
    "observations": {"points": 100, "grid": 10},
    "counterexample": None, "negation_kind": "not_proved",
}))
"""


# ------------------------------------------------------------------ 夹具
def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _write(store: Store, rel: str, body: str) -> pathlib.Path:
    path = pathlib.Path(store.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def _sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_numeric(store: Store) -> dict:
    _write(store, SCRIPT_REL, PROBE)
    agent = e_form_gate_ok(AgentE(store, config={}, workspace_root=store.root))
    return agent.run_experiment(CLAIM, CLAIM_KEY, SCRIPT_REL, method="numeric")


def _row(store: Store, experiment_id: str) -> dict:
    return next(dict(r) for r in store.rows("experiments")
                if dict(r).get("experiment_id") == experiment_id)


def _landing_problems(rel: str) -> list[str]:
    """一份「普通数值手稿落点」的判据（a / e 共用这一处，避免两套尺）。"""
    out: list[str] = []
    if not rel.startswith(f"{MF.dir_of('e-num')}/"):
        out.append(f"不在 canonical 目录 `{MF.dir_of('e-num')}/` 下：{rel}")
    if not rel.rsplit("/", 1)[-1].startswith(MF.prefix_of("e-num")):
        out.append(f"名字前缀不是 {MF.prefix_of('e-num')!r}：{rel}")
    reading = MF.classify_manuscript(rel)
    if reading.get("tier") != MF.TIER_FAMILY or reading.get("family") != "e-num":
        out.append(f"族表不认它：tier={reading.get('tier')!r} family={reading.get('family')!r}")
    return out


def _old_landing_is_unrecognized(rel: str) -> bool:
    """旧落点上的 e-num 名是否不被认成 e-num（b 的正控与反真空共用）。"""
    reading = MF.classify_manuscript(rel)
    return (reading.get("tier") != MF.TIER_FAMILY
            and reading.get("name_family") == "e-num")


# ================================================================== a 新落点
def test_a_a_plain_numeric_experiment_lands_in_manuscripts_e(tmp_path: pathlib.Path) -> None:
    """a：真跑普通数值实验 ⇒ `manuscripts/E/e-num-*.md`；旧落点一份都没有。"""
    store = _store(tmp_path)
    out = _run_numeric(store)
    rel = str(out.get("numeric_manuscript") or "")
    assert rel, out
    assert _landing_problems(rel) == [], (rel, _landing_problems(rel))
    target = pathlib.Path(store.root) / rel
    assert target.is_file(), f"落点说 {rel!r}，盘上没有"
    old_dir = pathlib.Path(store.root) / "work" / "E"
    assert not list(old_dir.glob("e-num-*.md")), "新落的稿仍写进了旧落点"
    # 反真空的一半：这条判据不是"永远绿"。
    assert _landing_problems(f"work/E/e-num-{str(out.get('experiment_id'))}.md") != []


# ================================================================== b 旧落点不认
def test_b_an_e_num_left_in_the_old_landing_is_not_recognized(
        tmp_path: pathlib.Path) -> None:
    """b：留在旧落点的 e-num 名 ⇒ `tier=unrecognized`，`why` 说清为什么。"""
    rel = "work/E/e-num-000001.md"
    assert _old_landing_is_unrecognized(rel), MF.classify_manuscript(rel)
    reading = MF.classify_manuscript(rel)
    assert reading.get("family") == ""
    assert reading.get("name_family") == "e-num"
    assert reading.get("code") == MF.CODE_NOT_MANUSCRIPT
    why = str(reading.get("why") or "")
    assert "manuscripts/E/" in why, why
    assert "不认成 e-num 稿" in why, why
    assert "迁移" in why, why


def test_b2_anti_vacuum_adding_the_old_dir_back_turns_this_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """b 的反真空：把旧目录加回族表的识别规则 ⇒ 上面那条判据必须红。"""
    rel = "work/E/e-num-000001.md"
    assert _old_landing_is_unrecognized(rel)
    spec = MF.FAMILIES["e-num"]
    mutant = MappingProxyType({
        **MF.FAMILIES,
        "e-num": replace(spec, directories=(*spec.directories, "work/E")),
    })
    monkeypatch.setattr(MF, "FAMILIES", mutant)
    assert not _old_landing_is_unrecognized(rel), (
        "把旧目录加回识别规则后仍判「不认」⇒ b 这一条是真空的")


# ================================================================== c 同目录不相撞
def test_c_e_num_and_e_proof_share_one_directory_without_colliding() -> None:
    """c：同目录、不同前缀 ⇒ 分类 / 号源 / 目录判定互不覆盖。"""
    assert MF.DIR_OF["e-num"] == MF.DIR_OF["e-proof"] == "manuscripts/E"
    assert (MF.FAMILIES["e-num"].directories
            == MF.FAMILIES["e-proof"].directories)
    assert MF.prefix_of("e-num") != MF.prefix_of("e-proof")
    assert MID.FAMILY_COUNTERS["e-num"] != MID.FAMILY_COUNTERS["e-proof"]
    num_rel = MF.relpath("e-num", "000001")
    proof_rel = MF.relpath("e-proof", "000001")
    assert num_rel != proof_rel
    assert num_rel == "manuscripts/E/e-num-000001.md"
    assert proof_rel == "manuscripts/E/e-proof-000001.md"
    num = MF.classify_manuscript(num_rel)
    proof = MF.classify_manuscript(proof_rel)
    assert (num["tier"], num["family"]) == (MF.TIER_FAMILY, "e-num"), num
    assert (proof["tier"], proof["family"]) == (MF.TIER_FAMILY, "e-proof"), proof
    assert num["directory"] == proof["directory"] == "manuscripts/E"
    # 路径形态判定也各认各的（两族不混用）。
    assert ER.is_numeric_manuscript_relpath(num_rel) is True
    assert ER.is_numeric_manuscript_relpath(proof_rel) is False
    assert ER.is_manuscript_relpath(proof_rel, prefix=ER.MANUSCRIPT_PREFIX) is True
    assert ER.is_manuscript_relpath(num_rel, prefix=ER.MANUSCRIPT_PREFIX) is False


# ================================================================== d 实验行指针
def test_d_the_experiment_row_carries_a_verifiable_manuscript_pointer(
        tmp_path: pathlib.Path) -> None:
    """d：真跑一次 ⇒ 实验行带路径 + 正文 sha，且从行上反查到文件、sha 对得上。"""
    store = _store(tmp_path)
    out = _run_numeric(store)
    rel = str(out.get("numeric_manuscript") or "")
    row = _row(store, str(out.get("experiment_id") or ""))
    assert row.get("manuscript") == rel, row
    assert row.get("manuscript_sha256") == str(out.get("numeric_manuscript_sha256") or ""), row
    disk = _sha(pathlib.Path(store.root) / rel)
    assert row.get("manuscript_sha256") == disk, (row.get("manuscript_sha256"), disk)
    reading = ER.experiment_manuscript_reading(store.root, row)
    assert reading["checked"] is True, reading
    assert reading["found"] is True, reading
    assert reading["sha_matches"] is True, reading
    assert reading["disk_sha256"] == disk, reading
    # 三态：行上没指针 ⇒ found=False；旧落点指针 ⇒ off_landing（不做兼容读）。
    assert ER.experiment_manuscript_reading(store.root, {})["found"] is False
    off = ER.experiment_manuscript_reading(
        store.root, {"manuscript": "work/E/e-num-000001.md", "manuscript_sha256": "0" * 64})
    assert off["found"] is False and off["state"] == "off_landing", off


# ================================================================== e 反真空
def test_e_the_landing_judge_turns_red_where_it_should() -> None:
    """e：把落点写成旧目录 ⇒ a 用的同一条判据必须红（不是只断言一次绿）。"""
    assert _landing_problems("manuscripts/E/e-num-000001.md") == []
    for rel in ("work/E/e-num-000001.md",
                "reports/e-num-000001.md",
                "manuscripts/E/e-proof-000001.md"):
        assert _landing_problems(rel), f"落点判据对 {rel!r} 一声不吭 ⇒ 它是真空的"


# ================================================================== f 唯一来源
def test_f_no_old_landing_literal_survives_in_src() -> None:
    """f：族表是唯一来源 —— `src/` 下 `work/E` / `reports/e-num` 字面量 = 0。"""
    hits: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        if "__pycache__" in str(path):
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "work/E" in line or "reports/e-num" in line:
                hits.append(f"{path.relative_to(PROJ)}:{i}: {line.strip()}")
    assert hits == [], "族表之外还写着旧落点：\n" + "\n".join(hits)
    # 唯一来源本身也要对：族表的 e-num 目录就是 canonical。
    assert MF.FAMILIES["e-num"].directories == (MF.DIR_OF["e-num"],)
    assert MF.DIR_OF["e-num"] == "manuscripts/E"


# ================================================================== g 迁移脚本
def _migration_module():
    path = PROJ / "temp" / "moveenum" / "migrate_enum_landing.py"
    spec = importlib.util.spec_from_file_location("migrate_enum_landing", path)
    assert spec and spec.loader, f"读不到迁移脚本：{path}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def test_g_the_migration_is_dry_by_default_and_idempotent(tmp_path: pathlib.Path) -> None:
    """g：dry-run 默认不写；搬一次；再搬一次 = 0 差异；sha 与内容不变。"""
    mod = _migration_module()
    root = tmp_path / "ws"
    old = root / "work" / "E"
    old.mkdir(parents=True)
    (old / "e-num-000000.md").write_text("# 旧稿 0\n\n## 命题\n\nx\n", encoding="utf-8")
    (old / "e-num-000001.md").write_text("# 旧稿 1\n\n## 命题\n\ny\n", encoding="utf-8")
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in old.glob("*.md")}
    dry = mod.apply(root)                      # 缺省 dry_run=True
    assert dry["dry_run"] is True and dry["changed"] == 0
    assert old.is_dir() and len(list(old.glob("*.md"))) == 2, "dry-run 写了盘"
    assert not (root / "manuscripts" / "E").exists()

    first = mod.apply(root, dry_run=False)
    assert first["changed"] == 2, first
    assert not list(old.glob("*.md")), "搬完旧目录还有文件"
    dest = root / "manuscripts" / "E"
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
             for p in dest.glob("*.md")}
    assert after == before, (before, after)

    snapshot = dict(after)
    second = mod.apply(root, dry_run=False)
    assert second["changed"] == 0, second
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in dest.glob("*.md")} == snapshot, "第二趟改了内容"


def test_g2_a_conflict_is_not_overwritten(tmp_path: pathlib.Path) -> None:
    """g2：目的文件已在、sha 不同 ⇒ conflict，一个字节都不动。"""
    mod = _migration_module()
    root = tmp_path / "ws"
    old = root / "work" / "E"
    old.mkdir(parents=True)
    (old / "e-num-000002.md").write_text("旧内容\n", encoding="utf-8")
    dest = root / "manuscripts" / "E"
    dest.mkdir(parents=True)
    (dest / "e-num-000002.md").write_text("另一份内容\n", encoding="utf-8")
    before_dest = (dest / "e-num-000002.md").read_bytes()
    dry = mod.apply(root)
    assert [one["action"] for one in dry["files"]] == ["conflict"], dry
    got = mod.apply(root, dry_run=False)
    assert got["changed"] == 0 and got["problems"] == [], got
    assert (old / "e-num-000002.md").is_file(), "冲突时把源文件动了"
    assert (dest / "e-num-000002.md").read_bytes() == before_dest, "冲突时覆盖了目的文件"
