"""`eval_results` 这一档的边界：产品代码里没有产出方（所有者 2026-10-07 裁定「题 4 选 C」＝如实登记 `na`）。

现算读数（2026-10-07）：产品代码（`src/`、`tools/`、`scripts/`）里 0 个 `eval_results` 的写入方（AST 扫 `tx.upsert(...)`
/ `insert(...)` 这类实调，不数注释、不数字符串）；真机工作区（历史读数：旧数据面 `agentflow/projects` 58 个 + `projects` 23 个 = 81（前者已于 2026-11-21 脱钩）
个 `eval_results.json`）的 `rows` 全为空（每个文件都是 `{"schema_version": 1, "rows": []}`）；全盘唯一 12 个 `rows`
非空的落在 `temp/audit/bt/**`，是测试夹具写出来的合成行（内容形如 `created_by: "agent-E"`、`date: "2026-01-01"`），不是真机产出。
复算是三条 `python -B -c`（在 `D:\Incubator` 下）：① AST 扫 `upsert` / `insert` 实调里的 `eval_results` 写入方；②
数两处根下 `eval_results.json` 的总数与 `rows` 非空数；③ 全盘列出 `rows` 非空的那几个。
三条命令的逐字文本在 `docs/REPRO-eval-results-no-producer.md`（它们含 `\"` 与转义换行，写进 docstring 会被源码重新解释成别的值）。

所以"这一档 0 行"的准确含义是 没有产出方，不是"评测 0 分"，也不是"没问题"（三态里的第三态）。

为什么这条边界需要一条判据看着：`verify.py` 里 `evals = store.rows("eval_results")` 之后，0 行就不进任何检查 ⇒ 一份"审计干净"的报告会被读成"评测这一档没问题"。
而 `verify.py` 在 FC-27 禁改区，动它要人审 —— 所以这条边界钉在测试侧：一旦有人真的补上产出方（那是好事），这条判据会红，逼人回来把真正的评测判据与这份登记一起补上，而不是让"0
行"悄悄变成"有几行、但那几行没人验收"。"""

from __future__ import annotations

import ast
import pathlib
from typing import Iterable

REPO = pathlib.Path(__file__).resolve().parents[1]
#: "产品代码"的范围（判据只对这三处断言"没有写入方"）。
_PRODUCT_DIRS = ("src", "tools", "scripts")
#: 写表的调用名（本仓的写入入口就这几个；`store.tx(...)` 是上下文管理器，不算写入调用）。
_WRITE_METHODS = ("upsert", "insert", "write")


def eval_writers_in_source(src: str, where: str) -> list[str]:
    """源码串里"真写 `eval_results`"的调用点。纯函数：正控与负控都调它。

    为什么用 AST 而不 grep：`eval_results` 在注释、docstring、类型名里到处出现
    （本文件自己就写了几十次）—— 数它们等于数空气。
    """
    out: list[str] = []
    try:
        tree = ast.parse(src)
    except SyntaxError:  # 读不动就如实报"没查成"，不折成"干净"
        return [f"{where}: 解析失败（SyntaxError）⇒ 没查成"]
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if getattr(node.func, "attr", "") not in _WRITE_METHODS:
            continue
        if node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == "eval_results":
            out.append(f"{where}:{node.lineno} {getattr(node.func, 'attr', '')}(eval_results)")
    return out


def eval_writers_in(files: Iterable[pathlib.Path]) -> list[str]:
    """一批文件里的写入点（逐文件调用 `eval_writers_in_source`）。"""
    out: list[str] = []
    for p in files:
        out += eval_writers_in_source(p.read_text(encoding="utf-8"), str(p))
    return out


def _py_files(*dirs: str) -> list[pathlib.Path]:
    return sorted(p for d in dirs for p in (REPO / d).rglob("*.py"))


def test_no_product_code_writes_eval_results() -> None:
    """正控：产品代码里不许有 `eval_results` 的写入方（今天如实是 0）。"""
    hits = eval_writers_in(_py_files(*_PRODUCT_DIRS))
    assert not hits, (
        "产品代码里出现了 `eval_results` 的写入方：\n  " + "\n  ".join(hits)
        + "\n这是好消息，但必须一起做三件事（否则它会静默地变成'有几行、没人验收'）：\n"
        "  ① 把真正的评测判据补上（这一档今天在 `verify.py` 里读到 0 行就什么都不报）；\n"
        "  ② 更新本文件的边界登记（`draft/69 §5` 的那一行写的是 `na`＝没有产出方）；\n"
        "  ③ 把这条判据换成'写入方是谁、写出来的行被谁验收'。"
    )


