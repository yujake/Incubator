# -*- coding: utf-8 -*-
"""判据 · 收工门八格一格未动（FIXMASSET 这一批的边界钉）。

## 为什么要有这一条

业主 2026-11-28 的裁定为这一批划了两条边界，逐字是：

> 「那格是错误的……」——错的是没有资产就读数，不是收工门少了一格；
> 「不新增门格」——`closing.DEFAULT_CHECKS` 一格都不许动，`targets_signed` 之类更不许加。

于是这一批改了教法与读数（`specs/m.py` 的四条政策 + `ledgerassets` 那条读数），
收工门一个字没动。这条判据把"一个字没动"钉成可复算的：

1. 现算 `closing.DEFAULT_CHECKS` 必须与本文件里那张基线逐字相等（八格、顺序、名字）；
2. `closing.RETIRED_CHECKS` 仍是 `('paper',)`（`paper` 那一格退役这件事的口径没变）；
3. 反真空：把第九格塞进去、或把某一格换名 ⇒ 同一条判据必须红。

## 它不判什么

它不判"八格内容合不合理"（那是 FC-27 eval-criteria 的人审面），也不判哪一格怎么算。
它只判「这一批没有顺手把门改宽 / 改窄 / 加格」——这是这一批最容易犯、又最不容易被
自己发现的那类越界。
"""
from __future__ import annotations

import pytest

from agentflow import closing as C

#: 基线（2026-11-28 现算值）。改它要么是门真的变了（FC-27，需要人审），
#: 要么是这一批越界了 —— 两种都不该由一条判据的编辑来宣告。
BASELINE: tuple[str, ...] = (
    "contradictions",
    "load_bearing",
    "report_shape",
    "user_pending",
    "substance",
    "acceptance",
    "artifact_ledger",
    "literature_pending",
)

#: `paper` 那一格退役的口径。
BASELINE_RETIRED: tuple[str, ...] = ("paper",)

#: 这一批明令不许新加的那一类格子（业主裁定逐字提到的那一个写法，以及同族）。
FORBIDDEN_CELLS: frozenset[str] = frozenset({
    "targets_signed", "target_signed", "paper_targets", "user_targets",
})


def _eight_cell_problems(cells: tuple[str, ...], retired: tuple[str, ...]) -> list[str]:
    """八格是不是还是那八格（纯函数：正控与负控喂同一条）。"""
    bad: list[str] = []
    if len(cells) != len(BASELINE):
        bad.append(f"格子数 {len(cells)} != 基线 {len(BASELINE)}")
    missing = [c for c in BASELINE if c not in cells]
    if missing:
        bad.append(f"少了几格：{missing}")
    extra = [c for c in cells if c not in BASELINE]
    if extra:
        bad.append(f"多了几格：{extra}")
    if tuple(cells) != tuple(BASELINE):
        bad.append(f"顺序或内容变了：现算 {tuple(cells)} ≠ 基线 {tuple(BASELINE)}")
    forbidden = sorted(FORBIDDEN_CELLS & set(cells))
    if forbidden:
        bad.append(f"出现了这一批明令不许加的格子：{forbidden}")
    if tuple(retired) != tuple(BASELINE_RETIRED):
        bad.append(f"退役口径变了：现算 {tuple(retired)} ≠ 基线 {tuple(BASELINE_RETIRED)}")
    return bad


def test_f_the_eight_cells_are_exactly_the_baseline() -> None:
    """f：现算八格与本文件那张基线逐字相等（八格 = 八格、名字 = 名字、顺序 = 顺序）。"""
    cells = tuple(str(c) for c in C.DEFAULT_CHECKS)
    retired = tuple(str(c) for c in C.RETIRED_CHECKS)
    assert _eight_cell_problems(cells, retired) == [], _eight_cell_problems(cells, retired)
    # 反真空：八格必须真的是八格且互不相同（空集 / 重复也能骗过上面那条）
    assert len(cells) == 8, cells
    assert len(set(cells)) == 8, cells


def test_f_a_ninth_cell_or_a_rename_makes_it_red() -> None:
    """f（反真空）：多加一格 / 改名 / 塞一个 `targets_signed` ⇒ 同一条判据必须红。"""
    good = tuple(BASELINE)
    assert _eight_cell_problems(good, BASELINE_RETIRED) == []

    ninth = good + ("targets_signed",)
    assert _eight_cell_problems(ninth, BASELINE_RETIRED), "多加一格没红 ⇒ 这条判据是空转"

    renamed = tuple("acceptance" if c == "substance" else c for c in good)
    assert _eight_cell_problems(renamed, BASELINE_RETIRED), "换掉一格的名字没红"

    reordered = tuple(reversed(good))
    assert _eight_cell_problems(reordered, BASELINE_RETIRED), "只把顺序倒了没红"

    retired_changed = good, ("paper", "targets")
    assert _eight_cell_problems(*retired_changed), "退役口径加了东西没红"


@pytest.mark.parametrize("forbidden", sorted(FORBIDDEN_CELLS))
def test_f_the_forbidden_cells_are_really_absent(forbidden: str) -> None:
    """f（续）：这一批明令不许加的那几格，逐格现算一次（不是在基线里"恰好"没有）。"""
    cells = tuple(str(c) for c in C.DEFAULT_CHECKS)
    assert forbidden not in cells, cells
    # 空集反真空：`FORBIDDEN_CELLS` 自己不能是空的（否则上面那句恒真）
    assert FORBIDDEN_CELLS, "禁格表空了 ⇒ 这条判据没有对象"
