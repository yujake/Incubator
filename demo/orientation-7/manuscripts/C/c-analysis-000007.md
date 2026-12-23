# C 的分析报告（proof_chain）

- 产出者：t-001021
- 报告号：000007
- 报告种类：proof_chain
- 稿号：000007（族 c-analysis）

# C 分析报告：proof_chain（去重自足路径）

- 标题摘要：「有限简单无向图的全局三角定向存在性刻画」、「有限简单无向图的全局三角定向存在性刻画」、「连通无桥且每点属于三角形的图存在每点在有向3圈中的强定向」、「k>n/2 正则图的三角形存在性及连通无桥性」、「k>n/2 的 k-正则图的全局三角定向存在性」、「存在无全局三角定向的连通无桥 k-正则图」：一条去重自足路径，12 个条目、7 个根、0 处选路（逐位见 payload.order）

- 三态（checked）：算成了
- 目标：有限简单无向图的全局三角定向存在性刻画、有限简单无向图的全局三角定向存在性刻画、连通无桥且每点属于三角形的图存在每点在有向3圈中的强定向、k>n/2 正则图的三角形存在性及连通无桥性、k>n/2 的 k-正则图的全局三角定向存在性、存在无全局三角定向的连通无桥 k-正则图

## 路径（逐位：条目 · 种类 · 为什么在这里）

1. `stmt:000003` · digraph · concept（根档 `definition`） —— 根（定义）：概念行有定义（定义性的根）；它没有前提可排，落在路径的末端
2. `stmt:000005` · triangle · concept（根档 `definition`） —— 根（定义）：概念行有定义（定义性的根）；它没有前提可排，落在路径的末端
3. `stmt:000022` · strongly connected triangle · concept（根档 `definition`） —— 根（定义）：概念行有定义（定义性的根）；它没有前提可排，落在路径的末端
4. `stmt:000071` · oriented graph（定向图） · concept（根档 `definition`） —— 根（定义）：概念行有定义（定义性的根）；它没有前提可排，落在路径的末端
5. `stmt:000064` · 有限简单无向图的全局三角定向存在性刻画 · proposition —— 首次被「k>n/2 的 k-正则图的全局三角定向存在性」用到（第 9 位），本条目排在它之前；它自己的前提是 「digraph」、「triangle」、「strongly connected triangle」、「oriented graph（定向图）」
6. `stmt:000065` · 连通无桥且每点属于三角形的图存在每点在有向3圈中的强定向 · theorem —— 没有任何别处用到它 —— 它是本次要写的目标之一（路径的终点），所以排在最后
7. `stmt:000072` · regular graph（正则图） · concept（根档 `definition`） —— 根（定义）：概念行有定义（定义性的根）；它没有前提可排，落在路径的末端
8. `stmt:000066` · k>n/2 正则图的三角形存在性及连通无桥性 · lemma —— 首次被「k>n/2 的 k-正则图的全局三角定向存在性」用到（第 9 位），本条目排在它之前；它自己的前提是 「digraph」、「triangle」、「oriented graph（定向图）」、「regular graph（正则图）」
9. `stmt:000067` · k>n/2 的 k-正则图的全局三角定向存在性 · corollary —— 没有任何别处用到它 —— 它是本次要写的目标之一（路径的终点），所以排在最后
10. `stmt:000047` · independent set · concept（根档 `definition`） —— 根（定义）：概念行有定义（定义性的根）；它没有前提可排，落在路径的末端
11. `stmt:000049` · orientations of graphs · concept（根档 `definition`） —— 根（定义）：概念行有定义（定义性的根）；它没有前提可排，落在路径的末端
12. `stmt:000068` · 存在无全局三角定向的连通无桥 k-正则图 · theorem —— 没有任何别处用到它 —— 它是本次要写的目标之一（路径的终点），所以排在最后

## 根（四档逐档可区分）

| 节点 | 档 | 标签 | 为什么是根 |
|---|---|---|---|
| `stmt:000003` | definition | digraph | 概念行有定义（定义性的根） |
| `stmt:000005` | definition | triangle | 概念行有定义（定义性的根） |
| `stmt:000022` | definition | strongly connected triangle | 概念行有定义（定义性的根） |
| `stmt:000071` | definition | oriented graph（定向图） | 概念行有定义（定义性的根） |
| `stmt:000072` | definition | regular graph（正则图） | 概念行有定义（定义性的根） |
| `stmt:000047` | definition | independent set | 概念行有定义（定义性的根） |
| `stmt:000049` | definition | orientations of graphs | 概念行有定义（定义性的根） |

## 没进路径的节点（与原因）

- `doc:000002` · On short cycles in triangle-free oriented graphs：不是任何目标的前提：它反过来引用了路径上的 有限简单无向图的全局三角定向存在性刻画、连通无桥且每点属于三角形的图存在每点在有向3圈中的强定向、k>n/2 正则图的三角形存在性及连通无桥性、k>n/2 的 k-正则图的全局三角定向存在性、存在无全局三角定向的连通无桥 k-正则图，但没有任何目标用到它
- `stmt:000001` · 4≤n≤7 顶点简单连通无桥图的全局三角定向与强连通全局三角定向刻画：不是任何目标的前提：它反过来引用了路径上的 triangle、oriented graph（定向图）、orientations of graphs，但没有任何目标用到它
- `stmt:000026` · D(G, K↻3)：不是任何目标的前提：它反过来引用了路径上的 orientations of graphs，但没有任何目标用到它
- `stmt:000038` · K↻3-free orientation：只服务 D(G, K↻3)（D(G, K↻3) 不在路径上）
- `stmt:000070` · 简单图的定向与无自环且任意两不同顶点间至多一条弧的有向图的等价刻画：不是任何目标的前提：它反过来引用了路径上的 digraph、orientations of graphs，但没有任何目标用到它

## 同一命题多条路径时的选择

（没有分叉：每个命题只有一条候选证明路径。）

## 边界（三态）

- 没有缺读：目标、依赖边、四档根都读到了。
