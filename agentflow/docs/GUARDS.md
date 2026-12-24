# 护栏：产物畸形、系统写点、种子投放、实验写闸与落点闸

## 背景

自动化系统里最常见的失真不是“某个函数报错”，而是“写错了却没人拦”：一行数据畸形落盘，读侧照旧能读出一个数；某个写点漏写一个派生字段，下游默认补空；模型把实验读数直接写进 `data/`，绕过所有表工具与行级判据；草稿写到了约定之外的目录，事后才发现找不到也管不了。下面几件护栏分别盯住这几类形态。前四件主要给读数与写点校验，后两件是写闸。

## 一、`wellformed/`：产物畸形的统一判据

`src/agentflow/wellformed/` 把“这个工作区里的产物有没有畸形”收成一处判据，覆盖 16 类：`vsigns`、`literature`、`relations`、`statements`、`lit_candidates`、`tasks`、`usage_ledger`、`sessions`、`manuscripts`、`proof_reports`、`acceptance`、`artifacts`、`roster_retired`、`layout`、`paper_package`、`workspace_layout`。每一类沿自己的轴检查形状、词表、内部一致性、跨表指向、落点布局或目录与文件名；规则登记在 `RULES[kind][name]`，规则实现按类别分模块。

结果分三态：`ok` 表示查过且没问题，`malformed` 带一条 `Finding`（文件、位置、逐字读数与怎么改），`unchecked` 表示没查成；`unchecked` 不折成 `ok`。它接在 `statusreport.collect` 的读数面里，但**不进收工门、不加 blocker**：畸形要看得见，不是再拦一道。命令行入口是 `python scripts/check_wellformed.py --root <工作区> [--kind …] [--json]`，退出码 0 全 `ok`、1 有畸形、2 没查成；`--list-kinds` 列出可查类别。判据见 `tests/test_wellformed_tool.py` 与 `tests/test_wellformed_layout.py`。

## 二、`sysguard.py` 与 `sysresidue.py`：系统自动产物的写点

系统自己写的字段与文件，应当由写点保证每一格，不让模型补，也不靠读侧宽容。`sysguard.py` 给这一族写口一个统一形状（`WriteReading`）：`ok`、`refused`、`derived`、`unchecked` 四态，配合 `write_reading`、`record_reading`、`read_readings`、`readings_summary` 记录与汇总。读数落 `<工作区>/out/sysguard/write-readings.jsonl`；这是只读读数，不是表，不进重建，也不进 `ARTIFACTS.jsonl`。`refused` 与 `derived` 的计数进 `errorstats` 的过程类目 `write_point_guarded`，看得见但不计入错误合计、不当门。

`sysresidue.py` 校验剩下四个系统写点：`literature.processed` 必须带可回读的理由（`settle_processed`）；`bits.evidence.optimized_by_proof` 必须是“证明号到布尔”的表，且 `true` 必须带同号的签凭据（`optimized_cells_problems`）；`runs` 的 `spend` 自报要与账本、会话事件对账（`spend_reconcile`，只读数、不改自报）；`literature.dedup_key` 三处按同一口径计算且主键必须在本行键集里（`literature_dedup_cells`、`dedup_cells_problems`）。三处刻意的“不补”是：`spend` 的自报值一个字节都不改；`optimized_by_proof` 的 `{}` 与缺键是合法初态，不拒；读不到时记 `unchecked`，不折成“没问题”。判据见 `tests/test_sysguard_write_points.py` 与 `tests/test_sysresidue_write_points.py`。

## 三、`seedinject.py`：把文献种子投进新工作区的输入区

种子包在 `agentflow/seed/literature/`。`seedinject.seed_workspace` 把它原样复制进新建工作区的输入区 `reference/`，并在同一目录落一份 `SEED-README.md`；它只放文件、不写台账，不打开也不创建 `data/literature.json`。为什么不直接放进 `library/`：`library/` 是已登记书架，只放被 `literature` 行引用到的文件；未登记的种子占住书架位置会被 `unregistered_library_files` 判为结构异常，所以种子先放在输入区，等 A 检索并登记之后才进书架。

开关是 `agentflow start --seed-literature` 与 `init --seed-literature`，默认关闭；只对“真的是新建”生效（`data/` 已存在就不投），`reference/SEED-README.md` 已存在时幂等返回读数，工作区根上还留着旧形态的 `SEED-README.md` 时拒绝投放，避免两种形态混住。用户若明确声明“这些文件夹里的都是可靠参考文献”，那是用户对 `RELIABLE-REFERENCES.json` 的声明（`verbatim` 记用户原话），投放动作不替用户写这份声明。相关函数还有 `read_seed_reading`、`unregistered_library_files`、`candidate_chain_lines`；种子语料可用 `python scripts/seed_corpus.py --verify` 复算。判据见 `tests/test_seed_corpus.py`、`tests/test_seed_lands_in_reference_not_library.py`、`tests/test_seed_readme_says_the_chain.py`。

## 四、`eguard.py` 与 `_experiment_guard/`：实验脚本不许写 `data/`

