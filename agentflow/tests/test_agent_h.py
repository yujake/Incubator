"""智能体 H（`agent_h.py`）与 `tools/review_tools.py` 的性质测试。

这里锁住六条性质，每一条都两个方向都测（好数据必须过 / 坏数据必须被拦）。

- 审校本身要有证据：每条 finding 的 `evidence` 必须含触发它的实际值；
- 依赖分级（FC-13）：`external_unavailable`（已记录的已知边界）= warning，
  `dangling`（没交代）= error；
- 三态：`dependencies` 没查 ⇒ `dep_check.checked is False`，且不许判 accepted；
- H 只读：默认注册面全 `none/read`，运行期知识表逐字节不变、
  `documents.json` 的唯一变化点是 `status`；
- 去重：同一份稿件再审一次不重复记发现；
- 复审没有计数器终态（2026-11-15 业主裁定：「撤掉这个上限，一切由智能体自行决定，
  不做读数」）：error 一直不修、轮次再大也只判 `revise_again` 并逐条列出未解决项；
  `unresolved_review` 保留为 H 显式选择的终态（`close_as`），不由任何计数器触发。

关于坏样本的构造：`store.tx` 提交时会校验整张表，所以"无引用断言""否定型未分类"
这类行不可能经 store 写入。它们必须绕过校验直接改盘才能造出来 ——
而这恰好模拟了 H 真正要面对的场景（手工改坏的文件、旧版本写的行、
`rebuild` 之前的残骸）。后面的闸门不能假设前面的闸门一定跑过。
"""

from __future__ import annotations

import json

import pytest

from agentflow import schema as S
from agentflow import capabilities as C
from agentflow.agent_g import AgentG
from agentflow.agent_h import AgentH, ReviewError, filter_readonly_h_surface, install_h_tools
from agentflow.store import Store
from agentflow.tools import review_tools as RV
from agentflow.tools.base import ToolRegistry, ToolSpec
from agentflow.tools.doc_tools import CROSS_CHECK_DISCLAIMER, PROOF_REVIEW_DISCLAIMER

from conftest import add_concept, add_literature, add_relation, write_paper

TS = "2026-01-01T00:00:00+00:00"
KNOWLEDGE_FILES = ("statements.json", "relations.json", "literature.json")


# ============================================================ 辅助


def sync_all_counters(st: Store) -> None:
    """把 counters.json 对齐到"每张表 max(已用)+1" —— 转发到 `conftest.sync_counters`。

    夹具直接写行（绕过 `alloc_id`）时必须补这一步：`verify` 会检查 counters 与已用 ID 的一致性，不补就会引入与本用例无关的 `counter_behind` 噪音 ——
    而噪音比不校验更糟：
    它会训练人忽略告警。

    本函数此前在这里写死了第二份 (kind, table) 名单（`lit`/`concept`/`relation`/…）—— 正是 `conftest.sync_counters` 的 docstring
    点名的那种漂移："测试代码也是代码，写死第二份名单同样会漂移"。它今天真的漂了：并表过渡期新标准那一侧（`stmt`）不在名单里 ⇒ 夹具两处同号之后报 `counter_behind(stmt)`，
    而那条读数与本用例要验的东西毫无关系（`test_agent_h.py::test_h_output_does_not_break_the_global_verify` 当场变红，第 125
    轮的重测把它抓了出来）。
    所以改成转发：覆盖范围由 `S.ID_COUNTERS` 反查，一处定义、一处维护。"""
    from conftest import sync_counters as _sync

    _sync(st)


def clean_claim() -> dict:
    """一条完全合规的断言（schema 与审校都过得去）。

     `evidence_kind` 是 `cross_check` 而不是 `proof`：这条断言的引文是
    `rel:0000`（一条关系）与 `lit:0000#p.12-13`（一页文献），没有任何形式化
    检查器参与过。标成 `proof` 在语义上是错的，而 `D-1` 的写入期判据
    （`doc_tools.check_proofs`）会因此拒绝它。这与"为了绕过判据而改数据"无关：
    判据改正了一处误标（同一形态在 `test/test2/run_acceptance.py` 里也出现了，
    见 `temp/r2-e6-out7.txt`）。改后它仍然满足本文件的要求：0 error / 0 warning
    —— 前提是 `disclaimer` 一起填上（`cross_check` 的「不构成证明」声明是结构强制的）。
    """
    return {
        "claim_id": "claim-1",
        "section": "主要结果",
        "text": "谱落在区间内。",
        "evidence_kind": "cross_check",
        "citations": ["rel:0000", "lit:0000#p.12-13"],
        "is_negative": False,
        "negation_kind": None,
        "disclaimer": CROSS_CHECK_DISCLAIMER,
    }


def overclaim_claim(*, with_disclaimer: bool = True, citations: list[str] | None = None) -> dict:
    """把交叉验证说成证明的断言：schema 合法（有引用、有声明），审校必须拦。"""
    return {
        "claim_id": "claim-1",
        "section": "数值证据",
        "text": "数值抽样支持该结论，因此我们已证明它成立。",
        "evidence_kind": "cross_check",
        "citations": list(citations if citations is not None else ["lit:0000"]),
        "is_negative": False,
        "negation_kind": None,
        "disclaimer": CROSS_CHECK_DISCLAIMER if with_disclaimer else "",
    }


