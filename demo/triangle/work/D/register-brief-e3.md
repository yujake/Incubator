# 递交要点：把 E 的穷举手稿递给 B 收录（板项 t-000675）

- 来项：板项 `t-000675`（来自 E，kind=notice，expects=work）。
- 实验行：`experiments` 表的 `exp:000008` —— method=exhaustive_search，evidence_kind=proof，result=supports，exit_code=0，code_path=`code/exp/exp-000001.py`，code_hash=`0a7566b3bf9e53eeb8141c7db1f6988646866448923cfb7000acd9413683e396`，artifact_paths=`out/exp-logs/exp-000008.log`，certificate：n_cases=576，n_range=[4,7]，by_n={4:3,5:11,6:60,7:502}，counterexamples=0，undetermined=0；observations 内 design / enumeration / search_space 齐、exhaustive 标记齐。
- 手稿：`manuscripts/E/e-proof-000003.md`（盘上存在，sha256 `4e34336f164cd33682ee8f4072c93810d88f910301f542f07d0c810825b0c44d`，bytes=4502，mtime 2026-12-22T23:53:16）。
- 命题（claim，摘自 exp:000008 的 claim 字段）：设 G 为 4≤n≤7 顶点的简单连通无桥图；则 (W) G 存在全局三角定向（每顶点属于某个有向 3-圈）当且仅当 G 的每个顶点都属于某个三角形；(S) G 存在强连通全局三角定向当且仅当 G 的每个顶点都属于某个三角形。
- 要 B 做的：按 B 自己的收录口 `register_statement` 走，**只递指针**——`proof_manuscript` 给 `manuscripts/E/e-proof-000003.md`，出处给 `exp:000008`；不要由 你 内联命题正文/证明正文，也不要传 `kind`（B 按手稿的族判）。
- 两点请 B 自己核（不是我替它判）：(1) 该手稿是 `e-proof-` 族（穷举型），按政策这一族要 V 签 —— 请核 `verifications/` 里有没有盖住现行手稿 sha 的「成立」签；没有的话如实回报缺哪一格（V 的送审走 E→V 的边，不经 D）；(2) 同一 claim_key `e-atlas-n7-ws` 上已有一条早先登记的猜测行（stmt:000001，来源为 e-num-000001.md）—— 是不是同一命题、该更新既有行还是新落一行，由 B 按规范化 statement 查重口径判，并回执说明。
- 回执：B 收录回执（stmt 号 / duplicate 与否 / 等级 / route 或卡在哪一格）。
