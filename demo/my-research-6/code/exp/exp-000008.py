#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""入口：n=4..10 全量（每 (n,k) 预算 60s，总预算 600s）。"""
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "code", "exp"))
sys.argv = ["tt_run2.py", "10", "60", "600"]
import tt_run2  # noqa: E402

tt_run2.main()
