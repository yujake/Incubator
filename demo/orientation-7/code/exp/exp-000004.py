"""exp-000004.py -- E exhaustive/numeric experiment: good-triangle lemma at k=3 (n=9).

Claim under test:
  Let G be a simple graph on n = 9 = 3k vertices (k = 3) with delta(G) >= 6 = 2k.
  Then there exists a triangle T of G with delta(G - T) >= 4 = 2(k-1).

Method (refutation-first; exhaustive over isomorphism classes of the complement):
  (1) H = complement(G).  delta(G) >= 6  <=>  Delta(H) <= 2
      <=> H is a disjoint union of paths P_s (s >= 1) and cycles C_s (s >= 3).
      Enumerate ALL isomorphism classes of such H on 9 vertices as multisets of
      P_s / C_s components; one labelled representative per class.
  (2) For each representative build G = complement(H) and decide:
      (P1) exists a triangle T with delta(G - T) >= 4;
      (P2) exist disjoint triangles T1, T2 with delta(G - T1 - T2) >= 2;
      (P3) G has a K_3-factor (exact-cover backtracking).
      Note P2 <=> P3: delta >= 2 on the 3 remaining vertices <=> they span a triangle.
  (3) Cross-checks: number of labelled graphs with Delta(H) <= 2 computed two
      independent ways (DP recurrence f(n) vs sum over classes of 9!/|Aut(H)|);
      plus brute force over ALL labelled graphs on n <= 6 vertices.
  (4) stdout: PROGRESS lines per stage; one final REPRO_RESULT line.
"""
import itertools
import json
import time
from collections import Counter
from math import comb, factorial

N = 9
K = 3
THRESH_G = 2 * K          # 6
THRESH_1 = 2 * (K - 1)    # 4
THRESH_2 = 2 * (K - 2)    # 2


def gen_classes(n):
    """All multisets of P_s (s>=1) / C_s (s>=3) components with total size n."""
    items = []
    for s in range(1, n + 1):
        items.append(('P', s))
        if s >= 3:
            items.append(('C', s))
    items.sort(key=lambda x: (x[1], x[0]))
    out = []

    def rec(i0, rem, acc):
        if rem == 0:
            out.append(tuple(acc))
            return
        for i in range(i0, len(items)):
            kind, s = items[i]
            if s > rem:
                break
            acc.append(items[i])
            rec(i, rem - s, acc)
            acc.pop()

    rec(0, n, [])
    return out


def build_H(cls, n):
    adj = [set() for _ in range(n)]
    cur = 0
    for kind, s in cls:
        vs = list(range(cur, cur + s))
        cur += s
        if kind == 'P':
            for a in range(s - 1):
                u, v = vs[a], vs[a + 1]
                adj[u].add(v)
                adj[v].add(u)
        else:
            for a in range(s):
                u, v = vs[a], vs[(a + 1) % s]
                adj[u].add(v)
                adj[v].add(u)
    if cur != n:
        raise ValueError('class does not cover n vertices')
    return adj


def complement(adj, n):
    G = [set() for _ in range(n)]
    for v in range(n):
        for w in range(n):
            if v != w and w not in adj[v]:
                G[v].add(w)
    return G


def triangles(G, n):
    tris = []
    for a, b, c in itertools.combinations(range(n), 3):
        if b in G[a] and c in G[a] and c in G[b]:
            tris.append((a, b, c))
    return tris


def delta_after(G, T, n):
    t = set(T)
    return min(len(G[v] - t) for v in range(n) if v not in t)


def max_delta_after(G, tris, n):
    best = None
    best_T = None
    for T in tris:
        d = delta_after(G, T, n)
        if best is None or d > best:
            best, best_T = d, T
    return best, best_T


def check_two_triangles(G, tris, n, thresh):
    tri = [set(t) for t in tris]
    for i in range(len(tris)):
        for j in range(i + 1, len(tris)):
            if tri[i] & tri[j]:
                continue
            removed = tri[i] | tri[j]
            rem = [v for v in range(n) if v not in removed]
            d = min(len(G[v] - removed) for v in rem)
            if d >= thresh:
                return True, [list(tris[i]), list(tris[j])]
    return False, None


def k3_factor(G, tris, n):
    by_v = [[] for _ in range(n)]
    for T in tris:
        for v in T:
            by_v[v].append(T)
    covered = [False] * n
    chosen = []

    def rec():
        v = next((i for i in range(n) if not covered[i]), None)
        if v is None:
            return [list(t) for t in chosen]
        for T in by_v[v]:
            if any(covered[u] for u in T):
                continue
            for u in T:
                covered[u] = True
            chosen.append(T)
            r = rec()
            if r is not None:
                return r
            chosen.pop()
            for u in T:
                covered[u] = False
        return None

    return rec()


