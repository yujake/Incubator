# -*- coding: utf-8 -*-
"""F 的动作提示词字面量冻结判据。

## 它钉的是什么

`src/agentflow/agent_f/core.py` 里有大量直接面向模型的提示词与读数正文。
2026-11-20 的事故（`2ab3bbdb`）把其中 65 处的双星号强调一起清掉，而当时
101 条定向判据与 lint 全部是绿的 —— 因为那些强调藏在代码字符串字面量里，
R009 的射程（注释与 docstring）本来就够不着。

本判据把该文件里全部字符串常量（AST 口径，按源码出现顺序，docstring 除外）
冻成 `tests/fixtures/f_prompt_literals.json`：序号 + 前 80 字 + sha256。
现盘抽取值与快照在数量、顺序、sha256 三项上逐条相等才算绿。

## 为什么钉"全部"而不是只钉提示词

"哪些常量算提示词"是一个会过期的语义判断：同一个文件里动作提示词、拒信、
读数正文、字典键混在一起。只钉一个子集，下一次"只改注释"的脚本仍然可以从
子集外面走过去 —— 那正是这次事故的形态。所以这里不做语义筛选。

## 三态纪律

文件缺失 / 读不出 / 解析失败 / 抽到 0 条 / 快照缺失 / 快照读不出或结构不对，
一律判红并写明"没查成"，绝不折成通过。抽到 0 条尤其要红：一个坏掉的抽取器
与一个真的没有字面量的文件，在"比较结果为空"这一点上长得一模一样。

## 什么时候该重冻

判据看的是"渲染后的模型面有没有动"，不是版本号本身。闸门在 :func:`refreeze` 里：
快照记着上一版 `prompt_version` 与那一版的渲染面摘要（`model_surface`，逐角色
`system_prompt` 的 sha256）。同版本重冻时：

- 渲染面摘要没变（只是返回 dict 的键、局部变量、注释这类非模型面字符串）⇒ 放行，
  快照记 `refreeze_reason="not_model_facing"`；
- 渲染面摘要变了 ⇒ `RefreezeRefused`：先抬 `PROMPT_VERSION`、写 PROMPT-HISTORY，
  再重冻。

重冻只有一条路径，不许手改 JSON：

    python -B tests/test_the_f_prompt_literals_are_frozen.py --write

写完先看 `git diff tests/fixtures/f_prompt_literals.json`：差在哪一条、为什么。
序号、前缀、哈希三者由同一个抽取函数同一趟生成；手改会让"快照说的"与
"现盘抽到的"分家。反过来，若只是重构（搬函数、改字典键、调整注释）而没有动
模型面，同版本重冻就够 —— 不必为一次返回 dict 的键抬版本。

## 重冻后的判据读数

    python -B -m pytest tests/test_the_f_prompt_literals_are_frozen.py -q
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import os
import pathlib
import shutil
import sys
import tempfile

import pytest

#: 被判的文件（仓库内相对路径只用于报告；判据按绝对路径读）。
CORE = (pathlib.Path(__file__).resolve().parents[1]
        / "src" / "agentflow" / "agent_f" / "core.py")

#: 冻结快照。只许由本文件末尾的 `--write` 生成。
SNAPSHOT = pathlib.Path(__file__).resolve().parent / "fixtures" / "f_prompt_literals.json"

#: 渲染面的冻结快照：`agent_surface` 里逐角色的 prompt 就是"模型面"的已冻结值。
GOLDEN = (pathlib.Path(__file__).resolve().parent
          / "golden" / "agent_surface_snapshot.json")

#: 快照里每条保留的字符数（前 N 字），只为让人看懂"差的是哪一句"。
PREFIX_CHARS = 80

#: 哪些 AST 节点可以拥有 docstring（Python 语义里只有这四种作用域）。
_DOC_OWNERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


class NotChecked(RuntimeError):
    """没查成：读不到 / 解析不了 / 抽到空集 / 快照坏了。

    单独一个异常类型，是为了让"没查成"在判据里无法被当成"一致"：主判据不捕获它，
    pytest 会把消息原样打出来并记红；三态用例也用 `pytest.raises` 钉住它是异常，
    而不是一个可以继续往下的布尔值。
    """


def _read_source(path: pathlib.Path) -> str:
    """读被判文件；任何读失败都是"没查成"。"""
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise NotChecked(
            f"没查成：读不到 {path}（{type(exc).__name__}: {exc}）"
            " —— 文件不在，不等于'没有可比的字面量'"
        ) from exc


def _docstring_ids(tree: ast.AST) -> set[int]:
    """返回四种作用域里首条 docstring 的 `id()` 集合。

    只认真正处在首条的字符串表达式；函数体中间那种裸字符串表达式不是 docstring，
    它属于"字面量"，照样进快照。
    """
    ids: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, _DOC_OWNERS):
            continue
        body = getattr(node, "body", None)
        if not body:
            continue
        first = body[0]
        if (isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)):
            ids.add(id(first.value))
    return ids


def _position(node: ast.Constant) -> tuple[int, int, int, int]:
    """源码位置，用于把 AST 节点排回"出现顺序"。

    `ast.walk` 是广度优先，不是源码顺序；f-string 的多个字面片段在 Python 3.11
    里共享同一个节点位置，`list.sort` 的稳定性让它们仍按 `values` 里的先后排列。
    """
    return (node.lineno, node.col_offset, node.end_lineno, node.end_col_offset)


def extract_literals(source: str) -> list[tuple[int, str]]:
    """从源码抽出全部字符串常量，按出现顺序返回 `(行号, 值)`，docstring 除外。

    解析失败与"抽到 0 条"都抛 `NotChecked`：后者是反真空 —— 抽取器坏掉与文件里
    真的没有字面量，不能长得一样。
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError) as exc:
        raise NotChecked(
            f"没查成：agent_f/core.py 解析不了（{type(exc).__name__}: {exc}）"
        ) from exc

    skip = _docstring_ids(tree)
    nodes = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in skip
    ]
    nodes.sort(key=_position)
    values = [(node.lineno, node.value) for node in nodes]
    if not values:
        raise NotChecked(
            "没查成：从 agent_f/core.py 抽到 0 条字符串常量"
            " —— 抽取器没接上（或文件被清空），不是'一致'"
        )
    return values