def paper_body() -> str:
    """本文件各用例会审到的那几句断言，逐字落进一份最小论文正文。

    为什么夹具必须有它（业主 2026-10-24 裁定）：H 审的是论文正文
    （`out/package/main.tex`），`documents` 那一行只是它的登记行。没有正文时
    `review` 的正确结论是"没有可审的论文"（`checked=False`），那些用例要测的
    "好稿件必须过 / 坏稿件必须被抓"就全都测不到了。

    逐字写进来还有第二个用处：`line` 那一格是按引文在正文里定位的
    （`_line_of`），所以正文里真的出现这句话，行号才不是猜的。
    """
    return "\n".join(
        [
            r"\documentclass{article}",
            r"\begin{document}",
            r"\section{主要结果}",
            # `clean_claim()` 的正文
            "谱落在区间内。",
            "",
            r"\section{数值证据}",
            # `overclaim_claim()` 的两种正文
            "数值抽样支持该结论，因此我们已证明它成立。",
            "数值抽样支持该结论。",
            "",
            r"\section{否定型}",
            # `test_review_reports_a_negative_claim_without_negation_kind` 的正文
            "该推广不成立。",
            r"\end{document}",
            "",
        ]
    )


def document_row(doc_id: str, claims: list[dict], *, status: str = "draft") -> dict:
    """构造一行 documents（不校验：坏样本要靠它造出来）。

    `T4-A` 之后每一行稿件都带内容哈希（G 的写侧口径是"每次写都钉"）——
    不能只在 `status="accepted"` 时补：H 会稍后把 draft 置成 accepted，
    而 `_set_doc_status` 只改 status，那时再补就晚了。
    """
    row = S.Document(
        doc_id=doc_id,
        kind="paper",
        title=f"稿件 {doc_id}",
        markdown_path=None,
        claims=[dict(c) for c in claims],
        status=status,
        review_rounds=0,
        created_at=TS,
        updated_at=TS,
    ).to_dict()
    if not row.get("content_sha256"):
        from agentflow import signatures as _SIG

        row["content_sha256"] = _SIG.content_sha256_of(row)
    return row


def seed_document(st: Store, doc_id: str, claims: list[dict], *, status: str = "draft") -> dict:
    """经 store 写一行合法稿件（校验会当场把关）。"""
    row = document_row(doc_id, claims, status=status)
    S.row_from_dict("documents", row).validate()
    with st.tx("documents", actor="test", note="fixture") as tx:
        tx.upsert("documents", row)
    sync_all_counters(st)
    return row


def inject_raw_document(st: Store, row: dict) -> None:
    """绕过 store 校验直接改盘（见模块 docstring：坏数据只能这样造）。"""
    p = st.data / "documents.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc["rows"] = [r for r in doc["rows"] if r.get("doc_id") != row["doc_id"]] + [row]
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sync_all_counters(st)


def add_dep(
    st: Store,
    dep_id: str,
    *,
    used_by: str,
    status: str,
    reason: str,
    source_lit_id: str | None = None,
) -> dict:
    row = S.Dependency(
        dep_id=dep_id,
        used_by=used_by,
        kind="theorem",
        label=f"依赖 {dep_id}",
        status=status,
        source_lit_id=source_lit_id,
        status_reason=reason,
        created_at=TS,
    )
    row.validate()
    with st.tx("dependencies", actor="test", note="fixture") as tx:
        tx.upsert("dependencies", row.to_dict())
    sync_all_counters(st)
    return row.to_dict()


def findings_of(st: Store, doc_id: str, *, kind: str | None = None) -> list[dict]:
    return [
        r
        for r in st.rows("review_findings")
        if str(r.get("doc_id")) == str(doc_id) and (kind is None or r.get("kind") == kind)
    ]


def only_finding(st: Store, doc_id: str, kind: str) -> dict:
    rows = findings_of(st, doc_id, kind=kind)
    assert len(rows) == 1, f"期望恰好 1 条 {kind}，实际 {len(rows)} 条：{rows}"
    return rows[0]


@pytest.fixture
def h_store(store: Store) -> Store:
    """带知识表的最小工作区（知识表要非空，逐字节比对才有意义）。

    2026-10-24 起还带一份论文正文：H 的被审对象是论文（`out/package/main.tex`），
    见 `paper_body()` 与 `conftest.write_paper`。
    """
    write_paper(store, paper_body())
    add_literature(store, "0000", title="Spec S̃_m = [−m, m]", processed=True, sync=False)
    add_concept(store, "0000", "谱", definition="d", sync=False)
    add_concept(store, "0001", "区间", definition="d", sync=False)
    add_relation(
        store,
        "0000",
        ["0000", "0001"],
        "0000",
        quote="Spectrum lies in the interval.",
        description="谱落在区间内",
        quote_verified=True,
        sync=False,
    )
    sync_all_counters(store)
    return store


@pytest.fixture
def h(h_store: Store) -> AgentH:
    return AgentH(h_store)


# ============================================================ [1] 防误伤


def test_review_accepts_a_clean_document(h: AgentH, h_store: Store):
    """防误伤：一份干净稿件必须 0 error、判 accepted（好数据必须过）。"""
    seed_document(h_store, "0000", [clean_claim()])
    res = h.review("0000", dependencies=[])
    assert res["checked"] is True
    assert res["error_count"] == 0 and res["warning_count"] == 0 and res["info_count"] == 0
    assert res["verdict"] == "accepted"
    assert res["new_findings"] == [] and res["duplicate_skipped"] == 0
    assert res["dep_check"]["checked"] is True
    assert res["status"] == "accepted" and res["status_updated"] is True
    assert h_store.rows("review_findings") == []
    assert h_store.rows("documents")[0]["status"] == "accepted"


# ============================================================ [2]-[5] 负控：坏稿件必须被抓


def test_review_reports_an_unsupported_claim_with_its_real_evidence(h: AgentH, h_store: Store):
    """最重要的一条：无引用断言必须报 unsupported_claim(error)，且 evidence 含实际值。"""
    bad = clean_claim()
    bad["citations"] = []
    inject_raw_document(h_store, document_row("0001", [bad]))

    res = h.review("0001")
    f = only_finding(h_store, "0001", "unsupported_claim")
    assert f["level"] == "error"
    assert f["target"] == "claim-1"
    assert f["evidence"].strip(), "审校发现必须带证据"
    assert "citations" in f["evidence"], "evidence 必须写清触发它的实际值（citations=[]）"
    assert f["round"] == 1 and f["status"] == "open"
    assert res["error_count"] == 1 and res["verdict"] == "rejected"
    assert len(res["new_findings"]) == 1
    # 这份稿件本身不合 schema ⇒ 连状态都写不进去。此时必须如实报告，
    # 而不是假装审校流程正常结束（发现照样落库了）。
    assert res["status_updated"] is False
    assert res["status_error"] and "citations" in res["status_error"]


