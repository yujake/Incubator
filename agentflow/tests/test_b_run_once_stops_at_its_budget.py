"""⑤ 判据（COLLAB-B-BUDGET）：B 的 `run_once` 到点停在安全点、已完成的产物不丢、
续跑幂等、工具执行期可读。

施工单要的五条（a–e）逐条对应下面的五个用例名：

- a 预算到点 ⇒ `run_once` 返回 `stopped_budget`，且已完成部分逐条落库（不丢）；
- b 续跑：第二次调用从上次停处继续，最终结果与"一次跑完"逐条相同（幂等）；
- c 进度事件：长调用期间至少每 N 秒一条，且带已用量/剩余预算（并写进停滞判据读的那条轨迹）；
- d 反真空：把预算检查摘掉 ⇒ a 必红（不是"看起来停了"，是"检查真的在起作用"）；
- e 负控：小文献（1 秒内跑完）不受影响，读数不出现 `stopped_budget`。

## 为什么用假钟（不睡）

R5：本机 `time.sleep(0.06)` 实测早醒到 0.047s ⇒ 毫秒级的截止会被早醒绕过，假红与假绿
两个方向都会出现。所以这里的"时间"由一个假钟推（`_Clock`），模型客户端每调一次就把钟
往前拨 `per_call` 秒 —— 判据判的是"检查点在不在、看不看钟"，不是"睡够了没有"。
"""

from __future__ import annotations

import json
import re

import pytest

from agentflow import conceptrows as CR
from agentflow import conductor as COND
from agentflow import extractbudget as EB
from agentflow import sessions as SS
from agentflow.agent_b import AgentB
from agentflow.extract import DocumentText
from agentflow.llm import LLMExtractor

from conftest import add_literature

LIT = "000000"

#: 每一页的填充（把一页撑到"两块装不下、一块装得下"：`LLMExtractor` 的
#: `chunk_chars` 下限是 1000，一页 ≈615 字 ⇒ 一块正好一页；两块 ≈1230 字装不下）。
_FILL = "".join(f"第{k}句填充文本，用来让这一页占满一个抽取块。" for k in range(26))


def _quote(page: int) -> str:
    """第 `page` 页那句逐字引文（关系的 `quote` 必须能在原文里找到）。"""
    return f"第 {page} 页的截面 volume 与中心截面有关。"


def _page(page: int) -> str:
    return f"第 {page} 页：本节给出中心截面的一个术语。{_quote(page)}{_FILL}"


def _pages(count: int = 6) -> list[str]:
    return [_page(i) for i in range(1, count + 1)]


class _Clock:
    """假钟：判据把时间推过去，而不是睡过去（R5）。"""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def advance(self, sec: float) -> None:
        self.t += float(sec)


class _Client:
    """一次 `complete` = 一次模型调用：拨钟 `per_call` 秒，回该页的 payload。"""

    def __init__(self, clock: _Clock, *, per_call: float = 60.0) -> None:
        self.clock = clock
        self.per_call = float(per_call)
        self.calls: list[int] = []

    def complete(self, prompt: str) -> str:
        # 页号只从正文区里取：模板自己还举了 `<<<PAGE 3>>>` / `<<<PAGE 8>>>`
        # 两个例子（R7：看渲染后的那一行，不看想当然的那个位置）。
        got_body = re.search(r"--- BEGIN DOCUMENT ---(.*?)--- END DOCUMENT ---",
                             prompt or "", re.S)
        body = got_body.group(1) if got_body else (prompt or "")
        got = re.search(r"<<<PAGE (\d+)>>>", body)
        page = int(got.group(1)) if got else 0
        self.calls.append(page)
        self.clock.advance(self.per_call)
        return json.dumps(
            {
                "concepts": [
                    # 每页一个独有概念 + 一个跨页重名概念（`section`）：
                    # 重名那一条是"续跑与一次跑完逐条相同"的关键（跨块定义合并）。
                    {"name": f"section-{page}",
                     "definition": f"概念（section-{page}）：第 {page} 页的中心截面术语。",
                     "page": page},
                    {"name": "section",
                     "definition": f"概念（section）：第 {page} 页给出的定义。",
                     "page": page},
                ],
                "relations": [
                    {"concept_names": [f"section-{page}", "section"],
                     "quote": _quote(page),
                     "description": f"第 {page} 页把 section 与 section-{page} 连起来。",
                     "page_range": {"start": page, "end": page}},
                ],
            },
            ensure_ascii=False,
        )


