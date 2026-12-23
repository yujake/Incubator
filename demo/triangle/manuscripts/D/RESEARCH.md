# D 研究手稿：强连通变体的全局三角定向阈值（方向三）

> 跨趟研究记忆。最后更新：2026-12-22（本趟）。对应研究问题：q:000000。
> 下一趟接手：先读这一份，再按需读 manuscripts/D/d-research-*.md 的工作稿。

## 成果概述

本趟把「方向三（强连通变体）」的**上界**彻底收敛，三条结论各有一份 F 的证明稿、V 判「成立」、B 已登记入 statements：

- **P1（刻画）**：有限简单无向图 G 存在定向使每个顶点属于某个有向 3-圈 ⟺ G 的每个顶点落在 G 的某个三角形中。
  → `manuscripts/F/f-proof-000000.md` ／ **stmt:000064**（proposition，现算 pre_theorem）。
- **P2（强连通版）**：G 连通无桥、且每个顶点落在某个三角形中 ⇒ G 存在一个定向 D，D 强连通且每个顶点属于 D 的某个有向 3-圈。
  → `manuscripts/F/f-proof-000001.md` ／ **stmt:000065**（theorem，现算 pre_theorem）。
- **P3（正则密度）**：n 顶点简单 k-正则图且 k > n/2 ⇒ (a) 每条边落在至少 2k−n ≥ 1 个三角形中；(b) G 连通、无桥、且每个顶点落在某个三角形中。
  → `manuscripts/F/f-proof-000002.md` ／ **stmt:000066**（lemma，现算 pre_theorem）。

**合起来就是上界的答案**：对 n 顶点简单连通无桥 k-正则图，只要 k > n/2（且 k 合法），一定存在**强连通**定向使每个顶点都属于有向 3-圈。即「强连通变体」的上界阈值与普通变体一样是 n/2（大于它即够）。

**下界（本趟收口）**：对每个合法 (n,k)（n≥4、2≤k≤n/2、nk 偶）存在 n 顶点简单连通无桥 k-正则图 G，其某顶点不在任何三角形中（⇒ G 没有全局三角定向）。
→ `manuscripts/F/f-proof-000004.md` ／ **stmt:000068**（theorem，现算 pre_theorem，V 签「成立」u-000013，正文 sha 2329f944…）。
三族显式构造覆盖全部合法 (n,k)：G1（n 偶，循环二分图）、G2（n 奇、k 偶、n≥3k−2，循环图 C_n({±1,±3,…,±(k−1)})）、G3（n 奇、k 偶≥4、2k+1≤n≤3k−3，v∪A∪U∪B 构造，N(v)=A 独立）；见 `work/D/constructions.md`。E 数值核对 **exp:000005**（4≤n≤16 全部合法 (n,k) 共 40/40 对过，code/exp/exp-000005.py，exit_code 0）。

**于是阈值恰为 n/2**：k > n/2 必存在强连通全局三角定向（C3 + C2）；k ≤ n/2 必有反例（C4，且由 (S)⇒(W) 同样否定强连通变体）。

**数值侧（E）**：n ≤ 7 全部连通无桥简单图（576 个）与 n ∈ {8,9,10} 若干 k-正则档上，(W)⟺(T) 与 (S)⟺(T) 均未出现反例（exp:000001、exp:000002）。数值只是佐证，不是证明。

**文献侧（A）**：三条短英文检索式未核到直接对应结论（r-000008 → lit:000002；r-000009 all_rejected；r-000010 → lit:000003）。本趟结论不依赖文献，靠自产证明 + V 签。

## 定义与已知

定义（指到 statements 行）：

