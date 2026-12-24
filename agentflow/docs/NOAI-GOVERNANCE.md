# FC-27 禁 AI 区：机制、批准与边界

## 一、为什么要有这道门

有一类改动的错误代价不可逆：权限被放宽、评测口径被改、来源去重键偏移、schema 迁移写坏磁盘、发布门被绕开、证明检查的桥接层说谎。这类错误往往单测、类型检查和 lint 都过得去。因此本系统把“哪些文件只能由人编写或由人逐行走查”写成机器可执行的清单，命中之后需要 2 名独立的 reviewer 批准，或者走多审计者、多维度、全无发现的机器审计通路。

面向 AI 编码者的硬约束写在 `AGENTS.md`，其中 `<!-- NOAI-MANIFEST:BEGIN -->` 与 `<!-- NOAI-MANIFEST:END -->` 之间的清单与仓库根 `.noai-paths` 逐条一致。判据实现是 `scripts/noai_gate.py`，批准台账是 `.noai-approvals.json`，机器审计的回执链是 `.noai-audit-receipts.jsonl`。

清单把七类不可逆错误平移到本领域：`solver-core`（检索、抽取、判重核心）、`prover-bridge`（证明检查器桥接）、`provenance-dedup`（来源与去重键）、`schema-migration`（表结构与存储布局）、`eval-criteria`（评测口径与收工门）、`release-deploy`（发布与部署）、`auth-audit`（权限与审计）。当前 `.noai-paths` 有 71 条路径，清单自身、台账、`AGENTS.md` 与 `scripts/noai_gate.py` 也在其中，否则放宽门或改台账本身就不需人审。

## 二、三种结论与退出码

```text
0 = clean          查过了：没有命中禁改区，或命中项的 hash 与台账一致且已有足够批准
1 = requires_human 查过了：命中且未获批准（未登记 / hash 已漂 / 人数不足 / 台账自指）
2 = unknown        没查成：清单或台账读不到、解析不了、结构不对、没给改动集
```

`unknown` 绝不是 `clean`。清单不存在或解析失败、命中但台账不存在或不是合法 JSON、台账结构不合规（版本不认识、条目缺字段、同一路径两条）、命中路径内容读不到，都走退出码 2。没有命中时判 `clean`，台账读不读都不影响这个结论；只有需要批准时才要求台账可读。

判定模式要求改动集恰好来自 `--paths`、`--stdin`、`--git` 三者之一：一个都不给或同时给多个，都判 `unknown`。`--git` 取“已提交的 `--since <ref>..HEAD` 改动 ∪ 未提交改动 ∪ 未跟踪的新文件”；不给 `--since` 时它看不见已提交的改动，改动集为空会判 `unknown` 而不是 `clean`，因此 CI 必须给基线。`git` 给出仓库根相对路径，门的匹配会同时尝试仓库根相对、项目根相对与裸文件名三种候选。

`--check-consistency` 核对 `.noai-paths` 与 `AGENTS.md` 的清单是否逐条一致（0 一致 / 1 不一致 / 2 读不到）；`--check-ledger` 只读核对清单路径是否都在台账里有条目（0 干净 / 1 有漏登记 / 2 没查成）；`--check-canonical` 核对门用的规范哈希口径与 `agentflow.signatures` 是否一致（0 一致 / 1 分叉 / 2 没查成）。这三条命令有各自的码表，与改动集判定模式的 0/1/2 不是同一套语义。`--root`（缺省自动探测仓库根）决定清单、台账与 `AGENTS.md` 的解析位置；在沙箱里演练时给 `--root <沙箱>`，必要时再用 `--manifest`、`--agents-md`、`--ledger` 显式指路。

## 三、内容哈希台账

`.noai-approvals.json` 为每条命中路径记下当前内容的 sha256、清单项与类别、谁写的（`authored`：`human` / `ai-agent` / `unknown`）、改了什么（`change_note`）、本轮是否改过（`changed_this_session`：`true` / `false` / `null`），以及人工走查记录（`reviewers`）。`authored_basis` 说明署名结论有多强：`attested` 是有直接证据的声明，`inferred` 是从 mtime 与会话边界推断；缺这一格视为结构不合规，判 `unknown`。“登记了它”与“它被改过”是两件事，所以 `changed_this_session` 必须有第三态。

哈希是字节级的，不做行尾或编码归一化：假 `stale` 只是让人多走查一次，可恢复；假 `approved` 会让没走查的版本被当成走查过的版本，不可恢复。命中之后逐条比对台账里的 sha256 与磁盘当前内容的 sha256：不一致判 `stale` 并打出两个哈希的前 12 位；一致才继续看批准数。`stale` 在默认判定路径上也会只读地补一行对账，不改 verdict 与退出码；读不到台账时说的是“没查成”，不是“没有 stale”。

理由码帮助人决定下一步：`unregistered`（先跑 `--baseline` 再走查）、`stale`（被批准的那一版不是现在这一版，先确认复核对象）、`insufficient_reviewers`（不同姓名的 reviewer 不足 2 名）、`ledger_self_approval`（命中台账自己，永不批准）、`hash_unavailable`（拿不到内容）。

