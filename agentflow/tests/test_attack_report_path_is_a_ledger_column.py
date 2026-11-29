# -*- coding: utf-8 -*-
"""A-0c-1（CONTRACT-ATTACKPATH）：F 的攻坚台账在台账里要有回指列。

## 缺口（真机读数，2026-11-22）

`attack_plans` 没有 `report_path` 列，而 F 的攻坚稿落在盘上
（`work/F/attack-<plan_id>.md`；2026-11-22 之前的落点是 `reports/attack-*.md`）。
于是 `manuscriptretire` / `refvocab` 这些「按文件问台账」的读数都回指不到它 ——
文件在盘上、台账里没有。这一族文件此前唯一能被读到的地方是 `history[*].report_path`
（每一轮一行），而「这条计划名下的稿在哪」是计划级的事实，不是某一轮的增量。

真机不匹配的两个方向都有（本路取证，`projects/**` 只读）：
`lp-ball-6` 7 行 / 8 文件（多出来的那份没有任何行指向它）、
`dct-min2-20261010` 18 行 / 11 文件（7 条计划一轮都没落稿）。
⇒ 「按 `<plan_id>` 拼文件名反推」在两个方向上都会骗人，所以老行一律 `None`（不猜）。

## 判据（本文件）

- a：真跑一轮 ⇒ 行上 `report_path` 非空、与盘上那份文件一致、且逐字等于写侧当场
  算出来的那个路径（不是测试自己拼的）；
- a′（老行，不猜）：行上没有这一格 ⇒ 读成 `None`，读侧如实说「行上没有记稿路径」，
  不因为盘上有 `attack-<plan_id>.md` 就反推它存在；
- b：只有文件、没有台账行 ⇒ 逐字「只有文件没有台账行」（不是静默的"不在册"）；
- b′（三态）：台账读不出来 ⇒ `checked=False`，不折成「没有台账行」；
- c（反真空）：把写侧落列那一笔摘掉 ⇒ a 必红（文件仍在盘上，行上仍是 `None`）。

## 为什么不抬 `SCHEMA_VERSION`

与 `Literature.pages` / `experiments` 的 `method` 两条先例同一档（那两条各有一份判据
专门钉住这个理由）：加的是带默认值的可空列，`row_from_dict` 按
`__dataclass_fields__` 过滤后缺的键交给默认值 ⇒ 老行照样读得进来，不需要迁移、
也没有"旧数据按新语义解释"的风险。抬版本号的代价是 `store._check_version` 的读期
fail-closed（`F-7`）会让每一份 `schema_version=2` 的 `data/*.json` 整份拒读 ——
那是把一个「加一格」变成「所有存量工作区都要先迁移」，而迁移入口（`store.py` /
`cli.py`）不在本路的改动面里。
"""
from __future__ import annotations

import json
from pathlib import Path

from agentflow import manuscriptretire as MR
from agentflow import refvocab as RV
from agentflow import schema as S
from agentflow.agent_f import AgentF
from agentflow.agent_f.core import _Core
from agentflow.store import Store

#: 夹具子目标（`create_plan` 要求 `testable`：一条不能一句话判定的子目标不是子目标）。
#: owner 必须是 `F`：只有"F 自己推"那一档才会进 `_apply_round` —— 也就是唯一
#: 写攻坚台账的那一条路（别的 owner 那一轮只记 `no_change`，盘上一个字节都不写）。
_SUBGOALS = [{"sid": "s1", "text": "判定这条难题", "owner": "F",
              "testable": "判据夹具：这一步做完能一句话判它成立或不成立"}]

#: 一轮成形的 `reduction`（1 条可判定的新子目标；不引 id ⇒ 不会被 R-03 拒收）。
_REPLY = json.dumps({
    "product": "reduction", "strategy": "归约", "why_strategy": "先缩小到单参数族",
    "new_subgoals": [{"goal": "证 m=3 那一族的存在性", "testable": "枚举 n≤12"}],
    "reason": "原命题含两个自由参数",
}, ensure_ascii=False)


class _FakeLLM:
    """最小模型缝（`judge.judge_json` 的调用约定）：每次调用取一条剧本。"""

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls = 0

    def complete(self, prompt: str) -> str:  # noqa: ARG002 - 契约要求的形参
        self.calls += 1
        if not self.replies:
            raise AssertionError("模型被调用的次数比剧本多")
        return self.replies.pop(0)


def _f(store: Store, llm=None, **cfg) -> AgentF:
    return AgentF(store, config={"workspace_root": str(store.root), **cfg}, llm=llm)


def _only_row(store: Store) -> dict:
    rows = [dict(r) for r in store.rows("attack_plans")]
    assert len(rows) == 1, rows
    return rows[0]


def _create(store: Store) -> tuple[AgentF, str]:
    agent = _f(store)
    pid = agent.create_plan("难题", "PK-ATTACKPATH", subgoals=_SUBGOALS)["plan_id"]
    return agent, pid