- 三角形 {x,y,z}：xy, yz, zx ∈ E —— stmt:000005。
- 定向、有向 3-圈（有向三角形，与 K↻3 同构）—— stmt:000002、stmt:000003、stmt:000022。
- k-正则图（n 顶点简单无向 k-正则）—— stmt:000053（P3 的依赖段引用）。
- **(W)**：G 的一个定向，使每个顶点属于某个有向 3-圈（= 全局三角定向）。
- **(S)**：G 的一个定向，强连通且每个顶点属于某个有向 3-圈（= 强连通全局三角定向）。
- **(T)**：G 的每个顶点落在 G 的某个三角形中。

文献（A 交来，已 processed）：lit:000000–lit:000003。三问（上界 / 下界 / 强连通变体）均未核到直接对应结论；最接近的近邻是 lit:000002（最小半度阈值方向）与 lit:000003。

数值（E 交来）：exp:000000–exp:000003，见下一节与「例子与反例」。

## 已确定的结论

### 证明侧（三条，四格都可核）

| # | 结论（一句话） | 命题号 | evidence_kind | evidence_path | evidence_sha256（文件字节） | v_signature |
|---|---|---|---|---|---|---|
| C1 | (W) ⟺ (T)（贪心扩充部分定向） | stmt:000064 | proof | manuscripts/F/f-proof-000000.md | 9f51ab567a0e9a1cc2d57d6032e1eb17b1308446e972fc0f553d1842d75432b1 | {"verdict": "成立", "sha256": "e217f37ee4ad7d447095f3af2fd288b5f51802cd688fad5f6acf7a3ef9327963"} |
| C2 | 连通无桥 + (T) ⇒ (S)（分支强连通 + 收缩成无环多重图 + Robbins 多重图版） | stmt:000065 | proof | manuscripts/F/f-proof-000001.md | 132c899e449044bd8022cd4e8e48a55d39476554aa996f2581589b6efdf2a4bd | {"verdict": "成立", "sha256": "7068b31cd7333980ffa3d397f438545c4b7edb982b39acded4ba62e579f754f2"} |
| C3 | k > n/2 ⇒ 每边 ≥ 2k−n ≥ 1 个三角形；连通、无桥、(T) | stmt:000066 | proof | manuscripts/F/f-proof-000002.md | 093545ede61195430cb3220393a4317d007b874d2b9884f267c949ee6816c66b | {"verdict": "成立", "sha256": "568f6f254ee21fb51dbe6b775b55c994109a3b179126a0b0d84ba4960a332442"} |
| C4 | **下界反例**：对每个 n≥4、2≤k≤n/2、nk 偶，存在 n 顶点简单连通无桥 k-正则图 G，某顶点 v 不在任何三角形中（N(v) 独立）⇒ G 没有全局三角定向（三族构造 G1/G2/G3 覆盖全部 (n,k)；数值佐证 exp:000005，4≤n≤16 共 40/40 对过） | stmt:000068 | proof | manuscripts/F/f-proof-000004.md | 67315aabdc15efdf53447ecfd7f28e7811ff5c7a77a695cf846f98fd5083f794 | {"verdict": "成立", "sha256": "2329f94483871b078f5071337e18b9a1a01394a3ea0d49b3ad70d0d66e01659f"} |

**推论（方向三的上界）**：n 顶点简单连通无桥 k-正则图，k > n/2 ⇒ 存在强连通全局三角定向。依据：C3 给出 (T)，C2 由 (T) 给出 (S)。（C3 的 (b) 还顺带给出 G 连通无桥，与题设一致，说明题设里的连通无桥在 k>n/2 时是冗余的。）

### 数值侧（E 的实验行，含 code_hash 与 exit_code）

