"""`agentflow tools` 的只读写面读数：与权威判据同源，且真泄漏照样报 `!!`。

## 缺陷（SYSINTRO 2026-11-21 钉的）

`cli tools` 按"面里有没有 `write_local`"数泄漏，而权威判据
（`tests/test_tools_readonly_roles.py`）先减掉两处登记
（`READONLY_CALL_EXCEPTIONS` / `UNIVERSAL_TOOLS`）再断言。干净树上两套数法给出相反的
结论：判据全绿，CLI 却印 `!! 有泄漏` —— 而 CLI 正是人看"审校者手里有没有刀"的第一次读数。

## 本文件守的四件事

1. 判据 a 前半：干净树上 CLI 不再把三个角色那 6 件已登记的写工具报成泄漏
   （C 的 `analysis.register_report`、H 的 4 件落库代理、V 的 `verify.verify_proof`）；
2. 判据 a 后半：一件未登记的写工具出现在只读角色面上时，CLI 的同一个渲染路径仍然
   印 `!!` + 逐件名字（"三档"不是把 `!!` 降级成一句软话）；
3. 判据 b：CLI 与判据读同一个函数（`tools.base.readonly_write_surface`），静态上看得出
   ——`cmd_tools` 调它、且不再自己数副作用、`cli.py` 里一个登记代理的名字都没有
   （写死名字就等于把例外表抄成常量，表一动读数就骗人）；
4. 判据 c（反真空）：把"减例外"那一步打桩成空表 ⇒ 第 1 条当场红。

## 为什么负控要在"读数"层造、不在真注册表上造

真实 `ToolRegistry.for_role` 会把未登记的写工具整类剥掉（`_role_surface`），所以
"未登记"那一档在真树上永远走不到（它是 fail-closed 的读数：剥离哪天被绕开才响）。
于是正控用一张只提供 `for_role` 的假面把那件工具造出来 —— 不加这一条，`!!` 那一档
就只是死代码，而"真泄漏还报不报得出来"无从判断。
"""

from __future__ import annotations

import ast
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "agentflow"
CLI = SRC / "cli.py"
BASE = SRC / "tools" / "base.py"

#: 三个只读角色今天全部已登记的写工具（人逐条审过的台账，与
#: `test_tools_readonly_roles.DECLARED_READONLY_WRITE_TOOLS` 同一批）。
REGISTERED_PROXIES = (
    "analysis.register_report",
    "review.record_finding",
    "review.report",
    "review.review_document",
    "review.verify_fixes",
    "verify.verify_proof",
)


def _tools_stdout(store, capsys) -> str:
    """真跑一次 `agentflow tools`（无参数那一支：只读写面读数就在那里）。"""
    from agentflow.cli import main

    code = main(["--root", str(store.root), "tools"])
    out = capsys.readouterr().out
    assert code == 0, out
    return out


def test_a_clean_tree_reports_the_registered_proxies_as_ok(store, capsys):
    """判据 a 前半：干净树上 CLI 不再把已登记的代理报成泄漏。"""
    out = _tools_stdout(store, capsys)
    assert "!!" not in out, f"干净树上又印了 `!!`：\n{out}"
    assert "ok(registered)" in out, out
    for name in REGISTERED_PROXIES:
        assert name in out, f"读数里找不到已登记的 {name}：\n{out}"
    assert "未登记写工具 0 件" in out, out
    # 第二处同族误报：已登记的放行不该被印成"声明需要纠正"（那是 `for_role` 的
    # 「按登记放行」留痕，不是声明错误）。
    assert "需要纠正" not in out, f"已登记的放行被印成了声明错误：\n{out}"


def test_stubbing_the_exception_subtraction_turns_the_line_red(store, capsys, monkeypatch):
    """判据 c（反真空）：把"减例外"那一步打桩成空表 ⇒ 已登记的代理重新变成泄漏。

    只在读数里注入空表（`for_role` 仍按真表放行），模拟"减例外那一步没做"的旧口径。
    没有这一条，上面那条 `"!!" not in out` 只证明了"这一行今天的字面量"，证明不了
    "它真的在读例外表"。
    """
    from agentflow.tools import base as B

    real = B.readonly_write_surface
    monkeypatch.setattr(
        B, "readonly_write_surface",
        lambda registry, **kw: real(registry, exceptions={}, **kw),
    )
    out = _tools_stdout(store, capsys)
    assert "!!" in out, f"打桩之后 CLI 仍报正常 ⇒ 读数没在减例外：\n{out}"
    assert "analysis.register_report" in out, out
    assert "未登记写工具 0 件" not in out, out


