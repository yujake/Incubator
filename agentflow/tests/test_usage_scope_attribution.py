"""G-20 / G-6：成本归因（每一次 modelgw 调用都带一个显式 `scope`）。

## 这一条要修的缺陷

`USAGE_SCOPES` 曾经有六档（`summon` / `experiment` / `search` / `extract` / `review` /
`reason`），而账本答不出"搜索/抽取/审校各花了多少" —— 因为唯一的记账入口
`modelcost.charge_reply` 的 `scope` 缺省曾是 `"reason"`，任何忘记传的调用点都静默落进
那一档。账本的总额与条目数完全自洽，问题只是永远答不出来。

## 2026-12-11：三个从没被产出过的档删掉了

业主的裁定是"有几种计费是从来没出现过的，请核实，删除无用项"。核实结果（只读扫全盘
`projects/*/data/usage_ledger.json`，81 个工作区 / 62,345 行）：

- `reason` 59 个工作区 / 56,409 行 / $221.072723（首次 2026-09-28T17:34:54+08:00）
- `summon` 58 / 4,587 / $2.101480（首次 2026-09-29T04:03:33+08:00）
- `extract` 33 / 1,349 / $11.517945（首次 2026-09-28T17:44:51+08:00）
- `experiment` / `search` / `review`：0 个工作区 / 0 行 / $0.00

`src/` 里也没有任何一处以那三个值构造 `Charge` / `charge_reply`（连条件分支都没有），
所以它们是死词表，不是"有写点但条件没满足"。删词表之后本文件钉四件事：

1. 每一档还在词表里的归口都有确定产出状态，且登记与固定期望一致（`G-6`）；
2. 删掉的那三档在写侧三处闸门（`Charge` / `UsageEntry` / `ModelGateway.complete`）
   全部被拒 —— 不是只在页面上藏起来（判据④：写侧不再产出它）；
3. 多角色流程跑完，每一档"有产出点"的归口都真的非零（正控）；
4. 编外值仍然落显式的"未分类"档、且原值被记下来（读侧的确定性处置）。

## 为什么 `unclassified` 不删

它不在 `USAGE_SCOPES` 里，是读账方遇到编外/空 scope 时的落位。删了它，编外行就会
从分档之和里静默消失（一个假不一致）—— 它必须留着，只是页面在它为零时不列
（见 `tests/test_usage_scope_table_hides_zero_rows.py`）。

多角色流程用 `ModelGateway` 的真实现 + 假传输（`transport=` 接缝），全程离线、秒级、
可重复。刻意不自己拼 `Charge` 对象：那样测的就不是"modelgw → 账本"这条真路径了。

## `G-6` 的处置（为什么 `other` 从词表里消失了）

`modelgw.complete` 的 docstring 自己写着"缺省也不许是「其它」：一个「其他」档会把
「有人忘了写」伪装成一个正常的分类"，而 `"other"` 恰恰在词表里 ——`Charge(scope="other")`
不拒、`by_scope["other"]` 与正常档同形，那句承诺在数据上不成立。本仓没有任何地方产出
`other`，所以按"要么有真实产出点、要么不在词表里"取后者。同一个判据后来也适用于
`experiment` / `search` / `review`：它们同样没有产出点，于是同样从词表里去掉。
"""

from __future__ import annotations

import json

import pytest

from agentflow import modelcost as MC
from agentflow import modelgw as G
from agentflow import schema as S
from agentflow.store import Store
from agentflow.tokenmeter import Charge as MeterCharge
from agentflow.tokenmeter import TokenMeter
from agentflow.verify import verify_all

TS = "2026-01-01T00:00:00+00:00"

#: 一次多角色流程：三类真实产出点各走一次，每处声明自己的用途归口。
#: 顺序与名称照 `USAGE_SCOPE_PRODUCERS` 里那三条写（不是随便挑三个词）：
#: B 抽取 ⇒ extract（`modelclient.ModelClient.complete`）；
#: M 整合作答 ⇒ reason（`llmseam` / `runflow`）；
#: 召唤级结算 ⇒ summon（`conductor._charge_and_settle`）。
#: 角色名用 `schema.ROLES` 里的字母（`tasks.role` 只认 A–H 与 M）——
#: 这一步是为了让下面的 tasks 行能真的过 `Task.validate`。
ROLE_FLOW: tuple[tuple[str, str], ...] = (
    ("B", "extract"),
    ("M", "reason"),
    ("M", "summon"),
)

