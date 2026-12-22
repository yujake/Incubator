'''exp-000029.py -- E small-n exhaustive checks v3 (fixes exp:000028 class dedupe).

v2 (exp:000028) deduped the 2-switch BFS by etsolve.canonical, which split
some isomorphism classes (12 classes for (8,3) instead of 6; 36 for (9,4)
instead of 16). v3 dedupes with the exact backtracking isomorphism test
etrun.iso and cross-checks the class counts against known values.

(1) n=3..8 and n=9: all iso classes of n-vertex simple k-regular graphs,
    k in K_n = {k: 2<=k<=n-1, nk even}; filter connected & bridgeless;
    decide weak (c_D(v)>=1 all v) and strong (c_D(v)=1 all v) orientation by
    exact witness search (each witness verified by recomputing c_D).
(2) T_weak(n) (stmt:000024), K_min^weak(n) (stmt:000026), T_strong(n)
    (stmt:000027, 3|n), K_min^strong(n) (stmt:000012).
(3) 3 not divide n degeneracy (stmt:000023 (2)): all oriented simple graphs
    on 4, 5 vertices (3^6, 3^10 states) plus all enumerated regular graphs.
Prints PROGRESS lines and one REPRO_RESULT line.
'''

import json
import os
import sys
import time
from itertools import product

d = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, d)
import ethr
import etsolve
import etrun

KNOWN = {(6, 3): 2, (7, 4): 2, (8, 3): 6, (8, 4): 6, (8, 5): 3, (9, 4): 16}


def K_of(n):
    return [k for k in range(2, n) if (n * k) % 2 == 0]


def analyse(n, k, brute_limit=16):
    t0 = time.time()
    cls = etrun.classes_bfs(n, k)
    ncb = nw = ns = bf = bad = 0
    for g in cls:
        if not ethr.is_connected(g):
            continue
        if not ethr.is_bridgeless(g):
            continue
        ncb += 1
        w = etsolve.weak_witness(g) is not None
        s = etsolve.strong_witness(g) is not None
        nw += int(w)
        ns += int(s)
        if len(ethr.edges_of(g)) <= brute_limit:
            bw, bs = etrun.brute(g)
            bf += 1
            if bw != w or bs != s:
                bad += 1
    r = {'n': n, 'k': k, 'classes': len(cls), 'connected_bridgeless': ncb,
         'with_weak': nw, 'with_strong': ns, 'brute_checked': bf,
         'brute_mismatch': bad, 'elapsed_sec': round(time.time() - t0, 2)}
    if (n, k) in KNOWN:
        r['known_classes'] = KNOWN[(n, k)]
        r['classes_match_known'] = (len(cls) == KNOWN[(n, k)])
    return r


def sat_set(cnt, ks, key):
    out = []
    for t in ks:
        a = all(cnt[k][key] == cnt[k]['connected_bridgeless'] for k in ks if k > t)
        b = all(cnt[k][key] < cnt[k]['connected_bridgeless'] for k in ks if k <= t)
        if a and b:
            out.append(t)
    return out


def kmin(cnt, ks, key):
    for k in ks:
        if cnt[k][key] >= 1 and all(cnt[kp][key] >= 1 for kp in ks if kp >= k):
            return k
    return None


def degen_check(n):
    pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
    tris = [(x, y, z) for x in range(n) for y in range(x + 1, n) for z in range(y + 1, n)]
    total = 0
    allone = 0
    for st in product((0, 1, 2), repeat=len(pairs)):
        total += 1
        arc = set()
        for idx, s in enumerate(st):
            if s == 1:
                arc.add((pairs[idx][0], pairs[idx][1]))
            elif s == 2:
                arc.add((pairs[idx][1], pairs[idx][0]))
        cnt = [0] * n
        for (x, y, z) in tris:
            if ((x, y) in arc and (y, z) in arc and (z, x) in arc) or ((x, z) in arc and (z, y) in arc and (y, x) in arc):
                cnt[x] += 1
                cnt[y] += 1
                cnt[z] += 1
        if all(c == 1 for c in cnt):
            allone += 1
    return {'n': n, 'states': total, 'all_c_eq_1': allone}


