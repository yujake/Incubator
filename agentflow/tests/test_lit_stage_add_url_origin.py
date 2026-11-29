# -*- coding: utf-8 -*-
"""① 候选行上的地址是从哪来的：洗白通道（C1FIX-URISRC，2026-11-23）。

## 现场（C1FIX-DL 实测 + 本路复核）

C1FIX-DL 给 `search.download` 加了「地址来源」层：`cand` 给了 ⇒ 只能用候选行记录的地址
（自拼的受控拒 `url_not_from_candidate`）。但候选行的 `url` 正是模型自己经
`lit.stage_add` 写进去的 —— 于是"先把自己拼的地址洗进候选行、再用 `cand=` 取它"
一道闸都不经过。真机 `projects/sylow-1`（sid `2026-11-22e`，role=A）17 次
`search.download` 里那 4 次猜文件名（`sylowthm.pdf` / `sylow.pdf` ×2 / mizar 的
`sylow.pdf`），走的正是这条路。

## 改后

`lit.stage_add` 的 entry 多一格自报的 `url_origin`（`provider` / `webpage` /
`self_constructed`），工具把每个带 `url` 的 entry 逐条记进
`data/lit_url_origins.jsonl`；`search.literature` 把这次 provider 真的报回来的
`pdf_url` / `landing_url` 记进同一份台账。两条事实一碰，才有"这地址是不是 provider
给的"这个读数：`search.download` 的收据带上 `url_origin=…`，而自报 `provider` 却
对不上台账的 entry 在写侧就受控拒（`url_origin_unverified`）。

## 判据

| 判据 | 它要证明的事 | 改前红在哪 |
|---|---|---|
| a | 正控：provider 报过的 `pdf_url` + 自报 `provider` ⇒ 暂存成功；下载照下、收据不带 `url_origin=` 警示 | 收据根本没有这一格 |
| b | 反真空：自拼地址 + 自报 `provider` ⇒ `lit.stage_add` 受控拒 `url_origin_unverified`，零行落盘、零台账记录 | 改前照收，下载再当"有记录"放行（洗白） |
| c | 透明化：不声明 ⇒ 按 `self_constructed` 记，下载收据点名 `url_origin=self_constructed` 且照下 | 改前收据不说地址是谁写的 |
| d | 合法用法不被硬闸挡：自报 `webpage` ⇒ 照收、照下，收据点名 `url_origin=webpage` | 改前没有这一档（也无法区分自拼与网页抽取） |
| e | 三态：没有来源记录的行（自动链路暂存 / 老行）⇒ 收据点名 `url_origin=unknown`、照下 —— 不许折成 `provider` | 改前无读数 |
| f | 反真空（证据判据）：把 `_origin_of` 打桩成"一律 provider" ⇒ b 的同一笔变绿（b 的红来自那道证据判据） | —— |
| g | 反真空（记账）：把 `record_provider_urls` 打桩成不写 ⇒ a 的暂存变红（a 的绿来自 `search.literature` 真的记了账） | —— |
| h | 洗白两次也不行：先以 `self_constructed` 进过台账的地址，再自报 `provider` 仍被拒（来源记录不是出处） | —— |
| i | 成功/失败两支都带读数：失败 `meta` 里有 `url_origin`（与 `url_source` / `cand` 同档） | —— |
| j | 工具面真的声明了这一格（enum 三档）且词表外的自报被参数门拒 | 改前 entry schema 里没有 `url_origin` |
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import fetch as F
from agentflow.conductor import calling_as
from agentflow.providers import Candidate
from agentflow.store import Store
from agentflow.tools import search_tools as ST
from agentflow.tools.base import ToolRegistry

RID = "r-000001"
RECORDED = "https://example.org/library/sylowpf.pdf"
INVENTED = "https://example.org/library/sylow.pdf"
PAGE = "https://example.org/notes/sylow.pdf"


class _StubProvider:
    """确定性检索源：报一条带 `pdf_url` 的候选，不联网。"""

    name = "stub"

    def __init__(self) -> None:
        self.candidates = [Candidate(
            title="The Sylow Theorems", year=2001, doi="10.9/sylow", authors=["A. Author"],
            venue="V", type_code="J", summary="摘要", pdf_url=RECORDED, landing_url=None,
            language="en", provider="stub", raw={"provider": "stub"},
        )]

    def search(self, topic, mode, description="", limit=10):
        return list(self.candidates)


class _SpyDownloader:
    """注入的下载器：记下每一次被要求下载的地址，成功落一个最小文件。"""

    max_bytes = 50 * 1024 * 1024

    def __init__(self, ok: bool = True) -> None:
        self.calls: list[str] = []
        self.ok = ok

    def download(self, url, dest_dir, filename_hint):
        self.calls.append(str(url))
        if not self.ok:
            return F.FetchResult(ok=False, kind="http_404", error="HTTP 404", url=str(url))
        dest_dir.mkdir(parents=True, exist_ok=True)
        path = dest_dir / "paper.pdf"
        body = b"%PDF-1.4 stub"
        path.write_bytes(body)
        return F.FetchResult(ok=True, path=str(path), http_status=200, bytes=len(body),
                             sha256=hashlib.sha256(body).hexdigest())


def _ws(path: pathlib.Path, *, ok: bool = True):
    root = path / "ws"
    store = Store(root)
    store.init()
    spy = _SpyDownloader(ok=ok)
    registry = ToolRegistry(name="c1fix-urisrc")
    ST.register(registry, store=store, downloader=spy, workspace=root,
                providers=[_StubProvider()], actor="agent-A")
    registry.bound_role = "A"
    return root, store, spy, registry


def _entry(title: str, url: str = "", *, origin: str | None = None) -> dict:
    entry = {"title": title, "doi": f"10.9/{abs(hash(title)) % 10 ** 6}", "provider": "stub",
             "year": 2024, "type_code": "J", "relevance": f"与本次检索相关（{title}）",
             "url": url}
    if origin is not None:
        entry["url_origin"] = origin
    return entry


def _stage(registry, entries: list[dict]) -> dict:
    with calling_as("t-c1fix-urisrc", "A"):
        return registry.call("lit.stage_add", request_id=RID, entries=entries)


def _slot_of(registry, entry: dict) -> str:
    res = _stage(registry, [entry])
    assert res.ok is True, res
    staged = res.unwrap()["staged"]
    assert len(staged) == 1, staged
    return str(staged[0]["slot"])


def _search(registry) -> None:
    """跑一次 `search.literature`：provider 报的 `pdf_url` 应当进来源台账。"""
    with calling_as("t-c1fix-urisrc", "A"):
        res = registry.call("search.literature", topic="sylow", provider="stub")
    assert res.ok is True, res
    assert res.unwrap()["count"] == 1, res.unwrap()


def _download(registry, url: str, slot: str):
    with calling_as("t-c1fix-urisrc", "A"):
        return registry.call("search.download", url=url, cand=slot)


def _ledger(root: pathlib.Path) -> str:
    path = root / "data" / "lit_url_origins.jsonl"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


# ============================================================ a：正控（provider 放行）


def test_a_a_provider_url_is_staged_and_downloaded_without_a_warning(tmp_path) -> None:
    """a：provider 报过的地址 + 自报 `provider` ⇒ 暂存成功、下载照下、收据无警示。"""
    root, _store, spy, registry = _ws(tmp_path)
    _search(registry)
    slot = _slot_of(registry, _entry("The Sylow Theorems", RECORDED, origin="provider"))

    res = _download(registry, RECORDED, slot)
    assert res.ok is True, res
    assert spy.calls == [RECORDED], spy.calls
    data = res.unwrap()
    assert not [w for w in data["warnings"] if w.startswith("url_origin=")], data["warnings"]
    assert data["url"] == RECORDED, data
    assert '"url_origin": "provider"' in _ledger(root), _ledger(root)


# ============================================================ b：反真空（自报 provider 必红）


def test_b_claiming_provider_for_an_invented_url_is_refused(tmp_path) -> None:
    """b：自拼地址 + 自报 `provider` ⇒ 受控拒；一行不写、台账里没有这一条。"""
    root, store, spy, registry = _ws(tmp_path)
    _search(registry)

    res = _stage(registry, [_entry("Invented", INVENTED, origin="provider")])

    assert res.ok is False, res
    assert res.meta.get("kind") == "url_origin_unverified", res.meta
    assert res.meta.get("count") == 1, res.meta
    assert store.rows("lit_candidates") == [], "拒了却仍然把候选行写进去了"
    assert INVENTED not in _ledger(root), "拒了却把来源记进台账"
    assert spy.calls == [], spy.calls


# ============================================================ c：透明化（不声明）


def test_c_an_undeclared_url_is_recorded_as_self_constructed(tmp_path) -> None:
    """c：不声明来源 ⇒ 按 `self_constructed` 记，下载收据点名它、仍照下。"""
    root, _store, spy, registry = _ws(tmp_path)
    slot = _slot_of(registry, _entry("Plain", INVENTED))

    res = _download(registry, INVENTED, slot)
    assert res.ok is True, res
    assert spy.calls == [INVENTED], spy.calls
    warnings = res.unwrap()["warnings"]
    assert any(w.startswith("url_origin=self_constructed") for w in warnings), warnings
    assert any("自己写的" in w for w in warnings), warnings
    assert '"url_origin": "self_constructed"' in _ledger(root), _ledger(root)


# ============================================================ d：webpage 合法用法


def test_d_a_webpage_url_is_accepted_and_named_in_the_receipt(tmp_path) -> None:
    """d：自报 `webpage` ⇒ 照收、照下，收据点名 `webpage`（合法用法不被硬闸挡）。"""
    _root, _store, spy, registry = _ws(tmp_path)
    slot = _slot_of(registry, _entry("From a page", PAGE, origin="webpage"))

    res = _download(registry, PAGE, slot)
    assert res.ok is True, res
    assert spy.calls == [PAGE], spy.calls
    warnings = res.unwrap()["warnings"]
    assert any(w.startswith("url_origin=webpage") for w in warnings), warnings
    assert "provider" in " ".join(warnings), (
        "webpage 那一档必须点明「它不在 provider 返回的地址里」，否则模型读不出这一档的意思")


# ============================================================ e：三态（没有来源记录）


def test_e_a_row_without_a_provenance_record_is_unknown_not_provider(tmp_path) -> None:
    """e：没有来源记录的行（自动链路 / 老行）⇒ 收据点名 `unknown`、照下，不许折成 provider。"""
    root, store, spy, registry = _ws(tmp_path)
    auto_url = "https://example.org/auto.pdf"
    with store.tx("lit_candidates", actor="agent-A") as tx:
        tx.upsert("lit_candidates", {
            "slot": "000042", "batch": 1, "status": "pending", "request_id": RID,
            "title": "Auto row", "url": auto_url})

    res = _download(registry, auto_url, "000042")
    assert res.ok is True, res
    assert spy.calls == [auto_url], spy.calls
    warnings = res.unwrap()["warnings"]
    assert any(w.startswith("url_origin=unknown") for w in warnings), warnings
    assert not [w for w in warnings if w.startswith("url_origin=provider")], warnings
    assert _ledger(root) == "", "没有 provider 报过它，台账不该凭空长出记录"


# ============================================================ f：反真空（证据判据）


def test_f_anti_vacuum_stubbing_the_evidence_makes_b_green(tmp_path, monkeypatch) -> None:
    """f：把 `_origin_of` 打桩成"一律 provider" ⇒ b 的同一笔变绿。

    没有这一条，b 的红色可能来自别的地方（例如参数门、或 stage_entries 自己炸）。
    """
    monkeypatch.setattr(ST, "_origin_of", lambda index, url: ("provider", "stub"))
    _root, store, spy, registry = _ws(tmp_path)

    res = _stage(registry, [_entry("Invented", INVENTED, origin="provider")])

    assert res.ok is True, res
    assert len(store.rows("lit_candidates")) == 1, "打桩之后仍被拒 ⇒ b 的拒绝不是那道证据判据给的"
    assert spy.calls == [], spy.calls


# ============================================================ g：反真空（记账）


def test_g_anti_vacuum_without_the_ledger_write_the_positive_control_goes_red(
        tmp_path, monkeypatch) -> None:
    """g：把 `record_provider_urls` 打桩成不写 ⇒ a 的暂存变红（a 的绿来自那次真的记账）。"""
    monkeypatch.setattr(ST, "record_provider_urls", lambda ctx, candidates: 0)
    _root, store, _spy, registry = _ws(tmp_path)
    _search(registry)

    res = _stage(registry, [_entry("The Sylow Theorems", RECORDED, origin="provider")])

    assert res.ok is False, res
    assert res.meta.get("kind") == "url_origin_unverified", res.meta
    assert store.rows("lit_candidates") == [], store.rows("lit_candidates")


# ============================================================ h：洗白两次也不行


def test_h_a_previous_self_constructed_record_does_not_back_a_provider_claim(tmp_path) -> None:
    """h：先以 `self_constructed` 进过台账的地址，再自报 `provider` 仍被拒。"""
    _root, store, _spy, registry = _ws(tmp_path)
    _slot_of(registry, _entry("First pass", INVENTED))          # 台账里已有 self_constructed

    res = _stage(registry, [_entry("Second pass", INVENTED, origin="provider")])

    assert res.ok is False, res
    assert res.meta.get("kind") == "url_origin_unverified", res.meta
    assert len(store.rows("lit_candidates")) == 1, (
        "第二次（谎报）那一笔也不许落行", store.rows("lit_candidates"))


# ============================================================ i：失败 meta 也有读数


def test_i_a_failed_download_reports_url_origin_in_meta(tmp_path) -> None:
    """i：失败 `meta` 里也有 `url_origin`（与 `url_source` / `cand` 同档）。"""
    _root, _store, _spy, registry = _ws(tmp_path, ok=False)
    slot = _slot_of(registry, _entry("Plain", INVENTED))

    res = _download(registry, INVENTED, slot)
    assert res.ok is False, res
    assert res.meta.get("url_origin") == "self_constructed", res.meta


# ============================================================ j：工具面声明了这一格


def test_j_the_entry_schema_declares_the_origin_field(tmp_path) -> None:
    """j：`entries[].url_origin` 在工具面上是三档 enum；词表外的自报被参数门拒。"""
    _root, _store, _spy, registry = _ws(tmp_path)
    props = registry.get("lit.stage_add").params["properties"]["entries"]["items"]["properties"]
    assert props["url_origin"]["enum"] == list(ST.URL_ORIGINS), props.get("url_origin")

    with calling_as("t-c1fix-urisrc", "A"):
        res = registry.call("lit.stage_add", request_id=RID,
                            entries=[_entry("Bogus", INVENTED, origin="provider_gave")])
    assert res.ok is False, res
    assert res.meta.get("kind") == "param_error", res.meta


def test_j2_a_direct_call_with_an_unknown_origin_is_refused(tmp_path) -> None:
    """j2：绕过工具面直调 handler 时，词表外的自报同样受控拒（不是静默按默认档收下）。"""
    _root, store, _spy, registry = _ws(tmp_path)
    ctx = ST._Ctx(workspace=store.root, store=store)
    res = ST._h_lit_stage_add(ctx, RID, [_entry("Bogus", INVENTED, origin="provider_gave")])
    assert res.ok is False, res
    assert res.meta.get("kind") == "bad_url_origin", res.meta
    assert store.rows("lit_candidates") == [], store.rows("lit_candidates")


# ============================================================ k：读侧闸不是死代码


def test_k_an_unverified_ledger_record_is_refused_at_download(tmp_path) -> None:
    """k：台账里落了 `declared_provider_unverified` 的行 ⇒ 下载侧再拒一次（纵深防御）。

    写侧（`lit.stage_add`）已经拒了谎报，所以这一档正常写不出来；但台账是文件，
    将来别的写者（或手改的盘）可能落进这一档 —— 读侧那一道不能是死代码。
    """
    root, _store, spy, registry = _ws(tmp_path)
    slot = _slot_of(registry, _entry("Plain", INVENTED))
    with (root / "data" / "lit_url_origins.jsonl").open("a", encoding="utf-8",
                                                        newline="") as fh:
        fh.write(json.dumps({"kind": "staged_url", "url": INVENTED,
                             "url_origin": "declared_provider_unverified",
                             "declared": "provider", "at": "t"}, ensure_ascii=False) + "\n")

    res = _download(registry, INVENTED, slot)

    assert res.ok is False, res
    assert res.meta.get("kind") == "url_origin_unverified", res.meta
    assert spy.calls == [], spy.calls


if __name__ == "__main__":  # pragma: no cover - 手动跑：python tests/test_lit_stage_add_url_origin.py
    raise SystemExit(pytest.main([__file__, "-q"]))
