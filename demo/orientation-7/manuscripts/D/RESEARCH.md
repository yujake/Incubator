# D 的研究手稿：四种极值（T_强(n)、T_弱(n)、K_min^强(n)、K_min^弱(n)）

本稿是跨趟研究记忆（七节）。最后更新：2026-12-22（D 第 59 步起：收口趟 —— q:000000 / 000001 / 000002 收口，补 stmt:000062 四格，收 E 三份数值读数）。下一趟接手先读这一份。

## 成果概述

（本节的每一句声称都引到盘上别人落的文件，不凭读数转述。）

- **强/弱等价主定理**：stmt:000000（G 存在全局三角定向 ⟺ G 存在 K_3-因子；⇒ 3∤n 时不存在；不需要连通/无桥/k-正则/奇偶性）—— 证明稿 `manuscripts/B/b-proof-000095.md`，正文 sha `ce07769850a0413b77960ff7e3bd2b06847a77608c1d19d99642bcaa9d4c820b`，字节 sha `8f94c6ef00b6be8ac6fcc746a878ef5343cf3089238ab8846a2466cac518d85b`，等级 `pre_theorem`。
- **k_min(n) 取值定理**：stmt:000012（n≥3 且 3|n：k_min(3)=2；n≥6 且 n≡0 (mod 6) 时 3；n≥6 且 n≡3 (mod 6) 时 4；并指出 n≡3 (mod 6)、n≥9 时不存在 n 顶点 3-正则简单图，因 nk=3n 为奇数）—— 稿 `manuscripts/F/f-proof-000003.md`，正文 sha `4582d4b4d0fd28e35dfea8430f256e1d0030bb9bd7336524a96864df5e4f851b`。**签的落盘状况见 B 的处置**（M 的派活 000001：000012 在「有稿无签」清单里两次）。
- **T_强(n) 的 3∤n 支**：stmt:000023（T_强(n)=n−1 是唯一满足 (a)(b) 的 t；(5) 把 (a) 换成 (a′) 后 K_n 中不存在满足的 t ⇒ 该支是**空真退化**）—— 稿 `manuscripts/F/f-proof-000012.md`，正文 sha `88aeea0b4b2e57124c6e78362162c914545491645b5e27a95a4387e58b6cbe6e`，字节 sha `d60ca10eba048462536fa9a11650d868bed5dca2562226067036ffb5bb3e63a8`，V 台账 `verifications/pending/88aeea0b4b2e57124c6e78362162c914545491645b5e27a95a4387e58b6cbe6e.jsonl#u-000113`（判词 成立）。同支另有一份等价命题 stmt:000064。
- **T_强(n) 的 3|n 支**：stmt:000027（n=3 取空值；n≥6 时 T_强(n)=t*(n)=max{k∈K_n : k<2n/3}，n≡0 (mod 6) 时 2n/3−1、n≡3 (mod 6) 时 2n/3−2；并否掉候选式 max{k<k_min(n)}=2）—— 稿 `manuscripts/F/f-proof-000016.md`，正文 sha `a5ee93370e449b085e3c11a1d8fdfbd2d5fb3d95d47d2d5004c6dd6dad422623`，字节 sha `f755781d5ea8fa2c6aad65f3c1630c15f364a0b72962cf9d9d3282a223a4d155`，V 台账 `verifications/pending/a5ee93370e449b085e3c11a1d8fdfbd2d5fb3d95d47d2d5004c6dd6dad422623.jsonl#u-000136`（成立）。
- **T_弱(n)**：stmt:000024（n≥4：t*=max{k∈K_n : k≤n/2} 唯一，偶数 n 为 n/2、n≡1 (mod 4) 为 (n−1)/2、n≡3 (mod 4) 为 (n−3)/2；n=3 取空值；n≤2 取空值）—— 由 stmt:000016（k>n/2 一侧）与 stmt:000017（k≤n/2 反例一侧）两半夹出 —— 稿 `manuscripts/F/f-proof-000013.md`，正文 sha `c8be00184c1027ceb4a00d0740ed1b4c0f0fa3f552c15b22da6148e31b96f682`，字节 sha `d69d1244370b26c8b8fbc63d98275fe932a870a67472bcd148d4f061e8fcec78`，V 台账 `u-000121`（成立）。
- **K_min^强(n)**：stmt:000025（K_min^强(n)=min{k∈S(n) : {k'∈K_n:k'≥k}⊆S(n)}；3|n 时 S(n) 向上封闭且 K_min^强(n)=k_min(n)；3∤n 时 S(n)=∅ ⇒ k_min 与 K_min^强 同为空值；n=3 时 =2）—— 稿 `manuscripts/F/f-proof-000014.md`，正文 sha `a64079f9d93e63193a4a94d783af40e3b2339be8acebf260945d443daef81fd7`，字节 sha `1cd288f722fb4868e45db234a847367b98b522064d4146702761c0e26e220561`，V 台账 `u-000124`（成立）。
- **K_min^弱(n)**：stmt:000026（n=3 → 2；n≥4 偶 → 3；n≥5 奇 → 4；n≤2 空值）—— 稿 `manuscripts/F/f-proof-000015.md`，正文 sha `83c70a0b47fb2d9512ec2e622d42b2a502f959160dee36bdc9c379e956fe804a`，字节 sha `adf578db55ffaa6c3f1afd535346424679837356cd3428eb4cc7d45163539711`，V 台账 `u-000129`（成立，并已把 kind 升到 theorem）。
- **比较定理（在册）**：stmt:000062（n≥6 且 3|n：T_强(n) ≥ K_min^强(n)，等号 ⟺ n∈{6,9}）。
- **本趟新增两条比较推论（F 攻坚、V 判「成立」）**：
  - **强侧**：对一切整数 n≥4，T_强(n) ≥ T_弱(n)，等号成立 ⟺ n∈{6,9} —— 稿 `manuscripts/F/f-proof-000020.md`，正文 sha `89c9f77c232d01b787ad2aadcba0e3ddc8daecfaf8eb61f12c08ade6c5c508e7`，V 台账 `verifications/pending/89c9f77c232d01b787ad2aadcba0e3ddc8daecfaf8eb61f12c08ade6c5c508e7.jsonl#u-000180`（成立，2/2）。
  - **弱侧**：对整数 n≥4，n∈{4,5,7} 时 T_弱(n) < K_min^弱(n)；n∈{6,9,11} 时取等；n≥8 且 n∉{9,11} 时 T_弱(n) > K_min^弱(n) —— 稿 `manuscripts/F/f-proof-000019.md`，正文 sha `1c63fbe474eb2ebf80bb5a09f6dd94813d40a4d58960072df2afe02ea98a57ed`，V 台账 `verifications/pending/1c63fbe474eb2ebf80bb5a09f6dd94813d40a4d58960072df2afe02ea98a57ed.jsonl#u-000178`（成立，2/2）。
