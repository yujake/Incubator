"""Entry: cross check of the G_m family at m=2,3,4 -> (n,k) = (7,4),(11,6),(15,8).

Sanity check only: it compares the explicit orientation given in the task
(x_j -> y_j, i -> x_j, y_j -> i) with the independent exact decider.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import midband_lib as M

if __name__ == "__main__":
    raise SystemExit(M.run_family(ms=(2, 3, 4)))
