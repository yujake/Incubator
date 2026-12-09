#!/usr/bin/env python
"""B-2 收口报告器：把 `merged.json` 渲染成「失败清单 + 逐条归因占位」，并给出与单跑 `F_all` 对拍的接口。

为什么「退出码判据」放在这里、而不是放在 `b2.ps1` 里：

`b2.ps1` 只负责起进程 / 取指纹 / 传参。三态（0/1/2）的判据要能被人逐条读、也能被
`--dry-run-check` 在几毫秒内自测；把它写成 Python 的纯函数（`decide()`）比写在 PowerShell 的
一串 `if` 里更容易复算。`b2.ps1` 只读本脚本写出的 `verdict.json` 的 `exit` 字段 —— 拿不到
`verdict.json` 时它退出 2（没查成 ≠ 通过）。

判据（逐条，顺序即优先级；2 压 1 压 0）：

    2 = 结论无效 / 没查成
        · `pre.json` / `post.json` 缺任何一份（没钉指纹）；
        · `pre` 与 `post` 的三项（HEAD、`git status --porcelain -uall` 的 sha256、
          `git diff` 的 sha256）有任何一项不等 ⇒ 树在动，结论无效；
        · 分片器/计划这几份输入的 sha256 在跑中变了（同样是「树在动」，只是动的是输入）；
        · `merged.consistency.ok == false`（junit 观测条数 != 计划条数，或有分片没跑成）；
        · `observed_tests != expected_tests`（并集不等于计划）；
        · `expected_tests != 13111` 这条基线（`--expected-tests` 可覆盖）——收集口径漂了，
          这时「13111」这个数字不再成立，读数不能贴这个标签；
        · 任一分片 `status != "ran"` 或 `rc not in (0,1)`（超时 / 起不来 / 收集崩）。
    1 = 这一趟跑成了，但有红（逐 nodeid 列出）
        · `failed_nodeids` 非空（junit 的 failure/error + 日志里 junit 没有的 FAILED/ERROR 行）；
        · `totals.errors > 0`（收集期错误即便没进失败集合也算红）。
    0 = 全绿。

    等价性（`F_all` vs `F_shard`）不在这三档里：它是另一根轴 —— 0/1 回答「这一趟跑成没有」，
    等价性回答「分片并跑的失败集合是否等于单跑」。默认只报告不改变退出码（205 那一趟可能跑在
    另一棵树上）；给 `--fail-on-divergence` 时，分叉升格为 2。

用法：

    # ① 只渲染（b2.ps1 内部就是这么调的）
    python -B scripts/b2/report.py --merged runs/<id>/merged.json --pre pre.json --post post.json \
        --plan shards.json --run-dir runs/<id> --out runs/<id>/report.md --verdict-json verdict.json

    # ② 与 205 的单跑 F_all 对拍（三种形态都认，目录也认）
    python -B scripts/b2/report.py --merged runs/<id>/merged.json --f-all <205 的产物> \
        --fail-on-divergence --out runs/<id>/report.md

`--f-all` 认这几种形态：
    * 一个 pytest 日志（有 `FAILED <nodeid>` / `ERROR <nodeid>` 行）；
    * 一个 junitxml（用 `--plan` 的文件清单把 `classname` 对回 nodeid，口径同 `scripts/b2/shardlib.py`）；
    * 一个 JSON：`["nodeid", ...]` / `{"failed_nodeids": [...]}` / `{"failures": [...]}`；
    * 一个目录：依次找 `merged.json` → `*.xml` → `*.log`（205 那种跑法的产物目录直接丢进来）。

对拍前先查一件事：如果 205 那趟的日志是用 PowerShell 的 `>` 重定向落的，非 ASCII 的 nodeid
可能已经在落盘时被替换成 U+FFFD。本树实测：`temp/shards/collect_raw.txt` 里有 2 条 nodeid 的中文
后缀（`成立` / `现场`）被吞成 6 个替换符，而 `temp/b2/collect-b2.txt`（原始字节抓取）里是 0 个。
本脚本读日志先按 UTF-8 解码，能救回还没被写过的那份；若盘上已经是 U+FFFD，分叉会表现为
「只在单跑里红 / 只在分片里红」各来一条同文件不同后缀的 nodeid —— 先怀疑编码，再怀疑等价性。

退出码：0 = 报告渲染成功（失败/分叉结论都在这份报告里，不在退出码里）；
        2 = 没查成（输入缺 / 读不动 / 计划里没有对应的 N）。

本脚本只读输入、只写 `--out` / `--verdict-json` / `--attribution-json` 三个文件；
不删除、不移动任何东西。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

#: 与任务书钉死的基线：13111 条 nodeid（collect-only 在 agentflow/ 下、addopts 已排 network+browser）。
BASELINE_TESTS_DEFAULT = 13111
#: 指纹三元组（缺一项都算「没钉指纹」）。
TRIO = ("head", "status_sha256", "diff_sha256")
#: 归因占位：故意用一眼能看出「没填」的形态，且结论记 `unknown`（不是 pass）。
TODO = "TODO(attrib)"
UNKNOWN = "unknown"

_LOG_FAIL_RE = re.compile(r"^(FAILED|ERROR) (.+)$")
_SUMMARY_RE = re.compile(r"\bin \d+(?:\.\d+)?s\b")


# --------------------------------------------------------------------------------------
# 小工具
# --------------------------------------------------------------------------------------
def read_json(path: Path) -> dict | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_text(path: Path) -> str:
    raw = Path(path).read_bytes()
    for enc in ("utf-8", "gbk", "utf-16"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_shardlib(shards_dir: Path):
    """优先用 `scripts/b2/shardlib.py` —— 与合并脚本同一口径，避免两套 nodeid 重建法。

    找不到就回退到本文件里的极小实现（只在 `--f-all` 读 junitxml 时用到）。
    """
    import importlib.util

    path = Path(shards_dir) / "shardlib.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("b2_shardlib", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception:  # noqa: BLE001 —— 读不动就当没有（调用方会记 unknown）
        return None
    return module


def _fallback_junit_failures(xml_path: Path, plan_files: list[str]) -> set[str]:
    """`shardlib.parse_junit` 的最小同口径回退：classname 点分名 → 最长已知文件前缀。"""
    import xml.etree.ElementTree as ET

    dotted = {}
    for rel in plan_files:
        key = rel[:-3].replace("/", ".") if rel.endswith(".py") else rel.replace("/", ".")
        dotted[key] = rel

    def nodeid(classname: str, name: str) -> str:
        if not classname:
            return dotted.get(name, name)
        best = ""
        for prefix in dotted:
            if classname == prefix or classname.startswith(prefix + "."):
                if len(prefix) > len(best):
                    best = prefix
        if not best:
            return f"{classname}::{name}"
        rel = dotted[best]
        rest = classname[len(best):].lstrip(".")
        if rest:
            return f"{rel}::{rest.replace('.', '::')}::{name}"
        return f"{rel}::{name}"

    out: set[str] = set()
    root = ET.parse(xml_path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    for suite in suites:
        for case in suite.iter("testcase"):
            if case.find("failure") is None and case.find("error") is None:
                continue
            out.add(nodeid(case.get("classname") or "", case.get("name") or ""))
    return out


# --------------------------------------------------------------------------------------
# F_all：单跑的失败集合（与 205 对拍的入口）
# --------------------------------------------------------------------------------------
def _nodeids_from_json(doc) -> set[str]:
    if isinstance(doc, list):
        items = doc
    elif isinstance(doc, dict):
        items = doc.get("failed_nodeids") or doc.get("failures") or doc.get("nodeids") or []
    else:
        raise ValueError("JSON 形态不认识（既不是 list 也不是 dict）")
    out: set[str] = set()
    for entry in items:
        if isinstance(entry, str):
            out.add(entry)
        elif isinstance(entry, dict):
            for key in ("nodeid", "id", "name"):
                if isinstance(entry.get(key), str):
                    out.add(entry[key])
                    break
    return out


def _nodeids_from_log(text: str, shardlib) -> set[str]:
    if shardlib is not None:
        return {e["nodeid"] for e in shardlib.parse_log_failures(text)}
    out: set[str] = set()
    for line in text.splitlines():
        m = _LOG_FAIL_RE.match(line)
        if m:
            out.add(m.group(2).split(" - ", 1)[0].strip())
    return out


def load_f_all(path: Path, shards_dir: Path, plan_files: list[str]) -> tuple[set[str], str]:
    """返回 (失败 nodeid 集, 人读的来源说明)。读不动 ⇒ 抛 ValueError（调用方记 unknown）。"""
    path = Path(path)
    if path.is_dir():
        for name in ("merged.json",):
            candidate = path / name
            if candidate.is_file():
                doc = read_json(candidate)
                if doc is None:
                    raise ValueError(f"{candidate} 不是合法 JSON")
                return _nodeids_from_json(doc), f"目录 {path} → {name}"
        xmls = sorted(path.glob("*.xml"))
        if xmls:
            shardlib = load_shardlib(shards_dir)
            found: set[str] = set()
            for xml in xmls:
                found |= (
                    {f["nodeid"] for f in shardlib.parse_junit(xml, plan_files)["failures"]}
                    if shardlib is not None
                    else _fallback_junit_failures(xml, plan_files)
                )
            return found, f"目录 {path} → {len(xmls)} 份 junitxml"
        logs = sorted(path.glob("*.log"))
        if logs:
            shardlib = load_shardlib(shards_dir)
            found = set()
            for log in logs:
                found |= _nodeids_from_log(read_text(log), shardlib)
            return found, f"目录 {path} → {len(logs)} 份日志"
        raise ValueError(f"目录 {path} 里没有 merged.json / *.xml / *.log")

    if not path.is_file():
        raise ValueError(f"不存在：{path}")
    suffix = path.suffix.lower()
    head = read_text(path)[:4096]
    if suffix == ".json":
        doc = read_json(path)
        if doc is None:
            raise ValueError(f"{path} 不是合法 JSON")
        return _nodeids_from_json(doc), f"JSON {path}"
    if suffix == ".xml" or head.lstrip().startswith("<?xml"):
        shardlib = load_shardlib(shards_dir)
        found = (
            {f["nodeid"] for f in shardlib.parse_junit(path, plan_files)["failures"]}
            if shardlib is not None
            else _fallback_junit_failures(path, plan_files)
        )
        return found, f"junitxml {path}"
    shardlib = load_shardlib(shards_dir)
    return _nodeids_from_log(read_text(path), shardlib), f"pytest 日志 {path}"


# --------------------------------------------------------------------------------------
# 判据（纯函数；`--dry-run-check` 直接测它）
# --------------------------------------------------------------------------------------
def trio_diff(pre: dict | None, post: dict | None) -> list[str]:
    if not pre or not post:
        return []
    return [key for key in TRIO if pre.get(key) != post.get(key)]


def tree_state(pre: dict | None, post: dict | None, post2: dict | None) -> dict:
    """树是否在动。缺指纹 ⇒ `stable=None`（unknown，不是「稳定」）。

    阈值（刻意分硬软两档）：

    * 硬：`pre` 与 `post` 的三项（HEAD / status / diff）逐字节相等，且 `inputs`（上游四件 +
      本目录计划与跑器）的 sha256 不变 —— 这是「这一趟的窗口里树没动」。
    * 软：`pre_collect` 与 `pre` 的差（收集那 20 来秒里别的路在写 `src/` 或 `docs/`）。
      这一档不判无效：4 路在飞时几乎必然发生，而它对本趟的实质风险是「计划是按收集那一刻
      生成的」，那已经被 `observed_tests == expected_tests` 这条断言拦住了（若收集窗口里
      tests/ 长出了新用例，观测条数就会超出计划 ⇒ 退出码 2）。所以这里只披露，不阻断。
    """
    if not pre or not post:
        return {
            "stable": None,
            "diffs": [],
            "inputs_stable": None,
            "prep_moved": None,
            "still_moving": None,
            "reason": "缺少 pre.json 或 post.json —— 没钉指纹，读数不能当结论",
        }
    diffs = trio_diff(pre, post)
    inputs_stable = pre.get("inputs") == post.get("inputs")
    prep_moved = pre.get("collect_moved_tree")
    still_moving = None
    if post2:
        still_moving = bool(trio_diff(post, post2))
    reason = ""
    if diffs:
        reason = "指纹三项不等：" + "、".join(diffs)
    elif not inputs_stable:
        reason = "分片器/计划的 sha256 在跑中变了（输入在动）"
    return {
        "stable": (not diffs) and bool(inputs_stable),
        "diffs": diffs,
        "inputs_stable": inputs_stable,
        "prep_moved": bool(prep_moved) if prep_moved is not None else None,
        "still_moving": still_moving,
        "reason": reason,
        "pre": {k: pre.get(k) for k in TRIO},
        "post": {k: post.get(k) for k in TRIO},
    }


def status_delta(pre_status: Path, post_status: Path) -> dict:
    """从两份原始 `git status --porcelain -uall` 里点名「谁在动」：新增行 / 消失行。"""
    if not pre_status.is_file() or not post_status.is_file():
        return {"available": False, "added": [], "removed": []}
    before = set(read_text(pre_status).splitlines())
    after = set(read_text(post_status).splitlines())
    return {
        "available": True,
        "added": sorted(after - before),
        "removed": sorted(before - after),
    }


def decide(
    merged: dict | None,
    pre: dict | None,
    post: dict | None,
    post2: dict | None,
    baseline_tests: int,
    merge_rc: int | None,
    f_all: dict | None,
    fail_on_divergence: bool,
) -> dict:
    """三态判据。返回 {"exit":0|1|2, "blockers":[...], "fails":[...], ...}。"""
    blockers: list[str] = []
    fails: list[str] = []

    if merged is None:
        return {
            "exit": 2,
            "blockers": ["merged.json 读不到 —— 没查成"],
            "fails": [],
            "tree": tree_state(pre, post, post2),
            "equivalence": None,
        }

    tree = tree_state(pre, post, post2)
    if tree["stable"] is None:
        blockers.append(tree["reason"])
    elif tree["stable"] is False:
        blockers.append("树在动，结论无效：" + (tree["reason"] or "指纹不等"))
    # 注意：post2（跑后 +N 秒）与 post 不等 不是阻断项 —— 那是「本趟跑完之后别的路才开始动」，
    # 本趟的读数仍然有效。它只作为「结论迟早会过期」的提示出现在 §6。

    consistency = merged.get("consistency") or {}
    expected = consistency.get("expected_tests")
    observed = consistency.get("observed_tests")
    totals = merged.get("totals") or {}
    failures = merged.get("failed_nodeids") or []

    if not consistency.get("ok", False):
        problems = consistency.get("problems") or []
        blockers.append(
            "consistency.ok=false（观测条数 != 计划条数或有分片没跑成）"
            + ("：" + "；".join(problems) if problems else "")
        )
    if observed is not None and expected is not None and observed != expected:
        blockers.append(f"observed_tests({observed}) != expected_tests({expected})")
    if expected is not None and expected != baseline_tests:
        blockers.append(
            f"计划条数 {expected} != 基线 {baseline_tests} —— 收集口径漂了，"
            f"「{baseline_tests} 条」这个标签不成立（若确实换了口径，用 --expected-tests 显式改）"
        )
    if merged.get("unknown"):
        blockers.append("有分片 status != ran（超时/起不来/收集崩）—— unknown 不是 pass")
    for shard in merged.get("shards") or []:
        if shard.get("status") != "ran" or shard.get("rc") not in (0, 1):
            blockers.append(
                f"shard {shard.get('index')}: status={shard.get('status')} rc={shard.get('rc')}"
            )
    if merge_rc not in (None, 0, 1):
        blockers.append(f"merge_shards.py 退出码 {merge_rc}（2 = 有读数对不上）")

    if totals.get("errors"):
        fails.append(f"totals.errors={totals['errors']}（收集期/teardown 错误也算红）")
    if failures:
        fails.append(f"{len(failures)} 条失败 nodeid")

    if blockers:
        exit_code = 2
    elif fails:
        exit_code = 1
    else:
        exit_code = 0

    equivalence = None
    if f_all is not None:
        shard_ids = {f["nodeid"] for f in failures}
        both = sorted(shard_ids & f_all["ids"])
        only_full = sorted(f_all["ids"] - shard_ids)
        only_shard = sorted(shard_ids - f_all["ids"])
        if both or only_full or only_shard:
            verdict = "PASS" if not only_full and not only_shard else "FAIL"
        else:
            verdict = "PASS-EMPTY"
        equivalence = {
            "source": f_all["source"],
            "f_all_count": len(f_all["ids"]),
            "f_shard_count": len(shard_ids),
            "both": both,
            "only_in_full": only_full,
            "only_in_shard": only_shard,
            "verdict": verdict,
            "note": (
                "两边都是空集 —— 只证明「这一趟没有红」，不能证明判据有牙；"
                "判据的牙由 temp/shards/REPORT.md §4.3 的注入负控覆盖"
                if verdict == "PASS-EMPTY"
                else ""
            ),
        }
        if verdict == "FAIL" and fail_on_divergence:
            blockers.append("F_all 与 F_shard 分叉 —— 分片并跑与单跑不等价，结论无效")
            exit_code = 2

    return {
        "exit": exit_code,
        "blockers": blockers,
        "fails": fails,
        "tree": tree,
        "equivalence": equivalence,
        "counts": {
            "observed_tests": observed,
            "expected_tests": expected,
            "baseline_tests": baseline_tests,
            "totals": totals,
        },
    }


# --------------------------------------------------------------------------------------
# 证据：每个失败 nodeid 在分片日志里的行号
# --------------------------------------------------------------------------------------
def log_evidence(run_dir: Path, shard: int, nodeid: str, limit: int = 2) -> list[str]:
    log = Path(run_dir) / f"shard-{shard}.log"
    if not log.is_file():
        return []
    hits: list[str] = []
    try:
        lines = read_text(log).splitlines()
    except OSError:
        return []
    for no, line in enumerate(lines, start=1):
        head = line.strip()
        if not (head.startswith("FAILED ") or head.startswith("ERROR ")):
            continue
        if nodeid not in head:
            continue
        hits.append(f"`{log.name}:L{no}` {head[:180]}")
        # 紧跟其后的那一行通常就是断言原文（pytest 的 short summary 只有一行）；
        # 补一条足够定位，不抄整段 traceback（traceback 在 shard-<i>.log 里，按行号可查）。
        for offset in range(1, limit + 1):
            index = no - 1 + offset
            if index >= len(lines):
                break
            extra = lines[index].strip()
            if extra:
                hits.append(f"　　`{log.name}:L{no + offset}` {extra[:180]}")
                break
    return hits


def shard_row_md(merged: dict) -> list[str]:
    rows = [
        "| 分片 | rc | status | 秒 | 观测/计划 | passed | failed | errors | skipped | 日志 | junitxml |",
        "|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for shard in merged.get("shards") or []:
        j = shard.get("junit_outcomes") or {}
        rows.append(
            "| {i} | {rc} | {status} | {sec} | {obs}/{exp} | {p} | {f} | {e} | {s} | `{log}` | `{xml}` |".format(
                i=shard.get("index"),
                rc=shard.get("rc"),
                status=shard.get("status"),
                sec=shard.get("seconds"),
                obs=shard.get("observed_tests"),
                exp=shard.get("expected_tests"),
                p=j.get("passed", 0),
                f=j.get("failed", 0),
                e=j.get("errors", 0),
                s=j.get("skipped", 0),
                log=shard.get("log"),
                xml=shard.get("junit_xml"),
            )
        )
    return rows


# --------------------------------------------------------------------------------------
# 渲染
# --------------------------------------------------------------------------------------
def render(
    verdict: dict,
    merged: dict,
    pre: dict | None,
    post: dict | None,
    plan: dict | None,
    run_dir: Path,
    b2_dir: Path,
    attribution: dict,
    f_all: dict | None,
    expected_baseline: int,
) -> str:
    out: list[str] = []
    add = out.append
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    head = (pre or {}).get("head") or (post or {}).get("head") or "?"
    plan_doc = (pre or {}).get("plan") or {}
    counts = verdict.get("counts") or {}
    totals = counts.get("totals") or {}
    exit_code = verdict["exit"]

    add("# B-2 全量 pytest（4 路分片）收口报告")
    add("")
    if (pre or {}).get("selftest"):
        add("> ⚠️ **这是 SELFTEST 的报告**：分片清单是上游 `plan-smoke.json` 的样本（几十条），"
            "用来证明流水线通，**不是** 13111 条全量的 B-2 读数。")
        add("")
    add(f"- 生成时间：{now}")
    add(f"- run dir：`{run_dir}`")
    add(f"- HEAD：`{head}`")
    add(f"- 分片计划：sha256 `{merged.get('plan_sha256')}`（来源：{(plan_doc.get('source') or '?')}；"
        f"组：{(plan_doc.get('group') or '?')} / n={plan_doc.get('n') if plan_doc.get('n') is not None else '?'}）")
    add("")

    add("## 0. 一句话结论")
    add("")
    add(f"**退出码 {exit_code}** —— {_verdict_line(exit_code)}")
    add("")
    if exit_code == 2:
        add("阻断项（这一趟的读数不能当结论）：")
        add("")
        for item in verdict.get("blockers") or []:
            add(f"- {item}")
        add("")
    if verdict.get("fails"):
        add("这一趟跑成了，但有红：")
        add("")
        for item in verdict["fails"]:
            add(f"- {item}")
        add("")

    add("## 1. 计数")
    add("")
    add("| 项 | 读数 |")
    add("|---|---:|")
    add(f"| observed_tests | {counts.get('observed_tests')} |")
    add(f"| expected_tests（计划） | {counts.get('expected_tests')} |")
    add(f"| 基线（任务书） | {counts.get('baseline_tests')} |")
    for key in ("tests", "passed", "failed", "errors", "skipped"):
        add(f"| totals.{key} | {totals.get(key)} |")
    add(f"| 失败 nodeid 数 | {len(merged.get('failed_nodeids') or [])} |")
    add("")

    add("## 2. 逐分片读数")
    add("")
    out.extend(shard_row_md(merged))
    add("")

    add("## 3. 失败清单（逐 nodeid + 日志证据）")
    add("")
    failures = merged.get("failed_nodeids") or []
    if not failures:
        add("（空集）")
        add("")
    else:
        add("| # | shard | kind | source | nodeid |")
        add("|---:|---:|---|---|---|")
        for idx, item in enumerate(failures, start=1):
            add(
                f"| F{idx} | {item.get('shard')} | {item.get('kind')} | {item.get('source')} "
                f"| `{item.get('nodeid')}` |"
            )
        add("")

    add("## 4. 逐条归因占位")
    add("")
    add(f"每条下面四格默认是 `{TODO}` / `{UNKNOWN}`。**填之前不得把 `{UNKNOWN}` 改成 pass。**")
    add("")
    if not failures:
        add("（没有失败，无归因条目）")
        add("")
    for idx, item in enumerate(failures, start=1):
        entry = _attrib_entry(attribution, item["nodeid"])
        add(f"### F{idx} `{item.get('nodeid')}`")
        add("")
        add(f"- shard：{item.get('shard')} · kind：{item.get('kind')} · source：{item.get('source')}")
        message = (item.get("message") or "").strip().replace("\n", " ")
        add(f"- pytest message：{message[:400] if message else '（空）'}")
        evidence = log_evidence(run_dir, int(item.get("shard", 0)), item["nodeid"])
        if evidence:
            add("- 日志证据：")
            for line in evidence:
                add(f"  - {line}")
        else:
            add("- 日志证据：（该分片日志里没有对得上的 FAILED/ERROR 行 —— 需人工看 `merged.json` 的 source=junit 那一条）")
        add(f"- 根因（root_cause）：{entry.get('root_cause')}")
        add(f"- 归属路（owner_lane）：{entry.get('owner_lane')}")
        add(f"- 判据指针（evidence）：{entry.get('evidence')}")
        add(f"- 结论（verdict）：{entry.get('verdict')}")
        add("")

    add("## 5. 与单跑 `F_all` 对拍")
    add("")
    if f_all is None:
        add("**未对拍（unknown，不是通过）。** 没给 `--f-all`。")
        add("")
        add("对拍命令（205 那一趟的产物是哪种形态就传哪种；目录也行）：")
        add("")
        add("```powershell")
        add(f"python -B scripts/b2/report.py --merged {run_dir / 'merged.json'} `")
        add("    --plan temp/b2/shards.json --f-all <205 的单跑产物> --fail-on-divergence")
        add("```")
        add("")
        add("这里只做「集合相等」：`only_in_full` 与 `only_in_shard` 都为空 ⇒ PASS；任一非空 ⇒ FAIL 并逐条点名。")
        add("")
    else:
        eq = verdict.get("equivalence") or {}
        add(f"- 来源：{eq.get('source')}")
        add(f"- F_all={eq.get('f_all_count')} 条，F_shard={eq.get('f_shard_count')} 条，交集 {len(eq.get('both') or [])} 条")
        add(f"- 判据：**{eq.get('verdict')}**" + (f"（{eq['note']}）" if eq.get("note") else ""))
        add("")
        if eq.get("only_in_full"):
            add("只在单跑里红（分片漏了）：")
            add("")
            for nodeid in eq["only_in_full"]:
                add(f"- `{nodeid}`")
            add("")
        if eq.get("only_in_shard"):
            add("只在分片里红（单跑没红）：")
            add("")
            for nodeid in eq["only_in_shard"]:
                add(f"- `{nodeid}`")
            add("")
        add("两边都红（逐 nodeid 相同）：")
        add("")
        for nodeid in eq.get("both") or []:
            add(f"- `{nodeid}`")
        if not eq.get("both"):
            add("（空集）")
        add("")

    add("## 6. 工作树指纹（「树在动」的判据）")
    add("")
    tree = verdict.get("tree") or {}
    if tree.get("stable") is None:
        add(f"**没钉成指纹**：{tree.get('reason')}")
    elif tree.get("stable"):
        add("跑前 == 跑后（三项全等）⇒ 树没动，读数可以当结论。")
    else:
        add(f"**树在动，结论无效**：{tree.get('reason')}")
    add("")
    add("| 项 | 跑前（pre） | 跑后（post） | 相等 |")
    add("|---|---|---|---|")
    pre_trio = tree.get("pre") or {}
    post_trio = tree.get("post") or {}
    for key in TRIO:
        a, b = pre_trio.get(key), post_trio.get(key)
        add(f"| {key} | `{_short(a)}` | `{_short(b)}` | {'✅' if a == b else '❌'} |")
    add("")
    if tree.get("prep_moved"):
        add("- 披露：收集那 20 来秒里树动过（`pre_collect != pre`）。计划是按收集那一刻生成的；"
            "若收集窗口里有测试文件长出新用例，观测条数会超出计划，早已被 `consistency` 拦成 2。")
    if tree.get("still_moving"):
        add("- post 与 post2 仍不等 ⇒ **本趟跑完之后**别的路还在改树：本趟读数仍有效，但它很快就会过期。")
    delta = status_delta(Path(b2_dir) / "pre-status.txt", Path(b2_dir) / "post-status.txt")
    if delta.get("available") and (delta["added"] or delta["removed"]):
        add("")
        add("`git status` 行的进出（谁在动，逐行）：")
        add("")
        for line in delta["added"]:
            add(f"- 新增 `{line}`")
        for line in delta["removed"]:
            add(f"- 消失 `{line}`")
    add("")

    add("## 7. 复算命令（逐字）")
    add("")
    plan_path = plan_doc.get("path") or str(Path("temp/b2/shards.json"))
    baseline_used = plan_doc.get("baseline") or expected_baseline
    add("```powershell")
    add("cd D:\\Incubator\\agentflow")
    add("# ① 前置 + 指纹 + 分片生成 + 4 路 + 合并 + 收口（一条命令）")
    add("pwsh -File scripts/b2/b2.ps1")
    add("# ② 只演练（前置 + 指纹 + 分片生成 + 命令拼装，不跑全量、不建 run 目录）")
    add("pwsh -File scripts/b2/b2.ps1 -DryRun")
    add("# ③ 只重渲染这份报告（run 目录里自带 pre.json / post.json，自洽）")
    add(f"python -B scripts/b2/report.py --merged {run_dir / 'merged.json'} `")
    add(f"    --pre {run_dir / 'pre.json'} --post {run_dir / 'post.json'} `")
    add(f"    --plan {plan_path} --expected-tests {baseline_used} `")
    add(f"    --run-dir {run_dir} --out {run_dir / 'report.md'}")
    add("```")
    add("")

    add("## 8. 纪律")
    add("")
    add("- 本路只写 `agentflow/temp/b2/`（已确认 `agentflow/temp/` 在 `.gitignore:280`，不进指纹）；")
    add("- 不改产品 / 测试 / 文档，不 commit，不联网；")
    add("- 脚本里**没有任何删除/移动**动作：前置发现别人的 `agentflow/{out,library,work}` 就打印现场并 abort，不清理。")
    add("")
    return "\n".join(out) + "\n"


def _verdict_line(code: int) -> str:
    if code == 0:
        return "全绿（observed == expected == 基线，errors == 0，树没动）。"
    if code == 1:
        return "跑成了但有红 —— 逐 nodeid 见 §3，归因占位见 §4。"
    return "结论无效 / 没查成 —— 阻断项见 §0，**不要把这些红当产品红**。"


def _short(value) -> str:
    if value is None:
        return "—"
    text = str(value)
    return text[:16] + "…" if len(text) > 16 else text


def _attrib_entry(attribution: dict, nodeid: str) -> dict:
    for item in attribution.get("items") or []:
        if item.get("nodeid") == nodeid:
            return {
                "root_cause": item.get("root_cause", TODO),
                "owner_lane": item.get("owner_lane", TODO),
                "evidence": item.get("evidence", TODO),
                "verdict": item.get("verdict", UNKNOWN),
            }
    return {"root_cause": TODO, "owner_lane": TODO, "evidence": TODO, "verdict": UNKNOWN}


def merge_attribution(old: dict | None, failures: list[dict]) -> dict:
    """已有归因条目不覆盖（人填过的不许被脚本冲掉），只补新出现的 nodeid。"""
    items: list[dict] = []
    old_items = (old or {}).get("items") or []
    by_id = {item.get("nodeid"): item for item in old_items if item.get("nodeid")}
    for item in failures:
        nodeid = item.get("nodeid")
        existing = by_id.get(nodeid)
        if existing is not None:
            items.append(existing)
        else:
            items.append(
                {
                    "nodeid": nodeid,
                    "kind": item.get("kind"),
                    "shard": item.get("shard"),
                    "source": item.get("source"),
                    "root_cause": TODO,
                    "owner_lane": TODO,
                    "evidence": TODO,
                    "verdict": UNKNOWN,
                }
            )
    filled = sum(1 for item in items if item.get("verdict") not in (UNKNOWN, None))
    return {
        "schema": 1,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "note": f"{TODO} 是占位；{UNKNOWN} 不是 pass。已填 {filled}/{len(items)}。",
        "items": items,
    }


# --------------------------------------------------------------------------------------
# --dry-run-check：判据的自测（毫秒级，不读盘上的合并结果）
# --------------------------------------------------------------------------------------
def write_lf(path: Path, text: str) -> None:
    """写文件（LF 行尾；父目录不存在就建。只建目录，不删任何东西）。"""
    path = Path(path)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def dry_run_check() -> int:
    base_pre = {"head": "H", "status_sha256": "S", "diff_sha256": "D", "inputs": {"a": "1"},
                "collect_moved_tree": False}
    red_one = [{"nodeid": "tests/x.py::t", "kind": "failed", "shard": 0, "source": "junit",
                "message": "AssertionError: synthetic"}]

    def doc(ok=True, unknown=False, observed=13111, expected=13111, errors=0, failures=(),
            consistency_ok=None):
        if consistency_ok is None:
            consistency_ok = ok
        return {
            "shards": [
                {"index": i, "status": "ran",
                 "rc": 0 if (consistency_ok and not failures and not errors) else 1,
                 "observed_tests": expected, "expected_tests": expected,
                 "junit_outcomes": {"passed": 0, "failed": len(failures),
                                    "errors": errors, "skipped": 0}}
                for i in range(4)
            ],
            "totals": {"tests": observed, "passed": 0, "failed": len(failures), "errors": errors, "skipped": 0},
            "failed_nodeids": list(failures),
            "consistency": {"expected_tests": expected, "observed_tests": observed,
                            "problems": [] if consistency_ok else ["shard 0: junit 观测 1 条 != 计划 2 条"],
                            "ok": consistency_ok},
            "ok": consistency_ok and not failures and not errors,
            "unknown": unknown,
        }

    cases = [
        ("全绿", doc(), base_pre, dict(base_pre), None, 0),
        ("有红", doc(consistency_ok=True, failures=red_one), base_pre, dict(base_pre), None, 1),
        ("条数对不上", doc(ok=False, observed=13110), base_pre, dict(base_pre), None, 2),
        ("树在动", doc(), base_pre, {**base_pre, "diff_sha256": "D2"}, None, 2),
        ("缺 post", doc(), base_pre, None, None, 2),
        ("收集期树动但跑窗口干净", doc(),
         {**base_pre, "collect_moved_tree": True}, dict(base_pre), None, 0),
        ("收集漂移", doc(observed=14000, expected=14000), base_pre, dict(base_pre), None, 2),
        ("有 error", doc(consistency_ok=True, errors=3), base_pre, dict(base_pre), None, 1),
        ("分片超时", {**doc(), "unknown": True, "shards": [
            {"index": 0, "status": "timeout", "rc": -1, "observed_tests": 0, "expected_tests": 13111,
             "junit_outcomes": {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}}]},
         base_pre, dict(base_pre), None, 2),
    ]

    results = []
    bad = 0
    for name, merged, pre, post, f_all, want in cases:
        got = decide(merged, pre, post, None, BASELINE_TESTS_DEFAULT, 0, f_all, False)["exit"]
        ok = got == want
        bad += 0 if ok else 1
        results.append({"case": name, "want": want, "got": got, "ok": ok})

    # 等价性：两边相同 / 分叉 / 两边都空
    red_doc = doc(consistency_ok=True, failures=red_one)
    green_doc = doc()
    eq = []
    for label, merged_doc, ids, want in (
        ("同一条红", red_doc, {"tests/x.py::t"}, "PASS"),
        ("分叉", red_doc, {"tests/y.py::u"}, "FAIL"),
        ("两边都空", green_doc, set(), "PASS-EMPTY"),
    ):
        verdict = decide(merged_doc, base_pre, dict(base_pre), None, BASELINE_TESTS_DEFAULT, 0,
                         {"ids": ids, "source": "synthetic"}, False)
        got = (verdict.get("equivalence") or {}).get("verdict")
        eq.append({"case": label, "want": want, "got": got, "ok": got == want})
        bad += 0 if got == want else 1

    summary = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "criterion": "decide() 的三态映射 + equivalence 的三格（纯函数，不读盘）",
        "cases": results,
        "equivalence_cases": eq,
        "all_ok": bad == 0,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if bad == 0 else 1


# --------------------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent
    agentflow = here.parents[1]

    ap = argparse.ArgumentParser(description="B-2 收口报告器")
    ap.add_argument("--merged", default="")
    ap.add_argument("--pre", default="")
    ap.add_argument("--post", default="")
    ap.add_argument("--post2", default="")
    ap.add_argument("--plan", default=str(agentflow / "temp" / "b2" / "shards.json"))
    ap.add_argument("--shards-dir", default=str(here))
    ap.add_argument("--run-dir", default="")
    ap.add_argument("--b2-dir", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--verdict-json", default="")
    ap.add_argument("--attribution-json", default="")
    ap.add_argument("--f-all", default="")
    ap.add_argument("--fail-on-divergence", action="store_true")
    ap.add_argument("--expected-tests", type=int, default=BASELINE_TESTS_DEFAULT)
    ap.add_argument("--merge-rc", type=int, default=-1)
    ap.add_argument("--dry-run-check", action="store_true")
    args = ap.parse_args(argv)

    if args.dry_run_check:
        return dry_run_check()

    if not args.merged:
        print("--merged 必填（或给 --dry-run-check）", file=sys.stderr)
        return 2
    merged_path = Path(args.merged)
    merged = read_json(merged_path)
    if merged is None:
        print(f"merged.json 读不到：{merged_path}", file=sys.stderr)
        return 2
    run_dir = Path(args.run_dir) if args.run_dir else merged_path.parent
    pre = read_json(Path(args.pre)) if args.pre else None
    post = read_json(Path(args.post)) if args.post else None
    post2 = read_json(Path(args.post2)) if args.post2 else None
    plan = read_json(Path(args.plan)) if args.plan else None
    attribution_old = read_json(Path(args.attribution_json)) if args.attribution_json else None

    f_all = None
    if args.f_all:
        plan_files: list[str] = []
        for group_key in ("primary", "reference"):
            group = (plan or {}).get(group_key) or {}
            if group.get("n") == merged.get("n"):
                for shard in group.get("shards") or []:
                    plan_files.extend(shard.get("files") or [])
                break
        try:
            ids, source = load_f_all(Path(args.f_all), Path(args.shards_dir), plan_files)
            f_all = {"ids": ids, "source": source}
        except ValueError as exc:
            f_all = None
            print(f"[F_all] 读不动：{exc} —— 对拍记 unknown（不是通过）", file=sys.stderr)

    verdict = decide(
        merged, pre, post, post2, args.expected_tests,
        None if args.merge_rc < 0 else args.merge_rc, f_all, args.fail_on_divergence,
    )
    attribution = merge_attribution(attribution_old, merged.get("failed_nodeids") or [])
    b2_dir = (
        Path(args.b2_dir) if args.b2_dir
        else Path(args.pre).parent if args.pre
        else agentflow / "temp" / "b2"
    )
    markdown = render(verdict, merged, pre, post, plan, run_dir, b2_dir, attribution, f_all,
                      args.expected_tests)

    if args.out:
        write_lf(Path(args.out), markdown)
        print(f"report -> {args.out}")
    else:
        print(markdown)

    if args.verdict_json:
        payload = {
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "exit": verdict["exit"],
            "blockers": verdict.get("blockers") or [],
            "fails": verdict.get("fails") or [],
            "counts": verdict.get("counts"),
            "tree": verdict.get("tree"),
            "equivalence": verdict.get("equivalence"),
            "merged": str(merged_path),
            "run_dir": str(run_dir),
            "report": str(args.out or ""),
        }
        write_lf(Path(args.verdict_json), json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        print(f"verdict -> {args.verdict_json}  exit={verdict['exit']}")
    if args.attribution_json:
        write_lf(Path(args.attribution_json), json.dumps(attribution, ensure_ascii=False, indent=2) + "\n")

    print(f"B2_VERDICT exit={verdict['exit']} blockers={len(verdict.get('blockers') or [])} "
          f"fails={len(verdict.get('fails') or [])} "
          f"equivalence={(verdict.get('equivalence') or {}).get('verdict', 'unknown')}")
    for item in verdict.get("blockers") or []:
        print(f"  [blocked] {item}")
    for item in verdict.get("fails") or []:
        print(f"  [red] {item}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