def aut_order(cls):
    """|Aut(H)| for H = disjoint union of components given by the multiset cls."""
    cnt = Counter(cls)
    order = 1
    for (kind, s), m in cnt.items():
        if kind == 'P':
            a = 1 if s == 1 else 2
        else:
            a = 2 * s
        order *= (a ** m) * factorial(m)
    return order


def labeled_counts(nmax):
    """f[t] = # labelled graphs on t vertices with max degree <= 2."""
    f = [0] * (nmax + 1)
    f[0] = 1
    for t in range(1, nmax + 1):
        tot = 0
        for s in range(1, t + 1):
            ch = comb(t - 1, s - 1)
            npath = 1 if s == 1 else factorial(s) // 2
            tot += ch * npath * f[t - s]
            if s >= 3:
                ncyc = factorial(s - 1) // 2
                tot += ch * ncyc * f[t - s]
        f[t] = tot
    return f


def brute_count(n):
    """Brute force over all 2^{C(n,2)} labelled graphs: count those with Delta <= 2."""
    edges = list(itertools.combinations(range(n), 2))
    cnt = 0
    for mask in range(1 << len(edges)):
        deg = [0] * n
        ok = True
        for i, (u, v) in enumerate(edges):
            if (mask >> i) & 1:
                deg[u] += 1
                deg[v] += 1
                if deg[u] > 2 or deg[v] > 2:
                    ok = False
                    break
        if ok:
            cnt += 1
    return cnt