def test_review_reports_a_cross_check_claim_without_disclaimer(h: AgentH, h_store: Store):
    """负控：`cross_check` 缺「不构成证明」声明 ⇒ overclaim + error。"""
    bad = overclaim_claim(with_disclaimer=False)
    bad["text"] = "数值抽样支持该结论。"
    inject_raw_document(h_store, document_row("0001", [bad]))

    res = h.review("0001")
    f = only_finding(h_store, "0001", "overclaim")
    assert f["level"] == "error"
    assert "disclaimer" in f["evidence"]
    assert res["verdict"] == "rejected"


def test_review_reports_a_disclaimer_that_is_not_the_controlled_one(h: AgentH, h_store: Store):
    """跨层：声明写了、但不是受控那一句 ⇒ `uncontrolled_disclaimer`，kind 必须语义正确。

        为什么这条要单独钉（2026-10-15）：`uncontrolled_disclaimer`（2026-10-13 加）
        漏登记进了 `review_tools._H_FINDING_KIND_OF_CA_CODE`，而那张表的兜底是
        `garbled` ⇒ "声明不是受控那句"被静默读成"表述无法解析"，
        而 `kind` 是审校分档的判据。与 G 侧同族、故障形态相反（G 侧当场抛 `KeyError`）。
        这里断言的是 `kind` 本身，所以兜底那条路一旦复辟，这条就红。"""
    bad = clean_claim()
    # 串档：拿 `proof_review` 的受控声明去配 `cross_check`
    # （`clean_claim` 其余各栏都合规，所以这一条发现是唯一变量）。
    bad["disclaimer"] = PROOF_REVIEW_DISCLAIMER
    seed_document(h_store, "0000", [bad])

    res = h.review("0000", dependencies=[])
    rows = [
        f for f in findings_of(h_store, "0000")
        if "code=uncontrolled_disclaimer" in str(f.get("message") or "")
    ]
    assert len(rows) == 1, rows
    f = rows[0]
    assert f["kind"] == "unsupported_claim", f      # 旧形态在这里是 `garbled`
    assert f["level"] == "error"
    assert f["target"] == "claim-1"
    assert "disclaimer" in f["evidence"]
    assert res["verdict"] == "rejected"
    # 兜底路（garbled）没被走到 —— 声明不对不是"读不懂"。
    assert findings_of(h_store, "0000", kind="garbled") == []


def test_review_reports_overclaim_wording_in_a_cross_check_claim(h: AgentH, h_store: Store):
    """负控：`cross_check` 正文写「已证明」⇒ overclaim + error（这份稿件 schema 合法！）。"""
    seed_document(h_store, "0000", [overclaim_claim()])
    res = h.review("0000")
    f = only_finding(h_store, "0000", "overclaim")
    assert f["level"] == "error"
    assert "已证明" in f["evidence"]
    assert res["error_count"] == 1 and res["verdict"] == "rejected"
    # schema 合法 ⇒ 状态能落地：error 未修 ⇒ in_review
    assert res["status_updated"] is True and res["status"] == "in_review"
    assert h_store.rows("documents")[0]["status"] == "in_review"


def test_review_reports_a_negative_claim_without_negation_kind(h: AgentH, h_store: Store):
    """负控：否定型断言未分类 ⇒ missing_negation_kind + error。"""
    bad = clean_claim()
    bad["text"] = "该推广不成立。"
    bad["is_negative"] = True
    bad["negation_kind"] = None
    inject_raw_document(h_store, document_row("0001", [bad]))

    res = h.review("0001")
    f = only_finding(h_store, "0001", "missing_negation_kind")
    assert f["level"] == "error"
    assert "negation_kind" in f["evidence"]
    assert res["verdict"] == "rejected"


# ============================================================ [6] 依赖分级（FC-13）


def test_review_grades_dependencies_both_ways(h: AgentH, h_store: Store):
    """FC-13 两个方向都要断言：已知边界=warning，没交代=error。"""
    seed_document(h_store, "0000", [clean_claim()])
    add_dep(
        h_store,
        "0000",
        used_by="doc:0000#claim-1",
        status="external_unavailable",
        reason="companion book 不在本项目可得范围内（Remark 1.6 自己这么说）",
    )
    add_dep(
        h_store,
        "0001",
        used_by="doc:0000#claim-1",
        status="dangling",
        reason="引了但还没找到来源",
    )
    res = h.review("0000")
    by_id = {f["target"]: f for f in findings_of(h_store, "0000", kind="dangling_dep")}
    assert set(by_id) == {"0000", "0001"}
    assert by_id["0000"]["level"] == "warning", "已记录的已知边界不该报成 error（否则红灯会变噪音）"
    assert by_id["0001"]["level"] == "error", "悬空且没交代必须报 error"
    assert "已知边界" in by_id["0000"]["message"]
    # 计数必须按级别分列，且 error 的那条决定 verdict
    assert res["warning_count"] == 1 and res["error_count"] == 1
    assert res["verdict"] == "rejected"
    # 依赖没闭合 ⇒ 不许 accepted
    assert h_store.rows("documents")[0]["status"] == "in_review"


# ============================================================ [7] 三态


