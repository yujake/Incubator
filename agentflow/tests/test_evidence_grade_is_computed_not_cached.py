# -*- coding: utf-8 -*-
"""判据：证据页显示的档是「现算的档」，不是盘上那份旧缓存（R4 / 读数审计 R09）。

## 现场（2026-12-02 读数审计 R09，本路复算）

`statements.evidence_kind` 在 2704 行里 238 行与五元位现算的档不符
（本路复算：`paper-rewrite-3` 25、`paper-rewrite-2` 19、`sunflower-digest-1` 18 …）。
`temp/audit-readings/REPORT.md` §⑤.4 把它当"证据页仍在显示旧值"；逐行复算后，
`Evidence.tsx` 的命题表那一列读的已经是现算的 `grade`（"派生等级"），
旧值只有 `/api/evidence?full=1` 那一格还在冒充 `evidence_kind`。这一批把读模型里
`evidence_kind` 改成现算（`evidencebits.kind_from_bits`），盘上原值另起一格
`evidence_kind_stored`（只作历史 / repair 对比，页面不拿它当档），并把"现算读不到"
做成三态（`grade_checked` / `evidence_kind_checked` ⇒ 页面写「没查成」）。

## 这一份钉什么

| 判据 | 红端（反真空） |
|---|---|
| a 读模型 `grade` == `derive_grade(bits)`；与盘上 `bits.grade` 旧缓存不同 | 改回读 `bits.grade` ⇒ 红 |
| b 读模型 `evidence_kind` == `kind_from_bits(bits)`；与盘上 `evidence_kind` 旧值不同 | 改回读盘上列 ⇒ 红 |
| c 旧值不丢：`evidence_kind_stored` 逐字保留盘上原值（只作历史对比） | 把旧值删了 / 用现算值覆盖它 ⇒ 红 |
| d 现算读不到 ⇒ `grade_checked=False` + `evidence_kind_checked=False`，页面词是「没查成」 | 折成"未判" / 退回旧值 ⇒ 红 |
| e 前端那一格读的是 `gradeText`（`grade_checked` 三态），tooltip 里旧值标"历史" | 改回打印 `r.evidence_kind` 当档 ⇒ 红（源码层） |
"""

from __future__ import annotations

import json
import pathlib

import pytest

from conftest import TS
from agentflow import evidencebits as EB
from agentflow import schema as S
from agentflow.store import Store
from agentflow.webui import readers as R

REPO = pathlib.Path(__file__).resolve().parents[1]
UI = REPO / "ui" / "src"

#: 夹具行：盘上 `bits.grade=pre_theorem` / `evidence_kind=cross_check` 都是旧值；
#: 五元位现算是 `conjecture` / `heuristic`（位全空）。
STALE_BITS = {"numeric": "pending", "proof": False, "reviewed": False,
              "formal": "pending", "audited": False,
              # 等级缓存：这一格不是 derive_grade 的输入（规范里它只作缓存），
              # 但真实存量行里有它，且可以是旧值。
              "grade": "pre_theorem"}


def _ws(tmp_path: pathlib.Path) -> Store:
    """造一行"盘上是旧值"的存量命题。

    为什么直接写 JSON 而不是 `Store.tx(...).upsert`：今天的写侧会拒自报等级
    （`schema.Statement.validate` 的 `bits.grade` 必须等于现算值）。存量行是在那道
    判据落地之前写的（本路复算的 238 行就是这种），所以要复现"旧缓存"只能落到
    读侧那一半 —— 直接造一份盘上快照，再让读模型去读它。
    """
    st = Store(tmp_path / "ws")
    st.init()
    path = st.data / "statements.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    row = S.Statement(
        stmt_id="000000", origin="own_result", kind="theorem", label="夹具定理",
        statement_text="夹具定理", statement_full="设 G 是有限群；则夹具定理成立。",
        proof_text="Proof. ……", quote_reason="夹具：自产结果（没有外部引文要比对）",
        evidence_kind="cross_check", status="active", created_at=TS).to_dict()
    row["bits"] = dict(STALE_BITS)
    doc["rows"] = [row]
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return st


def _read_row(root: pathlib.Path) -> dict:
    rows = R.evidence_chain(root)["statements"]
    assert len(rows) == 1, rows
    return rows[0]


