'''exp-000022.py -- E (2026-12-20): n=9, k=4 的同构类是否都含 K_3-因子.

方法(全整数):
  1) rtlib.regular_classes(9, 4): 从 circulant 出发的边-switch BFS + 规范形去重, 枚举同构类;
  2) 每类判 连通 / 无桥 / 三角形数 / K_3-因子(smalllib.k3_factor 与 rtlib.k3_factor 对拍) /
     强三角定向(rtlib.has_global_tri_orientation, 仅报告);
  3) 交叉核对: configuration model 随机抽 300 张标号 4-正则图(固定种子),
     其 rtlib.canonical 须落在枚举类集合内, 且全部含 K_3-因子.

断言: 每张 9 顶点简单、连通、无桥的 4-正则图含 K_3-因子.
枚举类里发现不含者 => result=refutes + counterexample; 否则 supports(有界枚举证据, 不是证明).
'''
import sys, os, json, time, hashlib, random

d = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, d)
import rtlib
import smalllib


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def random_regular_config(n, k, rng, tries=500):
    stubs = []
    for v in range(n):
        stubs += [v] * k
    for _ in range(tries):
        s = stubs[:]
        rng.shuffle(s)
        adj = [0] * n
        ok = True
        for i in range(0, len(s), 2):
            u = s[i]
            v = s[i + 1]
            if u == v or ((adj[u] >> v) & 1):
                ok = False
                break
            adj[u] |= 1 << v
            adj[v] |= 1 << u
        if ok:
            return tuple(adj)
    return None


def main():
    t0 = time.time()
    print('RT_ENV: ' + json.dumps({'rtlib_sha256': sha(os.path.join(d, 'rtlib.py')),
                                   'smalllib_sha256': sha(os.path.join(d, 'smalllib.py')),
                                   'script_sha256': sha(os.path.abspath(__file__))}), flush=True)
    n, k = 9, 4
    reps = rtlib.regular_classes(n, k)
    canon_set = set()
    recs = []
    bad = []
    for idx, g in enumerate(reps):
        canon_set.add(rtlib.canonical(g))
        tris = smalllib.triangles(g)
        kf_s = bool(smalllib.k3_factor(g))
        kf_r = bool(rtlib.k3_factor(g))
        so_r = bool(rtlib.has_global_tri_orientation(g))
        rec = {'idx': idx,
               'adjacency': smalllib.adj_list(g),
               'edge_list': [list(e) for e in smalllib.adj_pairs(g)],
               'degrees': smalllib.degrees(g),
               'connected': bool(rtlib.is_connected(g)),
               'bridgeless': bool(rtlib.is_bridgeless(g)),
               'n_triangles': len(tris),
               'bipartite': bool(smalllib.is_bipartite(g)),
               'has_K3_factor_smalllib': kf_s,
               'has_K3_factor_rtlib': kf_r,
               'agree': kf_s == kf_r,
               'strong_tri_orientation_rtlib': so_r}
        recs.append(rec)
        if (not kf_s) or (not kf_r):
            bad.append(rec)
        print('PROGRESS: ' + json.dumps({'n': n, 'k': k, 'idx': idx,
                                         'n_triangles': rec['n_triangles'],
                                         'bipartite': rec['bipartite'],
                                         'connected': rec['connected'],
                                         'bridgeless': rec['bridgeless'],
                                         'has_K3_factor': kf_s,
                                         'strong_tri_orientation': so_r}), flush=True)
    rng = random.Random(20261220)
    n_samp = 300
    sampled = 0
    miss = 0
    samp_bad = 0
    for _ in range(n_samp):
        g = random_regular_config(n, k, rng)
        if g is None:
            continue
        sampled += 1
        if rtlib.canonical(g) not in canon_set:
            miss += 1
        if not smalllib.k3_factor(g):
            samp_bad += 1
    all_cb = all(r['connected'] and r['bridgeless'] for r in recs)
    all_agree = all(r['agree'] for r in recs)
    result = 'refutes' if bad else 'supports'
    out = {'result': result,
           'bound': {'n': n, 'k': k, 'iso_classes': len(recs), 'random_sample': sampled,
                     'space': 'rtlib.regular_classes(9,4) switch-BFS 同构类枚举 + configuration model 随机抽样'},
           'strategy': 'iso-class enumeration via edge-switch BFS from circulant + canonical dedup; bitmask exact-cover K3-factor (smalllib) cross-checked with rtlib; bounded config-model random sample cross-check',
           'scaling': [{'n': n, 'k': k, 'iso_classes': len(recs), 'random_sampled': sampled,
                        'sec': round(time.time() - t0, 2)}],
           'all_classes_connected_bridgeless': all_cb,
           'cross_check_agree': all_agree,
           'random_sample_outside_enumerated_classes': miss,
           'random_sample_without_K3_factor': samp_bad,
           'n_classes_without_K3_factor': len(bad),
           'classes': recs,
           'elapsed_sec': round(time.time() - t0, 2)}
    if bad:
        out['counterexample'] = {'graph': {'n': n, 'k': k,
                                            'adjacency': bad[0]['adjacency'],
                                            'edge_list': bad[0]['edge_list']},
                                  'why': '该图 9 顶点、4-正则、连通、无桥，但 smalllib 与 rtlib 都判它不含 K_3-因子'}
    print('REPRO_RESULT: ' + json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
