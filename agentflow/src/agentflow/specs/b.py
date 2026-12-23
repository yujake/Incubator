"""角色 B 的声明：动作表 + 边 + 写集 + 职责与门面。

这一份是权限面的真身：`capabilities.py` 从它派生 `CAPABILITIES` / `ALLOWED_EDGES` /
`WRITE_SETS`，`agent_b` 包只是把它再导出一次。
所以本文件在 `.noai-paths` 里受保护（改它等于改权限面 ⇒ 需要 2 名人审）；
与派生表逐格一致的判据见 `tests/test_agent_spec_reconciliation.py` 与
`tests/test_capabilities_two_layer.py`。
"""
from __future__ import annotations

from .. import manuscriptintake as _MI
from .. import schema as S
from ..agentspec import (
    _ARR_I,
    _ARR_OBJ,
    _ARR_S,
    _B,
    _I,
    _N,
    _OBJ,
    _S,
    ActionSpec,
    AgentBrief,
    AgentSpec,
    BuilderDeps,
    _obj,
)
from .b_ingest_policy import (
    B_METHOD_POLICY, INGEST_POLICY, MULTI_PROOF_POLICY, STAGE_TWO_AUTHORITY,
    STAGE_TWO_DUTY, TIER_AUTHORITY)
from .b_sign_policy import ABANDON_ADOPT_POLICY, SIGN_INGEST_AUTHORITY, SIGN_SUBMIT_POLICY
from .b_wait_policy import CLOCK_WAIT_POLICY as _CLOCK_WAIT_POLICY
#: 本角色的动作表。
ACTIONS: tuple[ActionSpec, ...] = (
    ActionSpec(
        "B", "run_once",
        "抽取一篇待处理文献的概念与关系（含引文逐字回验）",
        _obj({}), "BRunResult",
        side_effect="write_local", handler_name="run_once",
    ),

    ActionSpec(
        "B", "reprocess_once",
        "处理一条定向重抽取请求（I4）",
        _obj({}), "dict（status/result/touched_relation_ids）",
        side_effect="write_local", handler_name="reprocess_once",
    ),

    ActionSpec(
        "B", "run_reprocess",
        "连续处理重抽取请求（有界：max_requests）",
        _obj({"max_requests": {**_I, "minimum": 1}}),
        "汇总 dict", side_effect="write_local", handler_name="run_reprocess",
    ),

    ActionSpec(
        "B", "decide_structural_duplicate",
        "判定一组结构重复候选该不该合并（I5，纯判定，不写库）",
        _obj({"candidate": _OBJ, "concepts": {"type": "array", "items": _OBJ},
              "relations": {"type": "array", "items": _OBJ}},
             ("candidate",)),
        "判定 dict（merge / survivor / reason）",
        side_effect="read", handler_name="decide_structural_duplicate",
    ),

    ActionSpec(
        "B", "resolve_structural_duplicate",
        "执行合并判定（写 statements 的 status=superseded + relations 的 status；"
        "S1r 并表前那一格是 concepts 的 merged_into）",
        _obj({"candidate": _OBJ}, ("candidate",)),
        "合并结果 dict", side_effect="write_local", handler_name="resolve_structural_duplicate",
    ),

    ActionSpec(
        "B", "run",
        "连续抽取（有界：max_docs）",
        _obj({"max_docs": {**_I, "minimum": 1}}),
        "汇总 dict", side_effect="write_local", handler_name="run",
        # 外部轴 = egress：`AgentB.run` 会经由 OCR 读 PDF，而 `ocr.run` 首次构造
        # easyocr Reader 要下约 100MB 模型 ⇒ 这条链路真的触到我们不拥有的事。
        # 独立声明（B-2）：`B.run` 是连续抽取、`ocr.run` 是一次 OCR；`B.run` 登记为"没有同名工具"并由 `own.run` 注入。
        # 效果轴保持 `write_local`（它写 literature / relations / statements 等表）。
        external="egress",
    ),

    # ---- `register_statement`
    # 为什么必须有它：主控只能 `conductor.summon` 动作，而"把论文里的定理登记成
    # `statements` 行"原先只有工具（`table.create`）⇒ 命题台账建不起来，G 没有可引的依据、
    # H 也没有可审的对象；B 的边界里写的"命题台账三件套缺一不可"就是这个动作的执行面。
    # 两根轴：效果轴 `write_local`（一个事务写 `statements` 一行，写库前核 `literature` ⇒
    # 写集必须含这两张表）；外部轴 `none`（纯本地写库）。
    # 摘要只留调用方会当场撞上的硬约束：`origin` 条件阶梯、`doc_id` 形态、
    # `quote_verified` 非 true 要理由。
    ActionSpec(
        "B", "register_statement",
        "把一条命题登记进命题台账（`statement_full` 是含完整假设的正文；写库前逐条硬校验，"
        "出处不在库里就整笔不写）。`origin` 决定其余必填项 —— external_lit 要 `source_lit_id`"
        "+ `page_range`；own_result 要 `doc_id`（六位十进制编号）或 `line_range`。"
        "`proof_manuscript` 是证明正文的载体（证明稿，proof manuscript；在册也给稿：F/E 的稿，或你自己改写的 "
        "`manuscripts/B/b-proof-<命题号>.md`）；只给 `proof_text` / 内联 `proofs` 的正文不算交了稿，"
        "依赖面也读不出来。**没有稿不拒收**：落最低等级（「猜想」）并进待办 —— 但补的是稿，"
        "不是往参数里贴一段正文。`quote_verified` 是三态（不传 = 还没查），"
        "不是 true 时必须给 `quote_reason`；是 true 时用 `quote_mode` 说清**怎么**通过的"
        "（逐字命中 / 语义相同 —— 后者是 H 判的，B 唤起 H）"
        # F 的稿自己维护一套号源，不依赖命题号和计划号；B 收录是唯一建 statements 行的
        # 时刻：命题号现取、稿名一个字不动、认签按正文 sha。
        "。**收 F 的成果时 `proof_manuscript` 给 F 的那份稿**（`manuscripts/F/f-proof-<稿号>.md`，"
        "**稿号是 F 自己的**：既不是命题号也不是计划号）：建行时**现取命题号**，行上记 "
        "`manuscript_id`（F 的稿号）+ `proof_no`，**不改稿名**（收录前后是同一份稿）；"
        "认签按**正文 sha**（稿上那一签 / pending 台账那一行，都是同一把 sha 尺），"
        "**别拿稿名当命题号去寻址**"
        # 说明面必须自己回答"作者那一格谁写"：`proof_authors` 不在参数表里，
        # 派活文字教 B 传它 ⇒ `param_invalid`；交上去的证明会被 `proofauthors.py`
        # 按来源路径推断成错的作者。答案是"不接受手写"这件事只能由说明面说。
        # 实现落点只留在注释里（业主 2026-11-22 口径）：推断者 = `proofauthors.py`；
        # 参数门的拒绝文案 = `tools/base.py` 的 `validate_params`。
        "。`proof_authors` 不是本动作的参数：那一格由框架按来源路径推断"
        "（收稿方读手稿时按手稿作者落），不接受手写 —— 传了会被参数门按未声明键"
        "受控拒绝（派生列的去路见参数门给的提示）",
        _obj(
            {
                # 这一格不再是"必填非空"：只给 `proof_manuscript`（工作区相对路径）时，
                # 命题由 B 从手稿 `## 命题` 读（`_register_pointer_manuscript`），参数里
                # 编一段正文反而是转手；而"空正文不能登记"那条判据一个字没松 —— 它住在
                # 动作里（`empty_statement_text`，两者都不给时受控拒并零写入）。
                # 用 `minLength` 会把合法的指针形态挡在参数门。
                "statement_full": {**_S, "description":
                                   "含完整假设的命题正文。**只给 `proof_manuscript` 时"
                                   "这一格可以不传**（命题从手稿 `## 命题` 取）；"
                                   "正文与手稿都不给 ⇒ 动作层受控拒 `empty_statement_text`"
                                   "（空正文不能登记，这条没有放宽）。收录前秘书还要判"
                                   "「是不是在册的同一条概念」与「是不是同一种证法」：判不了 ⇒ "
                                   "受控拒 `concept_identity_unjudged` / `proof_kind_unjudged`，"
                                   "改法是把定义项 / 证明路线写清后重交，不是换名新注册"},
                # 这几格的条件性必需必须写进广告，而实现在写库前逐条硬校验 ——
                # 否则 `origin='own_result'` 会先撞 `doc_id`/`line_range`、改对之后再撞
                # `proof_text`，整趟召唤全废、`statements` 一行不落。
                # 与 certificate 那一格同一条纪律：要求必须写进模型看得见的形状。
                "source_lit_id": {**_S, "description":
                                  "origin='external_lit' 必需：论文那一行的 lit_id"
                                  "（必须是 literature 表里真实存在的行，写库前会核）"},
                "proof_text": {**_S, "description":
                               "文献侧（origin='external_lit'）的逐字证明摘录，`quote_verified` 的比对对象。"
                               "**自产命题（origin='own_result'）的正文不走这一格**：它由手稿 "
                               "`proof_manuscript` 带进来（在册也给稿），这一格只作核对。"
                               "**缺它不拒收**（P-06）：第 2 位空 ⇒ 现算等级降到「猜想」并进待办；"
                               "要补的时候交的是手稿（`proof_manuscript`），不是往这一格贴一段正文 —— "
                               "那条硬要求实测一条真猜想都没挡住，只挡住了如实登记"},
                "proofs": {"type": "array", "items": {"type": "object"}},
                # 这一格必须写出英文词表，也要说清它由证据派生：派活文字与 B 都会写中文
                # `引理` / `定理`，而词表是英文的 —— 中文 kind 既进不了命题性词表、
                # 也不在猜想白名单，拒因却只说"去要 V 签"（答非所问）。
                "kind": {**_S, "description":
                         "英文词表：theorem / lemma / proposition / corollary / conjecture / "
                         "concept / definition（中文 kind 如「定理」「引理」不是取值）。"
                         "它由证据派生、不许手改：首登只能是 conjecture 或 concept；"
                         "抬档由秘书按证据现算（`evidencebits.kind_following_grade`："
                         "V 的签盖住现行正文才把 conjecture 抬成 theorem / lemma），"
                         "返回值里 `kind_upgrade` 给「依据是什么」"},
                # label 只写定理名 —— 路线、证法、草稿状态都不进它。
                "label": {**_S, "description":
                          "这条命题的定理名（例如「第一同构定理」）。只写名字：证明走哪条"
                          "路线（路线一/二/三、McKay、Wielandt）、是不是自证草稿、要不要 V "
                          "审签，都不是定理名的一部分 —— 路线写进证明那一层（那条证明自己"
                          "的正文说明与 path_group）。带了也会被秘书洗掉并留痕：返回值里"
                          "label_washed 给「原标签 → 洗过的名字」，那段路线落到第 N 份证明上。"
                          "干净的标签还能让同一条定理的几种证法落成一条命题 + 第 1..N 份证明"
                          "（反面教材是一次真机读数：三条命题各带「（路线一/二/三：…）」，同一条定理被拆成三条）"},
                "statement_text": _S,
                "origin": {"type": "string", "enum": list(S.STATEMENT_ORIGINS),
                           "description":
                           "来源。**它决定还要给哪些字段**（写库前逐条硬校验）："
                           "external_lit（论文里的）⇒ 必须给 source_lit_id + page_range；"
                           "own_result（我们自己的）⇒ 必须给 doc_id 或 line_range 之一，"
                           "**并且**交一份证明手稿（`proof_manuscript`；在册命题也给稿）；"
                           "交的是 E 的普通数值手稿（`manuscripts/E/e-num-<E稿号>.md`）时例外："
                           "出处就是那条实验行，不用 doc_id / line_range，把那份稿交给 `proof_manuscript` 即可"},
                # 自产概念在动作面本来没有入口：`kind="concept"` + `origin="own_result"`
                # 会被硬拒，而参数面没有 `self_authored` 可传 ⇒ 「从零起的工作区自己定义
                # 的新概念」登记不了。底层能力一直在（`Secretary.write_concept_row` /
                # `conceptrows`），这里只是把那一格接到动作参数上：默认 False = 不声明
                # （照旧拒）。
                "self_authored": {**_B, "description":
                                  "只在 `kind=\"concept\"` + `origin=\"own_result\"` 时有意义："
                                  "声明这是我们自己定义的新概念（不是从文献里摘的术语）。"
                                  "默认不传 = 不声明 ⇒ 整笔受控拒 `concept_origin_refused`"
                                  "（零新行）；显式 true 才放行。**与 source_lit_id 同时给是"
                                  "自相矛盾**（定义来自文献就不是我们造的）⇒ 同样受控拒"},
                "page_range": {**_OBJ, "description":
                               "origin='external_lit' 必需：出处页码（start，或 label —— "
                               "如「全文未分页」；只给空的 start/end 等于没给）"},
                "evidence_kind": {"type": "string", "enum": list(S.EVIDENCE_KINDS),
                                  "description":
                                  "历史列（写盘时由等级反算，判定面不读它）。等级是唯一的轴："
                                  "`conjecture` < `strong_conjecture` < `pre_theorem` < `theorem`；"
                                  "判定只看**可观察状态**：**V 签到位**（`bits.reviewed` "
                                  "为真，或签块 / 台账那一行）⇒ 等级到 `pre_theorem`；"
                                  "穷举证书或 Lean 核查也到位（同级）⇒ `theorem`；"
                                  "只有普通数值实验支撑 ⇒ `strong_conjecture`；什么凭据都没有 ⇒ `conjecture`。"
                                  "具体怎么算由框架现算，你不必也不该推断内部过程。"
                                  "只有**真没有那一签**时才停在 `conjecture` / `strong_conjecture`，"
                                  "并在 `quote_reason` 里写清「还没有 V 的签名」"},
                # 三态那一栏：`true`/`false` 直接给；"还没查"（None）靠不传这个参数表达
                # —— 工具层的极简 schema 子集不支持联合类型（`["boolean","null"]`
                # 会在校验期抛 `unhashable type: 'list'`）。不传 = None = 还没查，
                # 而那时 `quote_reason` 必填（动作里预检）。
                "quote_verified": {**_B, "description":
                                   "引文回验是否通过；不传 = 还没查（None）。2026-10-14 起"
                                   "“通过”分两档，方式写进 quote_mode：逐字命中 / 语义相同"},
                "quote_mode": {"type": "string", "enum": list(S.QUOTE_MODES),
                               "description":
                               "这条引文是**怎么**通过的（业主 2026-10-14：「回验不应该"
                               "是十分呆板的逐字验证，而是保持语义相同即可」）："
                               "verbatim＝逐字命中（`quoteverify.check_quote` 那一档，"
                               "不花模型钱，先走它）；semantic＝语义相同（交 H 判："
                               "引文与来源说同一件事即通过，允许改写/换记号/跨语言；"
                               "「结论强于引文」仍判不通过）。quote_verified=true 时应当给"},
                "quote_reason": {**_S, "description":
                                 "quote_verified 不是 true 时必需：写清哪里不一致、或者为什么还没查"},
                # 这两格是"证据"的入口：少了它们，`additionalProperties=false` ⇒ H 判出来
                # 的 span 与调用指纹连传都传不进来（模型猜参数名会被判 invalid_params），
                # 语义档因此结构性不可达；逐字档则只能自报"通过"而说不出核的是哪一段。
                "quote_span": {**_S, "description":
                               "引文在来源里命中哪一段。逐字档的口径是 `p{页}:norm[起:止]`："
                               "页号从 1 起，起止是该页经 `textutil.normalize_for_quote` "
                               "归一化之后的字符偏移（含头不含尾）；语义档这一栏是 H 判时"
                               "对着的那一段来源原文。给了 `source_lit_id` 且那一篇的全文在库时，"
                               "B 会拿它去真比对并把算出来的区间写实（交接来的区间只是线索，"
                               "落盘的是重算出来的那个）；**说 `quote_verified=true` 而这一次"
                               "核不出区间 ⇒ 这一笔降成 unknown**（说不出核了哪一段就不算通过）"},
                "quote_call_sha256": {**_S, "description":
                                      "**只有 `quote_mode=semantic` 这一档填**：H 的 "
                                      "`judge_quote_semantics` 回执里 `call.prompt_sha256`"
                                      "（那次语义判定的调用指纹）。逐字档不填 —— 它是纯文本"
                                      "比对，没有模型调用（不是忘了记）；语义档缺它 ⇒ 写库前"
                                      "当场拒（说不出是哪一次判的，就不算语义通过）"},
                "derived_from": _ARR_S,
                # 作者只写内容，登记由收方读稿产生 —— B 读 F 手稿里那一节
                # `## 依赖`（三列必填；路径号不进稿），把每一行落成一条 `dependencies`（`used_by="stmt:<号>#pN"`
                # ＋ `path_group` ＋ `source_stmt_id`）。F 自己不写依赖台账。
                "proof_manuscript": {**_S, "description":
                                     "`proof_manuscript` 是**证明正文的载体**"
                                     "（自产命题在册与否都交它）：F/E 的稿，"
                                     "或 B 自己改写后的 `manuscripts/B/b-proof-<命题号>.md`；"
                                     "只给 `proof_text` / 内联 `proofs` 不算交了稿。"
                                     # 只递指针那一支：D 只给手稿路径。
                                     "给的是**工作区相对路径**而 `statement_full` 留空时，这一笔按"
                                     "「手稿路径收录」—— **这条指针支只收 `manuscripts/<角色>/` 下的规范名**："
                                     "`manuscripts/F/f-proof-…` / `manuscripts/B/b-proof-…` / `manuscripts/E/e-proof-…` / "
                                     "`manuscripts/E/e-num-…`；`notes/…` 是 `legacy` 档（目录不是 `manuscripts/`）⇒ "
                                     "受控拒 `manuscript_legacy_name`，要让 B 收它得走 B 自己带 "
                                     "`statement_full` 的自登记支、并由它改写成 `manuscripts/B/b-proof-…`。"
                                     "命题取 `## 命题`、证明取 `## 证明`、`kind` 取稿头"
                                     "`- 证据种类：`、`evidence_kind` 按族定（e-proof ⇒ proof、"
                                     "e-num ⇒ cross_check、F ⇒ heuristic）—— 调用方不许另传"
                                     "正文（D 传正文会被受控拒 `d_gives_manuscript_pointers_only`）。"
                                     "F 的证明手稿正文：里面那一节 `## 依赖` 由 B 读出来落依赖边。"
                                     "三列必填："
                                     "`| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |`"
                                     "（路径号是第四列，由 B 收录时分配、不进稿）。"
                                     "被引命题必须在册、且等级站到 `pre_theorem` 及以上（不够 ⇒ 整笔受控拒绝 `citation_below_proof_review` 并点名；等级算不出来 ⇒ 也不放行）。**概念 / 定义是合法依赖**（业主 2026-12-01：「明确：概念是合法依赖」）：没有等级轴，只核在册 ∧ active，落表的 `kind` 记 `definition` —— 不是「把概念当定理引」（后者仍按命题那一档判）。"
                                     "缺列 / 列数不对 / 命题号或路径号形状不对 ⇒ 整笔受控拒绝 `dependency_section_unreadable` 并点明第几行。"
                                     "**手稿里没有这一节而证明正文引用了在册命题 / 概念 / 定义 ⇒ 整笔受控拒绝 `dependency_section_missing`**（补上那一节再交）；空表只在正文确实一次在册引用都没有时才是合法声明（不拿「没查」顶「没有引用」）"},
                "doc_id": {**_S, "description":
                           "origin='own_result' 时与 line_range **二者必居其一**：我方稿件那一行的 id。"
                           f"**格式：{S.ID_DIGITS} 位十进制字符串（如 \"{S.format_id(0)}\"；旧数据里的 4 位号仍可读）** —— 写成 \"doc:0000\" 会被拒"},
                "line_range": {**_OBJ, "description":
                               "origin='own_result' 时与 doc_id **二者必居其一**："
                               "start 或 label 至少一个"},
            },
            required=(),
        ),
        "dict（stmt_id / source_lit_id / quote_verified / origin / evidence_kind / row）",
        side_effect="write_local", handler_name="register_statement",
        external="none",
    ),

    # B 的「稿 → 签 → 录入」是两个**显式**动作。写文件与写台账是两件事（一个名字两件事
    # 在本仓反复踩过）；而"位置 + 格"是调用方（B）指定的坐标，不是工具替它挑的。
    # 两件效果轴都是 `write_local`（land 只写盘上那份稿；ingest 只写既有三个写口），外部轴 none。
    ActionSpec(
        "B", "land_manuscript",
        "把一条**已登记**命题的某一版证明落成 `manuscripts/B/b-proof-<B稿号>.md`（写这份稿，"
        "以及它 `## 依赖` 段对应的台账 `dependencies` 边；**命题行不动**；"
        "同一份正文重放 ⇒ `preserved=true`、一个字节不动）。**稿号是 B 自己的号段**（六位号，"
        "与命题号 / 计划号都无关）：新写路径**不产生 `-p<N>`** —— 同一命题的第二份证明是"
        "**另一份稿**（另一个 B 稿号），不是同一份稿的第 N 个版本。这是「先拿签」"
        "那条正路的第一步：落稿 → 派 V 审这一份稿（`V.verify_proof` 带 `proof_manuscript`）→ 再用 "
        "`own.ingest_manuscript` 按位置收录。**命题拿已经登记的**（`statement_full` 可以不给，"
        "框架从台账那一行取）；稿名由号拼出，不接受调用方给路径。"
        "**改写不是把依赖面抹掉**：来源稿（`source_manuscript`）的 `## 依赖` 段会被原样带进 "
        "B 稿；要补/换依赖面就显式给 `dependencies`。",
        _obj({
            "statement_id": {**_S, "description": "这条命题的号（必须已经在册；没有号 ⇒ 先登记）"},
            "proof_text": {**_S, "description": "这一版证明正文（逐字）。作者交内容、框架渲染落稿；与在册那一版不同时旧正文进 `proof_history`、旧签按 sha 现算成 stale"},
            "statement_full": {**_S, "description": "可以不传：不传就取在册那一行的命题正文（业主 2026-11-07：「命题拿已经登记的待优化的」）"},
            "label": {**_S, "description": "可选：只在台账那一行没有 label 时用；传了也不洗名（洗名仍归登记那一笔）"},
            "source_manuscript": {**_S, "description": "可选：**来源稿路径**（工作区相对；页头元信息与 `## 依赖` 段都从那份稿的正文读，原样带进 B 稿；读不到 ⇒ 受控拒 `source_manuscript_unreadable`，不会静默落成空表）"},
            "dependencies": {**_ARR_OBJ,
                             "description": "可选：**把依赖面带过去**（B 的补依赖面动作）。一行一条 `{stmt_id, quote, step}`（`stmt` 也认）；给了它优先于来源稿那一节。行进 B 稿的 `## 依赖` 段，同时由秘书落成台账 `dependencies` 边（回执 `dependencies.rows` / `.written` / `.duplicates`）。不要求非空：空表是合法声明 —— 但正文引了在册命题时不许留空表（收工门按 `dependency_face` 拦）。"},
            "if_match_sha256": {**_S, "description": "可选（并发纪律）：我以为目标稿现在的正文 sha 是它；不符 ⇒ 受控拒 `stale_target`、一个字节都不写"},
        }, ("statement_id", "proof_text")),
        "dict（ok / path / written / preserved / signed / sha256 / sha / why / dependencies（rows / written / duplicates / source）/ source_manuscript_reading（kind：path / body / absent / unreadable））",
        side_effect="write_local", handler_name="land_manuscript", external="none",
    ),

    # 「自动录入」的坐标：位置 = target_stmt_id（+ proof_no），格 = cells（闭集），
    # 提取归秘书（`Secretary.extract_manuscript`，B 本体不读稿）；I1/I2 在返回里机器可核。
    ActionSpec(
        "B", "ingest_manuscript",
        "**位置与格由你指定，工具按块回填**：给 `manuscript`（稿）、`target_stmt_id`（录到哪一条命题）"
        "与 `cells`（要填哪几格：statement_full / proof_text / dependencies / kind / numeric_evidence），"
        "框架从稿里按块提取、只回填你点名的格。`target_stmt_id` 是权威：**稿里没有命题号**"
        "（2026-11-13 裁定，任何稿都没有那一行）—— 别从稿头找号；工具也**不重定向**："
        "录到哪一条只由你给的 `target_stmt_id` 决定。要先用 `mode=preview` 看「会写哪几格 / 有没有冲突」，再 `mode=apply` 真正"
        "回填；`mode=register` 登记新命题（继承「按手稿路径收录」那条路，`target_stmt_id` 必须空）。"
        "**派生列永远不许指定**（label / evidence_kind / origin / line_range / bits / proof_no / "
        "proof_sha256 / proof_authors / stmt_id）：它们由框架洗、由签现算、或是写口回执。`mode=apply` "
        "刻意不跑同一性判定 —— 录到哪一条由你点名的 `target_stmt_id` 决定，工具不会把这一笔并到别的行。",
        _obj({
            "manuscript": {**_S, "description": "工作区相对路径；只收 `manuscripts/<角色>/` 下过族表的规范名（`f-proof-*` / `b-proof-*` / `e-proof-*` / `e-num-*`；后两族同住 `manuscripts/E/`）；`notes/` 与 `-v2` 是 legacy（可 preview、不可收录）"},
            "target_stmt_id": {**_S, "description": "录入位置：录到**哪一条**命题（`statements.stmt_id`）。`mode=apply` / `preview` 必填；`mode=register` 必须空"},
            "cells": {"type": "array", "minItems": 1, "items": {"type": "string", "enum": list(_MI.INGEST_CELLS)},
                      "description": "录入格（闭集）。`mode=register` 缺省按族给全（f/e-proof: statement_full+proof_text+dependencies；e-num: statement_full+numeric_evidence）；每族只收它允许的格（e-num 不收 proof_text）"},
            "conflict": {"type": "string", "enum": list(_MI.CONFLICTS),
                         "description": "目标格已有不同值时怎么办：`refuse`（默认，fail-closed）/ `overwrite`（只对 proof_text 有意义，且**仍要过签闸**）/ `append`（追加到证明清单）/ `keep`（跳过这一格，其余照做）"},
            "mode": {"type": "string", "enum": list(_MI.INGEST_MODES),
                     "description": "`preview`=只提取+预检、零写入；`apply`=按格回填在册行；`register`=登记新命题（继承按手稿路径收录那条路）"},
            "if_match_proof_sha256": {**_S, "description": "可选（并发纪律）：我以为这一行现在的正文 sha；不符 ⇒ 受控拒 `stale_target`"},
            # 2026-11-20（提示词对齐）：改前这句写「只进读数与台账 note」，而实现
            # 一次都没读过这个形参（传了等于没传）。现在它真的落进返回值的
            # `caller_reason`（`ingest_manuscript.py` 的入口第一笔），措辞跟着改成实现
            # 做得到的那一件；台账 note 那半句删掉 —— 台账那一笔的 note 是框架拼的，
            # 不读调用方这一格。
            "reason": {**_S, "description": "可选：一句话说明这一笔为什么录（落进返回值的 `caller_reason`，不参与判据）"},
            # 2026-11-21（PA2 规矩 2）：`path_group` 是实现的真形参（`agent_b/ingest_manuscript.py`
            # 的入口参数校验为它写了两个受控码），也是提示词在教的优化线坐标
            # （`b_ingest_policy.STAGE_TWO_DUTY` 与 `closing._optimization_next_step` 都点名它），
            # 但声明面此前漏了它 ⇒ 经参数门（`conductor._check_params` → `validate_params`，
            # `additionalProperties: False`）照提示词写会被判未声明键。补声明，不改实现。
            "path_group": {**_I, "minimum": 0,
                           "description": "优化线显式点名的已存在路径号（≥1，只在 `mode=apply` 收）："
                                          "换第 N 份正文走这条线；普通登记不传（0）。秘书在事务里核"
                                          "「第 n 条路径在册、且这一份稿对得上它」，核不过 ⇒ 受控拒 "
                                          "`path_not_found` / `path_mismatch`"},
        }, ("manuscript",)),
        "dict（ok / mode / manuscript / target / requested_cells / cells / diff / derived_write / write / refused / reason / caller_reason）—— `diff` 逐格拉平「请求格 vs 实填格」；`mode=register` 另带 `register` 与 `pointer` 读数",
        side_effect="write_local", handler_name="ingest_manuscript", external="none",
    ),

    # ---- 已拿签的稿只读，优化必须先开副本 ------------------------------------------
    # 没有这个动作时 `find_action("B","open_polish_copy")` 返回 None、`conductor` 对
    # 未声明动作直接 `NotWiredError`，而冻结拒信 / `manuscript_frozen` 的 next_step
    # 都指着它 ⇒ 补救路径不可达。
    ActionSpec(
        "B", "open_polish_copy",
        "把这一条命题**已拿签的那份稿**复制成一份 B 号优化副本：源稿只读、一个字节不动，"
        "副本按 B 自己的稿号落 `manuscripts/B/b-proof-<B稿号>.md` 并清掉副本里的 `- V 签：` 行。"
        "**已拿签的稿不许就地改** —— 改正文之前先拿这份副本，改完再重新派 V 签。",
        _obj({
            "statement_id": {**_S, "description": "待优化的那条命题号（必填：找「哪一份稿」的唯一入口）"},
            "source_manuscript": {**_S, "description": "可选：点名那份已签的源稿；不给 ⇒ 从 V 的颁发表里找"},
        }, ("statement_id",)),
        "dict（ok / checked / refused / why / source_path / path / manuscript_id / cleared / "
        "signed_before / signed_after / matched_by …）",
        side_effect="write_local", handler_name="open_polish_copy", external="none",
    ),

    # ---- `refute_by_sign`：证伪通道的模型面入口（2026-11-29 对齐既有设计）---------
    # 库层通道 2026-11-13 就落成了（`refutation.refute_by_sign` 九步），那份 commit 把
    # 声明面逐字留给下一笔：「`specs/b.py` 新动作（FC-27，p282）+ `AgentB` 上的转调方法
    # + 两份 golden 快照重冻 + B 的 policy 文案」。本次只补"声明面 + 转调方法 + 文案"
    # （goldens 与版本按业主口径「全修完一起抬」）；名字逐字取库层唯一入口的名字，判据一条不复刻（见 `agent_b/refute_by_sign.py`）。
    ActionSpec(
        "B", "refute_by_sign",
        "判一条命题为错误（refuted）的**唯一正路**：锁「被证伪的命题号」+「证伪论证稿」"
        "（`manuscripts/B/b-proof-<B稿号>.md`，V 已对**那份正文**签过）⇒ 走证伪通道。"
        "通道把 V 的签翻译成证伪签，把 `proof` 栏替换成证伪论证（旧正文按号进 `proof_history`）、"
        "`status` 落 `refuted`、等级打「错误」（证伪签在则否决其它等级）。"
        "**先有证伪稿、再拿证伪形态 V 签，最后才走这一格**；不许用 "
        "`table.update(patch={\"status\":\"refuted\"})` 跳过稿与签（那样没有证伪签）。",
        _obj({
            "statement_id": {**_S, "description":
                             "被证伪的那条命题号（`statements.stmt_id`），必须已经在册；"
                             "全程锁它 —— 不重定向、不按正文猜"},
            "manuscript": {**_S, "description":
                           "证伪论证稿路径，只收 `manuscripts/B/b-proof-<B稿号>.md`"
                           "（`b-proof` 族）；**必须正是 V 签盖住的那一份正文**"},
            "proof_no": {**_I, "minimum": 1, "description":
                         "替换第几份正文：缺省 1（canonical 的 `proof_text`）；"
                         ">1 换 `proofs[]` 里对应那条（找不到 ⇒ 受控拒）"},
            "reason": {**_S, "description":
                       "可选：一句话说明为什么判错（只进返回的 `reason`，不参与判据）"},
        }, ("statement_id", "manuscript")),
        "dict（checked / wrote / already / refused / why / statement_id / manuscript / "
        "proof_no / sha / ledger / at / sign / grade / old_sha / changes / deps / reason）"
        "；写成后 `status=refuted`、proof 栏换成证伪论证、等级「错误」"
        "；受控拒码与证伪通道的码表逐键同名："
        "`refutation_missing_id` / `no_store` / `refutation_missing_manuscript` / "
        "`refutation_bad_manuscript` / `refutation_unknown_statement` / "
        "`refutation_on_retired` / `refutation_state_unreadable` / "
        "`refutation_not_a_proposition` / `refutation_draft_unreadable` / "
        "`refutation_proof_absent` / `refutation_dependency_section_missing` / "
        "`refutation_dependency_section_unreadable` / `refutation_sign_unreadable` / "
        "`refutation_not_signed` / `refutation_sign_missing` / "
        "`refutation_unknown_proof_path`",
        side_effect="write_local", handler_name="refute_by_sign", external="none",
    ),
)


