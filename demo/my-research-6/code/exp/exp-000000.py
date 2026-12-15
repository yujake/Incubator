#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环境探测（不是数学断言）：本机可用的图生成器（nauty geng / genreg / plantri）
与 SAT 求解器（pysat / pycosat）以及 networkx 是否可用。
输出一份 JSON 诊断 + 一行 REPRO_RESULT（result=inconclusive，因为这不是数学断言）。
"""
import os
import sys
import json
import shutil
import platform
import subprocess

info = {}
info["python"] = sys.version.replace("\n", " ")
info["platform"] = platform.platform()
info["cwd"] = os.getcwd()

tools = {}
for name in ["geng", "nauty-geng", "genreg", "plantri", "dreadnaut",
             "multig", "labelg", "shortg", "python3", "python", "pip", "pip3"]:
    tools[name] = shutil.which(name)
info["which"] = tools

geng_test = None
exe = tools.get("geng") or tools.get("nauty-geng")
if exe:
    try:
        p = subprocess.run([exe, "-c", "-d2", "-D2", "7"],
                           capture_output=True, text=True, timeout=60)
        out = p.stdout.strip().splitlines()
        geng_test = {"exe": exe, "returncode": p.returncode,
                     "n_lines": len(out), "head": out[:5],
                     "stderr": p.stderr[:300]}
    except Exception as e:
        geng_test = {"exe": exe, "error": repr(e)}
info["geng_test"] = geng_test

mods = {}
for m in ["networkx", "pysat", "pycosat", "igraph", "sympy", "numpy", "pynauty"]:
    try:
        __import__(m)
        mods[m] = True
    except Exception:
        mods[m] = False
info["modules"] = mods

print(json.dumps(info, ensure_ascii=False, indent=1))
print("REPRO_RESULT: " + json.dumps({
    "result": "inconclusive",
    "bound": "environment probe only (no mathematical claim)",
    "strategy": "inspect interpreters / external graph generators / SAT libraries",
    "scaling": "n/a",
    "geng_available": bool(geng_test and geng_test.get("returncode") == 0),
    "geng_lines_for_2reg_on_7": (geng_test or {}).get("n_lines"),
    "modules": mods,
}, ensure_ascii=False))
