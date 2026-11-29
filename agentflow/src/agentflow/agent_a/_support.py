"""A 智能体：文献搜索（`agent_a` 包内部件共用的小工具，口径与包入口同一份）。

职责（需求原文）：接收文献搜索请求清单 → 搜索 → 把文献下载到本地 → 维护文献表 → 把请求标记完成。
四个刻意的设计选择见 `agent_a/__init__.py` 的模块 docstring（此处不复制一份会漂的副本）。

本文件里唯一需要单独交代的：这里的东西都是「包内部件」——不进 import 面、不构成权限面，
所以改动它不需要动 `specs/a.py`；反过来说，任何"A 的动作"都不许写在这里（动作在
`agent_a/<动作>.py`，由 `capabilities.assert_capabilities()` 在导入期核对公开方法是否存在）。
"""
from __future__ import annotations
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence
from .. import dedup as D
from .. import interactions as X
from .. import schema as S
from .. import textutil as T
from ..store import Store, StoreError, lease_expired, make_lease
from ..agentspec import AgentBrief, AgentSpec
@dataclass
class ARunResult:
    processed: int = 0
    registered: int = 0
    duplicated: int = 0
    downloaded: int = 0
    download_failed: int = 0
    download_suspect: int = 0
    gave_up: int = 0
    skipped_reason: str | None = None
    outcome: str | None = None
    # ---- I7：本轮"取了哪条、为什么是它、有什么被跳过"的审计信息。
    # 没有这几个字段，I7 的效果无法从外部观察：外部只能看到"处理了 1 条"，
    # 看不到它是不是优先级最高的那条，也看不到高优先级的那条为什么没被取走。

    #: 本轮取到的请求代号；`None` 表示本轮没取到任何请求（原因见 `skipped_reason`）。
    request_id: str | None = None
    #: 该请求的优先级，原样取自行。这里不做任何"修正"：A 的职责是按优先级取任务，
    #: 不是替提交方决定优先级（那会让"谁提的"这件事在链路上丢失）。
    priority: str | None = None
    #: `interactions.priority_rank(priority)`。单独给出是因为判定"为什么它先被取走"
    #: 靠的是次序而不是字符串 —— 直接比较字符串会得到 `"high" < "low"` 这种错结论。
    priority_rank: int | None = None
    #: 提交方（审计线索：这件事是谁提的）。
    submitted_by: str | None = None
    #: 定序时队列里的待办条数。
    queue_pending: int = 0
    #: 因"租约未过期且 `claimed_by` 非空"而被跳过的条数（别人正在做）。
    #: 这是"高优先级就在队里却没被取走"的合法解释之一，必须能被外部看见 ——
    #: 否则运维只能看到"什么都没做"，无从判断是队列空了还是全被别人占着。
    skipped_lease_active: int = 0
    #: 因"租约未过期且 `claimed_by` 为空"而被跳过的条数（我们自己上次搜索
    #: 失败留下的退避租约，`retry_backoff_seconds`）。
    #: 与 `skipped_lease_active` 分开数：两者要等的对象不同（等别人 / 等自己），
    #: 处置也不同（换个 A 实例跑 / 什么都别做，到点自然重试）。压在一起会让运维
    #: 去找一个不存在的"另一个 A 实例"。
    skipped_lease_backoff: int = 0

    # ---- 这一次问了谁、问得怎么样（`providers` 那一格的读数）
    #
    # 为什么放在 `ARunResult` 而不是只活在 `search_literature` 的返回值里：
    # 真正去检索的是 `run_once` 这一轮，读数只有它拿得到；动作层再把它汇总
    # （队列里有更早的请求时，一次动作会跑好几轮，逐轮读数各不相同）。
    #: 这一轮真正去问的源名（取自请求行 `providers`）。空 = 第一态（按角色配置）。
    #: 用空列表而不是 `None` 表示"没点名"：这一格是"这一轮问了哪些源"的清单，
    #: "点名了但一个都没接上"由 `sources` 为空加上 `search_errors` 里的理由回答。
    providers_requested: list[str] = field(default_factory=list)
    #: 角色级接线上有哪些源（第一态用它说明"这一次用的是哪些源"）。
    role_providers: list[str] = field(default_factory=list)
    #: 逐源读数（形态照工具面 `search.literature` 的 `sources[]`）。
    #: 两态都有：点名了源的那一态来自 `MultiProvider` 的逐源统计，没点名的第一态来自
    #: `_search_along_wiring` 的逐源读数 —— 第一态不报的话，"某个源被限流"与"接线上的
    #: 源全都 0 命中"在动作读数上同形。"这一次有没有点名源"仍由 `providers_requested`
    #: 回答，不许用 `sources` 是否为空去推断。
    sources: list[dict] = field(default_factory=list)
    #: 成本读数（形态照工具面的 `cost`）：`provider_calls` 是这一轮向上游发了几次。
    cost: dict = field(default_factory=dict)

    # ---- 委托报告（报告是交付物，不是可选）
    #
    # 为什么这三格在 `ARunResult` 上而不是只写文件：调用方（主控 / D / H）读的是动作的
    # 返回，而不是去猜盘上有哪个文件。「报告在哪、里面两块各几条」必须随这次动作一起交回 ——
    # 否则"报告没写"与"报告写了但没被看到"在读数上同形。
    #: 报告落点（`reports/lit-<request_id>.md` 的绝对路径）；空串 = 没写（理由见 `report_error`）。
    report_path: str = ""
    #: 报告"已入库"那一块的条数。
    report_admitted: int = 0
    #: 报告"未入库"那一块的条数（含理由）。
    report_not_admitted: int = 0
    #: 报告写失败的原因（空串 = 没失败）。文献已经落库，报告失败不该把它判成失败。
    report_error: str = ""

    # ---- 全表待裁的按委托读数（2026-11-17 FX1：真机 lp-ball-3 的 30 条 blocker）
    #
    # 为什么每一轮都要填、而且按委托分组：A 的自动链路与提交闸原先只看"当前委托"
    # （`current_request_id` = 槽位号最大那一行所属的委托），于是新委托一开始，旧委托
    # 的 pending 对 A 就隐身了；而收工闸数的是全表 ⇒ 那 30 条既没人看见、也没人判。
    # 读数只有一份实现（`litstage.pending_all_delegations`），这里只负责搬运。
    #: 全表还有几条没判（跨委托；`judged_state == "pending"` 的总数）。
    pending_total: int = 0
    #: 按委托分组：`[{request_id, pending, slots, titles, current}]`（按委托号升序）。
    pending_by_delegation: list[dict] = field(default_factory=list)
    #: 这一轮认领下来的、还有待裁行的委托号（只在"队列里没有可领的检索请求"时填；
    #: 认领动作本身落 `lit.claim_pending` 事件，见 `run_once._claim_pending`）。
    claimed_delegations: list[str] = field(default_factory=list)
    #: 认领之后给调用方看的那一句：认领了谁、下一步怎么清（空 = 这一轮没认领）。
    claim_note: str = ""
    #: 全表待裁的一句话读数（2026-11-21 ASEARCH：真机 lp-ball-14 的 24 条 pending
    #: 在回执里没有一句话，M 只看到一个裸数字或什么都看不到）。`pending_total` 是数，
    #: 这一格是可照做的句子：几个委托、各剩几条、谁能清；0 也写成一句（不是空串）——
    #: "没有遗留"与"没报"必须分得开。
    pending_note: str = ""
    #: 收尾自驱（清表）的读数（2026-11-21，真机 lp-ball-15 的 `delegation_not_cleared`）：
    #: 这一拍自己把哪些"已判完、没清表"的委托 `lit.admit_all` 掉了，逐条带
    #: 清了几条 / 注册了几条 / 归档在哪；还有没判完的、被受控拒的也逐条点名。
    #: 读数形状见 `agent_a/clear_stage.py::_clear_stage_self_drive`。
    clear_stage: dict = field(default_factory=dict)
    #: 收尾自驱（未消化理由）的读数：这一拍给哪几条"确实消化过、processed 仍为假"
    #: 的 `literature` 行写了 `unprocessed_reason`，以及哪几条不能写、为什么。
    #: 口径见 `agent_a/clear_stage.py::_unprocessed_reason_self_drive`。
    unprocessed_reasons: dict = field(default_factory=dict)

    # ---- 落点身份（2026-11-26 LANDINGIDENT ②③）
    #
    # 为什么这两格在结果上、而不只是事件流里：`run_once` 的返回值是调用方（M / 父角色）
    # 唯一会读的东西。"没落"与"落了"必须在这一层就分得开 —— 改前的事故形态是
    # `duplicated=2` 而盘上多两份文件、行上一个字没动，返回值里看不出任何异常。
    #: 这一次"字节已在库、又下一份"被拦下的条数（0 = 没发生，或这一趟没有字节可谈）。
    landing_refused: int = 0
    #: 上面那几笔的逐条回执（谁 / 什么 URL / 现算 sha256 / 既有 path / 为什么没落）。
    landing_refused_items: list[dict] = field(default_factory=list)
    #: 这一次"同一份字节已经在这个文献号目录里 ⇒ 零写入"的条数（内容 sha 优先命中）。
    landing_reused: int = 0

    # ---- 候选入口的两档读数（2026-11-29 业主裁定）
    #
    # 一条检索回来的题录能不能进候选表，先要回答"它存在吗"与"它拿得到吗"
    # （`litstage.existence_problem` / `litstage.download_problem`）。答不上来的
    # 在入口就挡、零行落盘 —— 让它们进表只会把源侧问题转成下游的逐条判拒。
    # 这两格是"挡了几条"的读数；请求行的终局由它们决定（`download_unavailable`
    # 那一档落 `search_failed` = 下载不到）。
    #: 没有题录标识符（DOI/URL）被挡的条数（`not_found_unregistrable`）。
    not_found_unregistrable: int = 0
    #: 有题录、没有可下载地址被挡的条数（`download_unavailable`）。
    download_unavailable: int = 0
    #: 被入口挡掉的逐条读数（`{code, title, provider, doi}`；零行落盘）。
    entry_refused: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "processed": self.processed,
            "registered": self.registered,
            "duplicated": self.duplicated,
            "downloaded": self.downloaded,
            "download_failed": self.download_failed,
            "download_suspect": self.download_suspect,
            "gave_up": self.gave_up,
            "outcome": self.outcome,
            "skipped_reason": self.skipped_reason,
            "request_id": self.request_id,
            "priority": self.priority,
            "priority_rank": self.priority_rank,
            "submitted_by": self.submitted_by,
            "queue_pending": self.queue_pending,
            "skipped_lease_active": self.skipped_lease_active,
            "skipped_lease_backoff": self.skipped_lease_backoff,
            "providers_requested": list(self.providers_requested),
            "role_providers": list(self.role_providers),
            "sources": [dict(s) for s in self.sources],
            "cost": dict(self.cost),
            "report_path": self.report_path,
            "report_admitted": self.report_admitted,
            "report_not_admitted": self.report_not_admitted,
            "report_error": self.report_error,
            "pending_total": self.pending_total,
            "pending_by_delegation": [dict(g) for g in self.pending_by_delegation],
            "claimed_delegations": list(self.claimed_delegations),
            "claim_note": self.claim_note,
            "pending_note": self.pending_note,
            "clear_stage": dict(self.clear_stage),
            "unprocessed_reasons": dict(self.unprocessed_reasons),
            "landing_refused": self.landing_refused,
            "landing_refused_items": [dict(it) for it in self.landing_refused_items],
            "landing_reused": self.landing_reused,
            "not_found_unregistrable": self.not_found_unregistrable,
            "download_unavailable": self.download_unavailable,
            "entry_refused": [dict(it) for it in self.entry_refused],
        }
