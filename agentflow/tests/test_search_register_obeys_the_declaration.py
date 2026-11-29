# -*- coding: utf-8 -*-
"""判据（DECLAREGATE，2026-11-21）：`search.register` 收编工作区文件时，同一道声明闸。

## 业主口径（逐字裁定）

「只有用户在提示词里明确点名的文件/目录才可入库；未点名只可当研究参考、不可入库
（fail-closed）」。

## 现场（DANGLE 取证，真机证据）

这道闸此前只长在 `search.ingest_local` 的非 dry 档（`locallib.undeclared_workspace_books`
→ `is_declared`），而 `search.register` 是另一条能把工作区文件收编进 `library/<lit_id>/`
并写成 `literature` 行的直写口 —— 它一份声明都不核。真机 `lp-ball-12` 的
`lit:000000` 就是这样把 `downloads/` 里那份 PDF 收编进库的（`data/events.jsonl`
seq=80，`note="search.register"`）。

## 守的几件事（每件都带反真空）

| # | 判据 | 反真空 |
|---|---|---|
| a | 无声明文件 + `search.register(path=工作区文件)` ⇒ 受控拒 `not_declared_reference`、零行、文件没动 | 把声明判据（或接线）打桩掉 ⇒ a 必红 |
| a' | 拒信点名声明文件、M 的动作、以及「只能当研究参考」 | — |
| b | 声明覆盖（目录 `source/` / 整条路径 / 裸文件名）⇒ 照常收编（正控），原件留在投放处（2026-11-24：收编 = 复制） | 把 `locallib.keeps_original` 打桩成 False ⇒ 投放处那份被搬走 |
| b' | 声明里没有它（逐条验）/ 声明为空 ⇒ 拒，`undeclared` 逐条点名 | — |
| b'' | 声明过了仍要过正文闸：`content_read=false` 时内容性断言照旧被拒 | — |
| c | 声明文件坏 / 形状不对 ⇒ `declaration_unreadable` + `declaration_checked=false`（不是 pass，也不是「你没声明」） | — |
| d | 反真空：打桩声明判据 ⇒ a 不再拒；打桩接线 ⇒ a 不再拒 | — |
| e | 静态：声明判据只有一处实现（`locallib.is_declared` / `read_declaration` / `declaration_verdict`），`ingest_local` 与 `search.register` 共用 | — |
| f | 候选链不是"用户点名了哪个文件"这条判据的对象：内部 registrar 的 `_from_candidate=True` 放行 | — |

## 适用面（有意为之，写在这里免得被误读）

声明判据的核对对象是「这一笔要收编进库的那份工作区文件」（`path`）。`path` 为空的
题录直登没有文件可核 ⇒ 不在这一道判据的面上（那一条的准入依据是候选链的候选行 +
读过正文）。工作区外的路径声明表达不了 ⇒ fail-closed 拒。
"""
from __future__ import annotations

import ast
import json
import pathlib

import pytest

from agentflow import locallib as LL
from agentflow.store import Store
from agentflow.tools import build_for_role
from agentflow.tools import search_tools as ST

#: 一份有正文的本地文件（`.txt` 在抽取支持面内）。
_BODY = ("Hyperplane sections of convex bodies and the volume estimate theorem give a "
         "sharp bound for maximal central sections of the unit cube. " * 4)

#: `locallib` 里那句三段式声明的形状（与 `test_undeclared_reference_is_refused` 同源）。
_REL = "source/paper-0.txt"

#: 会命中正文闸的一句（`litavail.content_assertion` 判"内容性断言"）。
_CLAIM = "该文用 Bohr-Mollerup 定理给出 log Γ 的精确值，并证明了不等式"


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    (st.root / "source").mkdir(parents=True, exist_ok=True)
    (st.root / "source" / "paper-0.txt").write_text(_BODY, encoding="utf-8")
    return st


def _declare(st: Store, paths: list[str], verbatim: str = "用户点名了这些") -> None:
    (st.root / LL.DECLARATION_NAME).write_text(
        json.dumps({"paths": paths, "verbatim": verbatim}, ensure_ascii=False),
        encoding="utf-8")


def _reg(st: Store):
    registry = build_for_role("A", store=st, workspace_root=st.root).registry
    registry.bound_role = "A"
    return registry


def _register(reg, **kw):
    args = {"role": "A", "title": "Probe paper", "type_code": "J",
            "summary": "题录：一篇讨论超平面截面的论文", "path": _REL}
    args.update(kw)
    return reg.call("search.register", **args)


