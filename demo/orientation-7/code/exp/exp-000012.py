"""e_15_8_v2.py -- E driver: H2(15,8) boundary test with the claim stated in the
direction the script actually decides (wraps h2lib.run_15_8).

Claim under test: for every 8-vertex 1-regular simple graph N (a perfect
matching), the H2(15,8) graph G (V={v} u N u R, |N|=8, |R|=6 independent,
v~N complete, N-R complete bipartite, v not adjacent to R) has a K_3-factor.
The script decides this over all isomorphism classes of N (exactly 1 class)
by complete exact-cover backtracking and reports result=refutes with the
explicit counterexample.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import h2lib  # noqa: E402

h2lib.run_15_8()
