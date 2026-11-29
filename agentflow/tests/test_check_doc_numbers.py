# -*- coding: utf-8 -*-
"""判据：文档数字自检工具自身可用（`scripts/check_doc_numbers.py`）。

它钉两件事：

1. `--selftest` 必须真的验出三态（一致 0 / 过期 1 / 文档缺项 2），不是只打印一句话；
2. 对现盘至少要能算出一项：跑一次 `--json`，`items` 非空，且存在带现算值的项 ——
   否则“全一致”只是扫描器扫了空集。

为什么不在 `--selftest` 里冒充现盘：自测的夹具是 tempfile 里的最小产品根，它证明的是
三态映射契约；“对现盘能算出东西”必须用真树再证一次（P16 的同族：零命中不许读成通过）。
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL = REPO / "scripts" / "check_doc_numbers.py"


def _run(args: list[str], timeout: int = 900) -> subprocess.CompletedProcess[str]:
    """起一次本脚本；环境钉 UTF-8（与 README 里的用法一致）。"""
    return subprocess.run([sys.executable, "-B", str(TOOL), *args], cwd=str(REPO),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def test_selftest_covers_the_three_states() -> None:
    """正控：`--selftest` 以 0 结束，且三态三条都符合期望。"""
    assert TOOL.is_file(), f"工具不在盘上：{TOOL}"
    proc = _run(["--selftest"], timeout=120)
    out = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0, f"`--selftest` 期望 exit=0，实际 {proc.returncode}：\n{out[-1500:]}"
    assert "3/3 条符合期望" in out, f"自测没报 3/3：\n{out[-1500:]}"
    for kind in ("一致", "过期", "文档缺项"):
        assert kind in out, f"自测没覆盖 {kind} 那一态：\n{out[-1500:]}"


def test_it_measures_at_least_one_item_on_the_real_tree() -> None:
    """反真空：对现盘跑一次 `--json`，必须算得出现算值（不是空表）。"""
    proc = _run(["--json"], timeout=900)
    assert proc.returncode in (0, 1, 2), f"退出码不是三态：{proc.returncode}"
    try:
        payload = json.loads(proc.stdout)
    except ValueError as exc:  # pragma: no cover - 只在工具坏掉时走到
        raise AssertionError(f"`--json` 的输出不是 JSON：{exc}\n{proc.stdout[-1000:]}") from exc
    items = payload.get("items") or []
    assert items, "`--json` 的 items 是空表 ⇒ 判据在测一个空集合"
    measured = [one for one in items if one.get("now_value") is not None]
    assert measured, f"没有一项算出现算值 ⇒ 扫描器可能失配：{payload.get('unmeasured')}"
    assert payload.get("state") in {"ok", "stale"}, (
        f"现盘这一趟没查成（state={payload.get('state')}）：{payload.get('unmeasured')}")
    counts = payload.get("counts") or {}
    assert counts.get("total") == len(items), "`counts.total` 与 `items` 长度不一致"
    assert counts.get("ok", 0) + counts.get("stale", 0) + counts.get("missing", 0) == len(items), (
        "三态计数加起来不等于总项数")