def main():
    t0 = time.time()
    recs = []
    for n in [3, 4, 5, 6, 7, 8, 9]:
        for k in K_of(n):
            r = analyse(n, k)
            recs.append(r)
            print('PROGRESS: ' + json.dumps(r), flush=True)

    by_n = {}
    for r in recs:
        by_n.setdefault(r['n'], {})[r['k']] = r

    checks = []
    for n in sorted(by_n):
        ks = sorted(by_n[n])
        cnt = by_n[n]
        sw = sat_set(cnt, ks, 'with_weak')
        ss = sat_set(cnt, ks, 'with_strong')
        kw = kmin(cnt, ks, 'with_weak')
        ksg = kmin(cnt, ks, 'with_strong')
        exp_tw = None if n == 3 else max([k for k in ks if 2 * k <= n])
        exp_kw = 2 if n == 3 else (3 if n % 2 == 0 else 4)
        row = {'n': n, 'K_n': ks, 'sat_T_weak': sw, 'exp_T_weak': exp_tw,
               'kmin_weak': kw, 'exp_kmin_weak': exp_kw,
               'sat_T_strong': ss, 'kmin_strong': ksg}
        if n % 3 == 0:
            exp_ts = None if n == 3 else max([k for k in ks if 3 * k < 2 * n])
            exp_ks = 2 if n == 3 else (3 if n % 6 == 0 else 4)
            row['exp_T_strong'] = exp_ts
            row['exp_kmin_strong'] = exp_ks
            row['match_strong'] = (ss == ([exp_ts] if exp_ts is not None else [])) and (ksg == exp_ks)
        row['match_weak'] = (sw == ([exp_tw] if exp_tw is not None else [])) and (kw == exp_kw)
        checks.append(row)
        print('PROGRESS: ' + json.dumps(dict(row, phase='check')), flush=True)

    deg = []
    for n in (4, 5, 3):
        dg = degen_check(n)
        dg['phase'] = 'degen'
        deg.append(dg)
        print('PROGRESS: ' + json.dumps(dg), flush=True)

    fails = []
    for c in checks:
        if c['n'] <= 8 and not c.get('match_weak'):
            fails.append({'n': c['n'], 'which': 'T_weak_or_Kmin_weak'})
        if c['n'] in (6, 9) and not c.get('match_strong', True):
            fails.append({'n': c['n'], 'which': 'T_strong_or_Kmin_strong'})
    for dg in deg:
        if dg['n'] != 3 and dg['all_c_eq_1'] != 0:
            fails.append({'n': dg['n'], 'which': 'degen_all_c_eq_1', 'count': dg['all_c_eq_1']})
    for r in recs:
        if r['brute_mismatch']:
            fails.append({'n': r['n'], 'k': r['k'], 'which': 'brute_mismatch', 'count': r['brute_mismatch']})
        if r.get('classes_match_known') is False:
            fails.append({'n': r['n'], 'k': r['k'], 'which': 'class_count', 'got': r['classes'], 'known': r['known_classes']})
        if r['n'] % 3 != 0 and r['with_strong'] != 0:
            fails.append({'n': r['n'], 'k': r['k'], 'which': 'strong_exists_when_3_not_divide_n'})

    ok = not fails
    out = {'result': 'supports' if ok else 'refutes',
           'bound': {'n_full': [3, 4, 5, 6, 7, 8], 'n_partial': [9], 'degen_n': [4, 5]},
           'strategy': 'iso-class enumeration (2-switch BFS + exact backtracking iso test, complement symmetry n-1-k) + exact witness search for weak/strong triangle orientation + brute force over all 3^C(n,2) oriented graphs for n=4,5',
           'scaling': [{'n': r['n'], 'k': r['k'], 'classes': r['classes'], 'sec': r['elapsed_sec']} for r in recs],
           'records': recs, 'checks': checks, 'degen': deg,
           'fails': fails, 'elapsed_sec': round(time.time() - t0, 2)}
    if fails:
        out['counterexample'] = fails[0]
    print('REPRO_RESULT: ' + json.dumps(out), flush=True)


if __name__ == '__main__':
    main()