def _workspace(store, pages: list[str]) -> None:
    """盘上放一份可读的文献 + 一条可领的 `literature` 行。"""
    text = "\n".join(pages)
    path = store.library / "paper.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    add_literature(store, LIT, title="Budget probe paper", path="paper.txt",
                   download={"status": "ok", "http_status": 200, "bytes": len(text),
                             "sha256": None, "error": None, "url": "local",
                             "fulltext": "ok"})


def _agent(store, pages: list[str], *, clock: _Clock, client: _Client,
           budget_sec: float, tick_sec: float = 30.0,
           pages_window: int = 0) -> AgentB:
    """一个真的 `AgentB`：真抽取器（`LLMExtractor`）+ 假钟 + 假模型客户端。"""
    extractor = LLMExtractor(client, chunk_chars=1_000)

    def fake_extract(path, max_pages=None):        # noqa: ANN001 - 抽取面的替身
        keep = list(pages) if not max_pages else list(pages[:int(max_pages)])
        return DocumentText(text="\n".join(keep), pages=keep, source_kind="pdf")

    b = AgentB(store, extractor=extractor, extract_text=fake_extract,
               config={"lease_seconds": 900, "max_attempts": 3,
                       "extract_pages_per_call": pages_window},
               auto_secretary=False)

    def factory(lit_id):            # noqa: ANN001 - 夹具注入口（见 `_budget_factory`）
        # 关键：`on_tick` 用的是生产那一条 sink（`extractbudget.progress_sink`），
        # 所以在假钟下也能真的写出会话事件与步轨迹。
        return EB.Budget(budget_sec, clock=clock,
                         on_tick=EB.progress_sink(store.root, lit_id), tick_sec=tick_sec)

    b._budget_factory = factory
    return b


def _concepts(store) -> dict[str, str]:
    """盘上的概念行 ⇒ `{名字: 定义}`（读口与 `run_once` 的写口同一份：`conceptrows.view`）。"""
    got = CR.view(store, shape="legacy")
    assert got["checked"], got
    return {str(r.get("name") or ""): str(r.get("definition") or "")
            for r in got["rows"]}


def _relations(store) -> set[tuple[tuple[str, ...], str]]:
    """盘上关系行的"内容签名"（这对概念 + 这句原话）：比的是产物，不是计数器。"""
    out = set()
    for row in store.rows("relations"):
        names = tuple(sorted(str(x) for x in (row.get("concept_names") or [])))
        out.add((names, str(row.get("quote") or "")))
    return out


def _lit_row(store) -> dict:
    return next(r for r in store.rows("literature") if r["lit_id"] == LIT)


# ---------------------------------------------------------------- a 预算到点不丢活


def test_a_budget_stop_returns_a_reading_and_lands_every_finished_row(store):
    """a. 预算到点 ⇒ `stopped_budget` + 已完成部分逐条落库（不丢），且这一篇不算处理完。

    读数（假钟，一次调用 60 秒、预算 150 秒、共 6 块）：检查点落在块边界上 ⇒
    第 0/1/2 块的检查在 0/60/120 秒（都 < 150）⇒ 三块抽完；第 3 块的检查在 180 秒 ⇒ 停。
    于是"已完成"= 前 3 块 = 3 个独有概念 + 1 个重名概念 + 3 条关系，一条都不许少。
    """
    pages = _pages(6)
    _workspace(store, pages)
    clock = _Clock()
    client = _Client(clock)
    b = _agent(store, pages, clock=clock, client=client, budget_sec=150.0)

    res = b.run_once()

    # a-1：读数是"停"这一档，不是"失败"
    assert res.stopped_budget is True, res.to_dict()
    assert res.failed == 0, res.to_dict()
    assert res.budget_applied is True, res.to_dict()
    assert res.budget["stage"] == "extract", res.budget
    assert res.budget["done"] == 3 and res.budget["total"] == 6, res.budget
    assert res.budget["used_sec"] >= 150.0, res.budget
    assert res.budget["remaining_sec"] is not None, res.budget
    assert client.calls == [1, 2, 3], client.calls          # 只调了前三块

    # a-2：已完成的产物逐条在盘上（不是"记了个计数"）
    got = _concepts(store)
    assert {"section-1", "section-2", "section-3", "section"} <= set(got), sorted(got)
    assert "section-4" not in got, sorted(got)
    assert got["section-2"] == "概念（section-2）：第 2 页的中心截面术语。", got
    rels = _relations(store)
    assert len(rels) == 3, rels
    assert {q for _n, q in rels} == {_quote(1), _quote(2), _quote(3)}, rels

    # a-3：这一篇不算处理完 —— 续跑游标在，认领已解
    row = _lit_row(store)
    assert row["processed"] is False, row
    assert row["claimed_by"] is None and row["lease_until"] is None, row
    assert row["mine_attempts"] == 0, row      # 预算停止不是"抽了一次失败"（见 run_once 的注释）
    assert row["extract_resume"]["chunks_done"] == 3, row["extract_resume"]

    # a-4：文本段的上限读数也在（这一趟整篇读完：`complete=True`）
    assert res.extract_text["complete"] is True, res.extract_text
    assert res.extract_text["pages_total"] is None, res.extract_text   # .txt 没有"页"


