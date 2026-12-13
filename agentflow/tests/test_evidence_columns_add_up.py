# -*- coding: utf-8 -*-
"""证据面每栏的分档对账（业主 2026-12-12：「这些读数很多有问题」）。

## 现场（真机 `projects/my-research-3`，只读取证）

截图上「引文回验 149 + 0 + 0 + 1 + 0 = 150，而正文说 158 条关系」：五档加起来
不等于这一栏的行数。根因不是读盘失败，是分档与总数各自算、词表外的取值没有落点
（页面把那一条记进 `tally[state]`，副标题只印五个词表档 ⇒ 未知档静默消失）。

这一份判据钉的是「一栏的每一行都必须落进恰好一个档」：

| 判据 | 查什么 |
|---|---|
| ① 逐栏参数化 | `rows_total == sum(counts) + other + blank`，且 `counts` 逐项覆盖词表 |
| ② 未知取值 | 造一行 `status` 不在词表 ⇒ `other` 加一，总数仍对得上 |
| ③ 反真空 | 从 `counts` 摘掉一档 ⇒ `bucket_problems` 红；从词表摘掉一档 ⇒ 完整度红 |
| ④ 真机规模 | experiments 栏在 8 s 预算内返回（`perf_counter`，不睡） |

①②③ 用同一份 `buckets` 读数（`readers._bucket_reading`），不是判据自己另算一套。
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from agentflow import evidencebits as EB
from agentflow import schema as S
from agentflow import v_vocab as VV
from agentflow.store import Store
from agentflow.webui import readers as RD

#: 每栏分档词表的权威出处（与 `readers._bucket_vocab` 同一批常量；判据自己声明一份，
#: 是为了在实现把某一档悄悄摘掉时能红 —— 从实现里取期望值等于自己给自己判卷）。
EXPECTED_VOCAB: dict[str, tuple[str, ...]] = {
    "statements": tuple(S.STATEMENT_STATUSES),
    "conjectures": tuple(S.CONJECTURE_STATUSES),
    "experiments": tuple(S.EXPERIMENT_STATUSES),
    "documents": tuple(S.DOC_STATUSES),
    "review_findings": tuple(S.FINDING_STATUSES),
    "relations": tuple(EB.QUOTE_STATES),
    "verifications": tuple(VV.VERDICTS),
    "secretary": ("checked", "unchecked"),
    "analysis_reports": tuple(S.REPORT_KINDS),
    "research_questions": tuple(S.QUESTION_STATUSES),
    "search_requests": tuple(S.SEARCH_OUTCOMES),
}

#: 那九栏的盘上出处（另外两栏是台账：验证台账 / 秘书台账，见 `_disk_rows`）。
TABLE_COLUMNS = {
    "statements": "statements",
    "conjectures": "conjectures",
    "experiments": "experiments",
    "documents": "documents",
    "review_findings": "review_findings",
    "relations": "relations",
    "analysis_reports": "analysis_reports",
    "research_questions": "research_questions",
    "search_requests": "search_requests",
}


def _write_table(root: Path, table: str, rows: list[dict]) -> None:
    """把一张表的 rows 换成给定行（保留 schema_version；走 open(newline="\\n")）。"""
    path = root / "data" / str(S.TABLES[table]["file"])
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["rows"] = list(rows)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
        fh.write("\n")


def _workspace(root: Path, rows_by_table: dict[str, list[dict]]) -> Path:
    """一个已 init 的工作区，逐表换成给定行。"""
    root.mkdir(parents=True, exist_ok=True)
    store = Store(root)
    store.init()
    for table, rows in rows_by_table.items():
        _write_table(root, table, rows)
    return root


def _disk_rows(root: Path, key: str, store: Store) -> int:
    """这一栏在盘上有多少行（九栏读表；验证/秘书读各自的台账入口）。"""
    from agentflow import verifications as VR
    from agentflow.webui import readers as RD2

    if key == "verifications":
        rows, _bad = VR.list_verifications(root, limit=None)
        return len(rows)
    if key == "secretary":
        return len(RD2._secretary_rows(root)["rows"])  # noqa: SLF001 - 同一读口
    return len(store.rows(TABLE_COLUMNS[key]))


# ====================================================================== ① 逐栏对账
@pytest.mark.parametrize("key", RD.EVIDENCE_COLUMN_KEYS)
def test_every_column_buckets_add_up(artifacts_ws: Path, key: str) -> None:
    """① 正控（逐栏参数化）：这一栏的每一行都落进恰好一个档。

    同一份响应的三个数必须互相解释：`rows_total`（这一栏真实多少行）、
    `sum(counts) + other + blank`（每一档多少行）、`buckets.rows`（算分档时
    用的行数）。词表也必须逐项都在 —— 少一个键就是少一档。
    """
    got = RD.evidence_column(artifacts_ws, key, limit=RD.SUMMARY_ROWS, compact=True)
    assert got["table"] == key, got
    bucket = got["buckets"]
    assert isinstance(bucket, dict), (key, bucket)
    assert bucket["field"] == RD.EVIDENCE_BUCKET_FIELDS[key], bucket
    assert list(bucket["vocab"]) == list(EXPECTED_VOCAB[key]), (
        f"{key} 的分档词表与权威词表不一致：{bucket['vocab']} / {EXPECTED_VOCAB[key]}")
    assert RD.bucket_problems(bucket) == [], (key, RD.bucket_problems(bucket), bucket)
    assert bucket["rows"] == got["rows_total"], (key, bucket, got["rows_total"])
    assert bucket["sum"] == got["rows_total"], (key, bucket)
    # 摘要档只给 20 行，但分档是整栏的：两者不是同一个数（这是这一格存在的理由）。
    assert len(got["rows"]) <= int(got["rows_total"] or 0), (key, len(got["rows"]))


@pytest.mark.parametrize("key", list(TABLE_COLUMNS) + ["verifications", "secretary"])
def test_every_column_total_matches_the_disk(artifacts_ws: Path, key: str) -> None:
    """① 正控（逐栏参数化）：`rows_total` 就是盘上这一栏的行数（不是这一页）。

    九栏读 `store.rows`；验证台账与秘书台账读各自的唯一读口。分栏端点不许
    在总量上另算一套口径。
    """
    store = Store(artifacts_ws)
    got = RD.evidence_column(artifacts_ws, key, limit=RD.SUMMARY_ROWS, compact=True)
    assert got["rows_total"] == _disk_rows(artifacts_ws, key, store), (key, got["rows_total"])


# ====================================================================== ② 未知取值
def test_an_unknown_state_lands_in_other_and_still_adds_up(tmp_path: Path) -> None:
    """② 正控：词表外的 status 不许静默丢 —— 进 `other` 且计数加一。

    构造一行 `status="invented_state"`（词表里没有），另一行是正常档。
    分档必须给出 `other == 1`，并且 `sum(counts) + other + blank == rows_total`。
    """
    root = _workspace(tmp_path / "ws", {"statements": [
        {"stmt_id": "000001", "kind": "theorem", "status": "active"},
        {"stmt_id": "000002", "kind": "theorem", "status": "invented_state"},
    ]})
    got = RD.evidence_column(root, "statements", limit=0, compact=False)
    bucket = got["buckets"]
    assert got["rows_total"] == 2, got
    assert bucket["other"] == 1, bucket
    assert bucket["blank"] == 0, bucket
    assert bucket["counts"].get("active") == 1, bucket
    assert bucket["sum"] == bucket["rows"] == got["rows_total"] == 2, bucket
    assert RD.bucket_problems(bucket) == [], bucket


# ====================================================================== ③ 反真空
def test_dropping_a_bucket_from_counts_makes_the_reconciliation_red(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 负控：把一档从分档里摘掉（计数也一起丢）⇒ ① 必须红。

    这是"分档没覆盖全部行"的最小形态：`counts` 少一个键、行数不变。
    `bucket_problems` 要同时报出"缺词表项"与"各档之和 != 行数"。
    """
    root = _workspace(tmp_path / "ws", {"statements": [
        {"stmt_id": "000001", "kind": "theorem", "status": "active"},
        {"stmt_id": "000002", "kind": "theorem", "status": "disputed"},
    ]})
    original = RD._bucket_reading  # noqa: SLF001 - 负控要摘的就是它产出的那一格

    def missing_one(table: str, rows) -> dict:
        got = original(table, rows)
        got["counts"].pop("active", None)
        return got

    monkeypatch.setattr(RD, "_bucket_reading", missing_one)
    got = RD.evidence_column(root, "statements", limit=0, compact=False)
    problems = RD.bucket_problems(got["buckets"])
    assert any("缺词表项" in one for one in problems), problems
    assert any("各档之和" in one for one in problems), problems


