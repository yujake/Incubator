# D 初步研究报告

- 生成时间：2026-12-22T03:40:07+08:00
- 智能体：`agent-D`；问题总数：3
- 产出者：t-000027
- 稿号：000000（族 d-research）
- 置信度分布：（本轮尚未形成任何结论）（**低就是低，不因篇幅或措辞调整**；括号内为受控词表取值）
- 溯源模式：外部 trace_tools

## 0. 阅读须知

1. 每条问题都带**代号溯源**（`origin` + 概念/关系代号）：任何一句结论都能回到
   关系表里对应的 `quote` 去核对，这是「完全引用参考文献」要求的延续。
2. 置信度由**可核实的证据量**算出（通过引文校验的条数、度数、矛盾对数），
   LLM 只能调低、不能调高。
3. 「知识不足」由三条可核实判据触发（关键词零命中 / 度数低且无可核验引文 / 表述互相矛盾），
   不使用「感觉不够」这类无法反驳的判据。
4. 每个问题都列出**对 C 的按需查询**（I1）：查了就写拿到什么，没查到就写无 C 侧证据，并且那一节的结论不作确定语气。
5. 矛盾驱动的问题（I2）走**裁决闭环**：追问有轮数上限与全局配额，用尽即标 `persistent`（交人复核），不会无限追问。

## 1. 问题台账总览

| 状态 | 数量 |
|---|---|
| open | 1 |
| answered | 2 |

| 问题 | 类型 | 优先级 | 状态 | 来源（代号溯源） | 等待中的请求 |
|---|---|---|---|---|---|
| 000000 | gap | high | answered | `agent-D-extremes-gaps` | r-000001 |
| 000001 | gap | high | answered | `agent-D-extremes-gaps` | r-000006 |
| 000002 | gap | low | open | `agent-D-extremes-gaps` | - |

## 2. 逐个问题

### 000000. 对一切整数 n ≥ 4，是否有 T_强(n) ≥ T_弱(n)，且等号成立当且仅当 n ∈ {6, 9}？（T_强、T_弱 按 stmt:000027 / stmt:000023 / stmt:000024 的定义；n = 3 与 n ≤ 2 时二者同为取空值）

- **优先级**：high；**状态**：answered
- **结论置信度**：**低（low）**
- **代号溯源**：`origin=agent-D-extremes-gaps`；
  相关概念 `-`；相关关系 `-`

**为什么值得研究（引用 C 的证据）**

- C 的证据：来源 `agent-D-extremes-gaps`（无法解析出报告号）

**现有证据（L1/L2 逐字引用 + 代号链）**

- 本问题本轮**未进入研究步骤**（状态 answered）；此处证据为报告期补取的溯源结果：trace_mode=external，L1/L2 均为空。

**C 侧按需查询（I1）**

- 本轮**未对 C 发起按需查询**（该问题未进入研究/评估步骤，`evidence.c_queries` 为空）⇒ 本节无 C 侧证据：下面的判断未经 C 的图查询核对。

**缺口与已提交的查询**

- 已提交（等待中）：r-000001
  - `r-000001`：done=True outcome=all_rejected 结果文献=[]

**初步分析**

（本轮未运行到研究步骤：该问题未进入 `researching`，因此没有分析。上一节给出的是报告期补取的溯源证据，不是研究结论。）

**结论与置信度**

**本轮未形成结论**：该问题还没进入研究步骤（无 `research()` 记录），因此不给出置信度 —— 没有可评估的证据时，任何档位都是编出来的。

**后续建议**

- （无）

<details><summary>研究笔记（原始记录）</summary>