def test_a2_a_page_window_stops_on_pages_and_keeps_the_pages_it_read(
        store, monkeypatch):
    """a-5（同一格的第二段）：大 PDF 的 `extract_text` 也有上限读数。

    页数窗口（`extract_pages_per_call`）把一篇 6 页的文献截到前 2 页：读数必须是
    `stage="text_pages"`、`pages=2/6`、`complete=False`，而且只处理完整的块
    （2 页 = 2 块 ⇒ 只做第 1 块；第 2 块是"半个块"，留给下一次）。
    这一条守的是施工单 ② 的最后一句："超过页数/秒数 ⇒ 返回 `stopped_budget` + 已抽到的页"。
    """
    from agentflow.agent_b import budgeted_extract as BE

    pages = _pages(6)
    _workspace(store, pages)
    clock = _Clock()
    client = _Client(clock)
    b = _agent(store, pages, clock=clock, client=client, budget_sec=10_000.0,
               pages_window=2)
    # 真盘上这是 `extract.page_count`：这里给一个确定的页数，判据不依赖 fitz。
    monkeypatch.setattr(BE, "_page_count", lambda path: len(pages))

    res = b.run_once()

    assert res.stopped_budget is True, res.to_dict()
    assert res.budget["stage"] == "text_pages", res.budget
    assert res.budget["pages"] == 2 and res.budget["pages_total"] == 6, res.budget
    assert res.extract_text["complete"] is False, res.extract_text
    assert "页窗口" in str(res.budget.get("why") or ""), res.budget
    # 只做完整的块：2 页切 2 块 ⇒ 块 2 是半个块 ⇒ 只做了块 1
    assert client.calls == [1], client.calls
    assert set(_concepts(store)) == {"section", "section-1"}, _concepts(store)
    row = _lit_row(store)
    assert row["processed"] is False and row["extract_resume"]["stage"] == "text_pages", row
    assert row["extract_resume"]["pages_done"] == 2, row["extract_resume"]


# ---------------------------------------------------------------- b 续跑幂等


def test_b_resuming_from_the_stop_point_lands_the_same_rows_as_one_shot(store, tmp_path):
    """b. 第二次调用接着做；最终盘上与"一次跑完"逐条相同（幂等）。

    两棵独立的盘（同一个夹具、同一份页文本）：左树预算 150 秒（3 片），右树预算足够一次跑完。
    比的不是计数器而是产物：`{概念名: 定义}` 与 `{(概念对, 原话)}`。
    定义那一格是关键：同一篇的跨块同名概念在"一次跑完"里由
    `LLMExtractor._merge_concepts` 拼成 `d1；d2；…`，续跑必须拼出逐字相同的串。
    """
    pages = _pages(6)

    # ---- 左树：切成三片
    from agentflow.store import Store
    left_root = tmp_path / "left"
    left = Store(left_root)
    left.init()
    _workspace(left, pages)
    clock = _Clock()
    b1 = _agent(left, pages, clock=clock, client=_Client(clock), budget_sec=90.0)
    r1 = b1.run_once()
    assert r1.stopped_budget is True, r1.to_dict()
    assert _lit_row(left)["processed"] is False

    b2 = _agent(left, pages, clock=clock, client=_Client(clock), budget_sec=90.0)
    r2 = b2.run_once()
    assert r2.stopped_budget is True, r2.to_dict()
    b3 = _agent(left, pages, clock=clock, client=_Client(clock), budget_sec=10_000.0)
    r3 = b3.run_once()
    assert r3.stopped_budget is False, r3.to_dict()
    assert r3.processed == 1, r3.to_dict()
    assert _lit_row(left)["processed"] is True
    assert "extract_resume" not in _lit_row(left), _lit_row(left)

    # ---- 右树：一次跑完
    right = Store(tmp_path / "right")
    right.init()
    _workspace(right, pages)
    clock2 = _Clock()
    b_once = _agent(right, pages, clock=clock2, client=_Client(clock2),
                    budget_sec=10_000.0)
    r_once = b_once.run_once()
    assert r_once.stopped_budget is False, r_once.to_dict()
    assert r_once.processed == 1, r_once.to_dict()

    # ---- 逐条相同
    assert _concepts(left) == _concepts(right), (
        "续跑与一次跑完的概念行（名字 + 定义）必须逐条相同："
        f"left={_concepts(left)} right={_concepts(right)}")
    assert _relations(left) == _relations(right), (
        f"left={sorted(_relations(left))} right={sorted(_relations(right))}")
    # 反真空：两棵树都真的产出了东西（否则"相同"是"都空"那种相同）
    assert len(_concepts(left)) == 7, _concepts(left)        # section + section-1..6
    assert len(_relations(left)) == 6, _relations(left)


