/*
 * 使用说明（/help）。
 *
 * 这一页刻意不调任何端点（`test_webui_pages` 的 `PAGES["Help"] == ()` 钉着），
 * 它讲的是"其余页面各自在看什么、要动手时该做什么"；每一页自己会把当刻的盘上读数
 * 摆出来。说明文写死在页面里，是因为它讲的是这套系统的用法（页面分工、名册、
 * 三态、退出码、预算、写面），不是盘上会变的读数。
 *
 * 一条自律：这一页里出现的每一条命令、每一个数字都必须是真在跑的动词、真在用的
 * 常量 —— 出处逐条写在旁边（`cli.py` 的 `EXIT_CODE_BY_STOP`、`budget.py` 的
 * `total_usd`、`readers.py` 的 `EVIDENCE_COLUMN_KEYS` 与 `SUMMARY_ROWS`）。
 * 判据 `tests/test_help_page_matches_the_code.py` 逐个数字对账，
 * `tests/test_numclaim_page_numerals_are_declared.py` 管"写死的数词"。
 *
 * 2026-12-12 重做（业主：「极其不美观，请改良；且内容存在过时，请更新」）：
 * - 左侧固定目录 + 滚动高亮当前节（`aria-current`）；
 * - 每节一张卡，节标题是 h2，正文限宽；
 * - 命令一律 `<pre><code>` 加复制按钮，与正文分字号分底色；
 * - 表格窄屏横滚、表头不折行；
 * - 术语全页只定义一次（`TERMS`）。
 *
 * 页面里凡是"点数 / 栏数 / 桶数 / 族数"这类数字都不写死在文案里：要么是
 * `{常量.length}` 这样的表达式，要么登记在 `page_number_claims.json` 与
 * `test_help_page_matches_the_code` 的 CLAIMS 表里。角色清单、页面清单、
 * 证据栏清单都是从下面这几张表现数的。
 */
import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";

import { CopyButton } from "../components/CopyButton";

/** 一行"命令 + 一句人话"。 */
interface CmdRow {
  cmd: string;
  why: string;
}

/** 一页"读哪条端点 + 回答什么问题"。 */
interface PageRow {
  page: string;
  reads: string;
  answers: string;
}

/** 一档退出码。 */
interface ExitRow {
  code: string;
  meaning: string;
  when: string;
}

/** 一条常见误解。 */
interface MisreadRow {
  wrong: string;
  right: string;
}

/** 一个术语。全页每个词只出现一次（判据按 `<dt>` 去重）。 */
interface TermRow {
  term: string;
  def: string;
}

/** 一个节：`id` 是锚点，`title` 是目录与 h2 共用的那一句，`lead` 是一句话要点。 */
interface SectionSpec {
  readonly id: string;
  readonly title: string;
  readonly lead: string;
}

interface NavGroup {
  readonly group: string;
  readonly ids: readonly SectionKey[];
}

/**
 * 这一页的节（顺序 = 页面从上到下的顺序）。
 *
 * 目录与节标题都从这张表现取：加一节只改这一处，外加一个 `<Section spec="…">`。
 * 判据 `tests/test_help_page_toc_matches_sections.py` 把目录里的 id 与
 * `<Section spec>` 的集合逐一对上。
 */
const SECTIONS = {
  what: {
    id: "what",
    title: "这是什么",
    lead: "一个工作区只有一个 M；它派活，其余角色干活并把事实落盘。",
  },
  open: {
    id: "open",
    title: "怎么开（网页只读是缺省，写面要显式打开）",
    lead: "一条命令起网页；写面要显式打开，只读档下写端点一律 403。",
  },
  pages: {
    id: "pages",
    title: "页面地图",
    lead: "按顶部导航的顺序；每一页读哪几条端点、回答什么问题。",
  },
  roles: {
    id: "roles",
    title: "角色与派活",
    lead: "M 决定派谁做什么；板项怎么收口、怎么作废、怎么唤醒是三件事。",
  },
  live: {
    id: "live",
    title: "在飞与名册（树 / 编码与地址 / 深度 / 收件箱）",
    lead: "谁在跑、谁是谁的子、它名下欠什么 —— 都在这两处。",
  },
  obligations: {
    id: "obligations",
    title: "义务（板上欠谁什么）",
    lead: "族名与数量由端点现取；收件实例轴与父台账号轴是两回事。",
  },
  errors: {
    id: "errors",
    title: "错误面（分桶，不是一张错误表）",
    lead: "真错误默认展示；试错与过程读数默认折叠，状态读数单独一桶。",
  },
  evidence: {
    id: "evidence",
    title: "证据链（十一栏，按需加载）",
    lead: "每一栏一条请求；首屏只画摘要，点「取全部」才拉整表。",
  },
  artifacts: {
    id: "artifacts",
    title: "产物（台账 + 身份列）",
    lead: "身份列显示实例级绝对编码；任务号只作地址与记录。",
  },
  acceptance: {
    id: "acceptance",
    title: "验收（论文包）",
    lead: "A 证明 / B 结构 / C 收工三块；每格都能点开原文。",
  },
  budget: {
    id: "budget",
    title: "预算与用量（不限制步数，只限制钱）",
    lead: "不传 = 无限制；传多少就是多少；已花取累计账。",
  },
  settings: {
    id: "settings",
    title: "设置与发签门槛",
    lead: "设置窗口的初值就是当前生效值；空格只表示「这一格没有任何来源」。",
  },
  tristate: {
    id: "tristate",
    title: "三态与「没读到」的语义（这一节最要紧）",
    lead: "只有 computed 档的 0 才是「读到了、里面是 0」。",
  },
  reads: {
    id: "reads",
    title: "容易读混的几格读数",
    lead: "同名不同口径的几格，逐条分开读。",
  },
  exit: {
    id: "exit",
    title: "退出码六档（一趟 run-agent 为什么停）",
    lead: "口径只有一张表；没登记的 stop_reason 一律归 1。",
  },
  commands: {
    id: "commands",
    title: "常用命令（真跑的那几条）",
    lead: "--root 是全局参数，须写在子命令之前。",
  },
  misreads: {
    id: "misreads",
    title: "常见误解（逐条说清）",
    lead: "几条最容易被读反的读数。",
  },
  report: {
    id: "report",
    title: "出问题看哪里",
    lead: "先分清楚是「没读到」还是「读到 0」，再决定查哪一处。",
  },
  glossary: {
    id: "glossary",
    title: "术语",
    lead: "每个术语全页只在这里定义一次。",
  },
} as const;

type SectionKey = keyof typeof SECTIONS;

/** 目录的四组（顺序 = 从上到下）。 */
const NAV_GROUPS: readonly NavGroup[] = [
  { group: "第一次用", ids: ["what", "open", "pages", "roles"] },
  { group: "每天看", ids: ["live", "obligations", "errors", "evidence",
                          "artifacts", "acceptance", "budget", "settings"] },
  { group: "排障", ids: ["tristate", "reads", "exit", "commands", "misreads", "report"] },
  { group: "术语", ids: ["glossary"] },
];

/** 页面从上到下的节序（滚动高亮用它；与目录同源）。 */
const SECTION_ORDER: readonly SectionKey[] = NAV_GROUPS.flatMap((group) => group.ids);

/**
 * 角色清单（`capabilities.CAPABILITIES` 的键；主控 M 也在权限面里）。
 *
 * 页面上的角色数由 `{ROLES.length}` 现算；判据 `_help_roles` 把这张表的条数
 * 与 `capabilities.CAPABILITIES` 对拍 —— 加/减一个角色时这里必须跟着变。
 */
