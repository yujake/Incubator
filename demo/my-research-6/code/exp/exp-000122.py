"""Entry: mid band case (n,k) = (10,7).  Imports midband_lib and runs one case."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import midband_lib as M

if __name__ == "__main__":
    raise SystemExit(M.run_case(10, 7, deadline_sec=900.0))
