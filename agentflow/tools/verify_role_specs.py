#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""只读核对 `docs/ROLE-SPECS.md` 与当前代码里的权限面是否一致。

`docs/` 是手写文档：本工具不再提供 `--write` / `--only`，也不会改写任何文档字节。
它做两件事：

1. 真的装配一次工具层，量出工具面（`live_tool_face()`，全仓唯一那份"怎么量"——
   `tests/test_release_all.py` 的 `cli tools` 对账也投影自它）；
2. 把 `docs/ROLE-SPECS.md` 里可机械对账的三张表与代码比较：
   - §2 的逐角色动作数 == `specs.action_table()`；
   - §4 的召唤边 == `capabilities.ALLOWED_EDGES`；
   - §5 的写集 == `capabilities.WRITE_SETS`；
   并要求 68（动作总数）/ 57（M 可召唤）/ 32（边数）这三个现算值出现在正文。

退出码（三态，与其余门同一条纪律）：
  0 = 查过了，一致；
  1 = 查过了，有对不上的项（逐条打印）；
  2 = 没查成（文档不在 / 读不出，或包 import 不进来 —— 2 绝不折成 0）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC_REL = Path("docs") / "ROLE-SPECS.md"

#: 现场角色集合的期望值：`schema.ROLES` 的十个专家 + 主控 M。
EXPECTED_ROLES = ("A", "B", "C", "D", "E", "F", "G", "H", "V", "L", "M")


def _counts(items: list) -> tuple[dict[str, int], dict[str, int], int]:
    """一组 ToolSpec 的两根轴分布 + 需审批数。"""
    se: dict[str, int] = {}
    ext: dict[str, int] = {}
    for s in items:
        se[str(s.side_effect)] = se.get(str(s.side_effect), 0) + 1
        ext[str(s.external)] = ext.get(str(s.external), 0) + 1
    return se, ext, sum(1 for s in items if s.needs_approval)


