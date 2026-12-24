# `eval_results` 为什么退役：一张没有产出方的表

## 背景

`eval_results` 曾经是评测结果的落点，表头按 `EvalResult` 的字段设计。早期复算发现：产品代码里没有任何地方往这张表写入，真机工作区里的文件全部是空行；2026-11-22 的复查又补了一条计数器证据，结论从“需要补产出方”改成“退役这张表”。

这条记录的用途是：如果有人问“为什么 `eval_results` 不在表清单里”“旧工作区里那个文件还算不算畸形”“要恢复评测该从哪开始”，能在这里看到证据与复算方式。

## 三条证据

第一条是写入方为零。用 AST 扫描 `src/agentflow/`（并覆盖 `tools/`、`scripts/`）里对 `upsert` / `insert` 的实际调用，第一个参数是常量 `'eval_results'` 的调用为零；这排除了注释、字符串与类型名里的同名出现。

第二条是真机工作区里的行数为零。抽查的 51 个工作区里，`data/eval_results.json` 全部存在，`rows` 全部为空。只读文件、只数非空 `rows`，不存在“曾经写过又删掉”的痕迹。

第三条是计数器里没有 `eval` 这一段。51 个工作区的 `data/counters.json` 里连 `eval` 这个号段都没有，说明发号器一次也没有为这张表发过号。“0 行”不是删除的结果，而是从来没有产出。

## 处置

| 面 | 现在的行为 |
|---|---|
| `schema.TABLES` | 不含 `eval_results`；`init()` 不再生成 `data/eval_results.json` |
| `schema.RETIRED_TABLES` | 登记 `eval_results` 的文件名、行类型、主键、退役日期、原因与历史文件读法 |
| `schema.ID_COUNTERS` | 没有 `eval` 一格，避免表没了而类别还在导致每次审计报 `counter_table_missing` |
| `schema.CITATION_PREFIXES` | 保留 `eval` 前缀并指向退役表；历史文档里的 `eval:` 引用仍能解析，`verify` 的引用对账不会被破坏 |
| `store` 读侧 | `read("eval_results")` / `rows("eval_results")` 仍可用：文件在则照旧读出并带 `retired=true`，文件不在则返回空表并带 `retired=true`，坏 JSON 仍抛 `StoreError` |
| `store` 写侧 | `tx.upsert` / `tx.delete` / `mark_dirty` 抛 `StoreError`，错误码 `retired_table`；`tx("eval_results")` 可声明用于读历史，但不取锁 |
| `table.*` 工具 | 对 `eval_results` 受控拒，说明“已退役”，不是“未知表名” |

三态在这里的落点是“已退役”：读到旧表返回 `retired=true` 与原因，不是 `unknown`（不认识的表），也不是 `pass`（空表所以没问题）。历史工作区里那份文件不算畸形，`wellformed` 不会把它报成产物错误。

## 复算

在 `agentflow/` 下（`PYTHONPATH=src`）可以直接核对结构面：

```powershell
python -B -c "from agentflow import schema; print('eval_results' in schema.TABLES, 'eval_results' in schema.RETIRED_TABLES, 'eval' in schema.ID_COUNTERS)"
# 期望：False True False
```

初始化一个新工作区，确认 `data/eval_results.json` 不被生成，再读取该表应得到 `retired=True`、`rows=[]` 与退役原因；尝试写入应得到 `StoreError`，码 `retired_table`。写入方为零可以用 AST 扫描复算：遍历 `src/agentflow` 下全部 `.py`，找 `ast.Call` 里函数属性名为 `upsert` 或 `insert`、且首个参数是常量 `eval_results` 的调用，结果应为空。

## 判据与后续

判据是 `tests/test_eval_results_has_no_producer.py`：原来的“没有产出方”几条保留，另加新工作区不生成、历史文件可读且带 retired、文件缺席是空表不是错、写侧三层拒、退役清单为空时旧表读成“未知表”的反真空，以及 `TABLES` 与 `RETIRED_TABLES` 互斥。判据留在测试侧而不是 `verify.py`，因为 `verify.py` 处于 FC-27 禁改区，动它需要人审。

`eval_results` 的退役不表示“评测不重要”。如果要恢复评测这一档，先补上产出方（谁在什么时机写行、写什么字段）与对应的验收判据，再把 `eval_results` 从 `RETIRED_TABLES` 搬回 `TABLES`；两处都在 `schema.py` 里，导入期的断言会要求同时改，单独改一边会让门报错。
