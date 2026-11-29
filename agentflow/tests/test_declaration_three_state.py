# -*- coding: utf-8 -*-
"""`check_declaration` 的声明三态（P2，2026-11-22）。

## 这条判据守的是什么

`temp/smoke/ws1` 没有 `RELIABLE-REFERENCES.json`，旧口径却报
`declared_empty: 声明读出来了但 paths 是空的` —— 它把"文件不在"折进了"声明是空的"。
正确三态：

| # | 工作区 | declaration | declared_empty | 整条 |
|---|---|---|---|---|
| a | 没有声明文件（有书） | unknown | unknown | 2 |
| b | 声明在盘上、`paths=[]` | clear | hit（declared_empty） | 1 |
| c | 声明在盘上、点名的目录有东西 | clear | clear | 0 |

反真空（e）：把状态判定打桩回旧口径（`absent` 也当 `read`）⇒ a 必须变红
（exit 1 且 `declared_empty` 命中），否则 a 的绿不来自三态本身。

## 为什么钉退出码而不是只钉文案

a 与 b 在文案上都可以被写成"声明为空"；能分开它们的只有"文件在不在"与退出码。
三态纪律：没查成（2）不是"查过了、结论是坏的"（1），两者不折叠。

## 第 4 条（拒信落点）

`fs_tools` 的保留面拒信曾推荐 `reports/`（`_RESERVED_DIR`），而 `reports/` 已退役
（写侧闸 `reports_is_retired`）。这一条同时量常量文案与一次真拒的 `error`：
两条都不许出现 `reports/` 作为去处，且都必须给出新落点 `work/` 与 `manuscripts/`。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
#: `scripts` 是顶层包（`conftest.py` 只注入了 `src/`）：与 `test_noai_gate.py` 同一理由。
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts import check_declaration as CD  # noqa: E402
from agentflow.conductor import calling_as  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402
from agentflow.tools import fs_tools as FT  # noqa: E402


def _ws(base: Path, *, declaration: dict | None,
        books: tuple[str, ...] = ()) -> Path:
    """一个最小工作区：`data/` 让 `_looks_like_workspace` 认它，书按需放。"""
    root = base / "ws"
    (root / "data").mkdir(parents=True)
    (root / "data" / "tasks.json").write_text('{"rows": []}', encoding="utf-8")
    for rel in books:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("%PDF-1.4 夹具\n", encoding="utf-8")
    if declaration is not None:
        (root / "RELIABLE-REFERENCES.json").write_text(
            json.dumps(declaration, ensure_ascii=False), encoding="utf-8")
    return root


def _row(payload: dict, name: str) -> dict:
    """按项名取一行读数（`checks` 的顺序与文档一致，但这里按名字取，不靠位置）。"""
    return next(cell for cell in payload["checks"] if cell["check"] == name)


def test_a_no_declaration_file_is_unknown_not_declared_empty(
        tmp_path: Path) -> None:
    """a：没有 `RELIABLE-REFERENCES.json`（但投放处有书）⇒ exit 2，不是 declared_empty。

    改前红在哪：`_check_declared_empty` 只跳过 UNKNOWN/NA，`declaration` 那一格在
    "有书没声明"时是 HIT ⇒ 继续读声明、拿到 `paths=[]` ⇒ 报"声明读出来了但 paths
    是空的"（exit 1）。文件不在不等于声明为空。
    """
    root = _ws(tmp_path, declaration=None, books=("reference/seed.pdf",))
    code, payload = CD.run(root)

    assert code == CD.EXIT_UNKNOWN, ("没有声明文件却不是'没查成'", _row(payload, "declaration"))
    assert _row(payload, "declaration")["state"] == CD.UNKNOWN
    empty = _row(payload, "declared_empty")
    assert empty["state"] == CD.UNKNOWN, ("文件不在被折进了'声明是空的'", empty)
    assert "声明读出来了但" not in empty["detail"], (
        "没有声明文件，却报「声明读出来了」", empty["detail"])


def test_b_an_empty_paths_declaration_is_declared_empty(
        tmp_path: Path) -> None:
    """b：声明在盘上、`paths=[]` ⇒ exit 1，理由是 `declared_empty`。

    这一条与 a 只差一个文件：文件在、读得出来、用户这一次没点名 —— 那才是
    "声明是空的"。
    """
    root = _ws(tmp_path, declaration={"paths": [], "verbatim": "这一次没点名"},
               books=("reference/seed.pdf",))
    code, payload = CD.run(root)

    assert code == CD.EXIT_BAD, ("paths=[] 的声明不是命中", payload.get("reason"))
    assert _row(payload, "declaration")["state"] == CD.CLEAR
    empty = _row(payload, "declared_empty")
    assert empty["state"] == CD.HIT
    assert "declared_empty" in str(payload.get("reason") or "")


def test_c_a_declaration_that_matches_the_disk_is_clear(
        tmp_path: Path) -> None:
    """c：声明点名一个非空目录、盘面与它一致 ⇒ exit 0。"""
    root = _ws(tmp_path, declaration={"paths": ["library/"], "verbatim": "library/ 可靠"},
               books=("library/book.pdf", "reference/seed.pdf"))
    code, payload = CD.run(root)

    assert code == CD.EXIT_OK, ("声明与盘面一致却不是 0", payload.get("reason"))
    for name in ("declaration", "declared_empty", "reference_count", "stray_books"):
        assert _row(payload, name)["state"] == CD.CLEAR, (name, _row(payload, name))


def test_d_the_reserved_refusal_points_at_the_new_landing(
        tmp_path: Path) -> None:
    """d：保留面拒信不再推荐 `reports/`；正控是有 `work/` 与 `manuscripts/`。

    两处一起量：常量文案（模型在任何路径上读到的都是它）与一次真拒的 `error`。
    F 写 `manuscripts/F/f-proof-000001.md` 命中的是 `prefix:f-proof-` 那一行，
    走的就是这句通用拒信（不是 `proofshape:` / `manuscript:` 那两句）。
    """
    text = FT.RESERVED_ARTIFACT_MESSAGE
    assert "reports/" not in text, ("拒信仍把 reports/ 写成去处（它已退役）", text)
    assert "work/" in text and "manuscripts/" in text, ("拒信没给新落点", text)

    root = tmp_path / "ws"
    store = Store(root)
    store.init()
    registry = build_registry(store=store, workspace_root=root).registry
    with calling_as("p2-declaration-probe", "F"):
        result = registry.call(
            "fs.write", role="F",
            path="manuscripts/F/f-proof-000001.md", content="# 手写的证明稿\n")
    assert result.ok is False, ("F 手写自己的证明稿没被保留表拒", result.to_dict())
    error = str(getattr(result, "error", "") or "")
    # 2026-11-22（REFUSAL-24）：通用拒信改成按族注入产出角色，模板不再与实例逐字相等
    # （`{path}` / `{producer}` 已填）。d 量的是"这一格走的是通用那句、且它给的是新落点"，
    # 所以按那句的两个判别特征读，另把 F 那一族的真产出角色钉在这里。
    assert "这一份是框架渲染的产物（证明手稿 / 研究手稿），不许手写" in error, (
        "这一格没走通用拒信，d 量错了对象", error)
    assert "产出角色是 **F**" in error, ("f-proof 的通用拒信没指 F", error)
    assert "reports/" not in error
    assert "work/" in error and "manuscripts/" in error


def test_e_stubbing_the_state_back_to_the_old_reading_turns_a_red(
        tmp_path: Path, monkeypatch) -> None:
    """e（反真空）：把三态判定打桩回旧口径 ⇒ a 必须变红。

    旧口径不是"另一个函数"，而是同一个问题的另一种回答：文件不在也当"读出来了、
    paths 空"。打桩点就是这个回答本身（`_declaration_state`），于是 a 的绿只有
    一个来源 —— 它真的在区分"文件不在"与"声明为空"。
    """
    real = CD._declaration_state

    def old_reading(LL, workspace: Path):
        state, paths, problem = real(LL, workspace)
        if state == getattr(LL, "DECLARATION_ABSENT", "absent"):
            return getattr(LL, "DECLARATION_READ", "read"), (), ""
        return state, paths, problem

    monkeypatch.setattr(CD, "_declaration_state", old_reading)
    root = _ws(tmp_path, declaration=None, books=("reference/seed.pdf",))
    code, payload = CD.run(root)

    assert code == CD.EXIT_BAD, ("打桩回旧口径之后 a 仍然是 2 —— 反真空没量到", payload)
    empty = _row(payload, "declared_empty")
    assert empty["state"] == CD.HIT, ("旧口径没复现出 declared_empty", empty)
    assert "声明读出来了但" in empty["detail"]
