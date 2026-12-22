'''exp-000030.py -- exact strong-triangle-orientation decision for n=9, k=4.

Fix for the gap in exp:000029: strong_witness() only tried part-order
orientations of the cross edges, so a None was not a proof of non-existence.
Here: enumerate every K3-factor, every cyclic orientation of its triangles,
and every orientation of the remaining (cross) edges; accept iff c_D(v)=1
for all v. Exact, verified by recomputing c_D from scratch.

Only pairs with #cross_edges <= 12 are run (n=3,6 and n=9,k=4); others skipped.
Prints PROGRESS lines and one REPRO_RESULT line.
'''

import json
import os
import sys
import time
import itertools

d = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, d)
import ethr
import etsolve
import etrun


def K_of(n):
    return [k for k in range(2, n) if (n * k) % 2 == 0]


def exact_strong(g, max_rest=12):
    n = len(g)
    if n % 3:
        return False, 'n_mod_3'
    tris = ethr.triangles(g)
    edges = ethr.edges_of(g)
    eidx = {e: i for i, e in enumerate(edges)}
    facs = etsolve.k3_factors(n, tris)
    if not facs:
        return False, 'no_k3_factor'
    for fac in facs:
        ft = [tris[i] for i in fac]
        fe = set()
        for (a, b, c) in ft:
            fe.add((a, b)); fe.add((b, c)); fe.add((a, c))
        rest = [e for e in edges if e not in fe]
        if len(rest) > max_rest:
            return None, 'rest_too_big:%d' % len(rest)
        for ch in itertools.product((0, 1), repeat=len(ft)):
            base = {}
            for j, t in enumerate(ft):
                for (x, y) in etsolve._arcs(t)[ch[j]]:
                    base[eidx[(min(x, y), max(x, y))]] = 1 if x < y else 0
            for bits in itertools.product((0, 1), repeat=len(rest)):
                o = [0] * len(edges)
                for i, v in base.items():
                    o[i] = v
                for k, e in enumerate(rest):
                    o[eidx[e]] = bits[k]
                if all(c == 1 for c in etsolve.counts(g, edges, o)):
                    return True, 'witness'
    return False, 'no_factor_works'


def analyse(n, k):
    t0 = time.time()
    cls = etrun.classes_bfs(n, k)
    ncb = nex = nw_old = skip = 0
    for g in cls:
        if not ethr.is_connected(g) or not ethr.is_bridgeless(g):
            continue
        ncb += 1
        ex, why = exact_strong(g)
        if ex is True:
            nex += 1
        elif ex is None:
            skip += 1
        if etsolve.strong_witness(g) is not None:
            nw_old += 1
    return {'n': n, 'k': k, 'classes': len(cls), 'connected_bridgeless': ncb,
            'exact_with_strong': nex, 'skipped': skip,
            'witness_with_strong_exp29': nw_old,
            'elapsed_sec': round(time.time() - t0, 2)}


def main():
    t0 = time.time()
    recs = []
    for n in (3, 6, 9):
        for k in K_of(n):
            r = analyse(n, k)
            recs.append(r)
            print('PROGRESS: ' + json.dumps(r), flush=True)
    by = {(r['n'], r['k']): r for r in recs}
    r94 = by.get((9, 4))
    r63 = by.get((6, 3))
    ok = (r94 is not None and r94['exact_with_strong'] == 8 and r94['skipped'] == 0)
    ok = ok and (r63 is not None and r63['exact_with_strong'] == 1)
    ok = ok and by[(3, 2)]['exact_with_strong'] == 1
    out = {'result': 'supports' if ok else 'refutes',
           'bound': {'pairs': [[3, 2], [6, 3], [6, 4], [6, 5], [9, 2], [9, 4], [9, 6], [9, 8]]},
           'strategy': 'K3-factor + cyclic options + full enumeration of cross-edge orientations (exact)',
           'scaling': [{'n': r['n'], 'k': r['k'], 'classes': r['classes'],
                        'sec': r['elapsed_sec']} for r in recs],
           'records': recs, 'elapsed_sec': round(time.time() - t0, 2)}
    if not ok:
        out['counterexample'] = {'record': r94 or r63 or recs[0]}
    print('REPRO_RESULT: ' + json.dumps(out), flush=True)


if __name__ == '__main__':
    main()
