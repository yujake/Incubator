# -*- coding: utf-8 -*-
"""R9：lemma 在整条链上可达（登记、环境、MAPPING、依赖面）。

现场（`temp/forensic-deps/REPORT.md` Q6）：`statements` 里 `lemma` 0 条、`main.tex`
里 `lemma` 环境 0 个、MAPPING 7 行全 `kind=theorem`。三层各缺一块：

- 登记层：`evidencebits.kind_following_grade` 的落点只在 `theorem` / `lemma`
  之间选，选哪个由调用方传的 `requested` 决定；而 B 的「证据重放」那一支
  （`_kind_after_evidence_replay`）复算时没把留痕里落过的名字传回去 ⇒ 一条
  登记成 `lemma` 的命题会在下一次证据重算时被「静默改叫 `theorem`」（"证明完就升
  定理"）。这一组钉：登记成 lemma ⇒ 重放之后仍是 lemma；反真空：把那一格改回
  "不带 requested" ⇒ 红。
- 环境层：`ENV_TITLES` 有 `lemma`，但 G 的导言区只声明了 `theorem`（真机
  `main.tex:9`）⇒ 物理上写不出 `\\begin{lemma}`。`newtheorem_lines` /
  `environment_block` 是 kind→环境的生成侧；反真空：摘掉 `lemma` 那一格映射 ⇒
  生成不了、`environment_titles` 的 `unknown` 点名 lemma。
- MAPPING 层：`kind` 列能写 lemma、行数与正文环境数一致；`stmt_id` 由框架
  现读现填（R7 的另一半见 `test_r7_layer_labels_carry_stmt_ids.py`）。
- 依赖面：lemma 与 theorem 在同一张依赖面里能互引 —— lemma 的等级与 kind
  无关（`derive_grade` 按五元位算），所以它是可引的来源。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import evidencebits as EB
from agentflow import papermapping as PM
from agentflow import schema as S
from agentflow.agent_b import AgentB
from agentflow.store import Store

TS = "2026-12-01T00:00:00+08:00"


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _write_json(path: pathlib.Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    import json
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def _seed_statements(root: pathlib.Path, rows: list[dict]) -> None:
    name = str(S.TABLES["statements"]["file"])
    path = pathlib.Path(root) / "data" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        _write_json(path, {"rows": []})
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["rows"] = [dict(r) for r in rows]
    _write_json(path, doc)


def _statement(sid: str, kind: str, label: str, **over) -> dict:
    row = {"stmt_id": sid, "origin": "own_result", "kind": kind, "label": label,
           "statement_text": f"{label}（短版）", "statement_full": f"{label} 的完整陈述",
           "proof_text": f"{label} 的证明", "evidence_kind": "proof",
           "status": "active", "created_at": TS}
    row.update(over)
    return row


def _paper(root: pathlib.Path, tex: str) -> pathlib.Path:
    package = PM.package_dir(root)
    package.mkdir(parents=True, exist_ok=True)
    (package / "main.tex").write_text(tex, encoding="utf-8")
    return package


def _row(kind: str, label: str, no: int, sid: str, **over) -> PM.Row:
    data = {"kind": kind, "label": label, "env_no": no,
            "ledger_id": f"stmt:{sid}", "proof_no": 1, "file": "main.tex"}
    data.update(over)
    return PM.Row(**data)


# ============================================================ a 登记：lemma 不被重放成 theorem


@pytest.fixture()
def signed_evidence(monkeypatch: pytest.MonkeyPatch):
    """把"证据够"这一档钉住：V 签成立 + 五元位现算 `pre_theorem`。

    只打桩证据本身，不打桩被考核的那一条规则：`kind_following_grade` 的
    `target = "lemma" if requested == "lemma" else "theorem"` 仍是产品代码。
    """
    monkeypatch.setattr(
        EB, "_signature_basis",
        lambda *a, **k: {"checked": True, "signed": True, "pending": False,
                         "pending_only": False, "state": "signed",
                         "ledger": "verifications/000001.jsonl",
                         "verification_id": "v-000001",
                         "witness": "verifications/000001.jsonl#v-000001"},
        raising=True)
    monkeypatch.setattr(EB, "derive_grade",
                        lambda bits, kind="": "pre_theorem", raising=True)


def _lemma_row() -> dict:
    return {
        "stmt_id": "000001", "kind": "lemma", "origin": "own_result",
        "_kind_upgrade": {"from": "conjecture", "to": "lemma",
                          "basis": "手稿头声明 lemma + V 签", "grade": "pre_theorem"},
        "bits": {"proof": True, "reviewed": True, "evidence": {}},
    }


def _assert_the_lemma_survives_the_replay(st: Store) -> None:
    """判据本体：重放之后 `kind` 仍是 lemma（空清单 = 对上了）。"""
    b = AgentB(st, extractor=None, extract_text=None)
    row = _lemma_row()
    new = {"kind": dict(row).get("kind", ""), "bits": dict(row["bits"])}
    got, upgraded, downgraded = b._kind_after_evidence_replay(row, new)
    assert got["kind"] == "lemma", (
        f"证据重放把一条 lemma 改成了 {got['kind']!r} —— 登记之后不许自动升 theorem：{got}")
    assert upgraded == {}, f"这一笔不该有升档回执：{upgraded}"
    assert downgraded == {}, f"这一笔不该有降档回执：{downgraded}"


def test_a_a_registered_lemma_is_not_flipped_to_theorem_by_evidence_replay(
        tmp_path: pathlib.Path, signed_evidence) -> None:
    """a：登记成 lemma ⇒ 证据重放之后仍是 lemma（不是"证明完就升 theorem"）。

    现场：`_kind_after_evidence_replay` 从留痕里取 `from=conjecture` 重新问
    `kind_following_grade`，却没把 `to=lemma` 传回去 ⇒ 落点缺省成 theorem。
    """
    _assert_the_lemma_survives_the_replay(_store(tmp_path))


def test_a_negative_control_replay_without_the_requested_name_flips_the_lemma(
        tmp_path: pathlib.Path, signed_evidence, monkeypatch: pytest.MonkeyPatch) -> None:
    """a 的反真空：把那一格改回"不带 requested"（改前形态）⇒ 同一份断言必须红。

    只换"重放怎么问"这一处，不换证据、不换落点规则 —— 红必须由"没把 lemma 传回去"
    造成，而不是负控把别的东西弄坏了。
    """
    real = AgentB._kind_after_evidence_replay

    def _old_replay(self, row, new):
        new_bits = dict(new.get("bits") or {})
        trace = dict(row.get("_kind_upgrade") or {})
        derived = (bool(trace.get("to"))
                   and str(trace.get("to")) == str(row.get("kind") or "")
                   and str(trace.get("from") or "") in EB.KIND_UPGRADABLE_FROM
                   and not bool(trace.get("downgraded")))
        probe_kind = str(trace.get("from") or "") if derived else str(row.get("kind") or "")
        read = EB.kind_following_grade(
            dict(new, bits=new_bits, kind=probe_kind),
            root=getattr(self.store, "root", None), allow_pending=False)   # 没有 requested
        if str(read.get("state") or "") == "upgraded":
            target = str(read.get("kind") or "")
            if target in EB.KIND_UPGRADE_TARGETS and target != str(row.get("kind") or ""):
                new["kind"] = target
        return new, {}, {}

    monkeypatch.setattr(AgentB, "_kind_after_evidence_replay", _old_replay, raising=True)
    with pytest.raises(AssertionError) as exc:
        _assert_the_lemma_survives_the_replay(_store(tmp_path))
    assert "lemma" in str(exc.value), str(exc.value)
    # 收尾：换回真身 ⇒ 又绿（红只能是那一处造成的）
    monkeypatch.setattr(AgentB, "_kind_after_evidence_replay", real, raising=True)
    _assert_the_lemma_survives_the_replay(_store(tmp_path))


def test_a_the_upgrade_target_follows_the_declared_name(signed_evidence) -> None:
    """a 的规则面：同一个证据面，`requested="lemma"` 落 lemma，不给就落 theorem。"""
    row = {"kind": "conjecture", "bits": {"proof": True, "reviewed": True, "evidence": {}}}
    declared = EB.kind_following_grade(row, root="x", requested="lemma")
    assert declared["state"] == "upgraded" and declared["kind"] == "lemma", declared
    default = EB.kind_following_grade(row, root="x")
    assert default["state"] == "upgraded" and default["kind"] == "theorem", default


# ============================================================ b G 写出 lemma 环境


LEMMA_TEX = (
    "\\documentclass{article}\n"
    "\\begin{document}\n"
    "\\begin{lemma}\\label{lem:l1}\n"
    "设 $\\alpha>0$，则 $v=\\rho^{\\alpha}$ 满足单调性。\n"
    "\\end{lemma}\n"
    "\\begin{proof}\n"
    "由定义直接计算。\n"
    "\\end{proof}\n"
    "\\end{document}\n"
)


def _lemma_tex_from_the_mapping() -> str:
    """用 kind→环境的「生成侧」把一份含 lemma 的导言区拼出来（不是手抄配方）。"""
    lines = PM.newtheorem_lines(("theorem", "lemma"))
    assert "\\newtheorem{lemma}{Lemma}" in lines, lines
    block = PM.environment_block("lemma", label="lem:l1",
                                 body="设 $\\alpha>0$，则 $v=\\rho^{\\alpha}$ 满足单调性。")
    assert "\\begin{lemma}" in block and "\\end{lemma}" in block, block
    return ("\\documentclass{article}\n" + "\n".join(lines) + "\n"
            "\\begin{document}\n" + block + "\n"
            "\\begin{proof}\n由定义直接计算。\n\\end{proof}\n"
            "\\end{document}\n")


def test_b_g_can_write_a_lemma_environment_from_the_kind_mapping() -> None:
    """b：kind→环境映射能生成 `\\newtheorem{lemma}` 与 `\\begin{lemma}`，且读数对得上。"""
    tex = _lemma_tex_from_the_mapping()
    assert "\\newtheorem{lemma}{Lemma}" in tex, tex
    row = _row("lemma", "lem:l1", 1, "000010")
    reading = PM.environment_titles([row], tex=tex)
    got = reading["rows"][0]
    assert got["env_title"] == "Lemma", got
    assert got["declared"] == "lemma", got
    assert got["ok"] is True, got
    assert reading["undeclared"] == [], reading
    assert "\\newtheorem{lemma}{Lemma}" in reading["needed"], reading["needed"]


def test_b_negative_control_removing_the_kind_mapping_turns_it_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """b 的反真空：把 `kind→环境` 映射里的 lemma 摘掉 ⇒ 生成与读数同时红。"""
    trimmed = {k: v for k, v in PM.ENV_TITLES.items() if k != "lemma"}
    monkeypatch.setattr(PM, "ENV_TITLES", trimmed)
    assert "\\newtheorem{lemma}{Lemma}" not in PM.newtheorem_lines(), (
        "摘掉映射之后还生成得出 lemma 声明 ⇒ 这一条量的不是那张表")
    with pytest.raises(ValueError):
        PM.environment_block("lemma", label="lem:l1", body="…")
    row = _row("lemma", "lem:l1", 1, "000010")
    reading = PM.environment_titles([row], tex=LEMMA_TEX)
    got = reading["rows"][0]
    assert got["env_title"] == "" and got["ok"] is False, got
    assert "lemma" in reading["unknown"], reading
    # 放回现场那一份 ⇒ 又绿
    monkeypatch.undo()
    assert "\\newtheorem{lemma}{Lemma}" in PM.newtheorem_lines()


# ============================================================ c MAPPING 的 kind 列出现 lemma


PREAMBLE = ("\\documentclass{article}\n"
            "\\newtheorem{theorem}{Theorem}\n"
            "\\newtheorem{lemma}{Lemma}\n"
            "\\begin{document}\n")


def test_c_the_mapping_kind_column_carries_lemma_and_counts_match_the_body(
        tmp_path: pathlib.Path) -> None:
    """c：MAPPING 的 `kind` 列能出现 lemma；行数 = 正文定理类环境数；每行带 stmt_id。"""
    root = tmp_path / "ws"
    root.mkdir()
    _seed_statements(root, [_statement("000010", "lemma", "lem:l1"),
                            _statement("000011", "theorem", "thm:main")])
    tex = (PREAMBLE
           + "\\begin{lemma}\\label{lem:l1}\n单调性。\n\\end{lemma}\n"
           + "\\begin{proof}\n由定义。\n\\end{proof}\n"
           + "\\begin{theorem}\\label{thm:main}\n主结论。\n\\end{theorem}\n"
           + "\\begin{proof}\n由引理。\n\\end{proof}\n"
           + "\\end{document}\n")
    _paper(root, tex)
    rows = [_row("lemma", "lem:l1", 1, "000010"),
            _row("theorem", "thm:main", 1, "000011")]
    json_path, _md = PM.write_mapping(root, rows)
    import json
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert [r["kind"] for r in payload["rows"]] == ["lemma", "theorem"], payload["rows"]
    assert [r.get("stmt_id") for r in payload["rows"]] == ["000010", "000011"], payload["rows"]
    body = PM.body_envs(tex)
    assert len(body) == len(payload["rows"]) == 2, (body, payload["rows"])
    reading = PM.mapping_reading(root)
    assert reading["layer_stmt"]["state"] == "ok", reading["layer_stmt"]
    assert reading["environments"]["undeclared"] == [], reading["environments"]


def test_c_negative_control_dropping_the_lemma_row_breaks_the_count(
        tmp_path: pathlib.Path) -> None:
    """c 的反真空：只留 theorem 那一行 ⇒ 正文多一个环境，计数与双向读数同时红。"""
    root = tmp_path / "ws"
    root.mkdir()
    _seed_statements(root, [_statement("000010", "lemma", "lem:l1"),
                            _statement("000011", "theorem", "thm:main")])
    tex = (PREAMBLE
           + "\\begin{lemma}\\label{lem:l1}\n单调性。\n\\end{lemma}\n"
           + "\\begin{theorem}\\label{thm:main}\n主结论。\n\\end{theorem}\n"
           + "\\end{document}\n")
    _paper(root, tex)
    PM.write_mapping(root, [_row("theorem", "thm:main", 1, "000011")])
    reading = PM.mapping_reading(root)
    assert reading["layer_stmt"]["state"] == "mismatch", reading["layer_stmt"]
    assert [x["label"] for x in reading["layer_stmt"]["body_without_row"]] == ["lem:l1"], (
        reading["layer_stmt"]["body_without_row"])
    assert len(PM.body_envs(tex)) == 2 != reading["rows"]


# ============================================================ h lemma 与 theorem 同一依赖面互引


def test_h_a_lemma_and_a_theorem_can_reference_each_other_in_one_dependency_face(
        tmp_path: pathlib.Path) -> None:
    """h：同一张依赖面里 lemma 是合法来源、theorem 是合法使用者（真跑 C 的规划器）。"""
    from agentflow.agent_c import proof_path as PP

    root = tmp_path / "ws"
    root.mkdir()
    bits = {"proof": True, "reviewed": True, "evidence": {}}
    lemma = _statement("000010", "lemma", "lem:l1", bits=bits, proof_text="引理的证明")
    theorem = _statement("000011", "theorem", "thm:main", bits=bits, proof_text="主定理的证明")
    deps = [{"dep_id": "000001", "used_by": "stmt:000011", "kind": "theorem",
             "label": "stmt:000011", "path_group": 1, "status": "closed",
             "status_reason": "", "source_stmt_id": "000010",
             "source_experiment_id": None, "source_lit_id": None,
             "source_doc_id": None, "created_at": TS}]
    _write_json(root / "data" / "statements.json", {"rows": [lemma, theorem]})
    _write_json(root / "data" / "dependencies.json", {"rows": deps})
    # lemma 的等级与 kind 无关：它有证明 + V 签 ⇒ pre_theorem，可引。
    assert EB.derive_grade(bits, kind="lemma") in ("pre_theorem", "theorem"), (
        "lemma 被等级链短路了 ⇒ 它不可引，依赖面里不可能互引")
    plan = PP.plan_path(["000011"], statements=[lemma, theorem], dependencies=deps,
                        experiments=[], literature=[])
    order = [str(item.get("label")) for item in (plan.get("order") or [])]
    assert order[:2] == ["lem:l1", "thm:main"], (order, plan)
    assert [str(x.get("node")) for x in (plan.get("order") or [])][:2] == [
        "stmt:000010", "stmt:000011"], plan


# ============================================================ i 存量：旧表没有 stmt 号要能点名


def test_i_a_legacy_mapping_without_stmt_ids_names_l1_l3_l7() -> None:
    """i：旧表（没有 `stmt_id` 键）只读跑一遍 ⇒ 点名 l1 / l3 / l7「无 stmt 号」。

    不要求旧表变绿（存量只读）；要求判据读得出缺的是哪几层。真机
    `projects/paper-rewrite-2` 的读数与这里同形（见 `temp/fix-lemma/REPORT.md`）。
    """
    tex = (PREAMBLE + "".join(
        f"\\begin{{theorem}}\\label{{thm:{layer}}}\n陈述。\n\\end{{theorem}}\n"
        for layer in ("l1", "l3", "l7")) + "\\end{document}\n")
    # 旧表的行：有 ledger_id，但没有 stmt_id 那一格（parse_rows 读成空串）。
    legacy = [{"kind": "theorem", "label": f"thm:{layer}", "env_no": i,
               "ledger_id": f"stmt:{sid}", "proof_no": 1, "file": "main.tex"}
              for i, (layer, sid) in enumerate(
                  (("l1", "000010"), ("l3", "000011"), ("l7", "000009")), start=1)]
    rows, problems = PM.parse_rows({"rows": legacy})
    assert problems == [], problems
    assert [r.stmt_id for r in rows] == ["", "", ""], rows
    reading = PM.layer_stmt_reading(rows, tex=tex)
    assert reading["state"] == "mismatch", reading
    layers = [item["layer"] for item in reading["missing_stmt_id"]]
    assert layers == ["l1", "l3", "l7"], reading["missing_stmt_id"]
    assert reading["rows_without_body"] == [] and reading["body_without_row"] == [], reading
