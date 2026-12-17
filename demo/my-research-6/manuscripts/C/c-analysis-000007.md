# C 的分析报告（proof_chain）

- 产出者：agent-C
- 报告号：000007
- 报告种类：proof_chain
- 稿号：000007（族 c-analysis）

# C 分析报告：proof_chain

- 生成者：`agent-C`
- 标题摘要：连通无桥 k-正则图的短有向圈参数定理：1 组可选路径，没有一组走到根（没有可行分支；哪条分支、为什么，逐条见 payload 里每一组的 `failures`）
- 警告：
    - 有 1 组没走到根（悬空边 / 超深度 / 依赖没写，逐组见 payload）

## 目标

- 原样目标：`stmt:000368`（按 `stmt_id` 命中）；节点 `000368` · 连通无桥 k-正则图的短有向圈参数定理（kind=`theorem`）

## 结论

- 走到根（closed）：否
- 候选路径 1 组；没有一组走到根

## 候选路径（每条一行：第几条证明 · 第几组）

| 证明号 | 组号 | 跳数 | 走到根 | 说明 |
|---|---|---|---|---|
| 1 | 1 | 2 | 否 | 没有可行分支：第 1 条证明 · 第 1 组 · stmt:000059：超过 max_depth（1）；第 1 条证明 · 第 1 组 · stmt:000165：超过 max_depth（1）；第 1 条证明 · 第 1 组 · stmt:000006：超过 max_depth（1）；第 1 条证明 · 第 1 组 · stmt:000002：超过 max_depth（1）；第 1 条证明 · 第 1 组 · stmt:000171：超过 max_depth（1）；第 3 条证明 · 第 3 组 · stmt:000059：超过 max_depth（1）；第 3 条证明 · 第 3 组 · stmt:000165：超过 max_depth（1）；第 3 条证明 · 第 3 组 · stmt:000006：超过 max_depth（1）；第 3 条证明 · 第 3 组 · stmt:000002：超过 max_depth（1）；第 3 条证明 · 第 3 组 · stmt:000171：超过 max_depth（1）；第 3 条证明 · 第 3 组 · stmt:000035：超过 max_depth（1）；第 4 条证明 · 第 4 组 · stmt:000059：超过 max_depth（1）；第 4 条证明 · 第 4 组 · stmt:000165：超过 max_depth（1）；第 4 条证明 · 第 4 组 · stmt:000006：超过 max_depth（1）；第 4 条证明 · 第 4 组 · stmt:000002：超过 max_depth（1）；第 4 条证明 · 第 4 组 · stmt:000171：超过 max_depth（1）；第 4 条证明 · 第 4 组 · stmt:000035：超过 max_depth（1）；第 1 条证明 · 第 1 组 · stmt:000063：超过 max_depth（1）；第 1 条证明 · 第 1 组 · stmt:000013：超过 max_depth（1）；第 2 条证明 · 第 2 组 · stmt:000059：超过 max_depth（1）；第 2 条证明 · 第 2 组 · stmt:000002：超过 max_depth（1）；第 2 条证明 · 第 2 组 · stmt:000006：超过 max_depth（1） |

## 逐组明细

### 第 1 条证明 · 第 1 组（2 跳，走到根=否）

- `stmt:000059` ← 依赖 `000070`（closed）
- `stmt:000002` ← 依赖 `000071`（closed）
- `stmt:000006` ← 依赖 `000072`（closed）
- `stmt:000204` ← 依赖 `000073`（closed）
- `stmt:000059` ← 依赖 `000049`（closed）
- `stmt:000059`（depth）：超过 max_depth
- `stmt:000165` ← 依赖 `000050`（closed）
- `stmt:000165`（depth）：超过 max_depth
- `stmt:000006` ← 依赖 `000051`（closed）
- `stmt:000006`（depth）：超过 max_depth
- `stmt:000002` ← 依赖 `000052`（closed）
- `stmt:000002`（depth）：超过 max_depth
- `stmt:000171` ← 依赖 `000053`（closed）
- `stmt:000171`（depth）：超过 max_depth
- `stmt:000059` ← 依赖 `000054`（closed）
- `stmt:000059`（depth）：超过 max_depth
- `stmt:000165` ← 依赖 `000055`（closed）
- `stmt:000165`（depth）：超过 max_depth
- `stmt:000006` ← 依赖 `000056`（closed）
- `stmt:000006`（depth）：超过 max_depth
- `stmt:000002` ← 依赖 `000057`（closed）
- `stmt:000002`（depth）：超过 max_depth
- `stmt:000171` ← 依赖 `000058`（closed）
- `stmt:000171`（depth）：超过 max_depth
- `stmt:000035` ← 依赖 `000059`（closed）
- `stmt:000035`（depth）：超过 max_depth
- `stmt:000059` ← 依赖 `000060`（closed）
- `stmt:000059`（depth）：超过 max_depth
- `stmt:000165` ← 依赖 `000061`（closed）
- `stmt:000165`（depth）：超过 max_depth
- `stmt:000006` ← 依赖 `000062`（closed）
- `stmt:000006`（depth）：超过 max_depth
- `stmt:000002` ← 依赖 `000063`（closed）
- `stmt:000002`（depth）：超过 max_depth
- `stmt:000171` ← 依赖 `000064`（closed）
- `stmt:000171`（depth）：超过 max_depth
- `stmt:000035` ← 依赖 `000065`（closed）
- `stmt:000035`（depth）：超过 max_depth
- `stmt:000064` ← 依赖 `000074`（closed）
- `stmt:000059` ← 依赖 `000006`（closed）
- `stmt:000059`（depth）：超过 max_depth
- `stmt:000002` ← 依赖 `000007`（closed）
- `stmt:000002`（depth）：超过 max_depth
- `stmt:000006` ← 依赖 `000008`（closed）
- `stmt:000006`（depth）：超过 max_depth
- `stmt:000063` ← 依赖 `000009`（closed）
- `stmt:000063`（depth）：超过 max_depth
- `stmt:000013` ← 依赖 `000010`（closed）
- `stmt:000013`（depth）：超过 max_depth
- `stmt:000059` ← 依赖 `000016`（closed）
- `stmt:000059`（depth）：超过 max_depth
- `stmt:000002` ← 依赖 `000017`（closed）
- `stmt:000002`（depth）：超过 max_depth
- `stmt:000006` ← 依赖 `000018`（closed）
- `stmt:000006`（depth）：超过 max_depth
- 不通的分支：`stmt:000059`（超过 max_depth（1））；`stmt:000165`（超过 max_depth（1））；`stmt:000006`（超过 max_depth（1））；`stmt:000002`（超过 max_depth（1））；`stmt:000171`（超过 max_depth（1））；`stmt:000059`（超过 max_depth（1））；`stmt:000165`（超过 max_depth（1））；`stmt:000006`（超过 max_depth（1））；`stmt:000002`（超过 max_depth（1））；`stmt:000171`（超过 max_depth（1））

## 形状与前沿

- 形状读数：已算（1 条候选路径）
- 前沿：已算（1 个待接节点）
