# -*- coding: utf-8 -*-
"""`text.extract` 与 `citation_coverage` 的"真有全文"读路必须与 `store.library_path` 同答案。

## 改前的形状（STRICT-READ-PATHS 报的两处剩余宽容读路，2026-11-22）

`store.library_path`（写侧落地闸 / 工具面 / D 的读口）与 `litread.resolve_literature_path`
（B 的抽取入口 / 引文回验 / 审计）在业主裁定「旧工作区不必兼容」之后都已经严格：
旧形态（分目录 `<lit_id>/<名>`、带 `library/` 前缀）⇒ 「旧布局（不再支持）」。
`test_literature_path_read_paths_all_answer_like_library_path.py` 治了四条；还剩两条
不归那条路可改的文件：

| # | 读路 | 改前的宽容 |
|---|---|---|
| ① | `tools/text_tools._extract_impl`（`text.extract` 的正文读路） | `cand = ctx.workspace / p; p = cand if cand.exists() else p` —— 相对路径先试工作区，`library/…` 前缀与 `downloads/…` 都读得到 |
| ② | `tools/doc_tools.citation_coverage._has_fulltext`（`literature_with_fulltext` 那一格） | `(Path(library_root) / rel).exists()` —— 直接拼库根，旧分目录行只要文件还在就算"真有全文" |

## 本文件钉的（与两条 STRICT-READ 判据同一套口径）

a. 9 形态 × 两条读路逐格对拍：与 `store.library_path` 同答案 —— 旧形态/越界一律读不到，
   且受控读数逐字点名「旧布局（不再支持）」/「越出 `library/`」；合法形态读到的必须是
   `store.library_path` 那一份（`text.extract` 按返回的 `sha256` 核"读的是这一份"）；
   缺文件的合法形态读不到（不许说读到了）。
b. 正控：合法的扁平落点两条读路各自都还读得到（一条一条验，不是靠 a 的汇总）。
c. 反真空：把任一条读路改回改前的宽容实现 ⇒ a 当场红（两条各一条负控）。
"""
from __future__ import annotations

import hashlib
import itertools
import json
import pathlib
from dataclasses import dataclass

import pytest

from agentflow import schema as S
from agentflow.store import Store, StoreError
from agentflow.tools import build_for_role
from agentflow.tools import doc_tools as DT
from agentflow.tools import text_tools as TT

#: 扁平落点（`locallib.library_landing_name` 的形态：`<sha256[:12]>-<名>`）。
FLAT = "9f86d081884c-paper.txt"
#: 裸扁平（库里顶层、不含 `/`）—— `store.library_path` 认它（合法）。
BARE = "paper.txt"
#: 旧形态一：分目录 `<lit_id>/<名>`（真机 lp-ball-13 的 4 行、lp-ball-15 的 1 行）。
NESTED = "000000/paper.txt"
#: 旧形态二：多带一层库根 `library/<名>`（`table.update` 事故的写法）。
#: 注意：按工作区基准解它正好落在 `library/paper.txt`，而那份文件就是 `BARE` 那一份 ——
#: 改前 `_extract_impl` 的回退就是这样把它读回来的（夹具因此不必再造一份文件）。
PREFIXED = "library/paper.txt"
#: 旧形态一 + 二叠在一起。
TWO_LAYER = "library/000000/paper.txt"
#: 带 `./` 前缀的分目录形态（`store.library_path` 先剥 `./` 再判）。
DOT = "./000000/paper.txt"
#: 反斜杠写法（`store.library_path` 先把 `\` 归一成 `/` 再判）。
WIN = "000000\\paper.txt"
#: 越界写法：`library/../outside-secret.txt` 真有一份文件（"拒它不是因为没有文件"）。
ESCAPE = "../outside-secret.txt"
#: 扁平但盘上没有那一份（合法形态、文件不在）。
MISSING = "9f86d081884c-missing.pdf"
#: 工作区相对写法（`downloads/x`）且工作区里真有那一份：`store.library_path` 按
#: `library/downloads/x` 解 ⇒ 读不到；改前 ① 会按工作区基准把它读回来。
WORKSPACE_REL = "downloads/lit-0001.pdf.txt"

