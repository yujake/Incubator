"""② 自拼 URL ⇒ 404：`cand` 路径只能用候选行记录的地址（C1FIX-DL，2026-11-23）。

## 现场读数（可复算）

`projects/sylow-1`（sid `2026-11-22e`，role=A）17 次 `search.download` 里 4 次是
猜文件名：

    https://kconrad.math.uconn.edu/blurbs/grouptheory/sylowthm.pdf   13:37:02  all_sources_failed
    https://kconrad.math.uconn.edu/blurbs/grouptheory/sylow.pdf      13:40:11  tls_cert
    http://kconrad.math.uconn.edu/blurbs/grouptheory/sylow.pdf       13:51:30  tls_cert
    http://fm.mizar.org/2007-15/pdf15-1/sylow.pdf                    13:53:42  http_404

而真名是 `sylowpf.pdf`（产品下载器下它 = ok=True / 200 / 279,580 B）。
`search.literature` 的候选本来就带 `pdf_url` / `landing_url` 两格，`lit.stage_add` 又会把
`pdf_url` 折进候选行的 `url`（`agents.litstage._top_up`）—— 所以"地址"从来不需要模型去猜。

## 改前为什么猜得出来

`_h_download` 的 `url` 是必填参数，`cand` 只用来"把回执记在哪条候选上"，两者之间
没有任何一致性校验 ⇒ 模型顺手写一个看起来像真的文件名，工具照发不误。

## 判据

| 判据 | 它要证明的事 |
|---|---|
| a | 候选有记录地址、`url` 就是它 ⇒ 照下（用的就是记录里那一份，不另起字段） |
| b | 候选有记录地址、`url` 是自拼的 ⇒ 受控拒 `url_not_from_candidate`，一个请求都不发、不写回执，并把记录地址回给模型 |
| c | 候选有记录地址、`url` 空着 ⇒ 用记录里的地址（`cand → pdf_url → landing_url → url` 那条链） |
| d | 候选没有记录地址（真机 slot 000055 的形状）⇒ 软警示 `url_source=unrecorded`，仍照下 |
| e | 没给 `cand`、地址不在任何候选记录里 ⇒ 软警示 `url_source=self_constructed`（不拒：下一段外部 URL 是合法用法） |
| f | 没给 `cand`、地址就是某条候选记录的 ⇒ 不警示（与 e 的负控配对） |
| g | 反真空：把裁决函数换成"一律放行" ⇒ b 必须红（拒它的就是那道裁决） |
"""

from __future__ import annotations

import hashlib
import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import fetch as F
from agentflow import litavail as LAV
from agentflow.conductor import calling_as
from agentflow.store import Store
from agentflow.tools import search_tools as ST
from agentflow.tools.base import ToolRegistry

RID = "r-000001"
RECORDED = "https://example.org/library/sylowpf.pdf"
GUESSED = "https://example.org/library/sylow.pdf"


class SpyDownloader:
    """注入的下载器：记下每一次被要求下载的地址，成功落一个最小文件。"""

    max_bytes = 50 * 1024 * 1024

    def __init__(self) -> None:
        self.calls: list[str] = []

    def download(self, url: str, dest_dir: pathlib.Path, filename_hint: str) -> F.FetchResult:
        self.calls.append(str(url))
        dest_dir.mkdir(parents=True, exist_ok=True)
        path = dest_dir / "paper.pdf"
        body = b"%PDF-1.4 stub"
        path.write_bytes(body)
        return F.FetchResult(ok=True, path=str(path), http_status=200, bytes=len(body),
                             sha256=hashlib.sha256(body).hexdigest())


def _ws(path: pathlib.Path):
    root = path / "ws"
    store = Store(root)
    store.init()
    spy = SpyDownloader()
    registry = ToolRegistry(name="c1fix-dl")
    ST.register(registry, store=store, downloader=spy, workspace=root, actor="agent-A")
    registry.bound_role = "A"
    return root, store, spy, registry


def _stage(registry, entries: list[dict]) -> dict[str, str]:
    """暂存候选，返回 `题名 -> 槽位`。`url` 就是候选行上记录的那个地址。"""
    with calling_as("t-c1fix-dl", "A"):
        res = registry.call("lit.stage_add", request_id=RID, entries=entries)
    assert res.ok, res.error
    return {str(x["title"]): str(x["slot"]) for x in res.unwrap()["staged"]}


def _entry(title: str, url: str = "") -> dict:
    return {"title": title, "doi": f"10.9/{abs(hash(title)) % 10 ** 6}", "provider": "stub",
            "year": 2024, "type_code": "J", "relevance": f"与本次检索相关（{title}）",
            "url": url}