```
第 31 步由 D 立题：四极值覆盖盘点时发现。
[2026-12-22T02:15:01+08:00] [submit_gap] 证据不足（触发判据 a_no_keyword_hit/b_low_degree_unverified），已向 A 提交查询请求 r-000001（topic=对一切整数 n ≥ 4，是否有 T_强(n) ≥ T_弱(n)，且等号成立当且…，mode=topical）
[research] 置信度=low（判据：a_no_keyword_hit/b_low_degree_unverified；证据 0 条，quote_verified=True 0 条；C 查询成功 1/1；LLM=yes）
[2026-12-22T03:36:25+08:00] 第 59 步（收口）：本问题已由 V 签证明稿回答 —— manuscripts/F/f-proof-000020.md（正文 sha 89c9f77c232d01b787ad2aadcba0e3ddc8daecfaf8eb61f12c08ade6c5c508e7，V 台账 verifications/pending/89c9f77c232d01b787ad2aadcba0e3ddc8daecfaf8eb61f12c08ade6c5c508e7.jsonl#u-000180，判词「成立」2/2）：对一切整数 n≥4，T_强(n) ≥ T_弱(n)，等号成立 ⟺ n∈{6,9}。口径说明：D.assess 的 analyze_gaps 三条判据查的是文献关系图（本库 relations 0 行）⇒ 对这类「由在册定理直接合成」的推论一律回 insufficient，那是判据口径的失效（RESEARCH.md「尝试与失败」失败 1），不是缺证据；本问题的证据是带 V 签的证明稿。据此推 answered，等待集里的 r-000001 不再需要。
已由 V 签证明稿 manuscripts/F/f-proof-000020.md 回答（正文 sha 89c9f77c232d01b787ad2aadcba0e3ddc8daecfaf8eb61f12c08ade6c5c508e7，V 台账 u-000180 判「成立」2/2）：对一切整数 n≥4，T_强(n) ≥ T_弱(n)，等号成立 ⟺ n∈{6,9}。等待集里的 r-000001 不再需要（该检索请求源于 analyze_gaps 的文献关系图判据口径失效，非缺证据）。
```
</details>

### 000001. 对一切整数 n ≥ 4，是否有：T_弱(n) ≥ K_min^弱(n) 在 n ∈ {4,5,7} 时失败，等号恰在 n ∈ {6,9,11} 成立，其余 n ≥ 8 严格大于？（T_弱 按 stmt:000024，K_min^弱 按 stmt:000026；在册只有强版本的比较 stmt:000062，弱版本没有对应命题）

- **优先级**：high；**状态**：answered
- **结论置信度**：**低（low）**
- **代号溯源**：`origin=agent-D-extremes-gaps`；
  相关概念 `-`；相关关系 `-`

**为什么值得研究（引用 C 的证据）**

- C 的证据：来源 `agent-D-extremes-gaps`（无法解析出报告号）

**现有证据（L1/L2 逐字引用 + 代号链）**

- 本问题本轮**未进入研究步骤**（状态 answered）；此处证据为报告期补取的溯源结果：trace_mode=external，L1/L2 均为空。

**C 侧按需查询（I1）**

- 本轮**未对 C 发起按需查询**（该问题未进入研究/评估步骤，`evidence.c_queries` 为空）⇒ 本节无 C 侧证据：下面的判断未经 C 的图查询核对。

**缺口与已提交的查询**

- 已提交（等待中）：r-000006
  - `r-000006`：done=False outcome=None 结果文献=[]

**初步分析**

（本轮未运行到研究步骤：该问题未进入 `researching`，因此没有分析。上一节给出的是报告期补取的溯源证据，不是研究结论。）

**结论与置信度**

**本轮未形成结论**：该问题还没进入研究步骤（无 `research()` 记录），因此不给出置信度 —— 没有可评估的证据时，任何档位都是编出来的。

**后续建议**

- （无）

<details><summary>研究笔记（原始记录）</summary>

```
第 39 步由 D 立题（四极值覆盖盘点：弱侧比较缺口）。
[2026-12-22T03:36:38+08:00] 第 60 步（收口）：本问题已由 V 签证明稿回答 —— manuscripts/F/f-proof-000019.md（正文 sha 1c63fbe474eb2ebf80bb5a09f6dd94813d40a4d58960072df2afe02ea98a57ed，V 台账 verifications/pending/1c63fbe474eb2ebf80bb5a09f6dd94813d40a4d58960072df2afe02ea98a57ed.jsonl#u-000178，判词「成立」2/2）：n∈{4,5,7} 时 T_弱(n) < K_min^弱(n)；n∈{6,9,11} 相等；n≥8 且 n∉{9,11} 时 T_弱(n) > K_min^弱(n)。与本题面逐档一致（题面的「其余 n≥8 严格大于」即 n≥8 且 n∉{9,11}）。口径同 q:000000：analyze_gaps 查的是文献关系图，对这类合成推论一律回 insufficient，属判据口径失效，不是缺证据，因此不再向 A 提交检索请求。
[2026-12-22T03:36:47+08:00] [submit_gap] 证据不足（触发判据 a_no_keyword_hit/b_low_degree_unverified），已向 A 提交查询请求 r-000006（topic=对一切整数 n ≥ 4，是否有：T_弱(n) ≥ K_min^弱(n) 在 n…，mode=topical）
从 needs_evidence 回到 researching：证据已在（V 签稿 manuscripts/F/f-proof-000019.md）；r-000006 是 analyze_gaps 文献关系图判据口径失效的副作用，不构成待等证据。
已由 V 签证明稿 manuscripts/F/f-proof-000019.md 回答（正文 sha 1c63fbe474eb2ebf80bb5a09f6dd94813d40a4d58960072df2afe02ea98a57ed，V 台账 u-000178 判「成立」2/2）：n∈{4,5,7} 时 T_弱(n) < K_min^弱(n)；n∈{6,9,11} 相等；其余 n≥8 严格大于。等待集里的 r-000006 不再需要（源于 analyze_gaps 文献关系图判据口径失效，非缺证据）。
```
</details>