# ---------------------------------------------------------------- c 进度事件


def test_c_progress_events_carry_used_and_remaining_and_keep_the_stall_reading_fresh(
        store, monkeypatch):
    """c. 长调用期间每 N 秒一条进度，带 tool 名 / 已用量 / 剩余预算；停滞读数因此不判"死"。

    两件事一起判，因为 ③ 要的正是这两件：
    1. 会话日志里 `agent_tool_progress` 至少每 N 秒一条（带已用量/剩余预算），
       其中 N = max(tick_sec, 一次块耗时) —— 这不是措辞取巧：进度只能报在
       安全点上，而块边界之间的时间就是一次模型调用的耗时（真机实测中位 58.5 秒、
       最长 111 秒）。所以"N 秒一条"的可兑现含义只能是这一条；把它写成
       "每 tick 秒一条"会是一条永远绿不了（或只能靠加检查点造假）的判据。
    2. 停滞判据的唯一读口（`conductor.step_beats`）看到的是刚刚那一步 ——
       于是"工具在干活"与"工具死了"分得开（这一条不需要改 `agent_loop.py`：
       它写的 `out/steps/<台账号>.jsonl` 与判据读的是同一条轨迹）。
    3. 会话号来自「这一趟 run 的上下文」（`calling_as(..., sid=...)`），不是环境变量：
       环境变量在这里只做个诱饵（`AGENTFLOW_SESSION` 指到另一个号），进度必须落在
       `sid=` 那一段 —— 那一格正是真机 lp-ball-22 落错的（2026-11-24）。
    """
    pages = _pages(6)
    _workspace(store, pages)
    # 诱饵：如果这一支又回去读 `sessions.session_id()`，事件会落到这个名字上。
    monkeypatch.setenv("AGENTFLOW_SESSION", "budget-progress-decoy")
    clock = _Clock()
    client = _Client(clock)
    tick = 60.0
    b = _agent(store, pages, clock=clock, client=client, budget_sec=150.0, tick_sec=tick)

    with COND.calling_as("t-000777", "B", session_root=str(store.root),
                         sid="budget-progress-probe"):
        res = b.run_once()

    assert res.stopped_budget is True, res.to_dict()
    written, problems = SS.read_session(store.root, "budget-progress-probe")
    assert not problems, problems
    events = [e for e in written if e.get("kind") == "agent_tool_progress"]
    assert events, "工具执行期间一条进度都没写 ⇒ 父只能看到「running、没有新步」"
    decoy, _ = SS.read_session(store.root, "budget-progress-decoy")
    assert not decoy, "进度落进了环境变量那一段 ⇒ 会话号不是从这一趟 run 上下文取的"
    # 每 N 秒一条：按假钟的 `used_sec` 算，相邻两条的间隔不许超过 N（含首条到起点的间隔）
    used = [float((e.get("payload") or {}).get("used_sec") or 0.0) for e in events]
    assert used == sorted(used), used
    gaps = [used[0]] + [b - a for a, b in zip(used, used[1:])]
    window = max(tick, client.per_call)
    assert max(gaps) <= window, (gaps, window)
    # 与停滞阈值的关系：最坏间隔必须远小于 600 秒（否则"在干活"仍会被读成停滞）
    assert max(gaps) <= COND.STALLED_AFTER_SEC / 5, (gaps, COND.STALLED_AFTER_SEC)
    # 事件带 tool 名、已用量、剩余预算（三格缺一个都答不了"它在干什么、还要多久"）
    payload = events[-1]["payload"]
    assert payload["tool"] == "own.run_once", payload
    assert payload["used_sec"] >= 0 and payload["remaining_sec"] is not None, payload
    assert payload["limit_sec"] == 150.0, payload
    assert events[-1].get("task_id") == "t-000777", events[-1]

    # 停滞判据那一格：读口是 `step_beats`（`out/steps/<台账号>.jsonl` 的最后一行）。
    beats = COND.step_beats(str(store.root))
    assert beats["checked"] is True, beats
    assert beats["by_task"].get("t-000777"), beats
    assert beats["by_task"]["t-000777"]["sec"] <= 1.0, beats["by_task"]
    assert beats["by_task"]["t-000777"]["step"] == 0, beats["by_task"]   # 没伪造步号
    # ④ `out/steps/<台账号>.jsonl` 的心跳用的是同一支 `task_identity()`：
    #   它那一格 `sid` 必须是这一趟的号（改前是当天日期，与 20 行进度同批）。
    assert beats["by_task"]["t-000777"]["sid"] == "budget-progress-probe", beats["by_task"]


