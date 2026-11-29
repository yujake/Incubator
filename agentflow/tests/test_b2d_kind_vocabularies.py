# -*- coding: utf-8 -*-
"""B2d：两张 `kind` 词表（`ARTIFACTS.jsonl` 与 `statements`）。

## 这一组钉什么

`draft/195` #37/#38/#48 取证的结论是：两处 `kind` 都是"只要非空就收"的自由字符串。
这一组把两处的判决钉住，且「两处的判决刻意不同」：

| 面 | 词表外的写入 | 理由 |
|---|---|---|
| `ARTIFACTS.jsonl` | 「照写 + 行上 `kind_unknown=true` + 进读数」 | 台账是"这个路径归谁"的唯一证据；少一行是不可逆的信息损失（与 `producer` 的"未登记是可见、不是否决"同一条纪律） |
| `statements.kind` | 「写侧受控拒」（`created_at` 早于词表生效日的历史行豁免） | 它已经是几处判据的输入（同一性合并 / `pending_definition` / `derive_grade` / 稿头交叉核对）；一条自造种类的命题行没有读者能解释它 |

## 两轴（本组反复钉的语义）

- `kind` = 命题的「种类」：它长什么样（theorem / lemma / … / concept / definition）；
- `grade` = 「证据等级」：我们凭什么信它（`evidencebits.derive_grade` 从五元位现算）。

所以 `kind="theorem"` + `grade="conjecture"` 是合法且可解释的：文献里引来的定理
（`origin=external_lit`）就是这个种类，而我们对它的证据只有引文回验。真机 lp-ball-15
的 13 条 `kind=theorem` 就是这一形态（10 条 `grade=conjecture` + 3 条 `pre_theorem`）。

## 反真空（两条）

- a：把 `artifacts.kind_is_known` 打桩成恒真 ⇒ 自造值不再被标记，`kind_states["unknown"]`
  必须归零（证明 a 的红压在"词表校验"这一步，不是压在别处）；
- b：把 `schema.statement_kind_problem` 打桩成恒空 ⇒ 词表外的新写必须写得进去
  （证明 b 的红压在那一处判据上）。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import artifacts as A
from agentflow import evidencebits as EB
from agentflow import schema as S
from agentflow import secretary_decl as SD

#: 真机 `projects/*` 34 个工作区 / 5,249 行的真实并集（`draft/195` #37 的 16+ 种，
#: 本轮复算多出 `analysis-report-cold` 一档）。
PROJECTS_UNION = (
    "paper", "task-result", "e-num-manuscript", "f-proof-manuscript", "experiment-log",
    "note", "script", "b-proof-manuscript", "research-report", "document-note",
    "status-report", "status-report-readout", "review-report", "report",
    "analysis-report-gaps", "analysis-report-hottest", "analysis-report-cold",
)

OLD = "2026-01-01T00:00:00+08:00"          # 早于词表生效日 ⇒ 历史行
NEW = S.now_iso()                          # 词表生效日之后 ⇒ 新写


def _file(root: pathlib.Path, rel: str = "out/r.md", text: str = "内容") -> pathlib.Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def _write_raw_ledger(root: pathlib.Path, rows: list[dict]) -> None:
    (root / "ARTIFACTS.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


# ====================================================================== a ARTIFACTS
def test_a_a_self_invented_kind_is_written_with_a_mark_and_reaches_the_readings(
        tmp_path: pathlib.Path) -> None:
    """a（正控）：词表外的类别照写台账，但 `kind_unknown=true` 落行、进读数。

    改前：`record` 原样写 `kind`，`summarize` 只数 `by_kind` —— 一个新造的种类
    在盘上看起来与受控值完全一样，没有任何读数会说它"没登记"。
    """
    _file(tmp_path)
    entry = A.record(tmp_path, path="out/r.md", producer="G", kind="模型自造的类别")
    assert entry["kind"] == "模型自造的类别", "词表外不许被静默改写"
    assert entry["kind_unknown"] is True, "词表外的写入必须在行上留受控标记"
    rows, bad = A.read_ledger(tmp_path)
    assert not bad and len(rows) == 1
    assert rows[0]["kind_unknown"] is True, "标记必须落盘（不能只在返回值里）"
    assert A.kind_state(rows[0]) == "unknown"
    summ = A.summarize(tmp_path)
    assert summ["by_kind"]["模型自造的类别"] == 1, "照写：不许丢行"
    assert summ["kind_states"]["unknown"] == 1, summ["kind_states"]
    assert summ["unknown_kinds"] == {"模型自造的类别": 1}, summ["unknown_kinds"]
    assert summ["kind_flag_mismatch"] == 0


def test_a_historical_rows_have_no_flag_and_are_read_as_legacy(tmp_path: pathlib.Path) -> None:
    """a（历史宽容）：词表生效前落的行没有 `kind_unknown` 这一格 ⇒ `legacy`，照读。

    历史行不许被物理改写、也不许被判成畸形（坏行数必须是 0）。
    """
    _file(tmp_path)
    _write_raw_ledger(tmp_path, [{
        "at": OLD, "path": "out/r.md", "sha256": A.sha256_of(tmp_path / "out/r.md"),
        "bytes": 2, "producer": "G", "kind": "某个早已不产出的类别", "task_id": "",
        "exit_code": None, "note": "",
    }])
    rows, bad = A.read_ledger(tmp_path)
    assert not bad, f"历史行被读成坏行：{bad}"
    assert A.kind_state(rows[0]) == "legacy"
    summ = A.summarize(tmp_path)
    assert summ["kind_states"] == {"canonical": 0, "legacy": 1, "unknown": 0}, summ
    assert summ["unknown_kinds"] == {"某个早已不产出的类别": 1}, summ["unknown_kinds"]
    assert A.list_artifacts(tmp_path, kind="某个早已不产出的类别"), "读侧按 kind 筛照样读得到"


@pytest.mark.parametrize("kind", PROJECTS_UNION)
def test_a_every_kind_in_the_real_history_union_is_canonical(
        kind: str, tmp_path: pathlib.Path) -> None:
    """a（历史值不许被改坏）：真机并集的每个取值都在词表里，登记后是 `canonical`。"""
    _file(tmp_path)
    A.record(tmp_path, path="out/r.md", producer="G", kind=kind)
    summ = A.summarize(tmp_path)
    assert summ["kind_states"] == {"canonical": 1, "legacy": 0, "unknown": 0}, summ
    assert summ["kind_flag_mismatch"] == 0


def test_a_anti_vacuum_stubbing_the_vocab_check_makes_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a（反真空）：把 `kind_is_known` 打桩成恒真 ⇒ 自造值不再被标记，a 必红。"""
    _file(tmp_path)
    real = A.record(tmp_path, path="out/r.md", producer="G", kind="模型自造的类别")
    assert real["kind_unknown"] is True and A.summarize(tmp_path)["kind_states"]["unknown"] == 1

    root = tmp_path / "stubbed"
    _file(root)
    monkeypatch.setattr(A, "kind_is_known", lambda kind: True)
    stubbed = A.record(root, path="out/r.md", producer="G", kind="模型自造的类别")
    assert stubbed["kind_unknown"] is False, "打桩之后标记还在 ⇒ a 量的不是词表校验"
    assert A.summarize(root)["kind_states"]["unknown"] == 0, (
        "词表校验被打桩成恒真之后 a 仍绿 ⇒ 那条判据是真空的")