| 结论 | 实验号 | code_path | code_hash | exit_code | 稿件落点 |
|---|---|---|---|---|---|
| n ≤ 7 全部连通无桥简单图（576 图）：(W)⟺(T) 且 (S)⟺(T) | exp:000001 | code/exp/exp-000001.py | 0a7566b3bf9e53eeb8141c7db1f6988646866448923cfb7000acd9413683e396 | 0 | manuscripts/E/e-num-000001.md（sha 5b7796b491d417145f361012f4487ead566a79609b01a376cb3cc65d65c3d66f） |
| (n,k) ∈ {(8,3),(8,4),(8,5),(9,4),(9,6),(10,6)} 的 k-正则图：(W)⟺(T)、(S)⟺(T) | exp:000002 | code/exp/exp-000002.py | 3a07655e40bd61a4c98a5e220a35c92a6786057a87e190b7b52b72fc0b1b5467 | 0 | manuscripts/E/e-num-000002.md（sha 3f9833e481596e4763c8ed7f3f68994288f6681d38bba71fc23b1e9c6b9d29a2） |
| n=4,5,6 图册计数探针（计数与图册一致） | exp:000000 | code/exp/exp-000000.py | bad1c8cd76590ec95bbb13232df4709bb02f5a818be9d0aed21cdd4f9a6a1f93 | 0 | manuscripts/E/e-num-000000.md（sha 8cb481f4aae8f9a96ab919ad331db5b66508887f119a214be707bf5c697e4610） |
| 奇 n 构造核对（claim_key e-odd-construction-verify），supports | exp:000003 | code/exp/exp-000003.py | 009d860765ad0167acfa41a847d5cfef4033429f16d6738385adade2aab8d317 | 0 | manuscripts/E/e-num-000003.md |

数值侧对应的 statements 行：stmt:000000（←exp:000000）、stmt:000001（←exp:000001）、stmt:000062（←exp:000002）、stmt:000063（←exp:000003）；均 conjecture / strong_conjecture / cross_check，按 e-num 口径 proof_text 留空、无 V 签（这是期望形态，不是缺陷）。

## 尝试与失败

