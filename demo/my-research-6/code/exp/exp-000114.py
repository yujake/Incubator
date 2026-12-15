"""Entry script: PART 1 (main claim) on the small sizes n = 4, 6, 8.

Claim under test (see e_p3_driver): G connected, bridgeless, k-regular simple graph on n
vertices, k > n/2, nk even  =>  p(G) = 3 (an orientation exists in which every vertex lies on a
directed triangle; simple graphs have no 1-/2-cycles, so p(G)=3 iff this holds).

Exhaustive over isomorphism classes of k-regular graphs on n vertices: we generate the
(n-1-k)-regular complement completely (orderly generation, every level deduplicated up to
isomorphism), then filter to connected AND bridgeless.

Run by verify.run_experiment; prints PROGRESS lines and exactly one REPRO_RESULT line.
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import e_p3_driver as drv  # noqa: E402

if __name__ == "__main__":
    drv.run_part1([4, 6, 8], time_limit=0.0)