#: 2026-12-11 从词表删掉的三个死归口：全盘历史 0 行，写侧也从来没有产出点。
DELETED_SCOPES = ("experiment", "search", "review")


@pytest.fixture
def meter(store: Store) -> TokenMeter:
    return TokenMeter(store, budget_usd=10.0)


def _ok_body(tokens_in: int, tokens_out: int) -> str:
    return json.dumps({
        "choices": [{"message": {"role": "assistant", "content": "ok"}}],
        "usage": {"prompt_tokens": tokens_in, "completion_tokens": tokens_out},
    }, ensure_ascii=False)


def _gateway(tokens_in: int = 100, tokens_out: int = 20) -> G.ModelGateway:
    """真 `ModelGateway` + 假传输：这正是 `runflow` 生产路径用的那对组合。"""
    def _t(url, headers, data, timeout_sec):  # noqa: ARG001
        return 200, _ok_body(tokens_in, tokens_out)

    return G.ModelGateway(G.ModelSpec(api_key="test-key"), transport=_t,
                          sleep=lambda _s: None, clock=lambda: 0.0)


def _run_multi_role_flow(store: Store, *, flow=ROLE_FLOW) -> dict:
    """跑一次多角色流程：每次调用都带显式 scope，逐笔经 `charge_reply` 入账。

    `task_id` 给 `None`（账本允许的形态）—— 这里要证的是"归口"这一件事，而
    `task_id` 非空却不在 `tasks` 表里会触发 `dangling_usage_task`，所以正控那一组
    刻意不建 tasks 行；带 tasks 行的版本另有一条用例。
    """
    m = TokenMeter(store)
    gw = _gateway()
    charges = []
    for i, (role, scope) in enumerate(flow):
        reply = gw.complete(f"{role} 的 prompt", scope=scope)
        charges.append(MC.charge_reply(m, reply, role=role, scope=scope,
                                       task_id=None, call_index=i, now=TS))
    return {"charges": charges, "spent": m.spent(), "by_scope": m.by_scope(), "meter": m}


def _nonzero(by_scope: dict) -> list[str]:
    return sorted(k for k, v in by_scope.items() if int(v["entries"]) > 0)


# ----------------------------------------------------------------- 正控


def test_a_multi_role_flow_fills_every_produced_scope(store: Store):
    """正控：多角色流程跑完 ⇒ 每一档"有产出点"的归口都非零，且分档之和等于总额。

    2026-12-11 之前这里要求"至少 4 档非零"，而那第 4 档只能靠 `search` / `review`
    这类从没被生产代码写过的值撑起来 —— 那是判据在替词表许愿。删词表之后要求更强：
    词表里每一档（三个）都必须真的出现。
    """
    out = _run_multi_role_flow(store)
    by_scope = out["by_scope"]

    hit = _nonzero(by_scope)
    assert set(hit) == {scope for _, scope in ROLE_FLOW}, by_scope
    assert set(hit) == {"extract", "reason", "summon"}, by_scope

    # 每一档的数字必须与它那一笔的来源一致（不是随便塞了个数）
    for _, scope in ROLE_FLOW:
        assert by_scope[scope]["entries"] == 1, by_scope[scope]
        assert by_scope[scope]["tokens"] == 120, by_scope[scope]

    # 总额不变：分档只改归属，不改数字。
    summed = sum(int(v["tokens"]) for v in by_scope.values())
    assert summed == int(out["spent"]["tokens"]) == 3 * 120
    assert sum(int(v["entries"]) for v in by_scope.values()) == 3


def test_every_scope_bucket_is_present_even_when_zero(store: Store):
    """零值档必须在场：`{"extract": ...}` 与"没有 extract 这一档"不是一回事。"""
    by_scope = _run_multi_role_flow(store)["by_scope"]
    assert set(by_scope) == set(S.USAGE_SCOPES) | {S.SCOPE_UNCLASSIFIED}
    assert by_scope[S.SCOPE_UNCLASSIFIED]["entries"] == 0
    assert by_scope[S.SCOPE_UNCLASSIFIED]["raw_values"] == []
    # `other` 已从词表里删掉（`G-6`）。留着它会让"有人忘了写归口"有一个长得像
    # 正常分类的落位（见模块 docstring）。
    assert "other" not in by_scope, by_scope.keys()
    assert "other" not in S.USAGE_SCOPES
    # 2026-12-11 删掉的三档：`by_scope` 里也不许再有它们的固定键
    # （否则页面/读数又要重新教人"这三个是什么"）。
    for dead in DELETED_SCOPES:
        assert dead not in by_scope, (dead, sorted(by_scope))
        assert dead not in S.USAGE_SCOPES, (dead, S.USAGE_SCOPES)