const ROLES: readonly string[] = ["A", "B", "C", "D", "E", "F", "G", "H", "V", "L", "M"];

/** 副作用轴的取值（`agentspec.SIDE_EFFECTS`；`write_own` 是 2026-12-11 加的第四档）。 */
const SIDE_EFFECTS: readonly string[] = ["none", "read", "write_own", "write_local"];

/** 用量归口（`schema.USAGE_SCOPES`；experiment / search / review 已删）。 */
const USAGE_SCOPES: readonly string[] = ["summon", "extract", "reason"];

/** 板上的义务族（`obligations` 的四个前缀常量；`tier@` 是档位族）。 */
const OBLIGATION_FAMILIES: readonly string[] = [
  "b-register", "v-resubmit", "b-awake", "d-handoff",
];

/** 错误面按呈现分的桶（后端 `bucket` 四档 + 呈现分档 `trial`；页面按 names 画）。 */
const ERROR_BUCKETS: readonly string[] = [
  "真错误（默认展示）", "试错（默认折叠）", "状态读数（默认展示）", "过程读数（默认不展示）",
];

/** 证据面的栏名（顺序 = `readers.EVIDENCE_COLUMN_KEYS` 的页面叫法）。 */
const EVIDENCE_COLUMNS: readonly string[] = [
  "命题", "猜想", "实验", "H 审校发现", "稿件台账", "引文回验",
  "证明级验证", "秘书决策", "分析报告", "研究问题", "检索请求",
];

/** 产物台账身份列的显示档（`readers._code_cell_fields` 的四个返回值）。 */
const IDENTITY_STATES: readonly string[] = [
  "有码", "未记（老行）", "未记（这一档没记）", "读不到（原因）",
];

/** 发签门槛的取值（`settings.SIGN_STREAK_CHOICES`）与缺省。 */
const SIGN_STREAK_CHOICES: readonly string[] = ["1", "2", "3"];
const SIGN_STREAK_DEFAULT = 3;
/** M 定时轮查间隔的取值（`settings.PATROL_INTERVAL_CHOICES`，分钟）与缺省。 */
const PATROL_INTERVAL_CHOICES: readonly string[] = ["20", "30", "50"];
const PATROL_INTERVAL_DEFAULT = "20";

/** 证据面首屏摘要每栏给多少行（`readers.SUMMARY_ROWS`）。 */
const SUMMARY_ROWS = 20;

/** 产物页的卡片数（`Artifacts.tsx` 的 `ARTIFACT_CARDS`，页面不另抄一份名单）。 */
const ARTIFACT_CARDS = 9;

const OPEN: CmdRow[] = [
  {
    cmd: "python -m agentflow.cli --root <工作区> web",
    why: "起用户端网页（默认只监听本机）。--root 是全局参数，必须写在 web 之前 —— 写在后面 argparse 会拒，退出码 2",
  },
  {
    cmd: "python -m agentflow.cli --root <工作区> web --port 0 --json",
    why: "让系统给一个空闲端口，只打印一行 URL 的 JSON —— 起后台任务时用它拿确切地址",
  },
  {
    cmd: "python -m agentflow.cli --root <工作区> web --open",
    why: "起来之后用默认浏览器打开那一页",
  },
  {
    cmd: "python -m agentflow.cli --root <工作区> web --allow-writes",
    why: "打开写面（缺省只读）：起一趟 / 插话 / 叫停 / 改设置 / 改预算 / 预热提示词缓存 / 收口板项 / 撤销叫停 / 答问都走这一档（2026-11-21 起答问也走同一道闸门）",
  },
  {
    cmd: "python -m agentflow.cli --root <工作区> web --no-settings-write",
    why: "只关掉「本机」页的设置写面，其余写面照旧",
  },
  {
    cmd: "python -m agentflow.cli --root <工作区> web --token <口令>",
    why: "给访问口令（也可用环境变量 AGENTFLOW_WEB_TOKEN）；给了就必须带上",
  },
];

const RUNS: CmdRow[] = [
  {
    cmd: "agentflow --root <工作区> init",
    why: "建一个工作区（data/ 与 library/ 落盘；其余目录用到时才建）",
  },
  {
    cmd: "agentflow --root <工作区> run-agent M --task '<一句话任务>' --sid <会话号>",
    why: "真跑一趟：主控 M 决定派谁做什么，其余角色由它唤起（会话号用来续跑与查账）",
  },
  {
    cmd: "agentflow --root <工作区> run-agent M --task '<同一句话>' --sid <会话号> --resume",
    why: "从检查点续跑（任务指纹不一致会被拒 —— 拿 A 的进度续 B 是另一件事）",
  },
  {
    cmd: "agentflow --root <工作区> stop --reason user",
    why: "优雅停：落一个停机开关，在飞的那一趟在下一个检查点收工（「在飞」页能看到它）",
  },
  {
    cmd: "agentflow --root <工作区> stop --force",
    why: "直接停：连子孙进程一起杀（不可逆，页面上要先过一道确认）",
  },
  {
    cmd: "agentflow --root <工作区> status-report",
    why: "写一份状态报告（落 STATUS-<时间>.md/.json，「在飞」页的「状态报告」那一栏就是它）",
  },
  {
    cmd: "agentflow --root <工作区> verify",
    why: "一致性审计（不看它，台账里的矛盾不会有任何地方报出来）",
  },
];

const BUDGET: CmdRow[] = [
  {
    cmd: "agentflow --root <工作区> budget --status",
    why: "看这一趟的总预算 / 已花 / 剩余 / 追加历史（三态：没设过 ≠ 读不出来）",
  },
  {
    cmd: "agentflow --root <工作区> budget --set 5",
    why: "设一个总额度（覆盖式：这一笔按 set 记进追加历史，旧的那几笔不删；第一次设预算用它）",
  },
  {
    cmd: "agentflow --root <工作区> budget --add 2 --note '让它跑完'",
    why: "追加一笔（运行期生效：下一次花钱之前的那个闸门就现读到新上限，不用重启）",
  },
];

/**
 * 顶部导航的九个页面（`main.tsx` 的 `NAV` 条数与顺序）。
 *
 * 「一趟详情」`/run/<会话号>` 不在导航里，从首页的会话概览点进来，所以它不占
 * 这张表的一行 —— 页面上的 `{PAGES.length}` 说的就是"导航页有几个"。
 */
