"""Entry script: PART 1 (main claim) on n = 10, all admissible k.

Claim under test: G connected, bridgeless, k-regular simple graph on n vertices, k > n/2,
nk even  =>  p(G) = 3 (orientation in which every vertex lies on a directed triangle).

n = 10: k in {6, 7, 8, 9} (n/2 = 5, nk always even).
Exhaustive over isomorphism classes: complete generation of the (n-1-k)-regular complement
(d = 3, 2, 1, 0), then filter to connected AND bridgeless, then exact p3 decision.
"""
import sys

sys.path.insert(0, "code/exp")
import e_p3_driver as drv   # noqa: E402

drv.run_part1([10], time_limit=900.0,
              expected_counts={(10, 3): 19 + 2,     # 3-regular on 10: 19 connected + 2 disconnected
                               (10, 2): 5,          # 2-regular on 10: partitions of 10 with parts >= 3
                               (10, 1): 1,
                               (10, 0): 1})
