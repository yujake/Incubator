# -*- coding: utf-8 -*-
"""判据：数值证明类（E 的 e-proof，V 签过的穷举数值证明）在 B 的优化范畴内。

## 业主的要求（逐字）

> 「请确认数值证明类的稿也在 B 优化的范畴内」

## 这一条命题在台账里的形状（不是一种 kind）

- `kind` 是命题的种类（这条夹具里由 e-proof 族的 `kind_default` 给 `theorem`），
  不是「数值证明」；
- 「数值证明类」是证明通道：证明栏是穷举论证（`numericproof.parse_proof_column`
  的 `numeric`），稿是 E 的 `manuscripts/E/e-proof-<号>.md`（族表
  `manuscriptfamily.FAMILIES['e-proof']`），背后有一条 `method=exhaustive_search`、
  `evidence_kind=proof` 的 experiments 行与 V 的签；
- 普通数值档是另一族（`e-num`，`manuscripts/E/e-num-<号>.md`，无 `## 证明`、
  不过 V、`evidence_kind=cross_check`）—— 它进候选面但没有可复制的原稿。

## 这一份钉什么（每条都能单独红）

| # | 判据 | 反真空 |
|---|---|---|
| a | 数值证明类出现在候选面，五格（stmt_id / kind / draft / optimized_state / prompt_class）齐，`prompt_class=exhaustive` | 加一条 kind 过滤（把 theorem 从候选面拿掉）⇒ a 红（见 e） |
| b | 原稿按族表解析到 `manuscripts/E/e-proof-<号>.md`，不是同号的 `manuscripts/F/f-proof-<号>.md` | 把取源打桩回「按 kind 猜族」⇒ 指到 F 族同号稿（b 红） |
| c | 开稿真开：B 号稿落盘、`prompt_class=exhaustive`，正文就是 E 那一段穷举论证 | 把优化轮打桩成关掉 ⇒ 一份都不开（c 红） |
| d | 改副本 + 重签 + `ingest_manuscript(path_group=1)` ⇒ `optimized_state` 翻真（真跑） | 拿没有重签的副本收录 ⇒ 受控拒、翻不真（d 红） |
| e | a 的尺子对「从候选面排除数值证明类」敏感 | 见 a |
| f | 幂等：同一轮再跑一次不重复开稿（来源记录在 `tasks.artifacts` 上认得出上一次） | 摘掉来源记录 ⇒ 第二轮又开一份（f 红） |

全部 tmp 工作区、零模型调用（E/V 的判定缝是夹具替身）；不读写 `projects/`。
"""
from __future__ import annotations

import contextlib
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402
from _credential_fixture import issue_credential  # noqa: E402

from agentflow import closing as CL  # noqa: E402
from agentflow import conductor as CND  # noqa: E402
from agentflow import evidencebits as EB  # noqa: E402
from agentflow import exhaustionreport as ER  # noqa: E402
from agentflow import manuscriptids as MID  # noqa: E402
from agentflow import manuscriptpaths as MPATH  # noqa: E402
from agentflow import numericproof as NP  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow import statementledger as SL  # noqa: E402
from agentflow import vsigns as VS  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.agent_b.open_polish_copy import opened_polish_sources  # noqa: E402
from agentflow.agent_e import AgentE  # noqa: E402
from agentflow.agent_v import AgentV  # noqa: E402
from agentflow.store import Store  # noqa: E402

from test_agent_v_exhaustion_review import _v_secretary  # noqa: E402

TASK_ID = "t-000001"
SCRIPT_REL = "code/enum_numeric_proof_probe.py"
CLAIM = "R(3,4)=9（K_9 的二染色穷举）"
TRAP_BODY = "穷举论证：这是另一条命题的证明正文（被否的旧稿），不是这一条的。"