def test_dependency_check_is_three_state(h: AgentH, h_store: Store):
    """三态：没查 ≠ 查了没有。不许把"没查"读成"依赖都闭合"。"""
    seed_document(h_store, "0000", [clean_claim()])
    doc = h_store.rows("documents")[0]

    # ---- 纯函数层
    unchecked = RV.scan_document(doc)
    assert unchecked["dep_check"]["checked"] is False
    assert "没查" in unchecked["dep_check"]["reason"]
    assert unchecked["dep_check"]["open"] == [], "空列表是「没查」的结果，不是「都闭合」的证据"
    # 2026-10-17（业主「通过标准和 V 一样」）：通过要求语义层也判过 —— 只查依赖闭合
    # 还不够（工具面与这条纯函数入口同口径）。这里接一个"判过且一致"的替身。
    _judge = lambda claim, document: {"verdict": "consistent"}
    checked = RV.scan_document(doc, dependencies=[], semantic_judge=_judge)
    assert checked["dep_check"]["checked"] is True
    assert checked["findings"] == [] and checked["verdict"] == "accepted"

    # ---- AgentH 层：显式 dependencies=None
    res = h.review("0000", dependencies=None)
    assert res["dep_check"]["checked"] is False
    assert res["verdict"] != "accepted", "没查依赖就不许判 accepted"
    assert res["verdict"] == "unverified"
    assert "不能判 accepted" in res["reason"]
    assert h_store.rows("documents")[0]["status"] == "in_review"
    # 落盘的状态也不能是 accepted
    assert res["status"] == "in_review"


# ============================================================ [8] H 只读（工具面）


def test_h_tool_surface_is_read_only(h_store: Store):
    """H 的自由工具箱必须全部 `none`/`read` 或通用能力；写入口只能显式打开，被拒的要留痕。

    2026-10-24（业主裁定「通用能力根本不该出现谁能用这个说法」）：通用能力
    （`tools.UNIVERSAL_TOOLS`，例如据实为 `write_local` 的 `clock.timer_start`）
    不算"写入口"，它们对包括 H 在内的所有角色可用。判据本体在
    `agent_h.h_free_toolbox_accepts`，这一条是它在真实装配面上的读数。
    """
    from agentflow.agent_h import h_free_toolbox_accepts
    from agentflow.tools import UNIVERSAL_TOOLS

    reg = install_h_tools(h_store)
    surface = reg.describe()
    assert surface, "H 至少要有只读工具"
    assert all(h_free_toolbox_accepts(t["name"], t["side_effect"]) for t in surface)
    # 非通用能力的那一档仍然必须全是 none/read（否则"能改稿"就混进来了）。
    kept_as_read = [t for t in surface if t["name"] not in UNIVERSAL_TOOLS]
    assert all(t["side_effect"] in ("none", "read") for t in kept_as_read), kept_as_read
    assert {"review.scan_document", "review.list_findings"} <= {t["name"] for t in surface}
    # 通用能力那几件真的在面上（否则"所有人可拿"在 H 这里只是空话）；
    # 它们据实是 write_local，所以审批标记为真是对的 —— 这里不把"需审批"当泄漏。
    assert {"clock.timer_start", "clock.alarm_start", "clock.timer_cancel"} <= {t["name"] for t in surface}
    assert all(t["needs_approval"] is False for t in kept_as_read)

    refused = reg.refused_write_tools
    assert all(r["side_effect"] not in ("none", "read") for r in refused)
    assert not ({r["name"] for r in refused} & set(UNIVERSAL_TOOLS)), (
        f"H 把通用能力当写工具拒了：{sorted({r['name'] for r in refused} & set(UNIVERSAL_TOOLS))}"
    )
    assert len(surface) + len(refused) == reg.raw_surface_size, "被拒的工具必须有记录，不许静默丢弃"
    assert not ({t["name"] for t in surface} & {r["name"] for r in refused})

    # ---- 负控：过滤函数对"混进来的写工具"必须真的拒（而不是碰巧当前没有写工具）
    write_spec = ToolSpec(
        name="x.write",
        summary="s",
        params={"type": "object", "properties": {}},
        handler=lambda: None,
        side_effect="write_local",
        roles=("H",),
    )
    read_spec = ToolSpec(
        name="x.read",
        summary="s",
        params={"type": "object", "properties": {}},
        handler=lambda: None,
        side_effect="read",
        roles=("H",),
    )
    kept, refused2 = filter_readonly_h_surface([write_spec, read_spec])
    assert [s.name for s in kept] == ["x.read"]
    assert [r["name"] for r in refused2] == ["x.write"]
    assert refused2[0]["side_effect"] == "write_local"
    assert "修正者" in refused2[0]["reason"]

    # ---- fail-closed：被塞进一个写工具的 H 注册表必须拒绝启动
    poisoned = ToolRegistry(name="poisoned")
    poisoned.register(write_spec)
    with pytest.raises(ReviewError, match="既不是只读、也不是通用能力"):
        AgentH(h_store, tools=poisoned)

    # ---- review_tools 的默认注册面只读；写工具要显式 include_writers
    default_reg = ToolRegistry(name="review-default")
    RV.register(default_reg, store=h_store)
    # 2026-11-01：多一件 `review.scan`（业主「将 H 的所有机械扫描工具统一成一个方便 H
    # 使用」；判据 `tests/test_h_scan_is_one_entry.py`）。这一次同样是"认账"而不是放宽：
    # 它是 read，只读面仍是 none/read。
    # 2026-11-28（横切审计 `temp/audit-ghv` §6 第 5 条）：`review.scan_text_integrity`
    # 摘件 —— 六类字符就在 `review.scan` 的 `kinds=["text_integrity"]` 里（同一份实现），
    # 教法从 2026-11-01 起就写着"机械读数走一个入口"。这一格仍写死名单：少一件也要有人
    # 在这里认一次账（判据在 `tests/test_h_can_audit_text_integrity.py`）。
    assert default_reg.names() == ["review.list_findings", "review.scan",
                                   "review.scan_document"]
    assert all(s.side_effect in ("none", "read") for s in default_reg.for_role("H"))

    writer_reg = ToolRegistry(name="review-writers")
    RV.register(writer_reg, store=h_store, include_writers=True)
    assert writer_reg.get("review.review_document").side_effect == "write_local"
    assert writer_reg.get("review.verify_fixes").side_effect == "write_local"
    assert writer_reg.get("review.list_findings").side_effect == "read"
    assert writer_reg.get("review.scan_document").side_effect == "none"