class RefreezeRefused(Exception):
    """没有抬 `PROMPT_VERSION` 就想重冻（2026-12-10 的纪律缺口）。"""


def _product_prompt_version() -> str:
    """产品当前的 `PROMPT_VERSION`（重冻的版本闸只读这一处）。"""
    from agentflow import agent_prompts as AP

    return str(AP.PROMPT_VERSION or "").strip()


def _sha256_text(text: str) -> str:
    """一段文本的 sha256（渲染面摘要与字面量摘要共用同一个口径）。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def surface_digest(roles: dict[str, str]) -> str:
    """把逐角色摘要折成一个总摘要（键排序后取 sha256，写进快照的 `model_surface`）。"""
    canonical = json.dumps(dict(sorted(roles.items())), ensure_ascii=False,
                           separators=(",", ":"))
    return _sha256_text(canonical)


def _stored_surface(data: dict) -> dict[str, str] | None:
    """从快照里取已冻结的渲染面；没有这一格（p371 及更早）返回 `None`。"""
    surface = data.get("model_surface")
    if isinstance(surface, dict):
        surface = surface.get("roles", surface)
    if not isinstance(surface, dict) or not surface:
        return None
    return {str(role): str(digest) for role, digest in surface.items()}


def frozen_model_surface() -> dict[str, str]:
    """已冻结的渲染面：`agent_surface` 快照里逐角色 prompt 的 sha256。

    这是 `f_prompt_literals.json` 自己还没有 `model_surface` 那一格时（p371 及更早）
    的"已冻结值" —— 同一张渲染面的官方冻结。读不到 / 结构不对一律 `NotChecked`
    （没查成），不许折成"没变"：没有可比对象时放行，等于把闸拆了。
    """
    try:
        text = GOLDEN.read_text(encoding="utf-8")
    except OSError as exc:
        raise NotChecked(
            f"没查成：读不到渲染面冻结快照 {GOLDEN}（{type(exc).__name__}: {exc}）"
            " —— 没有「已冻结值」就判不了渲染面有没有变"
        ) from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise NotChecked(f"没查成：渲染面冻结快照不是合法 JSON（{GOLDEN}: {exc}）") from exc
    roles = data.get("roles") if isinstance(data, dict) else None
    if not isinstance(roles, dict) or not roles:
        raise NotChecked(f"没查成：渲染面冻结快照里没有 roles（{GOLDEN}）")
    surface: dict[str, str] = {}
    for role, row in roles.items():
        prompt = row.get("prompt") if isinstance(row, dict) else None
        if not isinstance(prompt, str) or not prompt:
            raise NotChecked(
                f"没查成：渲染面冻结快照的 {role} 没有 prompt（{GOLDEN}）")
        surface[str(role)] = _sha256_text(prompt)
    return surface


def rendered_model_surface() -> dict[str, str]:
    """现盘渲染后的模型面：逐角色 `system_prompt` 的 sha256（与 golden 同一套渲染）。

    直接复用 `tests/test_agent_surface_snapshot.py::_snapshot` 的渲染那一层 ——
    口径只许有一处：这里若另写一份"怎么渲染"，闸比的就不再是 golden 冻的那张面，
    而是我这只手临时拼的一张。`_snapshot` 已经按同一套遮罩（临时目录 / 对象地址）
    产出逐角色的 prompt 文本，这里只取 sha256。

    三态：渲染不出任何角色 ⇒ `NotChecked`（没查成），不是"没变"。
    进 / 断 / 出（R9）：显式钉 Lean 开档与设置文件落点，断言确实生效，退出还原
    （含 `agent_prompts` 的三个 lru_cache —— 不然这一档的渲染会漏给下一个用例）。
    """
    saved = {name: os.environ.get(name)
             for name in ("AGENTFLOW_LEAN_ENABLED", "AGENTFLOW_SETTINGS")}
    tmp_root = pathlib.Path(tempfile.mkdtemp(prefix="f-surface-"))
    os.environ["AGENTFLOW_LEAN_ENABLED"] = "1"
    os.environ["AGENTFLOW_SETTINGS"] = str(tmp_root / "no-settings.json")
    from agentflow import agent_prompts as AP

    def _drop_caches() -> None:
        for name in ("_lean_switch", "_toolchain_readings", "toolchain_facts_text"):
            cache_clear = getattr(getattr(AP, name, None), "cache_clear", None)
            if callable(cache_clear):
                cache_clear()

    try:
        import test_agent_surface_snapshot as ASS

        _drop_caches()
        if not AP._lean_switch()[0]:
            raise NotChecked(
                "没查成：Lean 开关没钉在开档 —— 渲染面会换成另一套措辞，"
                "与 golden 不可比")
        with tempfile.TemporaryDirectory(prefix="agent-surface-") as td:
            snap = ASS._snapshot(pathlib.Path(td))
        roles = snap.get("roles") if isinstance(snap, dict) else None
        if not isinstance(roles, dict) or not roles:
            raise NotChecked("没查成：现盘渲染面是空的 —— 渲染器没接上，不是'没变'")
        surface = {str(role): _sha256_text(str(row.get("prompt") or ""))
                   for role, row in roles.items()}
        if not all(surface.values()):
            raise NotChecked('没查成：现盘渲染面里有空 prompt —— 不是"没变"')
        return surface
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        shutil.rmtree(tmp_root, ignore_errors=True)
        _drop_caches()


def build_snapshot(values: list[tuple[int, str]], *,
                   prompt_version: str = "",
                   model_surface: dict[str, str] | None = None,
                   refreeze_reason: str = "") -> dict:
    """由抽取值生成快照。序号从 1 起；前缀与哈希由同一趟计算。

    2026-12-10：快照记三格判据读数 ——

    - `prompt_version`：重冻那一刻产品的版本号；
    - `model_surface`：那一刻渲染后的模型面摘要（逐角色 `system_prompt` 的 sha256
      加一个总摘要）。重冻闸靠它判"这次改的是不是模型面"（见 :func:`refreeze`）；
    - `refreeze_reason`：这一次为什么放行（`not_model_facing` / `version_bumped` /
      `first_freeze`），让"同版本重冻"在 diff 里能直接读出依据。
    """
    surface = {str(role): str(digest)
               for role, digest in dict(model_surface or {}).items()}
    entries = [
        {
            "index": index + 1,
            "prefix": value[:PREFIX_CHARS],
            "sha256": hashlib.sha256(value.encode("utf-8")).hexdigest(),
        }
        for index, (_lineno, value) in enumerate(values)
    ]
    return {
        "about": ("agent_f/core.py 的全部字符串常量（AST，按源码出现顺序，"
                  "docstring 除外）：序号 + 前 80 字 + sha256"),
        "source": "src/agentflow/agent_f/core.py",
        "prefix_chars": PREFIX_CHARS,
        "prompt_version": str(prompt_version or ""),
        "model_surface": {"roles": surface, "digest": surface_digest(surface)},
        "refreeze_reason": str(refreeze_reason or ""),
        "count": len(entries),
        "total_bytes": sum(len(value.encode("utf-8")) for _lineno, value in values),
        "entries": entries,
    }


def refreeze(path: pathlib.Path, values: list[tuple[int, str]], *,
             prompt_version: str,
             model_surface: dict[str, str]) -> dict:
    """重冻的唯一实现（`--write` 与判据的负控共用这一处）。

    ## 判据是"渲染后的模型面"，不是版本号本身（2026-12-10，第 163 号收口）

    改前：快照里记的 `prompt_version` 与这次相同就拒。现场：`83ccae35` 在 F 的写路
    返回 dict 里加了 `instance_code` 这一格（外加一个空串缺省），它不是模型面文案，
    但冻结面把 `agent_f/core.py` 的全部字符串常量都冻了 ⇒ 必须重冻；而版本闸又不许
    不抬版本重冻 ⇒ 两条纪律互相顶死。

    改后：同版本重冻时比对渲染面摘要（`agent_surface` 里逐角色 `system_prompt` 的
    sha256，即 `model_surface` 这一格）：

    - 相同 ⇒ 改的不是模型面，放行，记 `refreeze_reason="not_model_facing"`；
    - 不同 ⇒ 仍 `RefreezeRefused`，要求抬 `PROMPT_VERSION`（一个字节都不写）。

    抬了版本（与快照里记的不同）⇒ 放行（`version_bumped`）—— 抬版本本来就是
    "这是新一版模型面"的声明。快照里还没有 `model_surface` 时（p371 及更早），
    用 `tests/golden/agent_surface_snapshot.json` 当已冻结值（同一张渲染面的官方
    冻结）；读不到它就是 `NotChecked`，不许折成"没变"。
    """
    version = str(prompt_version or "").strip()
    if not version:
        raise RefreezeRefused("没给 `prompt_version` ⇒ 不重冻（版本号是这一格的唯一名字）")
    live = {str(role): str(digest)
            for role, digest in dict(model_surface or {}).items()}
    if not live:
        raise RefreezeRefused(
            "没给渲染后的模型面摘要 ⇒ 判不了'改的是不是模型面'，不重冻"
            "（调用方必须先按产品路径渲染 system_prompt）")

    existed = path.is_file()
    previous_version = ""
    frozen: dict[str, str] | None = None
    if existed:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict):
            previous_version = str(data.get("prompt_version") or "").strip()
            frozen = _stored_surface(data)
    if not existed:
        reason = "first_freeze"
    elif not previous_version:
        raise RefreezeRefused(
            "快照里没有 `prompt_version` ⇒ 判不了该不该重冻"
            "（先恢复快照，或抬版本后按 --write 重冻）")
    elif previous_version == version:
        if frozen is None:
            frozen = frozen_model_surface()
        changed = sorted(role for role in set(live) | set(frozen)
                         if live.get(role) != frozen.get(role))
        if changed:
            raise RefreezeRefused(
                "渲染后的模型面摘要变了（" + "、".join(changed) + "）⇒ 没有抬 "
                "`PROMPT_VERSION` 就不许重冻"
                "（先抬版本、写 PROMPT-HISTORY，再重跑 --write）")
        reason = "not_model_facing"
    else:
        reason = "version_bumped"
    snap = build_snapshot(values, prompt_version=version, model_surface=live,
                          refreeze_reason=reason)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8", newline="\n")
    return snap


def _load_snapshot(path: pathlib.Path) -> tuple[dict, list[dict]]:
    """读并校验快照；任何结构问题都是"没查成"，不是"一致"。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise NotChecked(
            f"没查成：读不到冻结快照 {path}（{type(exc).__name__}: {exc}）\n"
            "生成：python -B tests/test_the_f_prompt_literals_are_frozen.py --write"
        ) from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise NotChecked(f"没查成：冻结快照不是合法 JSON（{path}: {exc}）") from exc
    if not isinstance(data, dict):
        raise NotChecked(f"没查成：冻结快照顶层不是对象（{path}）")
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        raise NotChecked(
            f"没查成：冻结快照里没有 entries（{path}）"
            " —— 没有可比对象不等于'一致'"
        )
    if data.get("count") != len(entries):
        raise NotChecked(
            f"没查成：冻结快照 count={data.get('count')!r} 与 entries 条数 "
            f"{len(entries)} 不符（{path}）"
        )
    if data.get("prefix_chars") != PREFIX_CHARS:
        raise NotChecked(
            f"没查成：冻结快照 prefix_chars={data.get('prefix_chars')!r} 与判据的 "
            f"{PREFIX_CHARS} 不符（{path}）—— 不许手改 JSON，用 --write 重冻"
        )
    for index, entry in enumerate(entries):
        if (not isinstance(entry, dict)
                or entry.get("index") != index + 1
                or not isinstance(entry.get("prefix"), str)
                or len(entry["prefix"]) > PREFIX_CHARS
                or not isinstance(entry.get("sha256"), str)
                or len(entry["sha256"]) != 64):
            raise NotChecked(
                f"没查成：冻结快照第 {index + 1} 条结构不对（{path}）"
                " —— 不许手改 JSON，用 --write 重冻"
            )
    return data, entries


