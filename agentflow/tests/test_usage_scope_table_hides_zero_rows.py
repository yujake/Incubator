"""费用/归口表：零项不进默认视图（2026-12-11 业主裁定）。

## 现场

业主指着网页上"费用/归口"那张表（列：归口 / 美元 / tokens / 笔数）说：
「有几种计费是从来没出现过的，请核实，删除无用项」。真机 `my-research-2` 的读数是
`experiment` / `review` / `search` / `unclassified` 四个 0/0/0 的行与
`extract` / `reason` / `summon` 三个有数的行并排 —— 七个 0/0/0 里的四个不是"费用"。

## 这一条守两件事

1. 读数面：`budget_face()` / `usage_face()` 除 `by_scope`（全量，账本契约不许改）之外，
   另给 `by_scope_spent`（只含有行的档）/ `by_scope_unused`（其余档的名字）/
   `by_scope_spent_note`（"读到了、一行都没有"那一句）。三态：账本没读成时
   `by_scope_spent_note` 是空串 —— "没读成"不许被印成"没花钱"。
2. 页面：两张表都读 `by_scope_spent`，并在表头写"另有 N 个归口本趟没用"。
   本仓没有 JS 测试设施，页面那一半按源码判（与
   `tests/test_webui_budget_reserve_and_scope_classes.py` 同一做法），认的是
   "真的去读那一格"的表达式，不是注释里的一句说明。

## 四条判据（成对）

| 编号 | 判据 | 反真空 |
|---|---|---|
| ① | 有花费的归口都列出（逐个对上 `tokenmeter.by_scope` 的数字） | 删掉 `by_scope_spent` 的赋值 ⇒ 红 |
| ② | 全零归口默认不列；全零时 `by_scope_spent_note` 印"这一趟还没有花费" | 把过滤摘掉 ⇒ 红 |
| ③ | 反真空：把 `_usage_scope_display` 换成"恒等"（不过滤）⇒ ② 的断言当场红 | —— |
| ④ | 页面真的读这两格（`rows={scopeSpent}` 且有"另有 … 个归口本趟没用"） | 把 `rows` 换回 `byScope` ⇒ 红 |

① 与 ② 是正控的两端：只判"零项不出现"会被"整张表都不出现"满足，所以必须同时判
"有数的那些一个不少"。
"""

from __future__ import annotations

import json
import pathlib
import re

from agentflow import schema as S
from agentflow.webui import readers as RD

REPO = pathlib.Path(__file__).resolve().parents[1]
LIVE_TSX = REPO / "ui" / "src" / "pages" / "Live.tsx"
BUDGET_TSX = REPO / "ui" / "src" / "pages" / "Budget.tsx"


def _workspace(tmp_path: pathlib.Path, rows: list[dict], *,
               with_ledger: bool = True) -> pathlib.Path:
    """最小工作区：`data/usage_ledger.json`（只有给的那几行）+ 一份预算寄存器。

    `with_ledger=False` 时账本不在盘上 —— 那是"还没写过"那一档（不是"花了 0"）。
    """
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    if with_ledger:
        (tmp_path / "data" / "usage_ledger.json").write_text(
            json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                       ensure_ascii=False),
            encoding="utf-8")
    (tmp_path / "budget.json").write_text(
        json.dumps({"total_usd": 10.0, "added": []}, ensure_ascii=False),
        encoding="utf-8")
    return tmp_path


def _row(i: int, scope: str, *, usd: float, tokens: int) -> dict:
    return {"usage_id": f"{i:06d}", "scope": scope, "role": "B", "task_id": None,
            "tokens_in": tokens, "tokens_out": 0, "tokens_total": tokens,
            "usd": usd, "attempts": 1, "at": "2026-12-10T00:00:00+08:00",
            "note": "费用归口判据", "idem_key": f"idem-{i}"}


# ----------------------------------------------------------------- ① 正控


def test_every_scope_that_spent_money_is_listed(tmp_path: pathlib.Path) -> None:
    """① 有花费的归口都列出：两档有行 ⇒ 两档都在 `by_scope_spent` 里，数字逐格对上。"""
    rows = [_row(0, "reason", usd=0.5, tokens=100),
            _row(1, "reason", usd=0.25, tokens=50),
            _row(2, "summon", usd=0.125, tokens=25)]
    root = _workspace(tmp_path, rows)
    for face in (RD.usage_face(root), RD.budget_face(root)):
        spent = face["by_scope_spent"]
        assert set(spent) == {"reason", "summon"}, spent
        assert spent["reason"]["entries"] == 2, spent["reason"]
        assert spent["reason"]["tokens"] == 150, spent["reason"]
        assert abs(float(spent["reason"]["usd"]) - 0.75) < 1e-9, spent["reason"]
        assert spent["summon"]["entries"] == 1, spent["summon"]
        # 与全量那一格是同一份读数（不是另算一遍）
        assert spent["reason"] == face["by_scope"]["reason"], face["by_scope"]
        # 有数时不印"还没有花费"
        assert face["by_scope_spent_note"] == "", face["by_scope_spent_note"]


# ----------------------------------------------------------------- ② 正控