def test_scope_distribution_does_not_raise_usage_task_total_mismatch(store: Store):
    """总额口径不变：记账带 `task_id` 时 `verify_all` 不许报 `usage_task_total_mismatch`。

    这条是"归口改造没有动数字"的全库版证据：给每一次调用配一行 `tasks`
    （`tokens` 取自账本汇总，与 `conductor._set_usage` 同一条口径），
    再看不变量是否安静。
    """
    m = TokenMeter(store)
    gw = _gateway()
    # `task_id` 必须是合法的过程记录号：`schema.PROCESS_ID_PREFIXES["task"] = "t"`
    # 且 `schema._PROCESS_ID_RE` 要求 `t-` + 4 位数字。原先写的是 `t-<角色>`（如 `t-A`），
    # 那从来不是合法号 —— 旧校验只查"非空"所以静默通过，`c-1`/`c-2` 把契约接上之后
    # `Task.validate` 当场拒绝（这是"注释把不存在的形态说成契约"的又一例，已改注释）。
    def _tid(i: int) -> str:
        return f"t-{i + 1:04d}"

    for i, (role, scope) in enumerate(ROLE_FLOW):
        reply = gw.complete(f"{role} 的 prompt", scope=scope)
        MC.charge_reply(m, reply, role=role, scope=scope,
                        task_id=_tid(i), call_index=i, now=TS)
    with store.tx("tasks", actor="test", note="declare") as tx:
        for i, (role, _scope) in enumerate(ROLE_FLOW):
            tid = _tid(i)
            tx.upsert("tasks", {
                "task_id": tid, "role": role, "action": "run_experiment",
                "status": "done", "outcome": "ok", "detail": "归口正控",
                "started_at": TS, "ended_at": TS,
                "tokens": m.tokens_for(tid), "usd": m.usd_for(tid),
            }, note="declare")
    codes = [i.code for i in verify_all(store).issues]
    assert "usage_task_total_mismatch" not in codes, codes
    assert "dangling_usage_task" not in codes, codes


def test_runflow_costs_are_readable_by_scope(store: Store):
    """下游可读：`cost.json` 的形状里 `by_scope` 在场，且逐笔带 scope。"""
    from agentflow import runflow

    out = runflow.run_topic(
        store, topic="归口可读性", budget_usd=1.0, out_dir=store.root / "out",
        transport=lambda url, headers, data, timeout_sec: (200, _ok_body(50, 10)),
        spec=G.ModelSpec(api_key="test-key"), max_calls=2,
        search_fn=lambda topic, *, limit, timeout_sec: [
            {"source": "s", "title": "t", "year": 2000, "doi": "10.1/x", "abstract": "a"}],
        now=TS,
    )
    assert out["exit_code"] == 0, out
    cost = json.loads((store.root / "out" / "cost.json").read_text(encoding="utf-8"))
    by_scope = cost["usage_ledger"]["by_scope"]
    assert set(by_scope) == set(S.USAGE_SCOPES) | {S.SCOPE_UNCLASSIFIED}
    assert by_scope["reason"]["entries"] == 2, by_scope["reason"]
    assert [c["scope"] for c in cost["per_call"]] == ["reason", "reason"]


# ----------------------------------------------------------------- 负控


def test_a_forgotten_scope_is_refused_not_silently_bucketed(store: Store):
    """负控①：某一处 `scope` 注掉 ⇒ 当场报错，该档不会被别的档顶上。

    这是 G-20 要的形态：缺省不许静默落档。`charge_reply` 的 `scope` 是必填的，
    所以"注掉一处 scope"在运行时就是一个 `TypeError`，而不是一个数字悄悄变了。
    同时证明：注掉之后没有任何行落进 `reason` 或 `other`。
    """
    m = TokenMeter(store)
    reply = _gateway().complete("x", scope="extract")
    with pytest.raises(TypeError):
        MC.charge_reply(m, reply, task_id=None, call_index=0)  # type: ignore[call-arg]
    assert store.rows("usage_ledger") == [], "被拒的调用不许留下任何一行"
    assert _nonzero(m.by_scope()) == [], "也不许有任何一档被顶上"
    assert m.by_scope()["extract"]["entries"] == 0
    # `other` 已不在词表里（`G-6`），所以这里断言的是更强的一件事：
    # 连"落进 other 那一档"这个可能性都不存在了。
    assert "other" not in m.by_scope()