@dataclass
class ClaimOutcome:
    """`_claim()` 的结果：取任务这件事本身的结果，而不只是"取到的那一行"。

    为什么不让 `_claim()` 只返回 `dict | None`：一个 `None` 会同时表示几件处置完全不同的事
    （三态纪律要防的形态）：``pending == 0``（队列空，可以停）/ ``skipped_lease_active > 0``
    （有活但在别人手里）/ ``skipped_lease_backoff > 0``（有活但在我们自己的退避租约里，
    处置是"什么都别做，到点自然重试"）/ ``gave_up > 0``（都超了重试上限，终局）。
    压成一个 `None` 的后果是误导运维：看到 `skipped_reason="no_pending_request"` 会以为队列空了，
    而队列里其实躺着一条 high 优先级请求在等租约被修好。所以 `skipped_reason` 逐个命名。
    """

    #: 取到的请求（已置 claimed_by / lease_until / attempts+=1）；没取到时为 `None`。
    request: dict | None = None
    #: 定序时队列里的待办条数。
    pending: int = 0
    #: 租约未过期且 `claimed_by` 非空 ⇒ 跳过的条数（"别人正在做"）。
    skipped_lease_active: int = 0
    #: 租约未过期且 `claimed_by` 为空 ⇒ 跳过的条数（"我们自己上次失败的退避"）。
    skipped_lease_backoff: int = 0
    #: 本轮当场放弃（attempts 用尽）的条数。
    gave_up: int = 0
    #: 没取到请求时的原因，取值见 `_claim` 的 docstring；取到时为 `None`。
    skipped_reason: str | None = None

    @property
    def claimed(self) -> bool:
        """是否取到了请求。不要用 `bool(self.request)` 代替：那会在别处再造一个判据。"""
        return self.request is not None
