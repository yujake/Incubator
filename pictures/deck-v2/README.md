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
- 收工门：7 pass（contradictions / load_bearing / delivery / user_pending / substance / acceptance / artifact_ledger）+ 1 na（literature_pending）；`can_close=false`，唯一 blocker `v_sign_obligations`（f-proof-000018 有 V 成立签但无 statements 行能收）；M 已交 final，`run-agent` exit 5。
- 因此 **未替换 demo/my-research-6**：重跑没有达到「正常收工」，按业主口径不强行替换；成品 deck 与 demo 仍分开。`projects/my-research-7` 作为本次实证原盘保留。
- 收口期间另发现并修复 1 条产品缺陷：`obligations.resubmit_cleared` 不认「已明确放弃的命题」，导致弃题后 fix 义务永久 `blocked_pending_fix`；见提交「待修义务：已明确放弃的命题…」。
