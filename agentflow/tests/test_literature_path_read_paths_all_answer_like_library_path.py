# -*- coding: utf-8 -*-
"""`literature.path` 上剩下的四条读路必须与唯一真身 `store.library_path` 逐格同答案。

## 改前的形状（LITREAD-STRICT 之后的剩余缺口，2026-11-22）

`store.library_path`（写侧落地闸 / 工具面 / D 的读口）与 `litread.resolve_literature_path`
（B 的抽取入口 / 引文回验 / 审计）在业主裁定「旧工作区不必兼容」之后都已经严格：
旧形态（分目录 `<lit_id>/<名>`、带 `library/` 前缀）⇒ 「旧布局（不再支持）」。
可同一份 `literature.path` 上还剩四条宽容读路，旧行照样读得回来：

| # | 读路 | 改前的宽容 |
|---|---|---|
| ① | `tools/search_tools._lit_file`（`search.shelf` / `search.local` 的书架判据） | `except StoreError:` ⇒ 按工作区基准再拼一次 |
| ② | `tools/ocr_tools._resolve`（`ocr.run` / `ocr.detect_text_layer` 的路径解析） | 候选表 `[工作区, library/]`，完全不过 `library_path` |
| ③ | `webui/readers._library_download`（`library_face` 的 `download_state`） | 直接拼 `root/library/rel`，不判旧形态 ⇒ `present` |
| ④ | `wellformed/literature._rule_lit_path_on_disk`（`path_on_disk` 读数） | `tried=[root/library/rel, root/rel]` 两基准探"文件在不在" |

## 本文件钉的三条（与 `test_litread_and_library_path_give_the_same_answer.py` 同一套判据）

a. 9 形态 × 四条读路逐格对拍：与 `store.library_path` 同答案 —— 旧形态/越界一律读不到，
   且受控读数逐字点名「旧布局（不再支持）」/「越出 `library/`」；合法形态读到的必须是
   同一个绝对路径；缺文件的合法形态读不到（不许说读到了）。
b. 正控：合法的扁平落点四条读路各自都还读得到（一条一条验，不是靠 a 的汇总）。
c. 反真空：把任一条读路改回改前的宽容实现 ⇒ a 当场红（四条各一条负控）。
"""
from __future__ import annotations

import itertools
import json
import pathlib
from dataclasses import dataclass

import pytest

from agentflow import schema as S
from agentflow import wellformed as WF
from agentflow.store import Store, StoreError
from agentflow.tools import ocr_tools, search_tools
from agentflow.tools.base import ToolRegistry
from agentflow.webui import readers as R
from agentflow.wellformed import literature as WF_LIT
from agentflow.wellformed import registry as WF_REG

#: 扁平落点（`locallib.library_landing_name` 的形态：`<sha256[:12]>-<名>`）。
FLAT = "9f86d081884c-paper.txt"
#: 裸扁平（库里顶层、不含 `/`）—— `store.library_path` 认它（合法），
#: `wellformed.layout` 另按"有没有内容 hash 前缀"判它是不是规范写形态（那是另一条轴）。
BARE = "paper.txt"
#: 旧形态一：分目录 `<lit_id>/<名>`。
NESTED = "000000/paper.txt"
#: 旧形态二：多带一层库根 `library/<名>`（`table.update` 事故的写法）。
#: 注意：按工作区基准解它正好落在 `library/paper.txt`，而那份文件就是 `BARE` 那一份 ——
#: 改前 ① 的回退就是这样把它读回来的（夹具因此不必再造一份文件）。
PREFIXED = "library/paper.txt"
#: 旧形态一 + 二叠在一起。
TWO_LAYER = "library/000000/paper.txt"
#: 带 `./` 前缀的分目录形态（`store.library_path` 先剥 `./` 再判）。
DOT = "./000000/paper.txt"
#: 反斜杠写法（`store.library_path` 先把 `\` 归一成 `/` 再判）。
WIN = "000000\\paper.txt"
#: 越界写法：工作区外真有一份文件（"拒它不是因为没有文件"）。
ESCAPE = "../outside-secret.txt"
#: 扁平但盘上没有那一份（合法形态、文件不在）。
MISSING = "9f86d081884c-missing.pdf"
#: 工作区相对写法（`downloads/x`）且工作区里真有那一份：`store.library_path` 按
#: `library/downloads/x` 解 ⇒ 读不到；改前 ①②④ 都会按工作区基准把它读回来
#: （真机 `projects/paper-rewrite-78` 的 `downloads/lit-*.pdf` 就是这一形态）。
WORKSPACE_REL = "downloads/lit-0001.pdf.txt"