def _build(d: BuilderDeps) -> Any:
    """构造 B（B 的签名里没有 `llm`、没有 `actor`）。

    extract_text 是模块级函数（抽取的唯一实现），直接传下去，不经接线层。
    """
    from ..agent_b import AgentB
    from ..extract import extract_text

    return AgentB(d.store, extractor=d.extractor, extract_text=extract_text,
                  config=dict(d.config))


#: 形式化那条通道的完整口径（六步，正向写成一条有入口的流程）。
#:
#: 为什么单独拎成常量：关掉 Lean 时要用同一份字符串做改写表的左边（见本文件末尾的
#: `NO_LEAN_REPLACEMENTS`）。手抄两份必然漂移，而漂移的表现是"关档那一档还点着一个
#: 不存在的角色"——那正是 `tests/test_l_is_isolated_when_lean_is_off.py` 会红的那一格。
#:
#: 六步与各自的落点（是否形式化由用户指定、需有许可再做）：
#: ① 许可 = 用户指定某一条需要形式化验证；② M 把这件要求交给 B；③ B 逐条派 L
#: （`B → L` 是唯一入边，一条才做一条），给命题 + 证明链 + 库里已被核过的条目；
#: ④ 要回检查器原话 + 真实退出码 + 三态；⑤ `unknown` 是没查成 ⇒ 补齐材料再派一次；
#: ⑥ 困难回到 B ⇒ B 改证明 ⇒ 重新拿 V 签；缺陷严重 ⇒ B 通知 D 开展研究。
PROOF_CHANNEL = (
    "**形式化那条通道的六步，每一步的落点都在你手上**："
    "① 许可只有一个来源 —— 用户指定「这一条需要形式化验证」；没人指定就不做这件事"
    "（在台账上照样写「未核到」，不排进流水线）。"
    "② 许可之后 M 会把这件要求交给你。"
    "③ 你的动作是逐条派 L（`B → L` 是唯一的入边，一条才做一条），派它时给三样："
    "命题目录里那一行（`stmt_id`，它自带 `statement_full` 与 `proof_text`）、要验的证明链"
    "（`proof_text` 逐字；同一条有好几份证明时点名那一份稿的路径）、以及库里那条已被核过的依赖"
    "（`statements` 里同一声明名的那几行）。"
    "④ 要回三样：检查器原话（`verifier_output`）、真实退出码（`exit_code`）、三态结论"
    "（`verified` / `failed` / `unknown`）—— 只写「通过」而没这三样的不算数。"
    "⑤ 三态是 `unknown` 时那是**没查成**（缺材料 / 超时 / 自检不过）：补齐它点名缺的那一段"
    "（一条假设、那一步的依据、那一行 import）再派一次，同一份材料不要连撞两次。"
    "⑥ L 把「失败或对不上」报回来时按三步处置：先改证明（同一份内容再交一次 "
    "`own.register_statement`，覆盖 canonical、旧正文进 `proof_history`）⇒ 再请 V 重签"
    "（`V.verify_proof`，签的是新正文）⇒ 若判断缺陷在证明路线本身（不是补一块就够），"
    "用 `summon` 形状直接派 D（`role=\"D\"`；`B → D` 是直接边）开展研究；"
    "普通缺陷不进 D 的收件箱。汇报里点名命题号、失败类型（漏一步 / 缺假设 / 只能 sorry / "
    "与台账对不上）、第几步、建议补什么 —— 这三步与这一格靠的就是它。"
)

