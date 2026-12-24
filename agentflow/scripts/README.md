# scripts/ —— 长期工具（不是某趟真机的取证）

`AGENTS.md` R2 把一次性探针、读数导出放在 `temp/`（不入库、允许被清）。
反过来说：**凡是会被重跑第二次的东西，就不许只活在 `temp/`** —— 它必须在这里，
带 `--help`、带退出码、带一句用法。

共同约定（与仓库三态纪律同一条）：`0` = 查过、一致；`1` = 查过、不一致；
`2` = 没查成（读不到 / import 不了）。**没查成不是一致。**

## 按用途分组

| 用途 | 脚本 |
|---|---|
| **门禁** | `noai_gate.py`（FC-27 禁改区门）、`lint_rules.py`（R001–R012 机械规则）、`release_check.py`（发布前一键检查） |
| **发布 / 重冻** | `refreeze_goldens.py`（重冻两份"面"快照，**禁改区动作**）、`golden_diff.py`（逐格 diff，重冻前必须看过）、`recompute_prompt_digests.py` |
| **审计 / 读数** | `recon_b.py`（真机一趟之后七项对账，口径见 [`RECON-B.md`](RECON-B.md)）、`check_wellformed.py`（产物畸形，逐类给出文件/位置/逐字读数）、`check_doc_refs.py`（文档与注释里的行号/`文件::符号` 指路：行号报 info 并给符号化建议，死引用退出 1）、`sign_audit.py`、`verify_audit.py`、`usage_ledger_audit.py` |
| **存量修复** | `repair_exhaustion_proof_exit_code.py`（把"穷举 + proof + 跑崩/没结论"的行降成 `cross_check` 并写 `observations.evidence_downgraded_why`；缺省 dry-run，`--apply` 要 `--backup-dir`，一笔事务 + 逐条回读；不重跑任何程序）、`repair_exhaustion_self_endorsement.py`（穷举报告的自我背书修法：缺省 dry-run，`--apply` 先快照再逐条回读） |
| **真机 / 证据** | `seed_corpus.py`（种子包清点与按 manifest 复算）、`manuscripts_query.py`、`pytest_all.py`（分 N 路并行全量，**需本机有 `tests/`**：tests 不随仓库交付）、`warm_prompt_cache.py` |
| **签字 / 登记** | `noai_batch_sign.py`（批量签字前端） |
| **代码整理** | `safe_comment_fix.py`（清理成对强调标记，FC-27 默认跳过）、`docstring_patch.py` |
| **交付面自检** | `check_three_cells.py`（三格现算：`>800` 行文件 / `>200` 行函数 / 重复 docstring 段，超脚本里的基线即 exit 1；基线常量 2026-11-22 = `72 / 95 / 2`，只许下调） |
| **交付面自检** | `check_lint.py`（包一层 `lint_rules.py`：`error>0` ⇒ 1，扫描失败 / 根不在 ⇒ 2；不重写规则） |
| **交付面自检** | `check_closing_gate.py --workspace <ws>`（八格现算，复用 `agentflow.closing`；0 可交付 / 1 被拦住 / 2 没查成） |
| **交付面自检** | `check_landing_gates.py --workspace <ws>`（`data/` 非表文件 · `manuscripts/` 无正文 · `reports/` 旧布局 · `library/` 未登记文件） |
| **交付面自检** | `check_declaration.py --workspace <ws>`（`RELIABLE-REFERENCES.json` 识读 · 声明为空的目录 · `reference/` 份数 · 游离文件） |
| **交付面自检** | `check_doc_numbers.py`（手写文档里的关键当前事实 vs 代码现算：p411、角色/动作/表/收工门八格五态、CLI 四组 30 命令、九页十路由、40 API=29+11、工具 129/126 等；0 全一致 / 1 有过期 / 2 没查成；只读，`--json` · `--selftest` 验三态） |
| **交付面自检** | `check_all.py`（一条命令跑完上面这些门：三格 → lint → 摘要/版本 → eol → 收集期 → 三条快照 → 文档数字 → 五条自检工具；每项一行 `[ok|FAIL|SKIP]` + 总表；0 全过 / 1 有失败 / 2 没查成；`--json` · `--only <项>` · `--slow`（全量 pytest 默认不跑）· `--selftest` 验 a–d） |

## 高频几条的用法（在 `agentflow/` 下）

```powershell
python scripts/noai_gate.py --git --since HEAD~1      # 0 clean / 1 命中需人审 / 2 没查成
python scripts/lint_rules.py                          # 机械规则；--strict 把 warning 也算失败
python scripts/refreeze_goldens.py                    # 只报差异；--write 才重冻（禁改区，需人审）
python scripts/golden_diff.py                         # 两份快照逐格 diff（人读）
python scripts/recon_b.py --root projects/<ws>        # 真机一趟之后的七项对账
python scripts/check_wellformed.py --root projects/<ws> [--kind ...] [--json]
python scripts/seed_corpus.py --verify                # 按 MANIFEST.json 重算 sha256/字节/抽读
```

## 判据面（新增脚本时要一起改的地方）

`tests/test_temp_is_not_a_workshop.py::test_scripts_tools_answer_help` 会逐个跑
`SCRIPTS_TOOLS` 那张表里的 `--help` —— 新增长期工具时把它加进那张表，否则它会从判据面上消失。

## 已退役（2026-12-24 文档改写）

`recompute_map_headline.py` 与 `render_registration_skeletons.py` 已删除，`check_doc_numbers.py`
的 `--write` 也已退场：

- `READING-MAP.md` 改为手写的代码阅读地图（不列逐文件行数），旧「开头四格」重算不再适用；
- `DEVELOPMENT-SPEC.md` §17.1 的「账骨架」过程元话语不再进文档，渲染入口随之删除；
- 文档全部改为手写凝练版：**不再有脚本生成/覆写 docs 的入口**。数字核对只读；
  文档是事实来源之外的地图，改文档请按 `DEVELOPMENT-SPEC.md` 的验证方式核对源码。
