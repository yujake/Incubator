# 已知限制与不做清单

## 一、怎么读这份文件

这份文件收拢两类事：系统今天做不到什么（带一条复算方法或源码落点），以及业主已经裁定不做的事（不是缺陷，不要重新提）。限定条件是：限制是今天的事实，可能随代码变化而改变；不做是一次决定，改变它需要新的裁定，而不是一份缺陷报告。真缺陷请先按第四节的顺序取证。

## 二、已知限制

1. **收工不是“八格全 pass”。** 真机收工读数里 `na` 与 `unknown` 是常态；`na` 表示没有可判对象，不进分母也不等于通过。`can_close=true` 允许存在 `na`，而 `machine_pass` 是“八格全 pass 且无 blocker”的旧口径，有 `na` 时必为 false；判断能不能交付读 `can_close` 与 `verdict`，不要读 `machine_pass`。退出码 0 收工、1 失败、2 没查成。

2. **Lean 是可选能力、缺省关闭；关档是完整受支持的模式，不是缺陷，也不是验收失败。** 但“没有 Lean 就没有 proof 级”并不准确：关着时 Lean 形式化路径不可用，L 这一角色不存在（`leanscope.LEAN_ONLY_ROLES`）；这时自产命题的 `theorem` 档只能靠 V 签下的穷举证书（`numericproof`）取得，普通数值实验最高只能到 `strong_conjecture`，V 的逐行“成立”签只到 `pre_theorem`。要启用 Lean，需同时在 `settings.json` 配好 `toolchain.lean_bin` 与 `toolchain.mathlib_root` 且把 `toolchain.lean_enabled` 置 true（或设环境变量 `AGENTFLOW_LEAN_ENABLED=1`）；细节见 [`LEAN-MODES.md`](LEAN-MODES.md) 与 [`FORMAL-TOOLCHAIN.md`](FORMAL-TOOLCHAIN.md)。

3. **判据不随仓库交付。** `tests/` 是本机开发门，干净 clone 里没有它，因此“复现判据读数”只能在带测试的开发环境中做；交付物里给出的是源码、脚本与文档。

4. **历史工作区不迁移。** 早期工作区沿用旧目录布局（`reports/`、`documents/`、`manuscripts/handoffs.jsonl`）。新版读这些工作区时，`wellformed` 的 `layout` 类别会如实报 `malformed`（`layout_reports_retired` 等），这是“还没搬”的读数，不是新版回归。旧工作区需要时按新布局迁移，系统不自动改历史数据。

5. **离线演示命令已退役。** `agentflow demo` 仍能解析，但只做受控退场：说明替代做法并以退出码 2 结束。仓库根的 `demo/` 保留了两份真机记录（`my-research-6` 与 `triangle`）以及 `PAPER-WALKTHROUGH.pptx`，用于阅读与复核，不是可重放的离线演示；细节见仓库根的 `docs/DEMO.md`。

6. **重抽取尚未启用。** `reprocess_requests` 表仍在 `schema.TABLES` 里，但登记在 `schema.NOT_ENABLED_TABLES`；B 侧“重抽取”技能已退役，生产者和消费者虽在代码里，今天没有角色会认领一条真请求。如果盘上出现 `pending` 行，那是真缺陷而不是正常积压。

7. **并发强制面较薄。** 跨角色同行写几乎不发生，依靠的是写集声明（`capabilities.WRITE_SETS`）、管线顺序、单写者约定、租约与锁内发号，而不是运行时按父子关系去切读写面；写集冲突的检查是策略层，不是数据库级隔离。

8. **全局计数是多写者。** `counters` 一类按类别取 max 合并，并有锁保护，这是设计；它同时说明多个写者碰同一个文件是常态，因此锁序与原子写必须始终成立。

9. **没有数据库。** 台账是 JSON 加追加式事件流（`data/events.jsonl`），靠锁序与原子写保住一致性；同一个工作区不要用两个进程同时写。

10. **Web 缺省只读。** 未加 `--allow-writes` 时写端点一律 403；页面不能切换工作区，也没有独立的 `/compliance` 页；要换工作区要重启服务并给 `--root`。

11. **`cache.status` / `cache.warm` 没有接入主控工具面。** 它们只在命令行 `agentflow cache status|warm` 与网页缓存面板上可用；原因与接入代价见 [`KNOWN-UNWIRED.md`](KNOWN-UNWIRED.md)。

12. **`doctor` 的退出码是 0 全齐、1 有未配的可选项、2 没查成。** 在参考机上以 Lean 关档实跑时它返回 1，是因为可选的 Lean 未开启（或某件可选工具没配）——这是体检表的“未配”读数，**不是产品缺陷，也不是验收失败**；Lean 缺省关本身是受支持档位。有模型 key、检查器齐备且 Lean 开着时它会返回 0（读数随本机档位变，别当通用“当前”）。

13. **文档里的数字是读数，不是规格。** 数字会随代码漂移；与代码冲突时一律以代码现算为准。文档中写到的命令、路径与符号可以回到源码复核。

