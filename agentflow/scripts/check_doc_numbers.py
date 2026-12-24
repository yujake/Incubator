# -*- coding: utf-8 -*-
"""`check_doc_numbers` —— 手写文档里的「当前事实」与代码现算值对账（只读）。

`docs/` 全部改写为按当前源码手写、凝练的文档之后，旧版「250 个数字槽 / 行号表 /
LIVE-READINGS 块」不再存在；本工具相应收成一条窄口径：

1. 现算一遍当前关键事实：`PROMPT_VERSION`、角色数、动作总数与 M 可召唤数、召唤边数、
   在用表数、收工门格数与格状态数、CLI 组数与子命令数、网页导航页数与客户端路由数、
   API 总数 / GET / POST、工具面（Lean 开 / 关的件数与模块数）。量法与判据同源：
   工具面经 `tools/verify_role_specs.py::live_tool_face()`（全仓唯一那一份）；
2. 把这些数在文档里声明的那几处逐条对账（每一条 = 「某份文档某句话里写着这个数」）。
   文档是手写的，所以对账靠一份精简的「声明清单」：只收文档确实写了、且能从代码
   现算的格子；没有登记成声明的数字不在这里猜；
3. 三态：`0` 全部一致 / `1` 有过期（文档写的数与现算不同）/ `2` 没查成（文档缺项、
   代码 import 失败、工具面装配失败）。2 不是一致。

`--json` 的键与 `scripts/check_all.py` 的 `check_doc_numbers` 对得上：
`state` / `counts` / `items` / `unmeasured` / `facts`。`items` 每条：
`key` / `doc` / `label` / `doc_value` / `now_value` / `status`（`ok` / `stale` / `missing`）。

`--selftest` 用一棵最小假树验三态（一致 / 过期 / 文档缺项），不读真文档。

用法（在 `agentflow/` 下）：
    python -B scripts/check_doc_numbers.py                 # 人读表；0/1/2
    python -B scripts/check_doc_numbers.py --json          # 机器可读
    python -B scripts/check_doc_numbers.py --selftest      # 三态自检
    python -B scripts/check_doc_numbers.py --root <根>
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: PROMPT_VERSION 出现在这些文档里（每份都取其中最大的 `pNNN` 作"当前版本"）。
_VERSION_DOCS = (
    "docs/SYSTEM-INTRO.md",
    "docs/LATEST-DESIGN-2026-12.md",
    "docs/ROLE-SPECS.md",
    "docs/PROMPT-HISTORY.md",
    "docs/GLOSSARY.md",
    "docs/DEVELOPMENT-SPEC.md",
    "../README.md",
)


def _load_face_module(root: Path):
    """按路径加载 `tools/verify_role_specs.py`（`tools/` 不是包，不能普通 import）。"""
    path = root / "tools" / "verify_role_specs.py"
    spec = importlib.util.spec_from_file_location("_role_specs_face_for_doc_numbers", path)
    assert spec and spec.loader, f"加载不了 {path}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _tool_face(root: Path) -> tuple[dict | None, str]:
    """量两档工具面：Lean 开（129 件 / 18 模块）与 Lean 关（126 件 / 17 模块）。

    唯一量法是 `tools/verify_role_specs.py::live_tool_face()`；这里只在两次调用之间
    临时切 `AGENTFLOW_LEAN_ENABLED`（`leanscope.lean_reading()` 每次现读，不缓存），
    调完还原成进来那一档（R9：进 / 断 / 出）。
    """
    try:
        mod = _load_face_module(root)
    except Exception as exc:  # noqa: BLE001
        return None, f"加载不了 verify_role_specs.py（{type(exc).__name__}: {exc}）"
    before = os.environ.get("AGENTFLOW_LEAN_ENABLED")
    try:
        os.environ["AGENTFLOW_LEAN_ENABLED"] = "0"
        off, why_off = mod.live_tool_face(root=root)
        os.environ["AGENTFLOW_LEAN_ENABLED"] = "1"
        on, why_on = mod.live_tool_face(root=root)
    finally:
        if before is None:
            os.environ.pop("AGENTFLOW_LEAN_ENABLED", None)
        else:
            os.environ["AGENTFLOW_LEAN_ENABLED"] = before
    if off is None:
        return None, why_off
    if on is None:
        return None, why_on
    return {
        "tools_on": int(on["total"]),
        "tools_off": int(off["total"]),
        "modules_on": int(on["modules"]),
        "modules_off": int(off["modules"]),
    }, ""


def _web_routes(root: Path) -> tuple[dict | None, str]:
    """从 `ui/src/main.tsx` 读客户端路由表 `ROUTES` 与顶部导航 `NAV` 的条数。"""
    path = root / "ui" / "src" / "main.tsx"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return None, f"读不到 {path}（{type(exc).__name__}: {exc}）"
    routes = re.search(r"export\s+const\s+ROUTES\s*=\s*\[(.*?)\]\s*as\s+const", text, re.S)
    nav = re.search(r"const\s+NAV\s*:[^=]*=\s*\[(.*?)\n\];", text, re.S)
    if not routes or not nav:
        return None, f"{path} 里读不出 ROUTES / NAV 两张表"
    n_routes = len(re.findall(r'"[^"]*"', routes.group(1)))
    n_nav = len(re.findall(r'path:\s*"', nav.group(1)))
    if not n_routes or not n_nav:
        return None, f"{path} 的 ROUTES / NAV 解析为空（{n_routes}/{n_nav}）"
    return {"client_routes": n_routes, "web_nav": n_nav}, ""


def live_facts(root: Path) -> tuple[dict | None, str]:
    """现算当前关键事实 ⇒ `(facts, "")`；任何一步取不到 ⇒ `(None, 原因)`。"""
    root = Path(root).resolve()
    try:
        sys.path.insert(0, str(root / "src"))
        from agentflow import capabilities as C
        from agentflow import closing
        from agentflow import cli
        from agentflow import agent_prompts as AP
        from agentflow import schema as S
        from agentflow import specs
        from agentflow.webui import routes as WR
    except Exception as exc:  # noqa: BLE001
        return None, f"装配不了 agentflow（{type(exc).__name__}: {exc}）"
    try:
        parser = cli.build_parser()
        sub = parser._subparsers._group_actions[0].choices  # noqa: SLF001 - argparse 现算
        routes = getattr(WR, "ROUTES", ())
        facts = {
            "prompt_version": str(AP.PROMPT_VERSION),
            "roles": len(S.ROLES) + 1,
            "experts": len(S.ROLES),
            "actions_total": sum(len(v) for v in specs.action_table().values()),
            "summonable": sum(len(C.actions_for(r)) for r in C.ALLOWED_EDGES["M"]),
            "edges": sum(len(v) for v in C.ALLOWED_EDGES.values()),
            "tables": len(S.TABLES),
            "closing_cells": len(closing.DEFAULT_CHECKS),
            "cell_states": len(closing.CELL_STATUSES),
            "cli_groups": len(cli.COMMAND_GROUPS),
            "cli_commands": len(sub),
            "api_total": len(routes),
            "api_get": sum(1 for r in routes if str(r[0]).upper() == "GET"),
            "api_post": sum(1 for r in routes if str(r[0]).upper() == "POST"),
        }
    except Exception as exc:  # noqa: BLE001
        return None, f"现算失败（{type(exc).__name__}: {exc}）"
    face, why = _tool_face(root)
    if face is None:
        return None, why
    facts.update(face)
    web, why = _web_routes(root)
    if web is None:
        return None, why
    facts.update(web)
    return facts, ""


def claims() -> list[dict]:
    """声明清单：每条 = 「某份文档里写着这个现算值的那句话」。

    字段：`key`（事实键）/ `label` / `doc`（相对 `root`）/ `pattern`（`{v}` = 该事实的
    现算值，其余 `{name}` 取 `facts[name]`；正则量词写成 `{{…}}`）/ `generic`（可选：
    同形但捕获任意数字的正则，用来把「文档缺项」与「过期」分开；捕获组里的数 = 文档值）。
    `kind="version"` 的条目取该文档全部 `pNNN` 的最大值作"当前版本"。
    """
    c: list[dict] = []
    for doc in _VERSION_DOCS:
        c.append({"key": "prompt_version", "label": "当前提示词版本", "doc": doc,
                  "kind": "version", "generic": r"p(\d{3})"})

    def add(key: str, label: str, doc: str, pattern: str,
            generic: str | None = None) -> None:
        c.append({"key": key, "label": label, "doc": doc, "pattern": pattern,
                  "generic": generic})

    # --- 动作：总数 68 / M 可召唤 57
    add("actions_total", "动作总数", "docs/SYSTEM-INTRO.md", r"{v}\s*个动作",
        r"(\d+)\s*个动作")
    add("actions_total", "动作总数", "docs/ROLE-SPECS.md", r"总和\s*{v}", r"总和\s*(\d+)")
    add("actions_total", "动作总数", "docs/DEVELOPMENT-SPEC.md",
        r"动作总数[^\n]{{0,8}}?{v}", r"动作总数[^\n]{{0,8}}?(\d+)")
    add("actions_total", "动作总数", "docs/DESIGN-BASELINE.md",
        r"动作总数\s*{v}", r"动作总数\s*(\d+)")
    add("actions_total", "动作总数", "../README.md", r"{v}\s+actions",
        r"(\d+)\s+actions")
    add("summonable", "M 可召唤动作数", "docs/SYSTEM-INTRO.md", r"直接派出\s*{v}\s*个",
        r"直接派出\s*(\d+)\s*个")
    add("summonable", "M 可召唤动作数", "docs/ROLE-SPECS.md", r"之和为\s*{v}", r"之和为\s*(\d+)")
    add("summonable", "M 可召唤动作数", "docs/DEVELOPMENT-SPEC.md",
        r"可召唤动作数[^\n]{{0,8}}?{v}", r"可召唤动作数[^\n]{{0,8}}?(\d+)")
    add("summonable", "M 可召唤动作数", "docs/DESIGN-BASELINE.md",
        r"可直接派出的动作\s*{v}", r"可直接派出的动作\s*(\d+)")
    add("summonable", "M 可召唤动作数", "docs/ROLE-GUIDE.md",
        r"{v}\s*个可召唤动作", r"(\d+)\s*个可召唤动作")
    add("summonable", "M 可召唤动作数", "../README.md",
        r"{v}[^\n]{{0,30}}?summonable", r"(\d+)[^\n]{{0,30}}?summonable")

    # --- 角色 11
    add("roles", "角色数", "docs/SYSTEM-INTRO.md", r"{v}\s*个角色", r"(\d+)\s*个角色")
    add("roles", "角色数", "docs/ROLE-SPECS.md", r"十一个角色|{v}\s*个角色", r"(\d+)\s*个角色")
    add("roles", "角色数", "docs/DESIGN-BASELINE.md", r"{v}\s*个角色", r"(\d+)\s*个角色")
    add("roles", "角色数", "../README.md", r"[Ee]leven roles")

    # --- 表 16
    add("tables", "在用表数", "docs/SYSTEM-INTRO.md", r"{v}\s*张在用表", r"(\d+)\s*张在用表")
    add("tables", "在用表数", "docs/DEVELOPMENT-SPEC.md", r"在用\s*{v}\s*张表",
        r"在用\s*(\d+)\s*张表")
    add("tables", "在用表数", "docs/ROLE-SPECS.md", r"全部\s*{v}\s*张在用表",
        r"全部\s*(\d+)\s*张在用表")
    add("tables", "在用表数", "../README.md", r"Sixteen ledger tables|{v}\s+ledger tables")
    add("tables", "在用表数", "docs/INDEX.md", r"{v}\s*张表", r"(\d+)\s*张表")

    # --- 收工门 8 格 / 5 态
    add("closing_cells", "收工门格数", "docs/SYSTEM-INTRO.md", r"{v}\s*格收工门",
        r"(\d+)\s*格收工门")
    add("closing_cells", "收工门格数", "docs/DESIGN-BASELINE.md", r"收工门是\s*{v}\s*格",
        r"收工门是\s*(\d+)\s*格")
    add("closing_cells", "收工门格数", "docs/ROLE-SPECS.md", r"八格是|{v}\s*格（")
    add("closing_cells", "收工门格数", "docs/DEVELOPMENT-SPEC.md",
        r"收工门（?八格|{v}\s*格", r"收工门（?(\d+)\s*格")
    add("closing_cells", "收工门格数", "../README.md",
        r"[Ee]ight cells|eight-cell|{v}\s+cells")
    add("cell_states", "收工门格状态数", "docs/SYSTEM-INTRO.md", r"五态|{v}\s*态")
    add("cell_states", "收工门格状态数", "docs/DESIGN-BASELINE.md", r"五态|{v}\s*态")
    add("cell_states", "收工门格状态数", "docs/ROLE-SPECS.md", r"五态之一|{v}\s*态")
    add("cell_states", "收工门格状态数", "../README.md",
        r"[Ff]ive states|five cell states|{v}\s+states")

    # --- CLI：4 组 / 30 子命令
    add("cli_groups", "CLI 组数", "docs/SYSTEM-INTRO.md",
        r"四组[^\n]{{0,8}}{cli_commands}\s*个子命令", r"(\d+)\s*组")
    add("cli_groups", "CLI 组数", "docs/USER-GUIDE-CLI.md", r"四组、三十条")
    add("cli_groups", "CLI 组数", "../README.md", r"four verb groups|{v}\s+verb groups")
    add("cli_commands", "CLI 子命令数", "docs/SYSTEM-INTRO.md",
        r"{v}\s*个子命令", r"(\d+)\s*个子命令")
    add("cli_commands", "CLI 子命令数", "docs/DEVELOPMENT-SPEC.md",
        r"子命令数[^\n]{{0,8}}?{v}", r"子命令数[^\n]{{0,8}}?(\d+)")
    add("cli_commands", "CLI 子命令数", "docs/USER-GUIDE-CLI.md", r"三十条|{v}\s*条")
    add("cli_commands", "CLI 子命令数", "../README.md", r"{v}\s+subcommands",
        r"(\d+)\s+subcommands")

    # --- Web：9 导航页 / 10 客户端路由 / 40 API = 29 GET + 11 POST
    add("web_nav", "导航页数", "docs/SYSTEM-INTRO.md", r"{v}\s*个导航页", r"(\d+)\s*个导航页")
    add("web_nav", "导航页数", "docs/USER-GUIDE-WEB.md",
        r"顶部导航计\s*\**{v}\s*条", r"顶部导航计\s*\**(\d+)\s*条")
    add("web_nav", "导航页数", "../README.md", r"the nine pages|the {v} pages")
    add("client_routes", "客户端路由数", "docs/USER-GUIDE-WEB.md",
        r"客户端共\s*{v}\s*条路由", r"客户端共\s*(\d+)\s*条路由")
    add("client_routes", "客户端路由数", "docs/SYSTEM-INTRO.md",
        r"{web_nav}\s*个导航页\s*\+\s*1\s*条[^\n]{{0,20}}路由")
    add("api_total", "API 路由数", "docs/SYSTEM-INTRO.md",
        r"{v}\s*条\s*API（{api_get}\s*GET\s*/\s*{api_post}\s*POST）")
    add("api_total", "API 路由数", "docs/USER-GUIDE-WEB.md",
        r"{v}\s*条（GET\s*{api_get}\s*/\s*POST\s*{api_post}）")
    add("api_total", "API 路由数", "docs/INDEX.md", r"{v}\s*条\s*API", r"(\d+)\s*条\s*API")

    # --- 工具 129 / 126，模块 18 / 17
    add("tools_on", "工具数（Lean 开）", "docs/SYSTEM-INTRO.md",
        r"开时工具\s*{v}\s*件，关时\s*{tools_off}\s*件")
    add("tools_on", "工具数（Lean 开）", "docs/ROLE-SPECS.md",
        r"Lean 关\s*{tools_off}\s*件，Lean 开\s*{v}\s*件")
    add("tools_on", "工具数（Lean 开）", "docs/DEVELOPMENT-SPEC.md",
        r"Lean 开\s*{v}\s*件[^\n]{{0,20}}Lean 关\s*{tools_off}\s*件")
    add("tools_on", "工具数（Lean 开）", "docs/DESIGN-BASELINE.md",
        r"Lean 开\s*{v}\s*件\s*/\s*Lean 关\s*{tools_off}\s*件")
    add("tools_on", "工具数（Lean 开）", "docs/USER-GUIDE-CLI.md",
        r"关\s*{tools_off}\s*件、开\s*{v}\s*件")
    add("tools_on", "工具数（Lean 开）", "../README.md",
        r"\*\*{v}\s*/\s*{tools_off}\s+tool items\*\*")
    add("tools_off", "工具数（Lean 关）", "docs/SYSTEM-INTRO.md",
        r"开时工具\s*{tools_on}\s*件，关时\s*{v}\s*件")
    add("tools_off", "工具数（Lean 关）", "docs/ROLE-SPECS.md",
        r"Lean 关\s*{v}\s*件，Lean 开\s*{tools_on}\s*件")
    add("tools_off", "工具数（Lean 关）", "docs/DEVELOPMENT-SPEC.md",
        r"Lean 开\s*{tools_on}\s*件[^\n]{{0,20}}Lean 关\s*{v}\s*件")
    add("tools_off", "工具数（Lean 关）", "docs/DESIGN-BASELINE.md",
        r"Lean 开\s*{tools_on}\s*件\s*/\s*Lean 关\s*{v}\s*件")
    add("tools_off", "工具数（Lean 关）", "docs/USER-GUIDE-CLI.md",
        r"关\s*{v}\s*件、开\s*{tools_on}\s*件")
    add("tools_off", "工具数（Lean 关）", "../README.md",
        r"\*\*{tools_on}\s*/\s*{v}\s+tool items\*\*")
    add("modules_on", "工具模块数（Lean 开）", "docs/DEVELOPMENT-SPEC.md",
        r"Lean 开\s*{tools_on}\s*件\s*/\s*{v}\s*个模块")
    add("modules_on", "工具模块数（Lean 开）", "docs/DESIGN-BASELINE.md",
        r"{tools_on}\s*件\s*/\s*Lean 关\s*{tools_off}\s*件（{v}\s*/\s*{modules_off}\s*个模块")
    add("modules_on", "工具模块数（Lean 开）", "../README.md",
        r"{tools_on};\s*{v}\s+modules")
    add("modules_off", "工具模块数（Lean 关）", "docs/DEVELOPMENT-SPEC.md",
        r"Lean 关\s*{tools_off}\s*件\s*/\s*{v}\s*个模块")
    add("modules_off", "工具模块数（Lean 关）", "docs/DESIGN-BASELINE.md",
        r"（{modules_on}\s*/\s*{v}\s*个模块")
    add("modules_off", "工具模块数（Lean 关）", "../README.md",
        r"{tools_off};\s*{v}\s+modules")

    # --- 召唤边 32
    add("edges", "召唤边数", "docs/ROLE-SPECS.md", r"共\s*{v}\s*条", r"共\s*(\d+)\s*条")
    return c


def evaluate_claim(claim: dict, texts: dict[str, str], facts: dict) -> dict:
    """对一条声明落地：返回 item（`status` ∈ ok / stale / missing）。"""
    doc = claim["doc"]
    text = texts.get(doc, "")
    live = facts[claim["key"]]
    item = {"key": claim["key"], "doc": doc, "label": claim["label"],
            "doc_value": None, "now_value": live, "status": "missing"}
    if not text:
        item["note"] = "文档不在盘上或为空"
        return item
    if claim.get("kind") == "version":
        vals = [int(x) for x in re.findall(claim["generic"], text)]
        if not vals:
            return item
        got = f"p{max(vals):03d}"
        item["doc_value"] = got
        item["status"] = "ok" if got == live else "stale"
        return item
    pattern = claim["pattern"].format(v=live, **facts)
    if re.search(pattern, text):
        item["doc_value"] = live
        item["status"] = "ok"
        return item
    generic = claim.get("generic")
    if generic:
        found = re.search(generic.format(v=live, **facts), text)
        if found:
            item["doc_value"] = int(found.group(1))
            item["status"] = "stale"
            return item
    return item


def evaluate(claims_list: list[dict], texts: dict[str, str], facts: dict) -> dict:
    """对全部声明落地 ⇒ `{"state", "counts", "items", "unmeasured"}`。"""
    items = [evaluate_claim(one, texts, facts) for one in claims_list]
    counts = {"total": len(items), "ok": 0, "stale": 0, "missing": 0}
    unmeasured: dict[str, str] = {}
    for item in items:
        counts[item["status"]] += 1
        if item["status"] == "missing":
            unmeasured[f"{item['key']}@{item['doc']}"] = item.get("note") or "文档里读不到这一格"
    if counts["missing"] or counts["total"] == 0:
        state = "unknown"
    elif counts["stale"]:
        state = "stale"
    else:
        state = "ok"
    return {"state": state, "counts": counts, "items": items, "unmeasured": unmeasured}


def run(root: Path) -> dict:
    """对一棵真树跑一遍 ⇒ 完整 payload。"""
    root = Path(root).resolve()
    facts, why = live_facts(root)
    if facts is None:
        return {"root": str(root), "state": "unknown", "reason": why,
                "counts": {"total": 0, "ok": 0, "stale": 0, "missing": 0},
                "items": [], "unmeasured": {"facts": why}, "facts": {}}
    texts: dict[str, str] = {}
    for claim in claims():
        doc = claim["doc"]
        if doc not in texts:
            path = (root / doc).resolve() if doc.startswith("..") else root / doc
            try:
                texts[doc] = path.read_text(encoding="utf-8")
            except OSError:
                texts[doc] = ""
    payload = evaluate(claims(), texts, facts)
    payload["root"] = str(root)
    payload["facts"] = facts
    return payload


# ---------------------------------------------------------------- selftest


def _selftest() -> int:
    """三态自检：一致 / 过期 / 文档缺项。返回 0 全符合，1 有不符合，2 造不出树。"""
    try:
        facts = {"x": 7}
        one = {"key": "x", "label": "样例数", "doc": "doc.md",
               "pattern": r"共\s*{v}\s*件", "generic": r"共\s*(\d+)\s*件"}
        cases = [
            ("一致", "这里写着共 7 件。", "ok"),
            ("过期", "这里写着共 6 件。", "stale"),
            ("文档缺项", "这里一个数都没有。", "missing"),
        ]
        good = 0
        for name, text, want in cases:
            got = evaluate([one], {"doc.md": text}, facts)
            status = got["items"][0]["status"]
            mark = "ok" if status == want else "FAIL"
            if status == want:
                good += 1
            print(f"[{mark}] {name}: 期望 {want}，实得 {status}")
        print(f"{good}/{len(cases)} 条符合期望")
        return 0 if good == len(cases) else 1
    except Exception as exc:  # noqa: BLE001 - 自检造不出来 = 没查成
        print(f"没查成：{type(exc).__name__}: {exc}")
        return 2


def _print_table(payload: dict) -> None:
    print("项目 | 文档值 | 现算值 | 判定")
    print("-" * 64)
    for item in payload["items"]:
        doc_value = "-" if item["doc_value"] is None else item["doc_value"]
        now = item["now_value"]
        name = f"{item['doc']} {item['label']}"
        print(f"{name} | {doc_value} | {now} | {item['status']}")
    counts = payload["counts"]
    print(f"\n计数：共 {counts['total']} 项 · 一致 {counts['ok']} · 过期 {counts['stale']} · "
          f"文档缺项 {counts['missing']}")
    state = payload["state"]
    if state == "ok":
        print("结论：全一致（0）")
    elif state == "stale":
        print("结论：有过期数字（1）—— 逐条见上")
    else:
        print("结论：没查成（2）—— 有项读不到/没量到，2 不是“一致”")
        for key, why in (payload.get("unmeasured") or {}).items():
            print(f"  - {key}: {why}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="check_doc_numbers.py",
        description="手写文档里的当前事实 vs 代码现算（只读，三态 0/1/2）。")
    parser.add_argument("--root", default=str(ROOT), help="产品根（含 docs/ 与 src/）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--selftest", action="store_true", help="三态自检（不读真文档）")
    ns = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    if ns.selftest:
        return _selftest()
    payload = run(Path(ns.root))
    if ns.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_table(payload)
    return {"ok": 0, "stale": 1, "unknown": 2}[payload["state"]]


if __name__ == "__main__":
    # 判据以 UTF-8 读取子进程输出；在 Windows 控制台/重定向下也固定成 UTF-8（不靠调用方先设 PYTHONIOENCODING）。
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    raise SystemExit(main())
