# exp:000025 的数值实验读数（作者：E）

- 命题：sec_5.tex 的 lem:indeg_bound 两见证者段落所用的聚合整数约束组（m≥1, ell≥2, b+m≤D−4, b≤ell+|Y|−1, b+m≥|Y|+4, t=b+m−|Y|−4≥1, 2t≤D−ell−2|Y|−7, t≤D−|Y|−8, t≤ell−4, pool≥0, r≥0, 位置约束）在 D≥7 的每个整数格点上都无整数解（即该聚合组本身给出矛盾）
- 命题键：hstar-indeg2-two-bc-witness
- 程序：code/exp/exp-000025.py（sha256 e9acdb113c793e99）
- 搜索空间：{"not_a_proof": "搜索只覆盖聚合不等式的整数格点，不覆盖图；因此这一条最多是 strong_conjecture / cross_check", "space": "对每个 D∈[7,45] 枚举整数格点 (b,m,ell,Y,p)，带 p=0 无损（p 只经 r=D-m-p-ell-Y 与 q=m+p 出现，p 增只收紧两条位置约束）；再用 (D,ell)->(D+1,ell+1) 的单调抬升把 D>=46 归约到扫描区间内", "why_p0_wlog": "p 增大只会让 r 变小、q 变大，r>=0 与 a* 位置约束都更紧，所以存在某个 p 可行 <=> p=0 可行"}
- 结论：refutes（档位 cross_check）
- 读数落点：out/experiments/000025/exhaustion.md

## 程序设计思路

按 D 递增逐格点枚举 (b,m,ell,Y)（p=0 WLOG），每点是 12 条整数不等式的可行性判定；不可满足时用逐条删除法给极小冲突集，可满足时给显式标号布局（a*,b*,c*,y1,y2,d1,d2,L_{>=c*} 的取值与逐条余量）

## 穷举论证

D 从 7 到 45 每个整数都跑满；每 D 的格点数为 (|Y|+2..D) × (ell 2..D) × (b 0..min(D,ell+|Y|-1)) × (m 1..D-4-b) 的乘积之和，脚本逐点回报 scanned。剪枝理由：b>ell+|Y|-1 与 b+m>D-4 两条上界由约束本身给出，先剪不丢解（被剪点必违反这两条之一）

## 运行环境

Python 3.11.4；exit_code=0；runtime=2.109s

作者：E