# ====================================================================== b Statement
def _statement(*, kind: str, created_at: str) -> S.Statement:
    """一条能过其余全部字段判据的命题行（只让 kind / created_at 变）。"""
    return S.Statement(
        stmt_id="000001", origin="own_result", kind=kind,
        statement_full="设 n≥3，则 c(G) ≤ 1。", proof_text="证明：由归纳法可得。",
        quote_verified=None, quote_reason="own_result：逐字回验这一格不适用",
        created_at=created_at)


@pytest.mark.parametrize("kind", S.STATEMENT_KINDS)
def test_b_every_vocabulary_value_is_accepted(kind: str) -> None:
    """b（反向：词表内照写）：8 个受控取值都能过 `Statement.validate()`。"""
    _statement(kind=kind, created_at=NEW).validate()


def test_b_a_kind_outside_the_vocabulary_is_refused_for_new_rows() -> None:
    """b（正控）：词表外的新写受控拒 —— 一个字节都不落（异常发生在写盘之前）。"""
    with pytest.raises(ValueError, match="不在受控词表"):
        _statement(kind="模型自造的类别", created_at=NEW).validate()
    # 空值仍是另一种拒法：两档不许折成同一句话。
    with pytest.raises(ValueError, match="kind 不能为空"):
        _statement(kind="   ", created_at=NEW).validate()