# ============================================================ [9] H 只读（运行期）


def test_review_does_not_touch_knowledge_tables_and_only_changes_status(h: AgentH, h_store: Store):
    """运行期的只读：知识表逐字节不变；documents.json 的唯一变化点是 status。"""
    seed_document(h_store, "0000", [overclaim_claim()])
    before_knowledge = {n: (h_store.data / n).read_bytes() for n in KNOWLEDGE_FILES}
    docs_before = json.loads((h_store.data / "documents.json").read_text(encoding="utf-8"))

    res = h.review("0000")
    assert res["new_findings"], "这份稿件本来就该被抓到（否则本用例测不到变更）"

    for name in KNOWLEDGE_FILES:
        assert (h_store.data / name).read_bytes() == before_knowledge[name], f"{name} 被 H 改动了"
    docs_after = json.loads((h_store.data / "documents.json").read_text(encoding="utf-8"))
    changed: list[tuple[str, list[str]]] = []
    for rb, ra in zip(docs_before["rows"], docs_after["rows"]):
        diff = sorted({k for k in set(rb) | set(ra) if rb.get(k) != ra.get(k)})
        if diff:
            changed.append((str(rb.get("doc_id")), diff))
    # 2026-10-17（业主：「H 审过和通过是完全不同的状态」）：审校现在同一次事务里
    # 多写审核轴三字段（`review_verdict`/`reviewed_at`/`reviewed_by`）——
    # 这仍然是"只改这一行、不碰知识表、不碰 claims"，只是多记了"谁在什么时候判了什么"。
    # 2026-11-11（甲）：一次复审同时推进 `review_rounds`（轮次账跟着复审走）——
    # 变化点因此多这一格；knowledge 表逐字节未动这条判据一个字没放宽。
    _AXIS = ["review_verdict", "reviewed_at", "reviewed_by",
             # 2026-12-15：判词钉住被审论文正文本体的 sha / 路径（G↔H 同型于 F↔V）
             "reviewed_paper_sha256", "reviewed_paper_path"]
    assert changed == [("0000", sorted(_AXIS + ["status", "review_rounds"]))], (
        f"变化点不止 status＋审核轴＋轮次：{changed}")
    assert docs_after["rows"][0]["claims"] == docs_before["rows"][0]["claims"], "H 不许改 claims"


# ============================================================ [10] 去重


def test_review_dedups_findings_on_the_second_run(h: AgentH, h_store: Store):
    """连跑两次：第二次全部按 (kind,target,message) 去重，发现行数不增。"""
    seed_document(h_store, "0000", [overclaim_claim()])
    first = h.review("0000")
    assert len(first["new_findings"]) == 1 and first["duplicate_skipped"] == 0
    n_before = len(h_store.rows("review_findings"))

    second = h.review("0000")
    assert second["duplicate_skipped"] > 0
    assert second["new_findings"] == []
    assert len(h_store.rows("review_findings")) == n_before
    assert second["round"] == 2, "第二次审校必须是新一轮（轮次靠库里的既有事实递增）"


# ============================================================ [11] 复审：fixed / open


def _seed_overclaim_and_review(h: AgentH, st: Store, doc_id: str = "0000") -> dict:
    seed_document(st, doc_id, [overclaim_claim()])
    res = h.review(doc_id)
    assert res["error_count"] == 1
    return res["new_findings"][0]


def test_verify_fixes_marks_a_genuinely_fixed_finding_as_fixed(h_store: Store):
    """正向：真修好了 ⇒ resolved，finding 置 fixed，状态停在 `in_review` 等一次重审。

    ## 为什么不是"文档回归 accepted"（`R-59`，`draft/28` §161.4 / §172）

    本用例原来断言 `verify_fixes` 之后 `documents[0]["status"] == "accepted"`。那正是被修掉的形态：G 改稿之后内容哈希变了，而签名台账里那条钉的是旧版本 ——
    复审把状态置回 accepted，于是留下"状态 accepted + 签名钉旧版"，`verify_all` 报 `stale_signature`（"改稿之后旧审批不许沿用"）。

    现在的口径：`verify_fixes` 只在"台账里有签名钉住当前这一版"时才置 accepted；否则置 `in_review` 并在 reason 里点名要重新 review。所以本用例分两步断言：①
    复审判
    accepted、发现置 fixed、状态停在 `in_review`（本用例的主题没变）；② 再走一次 `review`（H 的唯一签发入口）⇒ 状态 accepted 且签名钉在当前这一版上。"""
    agent = AgentH(h_store)
    finding = _seed_overclaim_and_review(agent, h_store)
    g = AgentG(h_store)
    fixed = g.compose_claim(
        "数值抽样支持该结论。",
        citations=["lit:0000"],
        evidence_kind="cross_check",
        section="数值证据",
        claim_id=str(finding["target"]),
    )
    out = g.revise("0000", fixed_findings=[finding["finding_id"]], new_claims=[fixed], note="删掉过度声称")
    assert out["replaced_claim_ids"] == [finding["target"]]
    assert h_store.rows("review_findings")[0]["status"] == "fixed"

    res = agent.verify_fixes("0000", round_no=2)
    assert res["verdict"] == "accepted"
    assert [f["finding_id"] for f in res["resolved"]] == [finding["finding_id"]]
    assert res["still_open"] == [] and res["unresolved_findings"] == []
    assert h_store.rows("review_findings")[0]["status"] == "fixed"
    assert h_store.rows("documents")[0]["status"] == "in_review", (
        "改稿之后旧签名不许沿用 ⇒ 复审不能把状态置回 accepted（R-59）"
    )
    assert "不置 `accepted`" in res["reason"]

    # ② 重审一次（H 的唯一签发入口）⇒ accepted 且有签名钉住这一版
    from agentflow import signatures as SIG

    again = agent.review("0000", dependencies=[])
    doc_now = h_store.rows("documents")[0]
    recs, bad = SIG.read_ledger(SIG.ledger_path(h_store.root))
    assert bad == []
    assert again["verdict"] == "accepted" and doc_now["status"] == "accepted"
    assert SIG.signed_revision(doc_now, recs) is not None, "接受了却没有签名钉在当前这一版上"