def live_tool_face(*, root: Path) -> tuple[dict | None, str]:
    """真的装配一次注册表，返回工具面的全部读数；取不到时返回 `(None, 原因)`。

    这一份是"同一件事怎么量"的唯一实现：`tests/test_release_all.py` 的
    `cli tools` 对账直接调用它，不再自己装配一份。返回的键：
    `total` / `modules` / `loaded` / `names` / `roles` / `counts_by_role` /
    `by_role` / `se` / `ext` / `appr` / `forms` / `leaks` / `shared_names` /
    `shared_total` / `lean_off`（`total` / `se` / `ext` / `appr`）/
    `lean_off_modules` / `modules_declared`。
    """
    try:
        sys.path.insert(0, str(root / "src"))
        import functools
        import tempfile

        from agentflow import schema as S
        from agentflow.store import Store
        from agentflow.tools import _MODULES, ROLES, SIDE_EFFECTS_WRITE, build_registry
    except Exception as exc:  # noqa: BLE001 - 任何 import 失败都是"没查成"
        return None, f"装配不了工具层（{type(exc).__name__}: {exc}）⇒ 对账没做"
    try:
        with tempfile.TemporaryDirectory(prefix="role-specs-face-") as _td:
            d = Path(_td)
            st = Store(d)
            st.init()
            built = build_registry(store=st, workspace_root=d, strict=True)
            reg = built.registry
            roles = tuple(ROLES) + (S.CONDUCTOR_ROLE,)
            names = sorted(reg.names())
            by_role: dict[str, dict] = {}
            for r in roles:
                specs = [reg.get(n) for n in sorted(x.name for x in reg.for_role(r))]
                se, ext, appr = _counts(specs)
                by_role[r] = {
                    "total": len(specs), "se": se, "ext": ext, "appr": appr,
                    "names": {s.name for s in specs},
                }
            specs = [reg.get(n) for n in names]
            se, ext, appr = _counts(specs)
            side_by_name = {s.name: str(s.side_effect) for s in specs}
            ext_by_name = {s.name: str(s.external) for s in specs}
            forms: dict[str, int] = {}
            for s in specs:
                h = s.handler
                if isinstance(h, functools.partial):
                    key = "partial"
                elif getattr(h, "__name__", "") == "<lambda>":
                    key = "lambda"
                elif getattr(h, "__closure__", None):
                    key = "closure"
                else:
                    key = "function"
                forms[key] = forms.get(key, 0) + 1
            # Lean 关档 = 砍掉 formal.*（`leanscope.LEAN_ONLY_TOOL_MODULES` 只装不装那一件事）。
            off = [s for s in specs if not s.name.startswith("formal.")]
            off_se, off_ext, off_appr = _counts(off)
            # A–H 八角色的交集（"共有面"）：写作面与 L 的"多出来那批"都由它派生。
            eight = [by_role[r]["names"] for r in ("A", "B", "C", "D", "E", "F", "G", "H")]
            shared = set.intersection(*eight) if eight else set()
            leaks = {
                r: len([n for n in by_role[r]["names"] if reg.get(n).side_effect in SIDE_EFFECTS_WRITE])
                for r in ("C", "H", "V")
            }
    except Exception as exc:  # noqa: BLE001 - 装配期抛异常同样是"没查成"
        return None, f"装配注册表失败（{type(exc).__name__}: {exc}）⇒ 对账没做"
    return {
        "total": len(specs),
        "modules": len(built.loaded),
        "loaded": list(built.loaded),
        "names": names,
        "roles": list(roles),
        "counts_by_role": {r: by_role[r]["total"] for r in roles},
        "by_role": by_role,
        "se": se, "ext": ext, "appr": appr,
        "side_by_name": side_by_name, "ext_by_name": ext_by_name,
        "forms": forms,
        "leaks": leaks,
        "shared_names": sorted(shared),
        "shared_total": len(shared),
        "lean_off": {"total": len(off), "se": off_se, "ext": off_ext, "appr": off_appr},
        "lean_off_modules": list(built.lean_off),
        "modules_declared": len(_MODULES),
    }, ""


def live_tool_counts(*, root: Path) -> tuple[dict[str, int] | None, str]:
    """每角色的工具条数 `({角色: 条数}, "")`；取不到时 `(None, 原因)`。"""
    face, why = live_tool_face(root=root)
    if face is None:
        return None, why
    return dict(face["counts_by_role"]), ""


def live_roles(*, root: Path) -> tuple[tuple[str, ...] | None, str]:
    """真的 import 一次包，返回 `(现场角色集合, 原因)`；取不到时 `(None, 原因)`。"""
    try:
        sys.path.insert(0, str(root / "src"))
        from agentflow import schema as S
        from agentflow.tools import ROLES
    except Exception as exc:  # noqa: BLE001 - 任何 import 失败都是"没查成"
        return None, f"装配不了角色名单（{type(exc).__name__}: {exc}）⇒ 角色集合对账没做"
    return tuple(ROLES) + (S.CONDUCTOR_ROLE,), ""


def _live_face_tables(root: Path) -> tuple[dict | None, str]:
    """权限面四张表的现算值（动作 / 边 / 写集 / 角色名单），取不到时 `(None, 原因)`。"""
    try:
        sys.path.insert(0, str(root / "src"))
        from agentflow import capabilities as C
        from agentflow import schema as S
        from agentflow import specs
    except Exception as exc:  # noqa: BLE001
        return None, f"装配不了权限面（{type(exc).__name__}: {exc}）"
    table = specs.action_table()
    roles = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)
    return {
        "roles": roles,
        "actions": {r: len(table.get(r, ())) for r in roles},
        "action_total": sum(len(v) for v in table.values()),
        "edges": {r: set(v) for r, v in C.ALLOWED_EDGES.items()},
        "edge_total": sum(len(v) for v in C.ALLOWED_EDGES.values()),
        "write_sets": {r: set(v) for r, v in C.WRITE_SETS.items()},
        "summonable": sum(len(C.actions_for(r)) for r in C.ALLOWED_EDGES["M"]),
    }, ""


