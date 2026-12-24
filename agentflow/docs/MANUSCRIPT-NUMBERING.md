# 稿号体系：一个角色一套号，一份文件一个号

## 1. 稿号回答什么

手稿（证明稿、数值稿、报告稿）的编号与命题号、计划号、实验号、台账主键都无关。原因很直接：改一份稿不应挪动别人的号段，而“稿是第几份文件”和“命题是第几条知识”本来就是两套计数。稿名只回答“这是哪一族第几份稿”；稿与命题、实验的对应关系写在稿头（如 `- 命题号：stmt:000030`）与台账的 `manuscripts` 里，读侧按那几行找，不按文件名里的数字猜。

稿的身份是 `(族, 六位号)` 两列，不是裸号：`f-proof:000000` 与 `b-proof:000000` 是两个不同的对象。新稿号遵守“一个稿号 = 一份文件 = 一份证明”：产出侧规范名不带 `-p2` 这类证明号后缀。同一条命题有多份证明时，区分它们的是台账里的**路径号**（`proof_no`），不是稿号；同一条命题的 F 稿、B 稿、E 稿也各有自己的族号，互相可以不一致。

## 2. 唯一判定表：七族加一个只读档

族的身份、前缀、目录、号形、要不要签都由 `manuscriptfamily.FAMILIES` 一张表声明，其他模块只做派生。目录是身份的一部分：名字对了而目录不对，不是那一族。

| 族 | 前缀 | 唯一目录 | 号形 | 签载体 | 用途 |
|---|---|---|---|---|---|
| `f-proof` | `f-proof-` | `manuscripts/F/` | 六位；老盘另认 `plan-<数字>` | 是 | F 的证明稿 |
| `b-proof` | `b-proof-` | `manuscripts/B/` | 六位 | 是 | B 的稿（收录、优化、证伪论证等） |
| `e-proof` | `e-proof-` | `manuscripts/E/` | 六位 | 是 | E 的穷举证明稿 |
| `e-num` | `e-num-` | `manuscripts/E/` | 六位 | 否 | E 的普通数值结果稿 |
| `a-report` | `a-report-` | `manuscripts/A/` | 六位 | 否 | A 的检索汇报稿 |
| `c-analysis` | `c-analysis-` | `manuscripts/C/` | 六位 | 否 | C 的分析报告稿 |
| `d-research` | `d-research-` | `manuscripts/D/` | 六位 | 否 | D 的研究稿 |

判定表还声明每族允许/缺省请求的格、派生列、`evidence_kind`、`kind` 缺省与出处来源。`f-proof`、`b-proof`、`e-proof` 要 V 签；`e-num` 走数值绿色通道，允许 `numeric_evidence`，缺省 `kind=conjecture`、`evidence_kind=cross_check`；`e-proof` 缺省 `kind=theorem`、`evidence_kind=proof`；`f-proof` 缺省 `kind=conjecture`、`evidence_kind=heuristic`。`b-proof` 的 `evidence_kind` 与 `kind_default` 留空，因为它们按签与台账现值现算，不由表写死。`e-proof` 与 `e-num` 的出处来源是 `experiment_id`（`exp:<号>`），其余几族读 `manuscript_path`。

名字读数分五档（`manuscriptfamily.classify_manuscript`）：

- `family`：族、目录、号形都对，如 `manuscripts/F/f-proof-000012.md`。
- `legacy`：名字属于某族、目录不对（如 `reports/f-proof-000012.md`、`notes/b-proof-000003.md`），或带历史后缀 `-vN`。这类只可列出、可预览，不可签、不可收录；`proof_no` 恒为 0，`-v2` 不是“第 2 份证明”。老盘 `reports/` 已退役。
- `bad_name`：像手稿而号解析不出，如 `manuscripts/F/f-proof-abc.md`、`f-proof-000003-p2.md`（对齐后不再认 `-pN` 后缀）。
- `unrecognized`：不是手稿族名字，如 `manuscripts/D/RESEARCH.md`、`notes/A.md`。`e-num` 只认 `manuscripts/E/`：同名文件出现在旧落点 `work/E/` 或 `reports/` 时直接是 `unrecognized`，不做兼容读。