from .. import litstage as L  # noqa: E402

def _candidate_identity(title: Any, doi: Any) -> tuple[str, str | None]:
    """一条候选在"同一次委托"里的身份：(规范化标题, 规范化 DOI)。

    为什么两格都要规范化：候选行上存的是原始字符串，而同一次检索里同一个源
    可能把同一篇交回两次（大小写、URL 前缀、句末标点不同）。直接比原串会让
    "同一篇"又多堆一行，而堆出来的行在读数上与"真的又检索到一篇"同形。
    """
    return T.normalize(str(title or "")), D.normalize_doi(doi)


def _declined_reason_counts(rows: Iterable[dict]) -> dict[str, int]:
    """本次委托里没入库的候选行，按受控理由码分组计数（没给码的按状态记）。

    只数没入库的那些：`admitted` 的行没有"为什么没入库"这一格，把它们混进
    分布会让理由分布里出现一个不存在的理由。
    """
    out: dict[str, int] = {}
    for row in rows:
        status = str(row.get("status") or "")
        if status == "admitted":
            continue
        key = str(row.get("reason_code") or "") or f"status={status}"
        out[key] = out.get(key, 0) + 1
    return out


def _hits_reading(hits: int, rows: Sequence[dict], *, registered: int) -> str:
    """「检索到几条、入库几条、几条还待裁、其余为什么没入」的一句话读数。

    为什么它必须进 `last_error`：`search_requests.outcome` 的词表是禁改区契约
    （`schema.SEARCH_OUTCOMES`），里面没有"找到了但一条都没入库"这一档 ——
    那种情形只能落在 `no_results` 上。不补一句读数的话，它与"一条都没检索到"
    在盘上完全同形：审计读数就是 `registered=0` / `outcome=no_results`，
    而同一次的三条候选其实全被本地重叠闸拒收（`overlap_without_new_content`）。

    读数里必须有"命中数"与"理由码分布"两格：只给一个总数答不出"是被挡了
    还是丢了"，只给理由分布答不出"一共找回几条"。

    还要有 `待裁 N 条`：A 的自动链路不再能整批入库（候选没有 `relevance` 就进不了库），
    于是"入库 0 条"最常见的原因是"这几条还在等 A 逐条判" —— 不写这一格，它就会与
    "全被重叠闸挡掉"同形。
    """
    declined = _declined_reason_counts(rows)
    distribution = ("、".join(f"{code}={n}" for code, n in sorted(declined.items()))
                    or "无（候选行还停在 pending）")
    waiting = sum(1 for row in rows if L.judged_state(row) == "pending")
    return (f"检索命中 {int(hits)} 条、入库 {int(registered)} 条、待裁 {waiting} 条"
            f"（待裁的还没逐条判过：没有 relevance 进不了库）；"
            f"未入库理由分布：{distribution}")[:480]


