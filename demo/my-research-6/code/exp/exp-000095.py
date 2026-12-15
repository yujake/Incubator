#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# E / Lemma B (B1)(B2)(B3)：中间带逐格有限搜索的驱动段（图构造与判定器在 e_b123_v3.py）
import json, time
exec(open('code/exp/e_b123_v3.py').read())
T1 = time.time()
print('PROGRESS: ' + json.dumps({'stage': 'cells', 'cells': [list(c) for c in cells()]}))
res = {'cells': [], 'controls': {}, 'g15': None}
ctrl = [0]


def b3a_control(a):
    trs = triangles(a)
    for t2 in trs:
        for t3 in trs:
            if t2 == t3: continue
            e2 = te(t2); e3 = te(t3)
            sh = [e for e in e2 if e in e3]
            if not sh: continue
            g = sh[0]
            f2 = [e for e in e2 if e != g][0]
            f3 = [e for e in e3 if e != g][0]
            if f3 in e2 or f2 in e3: continue
            ok, why = check_b123(a, [t2, t3], [f2, f3])
            return {'rejected': (not ok), 'why': why, 'shared_edge': list(g)}
    return None


deadline = T0 + 300
for (n, k) in cells():
    gs = family(n, k)
    st = {'n': n, 'k': k, 'graphs': len(gs), 'sat': None, 'sat_graph': None}
    t0 = time.time()
    for (a, lab) in gs:
        if time.time() > deadline:
            st['timeout'] = True; break
        w, trs = decide(a)
        if w is None: continue
        sel, F = w
        ok, why = check_b123(a, sel, F)
        ori = orient_ok(a, sel, F)
        if not (ok and ori):
            st['checker_fail'] = [why, ori]; continue
        st['sat'] = True; st['sat_graph'] = lab
        st['witness'] = {'ntri_in_graph': len(trs), 'tris': [list(t) for t in sel],
                         'F': [list(e) for e in F], 'checker': why, 'orient_ok': ori}
        if not ctrl[0]:
            ctrl[0] = 1
            f0 = sorted(F)[0]
            t2 = [t for t in sel if f0 in te(t)][0]
            g = [e for e in te(t2) if e != f0][0]
            res['controls'] = {'B2_drop_free': list(check_b123(a, sel, [e for e in F if e != f0])),
                               'B2_extra_free': list(check_b123(a, sel, sorted(F) + [g])),
                               'B3a_shared_nonfree': b3a_control(a)}
        break
    st['sec'] = round(time.time() - t0, 3)
    res['cells'].append(st)
    print('PROGRESS: ' + json.dumps(st))

ga = g15()
w15, trs15 = decide(ga)
st15 = {'n': 15, 'k': 8, 'ntri': len(trs15), 'sat': w15 is not None}
if w15:
    st15['checker'] = list(check_b123(ga, w15[0], w15[1]))
    st15['orient_ok'] = orient_ok(ga, w15[0], w15[1])
    st15['witness'] = {'tris': [list(t) for t in w15[0]], 'F': [list(e) for e in w15[1]]}
res['g15'] = st15
print('PROGRESS: ' + json.dumps(st15))

nsat = sum(1 for c in res['cells'] if c.get('sat'))
allok = (nsat == len(res['cells'])) and w15 is not None and st15.get('orient_ok') is True \
    and st15.get('checker', ['', ''])[0] is True
print('REPRO_RESULT: ' + json.dumps({
    'result': 'supports' if allok else 'inconclusive',
    'bound': 'n<=16, n/2<k<ceil(2n/3), nk even, k>=3 -> ' + str(len(res['cells'])) + ' cells',
    'strategy': 'explicit graph families (circulant / independent-set-paired IB / seeded random k-regular, WL-1 dedup) + per-graph complete DFS over covering triangle families with free-edge choices',
    'cells_total': len(res['cells']), 'cells_sat': nsat,
    'g15_sat': (w15 is not None), 'controls': res['controls'],
    'sec': round(time.time() - T1, 3),
    'cells_detail': res['cells'], 'g15': st15}))