def _differences(values: list[tuple[int, str]], entries: list[dict],
                 limit: int = 10) -> list[str]:
    """逐条比较数量、顺序（数组下标）、sha256；前缀用于让人看懂差在哪。"""
    bad: list[str] = []
    if len(values) != len(entries):
        bad.append(f"数量不符：现盘 {len(values)} 条 / 快照 {len(entries)} 条")
    for index in range(min(len(values), len(entries))):
        lineno, value = values[index]
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
        prefix = value[:PREFIX_CHARS]
        entry = entries[index]
        if digest != entry["sha256"]:
            bad.append(
                f"第 {index + 1} 条（core.py:{lineno}）sha256 不符："
                f"快照 {entry['sha256'][:16]}… / 现盘 {digest[:16]}…；"
                f"快照前缀 {entry['prefix']!r} / 现盘前缀 {prefix!r}"
            )
        elif prefix != entry["prefix"]:
            bad.append(
                f"第 {index + 1} 条（core.py:{lineno}）前缀被改动（sha256 相同）："
                f"快照 {entry['prefix']!r} / 现盘 {prefix!r}"
            )
        if len(bad) >= limit:
            bad.append(f"……另有更多不符未列出（上限 {limit} 条）")
            break
    return bad


def test_the_f_prompt_literals_match_the_frozen_snapshot() -> None:
    """核心判据：现盘抽取值与冻结快照在数量、顺序、sha256 上逐条相等。"""
    values = extract_literals(_read_source(CORE))
    data, entries = _load_snapshot(SNAPSHOT)
    bad = _differences(values, entries)
    total_bytes = sum(len(value.encode("utf-8")) for _lineno, value in values)
    if data.get("total_bytes") != total_bytes:
        bad.append(f"快照 total_bytes={data.get('total_bytes')!r} 与现盘 {total_bytes} 不符")
    assert not bad, (
        "agent_f/core.py 的字符串常量与冻结快照不一致。\n"
        "若这一改改了渲染后的模型面（`system_prompt` 变了）：先抬 `PROMPT_VERSION`，再跑\n"
        "  python -B tests/test_the_f_prompt_literals_are_frozen.py --write\n"
        "然后逐条看 diff。若只是返回 dict 的键 / 局部变量这类非模型面字符串：\n"
        "同版本重冻即可（闸会记 reason=not_model_facing）。\n"
        + "\n".join(bad)
    )