def _auto_intake_declaration_refusal(store: Any, entry: dict) -> str:
    """自动入库这一笔的声明判据；返回空串 = 放行，否则是一句可落盘的理由读数。

    ## 为什么自动链路也要过这道判据（DGWIDE ②）

    改前这条路在事务里直接 `tx.upsert("literature", rowd, note=f"provider:…")`：
    声明闸（`search.register`）与候选链的准入依据（候选行 + 读过正文）它一条都不经过，
    于是检索队列可以绕开"只有用户点名的文献才可入库"。现在它过与
    `search.register` / `search.ingest_local` 同一份实现
    （`locallib.declaration_verdict`），未声明 ⇒ 不写 `literature`。

    ## 核对对象

    这一笔要收编的字节是 `_stage_download` 留在 staging 里的那份文件
    （`entry["download"]["_staged_path"]`，位于 `library/agentflow-stage-*`）。
    它的工作区相对路径就是核对对象；题录/未下载（没有 staged 字节）⇒ 没有文件可核
    ⇒ 与 `search.register(path=None)` 同口径拒。工作区外的 staged 路径 ⇒ 声明表达
    不了它 ⇒ 拒。声明在盘上但读不出来 ⇒ 第三态（unchecked），不折成"未声明"。

    ## 落在哪一档

    拒因写进 `fail_by_slot`，由 `litstage.decisions_from_plan` 落成候选行的
    `status="rejected"` + 受控 `reason_code="registration_failed"`
    （= 登记路径没有给出 lit_id，字面属实），`reject_reason` 逐字带
    `not_declared_reference` / `declaration_unreadable` 与"只当研究参考，不入库"。
    同时 `tx.info("declaration_refusal", …)` 在事件流里留一条只读读数。
    """
    from .. import locallib as LL

    if store is None:
        return ("not_declared_reference：没有 store ⇒ 用户声明也读不到 "
                "⇒ 这一条只当研究参考，不入库")
    staged = str((entry.get("download") or {}).get("_staged_path") or "").strip()
    rel = ""
    if staged:
        try:
            rel = Path(staged).resolve().relative_to(Path(store.root).resolve()).as_posix()
        except (OSError, ValueError):
            return (f"not_declared_reference：这一笔的字节不在工作区里（{staged}）"
                    "⇒ 用户声明表达不了它 ⇒ 这一条只当研究参考，不入库")
    verdict = LL.declaration_verdict(store.root, [rel] if rel else [])
    state = str(verdict["state"])
    declaration = str(verdict["declaration"])
    if state == LL.DECLARATION_UNREADABLE:
        return (f"declaration_unreadable：工作区根的 `{declaration}` 读不出来"
                f"（{verdict['problem']}）⇒ 声明状态是 unchecked（没查成，"
                "不是「用户没点名」）⇒ 这一条只当研究参考，不入库")
    if not rel:
        return ("not_declared_reference：这一条没有用户点名的工作区文件"
                f"（题录/未下载；声明在 `{declaration}`）"
                "⇒ 只当研究参考，不入库")
    undeclared = list(verdict["undeclared"])
    if undeclared:
        return (f"not_declared_reference：{rel} 没有被用户点名（声明在 "
                f"`{declaration}`）⇒ 只当研究参考，不入库")
    return ""