### 000002. 对 n ∈ {1, 2}，是否有：K_n = ∅ 从而 T_强(n) 与 K_min^强(n) 同为取空值？（在册的 T_强 与 K_min^强 命题 stmt:000023 / 000025 / 000027 都只在 n ≥ 3 陈述，而 T_弱 与 K_min^弱 —— stmt:000024(3) / stmt:000026(4) —— 已明确覆盖 n ≤ 2 取空值；这是一处真实的边界覆盖缺口）

- **优先级**：low；**状态**：open
- **结论置信度**：**低（low）**
- **代号溯源**：`origin=agent-D-extremes-gaps`；
  相关概念 `-`；相关关系 `-`

**为什么值得研究（引用 C 的证据）**

- C 的证据：来源 `agent-D-extremes-gaps`（无法解析出报告号）

**现有证据（L1/L2 逐字引用 + 代号链）**

- 本问题本轮**未进入研究步骤**（状态 open）；此处证据为报告期补取的溯源结果：trace_mode=external，L1/L2 均为空。

**C 侧按需查询（I1）**

- 本轮**未对 C 发起按需查询**（该问题未进入研究/评估步骤，`evidence.c_queries` 为空）⇒ 本节无 C 侧证据：下面的判断未经 C 的图查询核对。

**缺口与已提交的查询**

- 尚未提交查询请求（证据已足够，或受预算限制；详见审计一节）。

**初步分析**

（本轮未运行到研究步骤：该问题未进入 `researching`，因此没有分析。上一节给出的是报告期补取的溯源证据，不是研究结论。）

**结论与置信度**

**本轮未形成结论**：该问题还没进入研究步骤（无 `research()` 记录），因此不给出置信度 —— 没有可评估的证据时，任何档位都是编出来的。

**后续建议**

- （无）

<details><summary>研究笔记（原始记录）</summary>

```
第 40 步由 D 立题（四极值覆盖盘点：边界档）。
```
</details>

## 3. 审计信息（结论可复核性）

- 模型三态：这一趟还没有任何 `research` 记录 ⇒ 没有可判的调用（不是「都用了」，也不是「都没接线」）

- 工具调用错误 / 降级记录：
  - 无

- 本轮 ingest 情况：
  - 报告 `None`（kind=None）：候选 0 个，新建 0 个
  - §3.1 等价类：命中已有问题而**未新建** 0 个；内容键合并 0 个

- I1 C 服务接线：
  - mode=injected：使用调用方注入的 C 服务：AgentC
- I2 本轮矛盾裁决：
  - 本轮没有可裁决的矛盾问题（没有 kind=contradiction 的问题，或都还有在途请求）
  - 全局矛盾检索配额：0/100（用尽后不再追问，一律标 persistent 交人复核）

- poll 复检：
  - 就绪 []；未就绪 []；拉回 researching []

- 每条判据的中间值（命中数 / 度数 / 校验分布）见各问题的「触发判据」一节；
  完整数值由 `AgentD.last_assessment` 保留在内存中，可另行落盘。

## 携带的证明手稿