## 四、登记不等于批准

`--baseline --paths <文件…>` 是登记与刷新：写 sha256、`glob`、`category`、变更摘要，`reviewers` 永远是空数组。`--approve <文件> --reviewer <姓名> --scope "<走了哪些行/函数>"` 是人的走查签字：只能由人运行，`--reviewer` 与 `--scope` 都不能为空或泛泛而谈，且要求台账里的 hash 与磁盘一致，不一致就拒绝写入并以退出码 2 结束。两者合成一个动作，就等于让 AI 自己给自己发批准。

刷新时有两条刻意的规则。内容哈希变了，清空该条的 `reviewers`：旧签名批准的是旧那一版，留在新哈希上就是“批准之后又被悄悄改了”。内容哈希没变，保留已有 `reviewers`：台账钉住的是内容版本，不是某一次登记动作；否则人越勤快重跑基线，人工走查记录越容易被摧毁。`--baseline` 里不命中禁改区的路径不登记，整体退出码为 2（部分没做成就不能报 0），命中的路径照常登记。

批准数按不同姓名计，不按记录条数计；同一个人签两次不算两名 reviewer，但签名记录照实保留。`REQUIRED_APPROVALS_ON_HIT = 2` 写死在 `scripts/noai_gate.py` 里，不做成可配置项：一名 reviewer 与“作者自己再看一遍”在结构上无法区分；可配置的准入门槛等于没有门槛。台账不能批准自己：如果命中集里出现 `.noai-approvals.json`，永远判 `unapproved`，理由码 `ledger_self_approval`，优先于 hash 与人数判定；`--approve` 也拒绝给台账自己签字。

## 五、第二条通路：机器审计回执

除人工 reviewer 之外，还有一条由 `--record-audit` 记录的通路：多个子代理在多个维度上独立审计、全部未发现问题，也可视为通过。它绝不写 `reviewers`，两条通路在台账里分列。机审至少要求 2 名独立审计者、3 个不同维度（维度取自 12 个受控取值，如 `schema`、`eval`、`docs`），并要求每个审计者有盘上的证据文件（`--evidence-path`，写入时记下 sha256、判定时重算核对）、给出负控（`--negative-control`，证明同一套判据在改前版本或已知坏样本上确实能报出这次修掉的缺陷）、`--audit-scope`（至少一个符号名能在证据文件里找到）与开审时刻的 `--audit-started-sha256`。每次机器审计追加一条到 `.noai-audit-receipts.jsonl`，每条把前一条的哈希写进自己参与哈希的内容，形成回执链；门判定时会重算整条链，链缺失、断链或没有这一版的记录，判 `unknown`。

两条通路都为了同一个原则：结论要能被复核。

## 六、操作流程

```text
python scripts/noai_gate.py --check-approvals --paths src/agentflow/verify.py
python scripts/noai_gate.py --baseline --paths src/agentflow/verify.py --note "本轮改了什么"
# 人逐行读文件、对照复核要点，再签字（或走 --record-audit 机审通路）
python scripts/noai_gate.py --approve src/agentflow/verify.py --reviewer "张三" \
    --scope "verify_all + number_without_eval_scope: 全文"
python scripts/noai_gate.py --check-approvals --paths src/agentflow/verify.py
```

CI 的常规写法是 `python scripts/noai_gate.py --git --since <ref>`，需要批准时再加上 `--check-approvals`；`--json` 输出机器可读结果。

## 七、这道门做不到什么

1. **哈希一致不等于实现正确。** 台账证明的是“这一版就是被批准的那一版”，不证明它是对的；门变绿不能替代语义走查。它也抓不到已经发生的那次改动内容：`--baseline` 之后能抓到的只是从此往后的漂移。
2. **它不替你判断改动集。** `--check-approvals` 需要调用方给出改动集；`--git` 不给基线时看不见已提交改动。哪些文件改了仍然要人说，或者给一个基线。
3. **它不保护清单之外的文件。** `.noai-paths` 漏一个文件，门不会报错，只会不命中，这是静默的假阴性；清单完备性要人定期复查。
4. **`unknown` 需要人真的停下来。** 门会正确报 `unknown`，但没有任何机制阻止人在 `unknown` 状态下继续；要让它真的拦人，必须把退出码接到 CI 的阻断判决上。
5. **`--approve` 拦不住不诚实的人。** 它记录谁、何时、走了哪些行，但无法验证签名者真的读了；`authored_basis: "attested"` 同样无法机械验证。它的作用是把“没走查”变成需要刻意说谎才能做到的事。
6. **它不防篡改，也不替代多类别走查。** 台账本身可以被改写，能做的只是让改写留下需要人走查的记录；同一路径命中多条 glob 时其余命中只记进 `also_hits`，各类别的复核要点是否都被走查过，仍要靠人在 `--scope` 里写清。

延伸阅读：面向 AI 编码者的硬约束见 [`../AGENTS.md`](../AGENTS.md)；这道门与提示词、测试相关的日常开发纪律见 [`TEACHING-VERSION-BUMP.md`](TEACHING-VERSION-BUMP.md)。判据见 `tests/test_noai_gate.py`。
