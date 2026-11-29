# -*- coding: utf-8 -*-
"""判据（SEED-LANDING-FIX ①，2026-11-24）：收编之后，声明点名的那份种子仍在投放处。

## 真机现场（`projects/sylow-3`，sid `2026-11-22g`，只读取证）

* 15:34:05 种子脚本把 4 份 PDF 投进 `reference/`（名字是 `<sha12>-<原名>`，共 892 979 字节）；
* 23:30:51 `lit.admit_all(request_id="r-000001")` ⇒ `litstage.admit_all` →
  `search_tools._registrar_from_candidate` → `_h_register(path=抽读回执的 source)` →
  `_adopt_file` → `shutil.move`（改前）⇒ `reference/` 空了，4 份出现在 `library/`；
* 用户声明 `RELIABLE-REFERENCES.json` 的 `paths` 仍是 `reference/<名>`（M 逐字抄的用户
  原话，A 不许改）⇒ `check_declaration` 报
  `declared_empty：声明点了但盘上没有（4 条）` + `reference_count：reference/=0（空投放处）`。

## 裁定（复制，不是移动）

1. 声明说的是"投放处里那几份文件"；唯一有权改它的是 M（按用户原话）—— 实现把它搬走，
   等于让系统的动作去改写用户的话；
2. `gate_declaration` 要能从盘上核（`declared_empty` / `reference_count` 就是这两条）。
   改成"看不到也算过"正是本趟禁止的放宽；
3. 兄弟路径 `locallib.ingest_directory` 本来就是 `shutil.copy2`，两条收编路由此同语义；
4. 代价是每批多占一份字节（本例 892 979 字节），而"移动 + 声明跟着变"要补
   `download.source_path` 才能从台账核，且那是弱判据（台账可手写）。

## 守什么（每条都带反真空）

| # | 判据 | 反真空 |
|---|---|---|
| a | `search.register` 收编 `reference/` 里被声明的一份种子 ⇒ 原件逐字节仍在、库里多一份同名副本、`check_declaration` 四项全清（exit 0） | 把 `locallib.keeps_original` 打桩成 False ⇒ `reference/` 空、`declared_empty` 命中（现场症状复现） |
| a' | `ingest_directory`（`search.ingest_local` 非 dry 档）走同一个投放处 ⇒ 同样留原件、声明门同样清 | 同上（两条收编路同一条规矩） |
| b | 投放处名单只有一份真身：`check_declaration.DROP_ZONES == locallib.DROP_ZONES`，且 `seedinject.SEED_SUBDIR` 在其中 | 把 `keeps_original` 打桩成 False ⇒ 收编又把种子搬走（`declared_empty` 同现场变红） |
| b' | `keeps_original` 四格真值表：投放处（即使没写声明）/ 被声明覆盖 ⇒ True；框架暂存 / 工作区外 ⇒ False | 如上 |
| c | 规矩按"被声明覆盖"而不是按目录名：`downloads/` 里被声明的那份也只复制；没被声明的框架暂存仍搬走 | 把 `keeps_original` 打桩成恒 True ⇒ 暂存不再搬走（`downloads/` 留残留） |
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys
from types import SimpleNamespace

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
#: `scripts` 是顶层包（`conftest.py` 只注入了 `src/`）：与 `test_declaration_three_state.py` 同一理由。
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts import check_declaration as CD  # noqa: E402
from agentflow import locallib as LL  # noqa: E402
from agentflow import seedinject as SI  # noqa: E402
from agentflow.locallib import ingest_directory  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import build_for_role  # noqa: E402
from agentflow.tools import search_tools as ST  # noqa: E402

#: 种子字节（`search.register` 不抽正文；落点只按字节算 sha）。
BODY = b"%PDF-1.4 seed landing fixture body\n"

#: 投放处那一份的工作区相对路径（与真机一样：投放处根下、名字自带内容 hash 前缀）。
DROP = "reference"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _seed(st: Store, *, rel_dir: str = DROP, name: str = "seed-book.pdf") -> tuple[pathlib.Path, str, str]:
    """按真机种子的形状落一份：文件名 = `<内容 sha 前 12 位>-<原名>`。

    返回 `(绝对路径, 工作区相对 posix 路径, sha256)`。前缀由内容现算 —— 与
    `scripts/seed_corpus.py --build` / `seed-sylow3.ps1` 的命名口径一致。
    """
    sha = hashlib.sha256(BODY).hexdigest()
    target = st.root / rel_dir / f"{sha[:12]}-{name}"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(BODY)
    return target, f"{rel_dir}/{target.name}", sha


def _declare(st: Store, paths: list[str]) -> None:
    (st.root / LL.DECLARATION_NAME).write_text(
        json.dumps({"paths": paths, "verbatim": "用户点名了投放处里这些"}, ensure_ascii=False),
        encoding="utf-8")


def _register(st: Store, rel: str):
    reg = build_for_role("A", store=st, workspace_root=st.root).registry
    reg.bound_role = "A"
    return reg.call("search.register", title="Seed landing fixture", type_code="J",
                    summary="题录：一份用于投放处判据的本地书", path=rel)


def _row(payload: dict, name: str) -> dict:
    return next(cell for cell in payload["checks"] if cell["check"] == name)


def _assert_gate_clear(st: Store, expected: int) -> None:
    """声明门四项全清，且两个数真的数到了（不是靠 na/unknown 蒙混）。"""
    code, payload = CD.run(st.root)
    assert code == CD.EXIT_OK, payload
    assert _row(payload, "declared_empty")["state"] == CD.CLEAR, payload
    assert f"有内容 {expected}" in _row(payload, "declared_empty")["detail"], payload
    assert _row(payload, "reference_count")["state"] == CD.CLEAR, payload
    assert f"{DROP}/={expected}" in _row(payload, "reference_count")["detail"], payload


class _FakeDoc:
    """`extract_text` 替身（`ingest_directory` 只读 `pages` / `text`）。"""

    pages = ["A group is a set with an operation, and a ring is a set with two."]
    text = pages[0]
    has_text_layer = True


# ---------------------------------------------------------------- a 收编之后原件还在


def test_a_the_declared_seed_is_still_there_and_the_declaration_gate_is_clear(
        tmp_path: pathlib.Path) -> None:
    """a：收编 `reference/` 里那份被声明的种子 ⇒ 原件逐字节还在、库里一份、声明门 0。

    改前红在哪（真机 sylow-3 同形）：`_adopt_file` 的 `shutil.move` 把原件搬进
    `library/` ⇒ `reference/` 空 ⇒ `check_declaration` 报 `declared_empty` +
    `reference_count`（exit 1）。
    """
    st = _ws(tmp_path)
    src, rel, sha = _seed(st)
    _declare(st, [rel])

    res = _register(st, rel)
    assert res.ok, (res.error, dict(res.meta))
    data = res.unwrap()

    # ① 投放处那一份：还在、还是同一份字节。
    assert src.is_file(), f"收编把投放处的种子搬走了：{rel}"
    assert src.read_bytes() == BODY, "投放处那份被改写/截断了"
    # ② 库里那份：`<文献号>/<清洗名>`（种子文件名本来就带内容前缀 ⇒ 原样进目录）。
    assert data["path"] == f"{data['lit_id']}/{sha[:12]}-seed-book.pdf", data["path"]
    assert (st.library / data["path"]).is_file()
    assert hashlib.sha256((st.library / data["path"]).read_bytes()).hexdigest() == sha
    # ③ 声明门：两个命中项都必须清（改前它们正是红的两个）。
    _assert_gate_clear(st, 1)


def test_a_prime_the_ingest_local_path_leaves_the_same_seed_alone(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a'：`ingest_directory`（`search.ingest_local` 非 dry 档）同一条规矩。

    它本来就是 `copy2`；这里钉住两条收编路给同一个答案（一条搬、一条复制 = 两个口径）。
    """
    st = _ws(tmp_path)
    src, rel, _sha = _seed(st)
    _declare(st, [f"{DROP}/"])
    monkeypatch.setattr(LL, "extract_text", lambda _p: _FakeDoc())

    report = ingest_directory(st, st.root / DROP, note="投放处判据夹具")
    assert report.counts()["ingested"] == 1, report.counts()
    assert src.is_file(), f"ingest_directory 把投放处的种子搬走了：{rel}"
    assert src.read_bytes() == BODY
    assert len(list(st.library.iterdir())) == 1
    _assert_gate_clear(st, 1)