D 交研究手稿给 B 入库时把证明手稿一并带过来（「是通过D传吗」）：
下表每一行是 `命题号 → 手稿路径 → 那份文件字节的 sha256 → 第几份证明`，
B 读稿登记依赖面。第四列留空 ⇒ 第 1 份（老行没有这一列，读数相同）。
E 的穷举证明手稿用 `exp:<实验号>` 做键：那条链里命题可能还没进台账；
F 的稿还没拿到命题号（登记条目先落、号由 B 在 V 签之后发）⇒ 用 `mss:<族>-<号>`（四族各有号段，同号跨族是常态 ⇒ 单号做键会把两族的稿折成一行）。

| 命题号（stmt:NNNNNN / exp:NNNNNN / mss:<族>-<号>） | 手稿路径 | sha256 | 证明号（#pN，可空） |
|---|---|---|---|
| stmt:000019 | manuscripts/F/f-proof-000010.md | 3974d0151de99e85a1f99b7626107c1fe67ac99d17fc1b98e5c2bd75d281bb67 |  |
| stmt:000023 | manuscripts/F/f-proof-000012.md | d60ca10eba048462536fa9a11650d868bed5dca2562226067036ffb5bb3e63a8 |  |
| stmt:000024 | manuscripts/F/f-proof-000013.md | d69d1244370b26c8b8fbc63d98275fe932a870a67472bcd148d4f061e8fcec78 |  |
| stmt:000025 | manuscripts/F/f-proof-000014.md | 1cd288f722fb4868e45db234a847367b98b522064d4146702761c0e26e220561 |  |
| stmt:000026 | manuscripts/F/f-proof-000015.md | adf578db55ffaa6c3f1afd535346424679837356cd3428eb4cc7d45163539711 |  |
| stmt:000062 | manuscripts/F/f-proof-000017.md | 88d67809654cf83ba1443d1d7e5ebc4f4b5aff98285012b0502fa1a17ff79eb9 |  |
| stmt:000063 | manuscripts/F/f-proof-000008.md | 5825db38ae642afe4d76c2098e9e8af4c150b0d905037cfee4eceb8be93dfa7a |  |
| stmt:000064 | manuscripts/F/f-proof-000018.md | c43f9966e4d0413c67d5d8b464409a68ecd05c50ce7ebe3c70b176148a2b8f1f |  |
| mss:f-proof-000000 | manuscripts/F/f-proof-000000.md | d66becc1197aa5d384a1dc62231b5863968c408e58fb27ad60d2abbfd2b9f5e1 |  |
| mss:f-proof-000001 | manuscripts/F/f-proof-000001.md | 837c9d3e5e03a3671e12e83c26bf456ab4d4b804c55e7d3c2c7b1e55eb164cce |  |
| mss:f-proof-000002 | manuscripts/F/f-proof-000002.md | e64abe8263e8b0a5e9f398243c57acd0f2480b9a5f1dbd6682244d6e63944ace |  |
| mss:f-proof-000003 | manuscripts/F/f-proof-000003.md | 663677a58f3eeb0610f65201d9b92be11828e9899846390c9d5e549ac913f7f1 |  |
| mss:f-proof-000004 | manuscripts/F/f-proof-000004.md | c2c56132e22931ce90ca3d0b593bcc0920921a99e27ca9d7e4c59bee11a64534 |  |
| mss:f-proof-000005 | manuscripts/F/f-proof-000005.md | ded823d770704ef99b26c3739d27fc3d572a701ac6b3129f7765def44dd88a96 |  |
| mss:f-proof-000006 | manuscripts/F/f-proof-000006.md | a9040ffc3f38f7d3c3b370662144221149c3aff5e3404fd52d4ef45be1d8fa04 |  |
| mss:f-proof-000007 | manuscripts/F/f-proof-000007.md | 711b3b5d07d07db27838d7d4f2ea5cefcc5025a0a35491907aece6e08f1ae6d4 |  |
| mss:f-proof-000009 | manuscripts/F/f-proof-000009.md | 5ff82e95a13b15033e7bb74621f02c5ed9c9f747ef6b5adf4fc2878786f7ec0e |  |
| mss:f-proof-000011 | manuscripts/F/f-proof-000011.md | 39bf3275b84976d913a78278a93983a13fd1506e0c10eb8efae165945d6298cc |  |
| mss:f-proof-000016 | manuscripts/F/f-proof-000016.md | f755781d5ea8fa2c6aad65f3c1630c15f364a0b72962cf9d9d3282a223a4d155 |  |
| mss:f-proof-000019 | manuscripts/F/f-proof-000019.md | 8d0ef558ad23160026950ac3816ead41fc9461e6dbeecab51e61966e6b9765d6 |  |
| mss:f-proof-000020 | manuscripts/F/f-proof-000020.md | 96d4361ecb57bc297327176456f0b483396219b45ff3d2dd42fbd10857940f66 |  |
| mss:f-proof-000021 | manuscripts/F/f-proof-000021.md | 1b6a11132e58204f797ad83afdf4336e73c4f2a4420320c1222afc26ae385014 |  |
| exp:000001 | manuscripts/E/e-proof-000001.md | b42997cf1e01afb986013cac1b6111952c3946bf063da194c8d7e8286164145e |  |
| exp:000005 | manuscripts/E/e-proof-000003.md | 96da77c1b3670116efce068e3a8728f20ff84089f15e3fe120e31d916326e858 |  |
| exp:000006 | manuscripts/E/e-proof-000004.md | 27c503a074962394d3f700920ba72d67a16a1792900f67a0c61fb99d03c1c78e |  |
| exp:000014 | manuscripts/E/e-proof-000006.md | f0c83ca1f461fa56f584c799dc18f8178f83e4b18204dcfd1b0f50f6a007ce70 |  |
| exp:000016 | manuscripts/E/e-proof-000008.md | 5e0cf784278ec9613590aa7e28bd9139c3581905a454568186a4cc845c313bf4 |  |
| exp:000019 | manuscripts/E/e-proof-000010.md | 8aea5a67f96f55bc505176509408fc753b3414915bc807954f728996641b1f9d |  |