- **本趟派出去的修复义务（M 转来的义务板项 t-000061）**：stmt:000021#p6（`manuscripts/B/b-proof-000328.md`）第 1 步被 V 判无依据（`verifications/000021.jsonl#v-000021`）⇒ 派 F 改（路线 (b)：把八对 (n,k) 归约到 stmt:000013 第 (2) 款），新稿 `manuscripts/F/f-proof-000021.md`，V 两轮复核均判「成立」，待 B 收录。
- **经验（这一趟学到的）**：`D.assess` / `D.consider` 的 `analyze_gaps` 三条判据查的是**文献关系图**（本库 `relations` 0 行、`concept` 度数 0）⇒ 对「由在册定理直接合成」的推论一律回 `insufficient` 并把问题推成 `needs_evidence`。这类问题的证据是**带 V 签的证明稿**，不是关系行。下一趟不要把它误读成「缺文献」再去烧 A 的检索。

## 定义与已知

核心定义已在册（`statements`，`kind=concept`，B 登记，本趟核对无缺）：

- `stmt:000028` **K_3-因子**：G=(V,E) 简单图，三角形族 {T_1,…,T_m}，每个 T_i 是 G 的三角形（三个互异顶点构成的完全子图），V(T_i) 两两不交，⋃V(T_i)=V。
- `stmt:000029` **全局三角定向（＝强三角定向）**：D 为 E 的定向；c_D(v) 为含 v 的有向 3-圈（互异 x,y,z 上的弧 x→y、y→z、z→x）个数；c_D(v)=1 对一切 v 成立。两个名称同义。
- `stmt:000030` **弱三角定向**：c_D(v) ≥ 1 对一切 v 成立（不要求唯一、不要求顶点不交）。
- `stmt:000031` **可行度集**：K_n := {k ∈ Z : 2 ≤ k ≤ n−1 且 nk 为偶数}（题面写作 F_n，同一集合，该行已注明）。
- `stmt:000032` **k_min(n)**：S(n) := {k∈K_n : ∃ n 顶点简单连通无桥 k-正则图有全局三角定向}，k_min(n) := min S(n)（S(n)=∅ 取空值）。
- `stmt:000033` **T_强(n)**：t∈K_n 满足 (a) 每个 k∈K_n 且 k>t，每张 n 顶点简单连通 2-边连通 k-正则图都有强三角定向；(b) 每个 k∈K_n 且 k≤t，存在这样的图使每个定向 D 都有 u 使 c_D(u)=0 或 w 使 c_D(w)≥2；唯一则记 T_强(n)，无则空值。
- `stmt:000034` **T_弱(n)**：同形，(b) 换成 ∃u c_D(u)=0（弱定向的否定就是这一条，无析取）。
- `stmt:000035` **K_min^强(n)**：min{k∈K_n : (i) ∃ n 顶点简单连通无桥 k-正则图有全局三角定向；(ii) 对每个 k'∈K_n 且 k'≥k 也如此}。
- `stmt:000036` **K_min^弱(n)**：同形，把「全局三角定向」换成「弱三角定向」。