def test_verify_fixes_keeps_an_unfixed_finding_open(h_store: Store):
    """负控：什么都没改 ⇒ still_open 非空、仍 open、verdict 是 revise_again。"""
    agent = AgentH(h_store)
    finding = _seed_overclaim_and_review(agent, h_store)

    res = agent.verify_fixes("0000", round_no=2)
    assert res["verdict"] == "revise_again"
    assert res["resolved"] == []
    assert [f["finding_id"] for f in res["still_open"]] == [finding["finding_id"]]
    assert res["still_open"][0]["level"] == "error"
    assert res["unresolved_findings"], "未解决的 error 必须被列出来"
    assert h_store.rows("review_findings")[0]["status"] == "open"
    assert h_store.rows("documents")[0]["status"] == "in_review"


def test_verify_fixes_updates_the_review_axis_on_an_already_accepted_document(
        h_store: Store) -> None:
    """真机 O9（2026-12-22）回归：accepted 后 `verify_fixes` 的正向判词必须落审核轴。

    现场：第 10 轮负支把 `documents.review_verdict` 写成「有毛病」；之后 H 多轮
    `review.verify_fixes` 返回 accepted / 成立、status_updated=true，`status` 与
    `review_rounds` 都进了，但 `_set_doc_status` 在 `cur == target` 且派生状态不变时
    提前 return ⇒ `review_verdict` / `reviewed_at` / `reviewed_paper_sha256` 一个都不写。
    收工门 `review_verdict` 闸读到旧「有毛病」⇒ blocker `review_verdict_not_accepted`
    ⇒ M `final_refused`（exit 5）。这里把现场原样造出来，正向 verify_fixes 后旧裁决
    必须被「成立」替换。
    """
    agent = AgentH(h_store)
    finding = _seed_overclaim_and_review(agent, h_store)
    g = AgentG(h_store)
    fixed = g.compose_claim(
        "数值抽样支持该结论。",
        citations=["lit:0000"],
        evidence_kind="cross_check",
        section="数值证据",
        claim_id=str(finding["target"]),
    )
    g.revise("0000", fixed_findings=[finding["finding_id"]], new_claims=[fixed],
             note="删掉过度声称")
    first = agent.verify_fixes("0000", round_no=2)
    assert first["verdict"] == "accepted"
    again = agent.review("0000", dependencies=[])
    assert again["verdict"] == "accepted"
    doc = h_store.rows("documents")[0]
    assert doc["status"] == "accepted" and doc["review_verdict"] == "成立", doc

    # 把第 10 轮负支留下的旧审核轴原样写回（status 仍 accepted）
    stale_at = "2026-12-22T00:00:40+08:00"
    with h_store.tx("documents", actor="test", note="simulate stale round10 axis") as tx:
        row = tx.find("documents", doc_id="0000")
        row["review_verdict"] = "有毛病"
        row["reviewed_at"] = stale_at
        row["reviewed_by"] = "agent-H"
        tx.upsert("documents", row)
    stale = h_store.rows("documents")[0]
    assert stale["status"] == "accepted" and stale["review_verdict"] == "有毛病", stale

    res = agent.verify_fixes("0000", round_no=3)
    after = h_store.rows("documents")[0]
    assert res["verdict"] == "accepted" and res["status"] == "accepted", res
    assert res["status_updated"] is True, res
    assert after["status"] == "accepted", after
    assert after["review_verdict"] == "成立", (
        "status 已 accepted 但 review_verdict 留在旧「有毛病」⇒ closing 必被 review_verdict 闸拦死", after
    )
    assert after["reviewed_at"] != stale_at, after
    assert after["reviewed_by"] == "agent-H", after


# ============================================================ [12] 终止性（没有计数器）


def test_verify_fixes_has_no_counter_triggered_terminal_state(h_store: Store):
    """error 一直不修、轮次再大 ⇒ 也不许由计数器判 `unresolved_review`（改前的行为）。

    2026-11-15 业主裁定逐字：「撤掉这个上限，一切由智能体自行决定，不做读数」。
    本用例替换旧的 `test_verify_fixes_terminates_as_unresolved_review`：
    旧断言是"跑到 `max_review_rounds` ⇒ `unresolved_review`"；新断言是这条终态
    不再由计数器产生 —— 同一份没修的稿，`round_no` 给到 500 也只判
    `revise_again`，`documents.status` 停在 `in_review`，而未解决项照旧逐条列出
    （"不受上限"不等于"可以隐藏"）。

    这不是放宽：旧用例里"列出未解决项"、"别隐藏"这两条判据一个字没动，
    只是把"哪一档终态"从"计数器说了算"改成"H 说了算"（下一条用例守 H 的那一档）。
    """
    agent = AgentH(h_store)
    finding = _seed_overclaim_and_review(agent, h_store)

    for round_no in (2, 3, 50, 500):
        res = agent.verify_fixes("0000", round_no=round_no)
        assert res["verdict"] == "revise_again", (
            f"第 {round_no} 轮仍不该有计数器终态：{res['verdict']}")
        assert res["status"] == "in_review"
        assert "轮数上限" not in res["reason"], res["reason"]
        assert len(res["unresolved_findings"]) == 1, "不许隐藏未解决的发现"
        unresolved = res["unresolved_findings"][0]
        assert unresolved["finding_id"] == finding["finding_id"]
        assert unresolved["kind"] == "overclaim" and unresolved["level"] == "error"
        assert h_store.rows("review_findings")[0]["status"] == "open"
        assert h_store.rows("documents")[0]["status"] == "in_review"


