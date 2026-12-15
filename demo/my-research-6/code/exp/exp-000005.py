#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""冒烟：固定参数跑 tt_main（n<=6，每 (n,k) 预算 60s），先确认组件与主循环能跑通。"""
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "code", "exp"))
sys.argv = ["tt_main.py", "6", "60"]
import tt_main  # noqa: E402

tt_main.main()