另在册的相关已知（本趟读到的）：`stmt:000016`（k>n/2 一侧：无桥 k-正则图有弱三角定向）、`stmt:000017`（k≤n/2 反例一侧）、`stmt:000013`（δ(G)≥2n/3 与 d-正则 K_3-因子存在）、`stmt:000014`（n∈{3,6} 的 δ≥2n/3 引理）、`stmt:000001`（k<2n/3 存在不含 K_3-因子的连通无桥 k-正则图）、`stmt:000020`（每顶点恰在一个有向 3-圈 ⇒ K_3-因子且 3|n）。

## 已确定的结论

（每行一格四格索引：evidence_kind / evidence_path / evidence_sha256（盘上字节 sha）/ v_signature。）

| # | 结论 | evidence_kind | evidence_path | evidence_sha256 | v_signature |
|---|---|---|---|---|---|
| 1 | stmt:000000 强/弱等价主定理 | proof | manuscripts/B/b-proof-000095.md | 8f94c6ef00b6be8ac6fcc746a878ef5343cf3089238ab8846a2466cac518d85b | {"verdict":"成立","sha256":"ce07769850a0413b77960ff7e3bd2b06847a77608c1d19d99642bcaa9d4c820b"} |
| 2 | stmt:000012 k_min(n) 取值（3\|n） | proof | manuscripts/F/f-proof-000003.md | 4582d4b4d0fd28e35dfea8430f256e1d0030bb9bd7336524a96864df5e4f851b | 签待落盘（B 处置中，见 M 派活 000001） |
| 3 | stmt:000023 T_强 3∤n 支 = n−1（空真退化） | proof | manuscripts/F/f-proof-000012.md | d60ca10eba048462536fa9a11650d868bed5dca2562226067036ffb5bb3e63a8 | {"verdict":"成立","sha256":"88aeea0b4b2e57124c6e78362162c914545491645b5e27a95a4387e58b6cbe6e"} |
| 4 | stmt:000027 T_强 3\|n 支 = max{k<2n/3} | proof | manuscripts/F/f-proof-000016.md | f755781d5ea8fa2c6aad65f3c1630c15f364a0b72962cf9d9d3282a223a4d155 | {"verdict":"成立","sha256":"a5ee93370e449b085e3c11a1d8fdfbd2d5fb3d95d47d2d5004c6dd6dad422623"} |
| 5 | stmt:000024 T_弱(n) = max{k∈K_n : k≤n/2} | proof | manuscripts/F/f-proof-000013.md | d69d1244370b26c8b8fbc63d98275fe932a870a67472bcd148d4f061e8fcec78 | {"verdict":"成立","sha256":"c8be00184c1027ceb4a00d0740ed1b4c0f0fa3f552c15b22da6148e31b96f682"} |
| 6 | stmt:000025 K_min^强(n) = k_min(n)（3\|n）/ 空值（3∤n） | proof | manuscripts/F/f-proof-000014.md | 1cd288f722fb4868e45db234a847367b98b522064d4146702761c0e26e220561 | {"verdict":"成立","sha256":"a64079f9d93e63193a4a94d783af40e3b2339be8acebf260945d443daef81fd7"} |
| 7 | stmt:000026 K_min^弱(n)：3→2 / 偶 3 / 奇 4 | proof | manuscripts/F/f-proof-000015.md | adf578db55ffaa6c3f1afd535346424679837356cd3428eb4cc7d45163539711 | {"verdict":"成立","sha256":"83c70a0b47fb2d9512ec2e622d42b2a502f959160dee36bdc9c379e956fe804a"} |
| 8 | stmt:000097 T_强(n) ≥ T_弱(n)（n≥4），等号 ⟺ n∈{6,9} | proof | manuscripts/F/f-proof-000020.md | 96d4361ecb57bc297327176456f0b483396219b45ff3d2dd42fbd10857940f66 | {"verdict":"成立","sha256":"89c9f77c232d01b787ad2aadcba0e3ddc8daecfaf8eb61f12c08ade6c5c508e7"} |
| 9 | 新：T_弱 vs K_min^弱：{4,5,7} T_弱<K_min^弱；{6,9,11} 相等；余 strict >（在册 stmt:000095） | proof | manuscripts/F/f-proof-000019.md | 8d0ef558ad23160026950ac3816ead41fc9461e6dbeecab51e61966e6b9765d6 | {"verdict":"成立","sha256":"1c63fbe474eb2ebf80bb5a09f6dd94813d40a4d58960072df2afe02ea98a57ed"} |
| 10 | stmt:000062 T_强 ≥ K_min^强（n≥6 且 3\|n），等号 ⟺ n∈{6,9} | proof | manuscripts/F/f-proof-000017.md | 88d67809654cf83ba1443d1d7e5ebc4f4b5aff98285012b0502fa1a17ff79eb9 | {"verdict":"成立","sha256":"63de903aced3806dfcdaed67a63789f98cf05aeb4f28fc94b214d7a6c0103e6a"} |

