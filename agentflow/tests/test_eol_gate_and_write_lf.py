"""收口读数与一行式写盘 helper 的判据（`tools/eol_gate.py`、`tools/write_lf.py`）。

## 这两件为什么要有自己的判据

`eol_gate.py` 是发布门 `eol` 步的本体。它最容易犯的错不是"算错"，而是三态折平：

- 缺 git 时返回 0（把"没查成"读成"通过"）—— 那么这道门在干净 clone 里永远亮绿；
- 缺 git 时返回 1（把"没查成"读成"发现问题"）—— 那么报告会把检查器的问题算到代码头上。

两条都由 `main` 的退出码判：`2` 只属于"没查成"。`write_lf` 的判据是字节级：
它写出的文件里不许出现 `\r`，而且不许替调用方把 CRLF "修"成 LF（只保证不新增）。

判据本身也带负控：同一个调用点把 `--root` 换成一个非 git 目录 ⇒ 退出码必须是 2 而不是 0。
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


WL = _load("tools/write_lf.py", "_write_lf_for_tests")
EG = _load("tools/eol_gate.py", "_eol_gate_for_tests")


# ============================================================ write_lf


def test_write_lf_lands_lf_bytes(tmp_path: Path) -> None:
    """正控：`write_lf` 落盘的字节与输入逐字节相同，且没有 `\r`。"""
    p = tmp_path / "sub" / "a.txt"
    n = WL.write_lf(p, "第一行\n第二行\n")
    raw = p.read_bytes()
    assert raw == "第一行\n第二行\n".encode("utf-8")
    assert b"\r" not in raw
    assert n == len(raw)


def test_write_lf_does_not_rewrite_the_callers_crlf(tmp_path: Path) -> None:
    """负控（边界）：调用方给的 CRLF 原样写入 —— helper 只保证"不新增翻译"，不做归一。"""
    p = tmp_path / "b.txt"
    WL.write_lf(p, "a\r\nb\r\n")
    assert p.read_bytes() == b"a\r\nb\r\n"


def test_write_lf_selftest_exits_zero() -> None:
    """反真空：helper 自己的自检必须真的跑起来并以 0 结束（不是靠 import 猜）。"""
    p = subprocess.run([sys.executable, str(REPO / "tools" / "write_lf.py")],
                       cwd=str(REPO), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    assert p.returncode == 0, p.stdout + p.stderr


# ============================================================ eol_gate


def test_eol_gate_reads_the_real_tree(tmp_path: Path) -> None:
    """正控：真仓库的读数是 ok，且清单里有已跟踪文件。"""
    reading = EG.read(REPO)
    assert reading["status"] == "ok", reading
    assert reading["tracked"] > 0, reading


def test_eol_gate_unknown_when_not_a_git_repo(tmp_path: Path) -> None:
    """负控（三态）：非 git 目录 ⇒ status=unknown，`main` 退出码 2（不是 0，也不是 1）。"""
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "a.py").write_text("x = 1\n", encoding="utf-8", newline="\n")
    reading = EG.read(plain)
    assert reading["status"] == "unknown", reading
    assert reading["why"], reading
    code = EG.main(["--root", str(plain), "--quiet"])
    assert code == 2, code


def test_eol_gate_main_passes_on_a_clean_real_tree() -> None:
    """正控：真仓库现在没有潜伏漂移 ⇒ 退出码 0（这条变红只有两种真因，见 R012 的 B 面）。"""
    assert EG.main(["--root", str(REPO), "--quiet"]) == 0


def test_eol_gate_reports_drift_with_exit_one(tmp_path: Path, monkeypatch) -> None:
    """正控 + 负控：把 `git_eol` 换成一份含 `i/lf w/crlf` 的读数 ⇒ 必须报 drift 且退 1。"""
    monkeypatch.setattr(EG, "git_eol",
                        lambda root: ({"src/x.py": ("lf", "crlf"), "src/y.py": ("lf", "lf")}, ""))
    reading = EG.read(tmp_path)
    assert reading["status"] == "ok"
    assert [d["path"] for d in reading["drift"]] == ["src/x.py"], reading
    assert EG.main(["--root", str(tmp_path), "--quiet"]) == 1


# ============================================================ 发布门的 eol 步


def test_release_all_has_the_eol_step_with_tri_state_and_real_argv() -> None:
    """正控：`eol` 步在表里、走三态码表、argv 指向 `tools/eol_gate.py`。"""
    R = _load("tools/release_all.py", "_release_all_for_eol_tests")
    steps = {s.key: s for s in R.build_steps(REPO)}
    assert "eol" in steps, sorted(steps)
    step = steps["eol"]
    assert step.exit_map == R.TRI_STATE_EXIT, step.exit_map
    assert Path(step.argv[1]) == REPO / "tools" / "eol_gate.py", step.argv
    assert "eol_gate.py" in step.title or "行尾" in step.title, step.title