class _FaceOnly:
    """只提供 `for_role` 的假工具面（读数函数只需要这一个方法）。"""

    def __init__(self, specs: dict[str, list]) -> None:
        self._specs = specs

    def for_role(self, role: str) -> list:
        return list(self._specs.get(role, ()))


def _spec(name: str, side_effect: str, roles: tuple[str, ...]):
    from agentflow.tools.base import ToolSpec, ok

    return ToolSpec(
        name=name,
        summary="判据探针",
        params={"type": "object", "properties": {}, "additionalProperties": False},
        handler=lambda: ok({}),
        side_effect=side_effect,
        roles=roles,
        returns="（探针不返回）",
        declared_external="none",
    )


def test_an_unregistered_writer_still_says_leak():
    """判据 a 后半：造一件未登记的写工具 ⇒ CLI 的同一个渲染路径仍印 `!!`。

    "造一个假的"造在读数面的边界上（假 `for_role`），因为真 `for_role` 剥掉未登记
    写工具 —— 那正是"真泄漏只能由剥离被绕开产生"的意思。
    """
    from agentflow.cli import _readonly_write_surface_lines
    from agentflow.tools.base import readonly_write_surface

    fake = _FaceOnly({"C": [_spec("evil.write", "write_local", ("C",))]})
    readings = readonly_write_surface(fake, exceptions={}, universal={})
    text = "\n".join(_readonly_write_surface_lines(readings))
    assert "!! 有泄漏" in text, text
    assert "C/evil.write" in text, text
    # 差分：同一张假面里把名字登记进例外 ⇒ 同一段渲染不再印 `!!`（红不是从别处来的）。
    registered = readonly_write_surface(
        fake, exceptions={"C": (("evil.write", "判据探针"),)}, universal={},
    )
    assert "!!" not in "\n".join(_readonly_write_surface_lines(registered)), registered


def test_the_cli_reads_the_one_implementation_and_cannot_be_a_whitelist():
    """判据 b（静态）：CLI 的数法只有一处实现，且它不可能靠一张写死的名单装绿。"""
    text = CLI.read_text(encoding="utf-8")
    tree = ast.parse(text)
    cmd = next((n for n in ast.walk(tree)
                if isinstance(n, ast.FunctionDef) and n.name == "cmd_tools"), None)
    assert cmd is not None, "`cmd_tools` 不见了 —— 这条判据失去了对象"
    calls = {n.func.id for n in ast.walk(cmd)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert "readonly_write_surface" in calls, (
        "`cmd_tools` 没有调唯一读数函数 ⇒ 它又在自己数一遍（SYSINTRO 的分叉就是这样长出来的）"
    )
    assert "_readonly_write_surface_lines" in calls, "`cmd_tools` 绕过了三档排版那一段"
    names = {n.id for n in ast.walk(cmd) if isinstance(n, ast.Name)}
    assert "SIDE_EFFECTS_WRITE" not in names, (
        "`cmd_tools` 又在自己数副作用 ⇒ 第二套数法回来了（读数必须只走 `readonly_write_surface`）"
    )
    # 它也不许把六个登记代理的名字写死：写死就等于把"已登记"抄成常量，
    # 例外表一变读数就骗人，而判据不会红。
    for name in REGISTERED_PROXIES:
        assert name not in text, f"`cli.py` 里出现了登记代理的名字 {name!r} ⇒ 读数可能被写死"
    # 唯一实现：`src/agentflow` 下一层里 `def readonly_write_surface` 恰好一处，就在 tools/base.py。
    defs: list[pathlib.Path] = []
    for path in sorted(SRC.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        body = path.read_text(encoding="utf-8")
        if "def readonly_write_surface(" not in body:
            continue
        for node in ast.walk(ast.parse(body)):
            if (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name == "readonly_write_surface"):
                defs.append(path)
    assert defs == [BASE], f"只读写面读数有 {len(defs)} 处实现：{defs}"