const PAGES: PageRow[] = [
  {
    page: "对话（/）",
    reads: "GET /api/state（共享快照）· /api/chat · /api/live",
    answers: "主控在问什么、团队说到哪；这一句话会走到哪（回答 / 插话 / 续跑 / 起一趟），动笔前先在按钮旁说清",
  },
  {
    page: "错误动作（/errors）",
    reads: "GET /api/errors · /api/errors/categories（一次全量扫描，页面上有「重新读」按钮）",
    answers: "盘上每个角色撞上了哪一类判据、各几次；默认只列真错误与状态读数，试错 / 过程读数折在下面；读不到时整栏说「读不到」，不画一张 0 行的矩阵",
  },
  {
    page: "在飞（/live）",
    reads: "GET /api/live · /api/status-reports · /api/usage · /api/roster · /api/obligations",
    answers: "现在有没有人在跑、盘上有没有停机开关、最近的状态报告与用量、整棵名册树、板上欠谁什么",
  },
  {
    page: "预算（/budget）",
    reads: "GET /api/budget",
    answers: "总额度 / 已花 / 剩余 / 追加历史，外加按角色与按归口的拆解；这一页也能追加或重设",
  },
  {
    page: "证据链（/evidence）",
    reads: "GET /api/evidence?table=<栏>（分栏按需加载；`?summary=1` 是首屏摘要档）",
    answers: "命题（含非平凡度 T0–T4 / 未判、五元位五位各一格：numeric / proof / "
      + "reviewed 按证明逐条 / formal 按路径 / audited）、猜想、实验（「报告」一列链到 "
      + "out/experiments/<号>/exhaustion.md）、H 审校发现、稿件台账（一份稿件的审校轮次与"
      + "结论）、引文回验（五档，含 no_evidence）、"
      + "证明级验证（reviewed 按证明逐条、证明一致性而非 sha 原文）、秘书决策、"
      + "分析报告（C 的产出登记行：报告号 / 种类 / 摘要 / 落在哪份稿上）、"
      + "研究问题（D 的自写台账：问题号 / 题面 / 状态 / 类别 / 在等哪几条检索请求）、"
      + "检索请求（D 提交的队列：做没做 / 终局 / 试了几次 / 取回了哪些文献） —— "
      + "十一栏各带自己的三态；分栏按需加载，首屏只给摘要，点「取全部」拉整表",
  },
  {
    page: "产物（/artifacts）",
    reads: "GET /api/artifacts · /api/literature",
    answers: "九张卡（数字与标题同数 ARTIFACT_CARDS；第九张是实验产物的落点）："
      + "台账上的产物与一致性对账（一致 / 不一致 / unknown，sha 原文不上屏）、"
      + "台账写入笔数与 commit 标记两格、交接手稿、验收表的机器可判行、体例、任务结果、"
      + "文献库（只算正式入库的那一档，每条带下载落地与「被哪条命题、第几份证明用过」）、"
      + "实验产物落点（code/exp 与 out/experiments/<号>/{design,exhaustion}.md）",
  },
  {
    page: "验收（/acceptance）",
    reads: "GET /api/package（可带项目根、报告路径与 cap_usd）；每格「原文」走 GET /api/source",
    answers: "论文包三块：A 证明完整吗（review 六态 / streak / defect_step / V 签 / "
      + "回执送达）、B 结构合规吗（定理↔proof / cites / refs / 字符六类 / 台账覆盖）、"
      + "C 能不能收工（八格四态 / machine_pass / can_close / retire / 成本 / 时间轴）。"
      + "每格都能点开原文；读不到写「没查成」，不写 0。"
      + "旧的五条判据 + 五种辅助读数：五条收进 C 块折叠区（只读、不进机器门），辅助读数不上屏；"
      + "内容级五条逐条 pass / fail / unknown（第三档是没查成，不是通过）。",
  },
  {
    page: "本机（/machine）",
    reads: "GET /api/machine · /api/actions",
    answers: "工具链（含 Lean 开关）、模型接线、设置四段（含锁埋点开关）、设置窗口、网页操作历史，"
      + "以及默认收起的「开发者 / 诊断」折叠区（库表档案：退役 / 未启用）—— 这一页也能改设置、翻开关",
  },
  {
    page: "使用说明（/help）",
    reads: "一条端点都不调",
    answers: "就是本页：页面地图、角色与派活、名册、三态、退出码、预算、写面、术语",
  },
];

/** 退出码六档（`cli.EXIT_CODE_BY_STOP` 归的档，不是 `if` 链）。 */
const EXITS: ExitRow[] = [
  {
    code: "0",
    meaning: "正常完成",
    when: "给了结论（stop_reason=final）",
  },
  {
    code: "1",
    meaning: "行为异常",
    when: "没接线 / 模型没认 key / 没返回 / 连不上 / 输出吃光 / 坏 JSON 或坏参数超限 / 没 notify，以及任何没登记的新 reason（没登记一律归 1）",
  },
  {
    code: "2",
    meaning: "研究启动失败",
    when: "检查点读不到、任务指纹不符、上一趟已收工、会话记录里重建不出那一步 —— 一步模型都没调就交回去了",
  },
  {
    code: "3",
    meaning: "等待用户",
    when: "问了人、停在等回答；人答完（agentflow answer）之后用 --resume 接着跑",
  },
  {
    code: "4",
    meaning: "正常且中途停止",
    when: "用户叫停（强停与优雅停）、父叫停、预算耗尽；加预算或人答完即可 --resume",
  },
  {
    code: "5",
    meaning: "正常且自行停止，但没有 final",
    when: "原地打转（同调用 + 同读数连击到上限）、escalated 交给召唤者",
  },
];

const MISREADS: MisreadRow[] = [
  {
    wrong: "页面显示 0，就是什么都没有",
    right: "只有 computed 档的 0 才算「读到了、里面是 0」。unreadable / not_applicable 两档的计数栏是 null —— 那是「没读到」，不是「没有」。",
  },
  {
    wrong: "名册是空的，说明没有子代理",
    right: "名册面板给出 answer=unknown，说的是「名册没读到」（目录不在 / 一个名册文件都没有 / 读不出来 / 有一条读不出来）。名册只在有人被派活时才落盘，后端给 count=null（一行都没读到）或只读到的那几个（读到一部分），而不是 0。",
  },
  {
    wrong: "名册里出现多个 M，说明有多个主控",
    right: "一个工作区只有一个 M。多出来的是历史重复的顶趟行，「在飞」页标成「历史重复的 M（本工作区只认 <出生号>）」—— 只作标注，不回写、不合并；再起一趟是给同一个 M 派任务。",
  },
  {
    wrong: "名册上的编号就是任务号",
    right: "名册主显示的是实例级绝对编码（名册项出生号）；任务号只作地址与记录。code ≠ address 时另起一格地址 —— 同一实例接了新活地址会换，编码不会换。",
  },
  {
    wrong: "产物台账身份列空着，就是没记",
    right: "身份列按档显示：有码就印码；老行印「未记（老行）」；这一档写路没带身份印「未记（这一档没记）」；值读不成印「读不到（原因）」。这几档都不折成空串。",
  },
  {
    wrong: "退出码不是 0，就是坏了",
    right: "3 / 4 / 5 都是正常形态：停在等人、被叫停（含预算耗尽）、它自己判定收工。只有 1 是行为异常。",
  },
  {
    wrong: "不设预算，就是不许花钱",
    right: "不设 = 无限制（source=unlimited）。要限制就显式设一个数：传多少就是多少，累计制。",
  },
  {
    wrong: "写面默认关着，说明网页还接不了线",
    right: "十一条 POST 全在路由表里（/answer、/api/stop、/api/submit、/api/settings、/api/budget、/api/run、/api/task、/api/ack、/api/void、/api/stop/clear、/api/cache/warm）；缺省只读是因为服务端要 --allow-writes 才放行（/api/ 下那十条写端点与 /answer 都如此；唯一例外是 `dry_run=1` 的试算档 —— 它不写盘、不花钱、不起进程，只要求同源，所以只读档也回 200），不是没接线。",
  },
  {
    wrong: "各角色的操作手册落在工作区的 skills/ 目录，要去盘上翻",
    right: "手册随提示词渲染（系统内）：每个角色的操作手册正文直接进它的提示词，工作区里没有 skills/ 目录 —— 模型不用、也不该去盘上找它。盘上读得到的是那些台账与产物（本页其余各条讲的就是它们）。",
  },
];

