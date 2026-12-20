"""e_12_8.py -- E driver: H2 boundary n=12,k=8 (d=4 on N, |R|=3) (wraps h2lib.run_12_8)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import h2lib  # noqa: E402

h2lib.run_12_8()
