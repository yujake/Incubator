# -*- coding: utf-8 -*-
"""判据：V 的机械会审只该抓真问题（2026-12-14 真机 37 条 defective 的 34 条假阳）。

这一组钉四类假阳（`exhaustionreport.py` 的 2026-12-15 修法）：

1. `_computation_part` 不能在 docstring 里第一次出现 `REPRO_RESULT` 就截断；
2. 英文 marker 对中文报告 ③：按语义/中文词表核，不按字面；BFS 的 `seen` 不是剪枝；
3. 推导量（`=sum...` / `1<<12` / `4*28+15`）不算"边界数字缺失"，
   `search_space` 的数字不当边界；
4. `code_path` 指向包装脚本时跟到真模块（`exec`/本地 import）；跟不到是材料缺失，
   判在第 1 项检查，不是第 4 项"剪枝没解释"。

负控：`2^40` 对 `2^36` 的搜索空间虚报仍判第 3 项；真程序不在盘仍判「有毛病」。
每一项都带反真空：把修法摘掉（删掉数字/公式/解释/模块）必须红。
"""
from __future__ import annotations

import pathlib

from agentflow import exhaustionreport as ER

from _exhaustion_review_fixture import write_workspace


def _review(env: dict) -> dict:
    return ER.review(workspace_root=env["root"],
                     statement={"proof_text": env["body"]},
                     experiments=[env["row"]], experiment_row=env["row"])


DOCSTRING_CODE = '''#!/usr/bin/env python3
"""穷举脚本：最后一行 REPRO_RESULT（行首）就是报数。"""
import json
N = 9
COUNT = 1547
SPACE = 2 ** 36
print("REPRO_RESULT: " + json.dumps({"result": "supports"}))
'''
DOCSTRING_ENUM = ("搜索空间 = 1547 个对象；枚举全部 2^36 个染色，无一遗漏；"
                  "边界 n=9。")


def test_a_repro_result_in_the_docstring_does_not_cut_the_computation(
        tmp_path: pathlib.Path) -> None:
    """正控：docstring 里有 REPRO_RESULT，真计算段里的 1547 仍被读到 ⇒ 成立。"""
    env = write_workspace(tmp_path, code=DOCSTRING_CODE, enumeration=DOCSTRING_ENUM)
    got = _review(env)
    assert got["checked"] is True, got
    assert got["verdict"] == ER.VERDICT_OK, (got["verdict"], got.get("findings"))
    assert "1547" in env["body"]


def test_a_the_docstring_cut_fix_is_not_vacuous(tmp_path: pathlib.Path) -> None:
    """反真空：把真计算段里的 1547 删掉、只留 docstring/报告的话 ⇒ 第 3 项红。"""
    code = DOCSTRING_CODE.replace("COUNT = 1547\n", "")
    env = write_workspace(tmp_path, code=code, enumeration=DOCSTRING_ENUM)
    got = _review(env)
    assert got["checked"] is True, got
    assert got["verdict"] == ER.VERDICT_BAD, (got["verdict"], got.get("findings"))
    assert got["defect_step"] == 3, got["defect_step"]
    assert "1547" in str(got["findings"]), got["findings"]


SYMMETRY_CODE = '''#!/usr/bin/env python3
"""穷举脚本（生成后做同构去重；不对生成阶段做对称性剪枝）。"""
import json
N = 9
isomorph = True
dedup = []
SPACE = 2 ** 36
print("REPRO_RESULT: " + json.dumps({"result": "supports"}))
'''
SYMMETRY_ENUM = ("同构去重只在生成完之后做，不做对称性剪枝；不丢解。"
                 "枚举全部 2^36 个染色，无一遗漏；边界 n=9。")