## 三、不做清单

| 不做的事 | 理由 |
|---|---|
| 不把 `tests/` 打进交付物 | 业主裁定它只是测试工具，不是产品的一部分 |
| 不迁移历史工作区、不自动改旧数据 | 业主裁定“旧工作区不必兼容”；新口径下旧布局报 malformed 是如实读数 |
| 不恢复离线演示命令 | 已有受控退场与替代路径；`demo/` 只保留真机记录供阅读复核 |
| 不把 `eval_results` 作为第 17 张表恢复 | 全仓无写点、历史工作区全空行、计数器无号段；要恢复先补产出方与验收判据，见 [`REPRO-eval-results-no-producer.md`](REPRO-eval-results-no-producer.md) |
| 不把 `paper` 加回收工门 | `paper` 已由 `doc.paper_compile` 与 `acceptance` 格覆盖；它只作为交付读数保留 |
| 不强行启用 `reprocess_requests` | B 侧技能已退役；恢复认领方并跑通一条真请求之前，保持“未启用” |
| 不把 `cache.status` / `cache.warm` 接进角色工具面 | 用户面在 CLI 与网页；接入会扩大 M 的权限面且其中一件能花钱，需重新走人审 |
| 不引入数据库 | JSON 台账加事件流、锁序与原子写已经满足规模，换存储会改磁盘格式契约 |
| 不按 `task_id` 给父子切目录或切表 | 目前没有证据表明需要；有证据的只有 `documents`、`experiments` 等字段归属与 `search_requests` 的租约 |

## 四、报缺陷之前先做四件事

1. **先取证，别先假设。** 从盘上拿现场证据：`sessions/<sid>.jsonl`（带 `seq` / `ts` / `kind`）、`runs/<role>-*.json`、`data/tasks.json`（板项/任务是 `tasks` 行，不是 `board.jsonl`）与 `data/events.jsonl`、相关表的快照及其 sha256 / mtime。先定位现场，再谈修法。
2. **跑一遍不变量审计：** `python -B -m agentflow --root <工作区> verify`（有 error 级发现时退出码为 1，没查成为 2；`--root` 要写在子命令前）。
3. **查 [`KNOWN-UNWIRED.md`](KNOWN-UNWIRED.md)：** 那个模块可能本来就没接线，且已登记。
4. **对照本文件第三节：** “不做”的东西不会被“修”，先确认它不在那张表里。

## 五、哪些现象会推翻上面的结论

以下任一现象出现，说明“并发安全、编号唯一、写集覆盖、只有表中写路”这些前提被打破，应按缺陷处理：两个角色同时改同一业务字段并造成丢更新；出现编号重复或同号两行；写集再次漏项，使本可并发的两笔冲突没有被算到；出现第二条绕过表工具、直接写 `data/` 的路径。最后一条曾经被真机证实过，E 的实验脚本写 `data/` 的缺口已由 `eguard` 封住，见 [`GUARDS.md`](GUARDS.md)。

## 六、与其它文档的分工

机制本身做不到什么（门、批准、哈希台账的边界）见 [`NOAI-GOVERNANCE.md`](NOAI-GOVERNANCE.md)；Lean 开与关的能力差异见 [`LEAN-MODES.md`](LEAN-MODES.md)；网页尚未提供的功能见 [`USER-GUIDE-WEB.md`](USER-GUIDE-WEB.md)。这份文件只负责把“今天做不到”与“已经决定不做”收拢在一页，并指回各自的实现或说明。


## 六、成本与时间（真数字与安全阀）

- 两份真机导出：`demo/my-research-6` 花费 **$7.62 / 15 h 39 min**（预算 $20；初跑 + 收口 + 完美化）；`demo/triangle` 花费 **$17.90 / ≈21 h 20 min**（budget.json 额度 $40；初跑 + 五轮收口 + repair1–13）。数字覆盖所有相关会话，不只是初跑；真实使用按模型价目与任务规模变化。
- 预算与墙钟是**安全阀**：`--budget-usd` 在 `start`/`run-agent` 上是上限；`research`/`role` 模式在不给 `--budget-usd` 时**没有缺省上限**，`topic`/`project` 等模式的缺省值以 `start --dry-run` 当场打印为准（不同模式不一样）。真跑请显式给预算；`budget`/`usage_ledger` 记实际花销，`closing` 的 `cost` 读数可核对。
- 成本不是“一次付费就完”：真机里可能出现多轮收口、自愈/优化续跑、repair 与 operator 叫停后的续跑；这些都会计入 usage。p411 之后没有新的真机读数，上述数字是 2026-12-17 / 12-23 的历史实测。
- **另：工作区“干净”是目标不是零瑕疵。** 2026-12-24 只读命名检查显示旧导出仍有 `work/E/enum.json`、`work/G/*.json` 等不符合现行命名规范的文件（triangle 84 条、my-research-6 144 条 `workspace_layout` 错误）；`WORKSPACE-LAYOUT.md` 列了规则与现行缺口，旧导出未迁移。
