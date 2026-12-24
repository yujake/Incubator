# 两个真机 demo 怎么读

> 2026-12-24。仓库根 `demo/` 里有两份**真实运行**的完整工作区导出：`triangle`（2026-12-23 最终关闭，**当前验收 demo**）与 `my-research-6`（2026-12-17 关闭，**旧工作区 demo，归档**）。本页给中文读法：各做了什么、结论在哪、怎么开网页、怎么复算、哪些坑不能踩。更长的英文原始记录在仓库根 `docs/DEMO.md` 与 `demo/README.md`；两份目录本身是数据，不是文档。

## 一、先读哪份

先读 **`demo/triangle`**：它是 12-23 的最终版，也是**当前验收锚点**，当前代码能复现收工门 `pass`（exit 0）。再读 **`demo/my-research-6`**：它是 12-17 的**旧代工作区 demo**（归档，供参考演示文稿/历史阅读）；它的 `7 pass + 1 na / exit 0` 是**当时**的收口读数，**不作为现行验收**——今天用更严的现行门重跑会得到 `fail`，这是旧代数据的代际差异，**不是当前 blocker、不是系统缺陷**（见 §四）。两份不是同一代产物，不要混着对数字。

| 目录 | 实际工作区 | 规模（2026-12-24 现读） | 收口读数 | 现行门复算说明 |
|---|---|---|---|---|
| `demo/triangle`（当前验收） | `projects/triangle`（fresh，非继承） | 74 statements（34 active / 40 abandoned）· 11 experiments · 61 relations · 44 dependencies · 1,235 tasks | **7 pass + 1 na（`load_bearing`）· can_close=true · exit 0** | **pass（exit 0），八格 7/8 pass + 1 na**（2026-12-24 实测） |
| `demo/my-research-6`（旧工作区 demo，归档） | `projects/my-research-7`（继承自已关闭的 my-research-6；目录名沿用旧名） | 403 statements（402 active / 1 abandoned）· 120 experiments · 378 relations · 94 dependencies · 339 tasks | **7 pass + 1 na（`literature_pending`）· can_close=true · exit 0**（2026-12-17 当时） | 旧代数据，不按现行门重跑作验收；重跑会因新门更严报 `fail (exit 1), 6/8 pass`（代际差异，不是 blocker/缺陷；见 §四） |

## 二、triangle 一页

- **研究问题**：连通无桥 k-正则图上的全局三角定向（每个顶点落在有向 3-圈里）阈值。结论：**阈值 k = n/2**，普通与强连通变体同阈值；上界链 `stmt:000064 → 000065 → 000066 → 000067`，下界是三族构造 `stmt:000068`。
- **论文**：`out/package/main.pdf`，10 页，253,786 B，sha `40a010ac47c5abe9da9900dca33069976936445bee515955b1303937f8ae288f`；`main.tex` 39,941 B，sha `06bc77f2…`；`COMPILE-RECEIPT.json` 记 tex/pdf sha、pages=10。
- **映射**：`out/package/MAPPING.json` 12 行，7 条 definition 的 `File=main.tex`，顶层 `lean_enabled: true`；附录 5,672 B（英文短说明 588 字）；`mapping_reading` 在 Lean 开/关都 pass。
- **审稿与收口**：H 第 8 轮 `成立`（15:41:06，对 `main.tex` sha `06bc77f2…`），`documents.000002` accepted；最终关闭会话 `triangle-repair13`（15:26:33→16:01:41，exit 0）；`conductor.closing(goal_met=True)` 16:00:50 → `can_close=true`、`failed=[]`、`unknowns=[]`；`machine_pass=false` 只因 `load_bearing=na`（主定理是 V 签文本证明 `pre_theorem`，没有 `grade=theorem` 正文断言）；`ACCEPTANCE.md` 8,480 B。
- **代价**：task usd 合计 **$17.90**（budget.json 额度 $40）；墙钟 **≈21 h 20 min**（初跑 + 五轮收口 + repair1–13；含 operator 叫停的轮次）。
- **读哪里**：`out/package/main.pdf` → `MAPPING.json` / `mapping-appendix.tex` → `out/report/000002-review.md` → `out/vsigns/`（51 个签文件）→ `out/report/STATUS-20261223-1601.md` → `sessions/triangle-repair13.jsonl`。一条回查例：`MAPPING.json` 的 `thm:strong` 行 `ledger_id=stmt:000065` → `evidence_path=manuscripts/F/f-proof-000014.md` → `evidence_sha256=d71cfc64…` 与 `v_signature.verdict=成立`。
- **残差**：`statements_unsigned=2`（000065、000068，`unreadable` 类）+ `unsigned_manuscripts=4`；F6（voided 实验在部分旧读侧未过滤）只命中旧工作区，triangle 0 命中；**FC-27 人审仍欠**：2026-12-23 修复轮触及 8 个受保护文件，需 2 名 reviewer；绿色 B2 不替代它。

