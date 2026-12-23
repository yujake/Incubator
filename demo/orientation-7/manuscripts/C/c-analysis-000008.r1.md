# C 的分析报告（proof_chain）

- 产出者：t-001021
- 报告号：000008
- 报告种类：proof_chain
- 稿号：000008（族 c-analysis）

# C 分析报告：proof_chain（去重自足路径）

- 标题摘要：「有限简单无向图的全局三角定向存在性刻画」、「连通无桥且每点属于三角形的图存在每点在有向3圈中的强定向」、「k>n/2 正则图的三角形存在性及连通无桥性」、「k>n/2 的 k-正则图的全局三角定向存在性」、「存在无全局三角定向的连通无桥 k-正则图」：一条去重自足路径，12 个条目、7 个根、0 处选路（逐位见 payload.order）

- 三态（checked）：算成了
- 目标：有限简单无向图的全局三角定向存在性刻画、连通无桥且每点属于三角形的图存在每点在有向3圈中的强定向、k>n/2 正则图的三角形存在性及连通无桥性、k>n/2 的 k-正则图的全局三角定向存在性、存在无全局三角定向的连通无桥 k-正则图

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

## 与 dependencies 现行边的对账（repair 后）

现行 dependencies（36 行，逐行读过 dep_id / used_by / kind / source_stmt_id / status）在 12 节点内的边：

- `stmt:000064` ← 000005(dep 000000)、000003(dep 000002)、000022(dep 000003)、**000071(dep 000037)**
- `stmt:000065` ← 000005(dep 000004)、000003(dep 000006)、000022(dep 000007)、**000071(dep 000038)**
- `stmt:000066` ← 000005(dep 000009)、000003(dep 000011)、**000071(dep 000039)**、**000072(dep 000042)**
- `stmt:000067` ← 000066(dep 000013, lemma)、000064(dep 000014, proposition)、**000072(dep 000043)**
- `stmt:000068` ← 000003(dep 000016)、000005(dep 000017)、000022(dep 000018)、000047(dep 000019)、000049(dep 000020)、000064(dep 000022, proposition)、**000071(dep 000040)**、**000072(dep 000044)**

**8 条 definition 边（dep 000037–000044）已挂在 active 的 stmt:000071 / stmt:000072 上**；abandoned 的 `stmt:000002`（oriented graph）与 `stmt:000053`（regular graph）在现行 edges 里一条都不存在，也不在本路径上。上列每条边的 source 节点在这份 order 里都排在它的 used_by 之前（拓扑成立）。

## 敲定理由（四条）

1. **充分且必要**：充分 —— 5 个叶 000064/000065/000066/000067/000068 的每条前提都落在 12 节点之内（上节逐条列出），7 个根全是 concept/definition（无前提可排），payload.checked=true、choices=0、missing=[]；必要 —— 12 个节点每个都被至少一个目标用到（7 个根都被叶的直接边引到，无旁挂节点，off_path 无）。
2. **认知逻辑**：先根后叶 —— 每个根在它第一次被用到的命题之前（000003/000005/000022/000071 在 000064 之前；000072 在 000066 之前；000047/000049 在 000068 之前），读者先拿到定义再读被定义的命题。
3. **高非平凡度证明**：本报告是 multi-target 模式，payload 不含逐节点 `nontriviality` 读数（own.proof_chain 该档未回传，读不到 ⇒ 按三态不当作低档）；未给脚手架建议，理由是这条路径 12 节点、7 根、0 处选路、0 缺口，链上没有跳变，不构成「绕远」或「太难」。
4. **穷举论证**：路径上 5 个叶均为 theorem/lemma/proposition/corollary 的文字证明，`experiments` 行未进入本路径（payload 未列数值实验根），无「穷举 vs 理论」的取舍可判；如需数值读数，归 E 的 experiments 表，不在本报告内。

## 边界（三态）

- 没有缺读：目标、依赖边、四档根都读到了。
- 逐节点正文核对范围（如实）：本趟读了 `stmt:000071`、`stmt:000072` 的 `statement_full` 与 `bits`（两者 status=active、proof=true、reviewed=true，定义分别是「由简单图逐边定向所得」「存在整数 k 使每点度数=k」），读了 dep 000013/000014/000022 的 label 段（它们写明「由 stmt:000066 …」「由 stmt:000064 …」）；叶 000064/000065/000066/000067 的 `statement_full` 全文未在本趟逐字重读（报告标签取自台账返回值）—— 这一项是「本趟没逐字重读」，不是「读不到」。
- 与 G 的 path_order 对照：同一 12 节点集合，节点相同、序列不同；G 的那一序列同样拓扑成立，但 `doc.write_mapping` 要与本报告 `payload.order` 逐字对齐时须用本报告的序列。