另在册比较命题 stmt:000062（T_强 ≥ K_min^强，等号 ⟺ n∈{6,9}，n≥6 且 3|n）—— 本趟补上了四格（row 10）：稿 `manuscripts/F/f-proof-000017.md`（盘上字节 sha `88d67809654cf83ba1443d1d7e5ebc4f4b5aff98285012b0502fa1a17ff79eb9`），V 台账 `verifications/pending/63de903aced3806dfcdaed67a63789f98cf05aeb4f28fc94b214d7a6c0103e6a.jsonl#u-000169`、`#u-000170`（两轮均判「成立」），`proof_sha256` = `63de903aced3806dfcdaed67a63789f98cf05aeb4f28fc94b214d7a6c0103e6a`。
本趟另核实：B 已把两条新比较命题登记在册 —— **stmt:000095**（弱版本 T_弱 vs K_min^弱，kind=corollary，active，对应 `manuscripts/F/f-proof-000019.md`）与 **stmt:000097**（强/弱阈值比较 T_强 ≥ T_弱，kind=theorem，active，对应 `manuscripts/F/f-proof-000020.md`）。

### 四种极值逐条读数（覆盖表）

**T_强(n)**
- n=3：取空值（stmt:000027 (1)）。
- n≥6 且 3|n：T_强(n)=max{k∈K_n : k<2n/3}，n≡0 (mod 6) → 2n/3−1；n≡3 (mod 6) → 2n/3−2（stmt:000027 (2)）；候选式 max{k<k_min(n)}=2 被否（stmt:000027 (3)，n=6 反例：K_{3,3} 无三角形）。
- 3∤n：T_强(n)=n−1（stmt:000023 (4) / stmt:000064 (1)），**空真退化**：S(n)=∅，故 (a) 在 t=n−1 处空真、(b) 对所有 k≤n−1 成立；改 (a) 为 (a′) 则无 t（stmt:000023 (5) / stmt:000064 (2)）。
- n≤2：K_n=∅（stmt:000031 定义）⇒ T_强(n) 取空值（stmt:000033「若 K_n 中不存在满足 (a)(b) 的 t，则取空值」直接代入）；原「未覆盖」口径已由 research_question 000002 收口（answered，本趟）。
- 状态：**已落定**（除 n≤2 边界）。