def test_b_chinese_explanation_matches_the_english_markers(
        tmp_path: pathlib.Path) -> None:
    """正控：代码有 isomorph/dedup，中文 ③ 解释了同构/去重/剪枝 ⇒ 第 4 项不红。"""
    env = write_workspace(tmp_path, code=SYMMETRY_CODE, enumeration=SYMMETRY_ENUM)
    got = _review(env)
    assert got["checked"] is True, got
    assert got["verdict"] == ER.VERDICT_OK, (got["verdict"], got.get("findings"))


def test_b_the_chinese_vocabulary_fix_is_not_vacuous(tmp_path: pathlib.Path) -> None:
    """反真空：同一份代码，③ 删掉对称性/去重的解释 ⇒ 第 4 项红。"""
    env = write_workspace(tmp_path, code=SYMMETRY_CODE,
                          enumeration="枚举全部 2^36 个染色，无一遗漏；边界 n=9。")
    got = _review(env)
    assert got["checked"] is True, got
    assert got["verdict"] == ER.VERDICT_BAD, (got["verdict"], got.get("findings"))
    assert got["defect_step"] == 4, got["defect_step"]


BFS_SEEN_CODE = '''#!/usr/bin/env python3
"""连通性 BFS：seen 只是访问集，不是剪枝。"""
import json
seen = set([0])
stack = [0]
while stack:
    u = stack.pop()
    for w in [i for i in range(5) if i != u]:
        if w not in seen:
            seen.add(w)
            stack.append(w)
N = 9
SPACE = 2 ** 36
print("REPRO_RESULT: " + json.dumps({"result": "supports"}))
'''


def test_c_bfs_seen_is_not_treated_as_a_pruning_construct(
        tmp_path: pathlib.Path) -> None:
    """负控（消假阳）：代码只有 BFS 的 seen、③ 不解释剪枝 ⇒ 第 4 项不该红。"""
    env = write_workspace(tmp_path, code=BFS_SEEN_CODE,
                          enumeration="枚举全部 2^36 个染色，无一遗漏；边界 n=9。")
    got = _review(env)
    assert got["checked"] is True, got
    assert got["verdict"] == ER.VERDICT_OK, (got["verdict"], got.get("findings"))


DERIVED_CODE = '''#!/usr/bin/env python3
"""穷举脚本：三个数都是程序算出来的。"""
import json
four = 4
triangles = [0] * 28
n = 15
clauses = []
for t in triangles:
    clauses.append(four)
total = sum([1, 2, 3])
shift = 1 << 12
print("REPRO_RESULT: " + json.dumps({"result": "supports"}))
'''
DERIVED_ENUM = ("搜索空间数字：cell 数由程序现算并逐格相加合计 1971 个同构类；"
                "每图定向空间 2^12 = 4096；子句 4×28+15 = 127；"
                "枚举全部 2^36 个染色，无一遗漏；边界 n=9。")


def test_d_derived_counts_are_not_missing_boundaries(tmp_path: pathlib.Path) -> None:
    """正控：1971=sum / 4096=1<<12 / 127=4*28+15 都不判第 3 项。"""
    env = write_workspace(tmp_path, code=DERIVED_CODE, enumeration=DERIVED_ENUM)
    got = _review(env)
    assert got["checked"] is True, got
    assert got["verdict"] == ER.VERDICT_OK, (got["verdict"], got.get("findings"))


def test_d_the_derived_number_check_is_not_vacuous(tmp_path: pathlib.Path) -> None:
    """反真空：删掉 4/28/15 的算术支撑，127 就没着落 ⇒ 第 3 项红。"""
    code = (DERIVED_CODE.replace("four = 4\n", "")
            .replace("triangles = [0] * 28", "triangles = [0] * 3")
            .replace("n = 15", "n = 9"))
    env = write_workspace(tmp_path, code=code, enumeration=DERIVED_ENUM)
    got = _review(env)
    assert got["checked"] is True, got
    assert got["verdict"] == ER.VERDICT_BAD, (got["verdict"], got.get("findings"))
    assert got["defect_step"] == 3, got["defect_step"]
    assert "127" in str(got["findings"]), got["findings"]


