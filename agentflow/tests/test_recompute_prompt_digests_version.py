# -*- coding: utf-8 -*-
"""`scripts/recompute_prompt_digests.py` 的版本号重写判据（2026-12-08 的 bug 的钉子）。

bug 的现场：脚本的版本号正则只匹配 `_FROZEN_PROMPT_VERSION = "`，而
`tests/test_agent_prompts.py` 里是带注解的 `_FROZEN_PROMPT_VERSION: str = "p367"`。
于是 `--write` 打印「改了 11 处」、退出码 0，版本号却留在 p366；紧接着只读模式
（它拿现算 p367 与冻结 p366 比）exit 1。

判据分三层：
1. 正：两种写法都要被改写（无注解 / 带注解）；
2. 反真空：盘上判据无论用哪一种写法，`_rewrite` 都必须真的改到版本行
   （把注解删掉、退回无注解形态时这条仍应绿）；
3. 负控：把匹配换回旧的窄写法（只认无注解），带注解那一格必须改不动 —— 这正是
   2026-12-08 的红；没有这一条，「两种写法都过」可能只说明断言没在比东西。
"""
from __future__ import annotations

import importlib.util
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
JUDGE = ROOT / "tests" / "test_agent_prompts.py"


def _script():
    spec = importlib.util.spec_from_file_location(
        "_recompute_prompt_digests_for_version_test",
        ROOT / "scripts" / "recompute_prompt_digests.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("text", [
    '_FROZEN_PROMPT_VERSION = "p366"\n',
    '_FROZEN_PROMPT_VERSION: str = "p366"\n',
], ids=["no-annotation", "with-annotation"])
def test_both_declaration_forms_are_rewritten(text: str) -> None:
    """正：无注解与带注解两种写法都要真的换成现算版本号。"""
    mod = _script()
    new, hits = mod._rewrite(text, {}, "p367")
    assert '_FROZEN_PROMPT_VERSION' in new
    assert '"p367"' in new, new
    assert '"p366"' not in new, new
    assert "_FROZEN_PROMPT_VERSION" in hits, hits


def test_the_real_judge_file_is_rewritten_whatever_the_form() -> None:
    """反真空：盘上那份判据（当前是注解形态）必须真的被改到。

    断言只要求「版本行变了」，不要求它必须是注解形态 —— 所以把注解删掉、
    退回无注解写法时这条仍然绿。
    """
    mod = _script()
    text = JUDGE.read_text(encoding="utf-8")
    old_line = next(ln for ln in text.splitlines()
                    if ln.startswith("_FROZEN_PROMPT_VERSION") and "=" in ln)
    new, hits = mod._rewrite(text, {}, "p999")
    new_line = next(ln for ln in new.splitlines()
                    if ln.startswith("_FROZEN_PROMPT_VERSION") and "=" in ln)
    assert "_FROZEN_PROMPT_VERSION" in hits, hits
    assert new_line != old_line, (old_line, new_line)
    assert "p999" in new_line, new_line


def test_the_old_narrow_match_is_the_red_we_fixed(monkeypatch: pytest.MonkeyPatch) -> None:
    """负控：换回旧正则（只认无注解）时，带注解那一格必须改不动 —— 这就是原 bug。"""
    mod = _script()
    monkeypatch.setattr(mod, "_VERSION_RE",
                        re.compile(r'(_FROZEN_PROMPT_VERSION = ")[^"]+(")'))
    new, hits = mod._rewrite('_FROZEN_PROMPT_VERSION: str = "p366"\n', {}, "p367")
    assert "_FROZEN_PROMPT_VERSION" not in hits, hits
    assert '"p366"' in new and '"p367"' not in new, new