- **下界定理已收口（本趟）**：`manuscripts/F/f-proof-000004.md`（V 签「成立」u-000013，正文 sha 2329f944…）→ B 收录 **stmt:000068**（theorem / pre_theorem）；三族构造 G1/G2/G3 覆盖全部合法 (n,k)，E 数值核对 exp:000005（4≤n≤16，40/40 对过，exit_code 0）。**上一趟的失败记录（留档）**：F-low-1（t-000045）以 done/**no_result** 收场（被 conductor 叫停，理由「义务 t-000097 已凭盘上证据收口」）。本趟没有拿到任何「k ≤ n/2 时不存在强连通全局三角定向」的证明稿，也没有对应的 experiments 行。
- **文献侧空手**：r-000009（strongly connected orientation directed triangles）outcome=all_rejected（15 条全被判拒）—— 这是「没搜到」，不是「不存在」。r-000008 / r-000010 各入库 1 篇（lit:000002 / lit:000003），A 判「三问均未核到直接对应结论」。
- **攻坚启动期的技术性失败**：plan:000000 的 s2/s3 一度因「步骤缺 cites（依据）」被校验拒收（8 条），属技术性档；补齐后三份稿全部签出。
- **B 的 e-num 登记被 `b_optimization_pending` 拦**：这是读数不是拦路。D 已裁决按无签数值猜想放行（message m000021）：e-num 稿 proof_text 留空、strong_conjecture、不需要 V 签；若以后 F 落文字证明，那是另一次登记/升档。
- **数据瑕疵（下一趟必看）**：F 的两份稿「稿头标题」与 `## 命题` 错位 —— `f-proof-000001.md` 稿头写「证明 P3」而 `## 命题` 是 P2（强连通版）；`f-proof-000002.md` 稿头写「证明 P1」而 `## 命题` 是 P3（正则密度）。**认命题一律看 `## 命题`，不看稿头标题**（已告知 B）。

## 例子与反例

- exp:000001：n ≤ 7 的全部连通无桥简单图共 576 个，逐个判定 (W)、(S)、(T)，三者两两一致 —— 无反例。
- exp:000002：n ∈ {8,9,10} 的 k-正则档（(8,3),(8,4),(8,5),(9,4),(9,6),(10,6)），(W)⟺(T)、(S)⟺(T) —— 无反例。
- 带割点的无桥图（如两个三角形共一个顶点）在 n ≤ 7 范围内被 exp:000001 覆盖：它们有强连通全局三角定向（各块定向成有向三角形 / 有向圈，共点处并起来强连通）。C2 的证明对割点无额外假设（逐分支强连通 → 收缩 → Robbins）。
- 本趟**没有**任何 `result=refutes` 的实验行：所有实验行都是 supports。

## 未解问题

- **q:000000（k > n/2 强连通变体上界）**：**已收口** —— `research_questions` 里 q:000000 的 `status=answered`（2026-12-22 本趟），结论＝『是』：C3 给 (T)（且 k>n/2 时连通无桥自动成立），C2 由 (T) 给 (S)。注：`own.assess`/`own.research` 报的『证据不足 / 无法判定』是度量口径错位（三条判据只扫 relations 图，本问题的证据在 statements 与 experiments），已写进 `research.write_note` 的 notes；`r-000012` 是该判据的机械副产物，不改变证据已足的事实。
- ~~**下界缺口**~~ **已收口（本趟）**：stmt:000068（manuscripts/F/f-proof-000004.md，V 签成立 u-000013）给出全部合法 (n,k)（n≥4、2≤k≤n/2、nk 偶）的反例图，三族构造无缝覆盖、**无缺档**。q:000001 已推 answered。
- **强连通变体的下界**：由「(S) ⇒ (W)」这一平凡蕴含，普通变体的反例自动是强连通变体的反例；目前没有把这条蕴含写成一条独立的在册命题。
- **文献侧**：无直接对应结论；本趟三条结论全为自产。
- **q:000002（上界 (W) 版）已收口（本趟）**：`status=answered`，答案为『是』，依据与 q:000000 同源（stmt:000066 ＋ stmt:000064，两份 V 签成立）。路径：`own.consider`（判不足、机械生成 r-000013）→ `research.set_status` researching → `own.research`（low、『无法确定』，同一口径错位）→ `research.set_status` answered。
- **读数缺口（留档）**：三条 answered 行的 `waiting_request_ids` 仍非空（r-000012／r-000011／r-000007＋r-000013，四条均已终局 all_rejected 或为 consider 机械产物）。无合法写口可清：`table.update` 在 research_questions 上受控拒（`research_questions_are_proposed_by_action`），`set_status` 推 answered 也不清等待集。
- **观察（本趟推得，未签）**：P2（stmt:000065）的两条假设都必要（强连通 ⇒ 连通且无桥；(S) ⇒ (T)）⇒ (S) ⟺ 连通 ∧ 无桥 ∧ (T) 为完整刻画，原『下一步 3』（减弱连通无桥）作废；必要性这一半只是本笔记里的初等推理，**没有在册命题**。

## 下一步

1. **接上下界**：把方向二的普通变体反例（连通 k-正则二分图族 + 奇 n k 偶的 girth≥5 构造）接过来；用平凡蕴含「(W) 不存在 ⇒ (S) 不存在」得到强连通变体的下界。若方向二已落命题，把那条命题号写进本节的四格目录。
2. **订正稿头标题**：请 B/F 把 f-proof-000001.md 与 f-proof-000002.md 的稿头标题与 `## 命题` 对齐（走 B 的优化副本或 F 重新渲染），免得下一趟按稿头认命题。
3. **加深（新方向）**：stmt:000065 的假设「连通无桥」能否减弱成「每边在三角形中」或「2-边连通」？这是可交 F 立项的方向（只给方向，不给号）。
4. **状态机交接**：q:000000 收口后 waiting_request_ids 应为空；下趟开工先看 research_questions 与本节。

## 附：收工门 blocker 清理（2026-12-22 第二趟，t-000589）

研究结论未动（stmt:000064/65/66/68 与 q:000000/q:000001 保持 answered）。四格 blocker 的处置读数：

- **dependency_face — 已清**（B t-000618，手稿 000051 同批）：`own.ingest_manuscript(mode=apply, target_stmt_id=000026, cells=['dependencies'])` 落 2 行（dep:000023 → stmt:000049，同族 dep:000038），并顺补 stmt:000033。
- **load_bearing/suspect_self_signed — 未清，卡在框架侧**（E t-000591 / t-000623，手稿 000047/000048/000049/000050）：
  · exp:000004：`out/experiments/000004/exhaustion.md` 档位已改 proof（sha 47e36acb…）与 `manuscripts/E/e-proof-000000.md` 一致；V 七项机械会审全过、判词「成立」三次，但 `verify_proof` 写盘确定性抛 `ValueError: negative shift count` ⇒ verifications 行与签信封都没落。
  · exp:000006：报告已改（sha b56a7607…，去掉程序里对不上的数字），既有 `manuscripts/E/e-proof-000001.md` E 侧无重落动作（`reserved_framework_artifact`）；该行不归本趟 E 实例 ⇒ 降档吃 `row_not_yours`。
- **v_sign_obligations — 部分清**（B t-000619，手稿 000051）：stmt:000033 重签成立（v-000005）、stmt:000045 已签已收录；stmt:000027 与 stmt:000034 重送 V 仍判有毛病（稿 sha 与 v-000002 逐位同，需新正文）；四条示例义务 t-000065/69/78/99 均 `item_state=block`（终态，须 M 用 `conductor.void_items` 撤），且 B 的 tasks 读面只给 visible-own（hidden_by_scope 616→619）。
- **下一步**：修 `verify_proof` 的 `negative shift count`（框架侧）后重送 exp:000004；exp:000006 需 M/B 决定改稿或如实降档；51 条 block 板项交 M 撤。

## 附三：v_sign_obligations 22 条收尾清账（2026-12-22 第三趟，t-000644）

- **22 条逐条有处置**（B t-000645／手稿 000053；筛法 data/tasks.json 的 action=notice ∧ called_by=V ∧ expects=work ∧ item_state≠done）：**13 条已签已收录**（证据 = 手稿 000053 列出的 stmt:000021/000023/000026/000028/000029/000031/000033/000036/000039/000040/000041/000042/000044/000045/000047；其中 stmt:000033 V 重签 v-000005、stmt:000045 signed+submitted via=ingested_to_ledger），**9 条按 abandon 四档放弃、覆盖 6 条命题**（如 stmt:000027、stmt:000034）。
- **关键读数（本趟新证）**：abandon **没有**把 block 义务作废 —— 6 次 abandon 调用后回读 data/tasks.json，那些项 item_state 仍 block、item_close 空、status 仍 block（框架回 problems「已经到过 block（不许倒退或重复迁移）」）。22 条义务的板项状态未变，清账要由 **M 用 conductor.void_items 撤项**（它们的 parent 是 t-000001，D 不是直接父代理）。
- **exp:000004 / exp:000006 再探（E t-000648／手稿 000054）**：void 通道（status=voided + void_reason*）与 evidence_kind 降级（proof→cross_check）两条路都被 `row_not_yours` 拒（000004 归 instance_code='t-000180'，000006 归 t-000311）；table.get 对两行回 row_not_visible。现行读数 status=active、evidence_kind=proof。`scripts/repair_exhaustion_self_endorsement.py` 与 numericproof.exhaustion_backing 不在工作区（fs.search *.py 零命中）⇒ 框架侧。verify_proof 的 ValueError: negative shift count 未重试（已复现三次）。**结论：卡在框架侧**（行归属 + verify_proof 崩溃），无合法写路。
- **研究结论未动**：stmt:000064/65/66/68 与 q:000000/000001/000002 保持 answered。