def test_e_an_overclaimed_search_space_power_is_still_defective(
        tmp_path: pathlib.Path) -> None:
    """负控：报告写 2^40，代码只有 2^36 ⇒ 仍判第 3 项（推导量不是放行口号）。"""
    code = ('import json\nN = 9\nSPACE = 2 ** 36\nTOTAL = 68719476736\n'
            'print("REPRO_RESULT: " + json.dumps({"result": "supports"}))\n')
    env = write_workspace(
        tmp_path, code=code,
        enumeration="枚举全部 2^40 = 1099511627776 个染色，无一遗漏；边界 n=9。")
    got = _review(env)
    assert got["checked"] is True, got
    assert got["verdict"] == ER.VERDICT_BAD, (got["verdict"], got.get("findings"))
    assert got["defect_step"] == 3, got["defect_step"]
    assert "1099511627776" in str(got["findings"]), got["findings"]


def test_f_a_local_import_is_followed_into_the_code_closure(
        tmp_path: pathlib.Path) -> None:
    """正控：包装脚本 `from helper_lib import run`，真数在 helper_lib.py ⇒ 成立。"""
    env = write_workspace(
        tmp_path, code="from helper_lib import run\n",
        enumeration="搜索空间 = 1547 个对象；枚举全部 2^36 个染色，无一遗漏；边界 n=9。",
        extra_files={"code/exp/helper_lib.py": "COUNT = 1547\n"})
    got = _review(env)
    assert got["checked"] is True, got
    assert got["verdict"] == ER.VERDICT_OK, (got["verdict"], got.get("findings"))
    assert len(got["program_files"]) == 2, got["program_files"]


def test_f_an_exec_patch_wrapper_is_followed_into_the_real_program(
        tmp_path: pathlib.Path) -> None:
    """正控：`exec(compile(... exp-000002.py ...))` 的包装脚本跟到真程序。"""
    wrapper = ('import os\n'
               'HERE = os.path.dirname(os.path.abspath(__file__))\n'
               'SRC = os.path.join(HERE, "exp-000002.py")\n'
               'with open(SRC, encoding="utf-8") as fh:\n'
               '    src = fh.read()\n'
               'exec(compile(src, SRC, "exec"), {"__name__": "__main__"})\n')
    env = write_workspace(
        tmp_path, code=wrapper,
        enumeration="搜索空间 = 1547 个对象；枚举全部 2^36 个染色，无一遗漏；边界 n=9。",
        extra_files={"code/exp/exp-000002.py": "COUNT = 1547\n"})
    got = _review(env)
    assert got["checked"] is True, got
    assert got["verdict"] == ER.VERDICT_OK, (got["verdict"], got.get("findings"))
    assert len(got["program_files"]) == 2, got["program_files"]


def test_g_a_missing_local_module_is_material_missing_at_check_one(
        tmp_path: pathlib.Path) -> None:
    """负控（真问题）：`from reglib import ...` 而 reglib 不在树里 ⇒ 第 1 项红。"""
    env = write_workspace(
        tmp_path, code="from reglib import run_case\n",
        enumeration="搜索空间 = 1547 个对象；枚举全部 2^36 个染色，无一遗漏；边界 n=9。")
    got = _review(env)
    assert got["checked"] is True, got
    assert got["verdict"] == ER.VERDICT_BAD, (got["verdict"], got.get("findings"))
    assert got["defect_step"] == 1, got["defect_step"]
    text = str(got["findings"])
    assert "reglib" in text and "材料缺失" in text, got["findings"]


def test_h_search_space_numbers_are_not_all_boundary_numbers() -> None:
    """口径：边界数字只取显式边界字段；`orientation_space` 这种推导值不当边界。"""
    space = {"n_max": 1000, "orientation_space": 4096, "cells": 24}
    assert ER._boundary_numbers(space) == ["1000"], ER._boundary_numbers(space)
    assert "4096" in ER._flat_numbers(space), ER._flat_numbers(space)