`e-num` 与 `e-proof` 同住 `manuscripts/E/`，靠前缀区分。`a-report`、`c-analysis`、`d-research` 是“一个角色一套稿号”的产物，不是签的载体（`needs_sign=False`、`allowed=()`），`sign_carrier` 对它们返回 `numeric_manuscript_is_not_a_sign_carrier` 或 `manuscript_not_in_family`。旧四位号读侧仍按号形认，但新发号一律六位；`manuscriptids.is_manuscript_id` 与 `canonical_rel` 只接受六位。

## 3. 发号：每族一条计数器，占用就往前推

号源在 `manuscriptids.py`。七族在 `data/counters.json` 的 `counters` 对象里各占一个键：

| 族 | 计数器键 |
|---|---|
| `f-proof` | `manuscript`（沿用 F 的历史键名） |
| `b-proof` | `bmanuscript` |
| `e-proof` | `emanuscript` |
| `e-num` | `enummanuscript` |
| `a-report` | `amanuscript` |
| `c-analysis` | `cmanuscript` |
| `d-research` | `dmanuscript` |

同一个 `counters.json` 里还住着命题 `stmt`、实验 `experiment`、文档 `doc` 等台账号段；它们是不同的键，互不覆盖。

`next_manuscript_id(root, family=..., owner=...)` 的步骤是：读这一族的计数器（读不出或坏值当 0）；从该值起，只要规范文件 `manuscripts/<角色>/<前缀><六位号>.md` 已存在、或这个号已被**别的写者**在占用登记里认领，就继续加一；超过 `999999` 抛受控的 `ManuscriptIdError`，不静默升位宽；否则把计数器写成“发出的号 + 1”，原子写回 `data/counters.json`，再返回六位号。`peek_manuscript_counter` 只读、不写盘。

两个直接后果：

1. **绝不覆盖别人的稿**。若 `f-proof-000011.md` 已躺在盘上而计数器只到 11，发号会跳到 12，计数器写成 13，下一个号是 13；11 成为一个空洞。空洞是允许的，号不复用；`instance_numbers(root, owner=…)` 从占用登记反推某个写者拿过哪些号，不另存一份清单。
2. **并发边界要说清**。同一进程内用模块级 `RLock` 串行；跨进程抢同一个号不在号源的承诺里（`store` 的写者锁管不到手稿文件）。写者身份的互斥由下一节的占用登记负责——两份稿真正落地之前，落稿口要核对占用，`other` 与 `unknown` 一律受控拒。

占用的检查对象是规范路径上的文件，不看旧落点里的同名文件；`reports/`、`work/` 下的文件既不占新号，也不会被新号覆盖。

## 4. 占用登记：谁在写这一份

号源只回答“这个号在盘上被占了没有”，回答不了“这份稿归谁写”。后者记在 `runs/manuscript-claims.json`，由 `claim_for_write` 维护，跨进程用同名 `.lock` 文件锁（等锁 10 秒，拿不到或缺写者身份都返回 `unknown`，不当成没人占）。

每一笔登记是一个 holder，键是稿的相对路径；收编登记用 `intake:<rel>` 命名空间，与“谁写这份稿”的裸路径键互不覆盖。holder 记 `owner`、`role`、`task_id`、`instance_code`、`instance`、`roster_name`、时间，以及可选的 `sha256` / `family` / `target`。判定“是不是同一个人”看的是**实例级绝对编码** `instance_code`，不是 actor 字符串或名册名；同一实例跨 summon 仍是自己，两个同名实例（例如两个都叫 `F2` 的 F）不是。老登记没有实例码时，能借 `store` 把当时的 `task_id` 解析成实例码就比；解析不出且本笔有码，判 `unknown`；两边都没有码的直调/夹具才退回比较 `task_id`。