## 三、my-research-6 一页

- **研究问题**：正则图定向中短有向圈；`p(G)=3` 的阈值与精确 `g(n)`。主定理是 Theorem 3.5（`thm:main`），由修正后的命题 `stmt:000402` 支撑（`pre_theorem`，15 步文本证明）；旧的 `stmt:000368` 因 `math_error` 放弃（`(ii)` 在 `𝒢(n,k)=∅` 时 `f(n,k)` 未定义），修正陈述补了假设/约定。
- **证据链例**：`out/package/MAPPING.json` 的 `thm:main` 行：`ledger_id=stmt:000402#p2`、`evidence_path=manuscripts/B/b-proof-000109.md`、`evidence_sha256=a7bddb8f…`、`v_signature.verdict=成立`（另一条 F 稿 `f-proof-000018.md`，sha `da9f0463…`，也 V 3/3）；Lean 4.7 机核了 Lemma 3.2（`stmt:000165`，`exp:500000`），主定理本身不是 Lean 定理。
- **论文与审稿**：`out/package/main.pdf`（10 页）；H 28 轮（findings 21 fixed / 5 wontfix / 2 superseded，0 open），accepted 版本 `main.tex` sha `f24375cc…`；但之后的 round 29 报告被 G10 格式门判 `rejected`（8 条历史 finding 缺 `line` 字段）——`documents.000000` 仍是 round 28 accepted，这一残差在 `docs/DEMO.md` 披露。
- **历史代价**：$7.62（预算 $20）/ 15 h 39 min（初跑 00:01–08:58 + 收口/完美化；初跑是保守 8 页 downgrade，后升 10 页）。
- **其它已披露残余**：MAPPING 的 `thm:2kgtn` 历史行 evidence-sha 错配；`000402` 没有刷新过的 `proof_chain` 报告；旧 `000061` 自环依赖；两条 bookkeeping 修（时钟坏行、停后 stale notice ack）。这些是「历史工作区」的残差，不是当前代码新产生的。

## 四、怎么开网页、怎么复算

**开网页（只读）**——从仓库根跑；`--root` 指案例目录本身，不是 `demo/`：

```powershell
python -m agentflow --root ./demo/triangle serve web --port 0 --json
python -m agentflow --root ./demo/my-research-6 serve web --port 0 --json
```

`--json` 打一行 `{"url": ..., "root": ...}`；不加 `--json` 打人类可读 URL；加 `--open` 才自动开浏览器。**缺省只读**：写端点一律 403、不写 `web-actions.jsonl`；要试写接口先复制一份工作区，避免改动这两份入库导出（建议 `--allow-writes` 只对副本用）。旧写法 `web` 等价于 `serve web`。

**复算收工门（只读、零模型调用）**：

