# C 的分析报告（proof_chain）

- 产出者：t-000191
- 报告号：000006
- 报告种类：proof_chain
- 稿号：000006（族 c-analysis）

# C 分析报告：proof_chain（四种极值承重命题的证明链核读）

- 生成者：`agent-C-C1`（台账号 t-000191，父代理 t-000001）
- 覆盖目标 7 条：`stmt:000000` / `000012` / `000023` / `000024` / `000025` / `000026` / `000027`
- 读数来源（确定性）：`own.proof_chain` 每目标一次（`max_depth=6`, `k=1`）；`table.get` 读 `000026`、`000023` 正文与 `derived_from`；`ledger.expand(node="stmt:000026", depth=1, direction="up")`；`table.list(analysis_reports)` 对号。
- 三态：7 条的 `proof_chain` 读数 `checked=True`（算成了）；四份依赖闭包读数 `literature_citations.checked=True`、`dependency_provenance.checked=True`。未算成的只有观测层截断与「叶的 proof 证据未逐一读」（见末节）。

## 一、逐目标读数

| 目标 | closed | 候选组 | 形状读数 | 叶 / 根 | 环 | 悬空 | 单目标 report_id |
|---|---|---|---|---|---|---|---|
| 000000 | 是 | 0 组（target-is-root） | hops 0, steps 0, gaps 1（gap_nodes [000000]）, alternatives 0 | 自身即根（有 proof 证据） | False | 无 | 000000 |
| 000012 | 是 | 0 组（target-is-root） | hops 0, steps 0, gaps 1（gap_nodes [000012]）, alternatives 0 | 自身即根（有 proof 证据） | False | 无 | 000001 |
| 000023 | 是 | 1 组（证明 1 · 组 1） | hops 6, steps 6, gaps 3（000001/000017/000000）, detour_nodes [], off_path_ratio 0.0, alternatives 0 | 叶 000000, 000001, 000017, 000020, 000028, 000029 | False | unwritten [], failures [] | 000002 |
| 000024 | 是 | 1 组 | hops 2, steps 2, gaps 2（000016/000017）, detour [], off_path_ratio 0.0, alternatives 0 | 叶 000016, 000017 | False | unwritten [], failures [] | 000003 |
| 000025 | 是 | 1 组 | hops 10, steps 10, gaps 6（000000/000017/000001/000012/000014/000002）, unique_nodes 10, detour [], off_path_ratio 0.0, alternatives 0 | 叶 000000, 000001, 000002, 000012, 000013, 000014, 000017, 000020, 000028, 000029 | False | unwritten [], failures [] | 000004 |
| 000026 | **否** | 0 组 | 退化形状：hops 0, reached False, spine_found False, why=「依赖没写（没有边，也没有 proof 证据；也不是经审核的自证定理）」，frontier []（frontier_note：停下不是因为深度用尽） | roots []；unwritten ['000026'] | False | unwritten，非悬空边 | 未落（action 返 ok=False / `unwritten_dependencies` / report_id=None） |
| 000027 | 是 | 1 组 | hops 4, steps 4, gaps 3（000002/000001/000012）, detour [], off_path_ratio 0.0, alternatives 0 | 叶 000001, 000002, 000012, 000013 | False | unwritten [], failures [] | 000005 |

## 二、依赖顺序（逐目标，边 = dep_id）

**stmt:000023**（derived_from 与读数一致：000000, 000001, 000017, 000020）：
- 000023 →(dep 000005) 000020 →(dep 000025) 000029 · 000020 →(dep 000026) 000028
- 000023 →(dep 000006) 000001
- 000023 →(dep 000007) 000017
- 000023 →(dep 000015) 000000
- 3 个 gap 节点（000001 / 000017 / 000000）＝无依赖的叶（根），不是跳变。
- 读到的正文要点（table.get）：证明第 2 步「由 stmt:000020，存在 v 使 c_D(v)=1 对一切 v 成立 ⇒ 有向 3-圈之顶点集构成 K_3-因子 ⇒ 3|n」，与假设 3∤n 矛盾；第 4 步引 stmt:000001 处理 k<2n/3 的构造存在性。⇒ 与 000020 / 000001 的依赖在正文里被显式点名，接得上。

**stmt:000024**：
- 000024 →(dep 000031) 000016；000024 →(dep 000032) 000017
- 两条叶均为无依赖节点（new_root_nodes ['stmt:000016']）。

**stmt:000025**（10 个节点，按读数给出的顺序）：
- 直接挂接：000000 (dep 000008)、000017 (dep 000009)、000001 (dep 000010)、000020 (dep 000011)、000012 (dep 000012)、000014 (dep 000013)、000013 (dep 000014)、000002 (dep 000002)；000020 之下 000029 (dep 000025)、000028 (dep 000026)。
- 注：该次返回在观测层被截断（原 8680 字 / 给 5687 字），完整 support_edges 逐边表以同号单目标报告 `manuscripts/C/c-analysis-000004.md` 为准。