`claim_for_write` 返回四档 `state`：

- `free`：没人占，或旧文件不在盘上；本笔登记给自己；
- `mine`：同一实例续写同一份稿，放行；
- `other`：被另一实例占着，受控拒；`takeover=True` 只用于收编（同一份稿可被不同实例先后收编），写者登记不允许接管；
- `unknown`：读不成、写不成、没写者身份或判不了是不是同一实例，受控拒（判不了不是可以写）。

`next_manuscript_id(owner=…)` 发号时会顺手做一次 `claim_for_write`，这是“自动分号”那一半；落稿口再核对一次，是“显式指定了别人的号就拒”那一半。释放与身份冲突的辅助在 `manuscriptclaims`（墓碑释放、`effective_holder`、`release_claims_for`），转交与认领在 `manuscripthandover` / `manuscriptresponsibility`；它们仍共用这一份登记。

## 5. 开稿四步与角色—族绑定

`manuscriptopen` 把开稿收成一条路：写命题 → 过命题形态闸（`Secretary.judge_proposition_form`）→ 过审之后才拿稿号 → 落骨架（稿头 + `## 命题` + 空分节 + 空 `## 依赖`）。形态闸不过时号源一个字节都不动，避免“拒了还烧号”。骨架不要求 `## 证明` 非空；`e-num` 的骨架写 `## 数值结果` 而不是 `## 证明`。

角色与族绑定：F 只能开 `f-proof`，E 只能开 `e-proof` / `e-num`，B 只能开 `b-proof`（`manuscriptproducers.ROLE_FAMILIES`）。写口另有一组受控码：`manuscript_family_not_owned`（不是你的族）、`manuscript_name_not_canonical`（旧名/旧目录，先落规范名）、`manuscript_id_not_issued`（号不是这一族号段发的）、`manuscript_not_on_disk`、`manuscript_section_not_writable`（`## 命题` 只归开稿口；未知节名不受理）、`manuscript_retired`（所属命题已放弃或已判错，稿随命题只读）、`manuscript_unreadable` / `manuscript_write_failed` / `manuscript_id_unavailable`。已拿签的稿由 `manuscriptfreeze` 冻结为只读，数据只来自 V 的颁发表。

例如：F 写出一条命题，形态闸判不过，号仍停在 000011；改好过审后拿到 `f-proof-000012`，骨架落在 `manuscripts/F/f-proof-000012.md`，F 的 `manuscript` 计数器变为 13。若同一实例重写这份稿，占用登记是 `mine`；另一个 F 实例硬要写 000012，落稿口读成 `other`，一个字节不写。

## 6. 多稿与路径号：`proof_no` 不是稿号

一条命题可以有多条证明路径。B 收录时把“第几条路径 ⇒ 哪份稿”记在 `statements.manuscripts`（`{路径号: 稿路径}`），并并列记一份记录时的字节 sha 在 `statements.manuscript_sha256`；`statements.proof_no` 指向现行那条路径，`proofs[]`、`proof_history[]`、`reviewed_by_proof` / `reviewed_sha_by_proof` / `optimized_by_proof` 都按路径号分格。`manuscriptpaths.path_reading` 把 `dependencies.path_group`、`statements` 的证明清单与逐路径稿记录、`verifications.path_group` 四路对上，回答“现在有几条路径、每条是哪份稿”。

分配规则在 `assign_path_group`：同一份正文（同正文 sha）或同路径重复收录沿用原号；新正文排在已占最大号之后；被“优化栏 = 难以自证”的路径是**空号**，不占号，新稿落在最小的空号上替换它（空号只在 `max(已占号)+1` 以内才算，不替它跳号）。例如路径 1 记着难以自证、路径 2 已占，新稿落回路径 1；路径 1、2 都占着，则新稿是路径 3。