/** 术语表：每个词全页只在这里定义一次（判据按 `<dt>` 文本去重）。 */
const TERMS: TermRow[] = [
  {
    term: "实例编码",
    def: "名册项的出生号（形如 t-000044）。出生即定，跨召唤 / 唤醒不变；同名的不同实例取值不同。它才是身份。",
  },
  {
    term: "地址",
    def: "这个名字此刻 bind 的台账号（最近一次接的那件活）。同一实例接了新活地址会换、编码不会换；code ≠ address 时页面上另起一格地址。",
  },
  {
    term: "记录",
    def: "任务号 / 台账行 / 名册名只回答「哪一趟、展示成什么」，不是身份；读不到编码时不许拿它们顶。",
  },
  {
    term: "三态",
    def: "computed（读到了）/ not_applicable（这一族还没有数据）/ unreadable（没读到）。只有 computed 档的 0 是读数。",
  },
  {
    term: "租约",
    def: "一份活被某个实例临时领走的期限。到期可被重新领取，所以「在跑」要看租约与最近活动，不看某一格静态计数。",
  },
  {
    term: "兜底计时器",
    def: "等不到事件时按墙钟推动的那一只计时器。它是辅助读数：只回答「多久没动静」，不是「进程已退出」的判据。",
  },
  {
    term: "归口",
    def: "一笔用量记在哪个用途下。现在的取值是 summon / extract / reason；账本行数不等于事件调用数。",
  },
  {
    term: "栏",
    def: "证据面的一张数据表。每一栏一条端点（?table=<栏>），各自带三态，一栏失败只坏那一栏。",
  },
  {
    term: "桶",
    def: "错误面按呈现分的档：真错误 / 试错 / 状态读数 / 过程读数。单位不同，不相加。",
  },
  {
    term: "族",
    def: "板上义务的前缀：b-register / v-resubmit / b-awake / d-handoff（外加档位族 tier@）。",
  },
  {
    term: "幂等键",
    def: "族@号@sha256 那一串机器键。只在点开义务一行之后的明细里出现，默认列里没有它。",
  },
  {
    term: "首屏摘要",
    def: "证据面每栏先给一小段行数的档（?summary=1）。它说的是「这一屏画了多少」，不是「一共多少行」。",
  },
  {
    term: "生效值",
    def: "环境变量 > 设置文件 > 内置默认之后真正在用的值。设置窗口的初值取它；空格只表示这一格没有任何来源。",
  },
];

const AUTH_LAYERS: readonly string[] = [
  "回环来源",
  "CSRF 令牌",
  "--allow-writes",
  "设置写面（只有改设置才要）",
];

/** 一句正文。行宽由 `.help-p` 的 72ch 限住，段间距统一。 */
function P(props: { children: ComponentChildren }) {
  return <p class="help-p">{props.children}</p>;
}

/** 一条命令：等宽块 + 复制按钮 + 一句人话（与正文分字号、分底色）。 */
function CodeBlocks(props: { rows: readonly CmdRow[] }) {
  return (
    <>
      {props.rows.map((row) => (
        <div class="help-code" key={row.cmd}>
          <div class="help-code-head">
            <span class="help-code-label">命令</span>
            <CopyButton text={row.cmd} label="这条命令" />
          </div>
          <pre class="help-pre">
            <code>{row.cmd}</code>
          </pre>
          <p class="help-why">{row.why}</p>
        </div>
      ))}
    </>
  );
}

