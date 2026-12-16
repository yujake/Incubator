# -*- coding: utf-8 -*-
"""判据 PROG6：数值实验程序与 Lean 程序的命名走六位编号（业主 2026-11-30 裁定）。

## 业主裁定（逐字）

> 「我最怕的是那些命名不规范的数值实验程序和 lean 程序出现命名重复的问题，我想统一口径
> 将它们的命名也走 6 位编号。请实现这一点，做好对齐，改造测试数据即 ode 真机中相关命名，
> 并进行实验」

## 标准形状（唯一实现：`agentflow.programpaths`）

| 东西 | 形状 | 号从哪来 |
|---|---|---|
| E 的数值实验程序 | `code/exp/exp-<6位>.py` | `experiments.experiment_id`（首次落这份程序的那一行） |
| E 的实验日志 | `out/exp-logs/exp-<6位>.log` | 同一行的实验号 |
| L 的 Lean 程序 | `code/formal/formal-<6位>.lean` | `data/counters.json` 的 `formal` 号段 |
| L 的逐步对照 | `out/formal-logs/formal-<6位>.steps.jsonl` | 同上（2026-12-16 起落 `out/`：与 E 的日志同族） |

## 八条判据（每条都带反真空）

| 条 | 判什么 | 反真空 |
|---|---|---|
| a | 新落的数值实验程序是 `code/exp/exp-<6位>.py`，且号 = 那一行 `experiment_id`（真跑一次 E） | 把 `experiment_program_rel` 换回"源路径" ⇒ a 红 |
| b | 新落的 Lean 程序是 `code/formal/formal-<6位>.lean` + `out/formal-logs/formal-<6位>.steps.jsonl`，号由 `formal` 计数器发（真跑一次 L 的 `formalize`） | 把 `formal_program_rel` 换回描述式 ⇒ b 红 |
| c | 路径拼装唯一：全仓现算"拼装点"只有 `programpaths` 一处 | 造一个在别处拼装的文件 ⇒ 扫描器必报 |
| d | 命名冲突不可能：同号两族不同名；同族同号已占 ⇒ 受控拒绝 / 跳过；formal 号被占 ⇒ 跳号 | 把占用检查打桩成恒 False ⇒ d 的 b 条红 |
| e | 迁移幂等：跑两次第二次 0 变化；旧名不再被任何台账格引用（现算） | 把 `rel_map` 打桩成空 ⇒ 第一次就 0 变化、旧名还在 ⇒ e 红 |
| f | `code_hash` 与内容一致（改名不改内容 ⇒ 不变） | 改一个字节 ⇒ 与行上那份对不上 |
| g | 读口跟新形状：`verify` / `closing` / `inherit`（引用闭包）三处读数逐条贴 | 把日志名常量改回旧形态 ⇒ 产物页那一格读不到 |
| h | 反真空总闸：a/b/c 各有一条"把实现改回描述式 ⇒ 红" | 见 a/b/c |

一次模型调用都没有；真 Lean 不可用时 b 只判"文件落成"，检查器那一档如实记 `unknown`
（不伪装 verified）。
"""
from __future__ import annotations

import ast
import hashlib
import json
import pathlib
import re
import sys

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import programmigrate as PM  # noqa: E402
from agentflow import programpaths as PP  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.agent_e import AgentE  # noqa: E402
from agentflow.store import Store  # noqa: E402

from conftest import e_form_gate_ok  # noqa: E402

#: 一个会说结论的数值脚本（与 `test_agent_e.py` 的 HONEST_PROBE 同形）。
PROBE = """
import json
print("REPRO_RESULT: " + json.dumps({
    "result": "supports",
    "evidence_kind": "cross_check",
    "observations": {"grid": 16},
    "counterexample": None,
    "negation_kind": "not_proved",
}))
"""

#: Lean 源码（一条真命题；`-- step 1` 让逐步对照表非空）。
LEAN_SOURCE = """import Init.Data.Nat.Basic

namespace LProbe

theorem add_zero_probe (n : Nat) : n + 0 = n := by
  rfl

-- step 1

end LProbe
"""

#: 被形式化的那条命题（台账原文）。
CLAIM = "forall n : Nat, n + 0 = n"


