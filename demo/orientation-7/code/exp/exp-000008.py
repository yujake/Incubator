"""e_h1.py -- E driver: verify the H1(12,7) counterexample graph (wraps h2lib.run_h1)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import h2lib  # noqa: E402

h2lib.run_h1()