def test_b_a_historical_kind_outside_the_vocabulary_is_read_as_legacy() -> None:
    """b（历史宽容）：`created_at` 早于生效日 ⇒ 过 `validate()`；读侧记 `legacy`。

    这一条同时是 rebuild 的保护：`Statement.validate()` 在 `store.rebuild()` 重放历史时
    也会跑，硬拒历史行等于下次重建时把它静默丢掉。
    """
    row = _statement(kind="remark", created_at=OLD)
    row.validate()
    reading = EB.statement_kind_reading(row.to_dict())
    assert reading["state"] == "legacy" and reading["legacy"] is True, reading
    assert reading["kind_legacy"] is True, reading
    assert reading["known"] is False


def test_b_the_read_side_separates_legacy_from_a_new_write_that_slipped_through() -> None:
    """b（读侧三态）：同一个词表外取值，历史行读 `legacy`、生效日后的行读 `unknown`。"""
    historical = EB.statement_kind_reading({"kind": "remark", "created_at": OLD})
    leaked = EB.statement_kind_reading({"kind": "remark", "created_at": NEW})
    canonical = EB.statement_kind_reading({"kind": "theorem", "created_at": NEW})
    assert historical["state"] == "legacy", historical
    assert leaked["state"] == "unknown", leaked
    assert canonical["state"] == "canonical" and canonical["known"] is True, canonical
    # 投影把这一格一起带出来（读侧真的用了它，不是只写在函数里）。
    projection = EB.kind_projection({"kind": "remark", "origin": "own_result",
                                     "created_at": OLD})
    assert projection["kind_axis"]["state"] == "legacy", projection


def test_b_anti_vacuum_stubbing_the_criterion_lets_the_outside_kind_through(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """b（反真空）：把 `statement_kind_problem` 打桩成恒空 ⇒ 词表外的新写必须写得进去。"""
    with pytest.raises(ValueError, match="不在受控词表"):
        _statement(kind="模型自造的类别", created_at=NEW).validate()

    monkeypatch.setattr(S, "statement_kind_problem", lambda kind, *, created_at="": "")
    _statement(kind="模型自造的类别", created_at=NEW).validate()   # 打桩之后不再拒 = b 的红


# ====================================================================== 两轴语义
def test_kind_and_grade_are_two_axes_not_one() -> None:
    """`kind=theorem` + `grade=conjecture` 合法：kind 是种类，grade 是证据等级。

    文献里引来的定理陈述就是这个形态（`origin=external_lit`，证据只有引文回验）；
    `derive_grade` 一个字节都不读 `kind`，除了"定义 / 概念不参与等级链"那一条短路。
    """
    row = _statement(kind="theorem", created_at=NEW).to_dict()
    assert EB.derive_grade(EB.bits_from_row(row), kind="theorem") == "conjecture", (
        "kind=theorem 不构成证据：等级必须仍由五元位现算成 conjecture")
    assert EB.derive_grade({}, kind="concept") == EB.GRADE_NOT_APPLICABLE, (
        "概念行不参与等级链（唯一的短路档）")
    # `definition` 刻意不短路：既有判据
    # `test_agent_b_concept_registration_carries_kind.py` 钉住"只换 theorem/definition
    # ⇒ 五个位逐字相同"。B2d 不改那条口径（它与 `NOT_APPLICABLE_KINDS` 的分歧是历史事实）。


def test_the_two_vocabularies_are_the_same_names_as_the_secretary_layer() -> None:
    """数据契约的真身（`schema`）与秘书层的历史落位（`secretary_decl`）逐字相等。

    两处各写一份、漂移时没有任何地方会红，是本仓反复禁止的形态；这一条就是那一处的
    对账。`KIND_RANK` 只覆盖命题性的那几档（定义 / 概念没有强弱可比）。
    """
    assert set(S.STATEMENT_PROPOSITION_KINDS) == set(SD.PROPOSITION_KINDS)
    assert set(S.STATEMENT_NON_PROPOSITION_KINDS) == set(SD.NOT_APPLICABLE_KINDS)
    assert set(S.STATEMENT_KINDS) == set(SD.PROPOSITION_KINDS) | set(SD.NOT_APPLICABLE_KINDS)