def _refused(res, st: Store) -> list[str]:
    """这一笔"应被拒却入库了"的问题（空 = 拒得对，且盘上真的是零写入）。"""
    problems: list[str] = []
    if res.ok:
        problems.append("这笔登记成功了 —— 未声明的文件被放进了 literature（fail-closed 没生效）")
    kind = str((res.meta or {}).get("kind") or "")
    if kind != "not_declared_reference":
        problems.append(f"拒信的理由码不是 not_declared_reference（是 {kind!r}）")
    if (res.meta or {}).get("recorded") is not False:
        problems.append(f"拒信没有说 recorded=False（是 {(res.meta or {}).get('recorded')!r}）")
    if st.rows("literature"):
        problems.append(f"库里有 {len(st.rows('literature'))} 行 literature —— 拒了却写了行")
    if not (st.root / _REL).is_file():
        problems.append("被拒的那份文件被搬走了 —— 拒信说的「零写入」不成立")
    adopted = [p for p in (st.root / "library").glob("*") if p.is_dir()]
    if adopted:
        problems.append(f"library/ 下建了目录 {[p.name for p in adopted]} —— 拒了却动了盘")
    return problems


def _unchecked(res, st: Store) -> list[str]:
    """这一笔必须落在第三态（unchecked）：不是 pass，也不是 `not_declared_reference`。"""
    problems: list[str] = []
    if res.ok:
        problems.append("声明读不出来却登记成功了 —— 把「没查成」折成了「没问题」")
    kind = str((res.meta or {}).get("kind") or "")
    if kind == "not_declared_reference":
        problems.append("把「声明读不出来」折成了「你没声明」—— 三态折叠")
    if kind != "declaration_unreadable":
        problems.append(f"理由码不是 declaration_unreadable（是 {kind!r}）")
    if (res.meta or {}).get("declaration_checked") is not False:
        problems.append("读数里没有 declaration_checked=False（读不出来这件事没显形）")
    if str((res.meta or {}).get("declaration_state") or "") != "unreadable":
        problems.append(f"declaration_state 不是 unreadable（是 "
                        f"{(res.meta or {}).get('declaration_state')!r}）")
    if st.rows("literature"):
        problems.append("声明读不出来却写了 literature 行")
    if not (st.root / _REL).is_file():
        problems.append("声明读不出来时文件被搬走了")
    return problems


# ---------------------------------------------------------------- a 未声明 ⇒ 拒


def test_a_no_declaration_refuses_a_workspace_file_before_any_write(
        tmp_path: pathlib.Path) -> None:
    """a：没有 `RELIABLE-REFERENCES.json` ⇒ `search.register` 受控拒、零写入。

    改前这一笔会进库（真机 lp-ball-12 seq=80：`downloads/*.pdf` 被收编成
    `lit:000000`）。改后：拒在事务之前 —— 既没有 literature 行，也没有把文件
    搬进 `library/`。
    """
    st = _store(tmp_path)
    res = _register(_reg(st))
    assert _refused(res, st) == [], _refused(res, st)
    assert (res.meta or {}).get("declaration_state") == "absent", (res.meta or {})
    assert list((res.meta or {}).get("undeclared") or []) == [_REL], (res.meta or {})


def test_a_the_refusal_names_the_next_step(tmp_path: pathlib.Path) -> None:
    """a'：拒信点名声明文件、M 的动作、以及「只能当研究参考」。"""
    st = _store(tmp_path)
    res = _register(_reg(st))
    error = str(res.error or "")
    for needle in (LL.DECLARATION_NAME, "M 先把用户声明记下来", "研究参考",
                   "零写入"):
        assert needle in error, (needle, error)
    assert str((res.meta or {}).get("how_to_fix") or ""), (res.meta or {})


def test_a_a_declaration_without_this_file_is_refused_item_by_item(
        tmp_path: pathlib.Path) -> None:
    """a'（逐条验）：声明里点名的是别的文件 ⇒ 拒，`undeclared` 逐条点名这一份。"""
    st = _store(tmp_path)
    _declare(st, ["source/other.txt"])
    res = _register(_reg(st))
    assert _refused(res, st) == [], _refused(res, st)
    assert list((res.meta or {}).get("undeclared") or []) == [_REL], (res.meta or {})
    assert (res.meta or {}).get("declaration_state") == "read", (res.meta or {})


def test_a_an_empty_declaration_refuses_everything(tmp_path: pathlib.Path) -> None:
    """a'：声明读得出来但 `paths=[]`（用户这次没点名）⇒ 一份都不许入库。"""
    st = _store(tmp_path)
    _declare(st, [], verbatim="用户这次没点名哪几份")
    res = _register(_reg(st))
    assert _refused(res, st) == [], _refused(res, st)


# ---------------------------------------------------------------- b 声明覆盖 ⇒ 放行