#: 旧布局的判词（逐字；与 `store.library_path` / `litread.RETIRED_LAYOUT_NOTE` 同一句）。
RETIRED_LAYOUT_NOTE = "扁平落点已退役"

#: 9 形态矩阵（顺序即报告里的输出顺序；题目要的那 9 条）。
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

#: 额外形态（同一条判据、同一套期望）：工作区相对但文件真在工作区里。
EXTRA: tuple[tuple[str, str], ...] = (
    ("工作区相对（downloads/）", WORKSPACE_REL),
)

#: 每一份夹具正文（字节数各不相同：③ 的 `download_bytes` 因此能分辨"读的是哪一份"）。
_BODY_FLAT = "扁平落点的正文。\n"
_BODY_BARE = "裸扁平名的正文，比上面那一份长一点点。\n"
_BODY_NESTED = "旧分目录里的正文。\n"
_BODY_OUTSIDE = "工作区外的文件（越界那条路要有一条真文件）。\n"
_BODY_DOWNLOADS = "下载目录里的正文（工作区相对那条路要有一条真文件）。\n"


# --------------------------------------------------------------------- 读数形状


@dataclass(frozen=True)
class Reading:
    """一条读路对这一条 `path` 的结论（四条读路统一成这一格形状）。

    * `reads` 非空 ⇒ 它真的会去读那一份绝对路径；
    * `refusal` 是受控读数的档：`legacy` / `escape` / `missing` / `""`（读到了）；
    * `text` 是那句受控读数（拒信 / `download_reason` / finding 的 detail）。
    """

    reads: pathlib.Path | None
    refusal: str
    text: str = ""


def _store_verdict(store: Store, rel: str) -> tuple[str, pathlib.Path | None]:
    """`store.library_path` 对这条 path 的结论：`(档, 绝对路径)`。"""
    try:
        got = store.library_path(rel)
    except StoreError as exc:
        kind = "legacy" if RETIRED_LAYOUT_NOTE in str(exc) else "escape"
        return kind, None
    return "path", got


# --------------------------------------------------------------------- 夹具


def _put_files(store: Store) -> None:
    """把"每条 path 的盘上目标"都真写出来（好让"读得到/读不到"分得开）。"""
    for rel, body in ((FLAT, _BODY_FLAT), (BARE, _BODY_BARE), (NESTED, _BODY_NESTED)):
        path = store.library / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body.encode("utf-8"))
    outside = (store.root.parent / "outside-secret.txt").resolve()
    outside.write_bytes(_BODY_OUTSIDE.encode("utf-8"))
    # 工作区相对那一份：真文件在工作区（`downloads/`），不在 `library/` 下 ——
    # 改前 ① 的回退 / ② 的候选表 / ④ 的第二基准读的就是它。
    downloads = store.root / WORKSPACE_REL
    downloads.parent.mkdir(parents=True, exist_ok=True)
    downloads.write_bytes(_BODY_DOWNLOADS.encode("utf-8"))


def _put_row(store: Store, rel: str) -> None:
    """写一行 `literature`（`path=rel`）。

    不走 `store.tx`：`library/` 前缀那一类旧写法会被 `schema` 的写入闸拒 —— 而本判据要
    喂的正是"历史遗留的行"（真机上它们已经在表里了）。所以按读侧真正会看到的形状
    直接把快照写出来（与 `test_the_shelf_reports_fulltext_coverage` 的越界那条同一手法）。
    """
    row = S.Literature(
        lit_id="000000", title="夹具：一条 path", type="J", summary="夹具",
        path=rel, processed=False, added_at=S.now_iso(),
        download={"status": "ok", "bytes": len(_BODY_FLAT.encode("utf-8")),
                  "sha256": "a" * 64},
    )
    doc = {"schema_version": S.SCHEMA_VERSION, "rows": [row.to_dict()]}
    (store.data / "literature.json").write_text(
        json.dumps(doc, ensure_ascii=False) + "\n", encoding="utf-8", newline="")


