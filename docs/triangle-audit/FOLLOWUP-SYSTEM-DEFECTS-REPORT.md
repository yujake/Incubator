# 两个系统缺陷的查修报告（2026-12-23 下午）

用户指出两件事是系统缺陷：①「论文附录对应表对概念类的 File 没有写」；②「MAPPING.md 随读者 Lean 档位漂移」。
本报告按 R1 先取证、后修，再真机复验。最终关闭会话：`triangle-repair12`（13:23:34 → 13:35:02，exit 0）。

## 一、概念/定义行的 File 为空

### 现场（修前）
- `out/package/mapping-appendix.tex` 的 7 条 definition 行最后一列是 `& {\raggedright \texttt{}\par}`（空）。
- `out/package/MAPPING.json` 的 7 条 `kind=definition` 行 `file` 全是 `""`（def:oriented 000071 / def:digraph 000003 / def:triangle 000005 / def:sct 000022 / def:independent 000047 / def:orientation 000049 / def:regular 000072）。
- `PM.mapping_cells(root, statement_id="000071")`：`cells.file == ""`，`sources.file` 原文「定义行没有证明稿 ⇒ 这一格不适用（可留空）；定义正文在台账那一行的 `statement_full` 里…」。
- `_appendix_file_cell` 对 `not manuscript_required(row)` 直接 `return str(row.file or "")` → 空。

### 根因
`file` 的口径只对「证明稿/实验程序」定义；定义行被当成"没有证明稿 ⇒ 不适用"，`mapping_cells` 教 G 留空，`write_mapping` 不补，附录渲染对定义行也没有回落。三处同向把概念行 File 留成空白。旧测试（`test_appendix_file_column_*`、`test_gmap... f`）也把「定义行可无 file / 空就是空」写成了契约。

### 修法（不改 gate 判据，只把定义行的 File 填成定义所在正文）
- `mapping_cells` 定义行：按正文里该 label 的定义环境给 `file = env.file`（正常是 `main.tex`），source 写明「正文 main.tex:行 的定义环境——定义行没有证明稿，file 指定义所在的论文包内正文文件」；正文环境读不到时才退回已有值/报缺。
- `write_mapping`：定义行 `file` 为空时补 `PC.TEX_NAME`（`main.tex`）；显式给了的照入表（仍由 `_row_checks` 核）。
- `_appendix_file_cell`：定义行返回 `row.file or main.tex`（旧表空值也回落，不再印空；依然绝不把历史证明稿印给定义行）。
- 附录说明段（EN/ZH）：补「概念/定义行没有证明稿，File 是定义所在正文 main.tex」。
- `parse_rows` 仍接受未填 `file` 的定义行（模型可省略，写侧补）；坏路径仍红。
- 测试：新增 `test_g_definition_rows_get_the_stating_tex_file`；更新 `test_f_definition_row_does_not_print_a_proof_manuscript` 期望 `main.tex`（仍不等于历史稿）。

### 真机修复与复验（triangle-repair12）
- G 先 `doc.mapping_cells` 抽核 000071 → `file=main.tex`、来源写正文定义环境；按现有 12 行 + path_order 重写：`MAPPING.json` 8086 B（`lean_enabled: true`、7 条 definition 全 `file=main.tex`）、`MAPPING.md` 7856 B、`mapping-appendix.tex` 5783 B（7 条 definition 行 File 均印 `main.tex`）。`mapping_reading`（Lean ON）= pass/problems=[]。
- `doc.paper_compile`：`main.tex` 未变（39,941 B，sha `06bc77f2…`）；`main.pdf` **10 页 / 254,085 B / sha `69b566bec3601931393b3bc756f6b4db491ecffb3453c6795e1dc90926e9b2f1`**；`COMPILE-RECEIPT.json`：pages=10、pdf_bytes=254085、tex_sha256=06bc77f2…、pdf_sha256=69b566be…；`ACCEPTANCE.md` 7,333 B 刷新。
- H：round 7 `成立`（13:30:13）核过概念行 File=main.tex 与新附录；`documents.000002` accepted / reviewed sha 06bc77f2…。
- M：`conductor.closing(goal_met=True)` 13:34:25：**can_close=true**、failed=[]、unknowns=[]、7 pass + 1 na（load_bearing）、machine_pass=false（仅 na）、mapping pass、retire clean、programs stopped；exit 0。

## 二、MAPPING.md 随读者 Lean 档位漂移（系统缺陷）

### 现场
- 同一份 `MAPPING.json`，`render_mapping_markdown(rows)` 在 `AGENTFLOW_LEAN_ENABLED=1` 与 `=0` 下不同：仅空 `lean_file`/`lean_target` 两列的占位不同——Lean ON 印「（没填）」（12 行渲染 4716 B），Lean OFF 印「（未开 Lean）」（4836 B）。
- `_md_reading` 用读者当前开关重算应然文本，`sync_markdown` 也一样。G 在 Lean ON 写出的 md 被一次 Lean OFF 的 `sync_markdown` 覆盖；随后 Lean ON 的 closing/H 报 `md_drifted`，而 Lean OFF 的探针看 pass。

