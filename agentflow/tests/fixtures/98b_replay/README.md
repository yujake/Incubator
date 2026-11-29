# tests/fixtures/98b_replay —— 一份可重放的旧工作区（判据夹具）

> 这是 `projects/paper-rewrite-98b` 的**只读复制**（2026-11-10 导出）。判据要能在任何机器上跑，
> 而 `projects/` 被 git 忽略、干净克隆里没有 —— 所以把要重放的那 5 份手稿 / 5 行验证台账 /
> `statements` 冻在这里，每次跑先复制到 `tmp_path`，绝不碰真工作区。

## 谁读

改签 / 验证台账口径的人，和要复算"98b 那次为什么是 0 signed"的人。
使用方是 `tests/test_98b_replay_reads_zero_signed_and_no_lock.py` 与
`tests/test_kind_and_grade_axes_are_decoupled.py`。

## 里面是什么

| 路径 | 是什么 |
|---|---|
| `data/statements.json` | 5 条命题行（98b 当时的台账） |
| `manuscripts/B/b-proof-000000.md` | 在册规范名的稿 |
| `notes/b-proof-00000{1..4}.md` | 四份 **legacy 落点**的稿（`notes/` 不是规范目录） |
| `verifications/00000{0..4}.jsonl` | 7 行验证台账（5 个文件；`000001` 那一个 3 行），结论 / 停因 / sha |

> **2026-11-23 落点迁移（只搬路径，字节未改）**：规范名那一份原先冻在 `reports/b-proof-000000.md`，
> 而产出现行的族目录是 `manuscripts/B/`（`manuscriptfamily.dir_of("b-proof")`）。判据
> `tests/test_98b_replay_reads_zero_signed_and_no_lock.py` 按现行落点读它，于是把这一份
> **原字节**搬到 `manuscripts/B/b-proof-000000.md`（sha256 搬前搬后同为
> `F14BB0D93276A0DA705619A3E81CFC8849EA37F4EDF93C8DD035B40CD2A4B24C`）。四份 legacy `notes/`
> 不动 —— 它们本来就是"旧落点"的那一半样本。

## 它钉的四格（判据原话）

- **0 signed**：五条都没有可复算的凭据（98b 没有 `out/vsigns/`）；
- **3 retry_report**：停因全是 `report_gap`（程序性，不是数学缺陷）⇒ 同一 sha 原样再送；
- **2 stale**：000002 / 000004 的现行正文没有台账行（旧版审过）；
- **0 rejected**：math 的两条落在旧版正文上，不在现行正文的判定链里。

两条"不许"：**不许读成 unsigned**（有台账行 ⇒ 永远不是"从未送审"）、
**不许锁 sha**（`retry_report` 不是 `rejected`，可原样再送）。

## 怎么用

```powershell
python -m pytest -q tests/test_98b_replay_reads_zero_signed_and_no_lock.py
```

**不要手改这些文件**：它们是历史现场，不是可再生的生成物。要新增重放样本，另开一个
`tests/fixtures/<名字>/` 并写清来源与导出日期。