```powershell
# triangle：当前代码可复现 pass / exit 0 / 7 pass + 1 na
python -m agentflow --root ./demo/triangle closing --sid triangle-repair13 --acceptance-sid triangle-repair13 --project-dir . --no-index

# my-research-6（旧工作区 demo，仅供品读；不要把它当现行验收）
# 今天重跑会报 fail / exit 1 / 6 pass（代际差异，不是 blocker）
python -m agentflow --root ./demo/my-research-6 closing --sid 2026-12-17 --acceptance-sid 2026-12-17 --project-dir . --cap-usd 20 --goal "成文交付" --goal-met --no-index
```

- 加 `--acceptance-sid`：不给它，内容级审稿验收会报 `triage_branch_recorded` 没查成（是缺入参，不是交付不合格）。triangle 复算应看到「审稿验收：五条内容级判据全过」与 `收工结论：pass（exit 0）`。**my-research-6 是旧代工作区 demo，不是现行验收对象**：今天重跑看到 `fail（exit 1）` 与三条 blocker，只是旧代数据不符合后来更严的门（正文不得出现内部 `stmt:` 号、附录渲染必须与 MAPPING.json 一致、定义必须有 active 台账出处），**不构成当前 blocker，也不折成系统缺陷**；引用它的历史读数时写明“2026-12-17 收口时”。`--no-index` 不写趟次索引。
- 其它可读命令：`python -m agentflow --root ./demo/triangle status`、`verify`、`inspect stats gates`、`inspect artifacts verify`、`tools --role G`。不要对 `demo/` 跑写命令或修复命令；它们已被 git 跟踪，写脏了 `git status` 能看见。

## 五、读者陷阱

1. **两份不同代**：triangle 是 12-23（repair13、MAPPING `lean_enabled` 有记录、ACCEPTANCE 8,480 B）；my-research-6 是 12-17（旧包无 `lean_enabled`，读侧按两档占位兼容）。不要拿一份的成本/statements 数去对另一份。
2. **目录名 `my-research-6` 不是它现在的源**：内容是 `projects/my-research-7`（继承自已关闭的 my-research-6）；别按名字去推断它没继承过任何东西。
3. **`7 pass + 1 na` 不是 8/8**：`na` 不进分母，也不是 pass；两份的 `machine_pass` 都是 false（只因 na）。`can_close=true` 才是权威。
4. **主定理不是 Lean 定理，但这不是缺陷**：两篇都是 V 签文本证明 `pre_theorem`（合法档位）；`theorem` 需要 Lean 或穷举证书。Lean 是可选、缺省关的通道，未启用 Lean 不是缺陷；只需别把 `pre_theorem` 讲成机器验证。
5. **my-research-6 是旧代工作区 demo，归档用**：不按现行门重跑作验收；重跑报 `fail（exit 1）` 是代际差异，不是 blocker、不是系统缺陷；引用历史读数时写明“2026-12-17 收口时”。
6. **不能从 demo 推出**：这不是受控 benchmark（没有与强单 agent 的盲评对照）；p411 之后没有新真机；两 demo 都是历史导出（导出时 Lean 开着；Lean 缺省关是受支持模式，不是缺陷）；两份都离不开操作者定向/收口/修复轮；它们能证明的是「机制在两份真机上留下了可审计的论文、签与账」，不是「自动产出正确论文」。

## 六、从哪里继续读

- 中文总览与边界：[`WHY-AGENTFLOW.md`](WHY-AGENTFLOW.md)、[`SYSTEM-INTRO.md`](SYSTEM-INTRO.md)；
- 机制：[`ARCHITECTURE.md`](ARCHITECTURE.md)、[`LEDGER-MECHANICS.md`](LEDGER-MECHANICS.md)、[`PART-EVIDENCE-AND-SIGNS.md`](PART-EVIDENCE-AND-SIGNS.md)；
- 原始记录（英文）：仓库根 `docs/DEMO.md`、`demo/README.md`、`docs/TRIANGLE-CLOSE-NOTES.md`、`docs/triangle-audit/`。