def _store(root: pathlib.Path) -> Store:
    st = Store(root)
    st.init()
    return st


def _write(root: pathlib.Path, rel: str, body: str) -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8", newline="\n")
    return rel


def _e(store: Store) -> AgentE:
    return e_form_gate_ok(AgentE(store, config={}, workspace_root=store.root))


def _rows(store: Store) -> list[dict]:
    return [dict(r) for r in store.rows("experiments")]


# ============================================================ a 数值实验程序 = 行号


def test_a_a_numeric_program_is_landed_as_exp_and_its_number_is_the_row_id(
        tmp_path: pathlib.Path) -> None:
    """a：新落的数值实验程序是 `code/exp/exp-<6位>.py`，号 = 那一行的 `experiment_id`。"""
    st = _store(tmp_path / "ws")
    _write(st.root, "probes/honest.py", PROBE)
    out = _e(st).run_experiment("网格上的一条断言", "grid-16", "probes/honest.py",
                                method="numeric")
    rows = _rows(st)
    assert len(rows) == 1, rows
    row = rows[0]
    eid = str(row["experiment_id"])
    assert out["experiment_id"] == eid
    # ① 台账那一格是规范名，且号 == 行号
    assert row["code_path"] == f"code/exp/exp-{eid}.py", row["code_path"]
    assert row["code_path"] == PP.experiment_program_rel(eid)
    # ② 盘上真有这份程序、字节与源逐字相同（改名不改内容）
    assert (st.root / row["code_path"]).is_file()
    assert (st.root / row["code_path"]).read_bytes() == (st.root / "probes/honest.py").read_bytes()
    # ③ 日志也走六位号形状
    assert list(row["artifact_paths"]) == [f"out/exp-logs/exp-{eid}.log"], row["artifact_paths"]
    assert (st.root / row["artifact_paths"][0]).is_file()
    # ④ `code_hash` 是内容的 sha（与路径无关）
    # 2026-12-09（`13090cd6` R-3）：sha 统一成 64 位整串（改前是前 16 位截断读数）——
    # 旧值为 `…c3ac`（16 位），现值为整串；判据的判据没变：「等于内容 sha」。
    sha = hashlib.sha256((st.root / "probes/honest.py").read_bytes()).hexdigest()
    assert row["code_hash"] == sha, (row["code_hash"], sha)
    # ⑤ 读数里说清了"按号落盘"这件事（不是只有盘上知道）
    assert f"code/exp/exp-{eid}.py" in str(row.get("notes") or ""), row.get("notes")