def test_the_writer_scanner_is_not_vacuous() -> None:
    """反真空：同一个扫描器在测试面上必须能扫出真的写入点来。

    否则"产品代码里 0 个"可能只是"扫描器根本看不见写入"
    （本仓踩过这个形态：探针静默吞掉异常、每处都读成 0，报告照样全绿）。
    测试面今天确实有写入点（`tests/test_fc05_contract.py` 等会真写这一张表）。
    """
    hits = eval_writers_in(_py_files("tests"))
    assert hits, (
        "同一个扫描器在 tests/ 里一个写入点都没扫到 ⇒ 它看不见写入，"
        "所以上面那条「产品代码 0 个」不构成证据（空集永远是子集）"
    )


def test_the_scanner_catches_a_synthetic_writer() -> None:
    """负控：喂一段带写入调用的源码 ⇒ 必须报出来；两种写法都要认。"""
    src = (
        "with store.tx('eval_results', actor='x') as tx:\n"
        "    tx.upsert('eval_results', row)\n"          # 位置参数写法
        "store.insert(table='eval_results', row=row)\n"  # 关键字写法
        "store.upsert('literature', row)\n"              # 写别的表：不许误报
    )
    hits = eval_writers_in_source(src, "synthetic")
    assert any("upsert(eval_results)" in h for h in hits), hits
    assert not any("literature" in h for h in hits), hits


def test_the_table_is_retired_and_the_row_type_is_kept_for_reading() -> None:
    """2026-11-22 退役：表从 `TABLES` 摘掉，行类型留在只读一侧（读侧宽容要用它）。

    反真空的另一半仍然是这一条：`eval_results` 必须有一条「机器可读的登记」
    （`RETIRED_TABLES`），否则"没人写它"与"它根本不存在"在盘上同形。
    """
    from agentflow import schema as S

    assert "eval_results" not in S.TABLES, sorted(S.TABLES)
    assert S.retired_table("eval_results") is not None, "退役登记丢了 ⇒ 读侧宽容没有对象"
    assert S.RETIRED_TABLES["eval_results"]["row"] is S.EvalResult
    assert hasattr(S, "EvalResult"), "schema 里读不到 `EvalResult` 行类型 ⇒ 历史文件失去形状"
    assert S.RETIRED_TABLES["eval_results"]["file"] == "eval_results.json"


def test_a_new_workspace_does_not_get_the_retired_table_file(tmp_path) -> None:
    """判据 a1：`init()` 只建 `TABLES` 里的表 ⇒ 新工作区没有 `data/eval_results.json`。"""
    from agentflow.store import Store

    st = Store(tmp_path / "ws")
    st.init()
    assert not (tmp_path / "ws" / "data" / "eval_results.json").exists(), (
        "退役的表还在被 init 建出来 ⇒ 新工作区照旧多一份没人写的表文件"
    )
    assert st.exists() is True, "少一张退役表不该让工作区判成『没 init 过』"
    assert (tmp_path / "ws" / "data" / "statements.json").is_file()


def test_a_legacy_file_is_readable_and_reports_retired(tmp_path) -> None:
    """判据 a2：历史工作区里那份文件 → 读得到、且 `retired=true`（不是 unknown、不是 pass）。

    三态：读到旧表 ⇒ 「已退役」。行照旧读得出来（历史行不许因为退役而消失），
    读数面拿到的是 `retired=True` + 一句为什么，而不是"空表、所以没问题"。
    """
    import json

    from agentflow.store import Store

    ws = tmp_path / "ws"
    (ws / "data").mkdir(parents=True)
    (ws / "data" / "eval_results.json").write_text(json.dumps({
        "schema_version": 2,
        "rows": [{
            "eval_id": "000001", "claim_key": "K", "benchmark": "miniF2F",
            "benchmark_version": "v1", "split": "test", "k": 1, "value": 0.5,
            "decontamination": "none", "date": "2026-01-01", "source": "paper",
            "created_at": "2026-01-01T00:00:00+08:00",
        }],
    }), encoding="utf-8")
    st = Store(ws)
    doc = st.read("eval_results")
    assert doc.get("retired") is True, doc
    assert str(doc.get("retired_why") or "").strip(), "退役标记没有理由 ⇒ 读的人不知道下一步"
    rows = st.rows("eval_results")
    assert [r["eval_id"] for r in rows] == ["000001"], "历史行被退役吞掉了"