def _source_failure_reading(errors: Sequence[str], sources: Sequence[dict]) -> str:
    """「哪几个源失败了」的一句话读数（没有源失败时返回空串）。

    为什么有命中也要写：`outcome=ok` 只说"至少登记了一篇"，它答不出
    "这一问是不是还有源没交货"。不写这一格的话，"两个源被限流、第三个源交回 1 篇"
    与"三个源都正常、其中两个 0 命中"在盘上同形，而前者意味着这篇文献的证据面
    可能少了一半来源。
    """
    failed: list[str] = []
    refused: list[str] = []
    for s in sources:
        name = str(s.get("name") or "")
        if not name:
            continue
        if str(s.get("status") or "") == "failed":
            failed.append(name)
        if bool(s.get("refused")):
            refused.append(name)
    parts: list[str] = []
    if failed:
        parts.append(f"{len(failed)} 个源失败：{'、'.join(failed)}")
    if refused:
        parts.append(f"{len(refused)} 个源没把这一问发出去：{'、'.join(refused)}")
    if parts:
        return ("本次检索有 " + "；".join(parts)
                + "；其余源交回的结果已登记（这一条不是「检索正常」）")[:480]
    if errors:
        return ("本次检索有源级报错（逐源读数里没有失败行）："
                + "; ".join(str(e) for e in errors))[:480]
    return ""