`proof_no` 退场的含义是：它只在台账里有意义，不再是 V 签的身份。`vsigns` 写签时**不写** `proof_no`；签文件里也不写 `statement_id`（12-06 起）与 `proof_no`（12-20 起），二者只当老签读数、不参与认签；身份是正文 sha（`artifact_sha`）与稿路径（`artifact_path`）。`sign_of` / `sign_reading` / `signed_table` / 冻结对老签仍按缺省 1 兼容。读侧要回答“这一签盖的是哪条路径”，按台账里的稿路径与正文 sha 反查；继承复核台账里的 `proof_no` 也由 `inherit_proofpaths.credential_proof_no` 按“同一行 `manuscripts` 里路径相同”找回新号（同路径重号时先保留旧号若它仍是该路径的槽，其次现行号，最后最小槽），vsign 不在反查范围。

继承时 `keep_signed_proof_paths` 会把命题的路径收干净：只留自己的 V 签盖住的路径（现行路径若只读到 `signed_other_copy` 也保留，以免断指针），剔除未签/借签/被拒的路径与对应 `proofs`、`proof_history` 条目；剩余路径按旧号升序重编 1..N，并同步 `manuscripts`、`manuscript_sha256`、`reviewed_*_by_proof` 等映射的键。若一条已签路径都没有，整行原样退回，不靠猜重编把现行指针改坏。签绑定的正文（`proof_text` 等）不重写，改动会记 `signed_body_kept`。

一个具体例子：`stmt:000030` 的 `manuscripts` 是 `{"1": "manuscripts/F/f-proof-000010.md", "2": "manuscripts/F/f-proof-000012.md"}`，`proof_no` 为 `"2"`。F 新写一份 `f-proof-000014.md`、B 收录后路径号是 3。同一条命题的 B 优化稿是 `manuscripts/B/b-proof-000007.md`，它的稿号是 B 族的 7 号——与 F 的 10/12/14、命题的 30 都没有换算关系。优化稿可以替换路径 3 的证明正文并重拿 V 签，但 F 的稿号不会变成 B 的稿号。

## 7. 其它编号：程序、实验、Lean 与文档

- **实验号**：`experiments.experiment_id`，由 `Tx.alloc_id("experiment", segment=…)` 发。E 用 `experiment` 计数器（从 0 起），L 用 `experiment:L`（从 500000 起）；`schema.ID_SEGMENTS` 与 `ROLE_SEGMENTS` 是唯一声明，两段互不穿插，越段抛 `IdExhausted`。E 的脚本与日志直接借实验号：`code/exp/exp-<六位>.py`、`out/exp-logs/exp-<六位>.log`，一份脚本第一次落成哪行就取哪行的号，重跑沿用同号。
- **Lean 程序号**：`data/counters.json` 的 `formal` 键，由 `programpaths.next_formal_id` 发六位号，占用检查扫 `code/formal/` 与 `out/formal-logs/`（含 `__p<n>` 与 `.steps.jsonl`）；对应 `code/formal/formal-<六位>.lean` 与 `out/formal-logs/formal-<六位>.steps.jsonl`。同一号的多份证明用 `__p<n>` 后缀（`formal_program_rel(formal_id, proof_no)`），不是新稿号。号段用尽抛 `ProgramNameError`。继承落完文件后用 `raise_formal_counter` 把 `formal` 抬到已用最大号 + 1。
- **文档号**：G 的 `documents.doc_id` 由 `tx.alloc_id("doc")` 从 `doc` 计数器发六位号；`doc.build_document` 缺省把正文写到 `manuscripts/G/<doc_id>.md`（`out_path` 可另指），`doc:` 是它的引用前缀。`documents` 是台账行，不是手稿族；论文成品的 `out/package/main.tex` 不走文档号。D 的研究报告行（`kind=research`）与 A/C 的报告行同理：`analysis_reports.report_id` 是台账主键，C 的 `manuscripts/C/c-analysis-<号>.md` 与 A 的 `manuscripts/A/a-report-<号>.md` 是各自族号，两者并存而不是同一个号；C 旧盘的 `work/C/<report_id>-<kind>.md` 只读兼容。
- **台账主键**：`schema.ID_COUNTERS` 覆盖 `lit`、`relation`、`question`、`conjecture`、`report`、`experiment`、`plan`、`doc`、`dep`、`stmt`、`finding`、`usage`、`candidate` 十三类，统一六位、统一走 `Tx.alloc_id`。`r-` / `p-` / `t-` 开头的检索请求、重抽取请求、任务号是过程记录，不进编号空间，也不与上面的计数器共用号段。

