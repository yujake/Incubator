# deck-v2 — 《系统功能与核心优势》演示文稿（v8，17 页）

2026-12-17 重写，对应仓库交付的 `agentflow_系统功能与核心优势_对比实证.pptx` / `.pdf`。

## 与上一版（v7）的区别
- v7 是"把内容画成整页图片、幻灯片只留 30–70 字"的图版式；v8 回到**原生可编辑的演示文稿**：标题、正文、表格、卡片、代码块都是 PowerPoint 文本/形状，可直接改。
- 内容以当前系统实现与本次真实运行为准：11 角色 / 68 动作 / 130 工具 / 16 表 / 8 格门；五元位与等级；V 签绑正文 sha；H 审稿闭环；八格五态；事件重放/继承/自愈；Lean 4 与穷举证书两个 theorem 入口；本轮 16,381 条判据与 p391。
- 对照从"古法 vs 新法"的口吻改为**同题两次真实工作区的证据对照**：旧流程（2026-07 历史工作区，论文标题/摘要口径、review 待办、文末参考文献）vs agentflow 本次 my-research-7 重跑（MAPPING、V 签、H 轮次、八格门读数）。
- 每页附讲稿备注（含数据出处、可复算命令与口径说明）。

## 文件
- `cover_bg.jpg` — 封面深色「证据星座」底图（3200×1800，Pillow 生成）
- `k4_deck.png` — 同题案例的 K4 定向示意图（Pillow 生成，透明底）
- `deck_lib.py` — 主题与 python-pptx 工具层
- `build_deck.py` + `slides_tail.py` → `build_full.py` — 17 页生成脚本（合并版）
- `collect_facts.py` — 从 `projects/my-research-7` 收集本次收工读数并写 `facts.json`；`build_full.py --final` 覆盖仓库根的 pptx

## 重跑（在本仓库根，需 python-pptx / Pillow / pypdf 的 Python 环境）
```
python temp/pptrework/collect_facts.py        # 事实源（若保留 temp 工作目录）
python temp/pptrework/build_full.py --final
```
本次使用 DSH 自带 Python（3.11 环境，含 python-pptx 1.0.2 / Pillow 12 / pypdf）；所有文字与数据来自工作区现算，未使用旧 deck 的 v7 图版。

## 2026-12-17 最终读数与状态（与 v8 成稿同批）

- 论文：H 第 26 轮终审「成立」；documents.status=accepted；reviewed sha `2fcdc7d7…`；8 页。
- 论文结论：Theorem 3.4（stmt:000204）与 Proposition 3.1（stmt:000064）为已证（V 签）；原 thm:main / even / odd 撤为 Conjectures；3 个猜想在论文中明示未证。
- 收工门（收口前）：7 pass + 1 na，唯一 blocker `v_sign_obligations`（f-proof-000018 有 V 成立签但无 statements 行能收）；`run-agent` exit 5。
- 收口修复后（最终读数）：① `obligations.resubmit_cleared` 认 abandoned（验收 6/8→7/8）；② B 落稿换载体校验 proof_sha（不再把 V 签对错）；③ 秘书「改述版碰上 abandoned 旧行另立一行」+ register 不再把 abandoned 当 redelivery；M 派 B 子代理把 F 的改述版正确稿登记为 **`stmt:000402`**（theorem/active，proof_sha `da9f…`，grade `pre_theorem`，reviewed 真，V 3/3 成立签）；重跑 closing：八格 **7 pass + 1 na（literature_pending）· 0 fail · 0 unknown → pass（exit 0）**，`can_close=True`、retire 干净；M 在收口趟被优雅叫停（`exit 4`）。
- 论文仍为 H 已接受的保守降级版（8 页；thm:main/even/odd 为 Conjectures）；`stmt:000402` 已入台账但未写回论文/MAPPING，**demo 暂未替换**（待 G 依 000402 恢复定理）；demo 旧 my-research-6 论文（accepted 10 轮）经复核漏审了同一处定义缺口（f 在 𝒢=∅ 时未定义），不是实质数学错误。
- 收口期间产品修复：提交 `e5669c85`（弃题清修复义务）、`1c6b18f4`（换载体 sha 守卫 + 改述版另立新行，含 6 条新判据）、`b12fbc01`（p392：G→D 数学归口、D 手册 B 证伪通道、M 三条处置路）；原盘 `projects/my-research-7` 保留。
