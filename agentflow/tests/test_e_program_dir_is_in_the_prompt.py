# -*- coding: utf-8 -*-
"""判据：E 的提示词里带着 `code/exp/` 这一层「现在有哪几份程序」（2026-12-11，p376）。

## 为什么要这一条

真机里 E 的脚本名幻觉（`code/exp/<没写过>.py`）有两个缺口：拒信不知道盘上有哪几份，
提示词也不知道。前一个缺口由 `pathhints.disk_hint` 补（判据
`tests/test_e_script_hallucination_lists_the_program_dir.py`）；后一个由
`agent_prompts._pending_local_materials` 末尾追加的「程序目录」一行补 —— 这一份判的
就是后者。

## 口径（与提案逐条对齐）

- 只给 E：`_pending_local_materials(root, "M")` 不带这一行（同一段所有角色共用）；
- 按修改时间从新到旧取前 10 份、总数照写：按名字取前 10 会把最新落下的那份挡在外面；
- 三态：目录不存在 ⇒ 不写（不是「0 份」）；目录在但列不出来 ⇒ 「没查成」
  （不是「没有程序」）；目录在但是空的 ⇒ 不写。

反真空：把 `_experiment_programs` 摘成空串 ⇒ 正控那一条的断言转假（第 2 条用例）。
"""
from __future__ import annotations

import os
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import agent_prompts as AP  # noqa: E402

#: 正控里那一份工作区要落的程序数（> 清单上限 10，用来同时量"截断"与"总数"）。
_COUNT = 20


def _plant_programs(root: pathlib.Path, count: int = _COUNT) -> None:
    """落 `count` 份 `code/exp/exp-0000NN.py`，mtime 递增（NN 越大越新）。"""
    folder = root / "code" / "exp"
    folder.mkdir(parents=True, exist_ok=True)
    for i in range(1, count + 1):
        path = folder / f"exp-{i:06d}.py"
        path.write_text("print('REPRO_RESULT: {}')\n", encoding="utf-8")
        # mtime 刻成确定值：不同文件必须可比，判据不许靠"写文件的先后"这种模糊读数。
        os.utime(path, (1_700_000_000 + i, 1_700_000_000 + i))


def _with_materials(root: pathlib.Path) -> None:
    """让「未收编的本地材料」那一条也成立（用来量三态里的"追加"而不是"整段空串"）。"""
    (root / "source").mkdir(parents=True, exist_ok=True)
    (root / "source" / "paper.pdf").write_bytes(b"%PDF-1.4\n")
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "literature.json").write_text('{"rows": []}\n', encoding="utf-8")


def test_e_sees_the_newest_ten_programs_and_the_total(tmp_path: pathlib.Path) -> None:
    """正控：最新落下的那份必须在清单里，总数照写，超出 10 份要截断。"""
    _plant_programs(tmp_path)

    text = AP._pending_local_materials(str(tmp_path), "E")

    assert "程序目录" in text, text
    assert "`code/exp/` 下共 20 份" in text, text
    assert "`exp-000020.py`" in text, text          # 最新那份
    assert "`exp-000001.py`" not in text, text      # 第 11 份之后的不进清单
    # 顺序：从新到旧（20 在 19 前面）。
    assert text.index("`exp-000020.py`") < text.index("`exp-000019.py`"), text


def test_anti_vacuum_without_the_listing_the_positive_control_goes_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把程序清单摘成空串 ⇒ 正控的三条断言都不成立。"""
    _plant_programs(tmp_path)
    monkeypatch.setattr(AP, "_experiment_programs", lambda *a, **k: "")

    text = AP._pending_local_materials(str(tmp_path), "E")

    assert "程序目录" not in text, text
    assert "`exp-000020.py`" not in text, text


def test_the_listing_is_only_for_e(tmp_path: pathlib.Path) -> None:
    """负数：同一份工作区下别的角色看不到「程序目录」这一条（段是所有角色共用的）。"""
    _plant_programs(tmp_path)
    _with_materials(tmp_path)

    e_text = AP._pending_local_materials(str(tmp_path), "E")
    m_text = AP._pending_local_materials(str(tmp_path), "M")

    assert "程序目录" in e_text, e_text
    assert "程序目录" not in m_text, m_text
    # 反真空的另一端：M 仍然读得到共用的那一条（不是整段都没了）。
    assert "未收编的本地材料" in m_text, m_text


def test_a_missing_program_dir_says_nothing(tmp_path: pathlib.Path) -> None:
    """三态①：目录不存在 ⇒ 不写这一条（不写「0 份」那种假读数）。"""
    _with_materials(tmp_path)

    text = AP._pending_local_materials(str(tmp_path), "E")

    assert "未收编的本地材料" in text, text
    assert "程序目录" not in text, text


def test_an_unreadable_program_dir_says_it_was_not_checked(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """三态②：目录在但列不出来 ⇒ 「没查成」（不是「没有程序」）。"""
    _with_materials(tmp_path)
    (tmp_path / "code" / "exp").mkdir(parents=True)

    real_iterdir = pathlib.Path.iterdir

    def _iterdir(self):
        if self.name == "exp" and self.parent.name == "code":
            raise OSError("判据夹具：这一层列不出来")
        return real_iterdir(self)

    monkeypatch.setattr(pathlib.Path, "iterdir", _iterdir)

    text = AP._pending_local_materials(str(tmp_path), "E")

    assert "程序目录" in text, text
    assert "没查成" in text, text
    assert "不是「没有程序」" in text, text


def test_an_empty_program_dir_says_nothing(tmp_path: pathlib.Path) -> None:
    """三态③：目录在、是空的 ⇒ 不写这一条（合法初态）。"""
    _with_materials(tmp_path)
    (tmp_path / "code" / "exp").mkdir(parents=True)

    text = AP._pending_local_materials(str(tmp_path), "E")

    assert "未收编的本地材料" in text, text
    assert "程序目录" not in text, text
