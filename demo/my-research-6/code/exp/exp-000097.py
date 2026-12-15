#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# E / Lemma B (B1)(B2)(B3) 中间带 n<=16 驱动段 v4。判定器与图构造在 e_b123_v3.py。
# 相对 exp:000096 的修：旧 B3 负控只选两个三角形，被拒的理由是 B1（覆盖不足）而不是 B3a，
# 属无效负控；本版负控从完整见证出发，只加一个「恰有 1 条 F 边、且含某条已选三角形非自由边」的三角形，
# 使 B2 仍通过、唯一可能的拒因是 B3a，并要求 why == B3a 才算负控通过。
import json, time
exec(open('code/exp/e_b123_v3.py').read())
T1 = time.time()
CL = cells()
print('PROGRESS: ' + json.dumps({'stage': 'start', 'cells': [list(c) for c in CL], 'v3_sha_note': 'judge file reloaded at runtime'}))
res = {'cells': [], 'controls': {}, 'g15': None}
neg = [0]


def try_ctrl(a, sel, F, trs):
    out = {}
    fs0 = sorted(F)[0]
    tt = [t for t in sel if fs0 in te(t)][0]
    g = [e for e in te(tt) if e != fs0][0]
    out['B2_drop_free'] = list(check_b123(a, sel, [e for e in F if e != fs0]))
    out['B2_extra_free'] = list(check_b123(a, sel, sorted(F) + [g]))
    if out['B2_drop_free'][0] or out['B2_extra_free'][0]:
        return None
    Fs = set(tuple(sorted(f)) for f in F)
    ss = set(tuple(s) for s in sel)
    for t in sel:
        for e in te(t):
            if e in Fs:
                continue
            for t2 in trs:
                if tuple(t2) in ss or e not in te(t2):
                    continue
                if sum(1 for x in te(t2) if x in Fs) != 1:
                    continue
                o2, w2 = check_b123(a, list(sel) + [tuple(t2)], list(F))
                if o2:
                    continue
                out['B3a_shared_nonfree_full_witness'] = {'rejected': True, 'why': w2, 'shared_nonfree_edge': list(e)}
                return out
    return None


for (n, k) in CL:
    gs = family(n, k)
    st = {'n': n, 'k': k, 'graphs': len(gs), 'sat': None, 'sat_graph': None}
    t0 = time.time()
    for (a, lab) in gs:
        w, trs = decide(a)
        if w is None:
            continue
        sel, F = w
        ok, why = check_b123(a, sel, F)
        ori = orient_ok(a, sel, F)
        if not (ok and ori):
            st['checker_fail'] = [why, ori]
            continue
        st['sat'] = True
        st['sat_graph'] = lab
        st['witness'] = {'tris': [list(t) for t in sel], 'F': [list(e) for e in F], 'ntri_in_graph': len(trs), 'checker': why, 'orient_ok': ori}
        if not neg[0]:
            ctl = try_ctrl(a, sel, F, trs)
            if ctl:
                res['controls'] = ctl
                neg[0] = 1
        break
    st['sec'] = round(time.time() - t0, 3)
    res['cells'].append(st)
    print('PROGRESS: ' + json.dumps(st))

ga = g15()
w15, t15 = decide(ga)
st15 = {'n': 15, 'k': 8, 'ntri': len(t15), 'sat': w15 is not None}
if w15:
    st15['checker'] = list(check_b123(ga, w15[0], w15[1]))
    st15['orient_ok'] = orient_ok(ga, w15[0], w15[1])
    st15['witness'] = {'tris': [list(t) for t in w15[0]], 'F': [list(e) for e in w15[1]]}
res['g15'] = st15
print('PROGRESS: ' + json.dumps(st15))

c = res['controls']
cok = True
for kk in ['B2_drop_free', 'B2_extra_free']:
    if not (isinstance(c.get(kk), list) and c[kk][0] is False):
        cok = False
b3 = c.get('B3a_shared_nonfree_full_witness')
if not (b3 and b3.get('rejected') is True and b3.get('why') == 'B3a'):
    cok = False
nsat = sum(1 for x in res['cells'] if x.get('sat'))
allok = (nsat == len(res['cells'])) and (w15 is not None) and st15.get('orient_ok') is True and st15.get('checker', [0])[0] is True and cok
print('REPRO_RESULT: ' + json.dumps({
    'result': 'supports' if allok else 'inconclusive',
    'bound': 'n<=16, n/2<k<ceil(2n/3), nk even, k>=3 -> ' + str(len(res['cells'])) + ' cells',
    'strategy': 'explicit families (circulant / IB / seeded random k-regular, WL-1 dedup) + per-graph complete DFS over covering triangle families with free-edge choices',
    'cells_total': len(res['cells']),
    'cells_sat': nsat,
    'controls': c,
    'controls_ok': cok,
    'g15_sat': (w15 is not None),
    'sec': round(time.time() - T1, 3),
    'cells_detail': res['cells'],
    'g15': st15}))
