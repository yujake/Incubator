# 等级是唯一的轴：五元位、派生等级与历史档位

## 一、为什么从“两根轴”改成一根轴

命题“有多硬”与“能不能被引用”曾经各读一套词：等级（`grade`）回答有多硬，档位（`evidence_kind`）回答可不可引，档位由提交方声明、秘书升档或 V 落签时给出。久而久之出现同一五元位配出两种档位、甚至历史档位写着 `proof_review` 而按证据只能算猜想的行，自报的档位换来了本不该有的引用学分。

现在的口径是：**等级是唯一的轴**，由五元位现算；`statements.evidence_kind` 只作历史列保留，写入时由等级反算，判定面不读它。等级由弱到强是 `conjecture`（猜想）< `strong_conjecture`（强猜想，有普通数值实验支撑）< `pre_theorem`（预备定理级，有 V 的成立签）< `theorem`（正式定理，有证明且带机器可核的凭据：Lean 形式化或穷举证书）。另有两档不进入这条强弱序列：概念行的 `not_applicable` 与“错误”。等级由 `evidencebits.derive_grade` 一处现算，任何角色自报的等级都不认；行上缓存的 `bits.grade` 若与现算不一致，`bit_problems` 会报缺陷。

## 二、词表与反算

`evidencebits.GRADES = ("conjecture", "strong_conjecture", "pre_theorem", "theorem")`，`GRADE_NOT_APPLICABLE = "not_applicable"` 刻意不在其中：概念没有真值，不能参与排序，也不能被算进“有几条定理”。`GRADE_ERROR = "错误"` 与 `GRADE_UNJUDGED = "unjudged"` 同样不在 `GRADES` 里，但 `GRADE_ORDER = (GRADE_ERROR, *GRADES)` 把“错误”放在最弱端；比较强弱要读 `GRADE_ORDER` 或 `grade_index`，不要拿 `GRADES.index`。

历史档位只有四个词：`schema.EVIDENCE_KINDS = (proof, proof_review, cross_check, heuristic)`。`GRADE_TO_KIND` 是唯一的换算表：`conjecture → heuristic`、`strong_conjecture → cross_check`、`pre_theorem → proof_review`、`theorem → proof`。写档位必须经 `kind_from_grade(等级)` 或 `kind_from_bits(五元位)`；`kind_from_grade` 对认不出的等级、`not_applicable`、`错误`、`unjudged` 一律返回空串（反算不出来就不写）。`KIND_TO_GRADE` 只用于读存量与审计，绝不参与 `derive_grade`，否则自报档位会变成证据。实验表另有自己的档位词表 `EXPERIMENT_EVIDENCE_KINDS = (proof, cross_check, heuristic)`，没有 `proof_review`，那是实验行的轴，不要和命题等级混用。

## 三、五元位

| 位 | 取值 | 读法 | 谁赋权 |
|---|---|---|---|
| `numeric` | `pending` / `na` / `failed` / `verified` | 只有 `verified` 参与等级；普通数值实验只抬到 `strong_conjecture`，作为“穷举证书”时才配 `proof` 推到 `theorem` | E |
| `proof` | 布尔 | 进入 `pre_theorem` / `theorem` 的门票；引用命题经逐字核过的来源也会置真（凭据是文献代号） | F |
| `reviewed` | 布尔；凭据 `evidence.reviewed_source` 记 `v` / `citation` / 空 | 配 `proof` 到 `pre_theorem`；文献编号占位不算真签 | V（引用命题是“引用”） |
| `formal` | 二维 `{证明号: 状态}` 或标量；逐路径五态含 `stale` | 任一形式化路径 `verified` 即算过；配 `proof` 到 `theorem` | L |
| `audited` | 布尔 | **不参与等级**；落点是并列的 `audited_badge` | H |