@pytest.mark.parametrize("declared", ["source/", _REL, "paper-0.txt"])
def test_b_a_declared_file_is_adopted(tmp_path: pathlib.Path, declared: str) -> None:
    """b：三种声明写法（目录 / 整条路径 / 裸文件名）都算「用户点名」⇒ 照常收编。"""
    st = _store(tmp_path)
    _declare(st, [declared])
    res = _register(_reg(st))
    assert res.ok, (res.error, dict(res.meta))
    data = res.unwrap()
    assert data["created"] is True, data
    # 2026-11-25 裁定之后收编落点唯一：`<6位号>/<清洗名>`（推翻 B2a 的扁平落点）。
    lit_id = str(data.get("lit_id") or "")
    assert data["path"] == f"{lit_id}/paper-0.txt", data
    assert (st.root / "library" / data["path"]).is_file()
    assert sorted(p.name for p in (st.root / "library").iterdir() if p.is_dir()) == [lit_id]
    # 2026-11-24（SEED-LANDING-FIX ①）：投放处（`source/`）里的那份留在原处。
    # 声明的 `paths` 写的就是这条路；收编搬走它，`check_declaration` 的 `declared_empty`
    # 就会红 —— 所以收编 = 复制一份进库。
    assert (st.root / _REL).is_file(), (
        "收编把投放处（source/）的那份搬走了 —— 声明里写的就是这条路")
    assert (st.root / _REL).read_text(encoding="utf-8") == _BODY, "原件被改写/截断了"
    assert len(st.rows("literature")) == 1


def test_b_the_content_gate_still_applies_after_the_declaration_passes(
        tmp_path: pathlib.Path) -> None:
    """b''：声明过了不等于正文也过了 —— `content_read=false` + 内容性断言照旧受控拒。

    这条钉的是顺序：声明闸放行之后，正文闸（`_content_claim_refusal`）还在。
    """
    st = _store(tmp_path)
    _declare(st, ["source/"])
    res = _register(_reg(st), title="Gamma, beta, zeta", summary=_CLAIM)
    assert res.ok is False, ("内容性断言竟然进了库", res.data)
    assert res.meta.get("kind") == "content_assertion_without_content", res.meta
    assert res.meta.get("claim"), res.meta
    assert st.rows("literature") == [], "被拒的行不许有半个字节落盘"
    assert (st.root / _REL).is_file(), "正文闸拒的那一笔也不许动文件"


# ---------------------------------------------------------------- c 读不出来 ⇒ unchecked


@pytest.mark.parametrize("broken", ["{not json", "[]", '{"paths": "source/"}'])
def test_c_an_unreadable_declaration_is_unchecked(tmp_path: pathlib.Path,
                                                 broken: str) -> None:
    """c：声明在盘上但读不出来 / 形状不对 ⇒ unchecked（不是 pass，也不是「你没声明」）。"""
    st = _store(tmp_path)
    (st.root / LL.DECLARATION_NAME).write_text(broken, encoding="utf-8")
    res = _register(_reg(st))
    assert _unchecked(res, st) == [], _unchecked(res, st)
    assert "读不出来" in str(res.error or "") or "形状不对" in str(res.error or ""), res.error


# ---------------------------------------------------------------- d 反真空


