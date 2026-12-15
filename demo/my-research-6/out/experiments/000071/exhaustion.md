# exp:000097 · Lemma B (B1)(B2)(B3) 中间密度带有限搜索报告

- 实验行：exp:000097（claim_key=lemma-b-midband-b123-n16，method=numeric，result=supports，exit_code=0，runtime=0.5s）
- 程序：code/exp/e_b123_v4.py（sha256 前 16 位 f637bb0ae80b61e0）；判定器与图构造在 code/exp/e_b123_v3.py（运行时 exec 载入，sha256 2cdf8aa56fa0447abb341828be3cf8ddd71cafb129293be95421dbb5ff371097）
- 原样输出：out/exp-logs/exp-000097.log
- 判据原文：manuscripts/F/f-proof-000010.md（Lemma B，V 判成立，正文 sha c4e782d4…）
- 作者：E

## 搜索空间

格集由严格不等式现算：n<=16、n/2 < k < ceil(2n/3)、nk 偶、k>=3 ⇒ 11 格：
(7,4) (8,5) (10,6) (11,6) (12,7) (13,8) (14,8) (14,9) (15,8) (16,9) (16,10)。

每格的图族构造尝试（至多 8 次）：circulant(n,k)、IB 图（独立集 n-k 与 B 全连 + B 上 (2k-n)-正则）、6 张固定种子随机 k-正则图（RNG 种子 20261209）；按 WL-1（3 轮）键去重，只保留连通且无桥的图。

实跑读数（必须如实写）：**每格 graphs=1** —— 即去重与过滤后每格只剩 circulant 一张图进入判定。因此本跑的 SAT 读数只覆盖 circulant 族，不覆盖该格全部 k-正则无桥图；后一半是未核到，不是无解。

每格图内三角形总数（脚本现算，ntri_in_graph）：7 / 16 / 30 / 33 / 48 / 78 / 84 / 112 / 90 / 112 / 160。

## 穷尽的判据

exhaustive 明确为 false：这是抽样图族上的数值实验（method=numeric），不是穷举证明，等级最多 strong_conjecture（历史列 cross_check）。

**对每张固定图的判定是完备的**，论证如下（WLOG 两步 + 剪枝不丢解）：
1. 可取 F 恰为入选三角形的自由边集合：多余的自由边只会减少允许三角形集，不会增加可解性。
2. 可取 T 为覆盖极小族：删掉冗余三角形仍满足 B1/B2/B3。
3. 于是 DFS 在「取未被覆盖的顶点 v → 含 v 的三角形 T → T 的一条边作自由边」上分支；任一合法解都存在一个含 v 的三角形，故分支不漏。
4. 剪枝：新三角形含 >=2 条已在 F 中的边 ⇒ 必违 B2；新三角形含任何已选三角形的非自由边 ⇒ 必违 B3(a)。这两条剪枝只删必错的解。

这一版修了什么（可复跑的缺陷记录）：exp:000095 的独立核验器 check_b123 抓到旧 decide 只挡「新选自由边」、不挡「新三角形含已选非自由边」，产出 B3a 违规的假见证（n=7,k=4 读数 checker_fail=['B3a',true]）；已改为整体检查 any(g in blk)。exp:000096 的 B3 负控被拒理由读数是 B1（覆盖不足）而非 B3a，属无效负控；本版负控从完整见证出发，要求 why 恰为 B3a。

## 边界处理
- n 的上界：n<=16（本次口径）；n 的下界由 k>=3 与 2k>n 联合给出。
- 区间端点：k = n/2 与 k = ceil(2n/3) 两侧都**不含**（严格不等式）；读数里的 11 格即此口径，边界格 (12,8)、(15,10) 等不计入。
- nk 奇偶：nk 奇时不存在 k-正则图，直接排除。
- 极端构造复核：G15（n=15、k=8；I 为 7 元独立集、B={x_j,y_j}、全 I×B 边 56 条 + 配对边 4 条）单独跑判定，读数为 SAT：28 个三角形，见证 7 个三角形 {i,x_j,y_j} 与 F=4 条，checker=[true, ok]、orient_ok=true。**它没有判 UNSAT，故不触发「搜索有 bug」这一档。**

## 逐格结论（三态）

11 格全部 SAT（在 circulant 一张图上成立），见证已由 check_b123 复核、并按 Lemma B 第 2/3/5 步重建定向、逐顶点核长度-3 有向圈覆盖（orient_ok=true）。无 UNSAT 格。
UNKNOWN（未核到）：每格除 circulant 外的其余族成员（IB、随机正则）在本题的去重与过滤后没有进入判定集；这一档缺的是图族覆盖，不是判定器。

## 负控（三条，全部被拒）
- B2_drop_free：[false, B2_c0]（丢一条自由边 ⇒ 该三角形 0 条自由边）
- B2_extra_free：[false, B2_c2]（多给一条自由边 ⇒ 该三角形 2 条自由边）
- B3a_shared_nonfree_full_witness：{rejected: true, why: B3a, shared_nonfree_edge: [1,2]}（从完整见证加一个恰有 1 条 F 边、且含已选三角形非自由边的三角形 ⇒ B2 仍通过，唯一可拒因是 B3a，实际拒因正是 B3a）

## 档位
本报告不主张穷举证明；exp:000097 的等级是 cross_check / strong_conjecture，结论只写「在 circulant 族上 SAT」。