# ---------------------------------------------------------------- b 名单只有一份真身


def test_b_the_drop_zone_names_have_one_source_of_truth() -> None:
    """b：声明门与收编路读的是同一份投放处名单（漂了就一边算投放处、一边不算）。"""
    assert tuple(CD.DROP_ZONES) == tuple(LL.DROP_ZONES), (
        f"`check_declaration.DROP_ZONES={CD.DROP_ZONES}` 与 "
        f"`locallib.DROP_ZONES={LL.DROP_ZONES}` 不是同一份口径")
    assert SI.SEED_SUBDIR in LL.DROP_ZONES, (
        f"种子投放落点 {SI.SEED_SUBDIR!r} 不在投放处名单 {LL.DROP_ZONES} 里")


def test_b_keeps_original_answers_the_four_cells(tmp_path: pathlib.Path) -> None:
    """b（真值表）：投放处 / 被声明 / 都没有 / 工作区外 —— 四格各自的答案。

    投放处那一格刻意不写声明：`keeps_original` 是"投放处 or 被声明"两条来源，
    声明闸（许不许入库）与这一格（原件留不留）是两根轴，不许互相替代。
    """
    st = _ws(tmp_path)
    (st.root / DROP).mkdir(parents=True)
    zone = st.root / DROP / "not-declared.pdf"
    zone.write_bytes(BODY)
    (st.root / "downloads").mkdir(parents=True)
    declared = st.root / "downloads" / "declared.pdf"
    declared.write_bytes(BODY)
    undeclared = st.root / "downloads" / "staging.pdf"
    undeclared.write_bytes(BODY)
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(BODY)
    _declare(st, ["downloads/declared.pdf"])

    assert LL.in_drop_zone(st.root, zone) is True
    assert LL.in_drop_zone(st.root, declared) is False
    assert LL.keeps_original(st.root, zone) is True, "投放处里的字节没有被判成「必须留原件」"
    assert LL.keeps_original(st.root, declared) is True, "被声明覆盖的字节没有被判成「必须留原件」"
    assert LL.keeps_original(st.root, undeclared) is False, "框架暂存被误判成「必须留原件」"
    assert LL.keeps_original(st.root, outside) is False, "工作区外的文件被误判成「必须留原件」"