def test_the_frozen_version_is_the_product_version() -> None:
    """快照的 `prompt_version` 必须等于产品当前的 `PROMPT_VERSION`。

    抬了版本而没重冻 ⇒ 红（那一格会落后）；想靠重冻抹掉模型面文案的红 ⇒
    `refreeze()` 的渲染面闸也拒（见它的 docstring）。两条合起来就是"改模型面文案
    必须同笔抬版本"。
    """
    data, _entries = _load_snapshot(SNAPSHOT)
    frozen_version = str(data.get("prompt_version") or "").strip()
    assert frozen_version, "快照没有 `prompt_version` ⇒ 版本闸没有对象（先按 --write 重冻）"
    assert frozen_version == _product_prompt_version(), (
        f"快照冻在 {frozen_version!r}，产品是 {_product_prompt_version()!r} ⇒ "
        "抬了版本就重跑 --write（并看 diff 里那一格）")


def test_the_frozen_model_surface_is_the_rendered_one() -> None:
    """快照里记的渲染面必须等于现盘按产品路径渲染出来的那张。

    没有这一条，重冻可以喂一份"看起来没变"的渲染面把闸骗过去（或者快照停在旧一版
    而没人发现）。它钉的是闸的判据对象本身：`model_surface` 不是随手填的读数，
    而是 `system_prompt(role)` 逐角色的 sha256。
    """
    data, _entries = _load_snapshot(SNAPSHOT)
    frozen = _stored_surface(data)
    assert frozen, ("快照没记渲染后的模型面（`model_surface`）⇒ 重冻闸没有对象"
                    "（先按 --write 重冻）")
    live = rendered_model_surface()
    changed = sorted(role for role in set(live) | set(frozen)
                     if live.get(role) != frozen.get(role))
    assert not changed, (
        "快照记的渲染面与现盘渲染出来的不一致（" + "、".join(changed) + "）⇒ "
        "要么改了模型面文案却没抬版本重冻，要么快照停在旧一版")