def main():
    t0 = time.time()
    scaling = []

    f = labeled_counts(N)
    small = {}
    for n in range(1, 7):
        b = brute_count(n)
        small[str(n)] = {'dp': f[n], 'brute': b, 'match': (b == f[n])}
    scaling.append({'stage': 'small_bruteforce_crosscheck', 'sec': round(time.time() - t0, 3)})
    print('PROGRESS: ' + json.dumps({
        'stage': 'small_bruteforce_crosscheck',
        'sec': round(time.time() - t0, 3),
        'check': small,
        'all_match': all(v['match'] for v in small.values()),
    }), flush=True)

    classes = gen_classes(N)
    aut_lab = sum(factorial(N) // aut_order(c) for c in classes)
    scaling.append({'stage': 'class_enumeration', 'sec': round(time.time() - t0, 3)})
    print('PROGRESS: ' + json.dumps({
        'stage': 'class_enumeration',
        'sec': round(time.time() - t0, 3),
        'isomorphism_classes': len(classes),
        'labeled_via_aut_sum': aut_lab,
        'labeled_via_dp': f[N],
        'labeled_match': (aut_lab == f[N]),
    }), flush=True)

    rows = []
    errors = []
    fail1 = []
    fail2 = []
    fail3 = []
    hist_best = Counter()
    labeled_ok1 = 0
    labeled_ok2 = 0
    labeled_ok3 = 0
    min_delta_G = None

    for c in classes:
        label = '+'.join('%s%d' % (kind, s) for kind, s in c)
        try:
            H = build_H(c, N)
            G = complement(H, N)
            maxdeg_H = max(len(H[v]) for v in range(N))
            if maxdeg_H > 2:
                raise ValueError('Delta(H) > 2')
            degs = [len(G[v]) for v in range(N)]
            delta_G = min(degs)
            if delta_G < THRESH_G:
                raise ValueError('delta(G) < 2k')
            if min_delta_G is None or delta_G < min_delta_G:
                min_delta_G = delta_G
            tris = triangles(G, N)
            best, bestT = max_delta_after(G, tris, N)
            ok1 = (best is not None) and (best >= THRESH_1)
            ok2, _wit2 = check_two_triangles(G, tris, N, THRESH_2)
            fac = k3_factor(G, tris, N)
            ok3 = fac is not None
            if ok2 != ok3:
                raise ValueError('P2 != P3 (should be equivalent)')
            lab = factorial(N) // aut_order(c)
            hist_best[str(best)] += 1
            if ok1:
                labeled_ok1 += lab
            if ok2:
                labeled_ok2 += lab
            if ok3:
                labeled_ok3 += lab
            rows.append({
                'label': label,
                'components': [[kind, s] for kind, s in c],
                'labeled_count': lab,
                'delta_G': delta_G,
                'triangles': len(tris),
                'max_delta_after_T': best,
                'p1_exists_good_triangle': ok1,
                'p2_two_disjoint_triangles': ok2,
                'p3_k3_factor': ok3,
            })
            if not ok1:
                hist = Counter(str(delta_after(G, T, N)) for T in tris)
                argmax_degrees = None
                if bestT is not None:
                    ts = set(bestT)
                    argmax_degrees = {str(v): len(G[v] - ts) for v in range(N) if v not in ts}
                fail1.append({
                    'label': label,
                    'components': [[kind, s] for kind, s in c],
                    'labeled_count': lab,
                    'H_edges': [[u, w] for u in range(N) for w in sorted(H[u]) if u < w],
                    'H_adjacency': {str(v): sorted(H[v]) for v in range(N)},
                    'G_adjacency': {str(v): sorted(G[v]) for v in range(N)},
                    'G_degrees': degs,
                    'delta_G': delta_G,
                    'triangles_total': len(tris),
                    'max_over_T_delta_after_T': best,
                    'argmax_triangle': list(bestT) if bestT is not None else None,
                    'argmax_min_vertex_degrees': argmax_degrees,
                    'delta_after_hist_over_triangles': dict(hist),
                    'required_delta_after_T': THRESH_1,
                    'k3_factor': fac,
                })
            if not ok2:
                fail2.append(label)
            if not ok3:
                fail3.append(label)
        except Exception as e:  # noqa: BLE001
            errors.append({'class': label, 'error': repr(e)})

    scaling.append({'stage': 'per_class_checks', 'sec': round(time.time() - t0, 3)})
    print('PROGRESS: ' + json.dumps({
        'stage': 'per_class_checks',
        'sec': round(time.time() - t0, 3),
        'classes_checked': len(rows),
        'p1_holds': len(rows) - len(fail1),
        'p1_fails': len(fail1),
        'p1_fail_labels': [r['label'] for r in fail1],
        'p2_holds': len(rows) - len(fail2),
        'p3_holds': len(rows) - len(fail3),
        'max_delta_after_T_hist': dict(hist_best),
        'errors': errors,
    }), flush=True)

    if errors:
        result = 'inconclusive'
    elif fail1:
        result = 'refutes'
    else:
        result = 'supports'

    obs = {
        'n': N, 'k': K,
        'threshold_delta_G': THRESH_G,
        'threshold_delta_after_T': THRESH_1,
        'threshold_delta_after_two_T': THRESH_2,
        'isomorphism_classes_total': len(classes),
        'labeled_graphs_total_dp': f[N],
        'labeled_graphs_total_aut_sum': aut_lab,
        'labeled_count_match': (aut_lab == f[N]),
        'small_bruteforce_crosscheck': small,
        'min_delta_G_over_all_classes': min_delta_G,
        'p1_holds_classes': len(rows) - len(fail1),
        'p1_fails_classes': len(fail1),
        'p1_holds_labeled': labeled_ok1,
        'p1_fails_labeled': f[N] - labeled_ok1,
        'p2_holds_classes': len(rows) - len(fail2),
        'p2_holds_labeled': labeled_ok2,
        'p3_holds_classes': len(rows) - len(fail3),
        'p3_holds_labeled': labeled_ok3,
        'p2_equals_p3': (fail2 == fail3),
        'max_delta_after_T_hist_classes': dict(hist_best),
        'errors': errors,
        'failing_classes': fail1,
        'per_class': rows,
    }

    out = {
        'result': result,
        'bound': {
            'n': N, 'k': K,
            'isomorphism_classes': len(classes),
            'labeled_graphs': f[N],
            'n_cases': len(classes),
        },
        'strategy': ('exhaustive over isomorphism classes of H = complement(G) with '
                     'Delta(H) <= 2 (multisets of paths P_s and cycles C_s on 9 vertices); '
                     'per representative: all C(9,3) triples for triangles, all disjoint '
                     'triangle pairs, exact-cover backtracking for K_3-factor; labelled '
                     'counts via DP recurrence and 9!/|Aut| cross-check plus brute force n<=6'),
        'scaling': scaling,
        'observations': obs,
    }
    if result == 'refutes':
        ce = dict(fail1[0])
        ce['n'] = N
        ce['k'] = K
        ce['violated_property'] = 'P1: exists triangle T with delta(G - T) >= 4'
        ce['second_failing_class'] = fail1[1]['label'] if len(fail1) > 1 else None
        out['counterexample'] = ce
    print('REPRO_RESULT: ' + json.dumps(out), flush=True)
    print('TOTAL_SEC: ' + str(round(time.time() - t0, 3)), flush=True)


if __name__ == '__main__':
    main()
