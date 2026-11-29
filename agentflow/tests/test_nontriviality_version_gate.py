# -*- coding: utf-8 -*-
"""判据（TIER-VERSION，2026-11-25）：档位跟路径走，不跟稿走。

业主口径（2026-11-25 逐字）：「请确认 B 对一个证明进行优化表述不会改动该证明路径的
非平凡度，从而非平凡度跟随路径而不跟随稿。」以及「B 的二阶段优化是直接定点提交的
不经过 B 秘书，所以理论上不会经过非平凡度研判。」

## 这一批修的形态（问题②）

`out/secretary/nontriviality.jsonl` 是 append-only 的，每一行记着判料 sha
（`judged_body_sha256` = `statement_full + "\\n\\n" + proof`）。B 的二阶段优化会洗
证明正文，而且不过秘书、不写档位行、不改路径号 —— 所以"正文变了"不能作废档位：
作废之后命题级取历史最小值的规则会把它永久压低。真正该拦住的是"换了论证"
（依赖集变了），那才要重判。

闸的两根轴（判据在 `secretary_tier_ledger._tier_reading`）：

| 轴 | 变了会怎样 |
|---|---|
| 正文（`judged_body_sha256`） | `text_drift`：信息读数，档位照旧沿用 |
| 依赖（`judged_deps_sha`） | `needs_rejudge`：不沿用旧档，要重判一次 |

旧行没有 `judged_deps_sha` ⇒ `version=unchecked`（"依赖没核过"），既不读成
`needs_rejudge`，也不读成 `checked`。

## 判据与反真空

| 条 | 它要证明的事 | 反真空 |
|---|---|---|
| a | 洗稿不动档位：路径 level 与命题级 min 都不变，只多一条 `text_drift` | 摘掉 `text_drift` 读数 ⇒ 该条仍绿但读数少一格（d-ii） |
| b | 换论证要点名：改一条依赖（文本不动）⇒ `needs_rejudge`，不沿用旧档 | 摘掉 `needs_rejudge` ⇒ 退回沿用旧档（d-i，红） |
| c | 没有研判行仍不是一档：`unjudged` 与旧行的 `unchecked` 分得开 | — |
| d | 反真空两端（见上） | — |
| e | 000030 的形态：判料是某路径稿上的证明（命题行 `proof_text` 是空的）⇒ 不是漂移 | — |
| f | 收工读数真的把两条材料（按路径证明 / 依赖指纹）传下去了 | 不传 ⇒ 两个读数一起消失 |
| g | 逐路径各核各的稿：洗一条不影响另一条 | — |
| h | `needs_rejudge` 不进 T3/T4 清单（档位不沿用就不该有高档读数） | — |

零模型钱：工作区全在 `tmp_path`，台账由 `secretary.append_nontriviality` 直接落行。
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import closing as CL  # noqa: E402
from agentflow import secretary as SEC  # noqa: E402
from agentflow import secretary_tier_ledger as TL  # noqa: E402
import _secretary_home as HOME  # noqa: E402

_SID = "000030"
_BODY = "设 G 是有限群；则 G 的中心非平凡。"
_PROOF_V1 = "证明：数共轭类的轨道，非中心元素所在的类不止一个。"
#: 洗过一稿（依赖集不变，只换了表述）。
_PROOF_V2 = _PROOF_V1.replace("数共轭类", "算共轭类")


# ---------------------------------------------------------------- 夹具


def _manuscript(body: str, proof: str) -> str:
    """一份最小手稿：`## 命题` / `## 证明` 两节（`depsection` 认的就是这两个标题）。"""
    return (f"# 夹具稿\n\n## 命题\n\n{body}\n\n## 证明\n\n{proof}\n\n"
            "## 依赖\n\n| 引用 | 命题号 |\n|---|---|\n")


def _deps_row(*, dep_id: str = "000000", source: str = "000034",
              path_group: int = 1) -> dict[str, Any]:
    return {"dep_id": dep_id, "used_by": f"stmt:{_SID}", "kind": "theorem",
            "label": "", "quote": "", "status": "closed",
            "path_group": path_group, "source_stmt_id": source,
            "source_lit_id": None, "source_experiment_id": None}


def _ws(tmp_path: pathlib.Path, *, proofs: dict[int, str] | None = None,
        derived_from: list[str] | None = None,
        deps: list[dict[str, Any]] | None = None,
        statement_proof: str | None = None) -> pathlib.Path:
    """一个最小工作区：每条路径一份稿 + 命题行 + 依赖表。

    `statement_proof=None` ⇒ 命题行的 `proof_text` 就是路径 1 的稿（D2 的常态）；
    给空串 ⇒ 那一格只有 canonical / 根本是空的（000030 的形态）。
    """
    proofs = proofs or {1: _PROOF_V1}
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "manuscripts" / "B").mkdir(parents=True, exist_ok=True)
    books: dict[str, str] = {}
    for no, proof in sorted(proofs.items()):
        rel = f"manuscripts/B/b-proof-{no:06d}.md"
        (root / rel).write_text(_manuscript(_BODY, proof), encoding="utf-8")
        books[str(no)] = rel
    row = {"stmt_id": _SID, "statement_full": _BODY,
           "proof_text": (str(proofs.get(1) or "") if statement_proof is None
                          else statement_proof),
           "derived_from": list(derived_from or []), "manuscripts": books}
    (root / "data" / "statements.json").write_text(
        json.dumps({"rows": [row]}, ensure_ascii=False), encoding="utf-8")
    (root / "data" / "dependencies.json").write_text(
        json.dumps({"rows": list(deps or [])}, ensure_ascii=False), encoding="utf-8")
    return root


def _statement(root: pathlib.Path) -> dict[str, Any]:
    rows = json.loads((root / "data" / "statements.json").read_text(encoding="utf-8"))
    return dict(rows["rows"][0])


def _deps(root: pathlib.Path) -> list[dict[str, Any]]:
    got = json.loads((root / "data" / "dependencies.json").read_text(encoding="utf-8"))
    return list(got.get("rows") or [])


def _judge(root: pathlib.Path, *, paths: dict[int, str] | None = None,
           level: int = 1, deps_sha: str | None = None) -> None:
    """按"研判那一刻"的材料落行。`paths` = {路径号: 那一刻的证明正文}。"""
    paths = paths or {1: _PROOF_V1}
    row = _statement(root)
    if deps_sha is None:
        deps_sha = CL._current_deps_sha(row, _deps(root))
    before = len(_ledger(root))
    for no, proof in sorted(paths.items()):
        SEC.append_nontriviality(
            root, statement_full=str(row["statement_full"]), level=level,
            stmt_id=_SID, path_group=no,
            judged_body_sha256=SEC._judged_body_sha(str(row["statement_full"]), proof),
            judged_deps_sha=str(deps_sha),
            landed_body_sha256=SEC._statement_sha(str(row["statement_full"])),
            basis=f"路径 {no} 的研判")
    assert len(_ledger(root)) == before + len(paths), "写入没有真的落行（夹具造的是空集）"


def _ledger(root: pathlib.Path) -> list[dict[str, Any]]:
    path = SEC.nontriviality_path(root)
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _rewrite(root: pathlib.Path, path_group: int, proof: str) -> None:
    """洗一条路径的稿（只改证明节；依赖节与命题节一字不动）。"""
    rel = str(_statement(root)["manuscripts"][str(path_group)])
    (root / rel).write_text(_manuscript(_BODY, proof), encoding="utf-8")


def _read(root: pathlib.Path) -> dict[str, Any]:
    """按收工读数同一套材料读一次（关键：按路径交证明、交依赖指纹）。"""
    row = _statement(root)
    return SEC.nontriviality_of(
        root, str(row["statement_full"]), stmt_id=_SID,
        path_groups=CL._path_groups_of(row),
        proofs_by_path=CL._current_proofs_by_path(root, row),
        current_deps_sha=CL._current_deps_sha(row, _deps(root)))


# ================================================================ a）洗稿不动档位


def test_a_rewording_does_not_move_the_path_or_the_statement_tier(
        tmp_path: pathlib.Path) -> None:
    """a：洗一稿（依赖集不变）⇒ 路径 level 与命题级 min 都不变，只多一条 `text_drift`。

    改前红（版本闸第一版）：正文 sha 一变就判"档位过期"、level 读成 None ——
    而命题级取历史最小值 ⇒ 重判若给更低档，这个命题会被永久压低。
    """
    root = _ws(tmp_path, proofs={1: _PROOF_V1, 2: _PROOF_V1})
    _judge(root, paths={1: _PROOF_V1, 2: _PROOF_V1}, level=2)
    _rewrite(root, 1, _PROOF_V2)

    got = _read(root)
    assert got["level"] == 2 and got["statement_level"] == 2, got
    assert got["version"] == TL.NT_VERSION_TEXT_DRIFT, got
    assert got["text_drift"] is True and got["paths_text_drift"] == [1], got

    reading = CL.nontriviality_reading(root)
    assert reading["counts"]["T2"] == 1 and reading["ok_total"] == 1, reading["counts"]
    assert reading["text_drift_total"] == 1, reading
    assert reading["needs_rejudge_total"] == 0, reading
    assert [x["stmt_id"] for x in reading["text_drift_tiers"]] == [_SID], reading


# ================================================================ b）换论证要点名


def test_b_a_dependency_change_asks_for_a_rejudge(tmp_path: pathlib.Path) -> None:
    """b：依赖集多一条（证明正文一字未动）⇒ `needs_rejudge`，不许沿用旧档。

    这才是"换了一份论证"的形态：旧的档位是对旧依赖集的那个证明给的。
    """
    root = _ws(tmp_path, deps=[_deps_row()])
    _judge(root, level=1)
    deps = [_deps_row(), _deps_row(dep_id="000001", source="000035")]
    (root / "data" / "dependencies.json").write_text(
        json.dumps({"rows": deps}, ensure_ascii=False), encoding="utf-8")

    got = _read(root)
    assert got["version"] == TL.NT_VERSION_NEEDS_REJUDGE, got
    assert got["level"] is None, got
    assert got["paths_needs_rejudge"] == [1], got
    assert got["needs_rejudge_detail"][0]["recorded_level"] == 1, got["needs_rejudge_detail"]

    reading = CL.nontriviality_reading(root)
    assert reading["counts"]["T1"] == 0 and reading["counts"]["needs_rejudge"] == 1, (
        reading["counts"])
    assert reading["ok_total"] == 0 and reading["needs_rejudge_total"] == 1, reading


# ================================================================ c）没有研判行


def test_c_no_judgment_row_is_unjudged_and_an_old_row_is_unchecked(
        tmp_path: pathlib.Path) -> None:
    """c：没有研判行 ⇒ 仍不是一档（`unjudged`）；旧行没有依赖指纹 ⇒ `unchecked` 不是
    `needs_rejudge`。两件事分得开。
    """
    empty = _ws(tmp_path / "none")
    none_got = _read(empty)
    assert none_got["level"] is None and none_got["tri"] == "unknown", none_got
    none_reading = CL.nontriviality_reading(empty)
    assert none_reading["counts"]["unjudged"] == 1, none_reading["counts"]
    assert none_reading["counts"]["needs_rejudge"] == 0, none_reading["counts"]

    old = _ws(tmp_path / "old", deps=[_deps_row()])
    _judge(old, level=1, deps_sha="")          # 2026-11-25 之前的行：没有 judged_deps_sha
    old_got = _read(old)
    assert old_got["version"] == TL.NT_VERSION_UNCHECKED, old_got
    assert old_got["level"] == 1, old_got
    old_reading = CL.nontriviality_reading(old)
    assert old_reading["counts"]["T1"] == 1 and old_reading["counts"]["unjudged"] == 0, (
        old_reading["counts"])
    assert old_reading["counts"]["needs_rejudge"] == 0, old_reading["counts"]
    assert old_reading["version_counts"].get("unchecked") == 1, old_reading["version_counts"]


# ================================================================ d）反真空两端


def test_d_i_removing_the_needs_rejudge_guard_falls_back_to_carrying(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d-i：摘掉 `needs_rejudge` 判据 ⇒ b 退回"沿用旧档"（那是红的方向）。

    桩把 `_tier_reading` 的 `needs_rejudge` 折成 `unchecked`（= 只按正文轴读）。
    这一条证明 b 的红来自依赖守卫本身。
    """
    root = _ws(tmp_path, deps=[_deps_row()])
    _judge(root, level=1)
    deps = [_deps_row(), _deps_row(dep_id="000001", source="000035")]
    (root / "data" / "dependencies.json").write_text(
        json.dumps({"rows": deps}, ensure_ascii=False), encoding="utf-8")
    assert CL.nontriviality_reading(root)["needs_rejudge_total"] == 1

    real = TL._tier_reading

    def _no_guard(row: Any, *, expected_judged_sha: str | None,
                  expected_deps_sha: str | None) -> dict[str, Any]:
        got = real(row, expected_judged_sha=expected_judged_sha,
                   expected_deps_sha=expected_deps_sha)
        if got["version"] == TL.NT_VERSION_NEEDS_REJUDGE:
            return {**got, "version": TL.NT_VERSION_UNCHECKED, "deps": "unversioned"}
        return got

    monkeypatch.setattr(TL, "_tier_reading", _no_guard)
    reading = CL.nontriviality_reading(root)
    assert reading["needs_rejudge_total"] == 0, reading
    assert reading["counts"]["T1"] == 1, reading["counts"]
    assert _read(root)["level"] == 1, _read(root)