def test_a_anti_vacuum_stubbing_the_assembly_to_the_source_path_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a 的反真空：把 `experiment_program_rel` 换回"源路径" ⇒ a 必红。"""
    st = _store(tmp_path / "ws")
    _write(st.root, "probes/honest.py", PROBE)
    monkeypatch.setattr(PP, "experiment_program_rel", lambda eid: "")
    with pytest.raises(Exception):
        _e(st).run_experiment("网格上的一条断言", "grid-16", "probes/honest.py",
                              method="numeric")
    assert _rows(st) == [], _rows(st)


# ============================================================ b Lean 程序 = formal 号


def test_b_a_lean_program_is_landed_as_formal_with_the_allocator_number(
        tmp_path: pathlib.Path) -> None:
    """b：`formalize` 落 `code/formal/formal-<6位>.lean` + 同名 `.steps.jsonl`，号由分配器发。"""
    st = _store(tmp_path / "ws")
    with st.tx("statements", actor="agent-B") as tx:
        tx.upsert("statements", {
            "stmt_id": "000001", "label": "加零", "statement": CLAIM,
            "statement_full": CLAIM, "proof_text": "第 1 步：化简。",
            "evidence_kind": "heuristic", "status": "active",
            "origin": "own_result", "quote_reason": "自产命题（判据夹具）",
        }, note="probe:statement")
    from agentflow.agent_l import AgentL

    got = AgentL(st, workspace_root=st.root).formalize(CLAIM, source=LEAN_SOURCE,
                                                       statement_id="000001")
    assert got["written"] is True, got
    rel = str(got["path"])
    assert re.fullmatch(r"code/formal/formal-\d{6}\.lean", rel), rel
    assert (st.root / rel).is_file()
    steps_rel = str(got["steps_path"])
    assert steps_rel == "out/formal-logs/" + rel.rsplit("/", 1)[-1][: -len(".lean")] + ".steps.jsonl", steps_rel
    assert (st.root / steps_rel).is_file()
    # 号来自 `data/counters.json` 的 `formal` 那一格（与既有 counters 同形）
    counters = json.loads((st.root / "data" / "counters.json").read_text(encoding="utf-8"))
    assert counters["counters"][PP.FORMAL_COUNTER_KEY] == 1, counters["counters"]
    assert PP.peek_formal_counter(st.root) == 1


def test_b_anti_vacuum_stubbing_the_lean_assembly_to_a_declaration_name_turns_b_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b 的反真空：把 `formal_program_rel` 换回 `<声明名>.lean` ⇒ b 必红。"""
    st = _store(tmp_path / "ws")
    with st.tx("statements", actor="agent-B") as tx:
        tx.upsert("statements", {
            "stmt_id": "000001", "label": "加零", "statement": CLAIM,
            "statement_full": CLAIM, "proof_text": "第 1 步：化简。",
            "evidence_kind": "heuristic", "status": "active",
            "origin": "own_result", "quote_reason": "自产命题（判据夹具）",
        }, note="probe:statement")
    from agentflow.agent_l import AgentL

    monkeypatch.setattr(PP, "formal_program_rel",
                        lambda fid, proof_no=1: f"code/formal/add_zero_probe{'' if int(proof_no) <= 1 else '__p' + str(proof_no)}.lean")
    got = AgentL(st, workspace_root=st.root).formalize(CLAIM, source=LEAN_SOURCE,
                                                       statement_id="000001")
    rel = str(got["path"])
    with pytest.raises(AssertionError):
        assert re.fullmatch(r"code/formal/formal-\d{6}\.lean", rel), rel


def test_b_the_same_source_twice_reuses_one_program_and_does_not_burn_a_number(
        tmp_path: pathlib.Path) -> None:
    """b 的幂等：同一份源码再 `formalize` 一次 ⇒ 同一个号、盘上不出现第二份文件。"""
    st = _store(tmp_path / "ws")
    with st.tx("statements", actor="agent-B") as tx:
        tx.upsert("statements", {
            "stmt_id": "000001", "label": "加零", "statement": CLAIM,
            "statement_full": CLAIM, "proof_text": "第 1 步：化简。",
            "evidence_kind": "heuristic", "status": "active",
            "origin": "own_result", "quote_reason": "自产命题（判据夹具）",
        }, note="probe:statement")
    from agentflow.agent_l import AgentL

    agent = AgentL(st, workspace_root=st.root)
    first = agent.formalize(CLAIM, source=LEAN_SOURCE, statement_id="000001")
    second = agent.formalize(CLAIM, source=LEAN_SOURCE, statement_id="000001")
    assert first["path"] == second["path"], (first["path"], second["path"])
    assert PP.peek_formal_counter(st.root) == 1
    lean_files = sorted(p.name for p in (st.root / "code" / "formal").glob("*.lean"))
    assert lean_files == [pathlib.Path(first["path"]).name], lean_files


# ============================================================ c 拼装唯一


NEEDLES = ("exp-", "formal-", "code/exp", "code/formal", "out/exp-logs",
           "EXP_DIR", "FORMAL_DIR", "LOG_DIR")
#: 给人看的消息里提到形状不算"拼装"：中文（读数面）里提到路径的天生不是路径值。
_CJK = re.compile(r"[\u4e00-\u9fff]")


def _assembly_sites(text: str) -> list[tuple[int, str]]:
    """一段源码里的"拼装点"：f-string / 字符串加法 / `.format`，且段里含程序名或落点目录。"""
    if not any(n in text for n in NEEDLES):
        return []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    lines = text.splitlines()
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        hit = (isinstance(node, ast.JoinedStr)
               or (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add))
               or (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                   and node.func.attr == "format"))
        if not hit:
            continue
        end = getattr(node, "end_lineno", node.lineno) or node.lineno
        seg = " ".join(lines[node.lineno - 1:end])
        if any(n in seg for n in NEEDLES):
            out.append((node.lineno, seg))
    return out