#: 旧布局的判词（逐字；与 `store.library_path` / `litread.RETIRED_LAYOUT_NOTE` 同一句）。
RETIRED_LAYOUT_NOTE = "扁平落点已退役"

MATRIX: tuple[tuple[str, str], ...] = (
    ("扁平", FLAT),
    ("裸扁平", BARE),
    ("分目录", NESTED),
    ("带前缀", PREFIXED),
    ("两层", TWO_LAYER),
    ("./ 前缀", DOT),
    ("反斜杠", WIN),
    ("越界", ESCAPE),
    ("缺文件", MISSING),
)

EXTRA: tuple[tuple[str, str], ...] = (
    ("工作区相对（downloads/）", WORKSPACE_REL),
)

#: 每一份夹具正文（字节数各不相同：`text.extract` 的 `sha256` 因此能分辨"读的是哪一份"）。
_BODY_FLAT = "扁平落点的正文。\n"
_BODY_BARE = "裸扁平名的正文，比上面那一份长一点点。\n"
_BODY_NESTED = "旧分目录里的正文。\n"
_BODY_OUTSIDE = "工作区外的文件（越界那条路要有一条真文件）。\n"
_BODY_DOWNLOADS = "下载目录里的正文（工作区相对那条路要有一条真文件）。\n"


# --------------------------------------------------------------------- 读数形状


@dataclass(frozen=True)
class Reading:
    """一条读路对这一条 `path` 的结论（两条读路统一成这一格形状）。

    * `reads` 非空 ⇒ 它真的会去读那一份绝对路径；
    * `refusal` 是受控读数的档：`legacy` / `escape` / `missing` / `""`（读到了）；
    * `text` 是那句受控读数（拒信 / `citation_coverage` 的 `gaps`）；
    * `digest` 非空 ⇒ 这一条读路自报"读到的正文"的 sha256（`text.extract` 的读数）。
    """

    reads: pathlib.Path | None
    refusal: str
    text: str = ""
    digest: str = ""


def _store_verdict(store: Store, rel: str) -> tuple[str, pathlib.Path | None]:
    """`store.library_path` 对这条 path 的结论：`(档, 绝对路径)`。"""
    try:
        got = store.library_path(rel)
    except StoreError as exc:
        kind = "bad" if RETIRED_LAYOUT_NOTE in str(exc) else "escape"
        return kind, None
    return "path", got


# --------------------------------------------------------------------- 夹具


def _put_files(store: Store) -> None:
    """把"每条 path 的盘上目标"都真写出来（好让"读得到/读不到"分得开）。"""
    for rel, body in ((FLAT, _BODY_FLAT), (BARE, _BODY_BARE), (NESTED, _BODY_NESTED)):
        path = store.library / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body.encode("utf-8"))
    # `ESCAPE` 按库基准解 = `library/../outside-secret.txt` = 工作区根下那一份。
    (store.root / "outside-secret.txt").write_bytes(_BODY_OUTSIDE.encode("utf-8"))
    # 工作区相对那一份：真文件在工作区（`downloads/`），不在 `library/` 下 ——
    # 改前 ① 的回退读的就是它。
    downloads = store.root / WORKSPACE_REL
    downloads.parent.mkdir(parents=True, exist_ok=True)
    downloads.write_bytes(_BODY_DOWNLOADS.encode("utf-8"))


def _put_row(store: Store, rel: str) -> None:
    """写一行 `literature`（`path=rel`）。

    不走 `store.tx`：`library/` 前缀那一类旧写法会被 `schema` 的写入闸拒 —— 而本判据要
    喂的正是"历史遗留的行"（真机上它们已经在表里了）。所以按读侧真正会看到的形状
    直接把快照写出来（与 `test_literature_path_read_paths_all_answer_like_library_path`
    同一手法）。
    """
    row = S.Literature(
        lit_id="000000", title="夹具：一条 path", type="J", summary="夹具",
        path=rel, processed=True, added_at=S.now_iso(),
        download={"status": "ok", "bytes": 1, "sha256": "a" * 64},
    )
    doc = {"schema_version": S.SCHEMA_VERSION, "rows": [row.to_dict()]}
    (store.data / "literature.json").write_text(
        json.dumps(doc, ensure_ascii=False) + "\n", encoding="utf-8", newline="")