def test_zero_scopes_stay_out_of_the_default_view(tmp_path: pathlib.Path) -> None:
    """② 全零归口默认不列：`extract` / `unclassified` 只出现在 `by_scope_unused` 里。"""
    root = _workspace(tmp_path, [_row(0, "reason", usd=0.5, tokens=100)])
    for face in (RD.usage_face(root), RD.budget_face(root)):
        spent = face["by_scope_spent"]
        assert set(spent) == {"reason"}, spent
        # 零值档仍在全量的 `by_scope` 里（账本契约不许改），只是页面不列
        assert face["by_scope"]["extract"]["entries"] == 0, face["by_scope"]
        assert face["by_scope"][S.SCOPE_UNCLASSIFIED]["entries"] == 0, face["by_scope"]
        # 词表顺序：summon / extract / reason，再是 unclassified
        assert face["by_scope_unused"] == ["summon", "extract", S.SCOPE_UNCLASSIFIED], (
            face["by_scope_unused"])


def test_an_all_zero_ledger_says_this_run_has_no_spend(tmp_path: pathlib.Path) -> None:
    """② 的另一端：读到了账本、一行都没有 ⇒ 那一句是"这一趟还没有花费"，不是空白。"""
    root = _workspace(tmp_path, [])
    for face in (RD.usage_face(root), RD.budget_face(root)):
        assert face["by_scope_spent"] == {}, face["by_scope_spent"]
        assert face["by_scope_spent_note"] == "这一趟还没有花费", face["by_scope_spent_note"]
        assert face["by_scope_unused"] == list(S.USAGE_SCOPES) + [S.SCOPE_UNCLASSIFIED], (
            face["by_scope_unused"])


def test_an_unread_ledger_is_not_printed_as_zero_spend(tmp_path: pathlib.Path) -> None:
    """三态：账本不在盘上（还没写过）⇒ 不许印"这一趟还没有花费"（那是另一档）。"""
    root = _workspace(tmp_path, [], with_ledger=False)
    face = RD.usage_face(root)
    assert face["tri"] != "computed", face["tri"]
    assert face["by_scope_spent"] == {}, face["by_scope_spent"]
    assert face["by_scope_spent_note"] == "", (
        "没读成被印成了『这一趟还没有花费』：", face["by_scope_spent_note"])


# ----------------------------------------------------------------- ③ 反真空


def test_without_the_filter_the_zero_rows_come_back(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """③ 反真空：把"过滤零项"摘掉（换成恒等）⇒ ② 的断言当场红。

    这条证明的是"零项是被过滤器去掉的"，而不是"数据里恰好没有零项"——
    后者会让 ② 在过滤器整个失效时照样绿。
    """
    root = _workspace(tmp_path, [_row(0, "reason", usd=0.5, tokens=100)])

    def _no_filter(by_scope, **_kw):  # noqa: ANN001 - 替身只需要同形
        return {"by_scope_spent": dict(by_scope), "by_scope_unused": [],
                "by_scope_spent_note": ""}

    monkeypatch.setattr(RD, "_usage_scope_display", _no_filter)
    face = RD.usage_face(root)
    spent = face["by_scope_spent"]
    # 零项回来了：四档全在里面，其中三档是 0 行
    assert set(spent) == set(S.USAGE_SCOPES) | {S.SCOPE_UNCLASSIFIED}, spent
    assert [name for name, bucket in spent.items() if int(bucket["entries"]) == 0] == [
        "summon", "extract", S.SCOPE_UNCLASSIFIED], spent
    # 而 ② 那两条断言在这一档上不成立 —— 这正是"摘掉过滤器 ⇒ 红"的读数
    assert set(spent) != {"reason"}, spent
    assert face["by_scope_unused"] == [], face["by_scope_unused"]


# ----------------------------------------------------------------- ④ 页面


#: 两张表都必须真的去读的那几格（源码层）。认的是读法，不是说明文字。
_PAGE_MUST_HAVE = (
    "by_scope_spent",
    "by_scope_unused",
    "by_scope_spent_note",
    "rows={scopeSpent}",
    "个归口本趟没用",
)


def _page_problems(source: str) -> list[str]:
    """纯函数（可负控）：页面有没有把"只列有花费的归口"真的接上。

    块注释与行注释先剥掉 —— 否则"注释里写了 `by_scope_spent`、代码里没读"也能绿。
    """
    code = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    code = re.sub(r"//[^\n]*", "", code)
    return [f"页面没有读/写 `{name}`" for name in _PAGE_MUST_HAVE if name not in code]


def test_both_pages_read_the_filtered_scope_reading() -> None:
    """④ 页面那一半：两个页面都读这两格；负控能抓住"把 rows 换回全量"。"""
    for path in (LIVE_TSX, BUDGET_TSX):
        source = path.read_text(encoding="utf-8")
        assert _page_problems(source) == [], (path.name, _page_problems(source))
        # 负控：把归口表的 rows 换回全量 ⇒ 判据当场红（证明它钉的是那一个读法）
        broken = source.replace("rows={scopeSpent}", "rows={byScope}")
        assert _page_problems(broken) != [], f"{path.name} 的负控没有生效"
