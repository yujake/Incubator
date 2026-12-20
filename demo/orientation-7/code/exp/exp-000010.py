"""e_15_8.py -- E driver: H2 boundary n=15,k=8 (d=1 on N: perfect matching, |R|=6) (wraps h2lib.run_15_8)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import h2lib  # noqa: E402

h2lib.run_15_8()
