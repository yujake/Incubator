# -*- coding: utf-8 -*-
"""台账面的每一行都要带"角色 + 绝对编号"（读模型的 join，不是磁盘格式变更）。

## 这一批在验什么

三个只读台账面（证据链 / 产物 / 收工门）的每一行，除了表里原本就有的字段之外，
还要能回答两个问题：

- `by_role`：这一行是谁写的。按 `readers.LEDGER_ROLE_FIELDS` 的有序回退取第一个非空的
  那一格（`created_by` → `role` → `producer` → `sender` → `verifier` → `author`），
  六格全空就是空串（页面显示"（未记录角色）"，不许编）；
- `by_role_source`：上面那一格取自哪个字段。派生的角色必须带着它的出处，否则
  "这一行确实记录了角色"与"我们从一个邻近字段推出来的"在读的人眼里长得一样；
- `by_task_id`：这一行是哪一个绝对编号的那一趟写的（从事件流反查；找不到就是空串，
  不许编）。

`by_task_id` 的三档（`by_task_id_tri`）是这一层最要紧的一格，三档不许互相顶替：

| 取值 | 意思 |
|---|---|
| `event` | 某条事件里出现了这一行的编号，而那条事件自己带着 `task_id` ⇒ 就是它 |
| `missing` | 查过了，盘上没有一条事件给出这个编号 ⇒ 空串（不猜） |
| `not_applicable` | 这一栏的行不是"某条写入"（配置行 / 文件清单 / 没有登记前缀的表） ⇒ 编号不适用 |

为什么三档不能折：把 `missing` 显示成 `not_applicable`，"查过了没找到"就变成
"用不着"；把 `not_applicable` 显示成 `missing`，配置行会永远挂着一个假红的缺口。

## 落点

只改读模型（`webui/readers.py` 的注解层）与生成物 `ui/src/types.ts`；
`schema.py` / `store.py` 一个字节都不碰 —— 这是 join，不是磁盘格式变更。

## 边界（这一批刻意定死的东西）

- 反查只扫最近 `readers.LEDGER_EVENT_SCAN_SESSIONS` 段会话，且只认
  `readers.LEDGER_EVENT_SCAN_KINDS` 里的 kind：一次请求一次有界扫描，
  不许整盘扫；
- 只有"事件自己带 `task_id`"才算 `event`：`agent_step` 那一类事件带着工具结果
  （写入的真身）却不带编号，于是它只能落到 `missing` —— 那正是这一格在等
  写侧补 `task_id` 的地方，不许拿"相邻那条 llm_call 的编号"顶上。
- `by_role` 的回退只认角色字段：`task_id` / `path` / `kind` 那些即使非空也不算角色
  （"这一行属于哪一趟"与"这一行是谁写的"是两根轴）。
"""

from __future__ import annotations

import json
import os
import pathlib
import time

from agentflow import schema as S
from agentflow import sessions as SS
from agentflow.store import Store
from agentflow.webui import readers as R

#: 生成的接口声明里那一份字段表（与 `types.ts` 同源）。
FIELDS = R.ts_fields()

TS = "2026-10-21T00:00:00+08:00"


