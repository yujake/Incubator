"""exp-000023.py -- E (2026-12-20): n=12, k=7 的有界随机搜索 + 显式构造，找不含 K_3-因子的反例。

被检验的断言：设 G 为 12 顶点简单、连通、无桥的 7-正则图。则 G 含 K_3-因子。
（k=7 < 2n/3 = 8，按 stmt:000001 应存在反例。）

方法（全整数）：
  1) 显式构造：H2 候选图（0 连 1..7；1..7 成 7-圈；1..7 各连 8..11），
     核 7-正则 / 连通 / 无桥 / K_3-因子（smalllib 与 rtlib 对拍）/ 强三角定向；
  2) 有界随机搜索：configuration model 随机 7-正则图（固定种子 20261220），
     抽样 N_TARGET 张合法简单图，筛连通无桥，再判 K_3-因子；
     记 search_bound（尝试数、合法数、连通无桥数、无 K_3-因子数）。

找到 => result=refutes + 非空 counterexample；找不到 => result=inconclusive（有界搜索未找到，不是不存在）。
"""
import sys, os, json, time, hashlib, random

d = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, d)
import rtlib
import smalllib


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def random_regular_config(n, k, rng, tries=200):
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


def h2_candidate():
    n = 12
    edges = []
    for i in range(7):
        edges.append((1 + i, 1 + (i + 1) % 7))
        edges.append((0, 1 + i))
        for j in range(4):
            edges.append((1 + i, 8 + j))
    return smalllib.adj_from_edges(n, edges)


def describe(g):
    return {
        'adjacency': smalllib.adj_list(g),
        'edge_list': [list(e) for e in smalllib.adj_pairs(g)],
        'degrees': smalllib.degrees(g),
        'connected': bool(rtlib.is_connected(g)),
        'bridgeless': bool(rtlib.is_bridgeless(g)),
        'n_triangles': len(smalllib.triangles(g)),
        'has_K3_factor_smalllib': bool(smalllib.k3_factor(g)),
        'has_K3_factor_rtlib': bool(rtlib.k3_factor(g)),
        'strong_tri_orientation_rtlib': bool(rtlib.has_global_tri_orientation(g)),
    }


def main():
    t0 = time.time()
    print('RT_ENV: ' + json.dumps({'rtlib_sha256': sha(os.path.join(d, 'rtlib.py')),
                                   'smalllib_sha256': sha(os.path.join(d, 'smalllib.py')),
                                   'script_sha256': sha(os.path.abspath(__file__))}), flush=True)
    n, k = 12, 7
    h2 = h2_candidate()
    rec_h2 = describe(h2)
    h2_is_ce = (rec_h2['degrees'] == [k] * n and rec_h2['connected'] and rec_h2['bridgeless']
                and (not rec_h2['has_K3_factor_smalllib']) and (not rec_h2['has_K3_factor_rtlib']))
    print('PROGRESS: ' + json.dumps({'n': n, 'k': k, 'phase': 'explicit_h2_construction',
                                     'degrees_ok': rec_h2['degrees'] == [k] * n,
                                     'connected': rec_h2['connected'],
                                     'bridgeless': rec_h2['bridgeless'],
                                     'n_triangles': rec_h2['n_triangles'],
                                     'has_K3_factor': rec_h2['has_K3_factor_smalllib'],
                                     'is_counterexample': h2_is_ce}), flush=True)

    rng = random.Random(20261220)
    N_TARGET = 400
    MAX_TRIES = 40000
    attempts = 0
    valid = 0
    cb_valid = 0
    no_k3 = 0
    first_random_ce = None
    while valid < N_TARGET and attempts < MAX_TRIES:
        g = random_regular_config(n, k, rng)
        attempts += 1
        if g is None:
            continue
        valid += 1
        conn = bool(rtlib.is_connected(g))
        br = bool(rtlib.is_bridgeless(g))
        if conn and br:
            cb_valid += 1
            kf = bool(smalllib.k3_factor(g))
            if not kf:
                no_k3 += 1
                if first_random_ce is None:
                    first_random_ce = describe(g)
                    print('PROGRESS: ' + json.dumps({'n': n, 'k': k, 'phase': 'random_found_counterexample',
                                                     'valid_so_far': valid, 'cb_so_far': cb_valid,
                                                     'n_triangles': first_random_ce['n_triangles'],
                                                     'has_K3_factor': first_random_ce['has_K3_factor_smalllib']}),
                          flush=True)
        if valid % 100 == 0:
            print('PROGRESS: ' + json.dumps({'n': n, 'k': k, 'phase': 'random_progress',
                                             'valid': valid, 'connected_bridgeless': cb_valid,
                                             'without_K3_factor': no_k3,
                                             'sec': round(time.time() - t0, 2)}), flush=True)

    print('PROGRESS: ' + json.dumps({'n': n, 'k': k, 'phase': 'random_done',
                                     'attempts': attempts, 'valid_simple_7regular': valid,
                                     'connected_bridgeless': cb_valid,
                                     'without_K3_factor': no_k3,
                                     'sec': round(time.time() - t0, 2)}), flush=True)

    found = h2_is_ce or (first_random_ce is not None)
    if h2_is_ce:
        ce = {'graph': {'n': n, 'k': k, 'adjacency': rec_h2['adjacency'],
                        'edge_list': rec_h2['edge_list']},
              'why': '该图 12 顶点、7-正则、连通、无桥，smalllib 与 rtlib 都判它不含 K_3-因子（三角形数 %d）' % rec_h2['n_triangles'],
              'source': 'explicit_construction_h2'}
    elif first_random_ce is not None:
        ce = {'graph': {'n': n, 'k': k, 'adjacency': first_random_ce['adjacency'],
                        'edge_list': first_random_ce['edge_list']},
              'why': '随机抽样找到：12 顶点、7-正则、连通、无桥，smalllib 判它不含 K_3-因子',
              'source': 'random_search_seed_20261220'}
    else:
        ce = None

    out = {
        'result': 'refutes' if found else 'inconclusive',
        'bound': {'n': n, 'k': k,
                  'search_bound': {'random_seed': 20261220, 'target_valid_samples': N_TARGET,
                                   'max_attempts': MAX_TRIES, 'attempts': attempts,
                                   'valid_simple_7regular': valid,
                                   'connected_bridgeless': cb_valid,
                                   'connected_bridgeless_without_K3_factor': no_k3,
                                   'explicit_construction_verified': h2_is_ce},
                  'space': 'configuration-model 随机 7-正则简单图（固定种子）+ 一个显式构造'},
        'strategy': 'explicit construction (H2) verification + bounded configuration-model random search; K3-factor by smalllib bitmask exact cover cross-checked with rtlib',
        'scaling': [{'n': n, 'k': k, 'attempts': attempts, 'valid': valid,
                     'connected_bridgeless': cb_valid, 'without_K3_factor': no_k3,
                     'sec': round(time.time() - t0, 2)}],
        'explicit_h2': rec_h2,
        'random_first_counterexample': first_random_ce,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    if ce is not None:
        out['counterexample'] = ce
    print('REPRO_RESULT: ' + json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
