# exp:000045 的数值实验读数（作者：E）

- 命题：For every k-regular simple graph G on n ≤ 9 vertices with nk even and k > n/2, under the source's normalized construction (Vertex order 0<...<n-1; lambda({x<y<z})=(z,-x) lexicographic; T_v = lambda-lex minimal triangle through v, with every tie choice enumerated; edge roles AB/AC/BC; S-edge = shared edge with compatible roles, O-edge = shared edge with one AC side, directed AC-side -> AB/BC-side; S-class = connected component of the S-edge graph; in-degree = number of O-edges whose head triangle lies in the class), every S-class of the quotient constraint graph H* has in-degree ≤ 1.
- 命题键：struct-indeg-leq1-n9
- 程序：code/exp/exp-000045.py（sha256 ae52558fcefd2553）
- 搜索空间：{"algorithm": "row-by-row enumeration of d-regular complements with the constraint 0<1<...<n-1 fixed; exact bitmask lambda-lex construction; union/parity check for the S/O constraints; in-degree counted as O-edges into each S-class", "cells": "(4,3) (5,4) (6,4) (6,5) (7,4) (7,6) (8,5) (8,6) (8,7) (9,6) (9,8)", "extras_partial": "(10,7) (10,6) (11,8) (12,10) (12,11) run as capped prefixes only, reported separately and never used to claim exhaustiveness", "k": "all k with n/2 < k <= n-1 and nk even", "n": "4..9 (complete)", "space": "all labeled k-regular simple graphs in each cell (exact labeled counts printed per cell)"}
- 结论：inconclusive（档位 heuristic）
- 读数落点：out/experiments/000045/exhaustion.md

## 程序设计思路

Only the source's definitions are implemented (sec_3_4.tex): the total order, lambda(T)=(z,-x) with lexicographic comparison, T_v as the lambda-minimal triangle through v (all ties enumerated), the AB/AC/BC role of each edge inside a triangle, S-edge for compatible shared-edge roles (same role, or AB with BC), O-edge when one side is AC and the other AB/BC with direction AC-side -> AB/BC-side, S-class as a connected component of the S-edge graph on the n triangle nodes, and in-degree as the number of O-edges whose head node lies in the class. The program walks vertices as rows of the adjacency matrix, fixing for each vertex its set of later neighbours by enumerating combinations of open slots; every labeled graph is produced exactly once and no symmetry reduction is applied, since lambda is order-dependent. For each graph it enumerates all triangles, builds T_v with tie multiplicity, then (a) computes S-components by bitmask BFS on S-edges only, (b) counts in-edges per class with their type (AB-type or BC-type, the role of the shared edge in the head triangle), (c) independently checks the 2-SAT parity of the S/O constraints and the presence of an O-edge internal to one class. On every graph that shows a structural violation it additionally runs a complete DPLL-style search for an orientation in which every vertex lies on a directed triangle, so the structural reading and the main-proposition reading are recorded separately.

## 穷举论证

Search space: for each cell (n,k) the whole set of labeled k-regular graphs on {0..n-1}, enumerated as complements of d=n-1-k regular graphs, one graph at a time in lexicographic row order, each exactly once (a partial assignment is pruned only by the remaining-degree feasibility check, which never removes a completable graph). Tie completeness: T_v is only fixed up to the lambda ties; for each vertex the set of lambda-minimal triangles is collected and the full product of choices is analysed when that product is <=24 (the count of graphs where it is larger is printed as tie_over_cap and reported, never silently dropped). Boundary handling: the cell set is closed at n<=9 and, inside each n, at k<=n-1 with nk even (k=n-1 is the complete graph, edges of the cell set excluded by the handshake lemma are impossible, k<=n/2 is outside the hypothesis); the n>=10 cells are run only as capped prefixes on the same enumeration order, so 'partial_at' records exactly how many labeled graphs were covered, and those cells are never counted towards the exhaustiveness claim. Every printed number is defined as: labeled = number of labeled graphs enumerated in the cell, tie_graphs = graphs with at least one lambda tie, tie_over_cap = graphs whose tie product exceeded the cap, indeg2_graphs = graphs where some S-class has in-degree >=2, max_indeg = largest in-degree seen in the cell.

## 运行环境

Python 3.11.4；exit_code=1；runtime=66.781s

作者：E