def _run_one_round(store: Store) -> tuple[AgentF, str, dict]:
    """立一条计划、真跑一轮 F 自己的推理（会写攻坚台账）⇒ `(agent, plan_id, row)`。"""
    agent = _f(store, llm=_FakeLLM(_REPLY))
    pid = agent.create_plan("难题", "PK-ATTACKPATH", subgoals=_SUBGOALS)["plan_id"]
    out = agent.step(pid)
    row = _only_row(store)
    # 反真空的前置：这一轮确实落了稿（否则 a 的断言会以"没写"为理由假绿）。
    assert (Path(store.root) / agent.report_path(row)).is_file(), out
    return agent, pid, row



# ------------------------------------------------------------------ a：写侧落列

def test_a_the_round_records_the_report_path_on_the_plan_row(store: Store):
    """a：真跑一轮 ⇒ 行上 `report_path` 非空、与盘上那份一致、且等于写侧算的那个。"""
    agent, pid, row = _run_one_round(store)
    rel = str(row.get("report_path") or "")
    assert rel, f"这一轮落了稿，行上却没有 `report_path`：history 尾={row.get('history', [])[-1:]}"
    assert (Path(store.root) / rel).is_file(), f"行上记的是 {rel!r}，而盘上没有这一份（假地址）"
    # 逐字等于写侧当场算的那个路径 —— 不是测试按 `<plan_id>` 拼的
    assert rel == agent.report_path(row), (rel, agent.report_path(row))
    # 同一事实两处一致：行级（计划名下那份稿）与 history 那一轮（这一轮写了什么）
    assert str(row["history"][-1].get("report_path") or "") == rel, row["history"][-1]
    # 这一份确实属于「这一族」—— 认族靠目录 + 名字，判据 b/b′ 的前提
    assert RV.attack_plan_id_of(rel) == pid, (rel, pid)
    read = RV.attack_ledger_reading(rel, root=store.root)
    assert read["state"] == RV.STATE_OK, read
    assert read["found"] is True and read["plan_id"] == pid, read



def test_a_prime_an_old_row_is_none_and_the_reader_does_not_guess(store: Store):
    """a′（老行）：行上没有这一格 ⇒ `None`，读侧说「行上没有记稿路径」，不反推。"""
    agent, pid = _create(store)          # 只立项、不推进 ⇒ 行上不该有稿
    raw = _only_row(store)
    # 1) 「没有这一格」这一档：2026-11-22 之前写下的行逐字就是这个形状
    old = S.row_from_dict("attack_plans", {k: v for k, v in raw.items() if k != "report_path"})
    assert old.report_path is None, (
        "老行读出来必须是 None（没有记过），不是空串（记过、只是没落稿）"
        "—— 两种形态在盘上同形之后就再也分不开了")
    # 2) 新行的默认值同样是 None（立项那一刻还没有稿，这是如实）
    assert raw.get("report_path") is None, raw
    # 3) 读侧不许按计划号反推一个文件名出来
    by_pid = RV.attack_ledger_reading(plan_id=pid, root=store.root)
    assert by_pid["state"] == RV.STATE_MISSING, by_pid
    assert "report_path" in by_pid["why"] and "不猜" in by_pid["why"], by_pid["why"]
    assert by_pid["row_path"] == "" and by_pid["on_disk"] == "", by_pid
    # 4) 盘上真有那一份、行上仍然没有 ⇒ 逐字「只有文件没有台账行」（不是 ok）
    rel = f"{agent.REPORT_DIR}/attack-{pid}.md"
    (Path(store.root) / rel).parent.mkdir(parents=True, exist_ok=True)
    (Path(store.root) / rel).write_text("# 攻坚台账（夹具）\n", encoding="utf-8")
    read = RV.attack_ledger_reading(rel, root=store.root)
    assert read["state"] == RV.STATE_MISSING, read
    assert "只有文件没有台账行" in read["why"], read["why"]


# ------------------------------------------------------------------ b：只有文件没有行

def test_b_manuscriptretire_names_a_file_without_a_ledger_row(store: Store):
    """b：只有文件、没有台账行 ⇒ `manuscriptretire` 逐字「只有文件没有台账行」。"""
    agent, pid = _create(store)
    rel = f"{agent.REPORT_DIR}/attack-{pid}.md"
    (Path(store.root) / rel).parent.mkdir(parents=True, exist_ok=True)
    (Path(store.root) / rel).write_text("# 攻坚台账（夹具）\n", encoding="utf-8")
    got = MR.attack_ledger_of(store, rel=rel)
    assert got["checked"] is True, got
    assert got["found"] is False, got
    assert "只有文件没有台账行" in got["why"], got
    # 行上才是权威：把回指补上之后，同一句问法必须变成"认了"
    with store.tx("attack_plans", actor="agent-F", note="fixture:report_path") as tx:
        fresh = next(dict(r) for r in tx.rows("attack_plans")
                     if str(r.get("plan_id")) == pid)
        fresh["report_path"] = rel
        tx.upsert("attack_plans", S.row_from_dict("attack_plans", fresh).to_dict(),
                  note="fixture:report_path")
    after = MR.attack_ledger_of(store, rel=rel)
    assert after["checked"] is True and after["found"] is True, after
    assert after["plan_id"] == pid, after