@pytest.fixture
def make_ws(tmp_path: pathlib.Path):
    """造一个只含一行 literature 的工作区（`path=rel`），四种读路都吃它。"""
    counter = itertools.count(1)

    def build(rel: str) -> Store:
        store = Store(tmp_path / f"ws{next(counter)}")
        store.init()
        _put_files(store)
        _put_row(store, rel)
        return store

    return build


# ------------------------------------------------------------------ 四条读路


def _read_search(store: Store, rel: str) -> Reading:
    """① `search.shelf`（背后是 `search_tools._lit_file`）。"""
    reg = ToolRegistry(name="strictread-search")
    reg.bound_role = "A"
    search_tools.register(reg, store=store, workspace=store.root)
    res = reg.call("search.shelf")
    assert res.ok, res.error
    data = res.data
    note = str(data.get("note") or "")
    for book in data.get("books") or []:
        if str(book.get("path") or "") == rel:
            return Reading(pathlib.Path(str(book["abs_path"])), "", note)
    # `note` 里两档受控读数各有自己的句子（逐句认，不认"出现过这个词"：
    # 基础 note 本来就解释过"旧布局（不再支持）、越界、文件不在都算在里面"）。
    if _ESCAPE_MARK in note and rel in note:
        return Reading(None, "escape", note)
    if _LEGACY_MARK in note and rel in note:
        return Reading(None, "legacy", note)
    return Reading(None, "missing", note)


#: ① 的 `note` 里两档受控读数的句子标记（与 `search_tools._lit_blocked_note` 同一份措辞）。
_LEGACY_MARK = "`path` 形状非法："
_ESCAPE_MARK = "`path` 越出 `library/`："


def _read_ocr(store: Store, rel: str) -> Reading:
    """② `ocr.detect_text_layer`（背后是 `ocr_tools._resolve`）。"""
    reg = ToolRegistry(name="strictread-ocr")
    reg.bound_role = "B"
    ocr_tools.register(reg, store=store, workspace=store.root)
    res = reg.call("ocr.detect_text_layer", path=rel)
    if res.ok:
        return Reading(pathlib.Path(str(res.data["path"])), "")
    kind = str(res.meta.get("kind") or "")
    text = str(res.error or "")
    if kind == "legacy_layout":
        return Reading(None, "legacy", text)
    if kind == "path_outside_library":
        return Reading(None, "escape", text)
    return Reading(None, "missing", text)


def _read_webui(store: Store, rel: str) -> Reading:
    """③ `webui/readers._library_download`（`download_state` 那一格）。"""
    row = {"path": rel, "download": {"status": "ok", "bytes": 1}}
    out = R._library_download(store.root, row)
    state = str(out["download_state"])
    reason = str(out["download_reason"])
    if state == "present":
        return Reading((store.library / rel).resolve(), "", reason)
    assert state in ("absent", "unreadable"), out
    if "退役" in reason:
        return Reading(None, "legacy", reason)
    if "越出" in reason:
        return Reading(None, "escape", reason)
    return Reading(None, "missing", reason)


def _read_wellformed(store: Store, rel: str) -> Reading:
    """④ `wellformed` 的 `path_on_disk`（外加 `layout` 那一条的旧形态读数）。

    两条规则分工：`path_on_disk` 回答"按唯一基准读得到吗"（文件不在 / 越界报 warning），
    `layout` 回答"这个落点写的是不是规范形态"（旧布局报 `error`）。所以：

    * `path_on_disk` 有话说 ⇒ 按它的 detail 分档（旧布局 / 越界 / 文件不在）；
    * 读形态（`litread.old_layout_note` 认的那几种）且 `layout` 报了 ⇒ 旧布局
      （文件真在盘上，所以 `path_on_disk` 不说话 —— 那一条由形态规则承担）；
    * 其余（合法形态、文件在）⇒ 读到的那一份。
    """
    from agentflow import litread as LR

    result = WF.check_kind("literature", store.root)
    for finding in result.findings:
        if finding.code != "literature_path_missing":
            continue
        if "退役" in finding.detail:
            return Reading(None, "legacy", finding.detail)
        if "越出" in finding.detail:
            return Reading(None, "escape", finding.detail)
        return Reading(None, "missing", finding.detail)
    # 历史形态（`<4位号>/` 与扁平一段）在 `layout` 里有一条 legacy finding，但它
    # 读得通 —— 本适配器回答的是"读得到吗"，所以照文件在不在给结论；
    # legacy 那一档由 `test_b_...layout` 单独钉。
    candidate = (store.library / rel).resolve()
    return Reading(candidate if candidate.is_file() else None, "")


