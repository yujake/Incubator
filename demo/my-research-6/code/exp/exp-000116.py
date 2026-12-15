#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""(n,k)=(6,4) 的薄包装：调 reglib.run_case(6,4)。

补图度 d = n-1-k = 1 ⇒ 补图是完美匹配（15 个），取补图得全部 4-正则简单图，
再用 6! 置换的确切规范形 + VF2 精确同构判定去同构；筛连通/无桥后对每张图做
p(G)=3 的完备回溯判定（121 边=12 条 ⇒ 定向空间 2^12=4096，完备回溯枚举含
某未覆盖顶点的全部三角形循环定向，不漏解）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from reglib import run_case  # noqa: E402

if __name__ == "__main__":
    run_case(6, 4)