**stmt:000027**：
- 000027 →(dep 000016) 000013 →(dep 000002) 000002
- 000027 →(dep 000017) 000001
- 000027 →(dep 000018) 000012

**stmt:000026**（不闭合，如实记）：
- `ledger.expand(node="stmt:000026", depth=1, direction="up")`：`edges=[]`、`dependency_face.root.kind=no_premise`，why=「台账里没有一条依赖边指向它 ⇒ 按无前提（自足）读；但『没有依赖边』不等于『证明没用别人』——依赖面是录入时写下的」。
- `table.get(000026)`：该行有 `proof_text`、`proof_no=1`、`manuscripts.F = manuscripts/F/f-proof-000015.md`、`grade=pre_theorem`（V 签于 2026-12-20，`_grade_recomputed` 已落位）、`nontriviality.paths.1 = {label T1, level 1, state unchecked}`。
- 下游引用面：1 条（`stmt:000095` via dep 000035）。
- ⇒ 读数对照：不是「没有证明」，是**依赖边没录**（dependencies 表无指向 000026 的边），`proof_chain` 因此判 `unwritten_dependencies`、未落报告。

## 三、环与悬空引用

- **环**：7 条读数 `cycle=False` 全部为 False（`checked=True`）⇒ 本批未检出环；「未检出」是「查过、没有」，不是「没查」。
- **悬空引用**：`failures=[]` 对 000023 / 000024 / 000025 / 000027（000026 也无 failures）；`unwritten` 只在 000026 出现 ['000026']。⇒ 本批读数里**没有悬空引用**；000026 属「依赖没写」一档，与「悬空边」分开。
- **根的类型**：000000、000012 自身即根（读数判「有 proof 证据」）；000028（K_3-因子）、000029（全局三角定向）为 `kind=concept`（定义，orig 概念）；其余叶（000001、000002、000013、000014、000016、000017、000020）为无依赖节点——本趟只核到「它们无依赖」，**未逐条读它们的 proof 证据面**（三态：未核），不做「是根」的断言。

## 四、literature_citations 与 dependency_provenance（四类摆开）

- 四份依赖闭包读数（000023 / 000024 / 000025 / 000027）：
  - `literature_citations.checked=True`, `rows=[]`, `missing_lit=[]` ⇒ **依赖闭包里没有在册文献**（不是「没查成」）。
  - `experiments=[]` ⇒ 闭包里没有数值 / 穷举实验节点。
  - `definitions`：仅 000023 与 000025 有——000029「全局三角定向」、000028「K_3-因子」，`cited_by=['000020']`，`via=[['000023'|'000025','000020','000029'|'000028']]`。
  - `propositions`（引自 `cited_by` / `via` 读数）：
    - 000023：目标 000023；000020（cited_by 000023）；000001（cited_by 000023）；000017（cited_by 000023）；000000（cited_by 000023）。
    - 000024：目标 000024；000016（cited_by 000024）；000017（cited_by 000024）。
    - 000027：目标 000027；000013（cited_by 000027）；000001（cited_by 000027）；000012（cited_by 000027）；000002（cited_by 000013，via 000027→000013→000002）。
    - 000025：目标 000025；000000 / 000017 / 000001 / 000020 / 000012 / 000014 / 000013（cited_by 000025）；000002（cited_by 000013，via 000025→000013→000002）。
- 000000、000012 是 target-is-root，未跑依赖闭包 ⇒ 这两条的 `literature_citations` / `dependency_provenance` 读数**没有给出**（不当成「没有文献」）。

## 五、suggestions

**suggestions = []（空）**，逐条说明为什么空：
1. 四条闭合链（000023 / 000024 / 000025 / 000027）均为 1 组候选、`alternatives=0`、`detour_nodes=[]`、`off_path_ratio=0.0` ⇒ 无绕行、无旁挂；
2. 它们的 `gap_nodes` 全是无依赖的叶（根），不是跳变（除非逐条读正文后发现该有依赖而未录——那是录入缺口，见下）；
3. 000026 的缺口属「依赖边未录」（dependencies 面为空），不属 `detour`（绕远）也不属 `too_hard`（太难）两类新命题建议——处置是补依赖边或确认其自足，归台账维护侧，不由 C 立命题。

## 六、边界与 warnings

- 000026 未落 `analysis_reports`（该次 action 返 ok=False / `error=unwritten_dependencies` / `report_id=None`）：它是**未闭合**的一条，本报告如实列为 unclosed，不读成「到根了」。
- 观测层截断：000023 返回原 6112 字（给 5687）、000025 原 8680 字（给 5687）⇒ 逐边 support_edges 明细以各自单目标报告稿 `manuscripts/C/c-analysis-000002.md` / `c-analysis-000004.md` 为准。
- 本报告是结构读数（链闭合、有无环 / 悬空、形状），**不是**命题成立与否的判决：成立性在 V / H 侧。