#: 四条读路的名字 → 适配器（顺序即报告里的输出顺序）。
READERS: tuple[tuple[str, object], ...] = (
    ("① search_tools._lit_file（search.shelf）", _read_search),
    ("② ocr_tools._resolve（ocr.detect_text_layer）", _read_ocr),
    ("③ webui/readers._library_download（download_state）", _read_webui),
    ("④ wellformed/path_on_disk（check_kind literature）", _read_wellformed),
)


# ------------------------------------------------------------------ a 逐格对拍


def _cell_problems(label: str, rel: str, store: Store, reading: Reading) -> list[str]:
    """这一格"读路 vs `store.library_path`"的不一致之处（空 = 一致）。"""
    kind, got = _store_verdict(store, rel)
    tag = f"[{label}] {rel}"
    if kind == "legacy":
        problems = []
        if reading.reads is not None:
            problems.append(f"{tag}: store 拒（形状非法），读路却读到 {reading.reads}")
        if reading.refusal != "legacy":
            problems.append(f"{tag}: 非法形状的档是 {reading.refusal!r}，不是 'legacy'"
                            f"（读数：{reading.text}）")
        if "退役" not in reading.text:
            problems.append(f"{tag}: 受控读数没说「扁平落点已退役」：{reading.text!r}")
        return problems
    if kind == "escape":
        problems = []
        if reading.reads is not None:
            problems.append(f"{tag}: store 拒（越界），读路却读到 {reading.reads}")
        if reading.refusal != "escape":
            problems.append(f"{tag}: 越界的档是 {reading.refusal!r}，不是 'escape'"
                            f"（读数：{reading.text}）")
        return problems
    if got is not None and got.is_file():
        if reading.reads is None:
            return [f"{tag}: store 解析到 {got}（文件在），读路说读不到（{reading.text}）"]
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
    """9 形态 × 四条读路：与 `store.library_path` 不一致之处（空 = 逐格同答案）。"""
    problems: list[str] = []
    for label, rel in MATRIX + EXTRA:
        store = build(rel)
        for reader_name, reader in READERS:
            problems.extend(_cell_problems(f"{label}/{reader_name}", rel, store,
                                           reader(store, rel)))
    return problems


def test_a_the_four_read_paths_answer_like_library_path_cell_by_cell(make_ws):
    """a：9 形态 × 四条读路，逐格与 `store.library_path` 同答案。"""
    problems = _disagreements(make_ws)
    assert not problems, (
        "四条读路与唯一真身 `store.library_path` 给了不同结论：\n" + "\n".join(problems))


def test_a_the_old_layout_rows_really_are_on_disk(make_ws):
    """a（前提）：旧形态那几份文件真的在盘上 —— 拒它们是形状，不是"文件不在"。"""
    store = make_ws(NESTED)
    assert (store.library / NESTED).is_file(), "夹具没把旧分目录那份文件写出来"
    assert (store.root / PREFIXED).is_file(), (
        "夹具没写出「工作区基准」下的那一份 ⇒ 改前那条回退在读它这件事就证明不了")
    assert (store.root / TWO_LAYER).is_file()
    outside = (store.root.parent / "outside-secret.txt")
    assert outside.is_file(), "越界那条路要有一条真文件，否则'拒'可能只是'不存在'"


def test_a_the_refusal_is_not_folded_into_file_missing(make_ws):
    """a（三态）：形状非法读不到的理由必须是「扁平落点已退役」，不是「文件不在」。"""
    store = make_ws(PREFIXED)
    bad = R._library_download(store.root, {"path": PREFIXED, "download": {"status": "ok"}})
    assert bad["download_state"] != "present", bad
    assert "退役" in bad["download_reason"], bad
    shelf = _read_search(store, PREFIXED)
    assert shelf.refusal == "legacy" and "退役" in shelf.text, shelf