### 修法
- `MAPPING.json` 顶层记录生成档位 `lean_enabled`（`write_mapping` 写入；`LEAN_MODE_FIELD`）。
- `mapping_reading` 的 `_md_reading` 按 json 记录的档位渲染对拍（不再看读者环境）；`sync_markdown` 也按记录档位重生成。
- 旧包没有该字段：接受两种占位渲染中的任一种（仅占位等价，其余逐字比）；手改一个字符仍 `md_drifted`。
- 测试（`test_mapping_names_the_lean_artifact.py` 新增 3 条）：Lean 开写→Lean 关读 pass 且 off 下 sync 字节不变；反向 Lean 关写→Lean 开读 pass；旧包缺字段两档都接受；手改仍 drifted。
- 实机：`mapping_reading` 在 `AGENTFLOW_LEAN_ENABLED=1` 与 `=0` 下均为 `state=pass problems=[]`；`MAPPING.md` 在 Lean-on 下字节不变。
- 没有放宽判据/测试断言，没有改 prompt/golden（仍 p410）；本轮没有新增 FC-27 受保护文件（仍 8 个需 2 名 reviewer）。

## 三、全量验证

- 测试数：16,688 → **16,692**（+4 回归测试）；`test_reading_map` 12 passed、reading map 行数（paper 9098）与 headline 更新；lint 0 error；gmap/appendix/mapping/lean-artifact 定向批全过。
- **B2**：**B2 run `b2-20261223-143939`（14:39:39 → 15:22:27，HEAD `22a2c7b0`）exit 0 全绿**：observed=expected=**16,693**，passed=**16,676**，failed=**0**，errors=0，skipped=17，8/8 分片 rc=0/ran，plan sha `04213dd3a4906ae5…`，树 pre==post==post2（status 0 / diff 0），exit=0。
- 提交：`d7366ed4`（代码+测试+READING-MAP，5 files）→ `fa76c85d`（demo 最终导出 + README/audit 文档）→（B2 结果 docs-only 提交见下）；push origin/master。
- 终态：HEAD 以最后 push 为准；工作树干净；FC-27 人审仍未走（8 文件，2 reviewer）；残余与首次 repair 报告相同（machine_pass=false 仅 na；statements_unsigned=2 unreadable + 4 drafts 等）。


## 四、随后追加：M prompt p411（用户新指令，2026-12-23 下午）

用户担心 M 为减少 pending 项而随便放弃任务，要求在提示词里说清：不可轻举妄动、不得终止真研究、不得认为
pending 数量多就是坏的、能放弃的只有重复劳动、算力充足不要害怕多开子智能体。

- 已重写 M 技能「交差之前：全量看 pending」为「分诊是排优先级，不是清债」（agent_skills.py）：
  pending 多不是坏读数；不可轻举妄动、不得终止真研究；能放弃/撤销的只有重复劳动；
  算力充足，不要害怕多开子智能体（按写集分波、`summon_many` 多实例并发）；旧「边角概念/旧证据/
  未引用旧稿/凑数项 ⇒ 优先放弃」删除；保留 adopt_claim / 独立必要性判定 / can_close·machine_pass 纪律。
- prompt p410 → **p411**：digests/goldens/PROMPT-HISTORY/ROLE-GUIDE/F 字面/warm/pins/facts 重冻；
  M_policy 未动；M_prompt 字数线仍过；键集仍 15 格。
- 新测试 `test_m_prompt_protects_real_research.py`（1 条）逐字守渲染后的 M prompt；收测 16,692 → **16,693**。
- **真机无 p411 后新跑**：上述 repair12 真机仍是 p410；p411 是教法/重冻改动。
- 追加 B2：run `b2-20261223-134626`（HEAD fa76c85d，16,692）红 1 —— 把 File 说明加长后英文附录
  note 到 699 字超 600 上限；已把英文 note 缩到 588 字（中文 288 不变），未放宽上限；随后再跑
  full B2（expected 16,693），结果见下。


## 六、repair13 维护收尾（2026-12-23 16:01）

p411 把英文附录说明缩到 588 字后，工作区旧附录触发 `mapping_paper_mismatch`；repair13 重渲染 `mapping-appendix.tex` 5,672 B、重编 **10 页 / 253,786 B / sha `40a010ac…`**、receipt tex `06bc77f2…`/pdf `40a010ac…`/pages 10/bytes 253786；ACCEPTANCE 刷新到 **8,480 B**（P3 proof_no=1、P4 conjectures 17、P6 attack_plans 16、P9 statements_unsigned 2 [000065/000068 unreadable] + unsigned_manuscripts 4、P11 H round8 成立 15:41:06、欠账重写）；H round 8 成立；M `conductor.closing(goal_met=True)` 16:00:50 → **can_close=true**、failed=[]、7 pass+1 na、exit 0；tasks 1235、spend $17.90。triangle 工作区维护完成并替换 `demo/orientation-7`（字节一致）；`demo/` 仅留 `my-research-6/`、`orientation-7/`、`PAPER-WALKTHROUGH.pptx`；文档移至 `docs/`。