def _section(text: str, number: str) -> str:
    """取 `## <number>. …` 这一节正文（到下一个 `## ` 为止）；读不到返回空串。"""
    m = re.search(rf"^##\s+{re.escape(number)}\.\s*[^\n]*\n(.*?)(?=^##\s|\Z)",
                  text, re.M | re.S)
    return m.group(1) if m else ""


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def check_doc(doc: Path, *, actions: dict[str, int], edges: dict[str, set[str]],
              write_sets: dict[str, set[str]], action_total: int, edge_total: int,
              summonable: int, roles: tuple[str, ...]) -> dict:
    """把文档的三张表与现算权限面对账 ⇒ `{"verdict", "problems", "facts"}`。"""
    if not doc.is_file():
        return {"verdict": "unknown", "problems": [f"规格文档不在盘上：{doc}"], "facts": {}}
    try:
        text = doc.read_text(encoding="utf-8")
    except OSError as exc:
        return {"verdict": "unknown", "problems": [f"规格文档读不到：{doc}（{exc}）"], "facts": {}}
    if not text.strip():
        return {"verdict": "unknown", "problems": [f"规格文档是空的：{doc}"], "facts": {}}
    problems: list[str] = []
    facts: dict[str, object] = {}

    # ---- 角色与动作数：§2 的那张表（`| 角色 | 定位 | 动作数 | … |`）
    sec2 = _section(text, "2")
    if not sec2:
        problems.append("读不到 §2（角色、动作与权限面总览）⇒ 动作表对账失去对象")
    got_actions: dict[str, int] = {}
    for line in sec2.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = _cells(line)
        if len(cells) < 3:
            continue
        role = cells[0].strip("` ")
        if role in roles:
            nums = [int(c) for c in cells[1:] if re.fullmatch(r"\d+", c)]
            if nums:
                got_actions[role] = nums[0]
    facts["actions"] = got_actions
    if sec2:
        missing = [r for r in roles if r not in got_actions]
        if missing:
            problems.append(f"§2 动作表缺角色：{missing}")
        for r in roles:
            if r in got_actions and got_actions[r] != actions.get(r, 0):
                problems.append(
                    f"§2 写 `{r}` 的动作数 {got_actions[r]}，现算 {actions.get(r, 0)}")
        if got_actions and sum(got_actions.values()) != action_total:
            problems.append(
                f"§2 逐角色动作数之和 {sum(got_actions.values())}，现算总数 {action_total}")

    # ---- 召唤边：§4 的那张表（`| 召唤方 | 出边（允许召唤） | 说明 |`）
    sec4 = _section(text, "4")
    if not sec4:
        problems.append("读不到 §4（召唤边全表）⇒ 边表对账失去对象")
    got_edges: dict[str, set[str]] = {}
    for line in sec4.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = _cells(line)
        if len(cells) < 2:
            continue
        src = cells[0].strip("` ")
        if src in roles:
            cell = cells[1]
            got = set(re.findall(r"(?<![A-Za-z])([A-HVLM])(?![A-Za-z])", cell))
            got_edges[src] = got
    facts["edges"] = {k: sorted(v) for k, v in got_edges.items()}
    if sec4:
        missing = [r for r in roles if r not in got_edges]
        if missing:
            problems.append(f"§4 边表缺角色：{missing}")
        for r in roles:
            if r in got_edges and got_edges[r] != edges.get(r, set()):
                problems.append(
                    f"§4 写 `{r}` 的出边 {sorted(got_edges[r])}，现算 {sorted(edges.get(r, set()))}")

    # ---- 写集：§5 的那张表（`| 角色 | 写集 | 备注 |`）
    sec5 = _section(text, "5")
    if not sec5:
        problems.append("读不到 §5（写集全表）⇒ 写集对账失去对象")
    got_writes: dict[str, set[str]] = {}
    for line in sec5.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = _cells(line)
        if len(cells) < 2:
            continue
        role = cells[0].strip("` ")
        if role in roles:
            got_writes[role] = set(re.findall(r"`([a-z_]+)`", cells[1]))
    facts["write_sets"] = {k: sorted(v) for k, v in got_writes.items()}
    if sec5:
        missing = [r for r in roles if r not in got_writes]
        if missing:
            problems.append(f"§5 写集表缺角色：{missing}")
        for r in roles:
            if r in got_writes and got_writes[r] != write_sets.get(r, set()):
                problems.append(
                    f"§5 写 `{r}` 的写集 {sorted(got_writes[r])}，现算 {sorted(write_sets.get(r, set()))}")

    # ---- 三个总读数：68 / 57 / 32 必须出现在正文
    for label, value in (("动作总数", action_total), ("M 可召唤", summonable), ("召唤边数", edge_total)):
        if not re.search(rf"(?<!\d){value}(?!\d)", text):
            problems.append(f"正文里读不到{label} {value}（现算值）")

    verdict = "ok" if not problems else "incomplete"
    return {"verdict": verdict, "problems": problems, "facts": facts}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if any(a in {"--write", "--only", "--date-stamp", "--version-stamp"} for a in args):
        print("`--write` / `--only` / 观测声明参数已退役：docs 是手写文档，本工具只读、不覆写任何文件。",
              file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(
        prog="verify_role_specs.py",
        description="只读核对 docs/ROLE-SPECS.md 与当前代码的权限面（不写任何文件）。")
    parser.add_argument("--root", default=str(ROOT), help="产品根（含 docs/ 与 src/）；默认本仓库")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    ns = parser.parse_args(args)
    root = Path(ns.root).resolve()
    doc = root / DOC_REL

    tables, why = _live_face_tables(root)
    if tables is None:
        payload = {"verdict": "unknown", "reason": why, "problems": [why]}
        print(json.dumps(payload, ensure_ascii=False, indent=2) if ns.json else f"没查成：{why}")
        return 2
    face, face_why = live_tool_face(root=root)
    if face is None:
        payload = {"verdict": "unknown", "reason": face_why, "problems": [face_why]}
        print(json.dumps(payload, ensure_ascii=False, indent=2) if ns.json else f"没查成：{face_why}")
        return 2
    if tuple(tables["roles"]) != EXPECTED_ROLES:
        why = (f"现场角色集合 {list(tables['roles'])} 与工具里的 EXPECTED_ROLES "
               f"{list(EXPECTED_ROLES)} 不一致")
        payload = {"verdict": "unknown", "reason": why, "problems": [why]}
        print(json.dumps(payload, ensure_ascii=False, indent=2) if ns.json else f"没查成：{why}")
        return 2

    result = check_doc(doc, actions=tables["actions"], edges=tables["edges"],
                       write_sets=tables["write_sets"], action_total=tables["action_total"],
                       edge_total=tables["edge_total"], summonable=tables["summonable"],
                       roles=tuple(tables["roles"]))
    result["doc"] = str(doc)
    result["tools"] = {"lean_on": face["total"], "lean_off": face["lean_off"]["total"],
                       "modules_on": face["modules"]}
    if ns.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if result["verdict"] == "ok":
            print(f"[ok] {DOC_REL.as_posix()} 的 §2 动作表 / §4 边表 / §5 写集与现算一致"
                  f"（动作 {tables['action_total']}、M 可召唤 {tables['summonable']}、"
                  f"边 {tables['edge_total']}、工具 {face['total']}/{face['lean_off']['total']}）")
        else:
            for p in result["problems"]:
                print(f"[FAIL] {p}")
            print(f"结论：{len(result['problems'])} 处与现算不一致")
    if result["verdict"] == "ok":
        return 0
    return 1 if result["verdict"] == "incomplete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