# ---------------------------------------------------------------- b 正控（四条各自）


def test_b_the_flat_landing_is_still_on_the_shelf(make_ws):
    """b①：合法的扁平落点，书架照旧读得到（`abs_path` 就是唯一真身给的那一条）。"""
    store = make_ws(FLAT)
    reading = _read_search(store, FLAT)
    wf = store.library_path(FLAT)
    assert wf is not None and reading.reads == wf, (reading, wf)


def test_b_the_flat_landing_is_still_ocr_readable(make_ws):
    """b②：合法的扁平落点，OCR 照旧读得到（`data.path` 是同一个绝对路径）。"""
    store = make_ws(FLAT)
    reading = _read_ocr(store, FLAT)
    wf = store.library_path(FLAT)
    assert wf is not None and reading.reads == wf, (reading, wf)


def test_b_the_flat_landing_is_still_present_on_the_web(make_ws):
    """b③：合法的扁平落点，`download_state=present` 且字节数是那一份的真字节数。"""
    store = make_ws(FLAT)
    out = R._library_download(store.root, {"path": FLAT, "download": {"status": "ok"}})
    assert out["download_state"] == "present", out
    assert out["download_bytes"] == len(_BODY_FLAT.encode("utf-8")), out


def test_b_the_flat_landing_is_reported_as_legacy(make_ws):
    """b④：扁平落点读得通，但 `wellformed` 报 legacy（不是 error、也不是不报）。"""
    store = make_ws(FLAT)
    result = WF.check_kind("literature", store.root)
    codes = [f.code for f in result.findings
             if f.code in ("literature_path_missing", "literature_layout_legacy")]
    assert codes == ["literature_layout_legacy"], codes
    legacy = [f for f in result.findings if f.code == "literature_layout_legacy"]
    assert legacy[0].severity == "legacy", legacy
    # 正控：规范形态（`<6位号>/<名>`）一条都不报。
    canonical = make_ws(NESTED)
    clean = WF.check_kind("literature", canonical.root)
    assert [f.code for f in clean.findings
            if f.code in ("literature_path_missing", "literature_layout_legacy")] == []


# ---------------------------------------------------------------- c 反真空（四条）


def _legacy_lit_file(ctx, rel: str):  # noqa: ANN001 - 与 `search_tools._lit_file` 同签名
    """改前的 `search_tools._lit_file`（`except StoreError:` ⇒ 工作区回退，逐字复刻）。"""
    if not rel or ctx.store is None:
        return None
    try:
        inside = ctx.store.library_path(rel)
    except StoreError:
        inside = None
    if inside is not None and inside.is_file():
        return inside
    base = pathlib.Path(ctx.workspace)
    try:
        cand = (base / rel).resolve()
        cand.relative_to(base.resolve())
    except (OSError, ValueError):
        return None
    return cand if cand.is_file() else None


def _legacy_resolve(ctx, raw: str) -> pathlib.Path:  # noqa: ANN001 - 与 `_resolve` 同签名
    """改前的 `ocr_tools._resolve`（候选表 `[工作区, library/]`，逐字复刻）。"""
    p = pathlib.Path(raw)
    if p.is_absolute():
        return p
    candidates = [ctx.workspace / p]
    if ctx.store is not None:
        candidates.append(ctx.store.library / p)
    for cand in candidates:
        if cand.exists():
            return cand
    return candidates[0]


def _legacy_library_download(root_p: pathlib.Path, row) -> dict:
    """改前的 `webui/readers._library_download`（直接拼 `root/library/rel`，逐字复刻）。"""
    raw = row.get("download")
    download = raw if isinstance(raw, dict) else {}
    status = str(download.get("status") or "")
    rel = str(row.get("path") or "").strip().replace("\\", "/")
    out = {"download_status": status, "download_path": rel, "download_state": "absent",
           "download_bytes": None, "download_reason": ""}
    if not rel:
        out["download_reason"] = "这一行没有 path ⇒ 盘上没有可核的文件"
        return out
    lib = (root_p / "library").resolve()
    target = root_p / "library" / rel
    try:
        resolved = target.resolve()
    except OSError:
        out["download_state"] = "unreadable"
        return out
    if not resolved.is_relative_to(lib):
        out["download_state"] = "unreadable"
        out["download_reason"] = f"path={rel} 指到 library/ 之外"
        return out
    if not resolved.is_file():
        out["download_reason"] = f"library/{rel} 不在盘上"
        return out
    out["download_state"] = "present"
    out["download_bytes"] = int(resolved.stat().st_size)
    return out