@pytest.fixture
def make_ws(tmp_path: pathlib.Path):
    """造一个只含一行 literature 的工作区（`path=rel`），两条读路都吃它。"""
    counter = itertools.count(1)

    def build(rel: str) -> Store:
        store = Store(tmp_path / f"ws{next(counter)}")
        store.init()
        _put_files(store)
        _put_row(store, rel)
        return store

    return build


# ------------------------------------------------------------------ 两条读路


def _read_text(store: Store, rel: str) -> Reading:
    """① `text.extract`（背后是 `text_tools._extract_impl` → `_extract_target`）。"""
    reg = build_for_role("A", store=store, workspace_root=store.root).registry
    reg.bound_role = "A"
    res = reg.call("text.extract", path=rel)
    if res.ok:
        data = res.unwrap()
        return Reading(pathlib.Path(str(data["abs_path"])), "",
                       digest=str(data.get("sha256") or ""))
    kind = str(res.meta.get("kind") or "")
    text = str(res.error or "")
    if kind == "legacy_layout":
        return Reading(None, "legacy", text)
    if kind == "path_outside_library":
        return Reading(None, "escape", text)
    return Reading(None, "missing", text)


def _read_text_by_lit(store: Store, lit_id: str) -> Reading:
    """① 的 `lit_id` 那一支（`_target_path` 从 literature 行取 `path` 之后同一条落盘判据）。"""
    reg = build_for_role("A", store=store, workspace_root=store.root).registry
    reg.bound_role = "A"
    res = reg.call("text.extract", lit_id=lit_id)
    if res.ok:
        data = res.unwrap()
        return Reading(pathlib.Path(str(data["abs_path"])), "",
                       digest=str(data.get("sha256") or ""))
    kind = str(res.meta.get("kind") or "")
    text = str(res.error or "")
    if kind == "legacy_layout":
        return Reading(None, "legacy", text)
    if kind == "path_outside_library":
        return Reading(None, "escape", text)
    return Reading(None, "missing", text)


def _claim() -> dict:
    """一条引了 `lit:000000` 的断言（`citation_coverage` 只读 `citations`）。"""
    return {"claim_id": "c-1", "citations": ["lit:000000"]}


def _read_citation(store: Store, rel: str) -> Reading:
    """② `citation_coverage` 的 `literature_with_fulltext`（背后是 `_literature_fulltext_state`）。"""
    out = DT.citation_coverage(store.rows, [_claim()], library_root=store.library)
    gaps = "；".join(str(g) for g in (out.get("gaps") or []))
    if int((out.get("available") or {}).get("literature_with_fulltext", 0)) == 1:
        return Reading((store.library / rel).resolve(), "", gaps)
    if "退役" in gaps:
        return Reading(None, "legacy", gaps)
    if "越出" in gaps:
        return Reading(None, "escape", gaps)
    return Reading(None, "missing", gaps)


READERS: tuple[tuple[str, object], ...] = (
    ("① text_tools._extract_impl（text.extract）", _read_text),
    ("② doc_tools._literature_fulltext_state（citation_coverage）", _read_citation),
)


# ------------------------------------------------------------------ a 逐格对拍


def _cell_problems(label: str, rel: str, store: Store, reading: Reading) -> list[str]:
    """这一格"读路 vs `store.library_path`"的不一致之处（空 = 一致）。"""
    kind, got = _store_verdict(store, rel)
    tag = f"[{label}] {rel}"
    if kind == "bad":
        problems = []
        if reading.reads is not None:
            problems.append(f"{tag}: store 拒（形状非法），读路却读到 {reading.reads}")
        if reading.refusal != "legacy":
            problems.append(f"{tag}: 非法形状的档是 {reading.refusal!r}，不是 'legacy'"
                            f"（读数：{reading.text}）")
        if "退役" not in reading.text:
            problems.append(f"{tag}: 受控读数没说「{RETIRED_LAYOUT_NOTE}」：{reading.text!r}")
        return problems
    if kind == "escape":
        problems = []
        if reading.reads is not None:
            problems.append(f"{tag}: store 拒（越界），读路却读到 {reading.reads}")
        if reading.refusal != "escape":
            problems.append(f"{tag}: 越界的档是 {reading.refusal!r}，不是 'escape'"
                            f"（读数：{reading.text}）")
        if "越出" not in reading.text:
            problems.append(f"{tag}: 受控读数没说「越出 library/」：{reading.text!r}")
        return problems
    if got is not None and got.is_file():
        if reading.reads is None:
            return [f"{tag}: store 解析到 {got}（文件在），读路说读不到（{reading.text}）"]
        if reading.digest:
            want = hashlib.sha256(got.read_bytes()).hexdigest()
            if reading.digest != want:
                return [f"{tag}: 读路自报的 sha256 不是 store 解析到的那一份"
                        f"（{reading.digest[:12]} != {want[:12]}）"]
            return []
        if reading.reads != got:
            return [f"{tag}: 两条读路解析到不同文件：{reading.reads} != {got}"]
        return []
    if reading.reads is not None:
        return [f"{tag}: 盘上没有这一份，读路却说读到了 {reading.reads}"]
    if reading.refusal != "missing":
        return [f"{tag}: store 解析到 {got} 但盘上没有这一份（该记「文件不在」），"
                f"读路的档却是 {reading.refusal!r} —— 静默通过（读数：{reading.text}）"]
    return []