def _violations(files: list[pathlib.Path], *, allowed: set[str] | None = None) -> list[str]:
    """拼装点里那些"不是给人看的消息"的（不含中文）⇒ 违规。"""
    allowed = {"programpaths.py"} if allowed is None else allowed
    bad: list[str] = []
    for path in files:
        if path.name in allowed:
            continue
        for lineno, seg in _assembly_sites(path.read_text(encoding="utf-8")):
            if not _CJK.search(seg):
                bad.append(f"{path.name}:{lineno}: {seg[:100]}")
    return bad


def test_c_the_program_path_assembly_has_exactly_one_implementation() -> None:
    """c：全仓现算 —— 拼装点只有 `programpaths.py` 一处实现。"""
    files = sorted((SRC / "agentflow").rglob("*.py"))
    assert len(files) > 200, f"扫描面太小（{len(files)} 个文件）⇒ 这条判据在真空里绿"
    bad = _violations(files)
    assert bad == [], "程序路径在别处又拼了一次：\n" + "\n".join(bad)
    # 写口 / 读口各至少有一处调用它（否则"唯一实现"只是没人用的孤岛）
    text = "".join(p.read_text(encoding="utf-8") for p in files
                   if p.name not in {"programpaths.py"})
    for name in ("experiment_program_rel", "experiment_log_rel", "formal_program_rel",
                 "formal_steps_rel", "program_reading", "log_id_of_name"):
        assert f"PP.{name}(" in text or f"_PP.{name}(" in text or f"{name}(" in text, (
            f"没有任何落位调用 `{name}` ⇒ 那条形状没有被真用上")


def test_c_anti_vacuum_a_second_assembly_elsewhere_is_caught(tmp_path: pathlib.Path) -> None:
    """c 的反真空：在别处再拼一次 ⇒ 扫描器必报。"""
    bad_file = tmp_path / "elsewhere.py"
    bad_file.write_text(
        'def rel(eid):\n    return f"code/exp/exp-{eid}.py"\n', encoding="utf-8")
    got = _violations([bad_file], allowed=set())
    assert got, "扫描器没抓到第二处拼装 ⇒ c 是真空的"


# ============================================================ d 冲突不可能


def test_d_two_families_can_never_share_one_name(tmp_path: pathlib.Path) -> None:
    """d：同号两族不同名（前缀不同）；同族同号目标已占 ⇒ 受控拒（不覆盖）。"""
    assert PP.experiment_program_rel("000003") == "code/exp/exp-000003.py"
    assert PP.formal_program_rel("000003") == "code/formal/formal-000003.lean"
    assert PP.experiment_log_rel("000003") == "out/exp-logs/exp-000003.log"
    assert len({PP.experiment_program_rel("000003"), PP.formal_program_rel("000003"),
                PP.experiment_log_rel("000003")}) == 3
    root = tmp_path / "ws"
    (root / "code" / "exp").mkdir(parents=True)
    (root / "code" / "exp" / "exp-000000.py").write_text("print('不是这一份')\n",
                                                         encoding="utf-8")
    _write(root, "probes/x.py", PROBE)
    with pytest.raises(PP.ProgramNameError):
        PP.adopt_experiment_program(root, source_rel="probes/x.py", experiment_id="000000")


def test_d_the_formal_allocator_skips_an_occupied_number(tmp_path: pathlib.Path) -> None:
    """d 的另一半：formal 号被盘上的文件占着 ⇒ 发号器跳过它，绝不撞。"""
    root = tmp_path / "ws"
    (root / "code" / "formal").mkdir(parents=True)
    (root / "code" / "formal" / "formal-000000.lean").write_text("-- 已占\n",
                                                                 encoding="utf-8")
    assert PP.next_formal_id(root) == "000001"
    (root / "code" / "formal" / "formal-000001__p2.lean").write_text("-- 已占\n",
                                                                     encoding="utf-8")
    assert PP.next_formal_id(root) == "000002"


