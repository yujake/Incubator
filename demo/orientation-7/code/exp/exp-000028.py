'''exp-000028.py -- E small-n exhaustive checks (v2; fixed degeneracy domain).

(1) n=3..8, and n=9 for the 3|n claims: all iso classes of n-vertex simple
    k-regular graphs (k in K_n = {k: 2<=k<=n-1, nk even}), filter connected
    and bridgeless, decide weak (c_D(v)>=1 all v) and strong (c_D(v)=1 all v)
    triangle orientation existence by exact witness search with verification.
(2) T_weak(n) (stmt:000024), K_min^weak(n) (stmt:000026), T_strong(n)
    (stmt:000027) for 3|n, K_min^strong(n) (stmt:000012).
(3) 3 not divide n degeneracy (stmt:000023 (2)): all graphs and all
    orientations on n=4,5 (3^6=729, 3^10=59049 states). n=3 is a sanity case
    (3|3): cyclic K_3 has c_D(v)=1 for all v.
Writes work/E/exp-000028-out.json; prints PROGRESS lines and one REPRO_RESULT.
'''
import json
import os
import sys
import time
from itertools import product

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ethr
import etsolve
import etrun


def K_of(n):
    return [k for k in range(2, n) if (n * k) % 2 == 0]


def classes(n, k):
    if k < 0 or k > n - 1 or (n * k) % 2:
        return []
    if k > n - 1 - k:
        return [etsolve.complement(g) for g in classes(n, n - 1 - k)]
    if k == 0:
        return [tuple([0] * n)]
    if k == 2:
        return etrun._cycle_classes(n)
    g0 = ethr.seed_graph(n, k)
    seen = {etsolve.canonical(g0): g0}
    reps = [g0]
    i = 0
    while i < len(reps):
        for h in ethr.switch_neighbors(reps[i]):
            c = etsolve.canonical(h)
            if c not in seen:
                seen[c] = h
                reps.append(h)
        i += 1
    return reps


def analyse(n, k):
    t0 = time.time()
    cls = classes(n, k)
    ncb = 0
    nw = 0
    ns = 0
    for g in cls:
        if not ethr.is_connected(g):
            continue
        if not ethr.is_bridgeless(g):
            continue
        ncb += 1
        if etsolve.weak_witness(g) is not None:
            nw += 1
        if etsolve.strong_witness(g) is not None:
            ns += 1
    return {'n': n, 'k': k, 'classes': len(cls), 'connected_bridgeless': ncb,
            'with_weak': nw, 'with_strong': ns,
            'elapsed_sec': round(time.time() - t0, 2)}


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
    tris = [(x, y, z) for x in range(n) for y in range(x + 1, n)
            for z in range(y + 1, n)]
    total = 0
    all_one = 0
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
            if ((x, y) in arc and (y, z) in arc and (z, x) in arc):
                cnt[x] += 1
                cnt[y] += 1
                cnt[z] += 1
            elif ((x, z) in arc and (z, y) in arc and (y, x) in arc):
                cnt[x] += 1
                cnt[y] += 1
                cnt[z] += 1
        if all(c == 1 for c in cnt):
            all_one += 1
    return {'n': n, 'states': total, 'all_c_eq_1': all_one}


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
        if n == 3:
            exp_tw = None
            exp_kw = 2
        else:
            exp_tw = max([k for k in ks if 2 * k <= n])
            exp_kw = 3 if n % 2 == 0 else 4
        row = {'n': n, 'K_n': ks, 'sat_T_weak': sw, 'exp_T_weak': exp_tw,
               'kmin_weak': kw, 'exp_kmin_weak': exp_kw,
               'sat_T_strong': ss, 'kmin_strong': ksg}
        row['match_weak'] = (sw == ([exp_tw] if exp_tw is not None else [])) and (kw == exp_kw)
        if n % 3 == 0:
            if n == 3:
                exp_ts = None
                exp_ks = 2
            else:
                exp_ts = max([k for k in ks if 3 * k < 2 * n])
                exp_ks = 3 if n % 6 == 0 else 4
            row['exp_T_strong'] = exp_ts
            row['exp_kmin_strong'] = exp_ks
            row['match_strong'] = (ss == ([exp_ts] if exp_ts is not None else [])) and (ksg == exp_ks)
        checks.append(row)
        print('PROGRESS: ' + json.dumps(dict(row, phase='check')), flush=True)

    degen = [degen_check(4), degen_check(5)]
    for dg in degen:
        print('PROGRESS: ' + json.dumps(dict(dg, phase='degen')), flush=True)
    sanity3 = degen_check(3)
    print('PROGRESS: ' + json.dumps(dict(sanity3, phase='sanity3')), flush=True)

    nondiv = [r for r in recs if r['n'] % 3 != 0]
    ok = True
    reasons = []
    for c in checks:
        if not c['match_weak']:
            ok = False
            reasons.append({'kind': 'weak_mismatch', 'n': c['n']})
        if not c.get('match_strong', True):
            ok = False
            reasons.append({'kind': 'strong_mismatch', 'n': c['n']})
    for dg in degen:
        if dg['all_c_eq_1'] != 0:
            ok = False
            reasons.append({'kind': 'degen_all_ones', 'n': dg['n']})
    if sanity3['all_c_eq_1'] <= 0:
        ok = False
        reasons.append({'kind': 'sanity3_no_strong_orientation', 'n': 3})
    for r in nondiv:
        if r['with_strong'] != 0:
            ok = False
            reasons.append({'kind': 'nondiv_has_strong', 'n': r['n'], 'k': r['k']})

    out = {'result': 'supports' if ok else 'refutes',
           'bound': {'n_full': [3, 4, 5, 6, 7, 8], 'n_partial': [9], 'degen_n': [4, 5]},
           'strategy': 'iso-class enumeration (2-switch BFS + individualization-refinement canonical form, complement symmetry n-1-k) + exact witness search for weak/strong triangle orientation + brute force over all 3^C(n,2) oriented graphs for n=4,5',
           'scaling': [{'n': r['n'], 'k': r['k'], 'classes': r['classes'],
                        'connected_bridgeless': r['connected_bridgeless'],
                        'sec': r['elapsed_sec']} for r in recs],
           'checks': checks, 'records': recs, 'degen': degen, 'sanity3': sanity3,
           'elapsed_sec': round(time.time() - t0, 2)}
    if not ok:
        out['counterexample'] = {'reasons': reasons[:5]}
    outp = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'work', 'E', 'exp-000028-out.json')
    try:
        os.makedirs(os.path.dirname(outp), exist_ok=True)
        with open(outp, 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False)
    except Exception as exc:
        print('OUTWRITE_FAILED: ' + str(exc), flush=True)
    print('REPRO_RESULT: ' + json.dumps(out), flush=True)


if __name__ == '__main__':
    main()
