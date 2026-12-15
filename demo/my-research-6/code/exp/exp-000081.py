#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''G15 合格定向判定（见证核 + 完备 DPLL 交叉核）。

图 G15：V = I ⊔ B，I = {i1..i7}，B = {x1,y1,...,x4,y4}；
E = I×B（56 条）∪ {x_j y_j : j=1..4}（4 条）。n=15，m=60，8-正则。

待判陈述 Q：存在边定向，使每个顶点都落在某个长度恰为 3 的有向圈（有向三角形）上。

两条独立的路：
 R1 见证路：按题面规则建图并核对不变量 → 逐边建立候选定向 → 全域枚举 C(15,3)=455
    个三元组判定三角形 → 逐三角形判是否被定向成有向 3-圈 → 逐顶点列出覆盖它的有向三角形。
 R2 求解路：把 Q 翻成 CNF（60 条边方向变量 + 每三角形 3 个辅助变量），用完备 DPLL
    （单元传播 + 二值分支回溯）判可满足性；若 SAT，把模型还原成逐边定向，再用与 CNF
    无关的 R1 核验器复核。
负控：两条已知不合法的定向必须被 R1 核验器拒绝（否则核验器不算通过）。
'''

import json
import sys
import time

T0 = time.time()


def fail(msg):
    sys.stderr.write('FAIL: ' + msg + '\n')
    sys.exit(2)


def emit(obj):
    sys.stdout.write('PROGRESS: ' + json.dumps(obj, ensure_ascii=False, sort_keys=True) + '\n')
    sys.stdout.flush()


I_V = ['i%d' % k for k in range(1, 8)]
B_V = []
for j in range(1, 5):
    B_V.append('x%d' % j)
    B_V.append('y%d' % j)
VERTICES = I_V + B_V
ORDER = {}
for k, v in enumerate(VERTICES):
    ORDER[v] = k
NV = len(VERTICES)
if NV != 15:
    fail('vertex count %d' % NV)


def ekey(u, v):
    if ORDER[u] < ORDER[v]:
        return (u, v)
    return (v, u)


EDGES = []
for i in I_V:
    for b in B_V:
        EDGES.append(ekey(i, b))
for j in range(1, 5):
    EDGES.append(ekey('x%d' % j, 'y%d' % j))
EDGES = sorted(set(EDGES), key=lambda e: (ORDER[e[0]], ORDER[e[1]]))
EDGE_INDEX = {}
for k, e in enumerate(EDGES):
    EDGE_INDEX[e] = k
ADJ = {}
for v in VERTICES:
    ADJ[v] = set()
for (u, v) in EDGES:
    ADJ[u].add(v)
    ADJ[v].add(u)

if len(EDGES) != 60:
    fail('edge count %d' % len(EDGES))
DEG = {}
for v in VERTICES:
    DEG[v] = len(ADJ[v])
if sorted(set(DEG.values())) != [8]:
    fail('degree set %r' % (sorted(set(DEG.values())),))
for a in range(len(I_V)):
    for b in range(a + 1, len(I_V)):
        if I_V[b] in ADJ[I_V[a]]:
            fail('I not independent: %s-%s' % (I_V[a], I_V[b]))
PAIR_EDGES = set()
for j in range(1, 5):
    PAIR_EDGES.add(ekey('x%d' % j, 'y%d' % j))
INDUCED_B = set()
for a in range(len(B_V)):
    for b in range(a + 1, len(B_V)):
        if B_V[b] in ADJ[B_V[a]]:
            INDUCED_B.add(ekey(B_V[a], B_V[b]))
if INDUCED_B != PAIR_EDGES:
    fail('B-induced edges %r differ from pairing edges' % (sorted(INDUCED_B),))
seen = set([VERTICES[0]])
stack = [VERTICES[0]]
while stack:
    u = stack.pop()
    for w in ADJ[u]:
        if w not in seen:
            seen.add(w)
            stack.append(w)
if len(seen) != 15:
    fail('not connected, reached %d' % len(seen))
emit({'stage': 'graph_built', 'n': NV, 'm': len(EDGES),
      'deg_set': sorted(set(DEG.values())), 'elapsed_s': round(time.time() - T0, 4)})

TRIPLES = 0
TRIANGLES = []
for a in range(NV):
    for b in range(a + 1, NV):
        for c in range(b + 1, NV):
            TRIPLES += 1
            u = VERTICES[a]
            v = VERTICES[b]
            w = VERTICES[c]
            if (v in ADJ[u]) and (w in ADJ[u]) and (w in ADJ[v]):
                TRIANGLES.append((u, v, w))
if TRIPLES != 455:
    fail('triple scan %d != 455' % TRIPLES)
if len(TRIANGLES) != 28:
    fail('triangle count %d != 28' % len(TRIANGLES))
EXPECTED = set()
for j in range(1, 5):
    for i in I_V:
        EXPECTED.add(tuple(sorted((i, 'x%d' % j, 'y%d' % j), key=lambda s: ORDER[s])))
if set(TRIANGLES) != EXPECTED:
    fail('triangle set differs from {i,x_j,y_j}')
emit({'stage': 'triangles_enumerated', 'triples_scanned': TRIPLES,
      'triangles': len(TRIANGLES), 'every_triangle_is_i_xj_yj': True,
      'elapsed_s': round(time.time() - T0, 4)})


def orientation_from_pairs(pairs_list, label):
    orient = {}
    for (u, v) in pairs_list:
        e = ekey(u, v)
        if e in orient:
            fail('%s: edge %r oriented twice' % (label, e))
        orient[e] = (e[0] == u)
    missing = set(EDGES) - set(orient)
    if missing:
        fail('%s: orientation not total, missing %r' % (label, sorted(missing)))
    return orient


def goes(orient, u, v):
    e = ekey(u, v)
    if e not in orient:
        fail('goes() on non-edge %r' % (e,))
    if e[0] == u:
        return orient[e]
    return not orient[e]


def is_directed_triangle(orient, tri):
    a = tri[0]
    b = tri[1]
    c = tri[2]
    r1 = goes(orient, a, b) and goes(orient, b, c) and goes(orient, c, a)
    r2 = goes(orient, a, c) and goes(orient, c, b) and goes(orient, b, a)
    return r1 or r2


def coverage(orient):
    directed = []
    cover = {}
    for tri in TRIANGLES:
        if is_directed_triangle(orient, tri):
            directed.append(tri)
            for v in tri:
                if v not in cover:
                    cover[v] = []
                cover[v].append(tri)
    return directed, cover


def cycle_str(orient, tri):
    a = tri[0]
    b = tri[1]
    c = tri[2]
    if goes(orient, a, b) and goes(orient, b, c) and goes(orient, c, a):
        return '%s->%s->%s->%s' % (a, b, c, a)
    return '%s->%s->%s->%s' % (a, c, b, a)


W_PAIRS = []
for i in I_V:
    for j in range(1, 5):
        W_PAIRS.append((i, 'x%d' % j))
        W_PAIRS.append(('y%d' % j, i))
for j in range(1, 5):
    W_PAIRS.append(('x%d' % j, 'y%d' % j))
if len(W_PAIRS) != 60:
    fail('witness list has %d entries' % len(W_PAIRS))
W = orientation_from_pairs(W_PAIRS, 'witness')
w_directed, w_cover = coverage(W)
missing_v = [v for v in VERTICES if v not in w_cover]
if missing_v:
    fail('witness leaves vertices uncovered: %r' % (missing_v,))
per_vertex = {}
for v in VERTICES:
    per_vertex[v] = {'n_directed_triangles': len(w_cover[v]),
                     'cycles': [cycle_str(W, t) for t in w_cover[v]]}

NC1 = []
for i in I_V:
    for b in B_V:
        NC1.append((b, i))
for j in range(1, 5):
    NC1.append(('x%d' % j, 'y%d' % j))
o1 = orientation_from_pairs(NC1, 'negative-control-1')
d1, c1 = coverage(o1)
NC2 = []
for (u, v) in W_PAIRS:
    if ekey(u, v) == ekey('x1', 'y1'):
        continue
    NC2.append((u, v))
NC2.append(('y1', 'x1'))
o2 = orientation_from_pairs(NC2, 'negative-control-2')
d2, c2 = coverage(o2)
if len(c1) >= 15:
    fail('negative control 1 was not rejected: covered %d' % len(c1))
if len(c2) >= 15:
    fail('negative control 2 was not rejected: covered %d' % len(c2))
emit({'stage': 'witness_and_negative_controls',
      'witness_directed_triangles': len(w_directed),
      'witness_covers_all_vertices': True,
      'nc1_covered': len(c1), 'nc2_covered': len(c2),
      'elapsed_s': round(time.time() - T0, 4)})


def build_cnf():
    nv = len(EDGES)
    clauses = []
    cov_lits = {}
    for v in VERTICES:
        cov_lits[v] = []
    for tri in TRIANGLES:
        a = tri[0]
        b = tri[1]
        c = tri[2]
        nv += 1
        cv = nv
        nv += 1
        u1 = nv
        nv += 1
        u2 = nv
        clauses.append([-cv, u1, u2])
        for (x, y) in ((a, b), (b, c), (c, a)):
            e = ekey(x, y)
            lit = (EDGE_INDEX[e] + 1) if e[0] == x else -(EDGE_INDEX[e] + 1)
            clauses.append([-u1, lit])
        for (x, y) in ((a, c), (c, b), (b, a)):
            e = ekey(x, y)
            lit = (EDGE_INDEX[e] + 1) if e[0] == x else -(EDGE_INDEX[e] + 1)
            clauses.append([-u2, lit])
        for v in tri:
            cov_lits[v].append(cv)
    for v in VERTICES:
        clauses.append(list(cov_lits[v]))
    return nv, clauses


def dpll_solve(nv, clauses):
    nodes = [0]

    def propagate(assign):
        changed = True
        while changed:
            changed = False
            for cl in clauses:
                sat = False
                nun = 0
                unit = 0
                for lit in cl:
                    var = abs(lit)
                    if var in assign:
                        if assign[var] == (lit > 0):
                            sat = True
                            break
                    else:
                        nun += 1
                        unit = lit
                if sat:
                    continue
                if nun == 0:
                    return False
                if nun == 1:
                    var = abs(unit)
                    val = unit > 0
                    if var in assign:
                        if assign[var] != val:
                            return False
                    else:
                        assign[var] = val
                        changed = True
        return True

    def satisfied(assign):
        for cl in clauses:
            ok = False
            for lit in cl:
                if (abs(lit) in assign) and (assign[abs(lit)] == (lit > 0)):
                    ok = True
                    break
            if not ok:
                return False
        return True

    def rec(assign):
        nodes[0] += 1
        if nodes[0] > 3000000:
            raise RuntimeError('dpll node cap')
        assign = dict(assign)
        if not propagate(assign):
            return None
        if satisfied(assign):
            return assign
        target = None
        for cl in clauses:
            ok = False
            for lit in cl:
                if (abs(lit) in assign) and (assign[abs(lit)] == (lit > 0)):
                    ok = True
                    break
            if ok:
                continue
            for lit in cl:
                if abs(lit) not in assign:
                    target = abs(lit)
                    break
            if target is not None:
                break
        if target is None:
            return None
        for val in (True, False):
            a2 = dict(assign)
            a2[target] = val
            r = rec(a2)
            if r is not None:
                return r
        return None

    res = rec({})
    return res, nodes[0]


cnf_vars, cnf_clauses = build_cnf()
model, cnf_nodes = dpll_solve(cnf_vars, cnf_clauses)
emit({'stage': 'dpll_done', 'sat': model is not None, 'nodes': cnf_nodes,
      'vars': cnf_vars, 'clauses': len(cnf_clauses),
      'elapsed_s': round(time.time() - T0, 4)})
if model is None:
    fail('DPLL reports UNSAT while an explicit witness was verified: routes disagree')
M = {}
for e in EDGES:
    var = EDGE_INDEX[e] + 1
    M[e] = bool(model.get(var, False))
m_directed, m_cover = coverage(M)
if len(m_cover) != 15:
    fail('DPLL model does not cover all vertices (%d)' % len(m_cover))

RESULT = {
    'result': 'supports',
    'bound': 'fixed graph G15: n=15, m=60, 8-regular; triangle side fully scanned C(15,3)=455',
    'strategy': 'explicit witness (uniform orientation: i->x_j, y_j->i, x_j->y_j) verified edge by edge + independent complete DPLL cross-check',
    'scaling': {'elapsed_s': round(time.time() - T0, 4),
                'triples_scanned': TRIPLES,
                'triangles': len(TRIANGLES),
                'directed_triangles_under_witness': len(w_directed),
                'directed_triangles_from_dpll_model': len(m_directed),
                'dpll_nodes': cnf_nodes, 'cnf_vars': cnf_vars,
                'cnf_clauses': len(cnf_clauses)},
    'witness_orientation': {'rule': 'all (i,j): i->x_j and y_j->i; all j: x_j->y_j',
                            'edges_oriented': len(W)},
    'per_vertex': per_vertex,
    'negative_controls': {'nc1_all_B_to_I_covered': len(c1),
                          'nc2_flip_pair_1_covered': len(c2)},
    'counterexample': None,
}
sys.stdout.write('REPRO_RESULT: ' + json.dumps(RESULT, ensure_ascii=False, sort_keys=True) + '\n')
sys.stdout.flush()