def test_dropping_a_vocab_entry_makes_the_declaration_red(
        artifacts_ws: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 负控（词表层）：把 `no_evidence` 从词表里摘掉 ⇒ 词表完整度必须红。

    只删词表不删计数时，那些行会退进 `other`、总和仍然对得上 —— 所以 ① 除了
    总和，还要比"声明的词表 == 权威词表"。这一条钉的就是那半条。
    """
    original = RD._bucket_vocab  # noqa: SLF001 - 负控要摘的就是词表

    def missing_no_evidence(table: str) -> tuple[str, ...]:
        return tuple(one for one in original(table) if one != "no_evidence")

    monkeypatch.setattr(RD, "_bucket_vocab", missing_no_evidence)
    got = RD.evidence_column(artifacts_ws, "relations", limit=0, compact=False)
    assert list(got["buckets"]["vocab"]) != list(EXPECTED_VOCAB["relations"]), (
        "词表被摘掉一档之后，声明的词表却还是完整的 —— 这条判据没有落脚点")


# ====================================================================== ④ 真机规模
def _real_scale_experiments(root: Path, count: int = 420) -> Path:
    """造一份"真机规模"的工作区：几百条实验 + 一段 8 MB 会话尾巴。

    规模取真机 `my-research-3`（2026-12-12：155–160 条实验、会话段 30 MB、
    反查只读最近 8 MB 尾巴）的量级；行文里带 `exp:<号>` 与 `task_id`，
    让每栏都要走一遍台账反查（这是这一栏的固定成本）。
    """
    rows = []
    for i in range(count):
        rows.append({
            "experiment_id": f"{i:06d}",
            "status": "active" if i % 3 else "voided",
            "method": "穷举" + "x" * 40,
            "result": "结论" + "y" * 80,
            "evidence_kind": "cross_check",
            "code_path": "",
            "code_hash": "",
            "exit_code": 0,
            "artifact_paths": [],
            "created_at": "2026-12-12T00:00:00+08:00",
        })
    root = _workspace(root, {"experiments": rows})
    sessions = root / "sessions"
    sessions.mkdir(parents=True, exist_ok=True)
    # 8 MB 的尾巴：每行约 2 KB，4000 行；带 task_id 与口令（与真机事件同形状）。
    line_tail = json.dumps({"kind": "agent_step", "task_id": "t-000123",
                            "shape": "experiment.record", "note": "x" * 1800,
                            "refs": ["exp:000001", "stmt:000001"]}, ensure_ascii=False)
    with (sessions / "2026-12-12.jsonl").open("w", encoding="utf-8",
                                              newline="\n") as fh:
        for i in range(4000):
            if i % 2 == 0:
                fh.write(line_tail + "\n")
            else:
                fh.write(json.dumps({"kind": "llm_call", "task_id": "t-000123",
                                     "note": "y" * 1900}, ensure_ascii=False) + "\n")
    return root


def test_the_experiments_column_returns_within_the_deadline_at_real_scale(
        tmp_path: Path) -> None:
    """④ 正控：真机规模下 experiments 栏在预算内返回（`perf_counter`，不睡）。

    这一栏是截图上"未读出"的那一栏：它要读整张实验表、逐行比代码 sha / 报告落点，
    再走一次会话反查。断言两件事：三态是 `computed`（不是到点后的 `unreadable`），
    墙钟小于 `EVIDENCE_COLUMN_TIMEOUT_SEC`（不拿 `sleep` 当"准时"，见 AGENTS R5）。
    """
    root = _real_scale_experiments(tmp_path / "ws")
    started = time.perf_counter()
    got = RD.evidence_column_with_deadline(
        root, "experiments", limit=RD.SUMMARY_ROWS, compact=True)
    wall = time.perf_counter() - started
    assert got["tri"] == RD.TRI_COMPUTED, (got["tri"], got["reason"])
    assert got["rows_total"] == 420, got["rows_total"]
    assert RD.bucket_problems(got["buckets"]) == [], got["buckets"]
    assert wall < RD.EVIDENCE_COLUMN_TIMEOUT_SEC, (
        f"真机规模下 experiments 栏花了 {wall:.3f}s，超过 {RD.EVIDENCE_COLUMN_TIMEOUT_SEC}s 预算")


# ====================================================================== 页面接线
def test_the_quote_tally_reads_the_full_table_buckets_not_the_page() -> None:
    """① 页面那一半：五档数字读后端 `buckets`（全表），未知档印「其它」。

    这一条钉的是业主看见的那一屏：摘要档只给 20 行时，五个数不许只数这一页；
    词表外的状态也不许静默消失。把页面退回"只扫这一页 + 只印五档"⇒ 这条红。
    """
    page = (Path(__file__).resolve().parents[1] / "ui" / "src" / "pages"
            / "Evidence.tsx").read_text(encoding="utf-8")
    assert "buckets.relations" in page, "五档计数没有读后端 buckets（还是只数这一页）"
    assert "quoteCounts(" in page, "页面没有五档展示口径那一层"
    assert "其它" in page, "未知档没有「其它」这个词"
    assert "读数不自洽" in page, "各档之和 != 总数时页面没有把它印出来"
    assert "H 审校发现" in page, "review_findings 那一栏还叫「审校发现」"
    assert "`review_findings` 表" in page, "H 的审校发现没有写清它读的是哪张表"
    # 稿件台账的审校结论三态：空串不许再硬印成 unknown
    assert "review_verdict_word" in page, "审校结论没有用三态词"
    assert "review_verdict_tri" in page, "审校结论没有读三态"


# ====================================================================== 慢口令缓存
def test_the_session_scan_cache_invalidates_when_the_disk_changes(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """① 附带：会话扫描缓存命中不给旧读数，盘一变就重扫。

    两条一起钉：命中时不再读会话（`_session_tail` 调用数不涨）；把那一行改写
    之后（mtime/size 变）必须重扫并读到新答案。只测"变快了"会把过期读数放过去。
    """
    root = tmp_path / "ws"
    sessions = root / "sessions"
    sessions.mkdir(parents=True)
    path = sessions / "s1.jsonl"
    first = json.dumps({"kind": "agent_step", "task_id": "t-000001",
                        "note": "stmt:000001 写盘"}, ensure_ascii=False)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(first + "\n")
    assert RD._ledger_by_task_id(root, ["stmt:000001"]) == {  # noqa: SLF001
        "stmt:000001": "t-000001"}

    reads: list[Path] = []
    original = RD._session_tail  # noqa: SLF001 - 只数它被调了几次

    def counting(p: Path, *args, **kwargs) -> str:
        reads.append(p)
        return original(p, *args, **kwargs)

    monkeypatch.setattr(RD, "_session_tail", counting)
    # 同一份盘：命中缓存，不读会话
    assert RD._ledger_by_task_id(root, ["stmt:000001"]) == {  # noqa: SLF001
        "stmt:000001": "t-000001"}
    assert reads == [], f"缓存命中却还在读会话：{reads}"

    # 盘变了（内容改写、size 变）：必须重扫，读到新答案
    second = json.dumps({"kind": "agent_step", "task_id": "t-000002",
                         "note": "stmt:000001 重写了一次，这一行更长"}, ensure_ascii=False)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(second + "\n")
    assert RD._ledger_by_task_id(root, ["stmt:000001"]) == {  # noqa: SLF001
        "stmt:000001": "t-000002"}
    assert len(reads) == 1, f"盘变了应该重扫一次，实际读了 {len(reads)} 次"