def test_a_non_model_facing_change_refreezes_at_the_same_version(tmp_path) -> None:
    """判据 ①（正控）：只改非模型面字符串（返回 dict 的键）⇒ 同版本重冻通过。

    复现 `83ccae35` 的形态：`core.py` 的返回 dict 多一格 `instance_code`（外加一个
    空串缺省），渲染出来的 `system_prompt` 一个字没变。
    """
    values = extract_literals(_read_source(CORE))
    target = tmp_path / "frozen.json"
    surface = {"A": "a" * 64, "B": "b" * 64}
    first = refreeze(target, values, prompt_version="p900", model_surface=surface)
    assert first.get("prompt_version") == "p900"
    assert first.get("refreeze_reason") == "first_freeze"

    with_key = values + [(1, "instance_code"), (1, "")]
    again = refreeze(target, with_key, prompt_version="p900", model_surface=surface)
    assert again.get("refreeze_reason") == "not_model_facing"
    assert again.get("count") == len(with_key) != len(values)
    assert json.loads(target.read_text(encoding="utf-8"))["refreeze_reason"] == \
        "not_model_facing"


def test_a_model_facing_change_is_refused_at_the_same_version(tmp_path) -> None:
    """判据 ②（反真空）：模型面文案变了 ⇒ 同版本重冻被拒，且零写入。

    把这道判断摘掉，这条用例立刻红 —— 它测的正是"闸在比渲染面"这件事本身。
    """
    values = extract_literals(_read_source(CORE))
    target = tmp_path / "frozen.json"
    surface = {"A": "a" * 64, "B": "b" * 64}
    refreeze(target, values, prompt_version="p900", model_surface=surface)
    before = target.read_bytes()

    changed = dict(surface, A="c" * 64)
    with pytest.raises(RefreezeRefused, match="模型面"):
        refreeze(target, values, prompt_version="p900", model_surface=changed)
    assert target.read_bytes() == before, "被拒的重冻写了字节"


