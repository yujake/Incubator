# 修稿要点 A（义务板项 t-000222 / 命题 stmt:000001）

## 义务与判词
- 义务板项：`data/tasks.json` 里 `task_id = t-000222`（input_key `fix-defect@000001@26d3a2cf…`，role F，item_state block）；detail 正文即义务原文。
- 手稿：`manuscripts/B/b-proof-000001.md`，正文 sha `26d3a2cf8591c8356a63f5d1a0a85a7b03124b5c6e284852c9d7f6dbf7deab0f`（我这一趟 fs.read 读到的那一版）。
- 命题：`stmt:000001`（4≤n≤7 顶点简单连通无桥图的 (W)/(S) 刻画；现 kind=conjecture、grade=strong_conjecture，数值依据 exp:000001）。
- V 判词：`verifications/000001.jsonl#v-000005`（defect_step=2，fault_kind=math，kind=「无依据的穷举步骤」，verdict=有毛病）。

## findings 原文（error）
第二步起以一次穷举核查作为 (c)⟹(W)、(c)⟹(S) 的全部依据，但正文只给出 code/exp/exp-000001.py 与 out/exp-logs/exp-000001.log 的转述，未给出或登记可供会审的原始程序、日志及穷举报告；`## 依赖` 也为空。因而无法核验图册完备性、576 个图的搜索空间、节点预算/解数上限下是否穷尽，以及 undetermined 为零这一关键读数；第四步由这些读数推出蕴含关系因此没有可核依据。需补上可读的程序、日志与穷举报告（或登记相应在册依据）。

## 我这一趟的盘上现读（供参考，不是命令）
- experiments 000001 行存在：method=numeric，code_path=`code/exp/exp-000001.py`，code_hash=`0a7566b3bf9e53eeb8141c7db1f6988646866448923cfb7000acd9413683e396`，exit_code=0，artifact_paths=[`out/exp-logs/exp-000001.log`]，result=supports。
- 该行 observations 自报缺 design / enumeration / search_space 三格，且没有 exhaustive 标记。
- `out/experiments/000001/exhaustion.md` **不存在**（out/experiments 下只有 000004、000006、000007 三个子目录）。
- 手稿里第四步已把 k 定义清、也已写明「(W) 的解没有再单独跑独立核验」，即 v-000001 / v-000002 的旧缺陷看起来已改；v-000005 是当前仍开着的缺陷。

## 可试的路（路子你自己定）
1. 把第 2–4 步的穷举断言改成有在册落点的表述：点名 exp:000001 的 code_path / code_hash / exit_code / 日志路径，并把它写进 `## 依赖`；同时删掉支撑不了的「没有悬而未决的情形」类断言。
2. 若该实验行读数不足以支撑穷尽性，就如实退回「这是数值实验（cross_check）的读数、不是穷举证明」，让结论强度与证据相称。
3. 若确实需要一份新的穷举报告才能修，请如实回报卡在「须由 E 重出该实验的穷举报告」这一步，不要硬写。

## 硬约束
- `## 依赖` 段：正文用到的在册定义 / 命题，一行一个 `stmt:` 号 + 用在哪一步；正文没引就如实写空表。
- 改完请**你自己**把稿重送 V 审（F→V 是你的边）拿干净的「成立」，把签与 verifications 行落盘；V 签不经 D、也不经 M。拿不到就如实回报。
- 若你这一面写不进 `manuscripts/B/` 下的稿，就把改好的正文落在你自己的证明稿（`manuscripts/F/f-proof-<号>.md`）里并在回执里点名，我替你携带给 B。
- 不要伪造签、不要把没修的说成修好。

## 回执要给的
改后稿 sha / V 的 verdict 与 verification_id（或卡在哪一步）。