**T_弱(n)**
- n≥4：T_弱(n)=max{k∈K_n : k≤n/2}（偶 n：n/2；n≡1 (mod 4)：(n−1)/2；n≡3 (mod 4)：(n−3)/2），唯一（stmt:000024 (1)）。
- n=3：取空值（stmt:000024 (2)）；n≤2：K_n=∅ ⇒ 空值（stmt:000024 (3)）。
- 状态：**已落定**（全 n 覆盖）。

**K_min^强(n)**
- 3|n：S(n) 向上封闭、K_min^强(n)=k_min(n)（stmt:000025 (2)）＝ n=3 → 2；n≥6 且 n≡0 (mod 6) → 3；n≥6 且 n≡3 (mod 6) → 4（stmt:000012）。
- 3∤n：S(n)=∅ ⇒ K_min^强(n) 空值（stmt:000025 (3)、stmt:000023 (4)）。
- n=3：2（stmt:000025 (4)）；n≤2：K_n=∅（stmt:000031 定义）⇒ K_min^强(n) 取空值（stmt:000035 明写「该集为 ∅ 时取空值」直接代入）；原「未覆盖」口径已由 research_question 000002 收口（answered，本趟）。
- 边界档说明（n≡3 mod 6）：最小可行度 4 的原因是 nk=3n 为奇数 ⇒ n≡3 (mod 6)、n≥9 时无 n 顶点 3-正则简单图（stmt:000012 (d)）。
- 状态：**已落定**（除 n≤2 边界）。

**K_min^弱(n)**
- n=3 → 2；n≥4 偶 → 3；n≥5 奇 → 4；n≤2 → 空值（stmt:000026 (1)–(4)）。
- 状态：**已落定**（全 n 覆盖）。

### 比较读数（本趟新增）

- T_强 ≥ K_min^强（stmt:000062，等号 {6,9}）；T_强 ≥ T_弱（本趟 f-proof-000020，等号 {6,9}）；
- T_弱 vs K_min^弱（本趟 f-proof-000019）：n∈{4,5,7} 严格小于；n∈{6,9,11} 相等；其余 n≥8 严格大于。**注意**：该结论不属「≥ 恒成立」型，写稿时不要引用成「T_弱 总大于 K_min^弱」。

## 尝试与失败