E 的实验脚本由 `agent_e/core.py::_run_script` 在子进程里运行，而 `fs.write` 的保留路径闸在父进程，管不到子进程里的 `open("data/…", "w")`。为此在子进程里装一道写闸：用 `sys.addaudithook` 拦截写模式的 `open`（含 `w` / `a` / `x` / `+`）、带写位的 `os.open`、`os.rename` / `os.replace` 与 `os.remove` / `os.unlink`；命中且路径在 `<工作区>/data` 之下时抛 `PermissionError`，并在消息中给出出路——实验读数落 `out/exp-logs/<实验号>.log`，穷举三件套（搜索空间、穷尽的判据、边界处理）落 `out/experiments/<实验号>/exhaustion.md`，临时报表落 `work/E/adhoc/`，`data/` 只由表工具写。

读 `data/*.json` 的历史读数是放行的，只有写才拦；路径解析失败也放行——这是卫生闸，不是把跑得通的实验拦死的闸。落点在 `src/agentflow/eguard.py`（`install`、`guarded_roots`、`WAY_OUT`）与 `src/agentflow/_experiment_guard/sitecustomize.py`（子进程启动期入口，只在 `AGENTFLOW_EXPERIMENT_GUARD` 非空时装钩子）；接线只有 `agent_e/core.py::_run_script` 一处，它把 `_experiment_guard/` 前置进子进程的 `PYTHONPATH`，并把 `AGENTFLOW_EXPERIMENT_GUARD=<工作区>/data` 写进子进程环境。只在跑脚本这一支设置，父进程写 `data/` 的正常行为不受影响。

装钩子失败时整个装配包在 try/except 里，退化成不设防并在 stderr 留一行，退出码照旧，绝不让子进程因守卫失败而起不来。**没有逃生口**：不提供“本地调试放行”的环境变量；要让脚本能写 `data/`，改的是脚本落点，不是开关。判据见 `tests/test_experiment_data_guard.py`。

## 五、落点闸：草稿与正文各归其位

工作区里的正文与草稿只有两个合法去处：正文写 `manuscripts/<角色>/…`，草稿写 `work/<角色>/…`，第二段必须是调用者自己的角色目录（角色名 A–H、V、L、M，大小写不敏感）；旧目录 `reports/` 已退役，写进去受控拒；记录型内容不进文件，进对应的表（`search_requests`、`experiments`、`attack_plans`、`review_findings` 等）。写入侧的两个受控码是 `reports_is_retired` 与 `not_your_role_directory`，拒信给出 `how_to_fix`：草稿 `work/<你的角色>/`、正文 `manuscripts/<你的角色>/`、记录型进表。

落点闸缺省是开、也就是拒写：只有显式 `AGENTFLOW_STRICT_LANDING=0`（`0` / `false` / `no` / `off`）才退回“只记读数”的取证档；空串按缺省受控拒。退档时本该拒的条目记进 `fs_tools.landing_readings()`（`by_kind` 是写侧受控码、`by_code` 是读侧判词码、`recent` 是最近十条原文，`strict` 分辨当前档位）。判据侧（`tests/conftest.py`）钉的是开档，“缺省是拒”与 `=0` 只记读数由 `tests/test_b2b1_landing_gate.py` 自己验。读侧的 `layout` 类别不受这个开关管，任何时候都能跑。

落点闸为什么要判路径而不是藏扩展名：同一份 `x.md` 在 `reports/` 下是旧落点，在 `work/A/` 下是草稿，在 `manuscripts/A/` 下是正文，扩展名三者完全相同；反过来 `.md` 在 `out/`、`notes/`、`code/` 下是合法产出面，按扩展名拦会一并误伤。写侧实现在 `src/agentflow/tools/fs_tools.py` 的 `_landing_refusal`，接在 `_reserved_refusal` 的末端，四个写口 `fs.write`、`fs.edit`、`fs.delete`、`fs.move` 共用这一个结论点。读侧在 `src/agentflow/wellformed/layout.py`（`layout_of`、`is_role`、`canonical_role`），结果三态为 `ok` / `malformed` / `unchecked`：新布局无畸形；旧布局（`reports/` 下的一切、`documents/` 下的一切、`manuscripts/handoffs.jsonl`）报 `malformed` 并点名 `layout_reports_retired`、`layout_documents_body`、`layout_handoffs_ledger_in_manuscripts`，整份读数退出码 1；`manuscripts/x.md`、`work/notes/y.md` 这类新目录下不合规也报畸形；受管目录读不到记 `unchecked` 并退出码 2。旧工作区不自动迁移，因此它们在新口径下报 malformed 是“还没搬”的读数；`wellformed.layout_reading(root)` 给每种判词的份数，`iter_unsupported(root)` 逐个列出不再支持的路径。读侧入口是 `python scripts/check_wellformed.py --root <工作区> --kind layout [--json]`。

判据见 `tests/test_b2b1_landing_gate.py` 与 `tests/test_wellformed_layout.py`；`docs/LIMITS-AND-NON-GOALS.md` 记录了“旧工作区不迁移”这一不做项。