def _ctx(root: pathlib.Path, store: Store, spy: SpyDownloader) -> "ST._Ctx":
    """直接造一个 `_Ctx`：`url` 空着那条支（c）过不了工具面的 schema，只能这样测。"""
    return ST._Ctx(workspace=root, store=store, downloader=spy, config={},
                   bound_actor="agent-A")


# ============================================================ a：记录地址照下


def test_a_a_recorded_url_is_downloaded_and_named(tmp_path) -> None:
    """a：`url` 就是候选行记录的地址 ⇒ 照下（地址原样、不另起字段）。"""
    root, store, spy, registry = _ws(tmp_path)
    slot = _stage(registry, [_entry("The Sylow Theorems", RECORDED)])["The Sylow Theorems"]

    with calling_as("t-c1fix-dl", "A"):
        res = registry.call("search.download", url=RECORDED, cand=slot)
    assert res.ok is True, res
    data = res.unwrap()
    assert spy.calls == [RECORDED], spy.calls
    assert not [w for w in data["warnings"] if w.startswith("url_source=")], data["warnings"]
    assert data["url"] == RECORDED, data


# ============================================================ b：自拼地址受控拒


def test_b_a_self_invented_url_bound_to_a_candidate_is_refused(tmp_path) -> None:
    """b：候选有记录地址、`url` 是猜的 ⇒ 受控拒；不发请求、不写回执、把记录地址回给模型。"""
    root, store, spy, registry = _ws(tmp_path)
    slot = _stage(registry, [_entry("The Sylow Theorems", RECORDED)])["The Sylow Theorems"]

    with calling_as("t-c1fix-dl", "A"):
        res = registry.call("search.download", url=GUESSED, cand=slot)

    assert res.ok is False, res
    assert res.meta.get("kind") == "url_not_from_candidate", res.meta
    assert res.meta.get("candidate_urls") == [RECORDED], res.meta
    assert res.meta.get("cand") == slot, res.meta
    assert spy.calls == [], (
        f"被拒的下载仍然发出了请求：{spy.calls} ⇒ 这个「拒」是纸面的"
    )
    assert LAV.receipts_by_slot(root).get(slot) is None, (
        "猜出来的地址不算「试过」⇒ 不许写 extract_failed 回执"
    )
    assert store.rows("literature") == []
    # 拒信要能直接照着做：把记录地址与"只给 cand"两条路都点出来
    assert RECORDED in str(res.error), res.error
    assert "cand=" in str(res.error), res.error


# ============================================================ c：url 空着 ⇒ 用记录里的


def test_c_an_empty_url_uses_the_candidate_record(tmp_path) -> None:
    """c：`url` 空着 ⇒ 用候选行记录的地址（`cand → pdf_url → landing_url → url` 那条链）。"""
    root, store, spy, _registry = _ws(tmp_path)
    row = {"slot": "000042", "batch": 1, "status": "pending", "request_id": RID,
           "title": "Sylow via record", "url": RECORDED}
    with store.tx("lit_candidates", actor="agent-A") as tx:
        tx.upsert("lit_candidates", row)

    res = ST._h_download(_ctx(root, store, spy), "", cand="000042")
    assert res.ok is True, res
    assert spy.calls == [RECORDED], spy.calls
    assert not [w for w in res.unwrap()["warnings"] if w.startswith("url_source=")]


def test_c2_the_pdf_url_is_preferred_over_landing_url_and_plain_url() -> None:
    """c2：同一行上三格都记着时，`pdf_url` 优先，其次 `landing_url`，最后 `url`。"""
    full = {
        "slot": "000001",
        "pdf_url": "https://example.org/a.pdf",
        "landing_url": "https://example.org/a",
        "url": "https://example.org/landing",
    }
    assert ST._candidate_urls(full) == [
        "https://example.org/a.pdf", "https://example.org/a", "https://example.org/landing",
    ]
    assert ST._resolve_candidate_download_url(full, "")[:2] == (
        "https://example.org/a.pdf", "candidate_pdf_url")
    only_landing = {"slot": "000002", "landing_url": "https://example.org/b"}
    assert ST._resolve_candidate_download_url(only_landing, "")[:2] == (
        "https://example.org/b", "candidate_landing_url")
    # 同一份地址的 http/https、大小写、末尾斜杠不算"自拼"
    same = {"slot": "000003", "url": "https://Example.org/x.pdf"}
    assert ST._resolve_candidate_download_url(same, "http://example.org/x.pdf/")[0] == (
        "https://Example.org/x.pdf")