def test_d_stubbing_the_declaration_verdict_makes_the_refusal_disappear(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（a 的反真空）：把判据打桩成「全放行」⇒ 同一笔就不再被拒（a 必红）。

    先确认不打桩时拒得对，再打桩：打桩后仍然拒 ⇒ a 不是这块判据给的结论。
    """
    st = _store(tmp_path)
    reg = _reg(st)
    assert _refused(_register(reg), st) == [], "夹具前提：不打桩时这一笔应当被拒得对"

    def _all_declared(_root, rel_paths=()):
        return {"state": LL.DECLARATION_READ, "checked": True,
                "declaration": str(LL.declaration_path(st.root)),
                "paths": ("source/",), "undeclared": (), "problem": ""}

    monkeypatch.setattr(LL, "declaration_verdict", _all_declared)
    res = _register(reg)
    assert res.ok is True, ("判据被打桩成全放行之后仍然拒 —— 它没有在用 `declaration_verdict`",
                            res.error)


def test_d_stubbing_the_wiring_makes_the_refusal_disappear(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（a 的反真空，接线那一半）：把 `_declaration_refusal` 从 `_h_register` 摘掉 ⇒ 进库。"""
    st = _store(tmp_path)
    reg = _reg(st)
    assert _refused(_register(reg), st) == [], "夹具前提：不打桩时这一笔应当被拒得对"
    monkeypatch.setattr(ST, "_declaration_refusal", lambda *a, **k: None)
    res = _register(reg)
    assert res.ok is True, ("接线被打桩掉之后仍然拒 —— a 不是 `_h_register` 里这道闸给的",
                            res.error)
    assert st.rows("literature"), "打桩之后应当真的进库（否则反真空打不中）"


# ---------------------------------------------------------------- e 静态：一处实现


def _tree(path: pathlib.Path) -> ast.Module:
    """AST（静音解析期告警：被解析的源码里可能有无关的非法转义序列）。"""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        return ast.parse(path.read_text(encoding="utf-8"))


def _defined_names(path: pathlib.Path) -> set[str]:
    tree = _tree(path)
    return {n.name for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _calls_in(path: pathlib.Path) -> set[str]:
    tree = _tree(path)
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name):
                out.add(fn.id)
            elif isinstance(node.func, ast.Attribute):
                out.add(node.func.attr)
    return out


def _caller_of(path: pathlib.Path, callee: str) -> set[str]:
    """哪些函数体里直接调了 `callee`。"""
    tree = _tree(path)
    out: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for inner in ast.walk(node):
            if not isinstance(inner, ast.Call):
                continue
            fn = inner.func
            name = fn.id if isinstance(fn, ast.Name) else (
                fn.attr if isinstance(fn, ast.Attribute) else "")
            if name == callee:
                out.add(node.name)
    return out


def test_e_the_declaration_criterion_has_one_implementation() -> None:
    """e：声明判据（读 + 匹配）只有一处实现，且两条写口都从它上面走。"""
    root = pathlib.Path(__file__).resolve().parents[1] / "src" / "agentflow"
    locallib = root / "locallib.py"
    tools = root / "tools" / "search_tools.py"
    problems: list[str] = []

    # 1) 全仓只有 `locallib` 定义这两个名字（别的模块若也定义一份，就是第二份判据）。
    for module in root.rglob("*.py"):
        names = _defined_names(module)
        for name in ("is_declared", "read_declaration"):
            if name in names and module != locallib:
                problems.append(f"{module.relative_to(root)} 也定义了 {name} —— 判据有两份")
    for name in ("is_declared", "read_declaration", "declaration_verdict"):
        if name not in _defined_names(locallib):
            problems.append(f"locallib.py 里没有 {name}")

    # 2) 工具层不许自己调 `is_declared` / `read_declaration`：只能经 `declaration_verdict`。
    tool_calls = _calls_in(tools)
    for name in ("is_declared", "read_declaration"):
        if name in tool_calls:
            problems.append(f"search_tools.py 直接调了 {name} —— 绕过了一处实现")

    # 3) 两条写口都走到它：`search.register` → `_declaration_refusal` → declaration_verdict；
    #    `search.ingest_local` → `undeclared_workspace_books` → declaration_verdict。
    if "_h_register" not in _caller_of(tools, "_declaration_refusal"):
        problems.append("`_h_register` 没有调用 `_declaration_refusal`")
    if "declaration_verdict" not in _calls_in(tools):
        problems.append("search_tools.py 里没有一处调用 declaration_verdict")
    if "_h_ingest_local" not in _caller_of(tools, "undeclared_workspace_books"):
        problems.append("`_h_ingest_local` 没有调用 `undeclared_workspace_books`")
    if "declaration_verdict" not in _caller_of(locallib, "read_declaration"):
        problems.append("`declaration_verdict` 没有调用 `read_declaration`")
    if "declaration_verdict" not in _caller_of(locallib, "is_declared"):
        problems.append("`declaration_verdict` 没有调用 `is_declared`")
    if "undeclared_workspace_books" not in _caller_of(locallib, "declaration_verdict"):
        problems.append("`undeclared_workspace_books` 没有走 declaration_verdict —— "
                        "ingest_local 与 search.register 会各判一份")
    assert not problems, "声明判据不是一处实现：\n  " + "\n  ".join(problems)


# ---------------------------------------------------------------- f 候选链豁免


def test_f_the_candidate_chain_is_not_judged_by_the_file_declaration(
        tmp_path: pathlib.Path) -> None:
    """f：候选链的准入依据是候选行 + 读过正文，不是「用户点名了哪个文件」。

    `lit.admit` / `lit.admit_all` 内部的 registrar 带模型不可见的 `_from_candidate=True`：
    同样一份 `downloads/` 下的候选源文件，直登会被声明闸拒，经候选链照常收编
    （那条链另有 `no_read_evidence` 与正文闸守着）。
    """
    st = _store(tmp_path)
    ctx = ST._Ctx(workspace=st.root, store=st)
    without = ST._h_register(ctx, "Candidate paper", "J", "题录：直登的一篇",
                             path=_REL)
    assert without.ok is False and without.meta.get("kind") == "not_declared_reference", (
        "夹具前提不成立：没有候选来源的直登必须被声明闸拒", dict(without.meta))
    allowed = ST._h_register(ctx, "Candidate paper", "J", "题录：候选链进来的一篇",
                             path=_REL, _from_candidate=True)
    assert allowed.ok is True, allowed.error
    assert allowed.data["created"] is True, allowed.data
    assert allowed.data["path"] == f"{allowed.data['lit_id']}/paper-0.txt", allowed.data