/** 一张窄屏可横滚、表头不折行的表。 */
function ScrollTable(props: { head: readonly string[]; rows: readonly ComponentChildren[][]; label: string }) {
  return (
    <div class="help-table-scroll" role="region" aria-label={props.label} tabIndex={0}>
      <table class="grid">
        <thead>
          <tr>
            {props.head.map((title) => (
              <th key={title} scope="col">{title}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {props.rows.map((cells, index) => (
            <tr key={String(index)}>
              {cells.map((body, column) => (
                <td key={String(column)}>{body}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** 一节一张卡：h2 + 一句话要点 + 正文。 */
function Section(props: { spec: SectionKey; children: ComponentChildren }) {
  const spec: SectionSpec = SECTIONS[props.spec];
  return (
    <section class="card help-section" id={spec.id} aria-labelledby={`${spec.id}-title`}>
      <h2 class="card-title" id={`${spec.id}-title`}>{spec.title}</h2>
      <p class="help-lead">{spec.lead}</p>
      <div class="help-body">{props.children}</div>
    </section>
  );
}

/**
 * 当前节：滚动到哪一节，目录就高亮哪一节。
 *
 * 用简单 scroll 计算（不引 IntersectionObserver：这一页只有十几个锚点，
 * 每次 scroll 读一遍 `getBoundingClientRect` 就够，且行为可预期）。
 */
function useActiveSection(): string {
  const [active, setActive] = useState<string>(SECTION_ORDER[0] ?? "");
  useEffect(() => {
    const onScroll = (): void => {
      let current = SECTION_ORDER[0] ?? "";
      for (const id of SECTION_ORDER) {
        const el = document.getElementById(id);
        if (el !== null && el.getBoundingClientRect().top <= 96) {
          current = id;
        }
      }
      setActive(current);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, []);
  return active;
}

export function Help() {
  const active = useActiveSection();
  return (
    <div class="help-layout">
      <nav class="help-toc" aria-label="使用说明目录">
        {NAV_GROUPS.map((group) => (
          <div class="help-toc-group" key={group.group}>
            <div class="help-toc-title">{group.group}</div>
            {group.ids.map((id) => (
              <a
                class="help-toc-link"
                key={id}
                href={`#${id}`}
                aria-current={active === id ? "location" : undefined}
              >
                {SECTIONS[id].title}
              </a>
            ))}
          </div>
        ))}
      </nav>

      <div class="help-main">
        <h1 class="help-title">使用说明</h1>
        <p class="help-lead">
          这一页讲"其余页面各自在看什么、要动手时该做什么"。它不调端点：每一页自己会把当刻的盘上读数摆出来。
        </p>

        <div class="help-intro">
          <a class="help-intro-card" href="/">
            <span class="help-intro-kicker">这是什么</span>
            <span class="help-intro-text">
              面向数学研究的多智能体协同框架：M 派活，其余角色干活并落盘。
            </span>
          </a>
          <a class="help-intro-card" href="#pages">
            <span class="help-intro-kicker">我该看哪页</span>
            <span class="help-intro-text">
              先看「页面地图」：{PAGES.length} 个导航页各读什么、回答什么问题。
            </span>
          </a>
          <a class="help-intro-card" href="/errors">
            <span class="help-intro-kicker">出问题看哪里</span>
            <span class="help-intro-text">
              先看「错误动作」：真错误 / 试错 / 状态读数 / 过程读数分桶摆。
            </span>
          </a>
        </div>

        <Section spec="what">
          <P>
            面向数学研究的多智能体协同框架：这些角色（A–H、V、L、M）共 {ROLES.length} 个，各有分工，
            主控 M 决定派谁做什么。
          </P>
          <P>
            每一步都由模型决定、由框架执行并落盘；旁边 {PAGES.length - 1} 页读的就是那些盘上事实
            （加上本页一共 {PAGES.length} 页）。
          </P>
          <P>
            全站只订阅一次 <span class="mono">GET /api/stream</span>（SSE），{PAGES.length} 页共享那份快照与连接态；
            每一页再各取自己那几条端点，于是「盘上新增 ⇒ 流里出现 ⇒ 页面重取」这条链是通的。
          </P>
          <P>下面这张表是这一页要反复用到的几组口径，取值都来自产品自己的词表：</P>
          <ScrollTable
            label="口径速查"
            head={["口径", "现值"]}
            rows={[
              ["副作用轴", <span class="mono">{SIDE_EFFECTS.join(" / ")}</span>],
              ["用量归口", <span class="mono">{USAGE_SCOPES.join(" / ")}</span>],
              ["义务族", <span class="mono">{OBLIGATION_FAMILIES.join(" / ")}</span>],
              ["错误面呈现", <span class="mono">{ERROR_BUCKETS.join(" / ")}</span>],
              ["发签门槛", <span class="mono">{SIGN_STREAK_CHOICES.join(" / ")}（默认 {SIGN_STREAK_DEFAULT}）</span>],
              ["M 轮查间隔", <span class="mono">{PATROL_INTERVAL_CHOICES.join(" / ")} 分钟（默认 {PATROL_INTERVAL_DEFAULT}）</span>],
              ["身份列", <span class="mono">{IDENTITY_STATES.join(" / ")}</span>],
            ]}
          />
        </Section>

        <Section spec="open">
          <P>
            一条命令起网页，见下面的命令块。下文命令块里的 <span class="mono">agentflow</span> 与
            <span class="mono">python -m agentflow.cli</span> 是同一个入口
            （<span class="mono">pyproject.toml</span> 的 <span class="mono">[project.scripts]</span>）；
            没装包时用后者。
          </P>
          <CodeBlocks rows={OPEN} />
          <P>
            写面现状：十一条 POST 已全部接线 —— <span class="mono">POST /answer</span>（答问）·
            <span class="mono">/api/stop</span>（叫停）· <span class="mono">/api/submit</span>（提交检索请求）·
            <span class="mono">/api/settings</span>（改设置）· <span class="mono">/api/budget</span>（改预算）·
            <span class="mono">/api/run</span>（起一趟）· <span class="mono">/api/task</span>（插话）·
            <span class="mono">/api/ack</span>（收口一条板项：能不能收口由后端的板项状态机判，网页这一层不判）·
            <span class="mono">/api/void</span>（作废一条不再需要做的板项：停在 block 的项只能走这一条 ——
            原 expects 挪进 expects_was，理由逐字进留痕）·
            <span class="mono">/api/stop/clear</span>（撤销叫停：撤掉盘上那把停机开关，再起一趟才不会被它停掉）·
            <span class="mono">/api/cache/warm</span>（预热提示词缓存）。没有「登记了还没落地」的写端点。
          </P>
          <P>
            授权次序是 {AUTH_LAYERS.length} 层：回环来源 ⇒ CSRF 令牌 ⇒ <span class="mono">--allow-writes</span> ⇒
            （只有改设置才要）设置写面 —— 这 {AUTH_LAYERS.length} 层管的是 <span class="mono">/api/</span>
            下那十条写端点；<span class="mono">POST /answer</span> 从 2026-11-21（审计 F4）起也走这 {AUTH_LAYERS.length} 层 —— 此前它只靠 <span class="mono">userio</span> 兜底，
            跨站页面不带令牌也能把一条待答答掉。
          </P>
          <P>
            只读档（没开 <span class="mono">--allow-writes</span>）下这十条里除试算档之外都回 403：
            <span class="mono">POST /api/cache/warm</span> 的 <span class="mono">dry_run=1</span> 试算
            只保留「回环来源」那一层（它不写盘、不花钱、不起进程 ⇒ 200），真跑那一档 {AUTH_LAYERS.length} 层全要。每一次到达写端点的尝试（含被拒）都追加一行
            <span class="mono">web-actions.jsonl</span>，那一栏在「本机」页的「网页操作历史」里读
            （<span class="mono">GET /api/actions</span>）；<span class="mono">/api/</span>
            下未注册的路径回 404，那一类不算一次写尝试。
          </P>
        </Section>

        <Section spec="pages">
          <P>
            下面按顶部导航的顺序摆；「一趟详情」（<span class="mono">/run/&lt;会话号&gt;</span>）不在导航里，
            要从首页的「会话概览」里点进来。
          </P>
          <ScrollTable
            label="页面地图"
            head={["页", "读哪些端点", "它回答什么问题"]}
            rows={PAGES.map((row) => [
              <span class="mono">{row.page}</span>,
              <span class="mono">{row.reads}</span>,
              row.answers,
            ])}
          />
        </Section>

        <Section spec="roles">
          <P>
            角色一句话：A 检索并登记文献 · B 抽概念建关系 · C 算图与计数（只读）·
            D 研究循环（把方向收敛成结论或如实说证据不足）· E 数值实验（形式化不归它）·
            F 多轮难题攻坚 · G 写稿 · H 审校（只读）· V 证明级验证（只读）·
            L 形式化验证（把 B 登记的那条命题忠实搬进 Lean 真跑，只写形式化实验那一格）· M 主控。
          </P>
          <P>
            一个工作区只有一个 M：再起一趟是给同一个 M 派任务，不是再造一个主控。历史工作区里若留下
            多个顶趟号，「在飞」页把多出来的那些标成「历史重复的 M（本工作区只认 &lt;出生号&gt;）」——
            只作标注，不回写、不合并。
          </P>
          <P>
            板项（任务板）在哪看：这一版没有单独的 /board 路由 —— 板项在 <b>/live</b> 页的名册卡里
            （每个节点的收件箱那几格 + 每一条旁边的「收口」与「作废」按钮），以及 <b>/artifacts</b> 页的
            任务台账里。
          </P>
          <P>
            停在 <span class="mono">item_state=block</span> 的板项（优雅停止 / 预算叫停留下的）：
            「收口」按不动它 —— 板项状态机里 <span class="mono">block → done</span> 是倒退，后端只会回
            409（这是对的，不许绕过迁移图）。它们该走「作废」：写一句"为什么这一条不用再做了"
            （逐字进那一行的 <span class="mono">inputs</span> 留痕），按下去就把这一条记成
            <span class="mono">done + expired</span>（原 <span class="mono">expects</span> 挪进
            <span class="mono">expects_was</span>，不再欠动作）。两句必须分清：<b>唤醒</b>
            （主控那只"逐条审批唤醒"的手）只把项翻回 <span class="mono">queued</span>，
            不消项、也不让它变得可 ack（唤醒会清掉 <span class="mono">seen_by</span>，
            收口会撞上"空口 ack"那道闸）；<b>作废</b>才是收口。
          </P>
        </Section>

        <Section spec="live">
          <P>
            真身在盘上：<span class="mono">out/roster/&lt;父编号&gt;.jsonl</span> ——
            一个父一份名册，文件里每一行是一个子；文件名就是父的绝对编号。
            「在飞」页里那张卡读 <span class="mono">GET /api/roster</span>（只读：路由表里没有配对的 POST）。
          </P>
          <P>
            <b>树</b>：一个 agent 一个节点。后端按前序给（父一定在子前面），左缩进就是
            <span class="mono">depth</span>（根 = 1）。这个深度是"这棵树里的距离"，不是台账里的
            <span class="mono">tasks.depth</span>（全局召唤深度）—— 两者在根就是顶趟时相等，其余情况差一个常数。
          </P>
          <P>
            <b>实例级绝对编码（身份）</b>：<span class="mono">code</span> 是这个名册项自己的出生号
            （形如 <span class="mono">t-000044</span>；出生即定，跨召唤 / 唤醒不变，
            同名的不同实例取值不同）。名册显示的是这个编码；任务号只作地址与记录，
            不作为身份。节点键 <span class="mono">task_id</span> 仍然存在，但它是树 / 页面的键，
            不是身份。名册名 <span class="mono">name</span> 一经退役永久不复用，
            根不在任何人的名册里 ⇒ 它的名字固定是主控（读侧补成 <span class="mono">M</span>，
            那一格不是名册分配的，<span class="mono">roster_add</span> 改不了它）。
          </P>
          <P>
            <b>地址（通信寻址）</b>：<span class="mono">address</span> 是这个名字此刻 bind 的台账号
            （最近一次接的那件活）。一个子代理可以接好几件活 ⇒ 同一个实例的地址会换、编码不会换；
            <span class="mono">code ≠ address</span> 时另起一格地址。两格的出处分别写在
            <span class="mono">code_source</span> 与 <span class="mono">address_source</span> 里，
            读不到时是空串（不拿另一格顶）。
          </P>
          <P>
            <b>收件箱</b>：<span class="mono">data/tasks.json</span> 里
            <span class="mono">parent_task_id</span> 指向这个节点、且
            <span class="mono">item_state</span> 不是 <span class="mono">done</span> 的板项。
            这几格分开给：<span class="mono">unread</span>（queued + claimed：还没被读进任何一步）、
            <span class="mono">seen_not_acked</span>（seen：读了、还缺一个 ack）、
            <span class="mono">open_total</span>（未消总数 = 未读 + 已读未 ack + 状态读不出来的那些）。
            徽标写「未读 N · 已读未 ack M」——「他还没看」与「他看了但框架没让他 ack」
            是两件事，合成一个"积压"数会让它在正常流程下只涨不落。
            点开节点能看按状态与按种类的分布，一个节点最多列 10 条
            （<span class="mono">ROSTER_INBOX_ITEMS</span>），正文截到 160 字，
            剩下几条写在 <span class="mono">inbox.more</span> 里。
          </P>
          <P>
            <b>每一行是一个代理的三态</b>（在飞 / 待机 / 静默 / 未读到）：
            <span class="mono">state</span> 的取值就是这几档，
            <span class="mono">state_reason</span> 是"为什么判成这一格"的那句人话
            （鼠标停在徽标上就能看到）。判定只有后端一处：在工作叫在飞；时钟上还挂着等待
            （计时器 / 周期性巡查 / 在等活跃的下级）叫待机；已收工、无任务、无计时器叫静默；
            台账 / 名册 / 时钟有一处读不成叫未读到 —— 它不是静默的别名。
            顶上那行「三态合计：在飞 a · 待机 b · 静默 c · 未读到 d」就是这几档各几个，
            读不到时显"未读到 + 原因"，不显示 0（0 会被读成"全都收工了"）。
            「活跃（非静默）」= 在飞 + 待机，行尾那格「活 N（飞 a · 待 b）」的 N 就是它
            （数的是名下直接子，不是 <span class="mono">children.length</span>）。
          </P>
          <P>
            <b>另有一格是任务面的</b>：<span class="mono">in_flight</span> 数的是台账里
            未收口的活有几件（一件活一行），口径是 <span class="mono">boardrows.row_is_open</span>：
            板项行按 <span class="mono">item_state</span>（<span class="mono">done</span> 才算收口；
            它的 <span class="mono">status</span> 是类型标记，恒为 <span class="mono">pending</span>），
            代理行按 <span class="mono">status ∈ &#123;pending, running&#125;</span>。
            页面逐字写「未收口的活 N 件」。它不是代理三态 —— 挂机（待机）的代理名下那件活
            仍然开着，所以它不能读成"在飞几个"，也不能并进「活跃（非静默）」。
            节点上限 500（<span class="mono">ROSTER_NODES_MAX</span>），超了置
            <span class="mono">truncated=true</span>。面板底下那一行「对账」把台账里的代理行、
            名册上的节点、以及"有父但不在任何名册里"的行（名册机制上线之前落的）
            这几处读数摆在一起。
          </P>
        </Section>

        <Section spec="obligations">
          <P>
            读 <span class="mono">GET /api/obligations</span>。族名与数量由返回体的
            <span class="mono">families[]</span> 现取，页面不写死族清单。现在的族是
            <span class="mono">{OBLIGATION_FAMILIES.join(" / ")}</span>，外加档位族
            <span class="mono">tier@</span>。
          </P>
          <P>
            收件实例轴与父台账号轴分开摆：收件实例 = <span class="mono">recipient_instance</span>（口径：调用方点名
            &gt; 命题登记实例 &gt; 角色地址）；父台账号 = <span class="mono">parent_task_id</span>
            （名册收件箱那一轴）。投给谁 = <span class="mono">addressed</span> 的
            instance / parent / unowned / unknown（不折成一句）；两轴都空才是没人收（unowned），
            改前开的项判不了记 unknown。
          </P>
          <P>
            幂等键（<span class="mono">{`族@号@sha256`}</span>）只在点开一行的明细里，默认列里没有它
            —— 排障时才有用，不占默认视图。只读：销号只发生在 conductor 的写路径上，网页不提供销号按钮。
          </P>
        </Section>

        <Section spec="errors">
          <P>
            读 <span class="mono">GET /api/errors</span>（一次全量扫描，页面上有「重新读」按钮）与
            <span class="mono">GET /api/errors/categories</span>（每一类说的是什么）。
            错误面按呈现分桶：<span class="mono">{ERROR_BUCKETS.join(" / ")}</span>。
          </P>
          <P>
            判定标准只有一句：受控拒绝发生在角色侧、且撞的是设计内的闸（越权边 / 撞名 / 参数门 /
            受控理由码 / 被拒之后的合法转投）⇒ 属于模型试错，不是产品缺陷，默认折叠；
            过程读数（拆步 / 执行条数 / 内容质量 / 转交办成 / 自愈）是过程事实，默认不展示；
            其余"需要人看 / 需要修"的（编工具名、绕写口、系统没判、判据自己失败、低报缺陷、
            板项没人收口……）才是真错误，默认展示。
          </P>
          <P>
            系统侧（框架自己没判 / 判据自己失败）与真错误同在默认视图，但单位不同、不相加。
            分档不按类目名写死：每一行带 <span class="mono">kind</span>，默认表只画
            <span class="mono">kind</span> 不是 trial / process 的行。
          </P>
          <P>
            三态：<span class="mono">checked</span> 档的 0 是"这一类这个角色没撞上"；
            <span class="mono">unknown</span> 时整栏只画「读不到」与理由，一个矩阵格都不画；
            <span class="mono">not_applicable</span> 是这一类还没落过盘。读不到时整栏说「读不到」，
            不画一张 0 行的矩阵。
          </P>
        </Section>

        <Section spec="evidence">
          <P>
            证据面现在按栏取：每一栏一条 <span class="mono">GET /api/evidence?table=&lt;栏&gt;</span>。
            页面先渲染 {EVIDENCE_COLUMNS.length} 张骨架，再让每一栏各自回来 —— 谁先回来谁先上屏，
            一栏失败只坏那一栏。现在的栏是下面这些（栏名与顺序由后端名单现取，页面不另抄一份）：
          </P>
          <ScrollTable
            label="证据链的栏"
            head={["序", "栏", "每栏一条端点"]}
            rows={EVIDENCE_COLUMNS.map((name, index) => [
              String(index + 1),
              name,
              <span class="mono">GET /api/evidence?table=&lt;栏&gt;</span>,
            ])}
          />
          <P>
            首屏摘要档每栏 {SUMMARY_ROWS} 行（<span class="mono">?summary=1</span>）；
            点这张卡上面的「取全部」拉整表。抬头会写明这一份是全量还是摘要、切过哪几栏 ——
            不许把"首屏画了这么多行"读成"一共这么多行"。
          </P>
          <P>
            命题那一栏带非平凡度 T0–T4 / 未判，五元位五位各一格：numeric / proof /
            reviewed 按证明逐条 / formal 按路径 / audited。引文回验（五档，含 no_evidence）；
            证明级验证按证明逐条、证明一致性而非 sha 原文。sha 原文一律不上屏：
            证明那一栏只印"一致 / 不一致 / unknown（没得比）"。
          </P>
          <P>
            每一栏各带自己的三态（整面一个词会吞掉"哪一栏没读成"），所以这一页不拿整面的词顶替
            某一栏。整面的三态由各栏现算：有一栏没查成 ⇒ unreadable（并点名几栏）；
            还有栏没回来 ⇒ 抬头写"已回 N / 共 M 栏"。
          </P>
        </Section>

        <Section spec="artifacts">
          <P>
            {ARTIFACT_CARDS} 张卡（数字与标题同数 ARTIFACT_CARDS；第九张是实验产物的落点）：台账上的产物与一致性对账
            （一致 / 不一致 / unknown，sha 原文不上屏）、台账写入笔数与 commit 标记两格、交接手稿、
            验收表的机器可判行、体例、任务结果、文献库（只算正式入库的那一档，每条带下载落地与
            「被哪条命题、第几份证明用过」）、实验产物落点（<span class="mono">code/exp</span> 与
            <span class="mono">out/experiments/&lt;号&gt;/&#123;design,exhaustion&#125;.md</span>）。
          </P>
          <P>
            产物台账的身份列显示实例级绝对编码，不拿任务号顶。这一列按档显示：
            <span class="mono">{IDENTITY_STATES.join(" / ")}</span>。这几档都不折成空串
            （折成空串等于把"这一格没有"读成"这一格不存在"）；<span class="mono">task_id</span> /
            producer / 名册名只回答记录与展示，不拿来顶身份。
          </P>
          <P>
            文献库有一条默认不上屏的机器键（去重键，形如 <span class="mono">title:&lt;规范化题名&gt;|&lt;年&gt;</span>），
            只在点开这一行的明细里给 —— 与义务表的幂等键同一口径。
          </P>
        </Section>

        <Section spec="acceptance">
          <P>
            论文包三块：A 证明完整吗（review 六态 / streak / defect_step / V 签 / 回执送达）、
            B 结构合规吗（定理↔proof / cites / refs / 字符六类 / 台账覆盖）、C 能不能收工
            （八格四态 / machine_pass / can_close / retire / 成本 / 时间轴）。每格都能点开原文；
            读不到写「没查成」，不写 0。
          </P>
          <P>
            旧的五条判据 + 五种辅助读数：五条收进 C 块折叠区（只读、不进机器门），辅助读数不上屏；
            内容级五条逐条 pass / fail / unknown（第三档是没查成，不是通过）。
            <span class="mono">cap_usd</span> 是这一页给 <span class="mono">GET /api/package</span>
            的成本上限（判「在成本上限内」那一格），不进预算寄存器，也不参与停机。
          </P>
        </Section>

        <Section spec="budget">
          <P>
            寄存器是工作区里那一份 <span class="mono">budget.json</span>：只有一格额度
            <span class="mono">total_usd</span>（外加 append-only 的
            <span class="mono">added[]</span> 追加历史）。它只回答一个问题：这一趟的总预算上限是多少。
          </P>
          <P>
            <b>不传 = 无限制</b>：不设寄存器、也不给命令行上限（<span class="mono">--budget-usd</span> /
            <span class="mono">--fallback-usd</span>）⇒ 上限是 None（读数里
            <span class="mono">source=unlimited</span>），不会因预算停止。<b>传多少就是多少</b>：
            给了多少，上限就是多少。<b>累计制</b>：<span class="mono">total_usd</span> 是总额度，
            已花取 <span class="mono">usage_ledger</span> 的累计（唯一权威账），剩余 = 总额度 − 已花。
          </P>
          <CodeBlocks rows={BUDGET} />
          <P>
            每次支出之前闸门现读额度；扣完时优雅收尾并落停机请求，总额可能略微越界
            （「预算」页显示为"已越上限"，是读数而非错误）。追加只增不减；要减只能用
            <span class="mono">--set</span> 显式重设（覆盖式）。
          </P>
          <P>
            寄存器与命令行上限都没设 ⇒ 不限量；寄存器读不出来 ⇒ 退回命令行上限，
            并把原因原样显示，不折成「不限量」。别把这格和 <span class="mono">cap_usd</span>
            混了：<span class="mono">cap_usd</span> 是「验收」页给 <span class="mono">GET /api/package</span>
            的成本上限（判「在成本上限内」那一格），不进预算寄存器，也不参与停机。
          </P>
          <P>
            用量归口只剩 <span class="mono">{USAGE_SCOPES.join(" / ")}</span>。账本行数
            （<span class="mono">entries</span>）不等于事件流里的调用数：差额通常是归口里
            extract 那几笔（事件流里没有这些调用）；一次调用也可能记 0..n 行。
          </P>
        </Section>

        <Section spec="settings">
          <P>
            设置是机器级的，落点见「本机」页。设置窗口每一格的初值就是当前生效值
            （<span class="mono">effective</span>：环境变量 &gt; 设置文件 &gt; 内置默认），
            格子后面那行小字写清它此刻来自哪一档、能不能改。空格子只表示"这一格没有任何来源" ——
            留空 = 用它自己的默认。api_key 只写不读：已配置时显示星号（小字写「已配置（掩码）」），
            输入新值即覆盖；提交掩码或留空 = 这一格不改。
          </P>
          <P>
            发签门槛 <span class="mono">sign.streak_need</span> 可设
            {" "}{SIGN_STREAK_CHOICES.join(" / ")}（默认 {SIGN_STREAK_DEFAULT}）：V 连判几轮才发签。
            来源分「环境变量 / 设置文件 / 默认」，显示在格后小字里。环境变量压着设置文件时，
            改设置文件不生效 —— 页面上会明说"现在压着它的是环境变量"。
          </P>
          <P>
            M 的定时轮查间隔 <span class="mono">patrol.interval_min</span> 可设
            {" "}{PATROL_INTERVAL_CHOICES.join(" / ")} 分钟（默认 {PATROL_INTERVAL_DEFAULT}）：M 多久跑一次 <span class="mono">conductor.patrol</span>。
          </P>
          <P>
            Lean 开关（省钱的那一档）：形式化验证需安装 Lean 与 Mathlib，是本机最贵的一段，故设开关。
            关闭时全员不做形式化，论文仍可写到「逐行审阅过的证明，未经机器检查」档；缺省关闭（省钱）。
            <span class="mono">lean_enabled</span>（开关）与 <span class="mono">lean_ready</span>
            （本机是否装好）是各自独立的事实，见「本机」页。
          </P>
          <P>
            库表档案（退役 / 未启用）默认收在「本机」页最下面的「开发者 / 诊断」折叠区，默认收起 ——
            那是维护者读的登记面，不是这个工作区的读数。已退役的表（写侧一律拒、历史文件仍读得回）
            与「已登记、未启用」的表分开列；后者的 0 行是"没启用"，不是"全做完了"。
          </P>
        </Section>

        <Section spec="tristate">
          <ScrollTable
            label="三态"
            head={["读数", "它说的是什么", "计数栏"]}
            rows={[
              [
                <span class="mono">computed</span>,
                "已读出：源读到了。数字是真的，可以是 0（读到了，只是里面一行都没有）。",
                "真数字",
              ],
              [
                <span class="mono">not_applicable</span>,
                "不适用：这个工作区还没有那一族数据（还没写过）。合法初态，不是出错。",
                <span class="mono">null</span>,
              ],
              [
                <span class="mono">unreadable</span>,
                "未读出：源在盘上但读不出来（坏 JSON / 无权限 / 把目录当文件读）。",
                <span class="mono">null + 一句 reason</span>,
              ],
            ]}
          />
          <P>
            <b>「没读到」不等于「没有」</b>：页面把每一格的三态与 reason 原样摆出来，
            只有 computed 档的 0 才读成"没有"。名册那条端点另用一套字：
            <span class="mono">answer="ok"</span>（名册真读成了）/
            <span class="mono">answer="unknown"</span>（名册没读到 —— 目录不在、目录里一个名册文件都没有、
            目录读不出来、有一条读不出来，这些都算），此时 <span class="mono">count</span>
            一行都没读到时是 <span class="mono">null</span>、只读到一部分时是那一部分的真数字
            —— 不是 0。
          </P>
          <P>
            「在飞」面同理：它的 <span class="mono">answer</span> 只有「有」/「没有」/「没查成」这几种，
            读不出来时显"没查成"，不许显"没有"。
          </P>
          <P>
            另外两套词表各自独立，不许互相顶替：交付说明走
            <span class="mono">ok</span> / <span class="mono">missing</span> /
            <span class="mono">unknown</span>（「一趟详情」那一栏）；验收判据走
            <span class="mono">pass</span> / <span class="mono">fail</span> /
            <span class="mono">unknown</span>（第三档 = 没查成，不是通过 —— 不给
            <span class="mono">cap_usd</span> 时「在成本上限内」那一格就是它）。
          </P>
        </Section>

        <Section spec="reads">
          <P>
            <b>收件箱徽标</b>：写 <span class="mono">未读 N · 已读未 ack M</span>
            （没有未消条目时写「收件箱：没有未消的条目」；读不到时写「收件箱：未读到」）。
            <span class="mono">unread</span> 是还没被读进任何一步的（<span class="mono">queued</span> +
            <span class="mono">claimed</span>），<span class="mono">seen_not_acked</span> 是读了、
            缺的是那个 ack。点开节点另给这几格：未读 / 已读未 ack / 未消（<span class="mono">open_total</span>），
            外加「其中状态读不出来 N 条」（词表外的行单列，不并进前几格）。
          </P>
          <P>
            <b>板项与在飞不能混算</b>：板项行是 <span class="mono">kind</span> 非空、
            <span class="mono">item_state</span> 不是 <span class="mono">done</span> 的那些行；
            「在飞的活」看的是实例行（<span class="mono">kind</span> 为空、<span class="mono">status</span>
            是 <span class="mono">pending</span> / <span class="mono">running</span>）。
            状态报告那一栏的「在飞」只数实例行：不分开数会把「板上有十几条要消的项」写成「在飞十几」。
            这是「任务面」的「在飞」（一件活一行），不是名册卡那一格代理三态
            （在飞 / 待机 / 静默）—— 两者同名不同口径，别拿一个去核另一个：
            挂机（待机）的代理名下那件活仍然是 <span class="mono">running</span>。
          </P>
          <P>
            <b>待答两处同一个数</b>：首页会话概览那一列与「说一句」那张卡的副标题都写
            <span class="mono">（全局待答清单）</span>，取的是同一份清单
            （<span class="mono">/api/state</span> 的 <span class="mono">pending_questions</span>），
            不按当前选中的会话过滤 —— 别的会话在等人回答也是事实，而且 <span class="mono">qid</span>
            只在会话内唯一，所以每一条各自带着自己的会话号提交。
          </P>
          <P>
            <b>台账写入笔数 ≠ 事件文件行数</b>：首页那张台账卡写
            <span class="mono">台账写入 N 笔（其中 commit 标记 M 行）</span>。
            每提交一次事务写一行事件 + 一行 <span class="mono">op=commit</span> 的提交标记，
            所以 <span class="mono">N + M</span> 才是 <span class="mono">data/events.jsonl</span>
            的总行数；<span class="mono">N</span> 回答的是「写了多少笔」。读不成 JSON 的坏行按行计入
            <span class="mono">N</span>，并在下面那句说明里单独点名；台账文件不在盘上时这两处都是
            <span class="mono">unknown</span>（不是 0）。
          </P>
          <P>
            <b>两种「条数」不是一回事</b>：首页「会话概览」那一列逐字是
            <span class="mono">事件条数（会话）</span> —— 它数的是这一段会话自己的事件条数
            （<span class="mono">sessions/&lt;会话号&gt;.jsonl</span> 里的行数，
            <span class="mono">events_seen</span>），每段各从 0 起数，别的段不算；
            下面「台账」那张卡里的「台账写入 N 笔」数的是整个工作区的写入事务
            （<span class="mono">upserts</span>），commit 标记行另计。两者并排摆着、
            名字又只差一个字，很容易拿一个去核另一个 —— 于是 2026-10-23 起列名写成
            「事件条数（会话）」：它回答「这一段说了多少」，台账那一格回答「整个工作区
            落了多少笔」。两者不相等不是缺陷，是两把尺子。
          </P>
          <P>
            <b>进程面那一列是宿主进程的 pid</b>：「在飞」页进程面的列名逐字是
            <span class="mono">宿主进程 pid</span>，表头上方那句说明写的是同一件事 ——
            同一趟 run 里所有角色共用同一个宿主进程，所以多行会印出同一个号。
            要分辨「这一行是谁」看角色与会话号；绝对的 <span class="mono">task_id</span>
            在名册那张卡里。
          </P>
        </Section>

        <Section spec="exit">
          <ScrollTable
            label="退出码"
            head={["退出码", "含义", "什么时候"]}
            rows={EXITS.map((row) => [
              <span class="mono">{row.code}</span>,
              row.meaning,
              row.when,
            ])}
          />
          <P>
            口径只有一张表（<span class="mono">cli.EXIT_CODE_BY_STOP</span>）：没登记的
            <span class="mono">stop_reason</span> 一律归 1，不许归 0 —— 把"新增了一档而没人归类"
            读成"做完了"是最贵的一种错。<span class="mono">--rounds N</span> 那条多轮路径查同一张表，
            只多两种：轮数用完且最后一轮给了 final ⇒ 0，没给 ⇒ 5；续跑发现这一程已跑完 ⇒ 0。
          </P>
        </Section>

        <Section spec="commands">
          <P>
            <span class="mono">--root &lt;工作区&gt;</span> 是全局参数，须写在子命令之前
            （缺省为本仓库的产品根 agentflow/）。
          </P>
          <CodeBlocks rows={RUNS} />
        </Section>

        <Section spec="misreads">
          <ScrollTable
            label="常见误解"
            head={["容易读成", "页面上的事实"]}
            rows={MISREADS.map((row) => [row.wrong, row.right])}
          />
        </Section>

        <Section spec="report">
          <P>
            报错看这几处：错误动作页的桶（真错误 / 试错 / 状态读数 / 过程读数）；
            「在飞」的停机开关与用量；「产物」「证据链」每行的三态与理由；会话记录
            <span class="mono">sessions/&lt;会话号&gt;.jsonl</span> 里每一步的
            <span class="mono">problem</span> 与 <span class="mono">detail</span>。
          </P>
          <P>
            先看「错误动作」页：默认视图只列真错误与状态读数，试错与过程读数折在「另有 N 条…」里；
            读不到时那一栏只说「读不到」并给理由，不画一张 0 行的矩阵 —— 0 行会被读成"没有角色出错"。
          </P>
          <P>
            再看「本机」页：工具链、模型接线、设置与发签门槛、Lean 开关、网页操作历史都在那里；
            库表档案（退役 / 未启用）在它的「开发者 / 诊断」折叠区里。读不到某一格时，
            页面写的是「没查成 + 原因」，不是把这一格折成 0 或空。
          </P>
        </Section>

        <Section spec="glossary">
          <dl class="help-glossary">
            {TERMS.map((row) => (
              <>
                <dt key={`${row.term}-t`}>{row.term}</dt>
                <dd key={`${row.term}-d`}>{row.def}</dd>
              </>
            ))}
          </dl>
        </Section>
      </div>
    </div>
  );
}
