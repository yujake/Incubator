#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""H* 约束图底图穷举 v3 = exp-000036.py（v2）的单行修补版（E，纯 Python）

为什么有 v3：v2（实验 exp:000036，脚本 code/exp/exp-000036.py，sha fd9b9e655d014702）
在 dfs 的环检测里把 in_stack 当 dict 用 —— `elif in_stack.get(w, False):` ——
而它实际是 `in_stack = [False] * m`（list），于是 AttributeError，脚本 exit_code=1、
只跑到 (n,k)=(5,4)（traceback 见 out/exp-logs/exp-000036.log）。那一次按纪律记 inconclusive，
不能当任何正面结论。

v3 **不改算法、不改枚举、不改去重口径、不改读数定义**：只在载入 v2 源码时把这**一处**
字面量换成 list 下标访问，并断言替换恰好命中一次（命中 0 次或 ≥2 次就 abort，绝不
静默跑一份被改坏的程序）。搜索空间与 v2 一致：n=3..9 的全部可行 (n,k)。

输出协议（由被修补的 v2 主体产生）：每档 (n,k) 一行 PROGRESS，收尾一行 REPRO_RESULT。
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "exp-000036.py")
BAD = "elif in_stack.get(w, False):"
GOOD = "elif in_stack[w]:"

with open(SRC, encoding="utf-8") as fh:
    src = fh.read()

hits = src.count(BAD)
if hits != 1:
    print("REPRO_RESULT: {" + '"result": "inconclusive", "reason": "patch_site_not_unique", "hits": %d' % hits + "}", flush=True)
    sys.exit(2)

src = src.replace(BAD, GOOD)
if src.count(GOOD) < 1:
    print('REPRO_RESULT: {"result": "inconclusive", "reason": "patch_not_applied"}', flush=True)
    sys.exit(3)

print("# v3 = %s 的单行修补版：in_stack.get(w, False) -> in_stack[w]（命中 1 处）" % os.path.basename(SRC), flush=True)
exec(compile(src, SRC + "#v3-patched", "exec"), {"__name__": "__main__", "__file__": SRC})