def test_a_version_bump_lets_the_refreeze_through(tmp_path) -> None:
    """判据 ③：抬了版本，哪怕渲染面变了也放行（`version_bumped`）。"""
    values = extract_literals(_read_source(CORE))
    target = tmp_path / "frozen.json"
    surface = {"A": "a" * 64, "B": "b" * 64}
    refreeze(target, values, prompt_version="p900", model_surface=surface)

    changed = dict(surface, A="c" * 64)
    bumped = refreeze(target, values, prompt_version="p901", model_surface=changed)
    assert bumped.get("prompt_version") == "p901"
    assert bumped.get("refreeze_reason") == "version_bumped"
    stored = json.loads(target.read_text(encoding="utf-8"))
    assert stored["prompt_version"] == "p901"
    assert stored["refreeze_reason"] == "version_bumped"


def test_a_refreeze_without_a_version_or_a_surface_is_refused(tmp_path) -> None:
    """同版本之外的两道底线：没有版本号 / 没有渲染面摘要 ⇒ 都拒，零写入。"""
    values = extract_literals(_read_source(CORE))
    target = tmp_path / "frozen.json"
    surface = {"A": "a" * 64}
    with pytest.raises(RefreezeRefused, match="prompt_version"):
        refreeze(target, values, prompt_version="", model_surface=surface)
    with pytest.raises(RefreezeRefused, match="模型面"):
        refreeze(target, values, prompt_version="p900", model_surface={})
    assert not target.exists(), "被拒的重冻建了文件"