# ============================================================ a / b 现算，不是缓存
def test_a_the_displayed_grade_is_derived_from_the_bits(tmp_path: pathlib.Path) -> None:
    """a：页面读的 `grade` 是五元位现算；盘上 `bits.grade=pre_theorem` 不算数。"""
    st = _ws(tmp_path)
    row = _read_row(pathlib.Path(st.root))
    derived = EB.derive_grade(EB.bits_from_row(row), kind="theorem")
    assert row["grade"] == derived == "conjecture", row
    assert row["grade_label"] == EB.GRADE_LABELS["conjecture"], row
    assert row["grade_checked"] is True, row
    # 反真空：缓存里有 `pre_theorem`，读模型没有用它。
    assert row["grade"] != "pre_theorem", row


def test_b_the_displayed_evidence_kind_is_computed_not_the_stored_column(
        tmp_path: pathlib.Path) -> None:
    """b：`evidence_kind` 是现算档（heuristic），盘上旧值（cross_check）另起一格。"""
    st = _ws(tmp_path)
    row = _read_row(pathlib.Path(st.root))
    computed = EB.kind_from_bits(EB.bits_from_row(row), kind="theorem")
    assert computed == "heuristic", computed
    assert row["evidence_kind"] == computed, row
    assert row["evidence_kind_checked"] is True, row
    # 反真空两端：现算 != 盘上旧值，且旧值没被现算覆盖掉（c 在下一支）。
    assert row["evidence_kind"] != "cross_check", row


def test_c_the_stored_column_is_kept_verbatim_as_history(tmp_path: pathlib.Path) -> None:
    """c：`evidence_kind_stored` 逐字保留盘上原值（只作历史 / repair 对比）。"""
    st = _ws(tmp_path)
    row = _read_row(pathlib.Path(st.root))
    assert row["evidence_kind_stored"] == "cross_check", row
    assert row["evidence_kind"] != row["evidence_kind_stored"], row


# ============================================================ d 三态
def test_d_when_the_derivation_fails_the_row_says_unchecked_not_old(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：现算读不到 ⇒ 两格 `checked=False`，值留空（页面写「没查成」），不退回旧值。"""
    st = _ws(tmp_path)

    def _boom(_row):  # noqa: ANN001
        raise RuntimeError("位数据读不出来（打桩）")

    monkeypatch.setattr(EB, "bits_from_row", _boom)
    row = _read_row(pathlib.Path(st.root))
    assert row["grade"] == "" and row["grade_checked"] is False, row
    assert row["grade_reason"], row
    assert row["evidence_kind"] == "" and row["evidence_kind_checked"] is False, row
    assert row["evidence_kind_reason"], row
    # 旧值仍在历史格里，但它不是"档"。
    assert row["evidence_kind_stored"] == "cross_check", row


# ============================================================ e 前端那一格
def test_e_the_page_renders_the_checked_grade_and_marks_the_old_value_history() -> None:
    """e（源码层）：命题表那一格用 `gradeText`（三态），tooltip 里旧值标"历史"。"""
    ledger = (UI / "statementLedger.ts").read_text(encoding="utf-8")
    assert "row.grade_checked" in ledger, "gradeText 没读三态：现算失败会被画成「未判」"
    assert "没查成" in ledger, "gradeText 没有「没查成」这一个词"
    page = (UI / "pages" / "Evidence.tsx").read_text(encoding="utf-8")
    assert "gradeText(r)" in page, "命题表的档位那一格没走 gradeText"
    assert "r.evidence_kind_stored" in page, "tooltip 没把盘上旧值标成历史列"
    assert "（只作历史，不参与本格）" in page, "旧值没有被标成历史（会被读成档）"
    # 反真空：证据页上唯一的 `evidence_kind` 列是实验表自己的证据类型
    # （标题已改成「实验证据类型」），不许再有一列把它当"证据档"显示。
    assert page.count('key: "evidence_kind"') == 1, (
        "证据页出现了第二列 `evidence_kind` —— 命题表那一格会把历史列当档显示")
    assert 'title: "证据档"' not in page, "还有一列叫「证据档」——旧值仍被当档"
    assert 'title: "实验证据类型"' in page, "实验表自己的 evidence_kind 列没被标清是实验类型"
