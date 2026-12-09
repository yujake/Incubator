# -*- coding: utf-8 -*-
"""判据：b2 记的分片组必须就是跑器实际取的那一组（"记的组 != 跑的组"）。

事实现场（2026-12-09 13:04 那一趟，N=8）：
- `pre.json.plan.plan_sha256` = fd710b78…（reference 组，n=6）
- `merged.json.plan_sha256`   = cce40126…（primary 组，n=8）
两边条数都是 15073，所以 observed/expected 完全看不出来。

根因：b2.ps1 按名字选组（`if ($N -eq 4) { 'primary' } else { 'reference' }`），而
run_shards.ps1 / merge_shards.py / report.py 三家都按 n 选 —— 于是"记的"与"跑的"分家。

四条判据：
1. 选组只认 n：同一份清单里 n=8 取 primary、n=6 取 reference；反真空是"按名字选"这条
   旧规则（n=8 会取 reference）在同一份清单上给出另一个 sha —— 夹具能把两条规则分开；
2. 跑器（run_shards.ps1 -DryRun）与记录侧（plan_group.py）在同一份清单上取到同一个 sha；
3. 同一性判据：pre 与 merged 不相等且没有声明 ⇒ 退出码 1（不是"跑成了但有红"）；
   写了 `plan_not_equal_reason` ⇒ 显式声明，退出码 0；缺 sha ⇒ 退出码 2（没查成）；
4. 接线钉子：b2.ps1 不再有按名字选组的 `$planGroupKey`，且真的调用那条规则。
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]          # D:\Incubator
B2_DIR = ROOT / "agentflow" / "scripts" / "b2"               # 跑器是产品面，不再是 temp
PLAN_GROUP = B2_DIR / "plan_group.py"
RUN_SHARDS = B2_DIR / "run_shards.ps1"

#: 子进程按 UTF-8 说/听（b2.ps1 调 Python 时也是这么钉的）。不钉的后果：Windows 管道下
#: 子进程用 locale（GBK）编码，这里的 `encoding="utf-8"` 解码会炸掉 reader 线程，stdout
#: 变成 None —— 判据在"有没有设 PYTHONIOENCODING"两种环境下一绿一红。
_ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}


def _sha(files: list[str]) -> str:
    return hashlib.sha256("\n".join(files).encode("utf-8")).hexdigest()


def _group(n: int) -> dict:
    files = [f"tests/test_fixture_{i:02d}.py" for i in range(n)]
    shards = [{"index": i, "file_count": 1, "test_count": 1, "files": [files[i]]}
              for i in range(n)]
    return {"n": n, "plan_sha256": _sha(files), "shards": shards}


def _plan(tmp_path: pathlib.Path) -> pathlib.Path:
    """一份两组的分片清单（primary=8 / reference=6），形状与 make_shards.py 一致。"""
    doc = {"primary": _group(8), "reference": _group(6)}
    path = tmp_path / "shards.json"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8", newline="\n")
    return path


def _pick(plan: pathlib.Path, n: int) -> dict:
    """调 b2 选组用的那条规则（plan_group.py 的 CLI，与 b2.ps1 同一个入口）。"""
    out = subprocess.run([sys.executable, "-B", str(PLAN_GROUP), "--plan", str(plan), "--n", str(n)],
                         capture_output=True, text=True, encoding="utf-8", timeout=120, env=_ENV)
    return {"rc": out.returncode, "doc": json.loads(out.stdout) if out.stdout.strip() else None,
            "stderr": out.stderr}


def _identity(pre: dict, merged: dict, tmp_path: pathlib.Path, *, n: int = 8,
              plan: pathlib.Path | None = None) -> dict:
    pre_path = tmp_path / "pre.json"
    merged_path = tmp_path / "merged.json"
    pre_path.write_text(json.dumps(pre, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    merged_path.write_text(json.dumps(merged, ensure_ascii=False) + "\n",
                           encoding="utf-8", newline="\n")
    argv = [sys.executable, "-B", str(PLAN_GROUP), "--check-identity",
            "--pre", str(pre_path), "--merged", str(merged_path), "--n", str(n)]
    if plan is not None:
        argv += ["--plan", str(plan)]
    out = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", timeout=120, env=_ENV)
    return {"rc": out.returncode, "doc": json.loads(out.stdout) if out.stdout.strip() else None}


# ---------------------------------------------------------------- ① 按 n 选组


def test_the_group_is_picked_by_n_not_by_name(tmp_path: pathlib.Path) -> None:
    plan = _plan(tmp_path)
    eight = _pick(plan, 8)
    six = _pick(plan, 6)
    assert eight["rc"] == 0, eight
    assert eight["doc"]["group"] == "primary", eight["doc"]
    assert eight["doc"]["n"] == 8, eight["doc"]
    assert six["doc"]["group"] == "reference", six["doc"]
    assert six["doc"]["n"] == 6, six["doc"]
    assert eight["doc"]["plan_sha256"] != six["doc"]["plan_sha256"], eight["doc"]

    # 反真空：旧规则按名字选（N=4 → primary，其余 → reference）⇒ N=8 取到的是 n=6 的
    # sha，与按 n 选的结果不同 —— 说明这份夹具能把两条规则分开，不是怎么选都对得上。
    def old_rule(n: int) -> str:
        key = "primary" if n == 4 else "reference"
        doc = json.loads(plan.read_text(encoding="utf-8"))
        return doc[key]["plan_sha256"]

    assert old_rule(8) != eight["doc"]["plan_sha256"], "夹具分不开'按名字'与'按 n'两条规则"
    assert old_rule(8) == six["doc"]["plan_sha256"]


# ---------------------------------------------------------------- ② 记录侧 == 跑器


def test_the_run_side_takes_the_same_group_the_record_side_picks(tmp_path: pathlib.Path) -> None:
    pwsh = shutil.which("pwsh")
    assert pwsh, "找不到 pwsh —— 这条判据要真跑一次跑器的 -DryRun 才能判"
    plan = _plan(tmp_path)
    picked = _pick(plan, 8)
    out = subprocess.run([pwsh, "-NoProfile", "-File", str(RUN_SHARDS), "-N", "8",
                          "-Plan", str(plan), "-DryRun"],
                         capture_output=True, text=True, encoding="utf-8", timeout=180,
                         cwd=str(ROOT / "agentflow"), env=_ENV)
    assert out.returncode == 0, (out.stdout, out.stderr)
    line = [ln for ln in out.stdout.splitlines() if ln.startswith("[dry-run] plan=")]
    assert line, out.stdout
    # 跑器打的是 `[dry-run] plan=<path> n=8 sha256=<sha>`
    tokens = dict(part.split("=", 1) for part in line[0].split() if "=" in part)
    assert tokens["n"] == "8", line[0]
    assert tokens["sha256"] == picked["doc"]["plan_sha256"], (line[0], picked["doc"])


# ---------------------------------------------------------------- ③ 同一性判据


def test_pre_and_merged_must_record_the_same_plan(tmp_path: pathlib.Path) -> None:
    plan = _plan(tmp_path)
    doc = json.loads(plan.read_text(encoding="utf-8"))
    primary, reference = doc["primary"], doc["reference"]

    equal = _identity({"plan": {"group": "primary", "n": 8,
                                "plan_sha256": primary["plan_sha256"]}},
                      {"n": 8, "plan_sha256": primary["plan_sha256"]}, tmp_path, plan=plan)
    assert equal["rc"] == 0 and equal["doc"]["verdict"] == "equal", equal

    # 现场那一种：pre 记 reference/n=6，merged 记 primary/n=8，条数一样。
    mismatch = _identity({"plan": {"group": "reference", "n": 6,
                                   "plan_sha256": reference["plan_sha256"]}},
                         {"n": 8, "plan_sha256": primary["plan_sha256"]}, tmp_path, plan=plan)
    assert mismatch["rc"] == 1, mismatch
    assert mismatch["doc"]["verdict"] == "not_equal", mismatch["doc"]
    assert mismatch["doc"]["pre_sha256"] != mismatch["doc"]["merged_sha256"], mismatch["doc"]
    assert mismatch["doc"]["problems"], mismatch["doc"]

    # 同一对，但显式声明了"为什么不是同一份"⇒ 允许，但 verdict 必须点明是声明过的。
    declared = _identity({"plan": {"group": "reference", "n": 6,
                                   "plan_sha256": reference["plan_sha256"],
                                   "plan_not_equal_reason": "跑前重新收集过，记录留的是上一份计划"}},
                         {"n": 8, "plan_sha256": primary["plan_sha256"]}, tmp_path, plan=plan)
    assert declared["rc"] == 0, declared
    assert declared["doc"]["verdict"] == "declared_not_equal", declared["doc"]

    # 没查成与"相等"必须分得开：任何一边没有 sha ⇒ 退出码 2。
    unreadable = _identity({"plan": {}}, {"n": 8, "plan_sha256": primary["plan_sha256"]},
                           tmp_path, plan=plan)
    assert unreadable["rc"] == 2, unreadable
    assert unreadable["doc"]["verdict"] == "unreadable", unreadable["doc"]
    assert unreadable["doc"]["checked"] is False, unreadable["doc"]


# ---------------------------------------------------------------- ④ 接线钉子


def test_b2_records_the_group_it_will_run() -> None:
    source = (B2_DIR / "b2.ps1").read_text(encoding="utf-8")
    assert "planGroupKey" not in source, "b2.ps1 里还有按名字选组的旧映射"
    assert "Select-PlanGroup" in source, "b2.ps1 没有调用按 n 选组的那条规则"
    assert "plan-identity.json" in source, "b2.ps1 没有把同一性判据接进收口"
    # pre.json 的 plan 块要同时记：跑的那一组（group / n）与清单里每一组（groups）。
    assert "group           = [string]$planGroup" in source
    assert "groups          = $planGroups" in source
