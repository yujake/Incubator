# -*- coding: utf-8 -*-
"""判据：fs 的路径类 / 编辑类拒信要写出「盘上这一层现在有哪几个真实名字」。

## 现场（真机 `projects/my-research-1`，2026-12-08 18:49 至 12-09 07:30，共 41 条）

| 族 | 条数 | 典型现场（逐字） |
|---|---|---|
| `file_not_found` | 23 | `文件不存在：code/exp/hstar_enum.py`；其中 12 条是 E 读自己从没写过的脚本名 |
| `path_not_found` | 12 | `路径不存在：000000` / `路径不存在：manuscripts/D` |
| `search_root_missing` | 6 | `搜索起点不存在：code/exp/hstar_enum.py` |
| `not_found` | 6 | `code/exp/d_lowerbound_check.py 不存在（定点替换只能改已有文件）`——一半没给出路 |
| `exists` | 5 | `manuscripts/D/RESEARCH.md 已存在；要覆盖请显式传 overwrite=true` |
| `too_large` | 5 | `new_string 有 2782 字节 > 单次定点替换上限 2000 字节` |
| `bad_regex` | 2 | `正则不合法：unterminated character set at position 35` |
| `not_found_old_string` | 2 | `old_string 在 code/exp/exhaust_orient.py 里找不到` |

## 这一份钉的八条（正控）与三条反真空

改前红：拒信里没有「这一层真实有哪几个文件名」，也没有可照抄的调用形态；
上表每一行的模型下一拍都是同一个猜法（E 连续 4 个不同脚本名、V 连续 6 个
`out/experiments/exp-*` 目录名）。

反真空（摘掉新增的指路必须当场红）：
- `test_anti_vacuum_removing_the_disk_hint_turns_five_families_red`：把
  `fs_tools._disk_hint` 摘成空串，前五族的正控断言全部转假；
- `test_anti_vacuum_the_head_wording_fails_the_three_inline_criteria`：把
  `exists` / `too_large` / `bad_regex` 三句换回改前原文，它们的正控断言全部转假。

零模型调用；tmp 工作区。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow.conductor import calling_as                 # noqa: E402
from agentflow.store import Store                          # noqa: E402
from agentflow.tools import build_registry                 # noqa: E402
from agentflow.tools import fs_tools as FS                 # noqa: E402
from agentflow.tools.base import fail                      # noqa: E402

#: 判据认的那一格：这一层是 `code/exp`，真实脚本名里至少有一个出现在拒信里。
_ROOM = 'fs.list(path="code/exp")'


def _ws(path: pathlib.Path):
    root = path / "ws"
    store = Store(root)
    store.init()
    exp = root / "code" / "exp"
    exp.mkdir(parents=True)
    for name in ("exp-000021.py", "exp-000028.py", "tt_run2.py"):
        (exp / name).write_text("# 脚本\n", encoding="utf-8")
    (root / "manuscripts" / "A").mkdir(parents=True)
    (root / "manuscripts" / "A" / "a-report-000001.md").write_text("# A\n", encoding="utf-8")
    (root / "work" / "G").mkdir(parents=True)
    (root / "work" / "G" / "notes.md").write_text("old text\n", encoding="utf-8")
    reg = build_registry(store=store, workspace_root=root).registry
    return root, reg


def _call(reg, tool: str, **params):
    with calling_as("t-probe", "G"):
        return reg.call(tool, role="G", **params)


def _error(res) -> str:
    assert res.ok is False, res.to_dict()
    return str(res.error or "")


# ---------------------------------------------------------------- 正控里认的那几格

def _room(msg: str) -> bool:
    """这一条拒信有没有给出「code/exp 里真实有哪几个脚本 + 可照抄的 fs.list」。"""
    return _ROOM in msg and "exp-000021.py" in msg


def _id_is_not_a_path(msg: str) -> bool:
    """编号当路径那一档：说清「这是编号」并给出工作区根的真实条目与 `fs.list`。"""
    return ("看着是编号" in msg
            and 'fs.list(path=".")' in msg
            and "code/" in msg and "manuscripts/" in msg)


def _family_dirs(msg: str) -> bool:
    """族目录当路径那一档：给出 `manuscripts` 下真实的分族目录。"""
    return 'fs.list(path="manuscripts")' in msg and "A/" in msg


def _edit_room(msg: str) -> bool:
    """`not_found`：既给 `fs.list` 出路，也给 `fs.write` 新建，并列出真实名字。"""
    return ("fs.list" in msg and "fs.write" in msg and _room(msg)
            and "先读一次" not in msg)


def _exists_points(msg: str) -> bool:
    """`exists`：盘上这一份的读数 + 整份覆盖与只改一处两条可照抄形态。"""
    return ("字节" in msg and "mtime" in msg
            and 'fs.read(path="work/G/notes.md")' in msg
            and 'fs.write(path="work/G/notes.md", content="..."' in msg
            and "fs.edit(path=..., old_string=..." in msg)


def _too_large_points(msg: str) -> bool:
    """`too_large`：上限 + 至少拆几次 + 每次那一行的形态。"""
    return ("单次定点替换上限 2000" in msg and "至少拆成 3 次" in msg
            and 'fs.edit(path="work/G/notes.md"' in msg
            and "overwrite=true" in msg)


def _bad_regex_points(msg: str) -> bool:
    """`bad_regex`：括号两侧的边界（JSON 片段 / PCRE 转义）+ 可照抄的 fs.search。"""
    return ("Python re" in msg and "JSON 片段" in msg
            and "fs.search(pattern=" in msg and "\\g" in msg)


def _old_string_points(msg: str) -> bool:
    """`not_found_old_string`：分段读的形态 + 这一份多少行 + 整份重写。"""
    return ('fs.read(path="work/G/notes.md", start_line=1, max_lines=200)' in msg
            and "共 1 行" in msg
            and 'fs.write(path="work/G/notes.md"' in msg)


# ---------------------------------------------------------------- 八族正控

def test_file_not_found_lists_the_real_scripts(tmp_path: pathlib.Path) -> None:
    """a：E 的脚本名幻觉（12 条）—— 读 `code/exp/<没写过>.py`。"""
    _, reg = _ws(tmp_path)
    msg = _error(_call(reg, "fs.read", path="code/exp/hstar_enum.py"))
    assert "文件不存在：code/exp/hstar_enum.py" in msg, msg
    assert _room(msg), msg


def test_path_not_found_says_an_id_is_not_a_path(tmp_path: pathlib.Path) -> None:
    """b：`路径不存在：000000`（B，把文献号当目录）。"""
    _, reg = _ws(tmp_path)
    msg = _error(_call(reg, "fs.list", path="000000"))
    assert "路径不存在：000000" in msg, msg
    assert _id_is_not_a_path(msg), msg


def test_path_not_found_lists_the_family_directories(tmp_path: pathlib.Path) -> None:
    """c：`路径不存在：manuscripts/D`（D，4 条；V 的 8 条同形，都是猜目录名）。"""
    _, reg = _ws(tmp_path)
    msg = _error(_call(reg, "fs.list", path="manuscripts/D"))
    assert "路径不存在：manuscripts/D" in msg, msg
    assert _family_dirs(msg), msg


def test_search_root_missing_lists_the_real_scripts(tmp_path: pathlib.Path) -> None:
    """d：`搜索起点不存在：code/exp/hstar_enum.py`（E，6 条）。"""
    _, reg = _ws(tmp_path)
    msg = _error(_call(reg, "fs.search", pattern="NMAX|NMIN", path="code/exp/hstar_enum.py"))
    assert "搜索起点不存在：code/exp/hstar_enum.py" in msg, msg
    assert _room(msg), msg
    assert 'fs.search(pattern="' in msg, msg


def test_not_found_edit_lists_the_room_and_the_create_route(tmp_path: pathlib.Path) -> None:
    """e：`fs.edit` 目标不存在（6 条；改前有一半只有半句、没有下一步）。"""
    _, reg = _ws(tmp_path)
    msg = _error(_call(reg, "fs.edit", path="code/exp/nope.py",
                       old_string="a", new_string="b"))
    assert "不存在（定点替换只能改已有文件）" in msg, msg
    assert _edit_room(msg), msg


def test_exists_says_the_readings_and_both_call_shapes(tmp_path: pathlib.Path) -> None:
    """f：`已存在`（5 条，全是同一份稿的第二版）。"""
    _, reg = _ws(tmp_path)
    msg = _error(_call(reg, "fs.write", path="work/G/notes.md", content="第二版\n"))
    assert "work/G/notes.md 已存在" in msg, msg
    assert _exists_points(msg), msg


def test_too_large_says_how_many_pieces_and_the_edit_shape(tmp_path: pathlib.Path) -> None:
    """g：`单次定点替换上限`（5 条，最大一笔 3587 字节）。"""
    _, reg = _ws(tmp_path)
    assert _call(reg, "fs.read", path="work/G/notes.md").ok is True
    msg = _error(_call(reg, "fs.edit", path="work/G/notes.md",
                       old_string="old text", new_string="x" * 4501))
    assert "单次定点替换上限 2000" in msg, msg
    assert _too_large_points(msg), msg


def test_bad_regex_names_the_two_live_boundaries(tmp_path: pathlib.Path) -> None:
    """h：`正则不合法`（2 条：JSON 片段、PCRE 的 `\\g`）。"""
    _, reg = _ws(tmp_path)
    json_msg = _error(_call(reg, "fs.search",
                            pattern='"pattern": "^REF|^def |^REF =|REF\\\\['))
    pcre_msg = _error(_call(reg, "fs.search",
                            pattern="3t vertices|n ≥ 3t|n \\ge 3t|Corr.{0,3}adi"))
    assert "正则不合法：unterminated character set" in json_msg, json_msg
    assert "正则不合法：bad escape \\g" in pcre_msg, pcre_msg
    assert _bad_regex_points(json_msg), json_msg
    assert _bad_regex_points(pcre_msg), pcre_msg


def test_not_found_old_string_says_the_read_window(tmp_path: pathlib.Path) -> None:
    """i：`old_string 在 … 里找不到`（2 条：逐字对不上，含空白）。"""
    _, reg = _ws(tmp_path)
    assert _call(reg, "fs.read", path="work/G/notes.md").ok is True
    msg = _error(_call(reg, "fs.edit", path="work/G/notes.md",
                       old_string="不存在的串", new_string="y"))
    assert "old_string 在 work/G/notes.md 里找不到" in msg, msg
    assert _old_string_points(msg), msg


# ---------------------------------------------------------------- 反真空

def test_anti_vacuum_removing_the_disk_hint_turns_five_families_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """摘掉 `_disk_hint` ⇒ 前五族的正控断言全部转假（判据不是靠运气绿的）。"""
    monkeypatch.setattr(FS, "_disk_hint", lambda ctx, target: "", raising=False)
    root, reg = _ws(tmp_path)

    read_msg = _error(_call(reg, "fs.read", path="code/exp/hstar_enum.py"))
    list_msg = _error(_call(reg, "fs.list", path="000000"))
    family_msg = _error(_call(reg, "fs.list", path="manuscripts/D"))
    search_msg = _error(_call(reg, "fs.search", pattern="NMAX", path="code/exp/hstar_enum.py"))
    edit_msg = _error(_call(reg, "fs.edit", path="code/exp/nope.py",
                            old_string="a", new_string="b"))

    assert not _room(read_msg), read_msg
    assert not _id_is_not_a_path(list_msg), list_msg
    assert not _family_dirs(family_msg), family_msg
    assert not _room(search_msg), search_msg
    assert not _edit_room(edit_msg), edit_msg
    # 原来的拒信头一个字没改：摘掉的只是新增的那一句指路。
    assert read_msg.startswith("文件不存在：code/exp/hstar_enum.py"), read_msg
    assert list_msg.startswith("路径不存在：000000"), list_msg


def test_anti_vacuum_the_head_wording_fails_the_three_inline_criteria(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """把三句换回改前原文 ⇒ 三族的正控断言全部转假。

    这三族的新增内容在正文里（不是共用的 `_disk_hint`），所以反真空替换的是
    它们各自的构造口；换回来的每一句都与 HEAD 的拒信逐字一致。
    """
    monkeypatch.setattr(
        FS, "_exists_refusal",
        lambda ctx, rel, target: fail(
            f"{rel} 已存在；要覆盖请显式传 overwrite=true。"
            "（默认不覆盖：覆盖不可逆，而『我以为它在写新文件』是最常见的事故来源。）",
            path=rel, kind="exists", existed=True),
        raising=False)
    monkeypatch.setattr(
        FS, "_edit_too_large_refusal",
        lambda rel, payload: fail(
            f"new_string 有 {len(payload)} 字节 > 单次定点替换上限 2000 字节 ⇒ 拒绝。"
            "（一次改动这么大就不是「定点」了：请拆成几处，或改用整文件 fs.write。）",
            path=rel, kind="too_large", bytes=len(payload)),
        raising=False)
    monkeypatch.setattr(
        FS, "_bad_regex_refusal",
        lambda pattern, path, error: fail(
            f"正则不合法：{error}（本工具用 Python re 语法）",
            pattern=pattern, kind="bad_regex"),
        raising=False)

    _, reg = _ws(tmp_path)
    exists_msg = _error(_call(reg, "fs.write", path="work/G/notes.md", content="第二版\n"))
    assert _call(reg, "fs.read", path="work/G/notes.md").ok is True
    large_msg = _error(_call(reg, "fs.edit", path="work/G/notes.md",
                             old_string="old text", new_string="x" * 4501))
    regex_msg = _error(_call(reg, "fs.search",
                             pattern='"pattern": "^REF|^def |^REF =|REF\\\\['))

    assert not _exists_points(exists_msg), exists_msg
    assert not _too_large_points(large_msg), large_msg
    assert not _bad_regex_points(regex_msg), regex_msg