def test_the_comparison_actually_sees_a_change() -> None:
    """负控：上面那条判据真的在比内容，不是永远绿。

    分别改一条 sha256、少一条、改一条前缀，同一个比较函数都必须报出来。
    """
    values = extract_literals(_read_source(CORE))
    _data, entries = _load_snapshot(SNAPSHOT)
    assert not _differences(values, entries), "基线本身对不上 ⇒ 先按 --write 重冻"

    one = copy.deepcopy(entries)
    one[0]["sha256"] = "0" * 64
    assert _differences(values, one), "改了一条 sha256，比较函数没报"

    short = copy.deepcopy(entries[:-1])
    assert _differences(values, short), "少了一条，比较函数没报数量不符"

    prefix_only = copy.deepcopy(entries)
    prefix_only[0]["prefix"] = "被手改过的前缀"
    assert _differences(values, prefix_only), "改了一条前缀，比较函数没报"


def test_a_missing_source_is_not_checked_not_a_pass(tmp_path) -> None:
    """三态：源文件缺失 ⇒ NotChecked（没查成），不是空比对的通过。"""
    with pytest.raises(NotChecked, match="没查成"):
        _read_source(tmp_path / "core_absent.py")


def test_a_source_that_cannot_be_parsed_is_not_checked(tmp_path) -> None:
    """三态：源码解析不了 ⇒ NotChecked。"""
    broken = tmp_path / "core_broken.py"
    broken.write_text("def f(:\n", encoding="utf-8")
    with pytest.raises(NotChecked, match="没查成"):
        extract_literals(_read_source(broken))