def test_a_scope_outside_the_vocabulary_lands_in_unclassified_visibly(store: Store):
    """负控②：账本里存在编外/空的 scope ⇒ 落显式的"未分类"档，且原值被记下来。

    ## 为什么这一条用假账本行，而不是往真账本里写一行编外值

    写入侧是 fail-closed 的：`UsageEntry.validate` 与 `Charge.validate` 都会当场拒绝
    编外的 scope（`schema.py` 的受控词表断言）。也就是说"编外值出现在账本里"这件事
    在本版本不可能由正常写入产生 —— 它只能来自另一个写入方：旧版本进程、或直接改
    `data/usage_ledger.json` 的人。那么读账那一侧就必须对它有确定的、可见的处置，
    而不是丢掉或塞进 `other`：丢掉会让分档之和小于总额（一个静默的假不一致），
    塞进 `other` 会把"有人写了编外归口"这件事藏起来。
    这里用一份构造的账本行来验那条读侧判据，并同时断言写入侧确实拒绝同一个值 ——
    两侧的判据都要有。

    ## 为什么假账本只需要 `rows()`

    `TokenMeter.by_scope` 是纯读侧：它只调 `self.store.rows("usage_ledger")`。所以这里
    注入一个最小替身（而不是真 `Store`），正是为了构造出真 `Store` 这一版写不出来的
    那种行。
    """
    bad_rows = [
        {"usage_id": "0000", "scope": "", "role": "legacy", "task_id": None,
         "tokens_in": 7, "tokens_out": 0, "tokens_total": 7, "usd": 0.0,
         "attempts": 1, "at": TS, "note": "历史行：没有归口", "idem_key": ""},
        {"usage_id": "0001", "scope": "shopping", "role": "legacy", "task_id": None,
         "tokens_in": 3, "tokens_out": 0, "tokens_total": 3, "usd": 0.0,
         "attempts": 1, "at": TS, "note": "编外归口", "idem_key": ""},
        {"usage_id": "0002", "scope": "reason", "role": "A", "task_id": None,
         "tokens_in": 100, "tokens_out": 20, "tokens_total": 120, "usd": 0.0,
         "attempts": 1, "at": TS, "note": "正常一笔", "idem_key": ""},
    ]

    class _FakeStore:
        """只提供 `rows()` 的最小替身（`by_scope` 只用这一个方法）。"""

        def rows(self, table: str) -> list[dict]:
            assert table == "usage_ledger"
            return [dict(r) for r in bad_rows]

    meter = TokenMeter(_FakeStore())  # type: ignore[arg-type]
    by_scope = meter.by_scope()
    assert by_scope[S.SCOPE_UNCLASSIFIED]["entries"] == 2
    assert by_scope[S.SCOPE_UNCLASSIFIED]["tokens"] == 10
    assert by_scope[S.SCOPE_UNCLASSIFIED]["raw_values"] == ["", "shopping"]
    assert "other" not in by_scope, "编外值不许被塞进一个『其它』档"
    assert by_scope["reason"]["entries"] == 1 and by_scope["reason"]["tokens"] == 120
    assert _nonzero(by_scope) == sorted(["reason", S.SCOPE_UNCLASSIFIED])
    # 分档之和必须仍然等于总额（未分类那一档没把钱弄丢）
    assert sum(int(v["tokens"]) for v in by_scope.values()) == int(meter.spent()["tokens"])

    # 写入侧 counter-check：同一个值写不进去（所以上面那种行只能来自别处）
    with pytest.raises(ValueError, match="scope"):
        S.UsageEntry(usage_id="0003", scope="", at=TS, note="x").validate()
    with pytest.raises(ValueError, match="scope"):
        S.UsageEntry(usage_id="0004", scope="shopping", at=TS, note="x").validate()


def test_reply_and_ledger_scopes_must_agree(store: Store):
    """负控③：网关说 `extract`、入账说 `reason` ⇒ 当场报错（两处都自洽而互相矛盾）。"""
    m = TokenMeter(store)
    reply = _gateway().complete("x", scope="extract")
    with pytest.raises(ValueError, match="scope"):
        MC.charge_reply(m, reply, task_id=None, call_index=0, scope="reason")
    assert store.rows("usage_ledger") == []