（F 已提交但这一趟没带上，逐条：mss:f-proof-000019：`manuscripts/F/f-proof-000019.md` 在提交之后字节变了（提交时 fc641822f3df… / 现在 8d0ef558ad23…）⇒ 不按「已提交的那一版」带；mss:f-proof-000020：`manuscripts/F/f-proof-000020.md` 在提交之后字节变了（提交时 6ee4b2d77b55… / 现在 96d4361ecb57…）⇒ 不按「已提交的那一版」带；mss:f-proof-000021：`manuscripts/F/f-proof-000021.md` 在提交之后字节变了（提交时 30bc40e03f75… / 现在 1b6a11132e58…）⇒ 不按「已提交的那一版」带）

## D 交给 B 的登记回执（D→B）

D 的这一笔代码调用（`AgentB.register_statement`）覆盖 28 条携带行，B 收下 23 条。
- 依赖边 23 条（其中命题→命题 23 条）—— 按 `dependencies` 台账现算（`used_by="stmt:<号>#pN"`；命题→命题 = `source_stmt_id` 非空）

| 命题号 / 实验号 | B 的结果 | 依赖边（台账：全部 / 其中命题→命题） | 稿的来源 | 秘书洗过 | 拒因 |
|---|---|---|---|---|---|
| stmt:000019 | 拒收 | 1 / 1 | - | 否 | - |
| stmt:000023 | 收下 | 4 / 4 | param | 是 | - |
| stmt:000024 | 收下 | 2 / 2 | carried_by_D | 是 | - |
| stmt:000025 | 收下 | 7 / 7 | param | 是 | - |
| stmt:000026 | 收下 | 0 / 0 | carried_by_D | 是 | - |
| stmt:000062 | 收下 | 5 / 5 | param | 是 | - |
| stmt:000063 | 收下 | 0 / 0 | carried_by_D | 是 | - |
| stmt:000064 | 收下 | 4 / 4 | param | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | param | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | carried_by_D | 是 | - |
| exp:None | 收下 | - | param | 是 | - |
| exp:None | 拒收 | - | - | 否 | - |
| exp:None | 收下 | - | param | 是 | - |
| exp:None | 收下 | - | param | 是 | - |
| exp:None | 拒收 | - | - | 否 | - |
| exp:000001 | 收下 | - | param | 否 | - |
| exp:000005 | 收下 | - | param | 否 | - |
| exp:000006 | 拒收 | - | - | 否 | - |
| exp:000014 | 收下 | - | carried_by_D | 否 | - |
| exp:000016 | 收下 | - | param | 否 | - |
| exp:000019 | 拒收 | - | - | 否 | - |
## 8. 向上汇报（子→父；只带指针，不带正文）

- **没查成 / 没发**：判不出父是谁：tasks[t-000027].called_by='M'（不是角色父） ⇒ 这条汇报没发（不猜收件人）