def _disagreements(build) -> list[str]:
    """9 形态 × 两条读路：与 `store.library_path` 不一致之处（空 = 逐格同答案）。"""
    problems: list[str] = []
    for label, rel in MATRIX + EXTRA:
        store = build(rel)
        for reader_name, reader in READERS:
            problems.extend(_cell_problems(f"{label}/{reader_name}", rel, store,
                                           reader(store, rel)))
    return problems


def test_a_the_two_read_paths_answer_like_library_path_cell_by_cell(make_ws):
    """a：9 形态 × 两条读路，逐格与 `store.library_path` 同答案。"""
    problems = _disagreements(make_ws)
    assert not problems, (
        "两条读路与唯一真身 `store.library_path` 给了不同结论：\n" + "\n".join(problems))


def test_a_the_old_layout_rows_really_are_on_disk(make_ws):
    """a（前提）：旧形态那几份文件真的在盘上 —— 拒它们是形状，不是"文件不在"。"""
    store = make_ws(NESTED)
    assert (store.library / NESTED).is_file(), "夹具没把旧分目录那份文件写出来"
    assert (store.root / PREFIXED).is_file(), (
        "夹具没写出「工作区基准」下的那一份 ⇒ 改前那条回退在读它这件事就证明不了")
    assert (store.root / TWO_LAYER).is_file()
    assert (store.root / "outside-secret.txt").is_file(), (
        "越界那条路要有一条真文件，否则'拒'可能只是'不存在'")
    assert (store.root / WORKSPACE_REL).is_file(), (
        "工作区相对那条路要有一条真文件，否则'拒'可能只是'不存在'")


def test_a_the_refusal_is_not_folded_into_file_missing(make_ws):
    """a（三态）：形状非法读不到的理由是「扁平落点已退役」，不是「文件不在」（处置相反）。"""
    store = make_ws(PREFIXED)
    text = _read_text(store, PREFIXED)
    assert text.reads is None, text
    assert text.refusal == "legacy", text
    assert "退役" in text.text, text
    assert "文件不存在" not in text.text, text
    cov = _read_citation(store, PREFIXED)
    assert cov.reads is None and cov.refusal == "legacy", cov
    assert "退役" in cov.text, cov


# ---------------------------------------------------------------- b 正控（两条各自）


def test_b_the_flat_landing_is_still_text_extractable(make_ws):
    """b①：合法的扁平落点，`text.extract` 照旧读得到，且读的是 store 给的那一份。"""
    store = make_ws(FLAT)
    reading = _read_text(store, FLAT)
    got = store.library_path(FLAT)
    assert got is not None and got.is_file(), got
    assert reading.reads == got, (reading, got)
    assert reading.digest == hashlib.sha256(_BODY_FLAT.encode("utf-8")).hexdigest()


def test_b_the_flat_landing_still_counts_as_fulltext(make_ws):
    """b②：合法的扁平落点，`citation_coverage` 照旧算一篇"真有全文"。"""
    store = make_ws(FLAT)
    out = DT.citation_coverage(store.rows, [_claim()], library_root=store.library)
    assert out["available"]["literature_with_fulltext"] == 1, out["available"]
    assert all("旧布局" not in g for g in out["gaps"]), out["gaps"]