def test_a_source_with_zero_literals_is_not_checked(tmp_path) -> None:
    """三态：抽到 0 条 ⇒ NotChecked（一个坏掉的抽取器不许看起来像'干净'）。"""
    empty = tmp_path / "core_only_docstring.py"
    empty.write_text('"""只有 docstring，没有别的字符串常量。"""\n', encoding="utf-8")
    with pytest.raises(NotChecked, match="没查成"):
        extract_literals(_read_source(empty))


def test_a_missing_or_broken_snapshot_is_not_checked(tmp_path) -> None:
    """三态：快照缺失 / 不是 JSON / 没有 entries ⇒ 都是 NotChecked。"""
    with pytest.raises(NotChecked, match="没查成"):
        _load_snapshot(tmp_path / "absent.json")

    not_json = tmp_path / "not_json.json"
    not_json.write_text("{ 这不是 JSON", encoding="utf-8")
    with pytest.raises(NotChecked, match="没查成"):
        _load_snapshot(not_json)

    no_entries = tmp_path / "no_entries.json"
    no_entries.write_text('{"count": 0, "entries": []}', encoding="utf-8")
    with pytest.raises(NotChecked, match="没查成"):
        _load_snapshot(no_entries)

    hand_edited = tmp_path / "hand_edited.json"
    hand_edited.write_text(
        '{"count": 1, "entries": [{"index": 9, "prefix": "x", "sha256": "' + "a" * 64 + '"}]}',
        encoding="utf-8",
    )
    with pytest.raises(NotChecked, match="没查成"):
        _load_snapshot(hand_edited)


def test_docstrings_are_excluded_and_body_strings_are_kept() -> None:
    """口径钉住：首条 docstring 不进快照，函数体中间的裸字符串进。"""
    source = (
        '"""模块 docstring。"""\n'
        "\n"
        "def f():\n"
        '    """函数 docstring。"""\n'
        '    "函数体里的裸字符串。",\n'
        '    return "返回值"\n'
    )
    got = [value for _lineno, value in extract_literals(source)]
    assert got == ["函数体里的裸字符串。", "返回值"], got


if __name__ == "__main__":  # pragma: no cover - 只在真的改了文案时手动跑
    if "--write" not in sys.argv:
        print(__doc__)
        raise SystemExit(2)
    _values = extract_literals(_read_source(CORE))
    try:
        _surface = rendered_model_surface()
        _snap = refreeze(SNAPSHOT, _values,
                         prompt_version=_product_prompt_version(),
                         model_surface=_surface)
    except (RefreezeRefused, NotChecked) as exc:
        print(f"[unknown] {exc}", file=sys.stderr)
        raise SystemExit(2)
    _again, _entries = _load_snapshot(SNAPSHOT)
    _bad = _differences(_values, _entries)
    if _bad:
        print("[unknown] 写入后自检不一致：\n" + "\n".join(_bad), file=sys.stderr)
        raise SystemExit(2)
    print(f"[ok] 写入快照：{SNAPSHOT}（{_snap['count']} 条，{_snap['total_bytes']} 字节，"
          f"reason={_snap['refreeze_reason']}）")
