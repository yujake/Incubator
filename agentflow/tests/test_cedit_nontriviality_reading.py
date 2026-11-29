# -*- coding: utf-8 -*-
"""判据：`ledger.expand` 的节点带逐证明路径的非平凡度档位（两条，结构性）。

业主口径（2026-11-27，逐字）：「C 的自主分析主要依赖它自己操作的、对指定命题号上下按
指定深度展开引用和依赖关系的工具，只要看那个工具是否已经有非平凡度读数」；
「C 能读台账，就应该能读到逐命题逐证明路径的非平凡度档位」。

## 补的是什么（不是"再教一遍"）

档位有公开读口（`secretary_tier_ledger.nontriviality_rows` / `nontriviality_of`，读的是
`out/secretary/nontriviality.jsonl`），但 C 的工具面上没有一格把它露出来：
`ledger.expand` 的节点读数只有 `grade`（证据等级），不是非平凡度档。于是 C 写
"为什么接受这一处高难度证明"时手上没有读数可引。这一笔只做一件事：把那一格露出来，
形状是逐 `(stmt_id, path_group)` 的（业主：非平凡度跟随路径而不跟随稿）。

## 两条判据（到此为止，别再加）

| 条 | 钉什么 |
|---|---|
| i | 逐路径：同一命题两条路径 ⇒ `nontriviality.paths` 分别读出两个 `path_group` 的档位（不许折成一档） |
| j | 三态不折平：台账读不到 ⇒ `checked=False` + `why`（不许出现 `level`，也不许折成"低档"） |

"理由写得好不好"不在本文件里 —— 那是提示词激励（`specs/c.py` 的 policy 与
`agent_skills.py` 的 C 手册），按业主 2026-11-27 口径不配判据。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import ledgerindex as LI
from agentflow import secretary_tier_ledger as TL

#: 判据夹具里那条命题（`from_rows` 只读这几格，不需要整个 store）。
STMT = "000001"
FULL = "若序列有界且单调，则它收敛。"


def _workspace(tmp_path: pathlib.Path, name: str = "ws") -> pathlib.Path:
    ws = tmp_path / name
    (ws / "out" / "secretary").mkdir(parents=True)
    return ws


def _rows() -> list[dict]:
    return [{"stmt_id": STMT, "kind": "theorem", "status": "active",
             "label": "判据夹具：单调有界收敛", "statement_full": FULL,
             "proof_text": "Proof. 直接由定义得到。"}]


def _node(ws: pathlib.Path) -> dict:
    """从两行 `statements` 现建索引，取那一个节点的读数（与 `ledger.expand` 同一条路）。"""
    idx = LI.LedgerIndex.from_rows(_rows(), [], root=str(ws))
    tree = idx.expand(f"stmt:{STMT}", 1)
    assert tree["checked"], tree
    got = [n for n in tree["nodes"] if n["stmt_id"] == STMT]
    assert got, tree["nodes"]
    return got[0]


# ============================================================ i 逐路径


def test_i_the_tier_is_per_proof_path_not_per_statement(tmp_path: pathlib.Path) -> None:
    """i：同一命题的两条证明路径 ⇒ 两个 `path_group` 的档位分别读得出来。

    夹具走的是写侧唯一的实现（`append_nontriviality`）：路径 1 记 T4、路径 2 记 T2。
    如果读数被折成"每命题一档"（例如取 min 或取最后一行），`paths` 里就只剩一个键，
    这一条立刻红 —— 那正是"档位身份是 `(stmt_id, path_group)`"这句话的可核形态。
    """
    ws = _workspace(tmp_path)
    TL.append_nontriviality(ws, statement_full=FULL, level=4, stmt_id=STMT,
                            path_group=1, basis="判据夹具：路径 1 难", role="B")
    TL.append_nontriviality(ws, statement_full=FULL, level=2, stmt_id=STMT,
                            path_group=2, basis="判据夹具：路径 2 不难", role="B")

    node = _node(ws)
    got = node["nontriviality"]
    assert got["checked"] is True, got
    assert sorted(got["paths"]) == ["1", "2"], got["paths"]
    assert got["paths"]["1"]["level"] == 4, got["paths"]
    assert got["paths"]["2"]["level"] == 2, got["paths"]
    # 两条路径的档位真的是两个不同的值（否则"逐路径"这句话没有内容）
    assert got["paths"]["1"]["level"] != got["paths"]["2"]["level"], got["paths"]
    # 折叠出来的"命题级最小值"不许冒充路径级读数：节点上不许出现单个 `level`
    assert "level" not in got, got

    # `ledger.resolve` 的候选也带同一格（同一个读口，同一个形状）
    cand = LI.LedgerIndex.from_rows(_rows(), [], root=str(ws)).resolve(STMT)
    assert cand["checked"], cand
    one = cand["candidates"][0]["nontriviality"]
    assert sorted(one["paths"]) == ["1", "2"], one


# ============================================================ j 三态


def test_j_an_unreadable_ledger_is_checked_false_and_never_a_level(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """j：台账读不到 ⇒ `checked=False` + `why`，一格 `level` 都不许出现。

    三档分开喂（三态纪律：没查成 ≠ 查过了没有 ≠ 查到了低档）。三档各用一个独立的
    工作区：`ledger.expand` 同一问第二次只交增量（`already_known`），复用一个根会把
    "这一趟没新增节点"读成"读数没了"。

    ① 台账文件不在（读成了、这条命题还没有档位行）⇒ `paths` 空、没有任何 `level`；
    ② 台账读不成（盘上那份字节不是 UTF-8）⇒ `checked=False` + `why`；
    ③ 读口抛异常 ⇒ 同样 `checked=False` + `why`（不许静默折成空表）。
    """
    # ① 文件不在
    node = _node(_workspace(tmp_path, "ws-empty"))
    got = node["nontriviality"]
    assert got["checked"] is True, got
    assert got["paths"] == {}, got
    assert got["why"], "「还没有档位行」必须给一句为什么（不许留白）"

    # ② 盘上那份读不成（不是 UTF-8）⇒ 读不到
    ws_bad = _workspace(tmp_path, "ws-bad")
    TL.nontriviality_path(ws_bad).write_bytes(b"\xff\xfe\x00\x00not-utf8")
    node2 = _node(ws_bad)
    bad = node2["nontriviality"]
    assert bad["checked"] is False, bad
    assert bad["why"], bad
    assert bad["paths"] == {}, bad

    # ③ 读口抛异常
    def _boom(*_a, **_k):
        raise RuntimeError("判据探针：读口炸了")

    monkeypatch.setattr(TL, "nontriviality_rows", _boom, raising=True)
    node3 = _node(_workspace(tmp_path, "ws-boom"))
    boom = node3["nontriviality"]
    assert boom["checked"] is False, boom
    assert "读口" in boom["why"] or "炸了" in boom["why"], boom
    assert boom["paths"] == {}, boom