def test_the_retired_file_being_absent_is_an_empty_table_not_an_error(tmp_path) -> None:
    """判据 a3：文件不在（新工作区）⇒ 空表 + `retired=true`；不许抛「未知表」。"""
    from agentflow.store import Store

    st = Store(tmp_path / "ws")
    st.init()
    doc = st.read("eval_results")
    assert doc.get("retired") is True and doc.get("rows") == [], doc
    assert st.rows("eval_results") == []


def test_writing_the_retired_table_is_refused_at_every_layer(tmp_path) -> None:
    """判据 a4：写侧三层都拒 —— `store.tx().upsert` / `table.create` / `mark_dirty`。"""
    import pytest

    from agentflow.store import REFUSED_RETIRED, Store, StoreError

    st = Store(tmp_path / "ws")
    st.init()
    row = {"eval_id": "000001", "claim_key": "K"}
    with pytest.raises(StoreError) as exc:
        with st.tx("eval_results", actor="test", note="probe") as tx:
            tx.upsert("eval_results", row)
    assert REFUSED_RETIRED in str(exc.value)
    assert not (tmp_path / "ws" / "data" / "eval_results.json").exists(), "拒了却落盘"

    with pytest.raises(StoreError) as exc:
        with st.tx("eval_results", actor="test", note="probe2") as tx:
            tx.mark_dirty("eval_results")
    assert REFUSED_RETIRED in str(exc.value)


def test_emptying_the_retired_registry_makes_the_read_unknown(tmp_path, monkeypatch) -> None:
    """判据 a5（反真空）：把 `RETIRED_TABLES` 打桩成空 ⇒ 读旧表立刻变「未知表」。

    于是 a2/a3 的宽容来源精确地是那份退役登记，而不是"未知表恰好也能读"。
    """
    import pytest

    from agentflow import schema as S
    from agentflow.store import Store, StoreError

    st = Store(tmp_path / "ws")
    st.init()
    monkeypatch.setattr(S, "RETIRED_TABLES", {})
    with pytest.raises(StoreError) as exc:
        st.rows("eval_results")
    assert "未知表" in str(exc.value), exc.value


def test_the_retired_and_not_enabled_registries_are_disjoint_and_real() -> None:
    """判据 a6：两份清单互不重叠、且都在导入期对过账（负控可调）。

    `reprocess_requests` 判「未启用」：它在 `TABLES` 里、在 `NOT_ENABLED_TABLES` 里，
    且登记了生产者/消费者/证据/启用条件 —— 四个格子缺一个，"未启用"就退回一句注释。
    """
    import pytest

    from agentflow import schema as S

    assert set(S.TABLES) & set(S.RETIRED_TABLES) == set()
    assert set(S.TABLES) & set(S.NOT_ENABLED_TABLES) == set(S.NOT_ENABLED_TABLES)
    repro = S.not_enabled_table("reprocess_requests")
    assert repro is not None, "reprocess_requests 的『未启用』登记丢了"
    for key in ("producers", "consumers", "evidence", "to_enable"):
        assert str(repro.get(key) or "").strip(), f"未启用登记缺 {key!r}"
    assert "reprocess_requests" in S.TABLES, "『未启用』不等于退役：表还在"

    # 负控：把一张退役表同时塞回 `TABLES` ⇒ 导入期对账必须炸（半套退役的形态）。
    with pytest.raises(AssertionError):
        monkeypatch = None
        saved = dict(S.TABLES)
        try:
            S.TABLES["eval_results"] = {"file": "eval_results.json", "row": S.EvalResult,
                                        "id_field": "eval_id", "id_kind": "eval"}
            S.assert_table_registry_contract()
        finally:
            S.TABLES.clear()
            S.TABLES.update(saved)

def test_the_table_tool_says_retired_not_unknown(tmp_path) -> None:
    """判据 a4（表工具面）：`table.schema` 对退役表报 `retired_table`，不是 `unknown_table`。

    为什么单列这一条：`table.get/create/...` 的表名是 JSON-schema enum（从 `TABLES` 派生），
    退役表在参数层就进不来（`param_error`）；`table.schema` 是唯一收自由表名的入口 ——
    它若把"已退役"说成"没有这张表"，模型会去猜表名或以为要补登记。
    """
    from agentflow.store import Store
    from agentflow.tools import build_registry

    st = Store(tmp_path / "ws")
    st.init()
    reg = build_registry(store=st, workspace_root=st.root).registry
    r = reg.call("table.schema", role="A", table="eval_results")
    assert r.ok is False, r
    assert (r.meta or {}).get("kind") == "retired_table", r.meta
    assert "已退役" in str(r.error or ""), r.error
    assert not (tmp_path / "ws" / "data" / "eval_results.json").exists()
