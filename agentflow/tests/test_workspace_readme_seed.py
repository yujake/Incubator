# -*- coding: utf-8 -*-
"""判据：初始化时落一份工作区 README（从系统清单现算，只在缺失时写）。

业主 2026-12-02 的逐字要求：

> 「对工作区初始化时工作区中会出现许多系统文件夹，请在初始化时顺便往工作区里默认放一个
> 预先设计好的 README 给出工作区中各系统文件的具体介绍，README 中按文件夹做可点击目录
> （我的意思是点一下就到那个系统文件夹各文件的介绍文字，不是超链接到别处）」

以及口径补充（同日）：

> 「README 在介绍文件夹时需给出对该文件夹中预期出现的文件及文件格式的介绍，
> 不局限于默认生成的文件」

## 判据（每条都带反真空的一端）

| 条目 | 判据 | 反真空 |
|---|---|---|
| a | 空目录 init 后根上有 README；目录里每个锚点都在本文件内有对应标题、0 外链 | 链接换成 `../` 或 http ⇒ e 红 |
| b | README 逐条列出的系统路径集合 == `projects.system_paths()` 现算集合 | 手删一节 ⇒ b 红 |
| c | 已有 README 的工作区 init/收编 ⇒ 那个文件逐字节不变（贴 sha） | 覆盖一次 ⇒ c 红 |
| d | 描述表缺一项 ⇒ 初始化读数点名那一条，且不写半份 README | 把报错改成静默 ⇒ d 红 |
| e | README 里所有 `](` 目标只能是 `#...` 文内锚点 | 塞一个 `](../` 或 http ⇒ e 红 |
| f | 三个入口（init / project run / run-agent）在同一空目录形态上都会落 README，三处读数一致 | 任一入口漏 ⇒ f 红 |
| g | README 不在 `system_paths` 的重名碰撞集里；空目录 init 仍落一份 | 把 README 塞进 system_paths ⇒ 用户 README 触发确认 ⇒ g 红 |
| h | 每个目录节的运行期文件覆盖几族预期文件（sessions/runs/manuscripts/verifications/out/…） | 删掉运行期整段 ⇒ h 红 |
| i | README 里的表名/列名/论文包常量与 `schema.TABLES`、papermapping/papercompile 逐条对得上 | 手写一个不存在的表名 ⇒ i 红 |
"""

from __future__ import annotations

import hashlib
import io
import re
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from agentflow import cli
from agentflow import projects as P
from agentflow import workspacereadme as WR
from agentflow.wellformed import naming as NAM

TASK = "读一下这个文件夹，自己判断该怎么办"


class _StopAtSeam(RuntimeError):
    """哨兵：走到接模型那一步就停（证明初始化跑完了，且没花一分钱）。"""


def _stop_at_seam(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*_a, **_k):
        raise _StopAtSeam("走到接模型这一步就停")

    monkeypatch.setattr(cli, "_agent_seam_factory", _boom)


def _run(argv: list[str]) -> tuple[int, str, str, bool]:
    """跑一次 `cli.main`，收回 `(退出码, stdout, stderr, 有没有停在接缝)`。"""
    out, err = io.StringIO(), io.StringIO()
    seam = False
    code = 0
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main(argv)
        except _StopAtSeam:
            seam = True
        except SystemExit as exc:
            code = int(exc.code or 0)
    return int(code or 0), out.getvalue(), err.getvalue(), seam


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fresh(tmp_path: Path, name: str = "ws") -> tuple[Path, str]:
    """空目录 init 一次，返回 `(工作区, README 全文)`。"""
    ws = tmp_path / name
    fill = P.ensure_initialized(ws)
    assert fill.readme.get("written") is True, fill.readme
    return ws, (ws / WR.README_NAME).read_text(encoding="utf-8")


def _system_rels(ws: Path) -> set[str]:
    return {p.relative_to(ws).as_posix() for p in P.system_paths(ws)}


def _heading_anchors(text: str) -> set[str]:
    return {WR.anchor_of(m.group(1)) for m in re.finditer(r"^#{1,6} +(.*?)\s*$", text, re.M)}


