"""Entry script: PART 1 (main claim), n = 14, k = 10, 11, 12, 13 -- optional extension.

Why only these k: on n = 14 the admissible range is k in {8,...,13} (nk always even, n/2 = 7).
The two middle-band cells are complements of a 5-regular (k=8) resp. 4-regular (k=9) graph on
14 vertices; the isomorphism-class counts there are ~8.05e5 resp. ~8.8e4 and the per-level
iso-dedupe in this generator cannot reach them in reasonable time, so they are NOT attempted.
k = 10, 11, 12, 13 mean complement degree d = 3, 2, 1, 0 and ARE covered exhaustively over
isomorphism classes.

Claim under test (bounded to the k set): G connected, bridgeless, k-regular simple graph on
14 vertices, k in {10,11,12,13}, nk even => p(G) = 3 (an orientation in which every vertex
lies on a directed triangle; simple graphs have no 1-/2-cycles, so p(G)=3 iff this holds).

Every number cited in the report is printed by this program itself (per (n,k): number of
isomorphism classes of the complement, number passing the connected+bridgeless filter,
p3_ok / p3_fail / p3_unknown, seconds).
"""
import sys

sys.path.insert(0, "code/exp")
import e_p3_driver as drv  # noqa: E402

if __name__ == "__main__":
    drv.run_part1([14], ks_filter={10, 11, 12, 13})