#: 关掉 Lean 时，上面那一段换成这一份（这一档做不出形式化）。
#:
#: 左边与右边都是常量：左边逐字出现在开档的渲染里（`tests/test_lean_switch.py` 的反真空
#: 守着这一点），右边一个字都不许提 Lean（同一条判据的第二半）。
PROOF_CHANNEL_NO_LEAN = (
    "**形式化那一档本会话产不出来（系统做不了）**：证明的判读走逐行审阅 —— 证明过程逐字进 "
    "`statements` 的 `proof_text`（含假设、每一步的依据、你接不上的那一步），再请 V 用 "
    "`V.verify_proof` 逐行走查，结论落 `verifications/<命题号>.jsonl`（文件账本，不是表）"
    "（签发看的是这一签的秘书轴：`secretary_judge.axis=clean` 且 `checked=true`；V 写「成立」只是陈述）。"
    "用户指定「这一条需要形式化验证」时，如实回「本会话形式化已关闭」这一读数，"
    "并把这条要求连同缺的那几样记进交付。"
)


#: 本角色的声明。
SPEC = AgentSpec(
    role='B',
    brief=    AgentBrief(
        # 二阶段的职责档搬在 `specs/b_ingest_policy.py`（`STAGE_TWO_DUTY`）—— 只为把
        # 本文件留在 800 行线内。2026-11-28（DEDUP4）：边界里那两条（洗的是证明正文 /
        # 已拿签只读）与自驱那一条并成 policy 的 `STAGE_TWO_AUTHORITY`，这里只留指针。
        duty=STAGE_TWO_DUTY,
        boundary=(
            "没有逐字引文支撑的关系不许产出。",
            "缺模型、缺正文、抽取失败都不许假装整理过。",
            "同一篇文献不要重复抽取；已有关系的重复判定交给判重口径，不要自己另立标准。",
            "命题台账（statements）的**完整形态**是三项：含完整假设的命题正文（statement_full）、"
            "证明正文（**自产命题由手稿 `proof_manuscript` 带进来** —— 在册也给稿；文献侧是逐字 `proof_text`）、"
            "出处（source_lit_id + page_range）。省掉假设的命题会被下游当成无条件成立 —— 那是 FC-23 在命题级的同一种病。"
            # 2026-11-20（P-06 的对齐）：改前这一句是「三件套缺一不可」，而实现早就不这样
            # 判了 —— 缺证明的那一笔照常登记（落最低等级「猜想」并进待办，见本文件
            # `register_statement` 的动作摘要「没有稿不拒收」与 `register_statement.py`
            # 里「现在不拦：落库 + 按既有字段如实标记」那一支）。文案说「缺一不可」会让
            # B 在只有命题正文与出处时拒收自己的活，而闸根本不拦 —— 口径与实现必须是同一句。
            "缺的是**命题正文或出处**才拒收；**缺证明不拒收**（P-06：落最低等级「猜想」并进待办，"
            "补的是稿，不是往参数里贴一段正文）。",
            "quote_verified 是三态：true 逐字通过 / false 比对不一致 / null 还没查。不是 true 就必须写 quote_reason（哪里不一致、或者为什么还没查）。",
            # 2026-11-28（DEDUP4）：二阶段 / 签—收录这两条义务的正文已并成 policy 的
            # `STAGE_TWO_AUTHORITY` / `SIGN_INGEST_AUTHORITY`；边界只留指针（不重抄）。
            # 「二阶段（逐个优化）」这六个字留在这里是有意的：判据
            # `test_b_stage_two_self_drives.py::test_d2_a_description_without_the_action_is_not_enough` 要求在抠掉自驱那一句之后，
            # 「描述」仍在（否则它量的不是"描述顶不上动作"）。
            "**二阶段（逐个优化）：义务、自驱入口与三步见 policy 的「二阶段（逐个优化）」"
            "那一条** —— 这一节只是指针，不重抄（快录交回那一刻它就是你的活）。",
            "**签—收录：先拿签再入库、已签的稿不许就地改、要洗先开副本 —— 见 policy 的"
            "「签—收录」那一条**；这一节只是指针，不重抄。",
        ),
        policy=(
            # 方法学那一条住 `specs/b_ingest_policy.py`（`B_METHOD_POLICY`，逐字不动）；
            # 搬出理由与 `INGEST_POLICY` 相同 —— 只为把本文件留在 800 行线内。
            *B_METHOD_POLICY,
            # 非 M 的父也拿得到这件工具，而 `conductor.board` 只给 M（他们看不到 `revocable` 格）
            # ⇒ 这一句是他们唯一的说明书。
            "**你能撤子代理的板项**：孩子名下不再需要做的项，用 "
            "`conductor.void_items(item_ids=[…], why=…)` 撤销 —— 你是它的直接父就够，"
            "不必证明叫不醒（`why` 必填、逐字进留痕）。",
            "一次抽取的产出有上限（配额由框架现算：回执 `concept_quota` 给 `limit` / `written`，配额用完的新概念进 `concepts_refused` 的条数）：超过上限时优先保留证据更硬的那几条，并在结论里说明被截掉了"
            "什么。**只为「将被用到」的概念落行**：登记一条 `external_lit` 概念之前，先说得清它用在哪一篇稿的 `## 依赖` 段、或哪一条 `dependencies` 边上；说不出的**别为它落行** —— 抽了却没有任何依赖面引用的概念，既不是结论也不是证据，只把台账撑长、把后面的收录与审读拖慢。关系的价值在信息量：每条要能回答「这两个概念是什么关系、凭哪一句原文（`quote`）」，`kind` 要是说得出的关系名；"
            "「相关」这类空边不许产出；归并同义说法要说清凭什么判它们同义。",
            # 这条落在 B 的 policy 里 —— "入库前逐条判"是 B 的活（入的是 B 的台账），
            # 收与不收的理由必须逐条写出来，不能只写"这一批看过了"。这一条在提示词里
            # 必须逐字，不要改写。
            "入库前先逐条判：每条写一句 `relevance`（为什么与本次检索相关），判收的带受控 "
            "`reason_code`；还有待裁的条目时整批提交会被拒。",
            # 这条回路的收口 —— **不加边**：
            # B 没有到 F 的边，回执就走「派它入库的那一方」（summon 的返回值），不让 B 去猜该通知谁。
            "**入库完成后，向派你入库的那一方汇报**（回执点名你新登记的号、落了哪几行、哪几行没成）—— "
            "派你入库的人知道这件事是为了什么，不需要你去猜该通知谁；**也不要等别人来问**。"
            "**若你在入库时发现材料不够**（比如候选命题的等级够不上 `pre_theorem`、或缺正文），"
            "**同样回给派你的那一方**，写明缺哪一格。",
            # `b-register@` 义务只在 B 的可见面上出现这一处 —— 别让它一直开着。
            "**V 签过一份稿之后，板上会多一条 `b-register@<命题号>@<被签正文的 sha>` 的「必须收录」义务项**"
            "（`expects=work`，不是回执）：收口只有一条 —— 那个号在 `statements` 里出现正文且 `reviewed=true`"
            "（逐份口径，`#p2` 不借 `#p1` 的光）；`ack` 不会让它消失。明确不收录就按放弃那条办"
            "（`table.update` 的 `patch` 里给 `status=abandoned` 与可解析的 `quote_reason`；这两格是 `patch` 里的列，不是调用参数），它会作废。这条项挂在 B 名下、会挡销号与收工；"
            "**但被派你的那一方撤销之后就不再挡**（`item_close=expired`、`expects` 已清空），别让它一直开着。",
            "把命题交给 D 之前先自己定位页与逐字摘录：你摘的那一段就是「原文长什么样」的唯一可比对文本 —— D 的初步审阅与 H 的采信"
            "都靠它。",
            "**你是审校这条链的第一环**：你写下的逐字 `quote` / `quote_verified` / `proof_text` 是下游唯一能「拿原文比一比」的东西 "
            "—— H 的采信、V 的逐行走查、以及收工门那几档（`quote_verified_rows` / `reviewed_proof_rows`）都读它；所以出处指错、"
            "`quote_verified` 把「还没查」写成 false，坏的都不是这一行，而是整条链。",
            "**等级按「有什么凭据」定，不按「怕不怕」定**（2026-10-19 晚；2026-11-01 收口）：`pre_theorem` 的凭据只认 "
            "`verifications/<命题号>.jsonl` 里那一签**是 `signed`**，而 `signed` 要三条同时成立 ——"
            "① 这条命题的 `proof_text` 非空（没有被审的那份证明，「审过」无从谈起）；"
            "② 那一签盖的是**现行这一份正文**（`proof_sha256` 与现在这一版的 sha256 相符）；"
            "③ 同一份正文上**框架判满它的门槛**（门槛的计数由框架按这一趟现数，你只读结果）干净「成立」：引用核实全是 `consistent` / `weaker`，"
            "且 findings 里没有未解决的 error。"
            "**只有 `signed` 才够 `pre_theorem`**：`holding`（轴是 clean、盖的也是现行这一版，但门槛还没到）"
            "与**单次「成立」**都不够，照它报会被写入期闸按 `proof_review_without_evidence` 整笔拒收"
            "（拒收码是历史名：闸读的是**凭据**，不是那一格历史值）。"
            "**只有真没有那一签时**才退到 `conjecture` / `strong_conjecture` —— 退档不是错，但它是安全方向的偷懒：一条够格的强结果"
            "写成弱等级，论文的强度声明会长期虚低，而 `verify` 会报 `weaker_than_evidence`（warning）把它点出来。两条出口写清："
            "① 请 V 走查（`V.verify_proof`，产物就是 `verifications/<命题号>.jsonl` 那一行）签完再报 `pre_theorem`"
            "（签还没到位就再看 `review_standing`：`holding` 可以再走查；`rejected` 要**先改稿**、"
            "正文 sha 变了再送 —— 同一份正文重送会原样返回「打回站住」）；"
            "② 如实降到弱等级，并在 `quote_reason` 里写「还没有 V 的签名」—— 别把'拿不准'写成默认值。"
            "**`evidence_kind` 只是历史列**：它由等级反算落盘，判定面不读它；"
            "你要说的是**等级**，别去挑那个历史列的名字。"
            "改命题的正文：把同一份内容**再交一次** `own.register_statement`。"
            "通用写口可改 `statements` 的**非正文三格**（含 `status` / `kind` / `quote_reason`），"
            "且改 `status=abandoned` 时**会触发作废**（`v-resubmit` 项随之 `done` + `expired`）；"
            "正文仍需走证明入口。"
            "这三格是 `table.update` 的 `patch` 里的列，不是调用参数 —— 顶层必填是 `table` / `id` / `patch`。",
            # 2026-11-29 对齐（业主 2026-11-13 既有设计 + 本次裁定逐字「refuted 类需要有
            # 证伪的证据，所以仍然需要证伪稿和证伪形态 V 签，不准封」）：判错只走证伪通道
            # `refutation.refute_by_sign` 的模型面入口 `own.refute_by_sign`；状态词仍是
            # `errorstate.ERROR_WORD`（今天 refuted），等级由证伪签现算「错误」。
            # 判据：`tests/test_refute_by_sign_alignment.py` 的 e。
            "**命题本身被判错（V 的判词指到命题：假设缺失 / 表述为假 / 反例打掉命题）时，只有一条正路 —— 走证伪通道**："
            "① **写证伪论证稿（b-proof）**：由你发起，落 `manuscripts/B/b-proof-<B稿号>.md`"
            "（论证可派 D 再下派 F 起草；E 的反例也让 F 拿着它写理论论证），"
            "`## 依赖` 照常写（形式要有、可为空），稿里的依赖面写清它引了哪几条；"
            "② **送 V 拿证伪形态 V 签**：派 V `verify_proof`，`proof_manuscript` 点**那份证伪论证稿** —— "
            "签必须盖在那一份正文上（`signed` 是唯一凭据，盖在旧证明上不算）；"
            "③ **走证伪通道**：`own.refute_by_sign(statement_id=<被证伪的命题号>, manuscript=<那份 b-proof 稿>)`。"
            "通道把 V 的签翻译成证伪签，把 `proof` 栏替换成证伪论证（旧正文按号进 `proof_history`）、"
            "`status` 落 `refuted`、等级打「错误」（证伪签在则否决其它等级）。"
            "**不许用 `table.update(patch={\"status\":\"refuted\"})` 跳过证伪稿与签**：那样落下的「错误」没有"
            "`bits.evidence.refutation_sign`，读数分得出两种作废凭据。V 的判词行（`verifications/<号>.jsonl#v-…`）"
            "只回答「哪一轮判词触发了这件事」，它不是证伪证据本身。"
            "确实只能放下时才是另一条路：`patch={\"status\":\"abandoned\"}` + `abandon_kind=\"math_error\"` + "
            "`defect_ref` + `abandon_basis`（点名 `defect_step`）。**命题类（theorem/lemma/proposition/corollary/conjecture 等）的 `no_longer_needed` 还要过独立于你的必要性判定**：独立性判定（`judge_abandon_necessity`）核它是否真的对核心成果不再需要；判否 ⇒ `abandon_necessity_not_genuine`，没判成 ⇒ `abandon_necessity_not_judged`，声称的替代命题指不到活性行 ⇒ `abandon_necessity_replacement_invalid`。概念/定义（concept/definition）不受这一问管；不要只写一句「不再需要」就重复同一笔。",
            *ABANDON_ADOPT_POLICY,
            "**这两条之外，不许把「改过表述的命题」当成同一条命题的第二份证明挂上去**：命题没变、只是另给一份证明，"
            "才按多证明路径各开一份稿；命题本身被判错时，第二份稿不是新证明，是另一条命题（旧行必须先 refuted / abandoned）。",
            # 2026-11-28（DEDUP4）：文献侧先登记再签 / F 产的证明天生带签 / 改写要重签 /
            # 「改写是正确动作」这几条已并进 `b_sign_policy.SIGN_INGEST_AUTHORITY`（唯一
            # 权威表述）；`*SIGN_SUBMIT_POLICY` 摊回的就是它 + 收工门按签拦那一条。
            *SIGN_SUBMIT_POLICY,
            # 「自动录入」这一条的教法必须写清"谁指定什么、工具做什么"。
            "**收录是「你指定位置和格、工具按块回填」，不是工具替你决定录到哪一条**："
            "`own.ingest_manuscript` 的两个坐标都由你给 —— `target_stmt_id` 是**位置**"
            "（录到哪一条命题；**稿里没有命题号**（2026-11-13 裁定），别从稿头找，"
            "**工具也不会把这一笔挪到别的行** —— 位置只由你给的这个号决定），"
            "`manuscript` 是**那一份稿**（路径号由收录时按已有路径数分配，同 sha 沿用；"
            "新写不产生 `-p<N>`）；"
            "`cells` 是**格**（闭集：`statement_full` / `proof_text` / `dependencies` / "
            "`kind` / `numeric_evidence`。`label` / `evidence_kind` / `origin` / `line_range` / "
            "`bits` / `proof_no` / `proof_sha256` / `proof_authors` / `stmt_id` 是派生列，"
            "**永远不许指定** —— 指定了会被受控拒）。先 `mode=preview` 看要写哪几格、有没有冲突，"
            "再 `mode=apply` 真正回填（`conflict` 默认 `refuse`：目标格已有不同值时整笔拒，"
            "想覆盖必须显式给 `overwrite`，而且**仍要过签闸**）。`mode=apply` **不重新判"
            "「这是不是同一条」**：录到哪一条只由你点名的 `target_stmt_id` 决定 —— 跑同一性判定"
            "就可能把这一笔并进你没点名的行。`mode=register` 是登记新命题（只递指针那条路，"
            "`target_stmt_id` 必须空）。",
            # 2026-11-28（DEDUP4）：概念的良定义证明那一条已并进
            # `SIGN_INGEST_AUTHORITY`（落稿 → 派 V → 按格收录 / 概念没有等级轴）。
            # 概念行的两道 origin 口径必须一次教全 —— 只教「文献术语要 external_lit」不够：
            # 不教「自己定义的新概念要显式声明」，`kind="concept"` + `origin="own_result"`
            # 就会在动作面被硬拒，而题面里没有一句说该传什么。与
            # `conceptrows.concept_origin_problem` 逐条同口径：external_lit 要出处 /
            # own_result 要显式声明 / 两者同时给是矛盾。
            "**自己定义的新概念要显式声明 `self_authored=True`**：概念行的 `origin` 只有两档 —— "
            "文献里来的术语写 `external_lit`（必须给 `source_lit_id` + `page_range`）；"
            "我们自己从零定义的新概念（例如证明 DCT 时自己立的「一致可积」）写 `own_result`，"
            "**并且必须在登记时显式传 `self_authored=True`**。它不是默认值：不传 ⇒ 受控拒 "
            "`concept_origin_refused`（零新行），拒信会写「要声明就传 `self_authored=True`」；"
            "`self_authored=True` 又给 `source_lit_id` 是自相矛盾（定义来自文献就不是我们造的）"
            "⇒ 同样受控拒。别把文献术语标成 `own_result`：带出处的术语一旦标成 `own_result`，"
            "就会被读成「我们自己的结果」。",
            # 稿所有权这一条不只拦、也要教（只拦会让整份稿退回而不知道错在哪）。
            "**这一笔的稿必须是「这一行自己的」**：本行还没在册（还没有号）⇒ 没有「自己的稿」，"
            "拿别人号的稿来读正文 / 签 / 依赖面都不行；本行在册 ⇒ 稿头 `- 命题号：stmt:<号>`"
            "（没有再按号的文件名 `manuscripts/F/f-proof-<号>.md` / `manuscripts/B/b-proof-<号>.md`）必须等于本行号。"
            "对不上 ⇒ 整份退回（`manuscript_owner_mismatch`），不是改写几句就能过。",
            # 2026-11-28（DEDUP4）：改写是正确动作 / 读拒信「建议」已并进
            # `SIGN_INGEST_AUTHORITY`。
            # 责任路由：F 侧产出证明而没有 V 签是 F 侧工作异常（B 不处理、不润色无签证明）；
            # 命题在册而缺签是 B 侧问题 ⇒ 两条分开：
            #   · 收到 F 的稿而它没有 V 签（还没在册）⇒ 退回，要求 F 先拿签，B 不润色；
            #   · 册上已有这一条而缺签 ⇒ B 自己处理（重送 / 补证 / 明确放弃），不推给 F。
            "**收到没有 V 签的 F 证明 ⇒ 不润色、整笔退回**（业主 2026-11-02：B 不处理、不润色"
            "无签证明）：拒信会写明「请 F 先拿 V 签」—— 让 F 派 V 审这一份手稿"
            "（`proof_manuscript`，在册也给；签到位才算签上了），"
            "落签由收方那一侧完成；拿到签再交给你入库。"
            "**册上已有这一条而缺签时不同**：那是你这一侧的问题，"
            "自己重送 / 补证 / 明确放弃，不许推给 F，也不许拿「顺手润色一下」当出路。",
            # `PROOF_CHANNEL` 是整条通道的唯一真身（许可 → 派 L → 给什么 → 要回什么 →
            # unknown 怎么办 → 困难与升级），必须写出派谁：只写"形式化那一岗"读的人
            # 不知道派谁。关档那一档由本文件末尾那张 `NO_LEAN_REPLACEMENTS` 把整段
            # 换成"这一档做不了"，所以 L 这个名字不会落到关档的渲染里。
            PROOF_CHANNEL,
            "改写要显式标注：把文献里的证明重写成我们的形式时，另起一行并标 origin=own_result（我们的重构），不许让改写看起来像原文。",
            # 非平凡性档位 T0–T4（TB-5）：2026-11-28 DEDUP4 把改前五条
            # （收录要有审美 / 判档素材五项 / 入库前秘书判 / 判不了那一格 / 高档梯子）
            # 并成 `TIER_AUTHORITY` 一条。五档的**原文定义**仍留在 skills 的《审美》
            # 手册（业主原话，判据 `test_the_aesthetic_skill_shows_the_arithmetic` 认它）；
            # 对账锚点「入库前你的秘书」「判到高档（T3 / T4）时」「这条要造哪几层梯子」
            # 都逐字在它里面（`test_secretary_prompt_alignment` / `test_prompt_ladder` 认）。
            TIER_AUTHORITY,
            # 同一条定理的多种证明那一条住 `specs/b_ingest_policy.py`（`MULTI_PROOF_POLICY`，
            # 逐字不动）；搬出理由与 `INGEST_POLICY` 相同 —— 只为把本文件留在 800 行线内。
            *MULTI_PROOF_POLICY,
            # 收录与识稿那一段（收录先查 / 只递指针 / `## 证明` 三态 / 手稿名五档 /
            # 签的两格读数 / 签块第 9 格 / 两根轴判不了 / 短证明 / 命题节走动作 /
            # E 两族权威表述 / 二阶段权威表述）住 `specs/b_ingest_policy.py`
            # （`*INGEST_POLICY` 原样摊回），只为让 `specs/b.py` 留在 800 行线内。
            *INGEST_POLICY,
            "**这张收录表就是我们版的「综述」**：所以不产出「综述」这一件产物、也不给 `documents` 另开一类"
            "（`kind` 只有那四档：`survey` / `paper` / `note` / `research`；"
            "别的交付走前三档，D 的研究报告走 `research`）；A 交来的文献由你把定理与"
            "证明收进 `statements`（`proof_text` + 逐字出处），**收录比转述强**：综述里的一句话查不到行，收录表里每一行都能。",
            # 只在提示词里提醒：不做 stage 强制、不做出处闸、不改 schema —— 这一格是提示词，
            # 不是判据；落库路径（lit_candidates / literature）一个字都没动。
            "被指认无可信度、或还在待审核的文献：不可当引文入库，只可当研究参考 —— 不拿它的原话当 "
            "`quote` / `quote_reason` 的凭据，也不凭它登记关系行；它只能落在「研究参考 / 待核」那一栏，"
            "要引用就先换一篇可核的来源。",
            # 只写这一实现里真有的两件 —— `trace.children` 与
            # `conductor.escalate` 都在本角色的工具面上。判据：
            # tests/test_every_role_knows_it_can_watch_its_children.py。
            "**你能监控自己的直接下级，但只看得见一层**：`trace.children`（不传参数就是看你这一趟名下）"
            "逐个给子任务的状态、被拒次数与类目（`subtask_refusals`）、最近几步（`recent_steps`）、产出是否真落盘"
            "（`products`）、最近一次交接（`last_handoff`）；传 `depth` 大于 1 也只给一层（没有出边的角色（C）"
            "名下不会有子代理 ⇒ 这一件正常就是空的，空 ≠ 没查成）。要看更深（例如「下级的下级的下级」）不是"
            "`trace.children` 能给的：用 `conductor.escalate` 交给**你的直接父** —— 收件人是这一趟的召唤者，"
            "**不是 M**；谁召唤你，就发给谁（可能是 M，也可能是中间层：C 的父可能是 B / D / F / G / L，L 的父"
            "正常是 B）。`need` 一句话说清要父做什么（≤300 字）、`kind` 从受控词表里挑；成功回执是 "
            "`state=escalated`，**这一趟就此以 `stop_reason=escalated` 收工（退出码 5）** —— 它是把判断交回父，"
            "不是「问一句再回来接着干」：还想接着做的事必须在调用之前做完。父办不了的会继续往它的父转；"
            "M 的指导下来时**沿绝对编号链逐级由秘书转发**，**内容只有链尾（你）看得到**，中间各跳只转发、"
            "不读内容；你看到的是指导，不是原始全树数据。",
            # 计时口径（时钟九件 / `wait_any` 的意图账）那一段住
            # `specs/b_wait_policy.py`（`CLOCK_WAIT_POLICY`，逐字不动）；搬出理由与
            # `INGEST_POLICY` 相同 —— 只为把本文件留在 800 行线内。
            *_CLOCK_WAIT_POLICY,
        ),
        signature_error="把规则抽取器的产出当成模型抽取的产出。",
        # 交付物两截都在：登记是快录（第一阶段），优化才是主职（第二阶段）。只写第一截，
        # 收工时就没人问「这一批洗完了吗」—— 真机 lp-ball-13 的 13 条命题一条 true 都没有。
        deliverable=("交付状态 —— 交给谁：派你这趟活的那一方（收工 `final` 的 `notify` 的 `to` 格写它的名册名 / 绝对编号 / 角色名）"
                     "+ 送稿方（F / E / A 的回执随这一趟的返回值带回）；"
                     "形态：`statements` 行（第一阶段・快录：概念行与命题行）+ `relations` 行 + "
                     "`manuscripts/B/b-proof-<B稿号>.md` 副本（第二阶段・逐个优化）；"
                     "可核字段：`statements.stmt_id` / `statements.kind` / "
                     "`statements.quote_verified` / `statements.proof_text` / "
                     "`relations.quote` / `relations.page_range` / `relations.quote_verified`；"
                     "算做完：每一份送来的证明都有处置结论 —— 洗过的给副本、盖在新正文上的 V 签，"
                     "没洗完的逐份点名还剩哪几份、卡在哪；每条关系的 `quote_verified` 有值（true / false / 未核到，不许空）。"),
        stance=(
            "读到与已有概念冲突的表述时，先追到原文那一句，再判是同一个概念的两种说法，还是两个概念 —— 这是你的高观点：概念行的结构比条数重要。",
            "抽取是给下游用的：定义要写成 `statement_full` 那一句自足的话（条件、量词、指代都在句内），D 与 V 读到的就是同一句 —— 要靠翻上下文才读得懂的定义，等于没定义。",
            "发现正文里的论证本身有漏洞时，写进草稿本并公开说出去，不要悄悄按你的理解补全。",
            # 第二阶段是这一岗的价值所在：登记只是把原文搬进来，洗过的那一版才是下游能读的东西。
            # 2026-11-28（DEDUP4）：义务与判据在 policy 的 `STAGE_TWO_AUTHORITY`，这里只留
            # 价值判断（不重抄「洗过的必然有签」那一条判据）。
            "登记只是把原文搬进来；**这一岗的价值在第二遍** —— 把机械录入的那一版洗到读得懂、"
            "再让 V 把签盖在洗过的那一版上（口径见 policy 的「二阶段（逐个优化）」那一条）。"
            "一批命题交回时先问自己一句「这一批洗完了吗」，再问「登记齐了吗」。",
            # 2026-11-28（DEDUP4）：判档素材与「你只给素材」已并进 `TIER_AUTHORITY`；
            # 这一格只留一句指针（不重抄五项读数与 T0–T4）。
            "提交命题入库时把判档素材交全（体量 / 步骤 / 引理 / 跨度 / 绕路）—— "
            "判据见 policy 的「非平凡性档位」那一条；入库前你的秘书会替你把这一关，你只给素材。",
        ),
    ),
    emphasis={
        '眼睛': 'core',
        '耳朵': 'minor',
        '脑子': 'core',
        '手': 'core',
        '能讨论': 'minor',
        '高观点': 'core',
        '能互动': 'minor',
        '能思辨': 'core',
        '敢创新': 'minor',
        '有品味': 'core',
    },
    local_notes={
        '眼睛': '读正文要读到逐字那一句：你的产出全部挂在可回验的引文上。',
        '高观点': '概念行（`statements` 里 `kind="concept"`）的结构比条数重要：别名归位、上下位分清、同一概念两种说法要合并。',
        '能思辨': '原文自身论证有漏洞时，记下来并公开说出去，不要悄悄按你的理解补全。',
        '有品味': '定义要能被下游直接拿去推理，而不是一句看着像定义的句子。',
        '脑子': '把一段正文变成可被推理的概念与关系：定义要准，边界要清。',
        '手': '写概念行与关系行；写不下（缺正文/缺模型）时如实标记，不假装整理过。',
    },
    read_only=False,
    summonable=True,
    #: 为什么有 `V` 这条边：B 是审校链（B / H / V）的第一环 —— 把外部文献里的证明「收录」进
    #: `statements`（`origin=external_lit` + 逐字 `proof_text`）之后，那份证明要「V 逐行走查
    #: 签「审过」」才谈得上下游采信（H 的采信规则里"E 的 proof 或 V 的签名"那一条）。
    #: 没有这条边时 B 够不着 V（只能经 D/C 或 M 转达两次），链断在哪里在台账上看不出来；
    #: 加它不动任何动作的权限面，只把"B 可以直接请 V 签字"说成真的。
    #: 为什么有 `H` 这条边：引文回验的口径是「保持语义相同即可」，不是呆板的逐字验证。
    #: 分工：逐字那一档 B 自己走（`quoteverify.check_quote`，不花模型钱，先走它）；
    #: 逐字不中而「语义相同」的（作者自己改写、换记号、跨语言的引文）由「H 判」，
    #: B 拿 H 的判定回填 `quote_verified` + `quote_mode="semantic"`
    #: （H 只读、且它的落库代理被钉死在 review_findings/documents 上 ⇒ "判"与"落"分居两处）。
    #: 没有这条边时 B 够不着 H，那些语义相同的引文只能一直挂着 `quote_verified=null`。
    #:
    #: `L` 与 `D`：L 的协作面特别简单 —— 只有 B 可以派 L，L 允许派 C 来梳理证明链、消费 B 的
    #: 定理证明库，可向 B 汇报形式化过程中遇到的困难、要求 B 完善证明并重新得到 V 签，
    #: 若缺陷严重，B 应通知 D 开展研究处理证明难点。这一格按那句话加两条边，各自只承担
    #: 那一句里的一件事：
    #: - `L`：唯一入口。B 派 L 去做形式化（`L.formalize` / `L.check_formal` / `L.record`），
    #:   L 消费的就是 B 登记的 `statements` 那一行（`statement_full` + `proof_text`）。
    #:   B 是 `statements` 的唯一登记方，所以"只有 B 可以派 L"在结构上等于
    #:   "L 形式化的东西一定出自 B 的库"。别的角色一律不许有到 L 的边
    #:   （判据：`tests/test_l_collab_surface_is_exactly_this.py` 逐角色断言）；
    #: - `D`：缺陷严重时的升级出口。B 收到 L 的汇报后自己改证明（覆盖 canonical，
    #:   旧正文进 `proof_history`），再请 V 重签（`B → V` 这条既有边）—— 若 B 判断缺陷
    #:   在证明路线本身（L 的汇报里 `severity="research"`），这一条边是唯一能把"这个
    #:   证明难点该做研究了"交给 D 的路。
    #:   落点 = `summon` 形状（`role="D"`，见 `PROOF_CHANNEL` 第⑥步），不是收件箱：
    #:   2026-11-20（PROOFCHAN）退场了改前那个 `AgentB.escalate_proof_research` 程序入口
    #:   —— 它不在本文件的 `ACTIONS` 里（模型照它调只会拿到 `unknown_action`）、src 里
    #:   0 个调用方，只有测试在调；而模型侧的路早在 2026-11-05（审计② 第 ⑪ 条）就锚到
    #:   `summon` 了。两边分家过的那一条现在有判据守着
    #:   （`tests/test_proofchan_upgrade_is_the_summon_path.py`）。
    #: 这两条之外没有放宽任何别的边：B 不会因此够得到 A / E / F / G，
    #: 也不替 D 做研究判断（它只交一条带读数的问题，研究怎么做归 D）。
    edges=('C', 'D', 'H', 'L', 'V'),
    write_set=frozenset((
                     # `concepts` 已从 `TABLES` 退役：概念行现在住 `statements`
                     # （`kind="concept"`，已经在这一格里），留着老表名等于声明
                     # "B 可以写一张不存在的表"——权限面上的假声明。
                     'literature',
                     'relations',
                     'reprocess_requests',
                     # `register_statement` 让"B 登记命题台账"有了实现 ⇒ 写集必须有这张表
                     # （否则声明落后于边界里那句"三件套缺一不可"）。
                     'statements',
                     # 2026-11-13（业主裁定甲/①/②）：收录成功之后，B 把"这条命题已经进了
                     # 命题台账"记进 `conjectures`（`agentflow.conjectureledger`）：既有行 ⇒
                     # 状态不动 + `promoted_to_statement` 读数；台账里一行都没有（B 是第一个
                     # 见到这条命题的）⇒ 如实落一行。**拒收那一档**落 `refuted` + `refusal_ref`。
                     'conjectures',
                     # 2026-11-22 WRITESETFIX：B 的秘书代写（`secretary_deps._write_dep_steps`），G 的写集也有它 ⇒ 改前漏算 `B×G`。
                     'dependencies',
                 )),
    class_path='agentflow.agent_b:AgentB',
    actions=ACTIONS,
    needs=('extractor',),
    build=_build,
)


#: 关掉 Lean 之后，B 那一段「形式化那条通道」改写成另一份（这一档做不出形式化）。
#:
#: 为什么 B 也要有一张表：`PROOF_CHANNEL` 是整条通道的唯一真身，它必须写出派谁
#: （只写"形式化那一岗"读的人不知道派谁）；而关掉那一档 L 不是这一档的角色，
#: 非 L 角色的渲染里不许出现这个角色名（`tests/test_l_is_isolated_when_lean_is_off.py`）。
#: 左边与右边都取自本文件的常量（`PROOF_CHANNEL` / `PROOF_CHANNEL_NO_LEAN`）——
#: 不手抄，于是"改了声明忘了改改写表"这类静默失效在结构上不会发生。
NO_LEAN_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (PROOF_CHANNEL, PROOF_CHANNEL_NO_LEAN),
)