#: 源侧确定性失败（同一个源重试不会变好，且我方无能力）：限流 / 被挡 / 凭证 / 死链。
#:
#: 这一档当场终局（`search_failed` = 下载不到）而不是按"网络抖动"退避重试：
#: 真机 `ode-cdc-p346` 20:22–20:34 的 `r-000020` 就是这样 —— 429 被当成"我方没做完"，
#: M 起了 240 秒计时器等冷却、到点再跑又被限流，循环烧预算。冷却秒数写进 `last_error`，
#: 等不等、换不换源由调用方看着读数决定，不由自动链路替它原地重打。
#: 其余档（`timeout` / `unreachable` / `server_error` / `unknown` / `http_*`）仍按可重试
#: 处理：读数同样写"下载不到"（不是 `no_results`），试满 `max_attempts` 才固化终局。
_SOURCE_TERMINAL_KINDS: tuple[str, ...] = (
    "rate_limited", "forbidden", "auth_failed", "not_found",
)


def _download_unavailable_reading(sources: Sequence[dict], errors: Sequence[str]) -> str:
    """源侧拿不到文件的那一句读数（空串 = 这一轮没有源级失败）。

    为什么必须叫「下载不到」：业主 2026-11-29 裁定 —— 源侧不通 / HTTP 错误 / 429 /
    超时 / 404 是"知道有这篇，但拿不到文件"，不许写成 `no_results`（"查无此文"），
    更不许写成"我们没做完"。这一句进 `last_error`，逐条带：哪一源、什么错、冷却多少秒
    （`providers.provider_cooldown_left` 是冷却表的唯一读数，不在这里另算一份）。
    """
    failed = [s for s in sources if str(s.get("status") or "") == "failed"]
    if not failed:
        return ""
    from .. import providers as P

    parts: list[str] = []
    for s in failed:
        name = str(s.get("name") or "")
        kind = str(s.get("error_kind") or "") or "unknown"
        # 逐字保留失败原文（含异常类型）：`errors[]` 那一行是 `<源名>: <类型>: <原文>`，
        # 与 `search.register` / 事件流里留下的同一形；逐源读数里的 `error` 少那一截。
        raw = next((str(e) for e in errors if str(e).startswith(f"{name}:")), "")
        err = (raw or f"{name}: {str(s.get('error') or '').strip()}")[:180]
        left = P.provider_cooldown_left(name)
        cooldown = (f"冷却 {left:.0f} 秒" if left > 0
                    else "该源不在限流冷却期（不是限流档）")
        parts.append(f"{err}（{kind}；{cooldown}）")
    text = ("下载不到：" + "；".join(parts)
            + "。这是源侧拿不到文件（不是「查无此文」，也不是「我们没做完」）；"
              "等冷却或换源/换术语后重问才算新的一问。")
    return text[:500]


def _keeps_failure_history(row: dict) -> bool:
    """这一行上已有的 `last_error` 是不是失败原文（是 ⇒ 成功路径不许清掉它）。

    判据的真身只有一处：`tools/search_tools.py::_keeps_failure_history`。
    `search.register` 的 `_link_request` 与本文件的成功路径回答的是同一个问题，
    不是两个问题 —— FIX429 把"成功登记不擦史"实现在工具层之后，`done=False`
    的退避行仍会在本文件这一条路上被重新擦成 `None`（r-000004 就是这一形），
    于是盘上出现"一处保留、一处擦"：两处看起来都合法，而"最近一次失败"被
    后一条路径抹掉。

    所以这里只做惰取转发，不复制那两行 `outcome`/`done` 判断 —— 复制出去就是
    第二份规则，必然漂，而漂的表现是静默擦史（不会报错）。惰取而不是模块级
    导入：与 `core.py::_not_sent_states` 同一条理由（不在导入期去碰工具层，
    免得凭空多一条导入边）。
    """
    from ..tools.search_tools import _keeps_failure_history as shared

    return bool(shared(row))