def test_b_prime_an_unreadable_ledger_is_not_an_empty_one(store: Store):
    """b′（三态）：`attack_plans` 读不出来 ⇒ `checked=False`，不折成「没有台账行」。"""
    got = MR.attack_ledger_of(_Broken(store.root), rel="work/F/attack-000001.md")
    assert got["checked"] is False, got
    assert "没有台账行" not in got["why"], got
    assert "没查成" in got["why"], got


# ------------------------------------------------------------------ e：别的写口不许抹掉它

def test_e_abandon_keeps_the_recorded_report_path(store: Store):
    """弃掉计划不许把已经记下的回指抹掉（`_write_plan(base=…)` 的增量合并那一格）。

    为什么单列：`abandon_plan` 是计划行的第二个写口。它读-改-写走的是同一套
    `_write_plan(base=…)`，若合并把没动过的那一格写成空，"盘上有稿、台账里又没了"
    就会在放弃那一刻复现 —— 而放弃恰恰是最需要保留过程证据的那一步。
    """
    agent, pid, row = _run_one_round(store)
    rel = str(row["report_path"])
    got = agent.abandon_plan(pid, reason="不再需要", basis="夹具：这条计划不再需要")
    assert got["ok"] is True, got
    after = _only_row(store)
    assert after["status"] == "abandoned", after
    assert after.get("report_path") == rel, (after.get("report_path"), rel)
    assert (Path(store.root) / rel).is_file(), rel


# ------------------------------------------------------------------ d：两份口径不许漂开

def test_d_the_reader_dirs_and_the_writer_dir_cannot_drift():
    """写侧的落点与读侧认的目录必须是同一份，且 `refvocab` 回引的是同一份实现。

    为什么单列一条：`ATTACK_LEDGER_DIRS` 是读侧"认哪一族"的唯一登记，`REPORT_DIR` 是
    写侧"落在哪"的唯一登记。两者漂开时两边都自洽 —— 写侧照写、读侧照读，
    只是盘上那份稿"谁也读不到"，而没有任何地方会报错（本仓反复踩的那一类）。
    """
    from agentflow import attackledger as AL

    assert AL.ATTACK_LEDGER_DIRS[0] == AgentF.REPORT_DIR, (
        f"读侧认 {AL.ATTACK_LEDGER_DIRS[0]!r}，写侧落 {AgentF.REPORT_DIR!r}")
    # 历史落点仍在认（只读兼容）：老盘上的 `reports/attack-*.md` 不许被判成"不是这一族"
    assert "reports" in AL.ATTACK_LEDGER_DIRS, AL.ATTACK_LEDGER_DIRS
    # `refvocab` 的索引认这一族 = 它回引的就是同一份实现（不是第二个真身）
    assert RV.attack_plan_id_of is AL.attack_plan_id_of
    assert RV.attack_ledger_reading is AL.attack_ledger_reading
    assert RV.attack_ledger_verdict is AL.attack_ledger_verdict


# ------------------------------------------------------------------ c：反真空

def test_c_anti_vacuum_stripping_the_write_side_makes_a_red(store: Store, monkeypatch):
    """c（反真空）：把写侧落列那一笔摘掉 ⇒ 文件照旧在盘上，而 a 的断言必红。

    做法：在持久化边界（`_Core._write_plan`）把 `report_path` 从要写回的那一行里
    摘掉 —— 等价于"写侧没落这一列"，而盘上那份文件仍然真被写出来。于是「a 通过」
    只可能来自那一列本身，不可能来自"文件在盘上"或"名字对得上"。
    """
    real = _Core._write_plan

    def stripped(self, row, **kw):  # noqa: ANN001 - 夹具替身，签名与真身一致
        return real(self, {k: v for k, v in dict(row).items() if k != "report_path"}, **kw)

    monkeypatch.setattr(_Core, "_write_plan", stripped)
    agent, pid, row = _run_one_round(store)
    # 文件真落了（这是"摘掉写侧那一列"，不是"摘掉整轮"的证据）
    rel = agent.report_path(row)
    assert (Path(store.root) / rel).is_file(), rel
    # 而 a 的那一条断言现在不成立
    assert row.get("report_path") is None, (
        f"反真空失败：写侧被摘掉之后行上仍是 {row.get('report_path')!r} ⇒ "
        "这条判据不是靠那一列绿的")
    assert RV.attack_ledger_reading(plan_id=pid, root=store.root)["state"] == RV.STATE_MISSING


class _Broken:
    """一个读 `attack_plans` 必炸的 store 替身（三态里的"没查成"）。"""

    def __init__(self, root) -> None:
        self.root = root

    def rows(self, table: str) -> list:
        raise RuntimeError("夹具：台账读不出来")