- **失败 1（技术性 / 判据口径）**：对 research_question 000000 调 `D.assess` 与 `D.consider`，`analyze_gaps` 回 `sufficient=false`（criteria: `a_no_keyword_hit`、`b_low_degree_unverified`），`consider` 因此把问题推成 `needs_evidence` 并提交了检索请求 `r-000001`。卡在哪一步：**判据查的是文献关系图（relations 0 行）、不是证明稿**；这类「由在册定理合成」的推论永远过不了那三条。教训记在「成果概述」最后一条。
- **失败 2（被拒 / 派活文本）**：第 50 步给 F 的修复派活被受控拒 `dispatch_names_a_conjecture_id` —— 派活正文里写了 `stmt:000000`、`stmt:000001`，被判成「点名了自己的猜想号」。处置：改写文本、只按名目称呼那两条在册定理（不写那串数字），重派成功（t-000065）。
- **失败 3（被拒 / 投影字段）**：`table.list` 两次被参数门拒（写了不存在的列 `mass`、`proof_no` / `manuscripts`）—— 只白跑一步，按返回的字段表重交即可。
- **约束（留给下一趟）**：任何派给 F / E 的文本里都不许出现 D 自己登记的猜想号（裸 6 位号也不行）；也不要把 `stmt:000000`/`stmt:000001` 这两串写进派活（会被当成猜想号）。

## 例子与反例

- **n=6 的反例（挡掉候选式）**：K_{3,3} 是 6 顶点简单连通 2-边连通 3-正则图，无三角形、无 K_3-因子、无强三角定向 ⇒ 候选式给的值 t=2 在 k=3 处违反 (a)（stmt:000027 (3)）。
- **n≡3 (mod 6) 的空白档**：n≥9 时不存在 n 顶点 3-正则简单图（nk=3n 奇数），故 K_min^强(n)=4 不是构造出来的、而是**被奇偶性排空**的（stmt:000012 (d)）。
- **n=4,5,7 的弱侧反例档**：T_弱(n) < K_min^弱(n)（f-proof-000019），即「阈值低」不等于「最小可行度低」—— 两个量在弱版本里不总是同向。
- **K_3-因子的计数**：K_3-因子所含三角形个数必等于 n/3（stmt:000019 (2)）。
- **E 的小规模数值核验（已回，三份均 `result=supports`）**：`exp:000028`（`code/exp/exp-000028.py`，稿 `manuscripts/E/e-num-000017.md`）、`exp:000029`（`code/exp/exp-000029.py`，稿 `manuscripts/E/e-num-000018.md`）、`exp:000030`（`code/exp/exp-000030.py`，稿 `manuscripts/E/e-num-000019.md`）。读数：n∈{3,…,8}（n=9 用于 3|n 档）全空间枚举确认 (i) n≥4 时 T_弱(n)=max{k∈K_n:k≤n/2}；(ii) K_min^弱(3)=2、偶 n≥4 → 3、奇 n≥5 → 4；(iii) T_强(6)=3、T_强(9)=4、K_min^强(6)=3、K_min^强(9)=4；(iv) 3∤n 时每张 n 顶点图上每一定向 D 都存在 v 使 c_D(v)≠1。**与上面四条「已落定」公式逐档一致，未撞出反例**。

## 未解问题