def _drop_section(text: str, heading: str) -> str:
    """删掉一个 `## heading` 小节（从标题到下一个二级标题之前）。"""
    start = text.index(f"## {heading}")
    rest = text[start + len(f"## {heading}"):]
    nxt = rest.find("\n## ")
    end = len(text) if nxt < 0 else start + len(f"## {heading}") + nxt + 1
    return text[:start] + text[end:]


def _section_body(text: str, heading: str) -> str:
    start = text.index(f"## {heading}")
    rest = text[start:]
    nxt = rest.find("\n## ", 3)
    return rest if nxt < 0 else rest[:nxt]


# ====================================================================== a
def test_a_the_toc_is_in_file_anchors_only(tmp_path: Path) -> None:
    """a：根上有 README；目录里每个锚点都能在本文件内找到对应标题，0 外链。"""
    ws, text = _fresh(tmp_path)
    assert (ws / WR.README_NAME).is_file()
    links = re.findall(r"\]\(([^)]*)\)", text)
    assert links, "README 里一个可点击目录条目都没有"
    assert all(link.startswith("#") for link in links), links
    anchors = _heading_anchors(text)
    missing = [link for link in links if link[1:] not in anchors]
    assert missing == [], f"锚点找不到对应标题：{missing}"
    assert "http://" not in text and "https://" not in text, "README 里出现了外链"


# ====================================================================== b
def test_b_the_entry_set_is_the_system_path_list(tmp_path: Path) -> None:
    """b：README 的条目集合 == `system_paths()` 现算集合（反真空：删一节 ⇒ 红）。"""
    ws, text = _fresh(tmp_path)
    rels = _system_rels(ws)
    got = WR.entries_in(text)
    assert sorted(got) == sorted(rels), {
        "清单里有、README 没有": sorted(rels - set(got)),
        "README 有、清单里没有": sorted(set(got) - rels)}
    assert len(got) == len(set(got)), "README 里同一个系统路径列了两次"

    damaged = _drop_section(text, "library/")
    assert set(WR.entries_in(damaged)) != rels, "删掉 library/ 一节之后条目集合居然没变"


# ====================================================================== c
def test_c_an_existing_readme_is_never_touched(tmp_path: Path) -> None:
    """c：已有 README 的工作区 init/收编 ⇒ 那个文件逐字节不变（贴 sha）。"""
    ws = tmp_path / "user-readme"
    ws.mkdir()
    mine = "# 我自己的说明\n\n这个名字是我的，初始化不许改。\n"
    target = ws / WR.README_NAME
    target.write_text(mine, encoding="utf-8", newline="\n")
    before = {"sha256": _sha(target), "mtime_ns": target.stat().st_mtime_ns,
              "bytes": target.stat().st_size}

    code, out, err, _seam = _run(["--root", str(ws), "init"])
    assert code == 0, (code, out, err)
    after = {"sha256": _sha(target), "mtime_ns": target.stat().st_mtime_ns,
             "bytes": target.stat().st_size}
    assert after == before, {"before": before, "after": after,
                             "note": "初始化改写了用户自己的 README"}
    assert target.read_text(encoding="utf-8") == mine

    # 收编那条路（不写项目卡）也走同一个补缺函数：字节仍然不变。
    other = tmp_path / "adopted"
    other.mkdir()
    (other / WR.README_NAME).write_text(mine, encoding="utf-8", newline="\n")
    got = P.adopt_landing(other)
    assert got["fill"]["readme"]["reason"] == "exists", got["fill"]["readme"]
    assert (other / WR.README_NAME).read_text(encoding="utf-8") == mine