def test_h_can_explicitly_close_a_review_as_unresolved(h_store: Store):
    """保留能力：H 显式判 `unresolved_review` 时仍能落地，并逐条列出未解决项。

    这一档是"H 的判断"，不是"计数器到点了"：判据在调用方给的 `close_as` 上。
    删掉上限机制之后如果没有这一条，`unresolved_review` 这个终态在结构上就再也到不了 ——
    那是缩小了业主明确保留的那一格（「`unresolved_review` 保留为 H 可以自行选择的终态」）。
    """
    agent = AgentH(h_store)
    finding = _seed_overclaim_and_review(agent, h_store)

    res = agent.verify_fixes("0000", round_no=2, close_as="unresolved_review")
    assert res["verdict"] == "unresolved_review"
    assert "H 显式" in res["reason"] and "未隐藏" in res["reason"], res["reason"]
    assert len(res["unresolved_findings"]) == 1, "不许隐藏未解决的发现"
    unresolved = res["unresolved_findings"][0]
    assert unresolved["finding_id"] == finding["finding_id"]
    assert unresolved["kind"] == "overclaim" and unresolved["level"] == "error"
    assert h_store.rows("documents")[0]["status"] == "unresolved_review"
    assert res["status"] == "unresolved_review"


def test_verify_fixes_rejects_an_unknown_close_decision(h_store: Store):
    """负控：`close_as` 是受控词 —— 词表外的取值必须当场拒，不许静默当成"不收尾"。

    为什么要有这一条：`close_as` 是 H 的判断入口，写错一个词（或将来加了第二档）
    却静默落在"不收尾"上，H 会以为它已经交人复核了 —— 那是"没做成"与"做成了"
    折成同一个读数，正是三态纪律要禁的形态。
    """
    agent = AgentH(h_store)
    _seed_overclaim_and_review(agent, h_store)
    n_before = h_store.rows("documents")[0]["review_rounds"]

    with pytest.raises(ReviewError, match="close_as"):
        agent.verify_fixes("0000", round_no=2, close_as="capped")
    # 拒在写盘之前：轮次账一格都不许推进（否则一次被拒的调用也改变了盘上读数）。
    assert h_store.rows("documents")[0]["review_rounds"] == n_before
    assert h_store.rows("documents")[0]["status"] != "unresolved_review"


def test_verify_fixes_reopens_a_finding_marked_fixed_without_fixing(h_store: Store):
    """负控（防"用错方式修好"）：G 把发现标成 fixed 但问题仍在 ⇒ 重开，不认这笔账。"""
    agent = AgentH(h_store)
    seed_document(h_store, "0000", [clean_claim()])
    add_dep(
        h_store,
        "0000",
        used_by="doc:0000#claim-1",
        status="dangling",
        reason="引了但还没找到来源",
    )
    reviewed = agent.review("0000")
    finding = only_finding(h_store, "0000", "dangling_dep")
    assert reviewed["error_count"] == 1

    # G 谎报：只把状态标成 fixed，依赖一个字没动
    AgentG(h_store).revise("0000", fixed_findings=[finding["finding_id"]], note="我说修好了")
    assert h_store.rows("review_findings")[0]["status"] == "fixed"

    res = agent.verify_fixes("0000", round_no=2)
    assert res["resolved"] == [], "依赖仍然悬空，不该被算成 resolved"
    reopened = [f for f in res["still_open"] if f.get("reopened")]
    assert reopened and reopened[0]["finding_id"] == finding["finding_id"]
    assert h_store.rows("review_findings")[0]["status"] == "open", "谎报的 fixed 必须被重开"
    assert "仍然复现" in h_store.rows("review_findings")[0]["resolution_note"]
    assert res["verdict"] != "accepted"


# ============================================================ 其它


def test_verify_fixes_rechecks_the_dependency_set_the_caller_hands_it(h_store: Store):
    """复审必须能拿到与 `review` 同一份依赖清单，否则会把未刊依赖静默判成 fixed。

    实测缺口（2026-09-29，P3 台账）：依赖行挂在 `paper/main.tex#<label>` 上，
    而 `dependencies_for_doc` 只认 `used_by` 的 `doc:` 前缀 ⇒ 复审"从库里读"
    读到的是空集，于是上一轮如实报出的 `dangling_dep`（`external_unavailable`）
    会被判成 `resolved ⇒ fixed` —— 把一个"已知拿不到的前提"静默宣告成"已解决"。

    两个方向都要断言，缺一个这条就是真空断言：
    ① 不传清单 ⇒ 那个缺口的形态复现（判成 fixed，本轮不算它 open）；
    ② 传了清单 ⇒ 同一份前提仍 open（复审维持"拿不到"这个事实）。
    """
    agent = AgentH(h_store)
    seed_document(h_store, "0000", [clean_claim()])
    add_dep(
        h_store,
        "0000",
        # 刻意挂在稿件之外的锚点上：这正是"复审自己去库里读就读不到"的那种依赖
        used_by="paper/main.tex#claim-1",
        status="external_unavailable",
        reason="未刊 companion 拿不到",
    )
    deps = h_store.rows("dependencies")

    reviewed = agent.review("0000", dependencies=deps)
    assert reviewed["warning_count"] == 1 and reviewed["error_count"] == 0
    finding = only_finding(h_store, "0000", "dangling_dep")

    blind = agent.verify_fixes("0000", round_no=2)
    assert [f["finding_id"] for f in blind["resolved"]] == [finding["finding_id"]], (
        "缺口的形态：复审读不到挂在外锚点上的依赖 ⇒ 如实报出的发现被判成 resolved"
    )
    assert blind["still_open"] == []

    honest = agent.verify_fixes("0000", round_no=2, dependencies=deps)
    assert [f["finding_id"] for f in honest["still_open"]] == [finding["finding_id"]]
    assert honest["still_open"][0]["status"] == "open"
    assert h_store.rows("review_findings")[0]["status"] == "open", "传了清单就不许被判成 fixed"
    assert "已知边界" in h_store.rows("review_findings")[0]["message"]