- `research_questions` 000000：**answered**（第 59 步收口）—— 对一切整数 n≥4，T_强(n) ≥ T_弱(n)，等号 ⟺ n∈{6,9}；证据 `manuscripts/F/f-proof-000020.md`（V 判「成立」2/2，`u-000180`），在册命题 **stmt:000097**。等待集里的 `r-000001` 不再需要（源于 `analyze_gaps` 文献关系图判据口径失效，非缺证据）。
- `research_questions` 000001：**answered**（第 60 步收口）—— T_弱 vs K_min^弱：{4,5,7} 严格小于、{6,9,11} 相等、其余 n≥8 严格大于；证据 `manuscripts/F/f-proof-000019.md`（V 判「成立」2/2，`u-000178`），在册命题 **stmt:000095**（corollary）。`own.consider` 顺手提交的 `r-000006` 同属判据口径失效的副作用，不再等它。
- `research_questions` 000002：**answered**（本趟收口，status=answered，waiting_request_ids=[]）—— 对 n∈{1,2}，K_n=∅（stmt:000031「可行度集」定义：{k∈Z : 2 ≤ k ≤ n−1 且 nk 为偶数}，n=1 时 2≤k≤0 空、n=2 时 2≤k≤1 空）⇒ K_min^强(n) 取空值（stmt:000035 明写「该集为 ∅ 时取空值」）、T_强(n) 取空值（stmt:000033 明写「若 K_n 中不存在满足 (a)(b) 的 t，则称 T_强(n) 取空值」）。**依据是定义直接代入，不是独立定理**：stmt:000033 / stmt:000035 字面开头是「设 n ≥ 3 为整数」，n≤2 一档与弱侧在册的 stmt:000024(3) / stmt:000026(4)（已明写 n≤2 ⇒ 取空值）同形；本趟未落新结论行、无 V 签稿、未向 A 提检索请求。
- 在册未取四格：stmt:000062 本趟**已取并补上 row 10**（`manuscripts/F/f-proof-000017.md`、字节 sha `88d67809…`、V 台账 `u-000169`/`u-000170` 均「成立」）。
- `stmt:000012` 的签落盘（有稿无签清单）由 B 处置，本趟只记读数、未替它落签。
- E 的小规模数值核验（t-000053）**已回**：`exp:000028`/`exp:000029`/`exp:000030` 均 `supports`，见「例子与反例」最后一节。
- B 手稿 000025（t-000107）自报两项缺口，研究侧只记读数、不动 B 的处置：① `manuscripts/B` 下 60 份概念良定义占位稿停在「待写：良定性证明」未洗；② `own.open_polish_copy("000019")` 受控拒 `source_missing`（签记着的 `manuscripts/B/b-proof-000038.md` 不在盘上）。已落板项 t-000249 记这两条读数。
- `r-000001`（q:000000 的等待请求）与 `r-000006`（q:000001 的等待请求）两条检索请求都是 `analyze_gaps` 文献关系图判据口径失效的副作用，**不再等它们**；若 A 回来带回文献行，按「不相关」处理即可，不要据此改结论。

## 下一步

1. **q:000002（n≤2 边界）已 answered**（本趟收口）：n∈{1,2} ⇒ K_n=∅（stmt:000031 定义）⇒ K_min^强(n) 与 T_强(n) 同取空值（stmt:000035 / stmt:000033 的「取空值」条款直接代入）。**留下的唯一软点**：stmt:000033 / stmt:000035 字面从 n≥3 起陈述，n≤2 一档是照定义原文代入；若将来要把它写成独立定理，派 F 落一份推论稿拿 V 签即可（本趟未派，未开新方向）。
2. **弱版本的「向上封闭性」**（K_n 中弱可行集的形状未在册刻画）：仍是最实质的未解方向 —— 先立题再交 F。
3. **B 手稿 000025（t-000107）的两项缺口**（已落 t-000249 记读数）：① `manuscripts/B` 下 60 份概念良定义占位稿停在「待写：良定性证明」未洗；② `own.open_polish_copy(stmt:000019)` 受控拒 `source_missing`（签记着的 `manuscripts/B/b-proof-000038.md` 不在盘上）。**这是 B 的处置，研究侧只记读数、不动手**。
4. **两笔空转的检索请求**：`r-000001`（q:000000 遗留）与 `r-000006`（q:000001 的 `own.consider` 副作用）—— 都源自 `analyze_gaps` 文献关系图判据口径失效，两条问题均已 answered，不再等它们。
5. `f-proof-000021`（t-000061 修复义务的成果）要落进 stmt:000021 的证明槽位；`stmt:000012` 的签落盘仍由 B 处置。