PROBE = """
import json
TOTAL = 68719476736
print("REPRO_RESULT: " + json.dumps({
    "result": "supports", "evidence_kind": "cross_check",
    "observations": {
        "exhaustive": True,
        "design": "把 R(3,4)=9 的上界归约成 K_9 的二染色穷举：按 4-子集布尔赋值编码逐点检查",
        "enumeration": ("枚举 K_9 全部 2^36 = 68719476736 个二染色；先按顶点置换取 canonical form "
                        "去掉对称性重数，再按 3-子集/4-子集的对称性剪枝；每个染色都落在枚举里，"
                        "无一遗漏；边界：n=9 是上界侧的全部，n<=8 由 witness 覆盖"),
        "search_space": {"graph": "K_9", "colourings": 68719476736},
    },
    "counterexample": None, "negation_kind": "not_proved",
    "bound": {"n": 9}, "strategy": "canonical form + symmetry breaking",
}))
"""


@contextlib.contextmanager
def _v_under_e():
    with CND.calling_as("t-v-000001", "V", parent_task_id="t-e-000001",
                        parent_role="E"):
        yield


def _write(root: pathlib.Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _b(st: Store) -> AgentB:
    return conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None, config={}))


def _row(st: Store, sid: str) -> dict:
    return dict(next(r for r in st.rows("statements") if str(r.get("stmt_id")) == sid))


def _b_files(st: Store) -> list[str]:
    folder = pathlib.Path(st.root) / "manuscripts" / "B"
    return sorted(p.name for p in folder.glob("*.md")) if folder.is_dir() else []


def _cand(st: Store, sid: str) -> dict:
    reading = CL.statements_optimization_candidates(st)
    assert reading.get("checked") is True, reading
    one = next((r for r in reading.get("rows") or []
                if str(r.get("stmt_id")) == sid), None)
    assert one is not None, reading
    return dict(one)


def _ws(tmp_path: pathlib.Path, *, with_trap: bool = False) -> dict:
    """真跑一条数值证明类命题：E 穷举实验 -> E 派 V 落签 -> B 收录。"""
    st = Store(tmp_path / "ws")
    st.init()
    conftest.add_literature(st, S.format_id(0))
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=TASK_ID, role="B", action="run", called_by="user",
            status="running", input_key="B.run", detail="夹具：B 的优化轮任务行",
            started_at=conftest.TS).to_dict())
    e = conftest.e_form_gate_ok(AgentE(st, config={}, workspace_root=st.root))
    v = AgentV(st, workspace_root=st.root, secretary=_v_secretary(st))
    b = _b(st)
    _write(pathlib.Path(st.root), SCRIPT_REL, PROBE)
    out = e.run_experiment(
        CLAIM, "ramsey34=9", SCRIPT_REL, method="exhaustive_search",
        certificate={"kind": "enumeration_bound", "detail": "上界侧全枚举"},
        search_bound={"n": 9})
    erel = str(out.get("proof_manuscript") or "")
    assert erel.startswith("manuscripts/E/e-proof-"), (erel, out.get("manuscript_problems"))
    with _v_under_e():
        assert v.verify_proof(proof_manuscript=erel).get("verdict") == "成立"
    ing = b.ingest_manuscript(manuscript=erel, mode="register",
                              cells=("statement_full", "proof_text", "dependencies"))
    assert ing.get("ok") is True, ing
    sid = str((ing.get("register") or {}).get("stmt_id") or "")
    assert sid, ing
    trap = ""
    if with_trap:
        trap = MID.canonical_rel(VS.manuscript_id_of(erel), family="f-proof")
        _write(pathlib.Path(st.root), trap,
               "# F 的证明手稿：同号的另一条命题\n\n## 命题\n\n别条命题。\n\n"
               f"## 证明\n\n{TRAP_BODY}\n\n## 依赖\n\n（空表。）\n")
        issue_credential(st.root, proof_text=TRAP_BODY, manuscript=trap,
                         artifact_path=trap)
    return {"store": st, "b": b, "sid": sid, "erel": erel, "trap": trap}