def test_d_anti_vacuum_without_the_occupancy_check_the_number_collides(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d 的反真空：占用检查打桩成恒 False ⇒ 发号器会发出已被占用的号（d 红）。"""
    root = tmp_path / "ws"
    (root / "code" / "formal").mkdir(parents=True)
    (root / "code" / "formal" / "formal-000000.lean").write_text("-- 已占\n",
                                                                 encoding="utf-8")
    monkeypatch.setattr(PP, "_occupied_formal", lambda root_, fid: False)
    assert PP.next_formal_id(root) == "000000"


# ============================================================ e 迁移幂等


def _legacy_workspace(root: pathlib.Path) -> Store:
    """造一个"旧名"工作区：描述式程序名 + 旧日志名 + 指着它们的台账行。"""
    st = _store(root)
    _write(root, "code/exp/e-ode-nonunique.py", PROBE)
    _write(root, "out/exp-logs/000000.log", "old log\n")
    sha = hashlib.sha256((root / "code/exp/e-ode-nonunique.py").read_bytes()).hexdigest()
    row = S.Experiment(
        experiment_id=S.format_id(0), claim="旧命题", claim_key="old", method="numeric",
        result="supports", evidence_kind="cross_check", negation_kind="not_proved",
        code_path="code/exp/e-ode-nonunique.py", code_hash=sha[:16],
        artifact_paths=["out/exp-logs/000000.log"], exit_code=0,
        search_bound={"n": 16},
        created_at="2026-11-29T00:00:00+08:00", created_by="agent-E")
    with st.tx("experiments", "statements", actor="fixture") as tx:
        tx.upsert("experiments", row.to_dict(), note="fixture")
        tx.upsert("statements", {
            "stmt_id": "000001", "label": "旧命题", "statement": "旧命题",
            "statement_full": "旧命题", "proof_text": "第 1 步。", "evidence_kind": "heuristic",
            "status": "active", "origin": "own_result", "quote_reason": "夹具",
            "bits": {"evidence": {"numeric": {"entries": [
                {"script": "code/exp/e-ode-nonunique.py", "experiment_id": "000000"}]}}},
        }, note="fixture")
    # counters 跟着行推到 max+1（`verify` 的 counter_behind 是另一条判据的射程；
    # 这一份夹具只关心命名，不该把它带红）
    _write(root, "data/counters.json", json.dumps(
        {"schema_version": S.SCHEMA_VERSION,
         "counters": {"experiment": 1, "stmt": 2}}, ensure_ascii=False, indent=2) + "\n")
    return st


def test_e_the_migration_is_idempotent_and_leaves_no_old_name_in_any_cell(
        tmp_path: pathlib.Path) -> None:
    """e：迁移跑两次第二次 0 变化；旧名不再被任何台账格引用。"""
    st = _legacy_workspace(tmp_path / "ws")
    first = PM.migrate(st.root, apply=True)
    assert first["checked"] and not first["problems"], first
    assert first["programs"] and first["programs"][0]["new"] == "code/exp/exp-000000.py"
    assert (st.root / "code/exp/exp-000000.py").is_file()
    assert not (st.root / "code/exp/e-ode-nonunique.py").exists()
    assert (st.root / "out/exp-logs/exp-000000.log").is_file()
    second = PM.migrate(st.root, apply=True)
    assert second["changed"] == 0, second["changed"]
    assert second["rel_map"] == {}, second["rel_map"]
    # 旧名不再被任何台账格引用（现算：把七张表整份 JSON 拼起来搜）
    store2 = Store(st.root)
    blob = ""
    for table in ("statements", "experiments", "literature", "relations", "dependencies",
                  "documents", "analysis_reports"):
        blob += json.dumps([dict(r) for r in store2.rows(table)], ensure_ascii=False,
                           default=str)
    assert "e-ode-nonunique" not in blob, "旧程序名仍被台账格引用"
    assert "out/exp-logs/000000.log" not in blob, "旧日志名仍被台账格引用"
    assert "exp-000000" in blob


def test_e_anti_vacuum_an_empty_mapping_leaves_the_old_name_in_place(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e 的反真空：把映射打桩成空 ⇒ 一次都不改、旧名还在 ⇒ e 自己的断言必红。"""
    st = _legacy_workspace(tmp_path / "ws2")
    real = PM.plan

    def _plan_without_programs(root):
        got = real(root)
        got["rel_map"] = {}
        got["rows"] = {}
        got["programs"] = []
        got["logs"] = []
        got["changed"] = 0
        return got

    monkeypatch.setattr(PM, "plan", _plan_without_programs)
    got = PM.migrate(st.root, apply=True)
    assert got["changed"] == 0
    assert (st.root / "code/exp/e-ode-nonunique.py").is_file(), "反真空夹具不成立"
    rows = [dict(r) for r in Store(st.root).rows("experiments")]
    assert rows[0]["code_path"] == "code/exp/e-ode-nonunique.py"


# ============================================================ f code_hash 与内容一致


def test_f_renaming_does_not_change_the_hash_but_one_byte_does(
        tmp_path: pathlib.Path) -> None:
    """f：改名不改内容 ⇒ `code_hash` 不变；改一个字节 ⇒ 与行上那份对不上。"""
    st = _legacy_workspace(tmp_path / "ws")
    before = [dict(r) for r in st.rows("experiments")][0]
    PM.migrate(st.root, apply=True)
    after = [dict(r) for r in Store(st.root).rows("experiments")][0]
    stored = hashlib.sha256((st.root / after["code_path"]).read_bytes()).hexdigest()
    assert before["code_hash"] == after["code_hash"] == stored[:16], (
        before["code_hash"], after["code_hash"], stored[:16])
    # 反真空：改一个字节 ⇒ 与行上那一份对不上（读侧会报 mismatch）
    path = st.root / after["code_path"]
    path.write_bytes(path.read_bytes() + "\n# 改一个字节\n".encode("utf-8"))
    changed = hashlib.sha256(path.read_bytes()).hexdigest()
    assert changed[:16] != after["code_hash"]


# ============================================================ g 读口跟新形状


def test_g_verify_and_closing_and_inherit_read_the_new_shape(
        tmp_path: pathlib.Path) -> None:
    """g：`verify` / `closing` / `inherit`（引用闭包）三处读数都跟新形状。"""
    st = _legacy_workspace(tmp_path / "ws")
    PM.migrate(st.root, apply=True)
    # ---- ① verify：迁移之后没有 error
    from agentflow import verify as V

    rep = V.verify_all(Store(st.root))
    errors = [i for i in rep.issues if str(getattr(i, "level", "")) == "error"]
    assert errors == [], [str(e) for e in errors]
    # ---- ② closing：数值实验那一格读得到这一行（口径不变，路径换了名字照读）
    from agentflow import closing as CL

    got, detail = CL._leg_reading(Store(st.root), "numeric_experiment_rows", st.root)
    assert got == 1, detail
    # ---- ③ inherit（引用闭包）：程序与日志都被认成"被引用且在盘上"
    from agentflow import inherit_closure as IC

    closure = IC.cited_closure(st.root)
    assert closure["checked"] is True, closure["problems"]
    files = closure["files"]
    assert "code/exp/exp-000000.py" in files, sorted(files)
    assert "out/exp-logs/exp-000000.log" in files, sorted(files)
    assert closure["readings"]["missing"] == [], closure["readings"]["missing"]
    # ---- ④ webui 产物页：日志那一格按新名读得到字节数
    from agentflow.webui import readers as R

    face = R.experiment_spots(st.root)
    log_rows = [r for r in face["rows"] if r["kind"] == "log"]
    assert log_rows, face
    assert any(r["path"] == "out/exp-logs/exp-000000.log" and r["exists"] for r in log_rows), log_rows


def test_g_anti_vacuum_an_old_shape_only_recognizer_stops_seeing_the_log(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g 的反真空：读口只认旧形态（不认识 `exp-` 前缀）⇒ 产物页那一格读不到日志。

    这证明读到的依据是共享的那个识别函数，不是产物页自己拼了一个 `*.log` 通配。
    """
    st = _legacy_workspace(tmp_path / "ws")
    PM.migrate(st.root, apply=True)
    from agentflow.webui import readers as R

    def _old_only(name: str) -> str:
        stem = str(name or "")[: -len(".log")] if str(name or "").endswith(".log") else ""
        return stem if stem.isdigit() else ""

    monkeypatch.setattr(PP, "log_id_of_name", _old_only)
    face = R.experiment_spots(st.root)
    log_rows = [r for r in face["rows"] if r["kind"] == "log"]
    assert log_rows == [], log_rows