def test_the_ledger_row_records_the_scope_it_was_given(store: Store):
    """落账的那一列必须等于调用点声明的那个值（不是"接近"、不是默认值）。"""
    m = TokenMeter(store)
    reply = _gateway().complete("x", scope="extract")
    MC.charge_reply(m, reply, role="B", task_id=None, call_index=0, scope="extract", now=TS)
    row = store.rows("usage_ledger")[0]
    assert row["scope"] == "extract"
    assert row["role"] == "B"


# ------------------------------------------------------- G-6：产出点登记（三态）

#: 与 :data:`schema.USAGE_SCOPE_PRODUCERS` 逐档对账的固定期望。为什么抄成一份字面量
#: 而不是直接读 `schema`：那样会变成同义反复（改 `schema` 的登记，测试跟着改，判据一声
#: 不响）；抄一份之后两边都得改才会绿，而"改了产出点却没改测试"会红。
#: 今天三档都有产出点：`summon` ← `conductor._charge_and_settle` 的
#: `Charge(scope="summon")`；`reason` ← `llmseam.LlmSeam._charge_ledger` 与 `runflow`
#: 的作答调用点（`scope=SCOPE_ANSWER`，值 `"reason"`）；`extract` ←
#: `projects.extract_with_model` → `modelclient.ModelClient`（归口 scope='extract'）。
#: 2026-12-11 之前还有 `experiment` / `search` / `review` 三个"没有产出点"的档；
#: 它们全盘历史 0 行，按业主裁定删掉了 —— 所以"没有产出点"这一栏今天是空的。
EXPECTED_PRODUCED = {"summon", "reason", "extract"}
EXPECTED_NOT_PRODUCED: set[str] = set()


def test_usage_scope_vocabulary_has_no_other_bucket():
    """`G-6`：词表里不许有"什么都不是"的档，也不许有"从没被写过的"档。

    `modelgw.complete` 的 docstring 逐字写着"缺省也不许是「其它」：一个「其他」档会把
    「有人忘了写」伪装成一个正常的分类"，而改前 `"other"` 就在词表里。要么给它一个
    真实产出点、要么从词表里去掉 —— 本仓没有产出点，所以取后者（见模块 docstring）。
    同一条判据 2026-12-11 又用了一次：`experiment` / `search` / `review` 也是死词表。
    """
    assert "other" not in S.USAGE_SCOPES, S.USAGE_SCOPES
    assert S.SCOPE_UNCLASSIFIED not in S.USAGE_SCOPES
    for dead in DELETED_SCOPES:
        assert dead not in S.USAGE_SCOPES, (dead, S.USAGE_SCOPES)
    # 写入侧（`UsageEntry.validate`，与 `tokenmeter.Charge.__post_init__` 共用同一张词表）
    with pytest.raises(ValueError, match="scope"):
        S.UsageEntry(usage_id="0007", scope="other", at=TS, note="忘了写归口").validate()
    with pytest.raises(ValueError, match="scope"):
        MeterCharge(role="M", scope="other")
    # 网关侧也拒 —— 这是 `modelgw.complete` 的第一道闸。
    with pytest.raises(ValueError, match="scope"):
        _gateway().complete("x", scope="other")


@pytest.mark.parametrize("dead", DELETED_SCOPES)
def test_a_deleted_scope_cannot_be_written_again(dead: str):
    """判据④：删掉的那三档，写侧再也产不出它们（不是只从页面上藏起来）。

    三处闸门逐个验：`tokenmeter.Charge`（记账对象的构造期）、`schema.UsageEntry`
    （落盘行的校验）、`modelgw.ModelGateway.complete`（调用期）。同一条用例里先做
    正控（词表里的三档全都被接受），否则"都拒"这件事也可能是因为整条路坏了。
    """
    for live in S.USAGE_SCOPES:
        assert MeterCharge(role="A", scope=live).scope == live, live
        S.UsageEntry(usage_id="0008", scope=live, at=TS, note="正控").validate()
    assert dead not in S.USAGE_SCOPES
    with pytest.raises(ValueError, match="scope"):
        MeterCharge(role="A", scope=dead)
    with pytest.raises(ValueError, match="scope"):
        S.UsageEntry(usage_id="0009", scope=dead, at=TS, note="死归口").validate()
    with pytest.raises(ValueError, match="scope"):
        _gateway().complete("x", scope=dead)


