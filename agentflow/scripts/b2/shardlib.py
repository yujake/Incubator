#!/usr/bin/env python
"""分片跑器的读数层：从 pytest 日志与 junitxml 里读出「跑了多少 / 哪些红」。

为什么两路都读（日志 + junitxml）：

* junitxml 是逐用例的机器读数（`<testcase>` + `<failure>/<error>/<skipped>`），
  nodeid 可以从 `classname` + `name` 精确重建 —— 参数化 id 里带空格也不怕；
* 日志的 `FAILED <nodeid> - ...` / `ERROR <nodeid> - ...` 行是人读的形态，
  也是 pytest 自己的 short summary。两路对不上时，`merged.json` 会两条都留着
  （"以哪一条为准"不该由脚本悄悄决定）。

nodeid 重建的口径：`classname` 是点分的模块路径（`tests.test_x` 或
`tests.test_x.TestClass`），对到已知文件清单里最长的那条前缀；对不上就原样留
`classname::name` 并在 `unmapped` 里点名（不猜）。

本模块只读，不写盘。
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

#: 汇总行里的计数（`3 failed, 5 passed in 10.00s`）。
COUNT_RE = re.compile(
    r"(\d+)\s+(passed|failed|errors?|skipped|xfailed|xpassed|deselected|warnings?)\b"
)
#: 只把「... in 12.34s」这种行当汇总行 —— 防止用例 stdout 里的「5 passed」被当真。
SUMMARY_RE = re.compile(r"\bin \d+(?:\.\d+)?s\b")
#: short test summary info 的失败/错误行。
FAIL_RE = re.compile(r"^(FAILED|ERROR) (.+)$")

#: 计数键归一化（pytest 的 `1 error` 与 `2 errors` 落到同一格）。
_COUNT_KEY = {
    "passed": "passed",
    "failed": "failed",
    "error": "errors",
    "errors": "errors",
    "skipped": "skipped",
    "xfailed": "xfailed",
    "xpassed": "xpassed",
    "deselected": "deselected",
    "warning": "warnings",
    "warnings": "warnings",
}

COUNT_KEYS = ("passed", "failed", "errors", "skipped", "xfailed", "xpassed", "deselected", "warnings")


def read_text(path: Path) -> str:
    """尽力读成文本：pytest 的日志可能是 GBK 也可能是 UTF-8（取决于重定向方式）。"""
    raw = Path(path).read_bytes()
    for enc in ("utf-8", "gbk", "utf-16"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def parse_counts(text: str) -> dict[str, int]:
    """从日志里取最后一条汇总行的计数；一条都没有 ⇒ 全零（不是"通过"）。"""
    summary = ""
    for line in text.splitlines():
        if SUMMARY_RE.search(line) and not line.lstrip().startswith("="):
            summary = line.strip()
    counts = {key: 0 for key in COUNT_KEYS}
    for num, name in COUNT_RE.findall(summary):
        counts[_COUNT_KEY[name]] += int(num)
    return counts


def parse_summary_line(text: str) -> str:
    summary = ""
    for line in text.splitlines():
        if SUMMARY_RE.search(line) and not line.lstrip().startswith("="):
            summary = line.strip()
    return summary


def parse_log_failures(text: str) -> list[dict[str, str]]:
    """`FAILED`/`ERROR` 行 ⇒ [{kind, nodeid, raw}]；nodeid 取到 ` - ` 之前。"""
    out: list[dict[str, str]] = []
    for line in text.splitlines():
        m = FAIL_RE.match(line)
        if not m:
            continue
        kind, rest = m.group(1), m.group(2)
        # 形如 `FAILED tests/x.py::t[a b] - AssertionError: ...`；参数化 id 可能含空格，
        # 因此以 ` - ` 为界更稳（没有它就是整行）。
        nodeid = rest.split(" - ", 1)[0].strip()
        out.append({"kind": "failed" if kind == "FAILED" else "error",
                    "nodeid": nodeid, "raw": line})
    return out


def _dotted(rel: str) -> str:
    """`tests/test_x.py` ⇒ `tests.test_x`（junit 的 classname 前缀口径）。"""
    return rel[:-3].replace("/", ".") if rel.endswith(".py") else rel.replace("/", ".")


def junit_nodeid(classname: str, name: str, dotted: dict[str, str]) -> tuple[str, bool]:
    """从 junit 的 (classname, name) 还原 nodeid；返回 (nodeid, 是否对上已知文件)。

    收集期错误（collection failure）在 junit 里的形态是 `classname=""` +
    `name="temp.shards.broken_collect"`（点分模块名）⇒ 按点分名对回已知文件，
    否则它会与日志里的 `ERROR temp/shards/broken_collect.py` 变成两条不同的 nodeid。
    """
    if not classname:
        if name in dotted:
            return dotted[name], True
        return name, False
    best = ""
    for prefix in dotted:
        if classname == prefix or classname.startswith(prefix + "."):
            if len(prefix) > len(best):
                best = prefix
    if not best:
        return f"{classname}::{name}", False
    rel = dotted[best]
    rest = classname[len(best):].lstrip(".")
    if rest:
        return f"{rel}::{rest.replace('.', '::')}::{name}", True
    return f"{rel}::{name}", True


def parse_junit(xml_path: Path, files: list[str]) -> dict:
    """读一份 junitxml：逐用例成败 + suite 级计数。

    返回 ``{"counts": {...}, "outcomes": {nodeid: outcome},
    "failures": [{nodeid, kind, message}], "unmapped": [...]}``。
    outcome ∈ passed / failed / error / skipped。
    """
    dotted = {_dotted(rel): rel for rel in files}
    result = {
        "counts": {"tests": 0, "failures": 0, "errors": 0, "skipped": 0},
        "outcomes": {},
        "failures": [],
        "unmapped": [],
    }
    path = Path(xml_path)
    if not path.is_file():
        return result
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    for suite in suites:
        for key in result["counts"]:
            result["counts"][key] += int(suite.get(key) or 0)
        for case in suite.iter("testcase"):
            nodeid, mapped = junit_nodeid(case.get("classname") or "", case.get("name") or "", dotted)
            if not mapped:
                result["unmapped"].append(nodeid)
            failure = case.find("failure")
            error = case.find("error")
            skipped = case.find("skipped")
            if error is not None:
                outcome, kind = "error", "error"
            elif failure is not None:
                outcome, kind = "failed", "failed"
            elif skipped is not None:
                outcome, kind = "skipped", "skipped"
            else:
                outcome, kind = "passed", ""
            # 同一 nodeid 只可能在重跑里出现两次；后出现的覆盖前一条（并保留失败记录）。
            result["outcomes"][nodeid] = outcome
            if kind in ("failed", "error"):
                node = error if kind == "error" else failure
                message = (node.get("message") or "")[:500] if node is not None else ""
                result["failures"].append(
                    {"nodeid": nodeid, "kind": kind, "message": message}
                )
    return result


def failure_set(entries: list[dict[str, str]]) -> set[str]:
    return {e["nodeid"] for e in entries}


def counts_from_outcomes(outcomes: dict[str, str]) -> dict[str, int]:
    """junit 逐用例 outcome ⇒ 与日志同名的计数（passed/failed/errors/skipped）。"""
    out = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    for outcome in outcomes.values():
        if outcome == "passed":
            out["passed"] += 1
        elif outcome == "failed":
            out["failed"] += 1
        elif outcome == "error":
            out["errors"] += 1
        else:
            out["skipped"] += 1
    return out


def _selftest() -> int:
    """最小自测：日志的 FAILED 行与 junit 的 nodeid 重建各走一遍。"""
    log = "FAILED tests/test_x.py::t[a b] - AssertionError: boom\n1 failed in 0.1s\n"
    fails = parse_log_failures(log)
    ok_log = len(fails) == 1 and fails[0]["nodeid"] == "tests/test_x.py::t[a b]"
    nodeid, mapped = junit_nodeid("tests.test_x", "t[a b]", {"tests.test_x": "tests/test_x.py"})
    ok_junit = mapped and nodeid == "tests/test_x.py::t[a b]"
    print(f"shardlib selftest: log={'ok' if ok_log else 'bad'} junit={'ok' if ok_junit else 'bad'}")
    return 0 if ok_log and ok_junit else 1


if __name__ == "__main__":
    raise SystemExit(_selftest())