# ---------------------------------------------------------------- d 反真空


def test_d_removing_the_budget_check_turns_the_first_criterion_red(store, monkeypatch):
    """d. 反真空：把预算检查摘掉 ⇒ a 必红。

    摘法是最狠的那一种：`Budget.checkpoint` / `stop_requested` 直接返回（等于"有钟没人看"）。
    此时同一份夹具、同一个预算，不会停 —— 于是 a 里那句 `stopped_budget is True` 落空。
    判据两头都判：摘掉时必红（本用例），装回去时必绿（a 用例）。
    """
    pages = _pages(6)
    _workspace(store, pages)
    clock = _Clock()
    client = _Client(clock)
    b = _agent(store, pages, clock=clock, client=client, budget_sec=150.0)

    monkeypatch.setattr(EB.Budget, "checkpoint", lambda self, **kw: None)
    monkeypatch.setattr(EB.Budget, "stop_requested", lambda self, **kw: False)

    res = b.run_once()

    assert res.stopped_budget is False, res.to_dict()      # 摘掉检查 ⇒ 不停
    assert client.calls == [1, 2, 3, 4, 5, 6], client.calls  # 整篇一路跑完（这就是"没截止"）
    assert len(_concepts(store)) == 7, _concepts(store)
    # 反真空的第二半：a 的那句断言在这里必须不成立
    with pytest.raises(AssertionError):
        assert res.stopped_budget is True


# ---------------------------------------------------------------- e 负控


def test_e_a_small_paper_is_untouched_and_never_reads_as_stopped(store):
    """e. 负控：小文献（1 秒内跑完）不受影响，读数里不出现 `stopped_budget`。

    一篇 2 页 / 2 块 / 一次调用 0.2 秒（假钟）—— 预算 150 秒远不到点。这一条守的是
    "别把预算做成对正常文献也生效的闸"：读数那一格必须是 `False`（不是缺键、不是 None），
    而 `processed` / `mine_attempts` 与加预算之前逐字相同。
    """
    pages = _pages(2)
    _workspace(store, pages)
    clock = _Clock()
    client = _Client(clock, per_call=0.2)
    b = _agent(store, pages, clock=clock, client=client, budget_sec=150.0)

    res = b.run_once()

    assert res.stopped_budget is False, res.to_dict()
    assert res.processed == 1 and res.failed == 0, res.to_dict()
    assert res.budget["stage"] == "done", res.budget
    assert res.budget["stopped"] is False, res.budget
    assert res.budget["used_sec"] < 5.0, res.budget
    row = _lit_row(store)
    assert row["processed"] is True, row
    assert row["mine_attempts"] == 1, row
    assert "extract_resume" not in row, row
    assert set(_concepts(store)) == {"section", "section-1", "section-2"}, _concepts(store)
    # 负控的另一半：没有 `stopped_budget` 这条 details（读数不出现这一档）
    assert not [d for d in res.details if d.get("stage") == "budget"], res.details
