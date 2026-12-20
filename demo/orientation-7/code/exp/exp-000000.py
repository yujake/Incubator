"""run_reg_tri.py -- E 的实验：穷举 n 顶点 k-正则简单图（按同构去重），
筛出连通且无桥者，逐张图判定
  (a) 是否存在 K_3-因子（顶点不交三角形分解）
  (b) 是否直接存在全局三角定向（每顶点恰在一个有向 3-圈里）
并核对 H1（(a)⟺(b)，3∤n 时 (b) 永不存在）与 H2 候选反例 (n=12,k=7)。
同构去重：2-switch BFS 覆盖全部标号实现 + canonical() 规范形去重；
并用补图对称 n-1-k 降维。
stdout：每个 (n,k) 一行 PROGRESS + 末尾一行 REPRO_RESULT。
"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rtlib

_oc = rtlib.canonical
_ca = {}


def _cm(adj):
    r = _ca.get(adj)
    if r is None:
        r = _oc(adj)
        if len(_ca) > 400000:
            _ca.clear()
        _ca[adj] = r
    return r


rtlib.canonical = _cm

PAIRS = [(6, 2), (6, 3), (6, 4), (6, 5),
         (9, 2), (9, 4), (9, 6), (9, 8),
         (12, 2), (12, 3), (12, 7), (12, 8),
         (12, 9), (12, 10), (12, 11),
         (15, 12), (15, 14)]
# (12,4) 与 (12,7) 共用 4-正则补图枚举，只保留必需读数 (12,7)；
# (12,5)/(12,6)/(15,10) 的补图度 5/6/4 的类数估计过大、非必需读数
SKIPPED = [(12, 4), (12, 5), (12, 6), (15, 10)]


def adjlist(adj):
    n = len(adj)
    return [[j for j in range(n) if (adj[i] >> j) & 1] for i in range(n)]


def one(n, k):
    t0 = time.time()
    kk = min(k, n - 1 - k)
    base = rtlib.regular_classes(n, kk)
    if k > kk:
        graphs = [rtlib.complement(g) for g in base]
    else:
        graphs = list(base)
    tot = len(graphs)
    ncb = 0
    a_cnt = 0
    b_cnt = 0
    agree = 0
    dis = []
    for g in graphs:
        if not rtlib.is_connected(g):
            continue
        if not rtlib.is_bridgeless(g):
            continue
        ncb += 1
        a = bool(rtlib.k3_factor(g))
        b = bool(rtlib.has_global_tri_orientation(g))
        a_cnt += int(a)
        b_cnt += int(b)
        if a == b:
            agree += 1
        else:
            dis.append({'a': a, 'b': b, 'adj': adjlist(g)})
        if ncb % 200 == 0:
            print('PROGRESS: ' + json.dumps({
                'n': n, 'k': k, 'done_cb': ncb, 'total_classes': tot,
                'elapsed_sec': round(time.time() - t0, 1)}), flush=True)
    rec = {'n': n, 'k': k, 'total_classes': tot, 'connected_bridgeless': ncb,
           'has_K3_factor': a_cnt, 'has_global_tri_orientation': b_cnt,
           'agree': agree, 'disagree': len(dis),
           'state_a': ('all' if (ncb > 0 and a_cnt == ncb) else
                       ('none' if a_cnt == 0 else 'some')),
           'state_b': ('all' if (ncb > 0 and b_cnt == ncb) else
                       ('none' if b_cnt == 0 else 'some')),
           'elapsed_sec': round(time.time() - t0, 1)}
    return rec, dis


def h2_candidate():
    edges = []
    for i in range(7):
        edges.append((1 + i, 1 + (i + 1) % 7))
        edges.append((0, 1 + i))
        for j in range(4):
            edges.append((1 + i, 8 + j))
    return rtlib.adj_from_edges(12, edges)


def main():
    t_all = time.time()
    recs = []
    dis_all = []
    for (n, k) in PAIRS:
        rec, dis = one(n, k)
        recs.append(rec)
        dis_all.extend([dict(d, n=n, k=k) for d in dis])
        print('PROGRESS: ' + json.dumps(dict(rec, phase='done')), flush=True)
    cand = h2_candidate()
    ca = bool(rtlib.k3_factor(cand))
    cb = bool(rtlib.has_global_tri_orientation(cand))
    cand_rec = {'n': 12, 'k': 7,
                'class': 'v-C7-complete-bipartite-to-4-independent',
                'connected': bool(rtlib.is_connected(cand)),
                'bridgeless': bool(rtlib.is_bridgeless(cand)),
                'degrees': [bin(x).count('1') for x in cand],
                'has_K3_factor': ca,
                'has_global_tri_orientation': cb,
                'adjacency': adjlist(cand)}
    print('H2_CANDIDATE: ' + json.dumps(cand_rec), flush=True)
    all_agree = not dis_all
    no_b_nondiv = all(r['has_global_tri_orientation'] == 0
                      for r in recs if r['n'] % 3)
    result = 'supports' if (all_agree and no_b_nondiv) else 'refutes'
    out = {'result': result,
           'bound': {'n': [6, 9, 12, 15], 'pairs_run': len(PAIRS)},
           'strategy': 'iso-rejection: 2-switch BFS + canonical form; complement symmetry n-1-k',
           'scaling': [{'n': r['n'], 'k': r['k'],
                        'classes': r['total_classes'],
                        'sec': r['elapsed_sec']} for r in recs],
           'records': recs,
           'skipped_pairs': SKIPPED,
           'h2_candidate': cand_rec}
    if dis_all:
        out['counterexample'] = dis_all[0]
    elif not no_b_nondiv:
        out['counterexample'] = [r for r in recs
                                 if r['n'] % 3 and r['has_global_tri_orientation'] > 0][0]
    print('REPRO_RESULT: ' + json.dumps(out), flush=True)
    print('TOTAL_SEC: ' + str(round(time.time() - t_all, 1)), flush=True)


if __name__ == '__main__':
    main()