def test_a_the_lit_id_route_refuses_the_illegal_shape_row(make_ws):
    """a（`lit_id` 那一支）：行上 `path` 形状非法 ⇒ 受控拒，不读工作区。"""
    store = make_ws(PREFIXED)
    reading = _read_text_by_lit(store, "000000")
    assert reading.reads is None, reading
    assert reading.refusal == "legacy", reading
    assert "退役" in reading.text, reading
    assert "文件不存在" not in reading.text, reading


def test_b_the_lit_id_route_reads_the_entry_directory(make_ws):
    """b（`lit_id` 那一支）：`<6位号>/<名>` 是规范形态 ⇒ 照旧读得到那一份。"""
    store = make_ws(NESTED)
    reading = _read_text_by_lit(store, "000000")
    assert reading.reads is not None, reading
    assert reading.digest == hashlib.sha256(_BODY_NESTED.encode("utf-8")).hexdigest(), reading


def test_b_the_lit_id_route_reads_the_flat_landing(make_ws):
    """b（`lit_id` 那一支）：行上 `path` 是扁平落点 ⇒ 照旧读得到那一份。"""
    store = make_ws(FLAT)
    reading = _read_text_by_lit(store, "000000")
    assert reading.reads is not None, reading
    assert reading.digest == hashlib.sha256(_BODY_FLAT.encode("utf-8")).hexdigest(), reading


# ---------------------------------------------------------------- c 反真空（两条）


def _legacy_extract_target(ctx, rel: str):  # noqa: ANN001 - 与 `_extract_target` 同签名
    """改前的 `_extract_impl` 路径段（「先试工作区」，逐字复刻）。"""
    p = pathlib.Path(rel)
    if not p.is_absolute():
        cand = ctx.workspace / p
        p = cand if cand.exists() else p
    return p, None


def _legacy_fulltext_state(row, library_root):  # noqa: ANN001 - 与那个 helper 同签名
    """改前的 `_has_fulltext`（直接拼库根，逐字复刻）。"""
    dl = row.get("download") if isinstance(row.get("download"), dict) else {}
    if str(dl.get("status") or "") != "ok":
        return False, "download.status 不是 ok"
    rel = str(row.get("path") or "")
    if not rel:
        return False, "path 为空"
    if library_root is None:
        return True, ""
    return (pathlib.Path(library_root) / rel).exists(), ""


def test_c_negative_control_the_workspace_fallback_makes_a_red(make_ws, monkeypatch):
    """c①：把 `_extract_target` 改回「先试工作区」⇒ a 当场红。"""
    monkeypatch.setattr(TT, "_extract_target", _legacy_extract_target)
    problems = _disagreements(make_ws)
    assert problems, "把正文读路改回工作区回退之后仍然'一致' ⇒ a 不是靠统一口径成立的"
    assert any("text_tools._extract_impl" in p and RETIRED_LAYOUT_NOTE in p
               for p in problems), (
        "红的原因不是旧形态被宽容地读回来：\n" + "\n".join(problems))


def test_c_negative_control_the_direct_join_makes_a_red(make_ws, monkeypatch):
    """c②：把 `_literature_fulltext_state` 改回直接拼库根 ⇒ a 当场红。"""
    monkeypatch.setattr(DT, "_literature_fulltext_state", _legacy_fulltext_state)
    problems = _disagreements(make_ws)
    assert problems, "把全文读数改回直接拼库根之后仍然'一致' ⇒ a 是真空的"
    assert any("doc_tools._literature_fulltext_state" in p for p in problems), (
        "\n".join(problems))


def test_the_read_paths_still_ask_the_unique_body() -> None:
    """旁证：两条读路都还得问唯一真身（源码里有 `library_path` / `resolve_literature_path`）。

    不这么做的话，两条读路可以各自"独立地严格"—— 五份口径又会长回来。
    """
    import inspect

    assert "_resolve_target" in inspect.getsource(TT._extract_target), (
        "`text.extract` 的路径段不再走 `ocr_tools._resolve_target`（唯一真身入口）")
    assert "resolve_literature_path" in inspect.getsource(
        DT._literature_fulltext_state), (
        "`citation_coverage` 的全文读数不再走 `litread.resolve_literature_path`")