#: a 的尺子：候选面五格 + 原稿是 E 的 e-proof 稿（绿 = 空列表）。e 复用同一把尺子。
def _a_problems(reading: dict, sid: str, *, erel: str) -> list[str]:
    problems: list[str] = []
    one = next((r for r in reading.get("rows") or []
                if str(r.get("stmt_id")) == sid), None)
    if one is None:
        return [f"候选面里没有 {sid}（rows={[r.get('stmt_id') for r in reading.get('rows') or []]}）"]
    draft = dict(one.get("draft") or {})
    if not one.get("stmt_id"):
        problems.append("stmt_id 空")
    if str(one.get("kind")) != "theorem":
        problems.append(f"kind 不是 theorem：{one.get('kind')!r}")
    if one.get("optimized_state") != "false":
        problems.append(f"optimized_state 不是 false：{one.get('optimized_state')!r}")
    if str(one.get("prompt_class")) != "exhaustive":
        problems.append(f"prompt_class 不是 exhaustive：{one.get('prompt_class')!r}")
    if draft.get("available") is not True:
        problems.append(f"draft 读成没有原稿：{draft!r}")
    if str(draft.get("path")) != erel:
        problems.append(f"draft.path 不是 E 的那份稿：{draft.get('path')!r}（期望 {erel}）")
    if str(draft.get("source_key")) != str(VS.manuscript_id_of(erel)):
        problems.append(f"draft.source_key 不是稿号：{draft.get('source_key')!r}")
    return problems


# ================================================================ a 候选面
def test_a_the_numeric_proof_is_on_the_candidate_face(tmp_path) -> None:
    """a：数值证明类在候选面，五格齐、prompt_class 是 exhaustive。"""
    env = _ws(tmp_path)
    problems = _a_problems(CL.statements_optimization_candidates(env["store"]),
                           env["sid"], erel=env["erel"])
    assert problems == [], "；".join(problems)
    row = _cand(env["store"], env["sid"])
    assert list(row.get("unoptimized_proofs") or []) == [1], row
    assert "open_polish_copy" in str(row.get("next_step") or ""), row


# ================================================================ b 按族表解析
def test_b_the_draft_is_the_rows_own_e_proof_not_the_same_numbered_f(
        tmp_path) -> None:
    """b：原稿是 E 的 e-proof 稿，不是同号的 F 稿（稿号只在族内唯一）。"""
    env = _ws(tmp_path, with_trap=True)
    assert (pathlib.Path(env["store"].root) / env["trap"]).is_file(), env["trap"]
    row = _cand(env["store"], env["sid"])
    assert str((row.get("draft") or {}).get("path")) == env["erel"], row.get("draft")
    assert str((row.get("draft") or {}).get("path")) != env["trap"], row.get("draft")


