#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全量入口：n=4..12（每 (n,k) 预算 240s），跑 T(n,k) 真值表。"""
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "code", "exp"))
sys.argv = ["tt_main.py", "12", "240"]
import tt_main  # noqa: E402

tt_main.main()
