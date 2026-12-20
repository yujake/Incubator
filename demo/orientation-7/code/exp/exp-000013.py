"""e_15_10.py -- E driver: H2 boundary n=15,k=10 (d=5 on N, |R|=4) (wraps h2lib.run_15_10)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import h2lib  # noqa: E402

h2lib.run_15_10()