## 8. 继承：默认现场领号，`--preserve-ids` 保留源号

默认继承不让继承模块自己算号。`inherit_renumber` 先按确定性顺序排：同一族内旧稿号升序、同一表内旧主键升序；然后逐份调 `next_manuscript_id(root, family=…)`、逐行调 `tx.alloc_id(kind, segment=…)`，计数器由分配器自己推进，继承不直接写 `counters`。因此源里有几份就烧几个新号，第二次继承继续从目标当前号往后发；目标里已经有同一源那几条的继承账（`known`）时跳过，不重复压已继承的行。

哪些东西会领新号：五张继承表 `statements`、`literature`、`relations`、`experiments`、`dependencies`（只有它们的 `id_kind` 在 `ID_COUNTERS` 里），以及继承闭包里出现的手稿文件（按族分）。`documents`、`analysis_reports`、`conjectures`、`tasks` 等按设计不继承：它们是过程账或上一趟自己的产出，搬过去要么撞号，要么把上一趟的运行史当成本趟的；`doc:`、`report:` 一类引用也不改写为不存在的目标号。

`--preserve-ids` 是另一档，只支持**空目标的单源首次继承**：把源稿号、源表主键原样保留，并把各计数器抬到已用最大号 + 1（只抬不发、不烧号）。目标里已有该源的继承账时受控拒（`preserve_ids` 只支持空目标……）。它还要防一种静默错位：重编号后，某条签绑定证明正文里引用的旧 `stmt:NNNNNN` 如果指向没有被继承的源行，却恰好等于另一条源行领到的新号，那就会“引到语义不同的行”。`inherit_preserve` 会把这种碰撞找出来抛 `InheritStaleReferences`，整笔受控失败、一个字节不写，并在报文里逐条列出“哪条证明引用了哪个旧号、新号现在归谁”，建议改用 `--preserve-ids` 或先修订源证明正文。

继承落盘后，旧盘上的 `formal-<号>.lean` 由 `raise_formal_counter` 对齐号源；未继承的旧 fault 不污染继承签；继承签按稿反查现行 `proof_no`。

## 9. 边界与复算

不兼容的面要如实说：旧 `reports/` 目录、`-vN` 后缀、`-pN` 后缀、`work/E/` 旧落点都不再是规范稿；`legacy` 档可读可列但不可签不可收录；`work/<角色>/` 是草稿区（如 C 的工作稿），不是任何手稿族的落点。`verify` 会按命题行的 `manuscript_id` 拼规范名查盘，找不到报 `statement_manuscript_missing`（悬挂号）。`work/` 里的旧报告文件另有 `report_legacy_layout` 警告，不读它的内容。

复算（在 `agentflow/` 下）：

```powershell
$env:PYTHONIOENCODING='utf-8'
python -B -c "import sys;sys.path.insert(0,'src');from agentflow import manuscriptfamily as M;print(M.FAMILY_ORDER);print(M.classify_manuscript('manuscripts/B/b-proof-000007.md')['tier'])"
python -B -c "import sys;sys.path.insert(0,'src');from agentflow.manuscriptids import FAMILY_COUNTERS,peek_manuscript_counter;print(FAMILY_COUNTERS);print(peek_manuscript_counter(r'<工作区>',family='b-proof'))"
python -B -c "import sys;sys.path.insert(0,'src');from agentflow import inherit_renumber as R;print(sorted(R.ID_TABLES))"
```

表、事件与号段的存储层机制另见 `LEDGER-MECHANICS.md`；工作区目录规范另见 `WORKSPACE-LAYOUT.md`。