# ====================================================================== d
def test_d_a_missing_description_is_reported_by_name(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：描述表缺一项 ⇒ 初始化读数点名那一条，且不写半份 README。"""
    ws = tmp_path / "missing-note"
    monkeypatch.delitem(WR.SYSTEM_NOTES, "data/events.jsonl")

    code, out, err, _seam = _run(["--root", str(ws), "init"])
    assert code == 0, (code, out, err)
    assert "data/events.jsonl" in err, err
    assert "没有描述文案" in err, err
    assert not (ws / WR.README_NAME).exists(), "缺文案时写了半份 README"

    # 反真空：把"点名"那一层摘掉（只剩返回值），读数就消失 —— d 会红。
    ws2 = tmp_path / "silent"
    monkeypatch.setattr(WR, "seed_and_report",
                        lambda root, cmd="readme": WR.seed_workspace_readme(root))
    code, out, err, _seam = _run(["--root", str(ws2), "init"])
    assert code == 0, (code, out, err)
    assert "data/events.jsonl" not in err, (
        "摘掉点名之后 stderr 里仍出现了缺项名：反真空没有判别力\n" + err)
    assert not (ws2 / WR.README_NAME).exists()


# ====================================================================== e
def test_e_link_targets_are_literal_in_file_anchors(tmp_path: Path) -> None:
    """e：README 里 `](` 后面只能是 `#...`（反真空：塞 `](../` 或 http ⇒ 红）。"""
    _ws, text = _fresh(tmp_path)
    assert WR.link_problems(text) == [], WR.link_problems(text)
    for bad in ("\n[坏](../别的文件.md)\n", "\n[坏](https://example.com/x)\n"):
        assert WR.link_problems(text + bad), f"注入 {bad!r} 之后 e 居然没红"


# ====================================================================== f
def test_f_three_entries_land_the_same_readme(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f：init / project run / run-agent 在同一空目录形态上都会落 README（三处读数）。"""
    readings: dict[str, dict] = {}

    d1 = tmp_path / "init" / "ws"
    code, out, err, _seam = _run(["--root", str(d1), "init"])
    readings["init"] = {"code": code, "out": out, "err": err,
                        "exists": (d1 / WR.README_NAME).is_file(),
                        "sha": _sha(d1 / WR.README_NAME) if (d1 / WR.README_NAME).is_file() else ""}

    parent = tmp_path / "projects"
    d2 = parent / "p1"
    code, out, err, _seam = _run(["project", "run", "--projects-dir", str(parent),
                                  "--name", "p1"])
    readings["project run"] = {"code": code, "out": out, "err": err,
                               "exists": (d2 / WR.README_NAME).is_file(),
                               "sha": _sha(d2 / WR.README_NAME) if (d2 / WR.README_NAME).is_file() else ""}

    d3 = tmp_path / "run-agent" / "ws"
    _stop_at_seam(monkeypatch)
    code, out, err, seam = _run(["--root", str(d3), "run-agent", "M", "--task", TASK])
    readings["run-agent"] = {"code": code, "out": out, "err": err, "seam": seam,
                             "exists": (d3 / WR.README_NAME).is_file(),
                             "sha": _sha(d3 / WR.README_NAME) if (d3 / WR.README_NAME).is_file() else ""}

    for entry, got in readings.items():
        assert got["exists"] is True, (entry, got)
        assert "README：新生成" in (got["out"] + got["err"]), (entry, got)
    assert readings["init"]["code"] == 0, readings["init"]
    assert readings["project run"]["code"] == 0, readings["project run"]
    assert readings["run-agent"]["code"] == 0 and readings["run-agent"]["seam"] is True
    shas = {entry: got["sha"] for entry, got in readings.items()}
    assert len(set(shas.values())) == 1, shas


# ====================================================================== g
def test_g_readme_is_not_in_the_collision_set_but_still_seeded(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g：README 不进重名碰撞集（用户已有 README 不触发确认），但空目录 init 仍落一份。

    反真空：把 README 临时塞进 `system_paths()` ⇒ 用户目录里的 README 变成重名，
    `inspect_landing` 的 `needs_confirmation` 立刻为真 ⇒ g 红。
    """
    ws = tmp_path / "empty"
    ws, _text = _fresh(tmp_path, "empty")  # 空目录 init 落一份（正端）
    assert (ws / WR.README_NAME).is_file()

    user = tmp_path / "user-own"
    user.mkdir()
    (user / WR.README_NAME).write_text("# 用户自己的\n", encoding="utf-8", newline="\n")
    mine = _sha(user / WR.README_NAME)
    land = P.inspect_landing(user)
    assert "README.md" not in land.collisions, land.collisions
    assert land.needs_confirmation is False, land.collisions
    fill = P.ensure_initialized(user)  # 不给 confirm：不该要求确认
    assert fill.readme["reason"] == "exists", fill.readme
    assert _sha(user / WR.README_NAME) == mine

    # 反真空：把 README 塞进系统清单 ⇒ 没初始化过、只有用户 README 的目录
    # 立刻变成"有重名、要确认"（有戳记的工作区不算，那本来就是系统自己写的）。
    user2 = tmp_path / "user-own-fresh"
    user2.mkdir()
    (user2 / WR.README_NAME).write_text("# 还没初始化\n", encoding="utf-8", newline="\n")
    real = P.system_paths
    monkeypatch.setattr(
        P, "system_paths",
        lambda root: real(root) + (Path(root).resolve() / WR.README_NAME,))
    land = P.inspect_landing(user2)
    assert "README.md" in land.collisions, land.collisions
    assert land.needs_confirmation is True, land.collisions


# ====================================================================== h
_RUNTIME_FAMILIES = (
    "sessions/<会话号>.jsonl",
    "runs/agent-<角色>-<会话号>.json",
    "library/<文献号>/",
    "manuscripts/F/f-proof-",
    "manuscripts/D/RESEARCH.md",
    "verifications/<命题号>.jsonl",
    "verifications/pending/",
    "out/package/main.tex",
    "out/package/main.pdf",
    "out/package/COMPILE-RECEIPT.json",
    "out/package/MAPPING.json",
    "out/package/ACCEPTANCE-TARGETS.json",
)


def _runtime_problems(text: str) -> list[str]:
    """每个顶层目录节都得有一段运行期文件；几族预期文件要逐族点名。"""
    problems: list[str] = []
    for name in NAM.A_TOP_DIRS:
        body = _section_body(text, f"{name}/")
        marker = "### 跑起来之后会出现的文件与格式"
        if marker not in body:
            problems.append(f"{name}/ 没有运行期文件段")
            continue
        after = body.split(marker, 1)[1]
        if "|---" not in after:
            problems.append(f"{name}/ 的运行期文件段没有表格行")
    for family in _RUNTIME_FAMILIES:
        if family not in text:
            problems.append(f"运行期文件里缺这一族：{family}")
    return problems


def test_h_every_section_names_its_expected_runtime_files(tmp_path: Path) -> None:
    """h：每个目录节的运行期文件覆盖几族预期文件（反真空：删掉整段 ⇒ 红）。"""
    ws, text = _fresh(tmp_path)
    assert WR.entries_in(text) and set(WR.entries_in(text)) == _system_rels(ws)
    assert _runtime_problems(text) == [], _runtime_problems(text)

    # 反真空：把每一节的"跑起来之后会出现的文件"整段删掉 ⇒ h 必红。
    stripped = re.sub(
        r"### 跑起来之后会出现的文件与格式.*?(?=\n## |\Z)", "", text, flags=re.S)
    assert _runtime_problems(stripped), "删掉运行期整段之后 h 居然没红"


# ====================================================================== i
def test_i_references_match_the_authoritative_sources(tmp_path: Path) -> None:
    """i：表名/列名/论文包常量与真身逐条对得上（反真空：假表名 ⇒ 红）。"""
    _ws, text = _fresh(tmp_path)
    assert WR.check_references(text) == [], WR.check_references(text)

    for table in ("literature", "statements", "tasks", "usage_ledger"):
        assert f"表名 `{table}`" in text, table
    assert "表名 `no_such_table`" not in text

    bad = text.replace("表名 `literature`", "表名 `no_such_table`", 1)
    problems = WR.check_references(bad)
    assert any("不存在的表名" in p and "no_such_table" in p for p in problems), problems

    bad_col = text.replace("关键键：`lit_id`", "关键键：`no_such_column`", 1)
    problems = WR.check_references(bad_col)
    assert any("不存在的列" in p and "no_such_column" in p for p in problems), problems
