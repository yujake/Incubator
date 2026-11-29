"""下载交接的回归测试：A 与 B 之间对"下载成功"的理解必须一致。

背景（真实缺陷，见 `realrun/RESULTS.md`）：
真实联网试跑时，一个以 `.pdf` 结尾的 URL 返回了 12.4 MB 的 HTML
（落地页/反爬页）。`fetch.py` 正确地把它标成了
`content_type_mismatch`，但 AgentA 仍记 `status="ok"`，于是 AgentB 照常去
抽取那个 HTML —— 把网页导航文字当成了"概念"。

也就是说：检测到了，但没有人消费这个结论。本文件把"必须消费"这一点固定下来，
防止以后有人把 status 又改回 "ok"。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from agentflow import conceptrows as CR
from agentflow.agent_a import AgentA
from agentflow.agent_b import AgentB
from agentflow.fetch import FetchResult
from agentflow.providers import Candidate

from conftest import add_literature, add_request, land_entry, set_request_done, sync_counters


# --------------------------------------------------------------------------- 替身


class StubProvider:
    name = "stub"

    def __init__(self, candidates=()):
        self.candidates = list(candidates)

    def search(self, topic, mode, description, limit):
        return list(self.candidates)


class MismatchDownloader:
    """模拟"HTTP 200 但拿到的是 HTML"的真实情况。

    这是 `HttpDownloader` 在 content-type 不符时的真实返回形状：
    `ok=True`（字节确实下全了）但 `error` 里带 `content_type_mismatch`。
    """

    def download(self, url: str, dest_dir: Path, filename_hint: str) -> FetchResult:
        dest = Path(dest_dir)
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / f"{filename_hint}.html"
        target.write_text("<!DOCTYPE html><html><body>cookie consent</body></html>", encoding="utf-8")
        data = target.read_bytes()
        return FetchResult(
            ok=True,
            path=str(target),
            http_status=200,
            bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            error="content_type_mismatch: text/html (URL 期望 .pdf；可能被代理/劫持或链接并非直链)",
        )


class NullExtractor:
    """抽取器替身：被调用即计数，用来断言"到底有没有去抽取"。"""

    def __init__(self):
        self.calls = 0

    def extract(self, doc, lit_id, meta):
        self.calls += 1
        return [], []


def _cand() -> Candidate:
    return Candidate(
        title="Elliptic curve cryptosystems",
        year=1987,
        doi="10.1090/s0025-5718-1987-0866109-5",
        authors=["N. Koblitz"],
        venue="Mathematics of Computation",
        type_code="J",
        summary="椭圆曲线密码系统。",
        pdf_url="http://example.invalid/koblitz.pdf",
        landing_url=None,
        language="en",
        provider="stub",
        raw={},
    )


def _agent_a(store, provider, downloader) -> AgentA:
    return AgentA(
        store,
        providers=[provider],
        downloader=downloader,
        config={"download": True, "max_downloads_per_request": 5},
    )


def _legacy_literature_without_bytes(store, request_id: str, url: str) -> str:
    """落一行"改前已入库、盘上没有字节"的存量文献（补下载这一支的对象）。

    ## 为什么不再走 `lit.admit` 造这一行（2026-11-20 ALITCONTENT）

    判收口径已经收紧成「读到正文才准入」（`litavail.ADMITTABLE_TIERS == (readable,)`），
    所以"仅题录"再也不能经判收入库 —— 那个状态今天只以改前的存量行存在
    （`test_a_admit_needs_read_content.py` 的 e 格：存量仅题录行仍读得出、只是不再进新库）。
    本用例测的是下载交接（`content_type_mismatch` 必须降级并保留字节），
    不是"谁准入了这一行"；让这一行按存量形态直接落盘，判据与产品口径各自钉各自的事。

    定位符（`download.url`）照真机存量行的形状写着：补下载失败时它仍是"这篇从哪来"
    的唯一读数（与 `litavail.locator_of` 同一份口径）。
    """
    doi = "10.1090/s0025-5718-1987-0866109-5"
    row = add_literature(
        store, "000000", title="Elliptic curve cryptosystems", doi=doi, year=1987,
        path=None, processed=False, source_request_ids=[request_id],
        dedup_key=f"doi:{doi}",
        download={"status": "skipped", "http_status": None, "bytes": 0,
                  "sha256": None, "error": "no_local_path", "url": url},
        sync=True,
    )
    return str(row["lit_id"])


def _legacy_admitted_candidate(store, slot: str, lit_id: str) -> None:
    """把第一轮暂存的那一槽标成"改前已判收"（admitted），让补下载那一支有对象。

    为什么需要这一步：自动链路按 Q16 只暂存，`fresh_entries` 会把"还停在 pending"
    的同身份候选剔掉 —— 那一轮根本不会去碰已在库的那一行。改前这条用例是用
    `lit.admit` 造出 admitted 的；新口径下那次判收必须带正文，而本用例的对象是
    "补下载把 HTML 落进一条没有字节的存量行"，不是"判收要不要正文"。
    所以这里直接把那一槽按存量形态标成 admitted（带 lit_id），不伪造任何抽读证据。
    """
    with store.tx("lit_candidates", actor="test", note="fixture_legacy_admitted") as tx:
        row = next(r for r in tx.rows("lit_candidates") if str(r.get("slot")) == str(slot))
        row["status"] = "admitted"
        row["lit_id"] = str(lit_id)
        row["relevance"] = "与本次检索直接相关（存量候选）"
        tx.upsert("lit_candidates", row, note="fixture_legacy_admitted")


# --------------------------------------------------------------------------- A 侧


def test_content_type_mismatch_downgrades_status_but_keeps_evidence(store):
    """A 必须把 content_type_mismatch 降级为独立状态，同时保留字节作为证据。

    断言三点：① 状态不再是 "ok"；② 证据字节仍然留盘（`download.evidence_path` 指向它、
    文件在、sha 对得上）；③ 计入 download_suspect 而不是 downloaded —— 否则统计会把
    "下到了网页"报成"下到了论文"。

    ## 2026-11-26 LANDINGIDENT ④ 换的是断言对象，不是放宽

    改前这里断言 `lit["path"]` 非空 —— 也就是"证据字节住进 `library/<文献号>/`、以
    `<stem>.html` 的形态和论文同住一格"。真机 2026-11-25 21:23:48 的现场就是它：一份
    2 020 B 的 AWS WAF challenge 页住进 `library/000001/`，而 `literature.path` 的语义
    是"这条文献的原件"。现在证据落 `downloads/rejected/`：`path` 为 None（不是原件）、
    证据文件仍在、sha 对得上、行上有 `evidence_path`，事件流里还有一条回执。断言比
    改前更强：既钉"留作证据"，又钉"不进文献命名空间"。

    改前红（Q16 落地后）：`res.registered == 1` 实得 0 —— 自动链路不入库、也不下载
    （没通过入库判断的候选不下载，而 Q16 之后一轮下来全部候选都停在待裁）。
    定性：判据过时（业主 2026-10-26 Q16：没逐条判过就禁止入库）。

    改后三点原样保留，只是"下到了网页"这件事挪到补下载那一趟量（Q16 刻意留的那个
    例外：已在库、缺文件的候选照样下载）。于是顺序是：跑一轮（只暂存）→ A 逐条判收
    （才有 literature 行）→ 再跑一轮（补下载把那份 HTML 落进那一行）。
    """
    a = _agent_a(store, StubProvider([_cand()]), MismatchDownloader())
    add_request(store, "r-0001")

    first = a.run_once()
    assert first.registered == 0 and first.download_suspect == 0, first.to_dict()
    assert store.rows("literature") == [], "Q16：还没判过 ⇒ 一行都不许入库"

    # 补下载的对象是一行"改前已入库、没有本地字节"的存量行（见两个 helper 的 docstring）。
    slot = str(store.rows("lit_candidates")[0]["slot"])
    legacy_id = _legacy_literature_without_bytes(store, "r-0001", _cand().pdf_url or "")
    _legacy_admitted_candidate(store, slot, legacy_id)
    set_request_done(store, "r-0001", False)
    res = a.run_once()
    assert res.registered == 0, res.to_dict()
    # ③ 两个计数都要对：可疑档只进 `download_suspect`，不许抬 `downloaded`。
    #    补下载那一支原来无条件 `downloaded += 1` 再额外加一格 suspect（B3，与新建行
    #    那一支口径不一致）⇒ 这一句曾恒红；2026-10-27 修好之后它回来了（修法就是把
    #    `downloaded += 1` 收进 `status == "ok"` 那一支）。
    assert res.downloaded == 0, "下到 HTML 不算成功下载"
    assert res.download_suspect == 1, "必须落在独立计数里，不能混进 downloaded"
    # 与计数无关的那一半仍然钉死：这一篇对 B 来说不是可读全文（见本文件下半场
    # `test_agent_b_skips_content_mismatch_literature`：B 见到 content_mismatch 必须跳过）

    lit = store.rows("literature")[0]
    assert lit["download"]["status"] == "content_mismatch"
    assert lit["download"]["error"].startswith("content_type_mismatch")
    # ② 证据字节：留着，但不许进 `<文献号>/`（那是文献原件的位置）。
    evidence = str(lit["download"].get("evidence_path") or "")
    assert evidence.startswith("downloads/rejected/"), evidence
    kept = store.root / evidence
    assert kept.is_file(), f"证据字节没被保留：{evidence}"
    assert lit["path"] is None, "证据字节不许当成文献原件（path 只指原件）"
    assert not [p for p in store.library.rglob("*")
                if p.is_file() and p.suffix.casefold() in (".html", ".htm")], \
        "网页/WAF 页不许落进 library/"
    assert hashlib.sha256(kept.read_bytes()).hexdigest() == lit["download"]["sha256"]
    # 留痕：谁、什么 URL、写到哪、为什么（事件流里能复算）。
    receipts = [e for e in store.read_events()
                if e.get("message") == "download.evidence_not_literature"]
    assert len(receipts) == 1, receipts
    assert receipts[0]["evidence_path"] == evidence
    assert receipts[0]["url"] == _cand().pdf_url
    assert receipts[0]["wrote_to"] == evidence


# --------------------------------------------------------------------------- B 侧


def test_agent_b_skips_content_mismatch_literature(store):
    """B 遇到 content_mismatch 必须跳过且标为已处理，并且绝不调用抽取器。

    两个都要断言到：不调用抽取器（否则网页文字会变成"概念"），
    以及标为已处理（否则这一行会永远堵在队首，每次 run 都重新领取）。
    """
    landing = land_entry(store, "<!DOCTYPE html><html><body>cookie consent</body></html>",
                        name="page.html")
    add_literature(
        store,
        "0000",
        title="Elliptic curve cryptosystems",
        path=landing,
        processed=False,
        dedup_key="doi:10.10/x",
        download={"status": "content_mismatch", "http_status": 200, "bytes": 52,
                  "sha256": "0" * 64, "error": "content_type_mismatch: text/html"},
    )
    sync_counters(store)

    extractor = NullExtractor()
    b = AgentB(store, extractor=extractor, extract_text=lambda p: (_ for _ in ()).throw(
        AssertionError("不该对 content_mismatch 的文件调用 extract_text")))
    res = b.run_once()

    assert extractor.calls == 0, "不得对非论文内容做抽取"
    assert res.unreadable == 1
    lit = store.rows("literature")[0]
    assert lit["processed"] is True, "必须标为已处理，否则永远堵住队列"
    assert "content_type_mismatch" in (lit["last_mine_error"] or "")
    # 概念行并表之后住 `statements`（`kind="concept"`）⇒ 读口走过渡层（老字段名投影）。
    assert CR.view(store, shape="legacy")["rows"] == [] and store.rows("relations") == []


def test_agent_b_still_processes_normal_downloads(store):
    """回归保护：跳过逻辑不能误伤正常的 ok 下载（避免"修 A 坏 B"）。"""
    from agentflow.extract import extract_text
    from agentflow.llm import OfflineFixtureExtractor

    landing = land_entry(store, "An abelian group is a group in which the commutative law holds.",
                        name="source.txt")
    add_literature(
        store, "0000", title="Normal paper", path=landing, processed=False,
        dedup_key="doi:10.10/normal",
        download={"status": "ok", "http_status": 200, "bytes": 62, "sha256": "0" * 64, "error": None},
    )
    sync_counters(store)

    b = AgentB(store, extractor=OfflineFixtureExtractor(), extract_text=extract_text,
               config={"seed_concepts": [{"name": "group", "definition": "a set with an operation"}]})
    res = b.run_once()

    assert res.processed == 1
    assert res.unreadable == 0
    assert store.rows("literature")[0]["processed"] is True
    # 概念行住 `statements`（`kind="concept"`），老字段名走过渡层的投影读口。
    assert any(c["name"] == "abelian group" for c in CR.view(store, shape="legacy")["rows"]), \
        "正常路径仍应抽到概念"


# --------------------------------------------------------------------------- 受控词表


def test_typo_in_download_status_is_rejected_loudly():
    """`download.status` 拼错必须在写入时炸出来，而不是静默放行。

    这是缺陷 #8 的复发路径：B 靠 `status == "content_mismatch"` 这个精确字符串决定
    跳过。若写成 `content-mismatch`，比较失败 → B 照常抽取 HTML → 网页文字变"概念"，
    而全程不会报任何错。所以把它纳入 schema 校验，让拼错变成硬失败。
    """
    import pytest

    from agentflow import schema as S

    for bad in ("content-mismatch", "contentMismatch", "html", "", "OK"):
        row = S.Literature(
            lit_id="0000", title="T", type="J", summary="", path=None,
            download={"status": bad},
        )
        with pytest.raises(ValueError, match="download.status"):
            row.validate()


def test_valid_download_statuses_are_accepted():
    """受控词表里的值都要能通过（避免"修过头"把正常值也拒了）。"""
    from agentflow import schema as S

    for good in S.DOWNLOAD_STATUSES:
        S.Literature(
            lit_id="0000", title="T", type="J", summary="", path=None,
            download={"status": good},
        ).validate()
    # 空 download（未尝试下载的历史行）也必须合法
    S.Literature(lit_id="0000", title="T", type="J", summary="", path=None, download={}).validate()


# --------------------------------------------------------------------------- 校验器侧的同一约定


def test_verify_flags_content_mismatch_without_evidence(store):
    """`verify` 必须报出"标了 content_mismatch 却没留证据字节"。

    缺陷 #8 的契约有两处要落地：① agent_b 依据 `status` 跳过；② 证据字节必须保留。
    只做①不做②，事后就无法回答"对方到底返回了什么"。一条约定需要两处执行，
    所以 schema 管词表、verify 管证据留存 —— 本用例守住后者。
    """
    from agentflow.verify import verify_all

    add_literature(
        store, "0000", title="T", path=None, processed=True,
        dedup_key="doi:10.1/x",
        download={"status": "content_mismatch", "http_status": 200, "bytes": 10,
                  "sha256": None, "error": "content_type_mismatch: text/html"},
    )
    codes = [i.code for i in verify_all(store).issues]
    assert "mismatch_without_evidence" in codes


def test_verify_is_quiet_when_mismatch_evidence_is_kept(store):
    """证据字节保留了（path 非空且文件在）时不该报警 —— 避免"修过头"制造噪音。"""
    from agentflow.verify import verify_all

    landing = land_entry(store, "<!DOCTYPE html><html>landing</html>", name="page.html")
    add_literature(
        store, "0000", title="T", path=landing, processed=True,
        dedup_key="doi:10.1/x",
        download={"status": "content_mismatch", "http_status": 200, "bytes": 35,
                  "sha256": "0" * 64, "error": "content_type_mismatch: text/html"},
    )
    codes = [i.code for i in verify_all(store).issues]
    assert "mismatch_without_evidence" not in codes