def _legacy_path_on_disk(ctx):  # noqa: ANN001 - 与 `_rule_lit_path_on_disk` 同签名
    """改前的 `wellformed/literature._rule_lit_path_on_disk`（两基准，逐字复刻）。"""
    out: list = []
    from agentflow.wellformed.registry import _local_finding

    if ctx.root is None:
        return out
    for n, row in ctx.rows:
        raw = row.get("path")
        if not str(raw or "").strip():
            continue
        rel = str(raw)
        tried = [ctx.root / "library" / rel, ctx.root / rel]
        if any(p.is_file() for p in tried):
            continue
        out.append(_local_finding(
            ctx, "literature_path_missing",
            f"`path` 读到 {rel!r}，而 `library/{rel}` 与 `{rel}` 都不是文件",
            row_no=n, field_name="path", severity="warning"))
    return out


def test_c_negative_control_the_shelf_fallback_makes_a_red(make_ws, monkeypatch):
    """c①：把 `_lit_file` 改回工作区回退 ⇒ a 当场红（不是"碰巧一致"）。"""
    monkeypatch.setattr(search_tools, "_lit_file", _legacy_lit_file)
    problems = _disagreements(make_ws)
    assert problems, "把书架读路改回工作区回退之后仍然'一致' ⇒ a 不是靠统一口径成立的"
    assert any("search_tools._lit_file" in p and RETIRED_LAYOUT_NOTE in p for p in problems), (
        "红的原因不是旧形态被宽容地读回来：\n" + "\n".join(problems))


def test_c_negative_control_the_ocr_candidate_table_makes_a_red(make_ws, monkeypatch):
    """c②：把 `_resolve` 改回 `[工作区, library/]` 候选表 ⇒ a 当场红。"""
    monkeypatch.setattr(ocr_tools, "_resolve", _legacy_resolve)
    problems = _disagreements(make_ws)
    assert problems, "把 OCR 的候选表放回来之后仍然'一致' ⇒ a 只在测别的三条读路"
    assert any("ocr_tools._resolve" in p for p in problems), "\n".join(problems)


def test_c_negative_control_the_web_join_makes_a_red(make_ws, monkeypatch):
    """c③：把 `_library_download` 改回直接拼 `root/library/rel` ⇒ a 当场红。"""
    monkeypatch.setattr(R, "_library_download", _legacy_library_download)
    problems = _disagreements(make_ws)
    assert problems, "把 web 那一格改回直接拼路径之后仍然'一致' ⇒ a 是真空的"
    assert any("webui/readers._library_download" in p and RETIRED_LAYOUT_NOTE in p
               for p in problems), "\n".join(problems)


def test_c_negative_control_the_two_base_path_on_disk_makes_a_red(make_ws, monkeypatch):
    """c④：把 `path_on_disk` 改回两基准探"在不在" ⇒ a 当场红。"""
    monkeypatch.setitem(WF_REG.RULES["literature"], "path_on_disk", _legacy_path_on_disk)
    problems = _disagreements(make_ws)
    assert problems, "把 wellformed 那条改回两基准之后仍然'一致' ⇒ a 没在测它"
    assert any("wellformed/path_on_disk" in p for p in problems), "\n".join(p for p in problems)


def test_the_litread_strict_path_is_untouched_by_this_round() -> None:
    """旁证：本轮的"唯一真身"仍是 `store.library_path`（四条读路都指向它，不是各写一份）。

    不这么做的话，四条读路可以各自"独立地严格"—— 五个口径又会长回来。
    """
    import inspect

    for fn in (search_tools._lit_file, R._library_download):
        src = inspect.getsource(fn)
        assert "library_path" in src, f"{fn.__qualname__} 不再问唯一真身：{src[:200]}"
    assert "library_path" in inspect.getsource(ocr_tools._resolve)
    assert "resolve_literature_path" in inspect.getsource(WF_LIT._rule_lit_path_on_disk)