def test_b_anti_vacuum_without_the_rule_register_empties_the_drop_zone(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b 的反真空：把 `keeps_original` 打桩成 False ⇒ 种子又被搬走、声明门同现场变红。

    这条断的是"a 的绿是这条规则给的"：同一份夹具、同一个收编入口，只改这一格。
    """
    st = _ws(tmp_path)
    src, rel, _sha = _seed(st)
    _declare(st, [rel])
    monkeypatch.setattr(LL, "keeps_original", lambda *a, **k: False)

    res = _register(st, rel)
    assert res.ok, (res.error, dict(res.meta))
    assert not src.exists(), "打桩之后原件居然还在 ⇒ 这条反真空没打中"
    code, payload = CD.run(st.root)
    assert code == CD.EXIT_BAD, ("投放处被搬空之后声明门还是绿的", payload)
    assert _row(payload, "declared_empty")["state"] == CD.HIT, payload
    assert "声明点了但盘上没有" in _row(payload, "declared_empty")["detail"], payload
    assert _row(payload, "reference_count")["state"] == CD.HIT, payload


# ---------------------------------------------------------------- c 按声明覆盖，不按目录名


def _adopt(st: Store, rel: str, lit_id: str = "000000") -> tuple[str | None, int, str | None]:
    """直接走 `_adopt_file`（`search.register` 与候选链共用的那一个函数）。"""
    return ST._adopt_file(SimpleNamespace(store=st, workspace=st.root), rel, [],
                          lit_id=lit_id)


def test_c_the_rule_follows_the_declaration_not_the_directory_name(
        tmp_path: pathlib.Path) -> None:
    """c：`downloads/` 里被声明的那份也只复制；没被声明的仍按"收编即搬"处理。

    规矩是"被用户点名的字节不许被收编搬走"，不是"`reference/` 这个目录名特殊" ——
    声明可以点名任何位置（`check_declaration` 的 `stray_books` 就认任何位置的声明项）。
    """
    st = _ws(tmp_path)
    (st.root / "downloads").mkdir(parents=True)
    kept = st.root / "downloads" / "declared.pdf"
    kept.write_bytes(b"%PDF-1.4 declared download\n")
    moved = st.root / "downloads" / "staging.pdf"
    moved.write_bytes(b"%PDF-1.4 framework staging\n")
    _declare(st, ["downloads/declared.pdf"])

    landing_kept, _size, _sha = _adopt(st, "downloads/declared.pdf")
    assert landing_kept, "被声明的那份没进库"
    assert kept.is_file(), "被声明覆盖的字节被收编搬走了（声明面会因此变红）"

    landing_moved, _size, _sha = _adopt(st, "downloads/staging.pdf")
    assert landing_moved, "没被声明的那份没进库"
    assert not moved.exists(), "框架自己的下载暂存被留下了 ⇒ downloads/ 会积残留（游离书）"


def test_c_anti_vacuum_always_copying_leaves_the_staging_behind(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c 的反真空：把判据打桩成恒 True ⇒ 暂存那份也留在 `downloads/`（收编就不算收编了）。"""
    st = _ws(tmp_path)
    (st.root / "downloads").mkdir(parents=True)
    moved = st.root / "downloads" / "staging.pdf"
    moved.write_bytes(b"%PDF-1.4 framework staging\n")
    monkeypatch.setattr(LL, "keeps_original", lambda *a, **k: True)

    landing, _size, _sha = _adopt(st, "downloads/staging.pdf")
    assert landing, "打桩之后没进库"
    assert moved.is_file(), "恒 True 的打桩没有改变行为 ⇒ 这条反真空没打中"