`BIT_STATES = ("pending", "na", "failed", "verified")` 是第 1、4 位写侧的四态；第 4 位读侧多一档 `stale`（验过，但不是验的现在这一份）。`audited_badge` 来自 `bits_of`：`audited` 为真且等级不是 `conjecture`、`not_applicable` 时才为真；审过但证据还不够的行没有徽标，不是矛盾。

## 四、`derive_grade` 的判定顺序

`derive_grade(bits, kind="")` 依次判断，命中即返回：

1. `kind == "concept"` ⇒ `not_applicable`；概念行不参与等级链。
2. 存在合规的证伪签（`evidence.refutation_sign`），或 `voided_by.kind` 落在证伪凭据族（反例实验、构造、判词）⇒ `错误`。这一否决先于五元位，哪怕这一行另有真签或机器核验，也必须是“错误”。
3. 其它 `voided_by`（如被牵连的 `cascade`）⇒ 等级清零，回 `conjecture`。
4. `proof` 为真，且（`formal` 汇总为 `verified`，或 `numeric` 为 `verified` 且是穷举证书）⇒ `theorem`。两条机器通道同级：穷举证书与 Lean 形式化一样都能把带证明的命题推到定理档。`numeric` 是否算证书看 `evidence.numeric.certificate`，由 `numericproof` 的穷举结构判据与 V 的签背书填写；普通数值抽样不算。
5. `proof` 与 `reviewed` 都为真 ⇒ `pre_theorem`。
6. `numeric` 为 `verified` ⇒ `strong_conjecture`。
7. 否则 ⇒ `conjecture`。

两条容易误读的地方：`theorem` 不要求 `reviewed`（V 签与机器核验是两条并列凭据，机器通道已在时 V 签不改变结果）；`numeric` 的 `pending`、`na`、`failed` 在等级上等价，只有 `verified` 参与派生。等级读不出来时另有 `unjudged` 一档表示“没判成”，不能折成最弱的 `conjecture`。

## 五、判定面读等级

引用门槛只认等级：`depsection.CITATION_MIN_LEVEL = "pre_theorem"`，`citation_levels()` 从等级序现算可引的集合，`citation_level_allowed(level)` 只认等级词；把历史档位词传进去必须落空。依赖段的写回与校验用 `statement_grade(row)` 现算等级；`agent_f.manuscript.citable_statements` 列等级不低于 `pre_theorem` 的命题；`closing` 的承重判断读等级是否为 `theorem`。`verifications` 的等级重算只算等级，不再写档位。

存量行上可能仍有等级与历史档位不一致：那是历史写入留下的差异，读侧一律以五元位现算的等级为准，重算后会把档位改写到对应档。修正这类差异是纠正自报档位，不是把真结果降级。

## 六、复算与判据

`evidencebits` 是判定的唯一实现，`depsection`、`verifications`、`closing`、`agent_f/manuscript` 等消费方都调用它。判据集中在 ``evidencebits` 的相关回归测试（按证据位/等级现算）`、`tests/test_grade_is_the_only_axis.py`、`tests/test_evidence_bits.py` 等；要确认某条命题当前等级，可对它的 `bits` 调用 `derive_grade`，或读 `verify` 输出里现算的等级字段。历史档位词表与等级词表不相交，`set(GRADES) | {GRADE_NOT_APPLICABLE}` 与 `set(EVIDENCE_KINDS)` 没有交集，这一点也是判据的一部分。

## 七、边界

`GRADE_ERROR` 目前已是读侧的最低档与“错误”状态；`schema.EVIDENCE_KINDS` 里还没有与“错误”对应的档位词，所以 `GRADE_TO_KIND` 不为它反算档位，`错误` 行的历史档位可能留空。`GRADE_UNJUDGED` 只在读不出五元位时使用。概念行与定义行同处 `statements` 表：`kind="concept"` 短路成 `not_applicable`，`definition` 走正常等级链。这两条是现行口径，改动它们需要同步改词表、判据与相关读数（`schema.py` 属 FC-27 禁改区）。