# ============================================================ d：候选没记录地址


def test_d_a_candidate_without_a_recorded_url_warns_but_still_downloads(tmp_path) -> None:
    """d（真机 slot 000055 的形状）：候选只带题录、没有地址 ⇒ 软警示，仍照下。"""
    root, store, spy, registry = _ws(tmp_path)
    slot = _stage(registry, [_entry("Character Theory of Finite Groups")])[
        "Character Theory of Finite Groups"]

    with calling_as("t-c1fix-dl", "A"):
        res = registry.call("search.download", url=GUESSED, cand=slot)

    assert res.ok is True, res
    data = res.unwrap()
    assert spy.calls == [GUESSED], spy.calls
    assert any(w.startswith("url_source=unrecorded") for w in data["warnings"]), data["warnings"]
    assert not [w for w in data["warnings"] if "自拼" in w], (
        "候选本来就没有记录地址 ⇒ 这不是「与记录矛盾」，不该按自拼警示", data["warnings"])


# ============================================================ e/f：没给 cand 的软警示


def test_e_an_unbound_self_constructed_url_is_flagged_but_not_refused(tmp_path) -> None:
    """e：没给 `cand`、地址不在任何候选记录里 ⇒ 软警示（不拒：外部 URL 是合法用法）。"""
    root, store, spy, registry = _ws(tmp_path)
    _stage(registry, [_entry("Some paper", RECORDED)])

    with calling_as("t-c1fix-dl", "A"):
        res = registry.call("search.download", url=GUESSED)
    assert res.ok is True, res
    data = res.unwrap()
    assert spy.calls == [GUESSED], spy.calls
    assert any(w.startswith("url_source=self_constructed") for w in data["warnings"]), data["warnings"]
    assert any("自拼" in w and "404" in w for w in data["warnings"]), data["warnings"]


def test_f_an_unbound_url_that_matches_a_candidate_record_is_not_flagged(tmp_path) -> None:
    """f（e 的负控）：没给 `cand`、但地址就是某条候选记录的 ⇒ 不警示。"""
    root, store, spy, registry = _ws(tmp_path)
    _stage(registry, [_entry("Some paper", RECORDED)])

    with calling_as("t-c1fix-dl", "A"):
        res = registry.call("search.download", url=RECORDED)
    assert res.ok is True, res
    data = res.unwrap()
    assert not [w for w in data["warnings"] if w.startswith("url_source=")], data["warnings"]
    assert not [w for w in data["warnings"] if "自拼" in w], data["warnings"]


def test_f2_without_a_store_the_source_is_unknown_not_self_constructed(tmp_path) -> None:
    """三态：没配 store ⇒ `unknown`（判不了），不许折叠成 `self_constructed`（说它自拼）。"""
    root = tmp_path / "ws"
    root.mkdir()
    spy = SpyDownloader()
    registry = ToolRegistry(name="c1fix-dl-nostore")
    ST.register(registry, store=None, downloader=spy, workspace=root, actor="agent-A")
    registry.bound_role = "A"
    with calling_as("t-c1fix-dl", "A"):
        res = registry.call("search.download", url=GUESSED)
    assert res.ok is True, res
    assert not [w for w in res.unwrap()["warnings"] if w.startswith("url_source=")], res.unwrap()["warnings"]


# ============================================================ g：反真空


def test_g_anti_vacuum_letting_a_self_invented_url_through_is_red(
        tmp_path, monkeypatch) -> None:
    """g（反真空）：把裁决函数换成"一律放行" ⇒ b 必须红。

    没有这一条，b 的红色可能来自别的地方（比如下载器自己失败）。打桩点就是
    `search_tools._resolve_candidate_download_url` —— b 拒的就是它。
    """
    monkeypatch.setattr(ST, "_resolve_candidate_download_url",
                        lambda row, submitted: (str(submitted), "candidate_url", None))
    root, store, spy, registry = _ws(tmp_path)
    slot = _stage(registry, [_entry("The Sylow Theorems", RECORDED)])["The Sylow Theorems"]

    with calling_as("t-c1fix-dl", "A"):
        res = registry.call("search.download", url=GUESSED, cand=slot)

    assert res.ok is True, res
    assert spy.calls == [GUESSED], (
        "裁决被换成「一律放行」之后自拼地址仍被拦住 ⇒ b 的拒绝不是那道裁决给的（判据真空）"
    )
