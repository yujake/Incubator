#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""入口：n=4..12 全量（每 (n,k) 预算 150s，总预算 900s）；n<=10 已单独判完，这里覆盖 11、12。"""
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "code", "exp"))
sys.argv = ["tt_run2.py", "12", "150", "900"]
import tt_run2  # noqa: E402

tt_run2.main()
