"""Entry script: PART 1 (main claim), n=12, k=7 only -- the most expensive cell.

k=7 on n=12 means the complement is 4-regular on 12 vertices: this is the widest search space
in the whole task (the middle band n/2 < k < 2n/3 the task asks about).  Run alone so its cost
is measured on its own and cannot drag the cheap cells (k=8..11) down with it.

Claim under test: G connected, bridgeless, k-regular simple graph on n vertices, k > n/2,
nk even => p(G) = 3 (an orientation in which every vertex lies on a directed triangle).
Coverage: exhaustive over isomorphism classes of 7-regular graphs on 12 vertices (complete
generation of the 4-regular complement, deduplicated up to isomorphism), filtered to
connected AND bridgeless.
"""
import sys

sys.path.insert(0, "code/exp")
import e_p3_driver as drv   # noqa: E402

drv.run_part1([12], time_limit=0.0, ks_filter={7})