def test_d_ii_removing_the_text_drift_reading_keeps_the_tier_but_loses_the_cell(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d-ii：摘掉 `text_drift` 读数 ⇒ a 仍绿（档位照旧沿用），但那一格读数消失。

    业主的口径是"洗稿不动档位"，所以摘掉漂移读数不该改档位；它与 d-i 的区别正是
    这条闸的信息读数与判定读数分得开。
    """
    root = _ws(tmp_path, proofs={1: _PROOF_V1, 2: _PROOF_V1})
    _judge(root, paths={1: _PROOF_V1, 2: _PROOF_V1}, level=2)
    _rewrite(root, 1, _PROOF_V2)
    assert CL.nontriviality_reading(root)["text_drift_total"] == 1

    real = TL._tier_reading

    def _no_drift(row: Any, *, expected_judged_sha: str | None,
                  expected_deps_sha: str | None) -> dict[str, Any]:
        got = real(row, expected_judged_sha=expected_judged_sha,
                   expected_deps_sha=expected_deps_sha)
        if got["version"] == TL.NT_VERSION_TEXT_DRIFT:
            return {**got, "version": TL.NT_VERSION_CHECKED,
                    "text": "same", "text_drift": False}
        return got

    monkeypatch.setattr(TL, "_tier_reading", _no_drift)
    reading = CL.nontriviality_reading(root)
    assert reading["text_drift_total"] == 0, reading
    assert reading["counts"]["T2"] == 1, reading["counts"]
    assert _read(root)["level"] == 2, _read(root)


# ================================================================ e）000030 的形态


def test_e_000030_shape_a_proof_on_the_path_manuscript_is_not_a_drift(
        tmp_path: pathlib.Path) -> None:
    """e：判料是某路径稿上的证明、而命题行 `proof_text` 是空串 ⇒ 不是漂移。

    真机 `demo/lp-ball-22` 的 000030：path 2 的判料 = `manuscripts/F/f-proof-000003.md`
    的证明节（重算与行上 sha 逐字相等），命题行 `proof_text` 是空串。按路径取材料
    ⇒ 正文没漂移；按命题行那一格取 ⇒ 会误报 `text_drift`（并让一整条 T0 变成"过期"）。
    """
    root = _ws(tmp_path, proofs={1: _PROOF_V1, 2: _PROOF_V1}, statement_proof="")
    _judge(root, paths={2: _PROOF_V1}, level=0)

    got = _read(root)
    assert got["text_drift"] is False and got["version"] != TL.NT_VERSION_TEXT_DRIFT, got
    assert got["level"] == 0, got
    assert got["paths_unjudged"] == [1], got          # 第 1 条路径本来就没判
    assert CL.nontriviality_reading(root)["text_drift_total"] == 0


# ================================================================ f）接线反真空


def test_f_the_closing_reading_really_passes_both_materials(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f：收工读数真的把"按路径的现盘证明"与"依赖指纹"传下去了。

    把这两个实参丢掉（= 只传命题正文）⇒ `needs_rejudge` 与 `text_drift` 一起消失、
    旧档被沿用 —— 这两个读数不是恒真的，它们靠那两句传参。
    """
    root = _ws(tmp_path, deps=[_deps_row()])
    _judge(root, level=1)
    deps = [_deps_row(), _deps_row(dep_id="000001", source="000035")]
    (root / "data" / "dependencies.json").write_text(
        json.dumps({"rows": deps}, ensure_ascii=False), encoding="utf-8")
    assert CL.nontriviality_reading(root)["needs_rejudge_total"] == 1

    real = SEC.nontriviality_of

    def _dropped(root_: Any, statement_full: str, **kw: Any) -> dict[str, Any]:
        kw.pop("proofs_by_path", None)
        kw.pop("current_deps_sha", None)
        return real(root_, statement_full, **kw)

    HOME.patch(monkeypatch, "nontriviality_of", _dropped)
    dropped = CL.nontriviality_reading(root)
    assert dropped["needs_rejudge_total"] == 0, dropped
    assert dropped["text_drift_total"] == 0, dropped
    assert dropped["counts"]["T1"] == 1, dropped["counts"]


# ================================================================ g）逐路径


def test_g_each_path_is_checked_against_its_own_manuscript(
        tmp_path: pathlib.Path) -> None:
    """g：两条路径各核各的稿；洗 path 2 不影响 path 1，命题级 min 也不动。"""
    root = _ws(tmp_path, proofs={1: _PROOF_V1, 2: _PROOF_V1})
    _judge(root, paths={1: _PROOF_V1, 2: _PROOF_V1}, level=1)
    _rewrite(root, 2, _PROOF_V2)

    got = _read(root)
    assert got["paths_text_drift"] == [2], got
    assert got["level"] == 1 and got["statement_level"] == 1, got
    by_path = {p["path_group"]: p for p in got["paths"]}
    assert by_path[1]["version"] == TL.NT_VERSION_CHECKED, by_path[1]
    assert by_path[2]["version"] == TL.NT_VERSION_TEXT_DRIFT, by_path[2]


# ================================================================ h）不进高档清单


def test_h_needs_rejudge_never_reaches_the_high_tier_list(
        tmp_path: pathlib.Path) -> None:
    """h：依赖集变了 ⇒ 不沿用 T4，收工读数里也没有那条 T3/T4 读数。"""
    root = _ws(tmp_path, deps=[_deps_row()])
    _judge(root, level=4)
    deps = [_deps_row(), _deps_row(dep_id="000001", source="000035")]
    (root / "data" / "dependencies.json").write_text(
        json.dumps({"rows": deps}, ensure_ascii=False), encoding="utf-8")

    reading = CL.nontriviality_reading(root)
    assert reading["counts"]["T4"] == 0, reading["counts"]
    assert reading["counts"]["needs_rejudge"] == 1, reading["counts"]
    assert reading["high_tier_total"] == 0, reading["high_tier"]
    assert reading["t4_ladder_problems"] == [], reading["t4_ladder_problems"]
