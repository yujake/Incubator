"""Entry script: PART 1 (main claim), n = 12, k = 8, 9, 10, 11 -- the cheap cells.

k=7 on n=12 (the middle-band cell, complement degree 4) is run separately as exp:000127;
this script closes the rest of n=12 so that the whole range n in {4,6,8,10,12} asked for by the
task is covered for this instance.

Claim under test: G connected, bridgeless, k-regular simple graph on n vertices, k > n/2,
nk even => p(G) = 3 (an orientation in which every vertex lies on a directed triangle).

Coverage: exhaustive over isomorphism classes of k-regular graphs on 12 vertices, realised as
complete generation of the (n-1-k)-regular complement (degrees d = 3, 2, 1, 0), then filtered to
connected AND bridgeless, then the exact p3 decision (triangle-covering DFS with edge-direction
consistency; never a 2^|E| brute force over orientations).

Every number the report may cite is printed by this program (selftest values, per-level candidate
and class counts, complement class count, hypothesis-graph count, p3_ok / p3_fail / p3_unknown).
"""
import sys

sys.path.insert(0, "code/exp")
import e_p3_driver as drv  # noqa: E402

if __name__ == "__main__":
    drv.run_part1([12], ks_filter={8, 9, 10, 11})
