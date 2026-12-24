# tools/ —— 发布门与一次性探针（与 `scripts/` 的分工）

> 同是"脚本"，两个目录的定位不同：
> **`scripts/` = 长期工具**（会被重跑第二次、带 `--help` 与退出码、有判据盯着）；
> **`tools/` = 发布门的编排层 + 一批一次性探针**（探针保留是因为它们复算过历史读数）。

## 谁读

要跑发布门、要复核某个历史读数、或要改门本身的人。
注意：本目录里有 **FC-27 禁改区**文件（`release_all.py`、`run_each_test_file.py`、
`coverage_zero_test.py`、`vocab_census.py`），改它们要 2 名 reviewer（见 `../AGENTS.md`）。

## 文件

| 文件 | 是什么 |
|---|---|
| `release_all.py` | **一键发布检查的编排层**：把全部门串成一条命令并做三态汇总（0 pass / 1 fail / 2 unknown）。`--skip` 的步骤记 `unknown`，不记 `pass` |
| `run_each_test_file.py` | 发布门的 `per-file` 步：逐文件跑测试，把"顺序依赖 / 跨文件状态泄漏"变成可判定的门。**需本机有 `tests/`**：tests 不随仓库交付（业主 2026-11-21 裁定），缺目录 ⇒ `unknown` |
| `coverage_zero_test.py` | 发布门的 `coverage` 步：按 AST 分档找出"零直接测试"的公开函数 |
| `frontend_gate.py` | 发布门的 `frontend` 步：类型检查 + 构建 + 产物新鲜度 |
| `eol_gate.py` | **发布门的 `eol` 步**（`release_all` 的最后一步）：读 `git ls-files --eol`，抓「入库是 LF、盘上被写成 CRLF」的潜伏漂移（折平后与 HEAD 同字节 ⇒ diff 与换行判据都看不见这条）；三态 `0/1/2`，缺 git / 不在仓库里 ⇒ `unknown`，不是 pass |
| `verify_role_specs.py` | **只读**核对 `docs/ROLE-SPECS.md`：§2 逐角色动作数 / §4 召唤边 / §5 写集与代码现算对拍（动作 68、M 可召唤 57、边 32）；并保留 `live_tool_face()`（全仓唯一的工具面量法）。**没有 `--write`**：docs 是手写文档，不提供覆写入口 |
| `write_lf.py` | **写盘一律 LF 的落盘函数** `write_lf()`：先 `encode` 再 `write_bytes`，不经过文本层、平台不翻译换行；`python tools/write_lf.py` 跑自检。lint 的 `R012` 报错文案指到这里，产品代码不 import 它 |
| `vocab_census.py` | 受控词表普查（lint R011 的实现本体） |
| `repo_survey.py` | 仓库体量巡检（只读）：多大、哪里在长、注释够不够 |
| `make_demo_dataset.py` | 造一个"够丰富"的演示数据集，用于端到端验证 C/D/pipeline |
| `inspect_pipeline.py` | 流水线结果速查（问题表、报告表、D 报告里的证据片段） |
| `smoke_real_provider.py` | 真实网络冒烟：只做搜索，不下载 |
| `probe_*.py` | 历史探针：AMS/arXiv 下载行为、OCR 链路、缺口台账与提交、rebuild 丢字段… 每个都写明它当时量的是什么 |

## 怎么用

```powershell
# 全部门（很慢；CI 用 --since 给禁改区门一个基线）
python tools/release_all.py --since HEAD~1

# 只跑几步 / 跳过几步（跳过的记 unknown）
python tools/release_all.py --only role-specs,coverage
python tools/release_all.py --skip coverage

# 单跑某一道门
python tools/verify_role_specs.py --root . --json
python tools/frontend_gate.py

# eol 门：0 = 无潜伏漂移 / 1 = 有（逐条列出）/ 2 = 没查成
python tools/eol_gate.py --root .

# 写盘 LF 的自检（0 = 盘上字节里没有 CR）
python tools/write_lf.py

# 只读核对角色规格（改了角色声明/文档之后；不写任何文件）
python tools/verify_role_specs.py --json
```

> **已退役的文档生成入口**：`tools/write_system_docs.py` 已删除（它整份重写
> `docs/ROLE-GUIDE.md` / `docs/SYSTEM-COMPONENTS.md`）；`verify_role_specs.py --write`
> 也已退役（传 `--write` 会以退出码 2 拒绝）。`docs/` 全部是手写凝练文档，只按当前
> 代码事实核对，不再由脚本生成或覆写。

> **本机开发门**：`release-check` 的第 1 项（全量测试）与 `per-file` 步要求本机有
> `tests/`。tests 不随仓库交付（业主 2026-11-21 裁定：不入 git），干净 clone 里缺这个目录
> ⇒ 这两处记 `unknown` 并写明原因，**不是 pass**。

步骤 key 与顺序以 `release_all.build_steps()` 现算为准：
```powershell
python -c "import sys,pathlib;sys.path.insert(0,'.');from tools.release_all import build_steps;print([s.key for s in build_steps(pathlib.Path('.').resolve())])"
```

## 邻居

上游：`../scripts/`（门禁、linter、重冻等长期工具，`release_all` 调用它们）。
下游：CI 与人读的发布报告。`inspect_pipeline.py` / `make_demo_dataset.py` 的默认落点在
`../test/`（不入库），跑它们之前先看各自的默认目录。