def _wanted_request_ids(request_ids: Sequence[str] | None) -> list[str]:
    """调用方点名的那些委托号（去空、去重、保序）。"""
    out: list[str] = []
    for raw in request_ids or ():
        rid = str(raw or "").strip()
        if rid and rid not in out:
            out.append(rid)
    return out


def _pending_scope(store: Any) -> dict:
    """全表待裁的按委托读数（唯一实现是 `litstage.pending_all_delegations`）。

    这一格是"旧委托的 pending 对 A 隐身"那条缺陷的出口：A 的每一轮都读全表，
    而不是只读"槽位号最大那一行所属的委托"。
    """
    return L.pending_all_delegations(store.rows("lit_candidates"))


def _fill_pending(store: Any, result: ARunResult) -> None:
    """把全表待裁读数落进这一轮的结果（每一轮都填；读不到就让它抛，不折成 0）。

    除了两个数字（`pending_total` / `pending_by_delegation`），还落一句人能照做的
    `pending_note`：0 条也写成一句话 —— "没有遗留"与"没报"必须分得开（2026-11-21
    ASEARCH：真机 lp-ball-14 的 24 条 pending 在交给召唤方的回执里一句话都没有）。
    """
    scope = _pending_scope(store)
    result.pending_total = int(scope.get("total") or 0)
    result.pending_by_delegation = [dict(g) for g in scope.get("by_delegation") or []]
    result.pending_note = (L.pending_scope_note(scope)
                           or "全表待裁 0 条：候选已逐条判完、逐委托提交清表。")


def _claim_pending(store: Any, actor: str, wanted: Sequence[str],
                   result: ARunResult) -> list[str]:
    """认领"还有待裁行的委托"（行上落认领 + `lit.claim_pending` 事件）并填 `claim_note`。

    `wanted` 空 ⇒ 认领全部还有 pending 的委托（真机那段"队列全 done、30 条没人判"
    就靠这一档被看见）；非空 ⇒ 只认领点名的那些。点名了却没有待裁行的，如实写进
    `claim_note`（"已判完或已清表"），不冒充成"清过了"。

    ## AL-11（2026-11-19）：认领要落在行上，不只落事件

    改前这里只 `tx.info("lit.claim_pending", …)`：事件是 append-only 的审计面，它答不了
    "这一批现在归谁"（不是"现在"）。两个 A 实例同时进来（队列空、还有 pending 行）时二者
    都"认领"同一批委托，盘上没有一处互斥 —— 而这正是审计要的那条读数。现在每一笔认领都过
    `litstage.claim_delegation`：租约还在别人手上 ⇒ 不写一个字节（`state="other"`），
    行上的 `claimed_by` / `lease_until` / `claimed_at` 就是"这一批归谁"的那一处。
    事件照旧写（可回放的那一半不丢），但它不再是唯一落点。
    """
    scope = _pending_scope(store)
    by = {str(g.get("request_id") or ""): g for g in scope.get("by_delegation") or []}
    targets = list(wanted) or list(by)
    claimed: list[str] = []
    denied: list[str] = []
    for rid in targets:
        if rid not in by:
            continue
        got = L.claim_delegation(store, rid, actor=actor)
        if got.get("claimed"):
            claimed.append(rid)
        else:
            denied.append(rid)
    clean = [rid for rid in targets if rid not in by]
    result.claimed_delegations = claimed
    note = ""
    if claimed:
        note = ("已认领 " + str(len(claimed)) + " 个还有待裁行的委托："
                + "、".join(f"{rid}={int(by[rid].get('pending') or 0)}" for rid in claimed)
                + "。这些行不在这一次自动链路里判：逐条 `lit.admit` 判收 / "
                "`lit.stage_reject` 判拒，再逐委托 `lit.admit_all` 提交（清表）。")
    if denied:
        note += (" " if note else "") + (
            "另一个 A 实例还持着这些委托（行上的租约未到期），这一轮不认领："
            + "、".join(denied) + "。")
    if clean:
        note += (" " if note else "") + (
            "点名但没有待裁行（已判完或已清表）：" + "、".join(clean) + "。")
    result.claim_note = note
    return claimed

from ..specs.a import SPEC  # noqa: E402,F401