def test_review_and_verify_fixes_declare_dependencies_as_row_sequences():
    """声明面：三个动作的 `dependencies` 都必须声明成"行序列"，不是对象/字符串。

    这一格此前是 `_OBJ`（`review` / `verify_fixes`）与 `_ARR_S`（`review_report`），
    而实现侧交下去的都是 `[dict(d) …]` —— 于是"把依赖逐条交给 H"的派活
    会在参数门被判 `dependencies. 必须是对象，收到 array`。
    工具层四条声明一直写的是 array-of-objects，这里断言两层终于一致。
    """
    for action in ("review", "verify_fixes", "review_report"):
        spec = C.find_action("H", action)
        assert spec is not None, f"H 没有动作 {action}"
        dep = (spec.params.get("properties") or {}).get("dependencies")
        assert dep == {"type": "array", "items": {"type": "object"}}, (
            f"H.{action}.dependencies 的声明是 {dep!r}，与实现（行序列）不符"
        )


def test_agent_h_selftest_passes(h_store: Store):
    """`AgentH.selftest()` 就地冒烟：只读工具面 + 三态。"""
    seed_document(h_store, "0000", [clean_claim()])
    agent = AgentH(h_store)
    assert agent.selftest() == 0
    assert any("selftest" in line for line in agent.logs)


def test_h_selftest_turns_red_on_an_unexpected_write_tool(h_store: Store):
    """反真空：往落库代理里塞一件不在 `_H_WRITABLE_TOOLS` 里的写工具 ⇒ 自检必红。

    为什么要有这一条：`selftest` 改前把注册表里每个名字都当成"写工具"去对表，
    于是只读入口（`review.list_findings` / `review.scan*`，由同一个
    `include_writers=True` 装进来）把它顶成恒 1。修法只是"先按 side_effect 筛"——
    如果筛过头（把写工具也筛掉），这条负控会绿着放过一件不该有的写入口。
    所以这里塞一件真的 `write_local`，断言它必须被点名。
    """
    seed_document(h_store, "0000", [clean_claim()])
    agent = AgentH(h_store)
    agent.writers.register(ToolSpec(
        name="x.rogue_write", summary="s",
        params={"type": "object", "properties": {}},
        handler=lambda: None, side_effect="write_local", roles=("H",)))
    assert agent.selftest() == 1
    assert any("x.rogue_write" in line for line in agent.logs), agent.logs[-3:]


def test_review_rejects_an_unknown_document(store: Store):
    """负控：既没有论文正文、也没有那份台账行 ⇒ 审校必须报错（不是"没有发现 ⇒ accepted"）。

    2026-10-24 起这条负控的口径变了（业主裁定「H 审论文，`documents` 只是它的登记行」）：
    两条前提拆开判 ——

    - 正文在 + 台账行缺 ⇒ 照审（论文是真身，缺的只是登记行）：判据在新文件
      `tests/test_d42_h_reviews_the_paper_not_the_ledger_row.py` 的 ③；
    - 正文不在 + 台账行缺 ⇒ 真的没有对象可审 ⇒ 仍然抛（本用例）。

    所以本用例刻意用一个没有正文的工作区（`store`，不是 `h_store`）：
    它守的是"没东西可审时不许静默通过"这条更硬的方向。
    """
    with pytest.raises(ReviewError, match="不存在"):
        AgentH(store).review("0007")


def test_h_output_does_not_break_the_global_verify(h: AgentH, h_store: Store):
    """接线检查（N11）：H 的产出必须过 `verify` 的跨表检查，且不制造新的 error。

    `verify` 由另一路交付，它会自己重算"finding 是否指向真实稿件/是否带证据/
    稿件是否在还有未处置 error 时被标成 accepted"。这里锁住的是两侧口径一致：
    H 写下的每一行都必须是 verify 认得下的行。
    """
    from agentflow.verify import verify_all

    seed_document(h_store, "0000", [overclaim_claim()])
    res = h.review("0000")
    assert res["error_count"] == 1 and h_store.rows("documents")[0]["status"] == "in_review"
    errors = [(i.code, i.table, i.row_id, i.message[:70]) for i in verify_all(h_store).errors]
    assert errors == [], f"verify 在 H 的产出上报了 error：{errors}"


def test_verify_does_not_write_findings_of_its_own(h_store: Store):
    """复审不发明新账：发现是 `review` 的产出；状态没变时也不写盘。"""
    agent = AgentH(h_store)
    finding = _seed_overclaim_and_review(agent, h_store)
    n_before = len(h_store.rows("review_findings"))
    res = agent.verify_fixes("0000", round_no=2)
    assert len(h_store.rows("review_findings")) == n_before
    kinds = {f["kind"] for f in h_store.rows("review_findings")}
    assert kinds == {"overclaim"}
    # 它不是"没查"：仍然复现的发现照样被列出来（不许隐藏）
    assert [f["finding_id"] for f in res["still_open"]] == [finding["finding_id"]]
    # 这条发现本来就是 open ⇒ 没有状态需要改，于是一条也没写（"没做"≠"做了没结果"）
    assert res["finding_updates"] == []
    assert h_store.rows("review_findings")[0]["status"] == "open"