# ====================================================================== 造工作区
def _write_bytes(path: pathlib.Path, text: str) -> None:
    """按字节写一个文本文件（LF 行尾，不受 Windows 的 `\\n` 翻译影响）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _write_json(path: pathlib.Path, doc: object) -> None:
    """写一个 JSON 文件（UTF-8、LF、末尾一个换行）。"""
    _write_bytes(path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


def _write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    """写一个 JSONL 文件（一行一条，键排序，于是同样的输入逐字节同形）。"""
    _write_bytes(path, "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n"
                               for r in rows))


def _write_table(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    """直接落一张 store 表的快照（`{"schema_version": …, "rows": [...]}`）。"""
    _write_json(root / "data" / str(S.TABLES[table]["file"]),
                {"schema_version": S.SCHEMA_VERSION, "rows": rows})


def _append_event(root: pathlib.Path, sid: str, **event: object) -> pathlib.Path:
    """往一段会话里追加一条事件（走 `sessions.append` 这一个写入口）。"""
    path, problem = SS.append(root, dict(event), sid=sid)
    assert problem == "", problem
    assert path is not None
    return path


def _age(path: pathlib.Path, seconds: float) -> None:
    """把一个文件的 mtime 定到某个时刻（`_recent_session_files` 按 mtime 排新旧）。"""
    os.utime(path, (seconds, seconds))


def _evidence_ws(tmp_path: pathlib.Path) -> pathlib.Path:
    """证据面的小工作区：两行 statements（B / V 各一行）+ 一条带编号的写入事件。"""
    root = tmp_path / "ws"
    _write_table(root, "statements", [
        {"stmt_id": "000001", "created_by": "B", "status": "ok", "created_at": TS},
        {"stmt_id": "000002", "created_by": "V", "status": "ok", "created_at": TS},
    ])
    _append_event(root, "s1", kind="agent_step", role="B", task_id="t-000009",
                  shape="table.create", ts=TS,
                  detail="table.create 落了 stmt:000001 这一行")
    return root


def _artifacts_ws(tmp_path: pathlib.Path) -> pathlib.Path:
    """产物面的小工作区：两行台账，一行有对应的写入事件、一行没有。"""
    root = tmp_path / "ws"
    _write_jsonl(root / "ARTIFACTS.jsonl", [
        {"at": TS, "path": "out/experiments/e-0001.log", "sha256": "0" * 64,
         "bytes": 10, "producer": "agent-e", "kind": "log", "task_id": "",
         "exit_code": 0, "note": ""},
        {"at": TS, "path": "out/experiments/e-0002.log", "sha256": "1" * 64,
         "bytes": 11, "producer": "agent-e", "kind": "log", "task_id": "",
         "exit_code": 0, "note": ""},
    ])
    _append_event(root, "s1", kind="agent_run_artifact", role="E", task_id="t-000009",
                  path="out/experiments/e-0001.log", ts=TS)
    return root


# ====================================================================== 判据一：证据面
def test_the_evidence_rows_carry_a_role_and_the_run(tmp_path: pathlib.Path) -> None:
    """正控（证据面）：能反查到的那一行给编号，反查不到的那一行留空 + `missing`。"""
    root = _evidence_ws(tmp_path)
    got = R.evidence_chain(root)
    assert got["statements_tri"] == R.TRI_COMPUTED, got
    assert [r["stmt_id"] for r in got["statements"]] == ["000001", "000002"], got["statements"]
    first, second = got["statements"]

    assert first["created_by"] == "B", first
    assert first["by_role"] == "B", first
    # 角色取自哪一格必须公开：这一行走的是回退链的第一格
    assert first["by_role_source"] == "created_by", first
    assert first["by_task_id"] == "t-000009", first
    assert first["by_task_id_tri"] == "event", first

    assert second["created_by"] == "V", second
    assert second["by_role"] == "V", second
    assert second["by_role_source"] == "created_by", second
    assert second["by_task_id"] == "", second
    assert second["by_task_id_tri"] == "missing", second

    # 多出来的四格必须同时出现在生成的类型声明里（契约 C 是双向的）。
    # 逐键相等这一条不适用于这一栏：夹具写的是两行"只有主键 + 谁写的"的最小行，
    # `schema.Statement` 的其余字段没有值可写（`store.rows` 不补默认值）。
    # 这里钉的是契约 C 真正问的两件事：后端给的键都在声明里、四格两边都在。
    for row in got["statements"]:
        assert set(row) <= set(FIELDS["StatementRow"]), (
            sorted(set(row) - set(FIELDS["StatementRow"])))
        for key in ("by_role", "by_role_source", "by_task_id", "by_task_id_tri"):
            assert key in FIELDS["StatementRow"], key
            assert key in row, (key, sorted(row))


# ====================================================================== 判据二：产物面
def test_the_artifact_ledger_rows_carry_the_run_that_recorded_them(
        tmp_path: pathlib.Path) -> None:
    """正控（产物面）：台账行按 `path` 反查，能查到的那一行带编号。"""
    root = _artifacts_ws(tmp_path)
    got = R.artifacts_face(root)
    assert got["ledger_tri"] == R.TRI_COMPUTED, got
    rows = {str(r["path"]): r for r in got["ledger"]}
    assert len(rows) == 2, rows

    one = rows["out/experiments/e-0001.log"]
    assert one["by_task_id"] == "t-000009", one
    assert one["by_task_id_tri"] == "event", one
    # 台账行没有 created_by ⇒ 回退到 producer。这一条就是"产物面不再整面空角色"的
    # 回归钉：改回"只认 created_by"时它会当场红。
    assert one["by_role"] == one["producer"] == "agent-e", one
    assert one["by_role_source"] == "producer", one

    two = rows["out/experiments/e-0002.log"]
    assert two["by_task_id"] == "", two
    # 这一行的写侧没记 `task_id`，按路径反查也没有命中 ⇒ 它是「这一档没有归属」，
    # 不是 `missing`（`missing` 读起来像"该有却没有"）。
    assert two["by_task_id_tri"] == "not_recorded", two
    assert two["by_role_source"] == "producer", two

    # 反真空（2026-11-24 真机 lp-ball-22）：台账行自己带 `task_id` 时必须采用它，
    # 不能因为"按路径反查没命中"就报 missing。真机 60 行里 40 行属于这一档。
    own = root / "ARTIFACTS.jsonl"
    rows_on_disk = [json.loads(ln) for ln in own.read_text(encoding="utf-8").splitlines()
                    if ln.strip()]
    rows_on_disk.append({"at": TS, "path": "out/experiments/e-0003.log", "sha256": "2" * 64,
                         "bytes": 12, "producer": "agent-e", "kind": "log",
                         "task_id": "t-000042", "exit_code": 0, "note": ""})
    own.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows_on_disk),
                   encoding="utf-8")
    got2 = R.artifacts_face(root)
    three = {str(r["path"]): r for r in got2["ledger"]}["out/experiments/e-0003.log"]
    assert three["by_task_id"] == "t-000042", three
    assert three["by_task_id_tri"] == "row", three
    # 对账栏同路径也拿到同一个归属（两栏不许各说各的）。
    verify3 = {str(r["path"]): r for r in got2["ledger_verify"]}[
        "out/experiments/e-0003.log"]
    assert verify3["by_task_id"] == "t-000042", verify3
    assert verify3["by_task_id_tri"] == "row", verify3

    for row in got["ledger"]:
        # `ArtifactRow` 里有一格在声明上就是可选的（`webui/readers.py` 的
        # `("kind_unknown?", "boolean")`，B2d 2026-11-22：老行没有这一格是事实，
        # 读模型刻意不补，补了就读不出 `legacy` 与 `unknown` 的分别）。
        # 逐键相等会把"声明为可选、实测按设计缺席"判成缺字段 —— 双向断言改成：
        # 声明的必填键一个不许少、多一个未声明的键也不许，可选键可有可无。
        declared = set(FIELDS["ArtifactRow"])
        optional = {"kind_unknown"}
        assert set(row) <= declared, sorted(set(row) - declared)
        assert declared - optional <= set(row), sorted(declared - optional - set(row))
    # 台账核对那一栏也按同一个口令反查（同一行不该在两栏里有两种归属）
    verify = {str(r["path"]): r for r in got["ledger_verify"]}
    assert verify["out/experiments/e-0001.log"]["by_task_id"] == "t-000009", verify


# ====================================================================== 判据三：验收面
def test_the_acceptance_rows_carry_a_role_slot_and_say_the_number_does_not_apply(
        tmp_path: pathlib.Path) -> None:
    """正控（验收面）：它的行不是"某条写入" ⇒ 至少带 `by_role`，编号写"不适用"。"""
    from agentflow.reviewaccept import CRITERIA

    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True, exist_ok=True)
    Store(root).init()
    got = R.acceptance_face(root, project_dir=str(root))
    rows = got["rows"]
    assert [str(r["key"]) for r in rows] == [k for k, _d in CRITERIA], rows
    for row in rows:
        assert set(row) == set(FIELDS["AcceptanceRow"]), sorted(row)
        assert row["by_role"] == "", row
        assert row["by_role_source"] == "", row
        assert row["by_task_id"] == "", row
        assert row["by_task_id_tri"] == "not_applicable", row
    # 值那一格照旧是原样的三档读数（注解层不许改动它）
    assert set(got["criteria"]) == {k for k, _d in CRITERIA}, got["criteria"]
    assert {row["key"]: row["value"] for row in rows} == got["criteria"], rows


# ====================================================================== 判据四：负控
def test_a_number_that_matches_no_row_is_never_pasted_on_to_another_row(
        tmp_path: pathlib.Path) -> None:
    """负控（不许编）：事件里的编号对不上任何一行 ⇒ 那一行照样是空串 + `missing`。

    三条一起钉：

    1. 事件说的是 `stmt:000777`（台账里没有这一行）⇒ 它的编号不许贴到别的行上；
    2. 事件说的是 `stmt:0000012`（比 000001 长一位）⇒ 也不许因为"前缀相同"就贴上去；
    3. 两行的 `by_task_id` 集合必须只有空串。
    """
    root = tmp_path / "ws"
    _write_table(root, "statements", [
        {"stmt_id": "000001", "created_by": "B", "created_at": TS},
        {"stmt_id": "000002", "created_by": "V", "created_at": TS},
    ])
    _append_event(root, "s1", kind="agent_step", role="B", task_id="t-000099", ts=TS,
                  detail="讨论 stmt:000777 这一条（它不在台账里）")
    _append_event(root, "s1", kind="agent_step", role="V", task_id="t-000098", ts=TS,
                  detail="把 stmt:0000012 也读了一遍（那是另一个编号）")

    got = R.evidence_chain(root)
    rows = got["statements"]
    assert len(rows) == 2, rows
    ids = {str(r["by_task_id"]) for r in rows}
    assert ids == {""}, ids
    for bad in ("t-000099", "t-000098"):
        assert all(bad not in str(r["by_task_id"]) for r in rows), (bad, rows)
    assert {str(r["by_task_id_tri"]) for r in rows} == {"missing"}, rows


# ====================================================================== 判据五：有界
def test_the_reverse_lookup_only_scans_the_recent_sessions(tmp_path: pathlib.Path) -> None:
    """负控（有界）：扫描窗口只有 `LEDGER_EVENT_SCAN_SESSIONS` 段，多出多少段都不多看。

    三件事一起钉：

    1. 窗口常量被尊重：盘上有 `N + 3` 段会话时，真正被打开的文件恰好 `N` 个；
    2. 窗口之外那条写入事件不被采用（`missing`，不是"扫不到就当没有"的静默成功）；
    3. 再多塞几段更老的会话，读数一格不动 —— 结果不随 sid 总数变。
    """
    n = int(R.LEDGER_EVENT_SCAN_SESSIONS)
    assert n >= 1, n
    assert (R.LEDGER_TASK_TRI_EVENT, R.LEDGER_TASK_TRI_MISSING) == ("event", "missing")
    assert R.TRI_NOT_APPLICABLE == "not_applicable"

    total = n + 3
    root = tmp_path / "ws"
    _write_table(root, "statements", [
        {"stmt_id": "000001", "created_by": "B", "created_at": TS},
        {"stmt_id": "000002", "created_by": "V", "created_at": TS},
    ])
    sids = [f"s{i:02d}" for i in range(total)]
    for i, sid in enumerate(sids):
        _append_event(root, sid, kind="agent_note", role="B", ts=TS,
                      text=f"第 {i} 段会话的噪声事件")
    # 最老的那一段带着 000002 的写入事件：它在窗口之外
    _append_event(root, sids[0], kind="agent_step", role="V", task_id="t-000098", ts=TS,
                  detail="落了 stmt:000002")
    # 最新的一段带着 000001 的写入事件：它在窗口之内
    _append_event(root, sids[-1], kind="agent_step", role="B", task_id="t-000009", ts=TS,
                  detail="落了 stmt:000001")
    # mtime 必须最后一步定死：`sessions.append` 每追一条都会把 mtime 刷成"现在"，
    # 边写边定会让"最老的那一段"变成最新的那一段（窗口就名存实亡了）。
    for i, sid in enumerate(sids):
        _age(SS.session_path(root, sid), 1_600_000_000 + i)

    started = time.monotonic()
    got = R.evidence_chain(root)
    elapsed = time.monotonic() - started
    rows = {str(r["stmt_id"]): r for r in got["statements"]}
    assert rows["000001"]["by_task_id"] == "t-000009", rows["000001"]
    assert rows["000001"]["by_task_id_tri"] == "event", rows["000001"]
    assert rows["000002"]["by_task_id"] == "", rows["000002"]
    assert rows["000002"]["by_task_id_tri"] == "missing", rows["000002"]

    # 1. 窗口常量被尊重：盘上 total 段，真正被取用的恰好 n 段、且是最新的那 n 段
    files = R._recent_session_files(root)
    assert len(files) == n, [p.name for p in files]
    assert [p.stem for p in files] == sids[::-1][:n], files

    # 3. 再多塞几段更老的会话：窗口没变 ⇒ 读数一格不动
    before = {k: str(v["by_task_id"]) for k, v in rows.items()}
    for i in range(5):
        path = _append_event(root, f"old{i:02d}", kind="agent_note", role="V", ts=TS,
                             text="更老的一段会话")
        _age(path, 1_500_000_000 + i)
    after = {str(r["stmt_id"]): str(r["by_task_id"])
             for r in R.evidence_chain(root)["statements"]}
    assert after == before, (before, after)
    # 一条宽松的墙钟界：它只证明"没有整盘扫"，不冒充性能判据
    assert elapsed < 30.0, elapsed


# ====================================================================== 判据六：角色回退
def test_the_role_falls_back_in_order_and_says_which_field_it_came_from(
        tmp_path: pathlib.Path) -> None:
    """正控（有序回退）＋负控（全空不编）：`by_role` 走 `LEDGER_ROLE_FIELDS`，来源公开。

    这一条钉四件事：

    1. 那六格的有序回退每一档都取得到，而 `by_role_source` 说的是真的那一格
       （`created_by` / `role` / `producer` / `sender` / `verifier`）；
    2. 优先级是"先到先得"，不是"哪个更像角色"：一行同时有 `created_by` 与 `role` 时
       取 `created_by`；
    3. 负控（不许编）：六个角色字段全空 ⇒ `by_role=""`、`by_role_source=""`
       （页面显示"（未记录角色）"），不退到 `task_id` / `path` / `kind` 这类
       非角色字段 —— "这一行属于哪一趟"与"这一行是谁写的"是两根轴；
    4. 声明同步：`by_role` / `by_role_source` 在那 14 个行接口的声明里都真的有。
    """
    from agentflow import manuscripts as MS
    from agentflow import verifications as V

    root = tmp_path / "ws"
    # 第一档 created_by / 优先级 / 第三档负控：statements 三行
    _write_table(root, "statements", [
        {"stmt_id": "000001", "created_by": "B", "created_at": TS},
        {"stmt_id": "000002", "created_by": "B", "role": "X", "created_at": TS},
        {"stmt_id": "000003", "created_at": TS},
    ])
    # 第二档 role；以及负控二：只有 task_id、一个角色字段都没有
    _write_table(root, "tasks", [
        {"task_id": "t-000001", "role": "M", "status": "done"},
        {"task_id": "t-000002", "status": "done"},
    ])
    # 第三档 producer（台账行没有 created_by，这一档就是产物面不再整面空角色的原因）
    _write_jsonl(root / "ARTIFACTS.jsonl", [
        {"at": TS, "path": "out/x.log", "sha256": "0" * 64, "bytes": 1,
         "producer": "agent-e", "kind": "log", "task_id": "", "exit_code": 0, "note": ""},
    ])
    # 第四档 sender（走 manuscripts.write 这一个写入口）
    MS.write(root, sender="M", recipient="E", summary="夹具：回退到 sender",
             body="夹具正文：这一条交接是判据输入。", task_id="t-000001", sid="s1")
    # 第五档 verifier（走 verifications.record_verification 这一个写入口）
    V.record_verification(root, statement_id="0001", proof_text="夹具证明正文",
                          verdict={"verdict": "成立"}, verifier="V", secretary_judge={"checked": True, "axis": "clean", "decision": "没问题", "reason": "夹具：秘书判 clean"})

    ev = R.evidence_chain(root)
    st = {str(r["stmt_id"]): r for r in ev["statements"]}
    assert (st["000001"]["by_role"], st["000001"]["by_role_source"]) == ("B", "created_by")
    # 2. 优先级：两格都有时取回退链里靠前的那一格
    assert (st["000002"]["by_role"], st["000002"]["by_role_source"]) == ("B", "created_by")
    # 3. 负控：六格全空 ⇒ 两格都空
    assert (st["000003"]["by_role"], st["000003"]["by_role_source"]) == ("", "")
    ver = ev["verifications"]
    assert ver, "夹具没造出验证台账那一行"
    assert (ver[0]["by_role"], ver[0]["by_role_source"]) == ("V", "verifier"), ver[0]

    art = R.artifacts_face(root)
    tasks = {str(r["task_id"]): r for r in art["tasks"]}
    assert (tasks["t-000001"]["by_role"],
            tasks["t-000001"]["by_role_source"]) == ("M", "role"), tasks["t-000001"]
    # 负控二：行里有 task_id 但没有一个角色字段 ⇒ 不许拿 task_id 顶成角色
    assert (tasks["t-000002"]["by_role"],
            tasks["t-000002"]["by_role_source"]) == ("", ""), tasks["t-000002"]
    led = art["ledger"][0]
    assert (led["by_role"], led["by_role_source"]) == ("agent-e", "producer"), led
    hand = art["handoffs"][0]
    assert (hand["by_role"], hand["by_role_source"]) == ("M", "sender"), hand

    # 4. 声明同步（生成的类型声明里那 14 个行接口都要有这两格）
    for name in ("StatementRow", "ReviewFindingRow", "RelationRow", "ConjectureRow",
                 "ExperimentRow", "VerificationRow", "ArtifactRow", "LedgerVerifyRow",
                 "HandoffRow", "SecretaryDecision", "AcceptanceCheck", "TaskRow",
                 "RunProduct", "AcceptanceRow"):
        assert "by_role" in FIELDS[name], name
        assert "by_role_source" in FIELDS[name], name
    assert R.LEDGER_ROLE_FIELDS == ("created_by", "role", "producer", "sender",
                                    "verifier", "author"), R.LEDGER_ROLE_FIELDS