def test_b_guessing_the_family_by_kind_turns_it_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b 反真空：把取源打桩回「按 kind 猜族」⇒ 指到 F 族同号稿（b 当场红）。"""
    env = _ws(tmp_path, with_trap=True)

    def _old_kind_guess(root, row):
        mid = str((row or {}).get("manuscript_id") or "").strip()
        family = "b-proof" if str((row or {}).get("kind") or "") == "concept" else "f-proof"
        rel = MID.canonical_rel(mid, family=family) if mid else ""
        found = bool(rel and (pathlib.Path(str(root)) / rel).is_file())
        return {"found": found, "rel": rel if found else "", "evidence": "",
                "why": "" if found else "反真空桩：按 kind 猜族"}

    monkeypatch.setattr(MPATH, "source_manuscript_rel", _old_kind_guess)
    row = _cand(env["store"], env["sid"])
    assert str((row.get("draft") or {}).get("path")) == env["trap"], row.get("draft")


# ================================================================ c 开稿
def test_c_the_copy_opens_as_the_exhaustive_tier(tmp_path) -> None:
    """c：开稿真开（B 号稿落盘、exhaustive 档、正文是 E 的穷举论证）。"""
    env = _ws(tmp_path)
    st = env["store"]
    with CND.calling_as(TASK_ID, "B"):
        got = env["b"].open_optimization_drafts(limit=0)
    assert got.get("checked") is True and got.get("count") == 1, got
    rec = dict(got["opened"][0])
    assert rec["stmt_id"] == env["sid"], rec
    assert rec["path"] == "manuscripts/B/b-proof-000000.md", rec
    assert (pathlib.Path(st.root) / rec["path"]).is_file(), rec
    assert rec["prompt_class"] == "exhaustive", rec
    assert rec["source_sign"] == "signed", rec
    assert rec["source_kind"] == "signed_manuscript", rec
    prompt = dict(rec.get("prompt") or {})
    assert prompt.get("status") == "ready", prompt
    assert "搜索空间" in str(prompt.get("prompt") or ""), prompt
    copy_text = (pathlib.Path(st.root) / rec["path"]).read_text(encoding="utf-8")
    original = (pathlib.Path(st.root) / env["erel"]).read_text(encoding="utf-8")
    assert VS.manuscript_proof_body(copy_text) == VS.manuscript_proof_body(original)
    assert VS.SIGN_MARK not in copy_text, copy_text.split("\n")[:6]


def test_c_stubbing_the_round_off_opens_nothing(tmp_path,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """c 反真空：把优化轮打桩成关掉 ⇒ 一份都不开、盘上不新增。"""
    env = _ws(tmp_path)
    from agentflow.agent_b import open_polish_copy as OPC

    monkeypatch.setattr(OPC._OpenPolishCopy, "_optimization_round_enabled",
                        staticmethod(lambda: False))
    with CND.calling_as(TASK_ID, "B"):
        got = env["b"].open_optimization_drafts(limit=0)
    assert got.get("enabled") is False and got.get("count") == 0, got
    assert _b_files(env["store"]) == [], _b_files(env["store"])


# ================================================================ d 翻真
def _open_and_optimize(env: dict) -> str:
    st = env["store"]
    with CND.calling_as(TASK_ID, "B"):
        opened = env["b"].open_optimization_drafts(limit=0)
    assert opened.get("count") == 1, opened
    copy_rel = str(opened["opened"][0]["path"])
    copy_path = pathlib.Path(st.root) / copy_rel
    old_text = copy_path.read_text(encoding="utf-8")
    old_body = VS.manuscript_proof_body(old_text)
    new_body = old_body + "（优化：搜索空间与程序里的两重循环逐项对齐。）"
    copy_path.write_text(old_text.replace(old_body, new_body, 1), encoding="utf-8")
    conftest.sign_for_the_gate(st.root, statement_id=env["sid"], proof_text=new_body,
                               store=st, manuscript=copy_rel)
    ing = env["b"].ingest_manuscript(manuscript=copy_rel, target_stmt_id=env["sid"],
                                     mode="apply", cells=("proof_text",), path_group=1)
    assert ing.get("ok") is True, ing
    env["new_body"] = new_body
    return copy_rel


def test_d_the_optimized_numeric_proof_is_resigned_and_flips_optimized(tmp_path) -> None:
    """d：改副本 + 重签 + 优化线收录 ⇒ optimized_state 翻真（真跑）。"""
    env = _ws(tmp_path)
    _open_and_optimize(env)
    row = _row(env["store"], env["sid"])
    assert str(row.get("proof_text") or "") == env["new_body"], "正文不是优化后那一版"
    assert row.get("proof_history"), "旧正文没有进 proof_history ⇒ 不是精准替换"
    assert EB.optimized_state(row, 1) == "true", row.get("bits")
    after = CL.statements_optimization_candidates(env["store"])
    assert int(after.get("count") or 0) == 0, after.get("rows")
    assert int(after.get("washed_count") or 0) == 1, after


def test_d_without_the_resign_the_optimization_line_refuses() -> None:
    """d 反真空：同一份副本没重签就收录 ⇒ 受控拒，正文与 optimized 都不动。"""
    # 这一条只用读数构造：没有 V 签的 #p1 替换必须被 `optimized_signature` 拒。
    bits = {"evidence": {"reviewed_by_proof": {}, "reviewed_sha_by_proof": {}}}
    got = EB.optimized_signature(bits, 1, proof_text="没有签的新正文。")
    assert got.get("optimized") is False, got
    assert got.get("optimized_blocked") == EB.OPTIMIZED_BLOCKED_NO_SIGN, got


# ================================================================ e 排除即红
def _filtered_by_kind(reading: dict, kinds: tuple[str, ...] = ("theorem",)) -> dict:
    """给候选面加一条 kind 过滤（把数值证明类那一行拿掉）后的读数。"""
    out = dict(reading)
    out["rows"] = [r for r in reading.get("rows") or []
                   if str(r.get("kind")) not in kinds]
    out["count"] = len(out["rows"])
    return out


def test_e_filtering_the_kind_out_turns_the_candidate_criterion_red(tmp_path) -> None:
    """e 反真空：把 theorem 从候选面过滤掉（= 排除数值证明类）⇒ a 的尺子当场红。"""
    env = _ws(tmp_path)
    reading = CL.statements_optimization_candidates(env["store"])
    assert _a_problems(reading, env["sid"], erel=env["erel"]) == []
    filtered = _filtered_by_kind(reading)
    problems = _a_problems(filtered, env["sid"], erel=env["erel"])
    assert problems, "过滤掉数值证明类之后 a 仍然绿 ⇒ 这条反真空失效"


# ================================================================ f 幂等
def test_f_a_second_round_does_not_open_a_second_copy(tmp_path) -> None:
    """f：同一数值命题重复触发 ⇒ 不重复开稿（来源记录认得出上一次）。"""
    env = _ws(tmp_path)
    st = env["store"]
    with CND.calling_as(TASK_ID, "B"):
        first = env["b"].open_optimization_drafts(limit=0)
        files_first = _b_files(st)
        second = env["b"].open_optimization_drafts(limit=0)
    assert first.get("count") == 1, first
    assert second.get("count") == 0, second
    assert [x.get("stmt_id") for x in second.get("skipped_open") or []] == [env["sid"]], second
    assert _b_files(st) == files_first, (_b_files(st), files_first)
    opened = opened_polish_sources(st)
    assert opened.get("by_source") == {str(VS.manuscript_id_of(env["erel"])): ["000000"]}, opened


def test_f_the_same_statement_after_optimization_is_not_a_candidate(tmp_path) -> None:
    """f 的另一端：洗过之后它不在候选面（不是「永远候选」的假读数）。"""
    env = _ws(tmp_path)
    _open_and_optimize(env)
    after = CL.statements_optimization_candidates(env["store"])
    assert [r.get("stmt_id") for r in after.get("rows") or []] == [], after.get("rows")


# ================================================================ 形状（R1）
def test_the_numeric_proof_shape_is_family_not_kind(tmp_path) -> None:
    """形状：kind 是命题种类；族是 e-proof；证明栏 numeric；bits.numeric 不是它的凭据。"""
    env = _ws(tmp_path)
    row = _row(env["store"], env["sid"])
    assert str(row.get("kind")) == "theorem", row
    assert str(row.get("origin")) == "own_result", row
    assert str(row.get("manuscript_family")) == "e-proof", row
    assert str(row.get("evidence_kind")) == "proof", row
    ident = SL.statement_manuscript_identity(row)
    assert ident.get("family") == "e-proof" and ident.get("key") == "e-proof:000000", ident
    assert NP.parse_proof_column(str(row.get("proof_text") or "")).get("numeric") is True
    assert ER.is_exhaustion_column(row) is True
    exp = dict(next(r for r in env["store"].rows("experiments")))
    assert str(exp.get("method")) == "exhaustive_search", exp
    assert str(exp.get("evidence_kind")) == "proof", exp
    # 普通数值那一档的凭据口袋（bits.evidence.numeric）在数值证明类上是空的：
    # 它的凭据是 experiments 那一行 + V 的签，不是第 1 位。
    assert dict((row.get("bits") or {}).get("evidence") or {}).get("numeric") in (None, {}), row

@pytest.fixture(autouse=True)
def _auto_obligation_fixture_has_no_real_v_sign(monkeypatch):
    """2026-12-22 新口径：自动二阶段只保留给「无真 V 签」的稿（占位签/未签/概念）；
    本文件原有自动路径判据的夹具都按无真签读，真 V 签自产稿的免自动判据见
    tests/test_optimization_targeted_policy.py。"""
    import agentflow.closing as _CL
    monkeypatch.setattr(_CL, "_optimization_auto_required", lambda *a, **k: True)
