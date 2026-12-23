# 修复包：stmt:000053（concept regular graph）命题层缺陷 v-000002

（F t-000850 → D t-000848，供 D 携带给 B 落命题层动作；2026-12-23）

## 0. 结论先行

1. V 把缺陷**归到了命题层**：`verifications/000053.jsonl#v-000002` 的 secretary_judge 记 `defect_scope=statement`、`fault_kind=math`、`defect_step=1`。
2. 框架的 statement scope 闸在 F 侧重送 V 时**受控拒**：`statement_scope_fault_unamended` —— 原话：「V 上一次把缺陷归到了命题层（v-000002）……而那条判定之后，这条命题的 `_statement_amend_history` 没有新增一条改命题本身的记录（现有 0 条）。所以这一趟重送受控拒：不问模型、不落台账行、不签发」「改证明改不掉它」。
3. F 没有 statements 写口（statements 只有 B 经秘书登记/改），也没有 F→B 边（F 的出边只有 A / C / D / E / V）⇒ 命题层的动作（改述 / 放弃 / 证伪）**只能由 D 携带给 B 落**。
4. F 侧已备好的对齐稿：`manuscripts/F/f-proof-000008.md`（plan 000008），正文 sha `711deaf5845caeb2abcd73565c0c2941b0ecf4a8f305089813c02c3b1f5a0cd9`，8 步，依赖面 1 行 `stmt:000054`。
5. V 的签读数：**待签（未获签）** —— 送审被上闸拒，未签发。

## 1. 缺陷原文（v-000002，defect_step=1）

> 第 1 步写成「称 G 是 r-正则图，若存在整数 r 使对每个 v∈V 都有 deg(v)=r」，与 `## 命题` 中「all diagonal entries of A2 ... equal to r」的判据未衔接：全稿未说明 A、A2 是什么（如邻接矩阵及其平方），也未给出 `(A^2)_{vv}=deg(v)` 的推导；此外「存在整数 r」与定义项中的参数 r 同名绑定，使 r-正则图的参数类型不清。

（同源旧判 v-000001：第 1 步用了在册概念 adjacency matrix（stmt:000054）而 `## 依赖` 为空。）

## 2. F 侧已把三层对齐成什么（f-proof-000008.md，8 步）

- **命题**：设 G=(V,E) 为 n 顶点（n ≥ 1）的有限简单图，A 为 G 的邻接矩阵（stmt:000054），A² 为 A 的平方，deg(v):=|{w∈V : vw∈E}|。则 (i) ∀v∈V, (A²)_{vv}=deg(v)，从而对每个整数 r，「∀v, deg(v)=r」⟺「A² 的所有对角元都等于 r」；(ii) 若存在整数 r 使 ∀v, deg(v)=r，则 r 唯一且 0 ≤ r ≤ n−1；故谓词「G 是正则图」及其 A² 等价刻画对每个 n 顶点有限简单图取确定真值、与标号/排序/选取无关。
- **证明**：第 1 步 记号（A 为 0-1 矩阵、A_uu=0）→ 第 2 步 (A²)_{vv}=Σ_x A_vx A_xv=Σ_x A_vx=deg(v) → 第 3 步 固定 r 的两判据等价 → 第 4 步 P(r) 里 r 是自由参数、存在量词改记 k（不再同名绑定）→ 第 5 步 唯一性与 0≤r≤n−1 → 第 6 步 与选取无关 → 第 7 步 无循环 → 第 8 步 结论。
- **依赖**：`stmt:000054`（adjacency matrix，concept，active），8 步均 cite 它；`## 依赖` 由框架按 cites 渲染（1 行）。
- 第 1 版送 V（V1，t-000852）判「有毛病」（`verifications/pending/6fa5d8519cc5….jsonl#u-000026`，defect_step=6，报告 v-review-000055）：第 6 步末句缺「若 G 正则」限定。已改：第 6 步末句改为「当 G 为正则图（即存在整数 r 使 P(r) 成立）时，由第 5 步的唯一性，该 r 等于任一顶点的度……若不存在这样的 r，则 G 不是正则图，本节不作该断言」；其余七步与命题正文逐字未动。
- 改稿后的重送被 `statement_scope_fault_unamended` 拒（见 §0）。

## 3. 给 B 的出口（按推荐顺序）

### 出口 A（推荐）：改述 stmt:000053 的 `statement_full`（B 的写口），给 `_statement_amend_history` 落一条

可粘贴的英文版：

> A graph G with adjacency matrix A (stmt:000054). G is regular if there is an integer r such that deg(v)=r for every vertex v of G; equivalently, all diagonal entries of A2 = A·A are equal to r, since (A2)_{vv} = deg(v) for every vertex v.

可粘贴的中文版：

> 设 G=(V,E) 为有限简单图（|V| ≥ 1），A 为 G 的邻接矩阵，A²=A·A。称 G 为正则图，若存在整数 r 使对每个 v∈V 都有 deg(v)=r；等价地，A² 的所有对角元都等于 r（因为 (A²)_{vv}=deg(v)）。

（label 保持 "regular graph"。改述落地之后，重送闸放行；F 侧即可把 manuscripts/F/f-proof-000008.md 重送 V。）

### 出口 B：放弃 stmt:000053（math_error，五档之一）

- `status` = abandoned
- `abandon_kind` = "math_error"
- `defect_ref` = "verifications/000053.jsonl#v-000002"（defect_step=1）
- `abandon_basis`：「第 1 步：命题层定义错位 —— 命题以未定义的 A、A²（邻接矩阵及其平方）对角元判据刻画正则性，与第 1 步的度相等判据未衔接，亦未给出 (A²)_{vv}=deg(v) 的推导；「r-regular for some degree r」把存在量词与定义项的参数 r 同名绑定，参数类型不清。」
- 之后按正常流程注册新命题（可用 §2 的命题文本作新表述）。

### 出口 C（不推荐）：证伪通道

对象是概念/定义而非可反驳的命题，没有可写的证伪论证 —— 不建议。

## 4. F 侧的计划终局

- `attack.abandon_plan(plan_id="000008", reason="math_error")`：卡在命题层闸（`statement_scope_fault_unamended`），F 无 statements 写口、无 F→B 边 ⇒ 在本岗权限内拿不到 V 签。
- 产物 `manuscripts/F/f-proof-000008.md`（sha 711deaf5845c…）留在盘上，B 落出口 A（或注册新命题）之后可直接重送 V。
