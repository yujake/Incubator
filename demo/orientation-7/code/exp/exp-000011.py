"""e_15_9.py -- E driver: H2 boundary n=15,k=9 (d=3 on N: parity obstruction) (wraps h2lib.run_15_9)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import h2lib  # noqa: E402

h2lib.run_15_9()