def test_every_scope_is_marked_produced_or_not_produced():
    """`G-6` 的正控：每一档归口都有确定的产出状态，且登记与固定期望一致。

    判据的形状（为什么不是"至少有几个非零"）：`by_scope` 对每一档都给固定键，
    零值档也在场 —— 于是"没有任何产出点"与"查过、没花钱"在产物里同形。
    这里把"哪几档有产出点"钉死，`schema` 那侧再由导入期断言保证词表与登记不脱节。
    """
    production = S.usage_scope_production()
    assert set(production) == set(S.USAGE_SCOPES), production
    assert {s for s, st in production.items() if st == "produced"} == EXPECTED_PRODUCED
    assert set(S.scopes_without_producer()) == EXPECTED_NOT_PRODUCED
    assert S.SCOPE_UNCLASSIFIED not in production, "未分类档不是归口，不进这张表"


def test_producer_registry_and_vocabulary_cannot_drift():
    """`G-6` 的负控：改了词表却漏改登记 ⇒ 导入期对账断言必须红。

    注入是真的改 `schema` 的两张表（随后恢复），所以这条负控证明的是
    "判据真的读那两张表"，而不是"判据恰好对某个字面量成立"。
    `_assert_usage_scope_production_contract` 的恢复调用同时证明
    "这条负控没把模块状态改坏"。
    """
    scopes_snapshot = tuple(S.USAGE_SCOPES)
    producers_snapshot = dict(S.USAGE_SCOPE_PRODUCERS)
    try:
        # ① 词表多一档、登记里没有它 ⇒ 红
        S.USAGE_SCOPES = scopes_snapshot + ("brand_new_scope",)  # type: ignore[assignment]
        with pytest.raises(AssertionError) as ei:
            S._assert_usage_scope_production_contract()
        assert "brand_new_scope" in str(ei.value), str(ei.value)
        # ② 登记里多一档、词表里没有它 ⇒ 也红（另一侧的不对称）
        S.USAGE_SCOPES = scopes_snapshot  # type: ignore[assignment]
        S.USAGE_SCOPE_PRODUCERS["ghost_scope"] = None
        with pytest.raises(AssertionError) as ei2:
            S._assert_usage_scope_production_contract()
        assert "ghost_scope" in str(ei2.value), str(ei2.value)
    finally:
        S.USAGE_SCOPES = scopes_snapshot  # type: ignore[assignment]
        S.USAGE_SCOPE_PRODUCERS.clear()
        S.USAGE_SCOPE_PRODUCERS.update(producers_snapshot)
    # 恢复之后必须重新变绿。
    S._assert_usage_scope_production_contract()


def test_runflow_only_produces_scopes_that_are_registered_as_produced(store: Store):
    """`G-6` 的端到端一侧：真实 `run_topic` 的 `cost.json` 里，非零档必须都是
    登记为 `produced` 的那些；登记为 `not_produced` 的档必须仍然是 0。

    这条把"登记"与"真实产物"接上：登记说某一档没有产出点，那么跑完整条
    runflow 之后 `by_scope[那一档]` 就必须还是 0（而不是某个数字悄悄非零）。
    今天 `not_produced` 一栏是空的（三个死档已删），但这条判据留着 —— 它是
    "新增一档而暂时没接线时不许偷偷花钱"的那道闸。
    """
    from agentflow import runflow

    out = runflow.run_topic(
        store, topic="产出点对账", budget_usd=1.0, out_dir=store.root / "out",
        transport=lambda url, headers, data, timeout_sec: (200, _ok_body(50, 10)),
        spec=G.ModelSpec(api_key="test-key"), max_calls=2,
        search_fn=lambda topic, *, limit, timeout_sec: [
            {"source": "s", "title": "t", "year": 2000, "doi": "10.1/x", "abstract": "a"}],
        now=TS,
    )
    assert out["exit_code"] == 0, out
    cost = json.loads((store.root / "out" / "cost.json").read_text(encoding="utf-8"))
    by_scope = cost["usage_ledger"]["by_scope"]
    production = S.usage_scope_production()
    for scope in S.USAGE_SCOPES:
        entries = int(by_scope[scope]["entries"])
        if production[scope] == "not_produced":
            assert entries == 0, (
                f"{scope} 登记为 not_produced，但真实 run 产出 {entries} 笔 ⇒ "
                "要么登记过期、要么有别的调用点悄悄写了这一档（G-6）"
            )
    assert int(by_scope["reason"]["entries"]) >= 1, by_scope["reason"]
