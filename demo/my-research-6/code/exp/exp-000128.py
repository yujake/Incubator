"""Entry script: PART 2 -- auxiliary claim under test.

AUX: if every vertex of G lies in a triangle, then p(G) = 3
     (i.e. there is an orientation of G in which every vertex lies on a directed triangle).

This is the auxiliary statement the main line wants to lean on; if it is false the load-bearing
tool has to be replaced, so the point of this run is a *biased* search for a counterexample:
graphs where every vertex sits in a triangle but the triangles are forced to conflict.

Families actually searched (every number cited is printed by the program itself):
  (a) ALL labelled graphs on 3..7 vertices in which every vertex lies in a triangle
      (exhaustive: superset of the isomorphism classes, so no class is missed);
  (b) ALL graphs on 3..10 vertices that can be built by gluing triangles along edges,
      up to isomorphism (exhaustive within that family; every vertex of such a graph lies in a
      triangle by construction);
  (c) random G(n,p) on n = 8,9,10 filtered to "every vertex in a triangle" (biased sampling);
  (d) random unions of k random triangles covering all vertices (biased towards conflicting
      triangle sharing -- the family the task asks about).

Decision procedure for p(G)=3 is exact: DFS over (triangle, cyclic orientation) pairs with
edge-direction consistency; unsat means the search tree was exhausted.  A node budget that is
hit is reported as undecided (never as a decision).

Prints PROGRESS per family/n and one final REPRO_RESULT line.
"""
import sys

sys.path.insert(0, "code/exp")
import e_p3_driver as drv  # noqa: E402

if __name__ == "__main__":
    drv.run_part2(nmax_glue=10, labelled_max=7, rand_ns=(8, 9, 10),
                  rand_trials=400, hyper_trials=3000)
