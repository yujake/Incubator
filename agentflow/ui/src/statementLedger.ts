/*
 * 命题台账的渲染口径（LEDGERUI，2026-11-20 业主四点现场）。
 *
 * 这里是页面那一层唯一的"哪一格上主表"与"那一格印什么词"的判据面：
 * 它不 import preact、不碰 DOM，所以 `tests/test_webui_ledger_columns.py` 能把
 * `ui/node_modules/typescript` 转出来的 ESM 直接喂给 node 真跑（与
 * `rosterTree.ts` 同一条路）。Evidence.tsx 只负责把这里给的列 id 摆成表。
 *
 * ## 列集按 origin / kind 决定（不是一套列全行通用）
 *
 * - `quote`（引文回验）只对"从文献摘来的、且不是概念行"出现：自产结果结构上
 *   没有逐字引文，概念 / 定义行也没有逐字摘录 —— 对它们摆一列"未查 / 不适用"
 *   只是占列位（业主原话：「引文这个状态在自产定理里肯定没有，不该作为展示格」）；
 * - `manuscript` / `vsign`（稿 / 稿上有无 V 签）只对自产结果出现 —— 文献命题
 *   没有"我们写的稿"这件事。
 *
 * 两类行混在一张表里时取并集（HTML 表没有"按行换列"这回事），不适用的那一格
 * 写「不适用（…）」，与"读不到"分开。
 *
 * ## 判读格优先、provenance 退到详情
 *
 * 主表前几列是判读格：档位（grade）/ 是否优化（optimized）/ 类别（kind）/
 * 出处（origin）/ 现行性（current）。谁写的（created_by → by_role）、台账编号、
 * 是哪篇文献、哪一页，都不占列 —— 由 `provenanceText()` 合成一句，页面挂在
 * 命题号的 tooltip 与「详情」那一格里。
 *
 * ## 现行性：active 是补集兜底名，不印
 *
 * `status=active` 是"没被取代、没被证否、没被放弃"的兜底档；十三行全是它时，
 * 那一列等于没有信息（业主原话：「都登记上了什么叫活跃」）。所以 active 行
 * 印 `—`；只有非 active 才印具体原因与所指编号（`已取代（被 …）` /
 * `已证否（反例 …）` / `已放弃（…）`）。词由后端按 lifecycle 三态与作废载荷
 * 算好（`current_word`），页面不另拼一份。
 */
import type { StatementRow } from "./types";

/** 主表能出现的那几格（顺序就是页面上的列序）。
 *
 * 2026-12-11（真机 my-research-2 的呈现缺陷）：五个位折成 `bits` 一列（单元格里
 * 五个紧凑徽标，逐位的 `data-bit-*` 仍在）；`nontriviality` 不再单独占列，与
 * `grade` 并进同一格；稿与 V 签并成 `manuscript` 一格（V 签本来就在那份稿上）。
 * 这样混排表最多 11 列（见 `ledgerColumns`），窄屏不再把表头压成竖排字。
 */
export type LedgerField =
  | "stmt_id"
  | "grade"
  | "optimized"
  | "kind"
  | "origin"
  | "current"
  | "label"
  | "bits"
  | "body"
  | "quote"
  | "manuscript";

/** 每一行都要有的判读格（与 origin / kind 无关）。 */
export const BASE_FIELDS: readonly LedgerField[] = [
  "stmt_id",
  "grade",
  "optimized",
  "kind",
  "origin",
  "current",
  "label",
  "bits",
  "body",
];

/** 这一行是从文献里摘来的吗。 */
export function isExternalLit(row: StatementRow): boolean {
  return row.origin === "external_lit";
}

/** 这一行是本台账自己的结果吗。 */
export function isOwnResult(row: StatementRow): boolean {
  return row.origin === "own_result";
}

/**
 * 主表列集：按这一批行的 origin / kind 算，不是一张固定的清单。
 *
 * 两处条件各有一个"为什么"：
 * - `quote` 要求"文献行 + 不是概念行"：概念行在盘上结构性地没有 `proof_text`
 *   （见 `schema.Statement` 的 docstring 与真机 000004 的读数），给它一列
 *   "不适用"只是噪声；
 * - `manuscript` / `vsign` 要求"自产行"：文献命题没有我们自己的稿。
 */
export function ledgerFields(rows: StatementRow[]): LedgerField[] {
  const fields: LedgerField[] = [...BASE_FIELDS];
  if (rows.some((r) => isExternalLit(r) && r.kind !== "concept")) {
    fields.push("quote");
  }
  if (rows.some(isOwnResult)) {
    fields.push("manuscript");
  }
  return fields;
}

/** 每一列的上屏名（与 `ledgerFields` 同一份顺序，页面不另抄一份字面量）。 */
export const LEDGER_TITLES: Record<LedgerField, string> = {
  stmt_id: "命题号",
  grade: "派生等级 / 非平凡度",
  optimized: "优化",
  kind: "类别",
  origin: "出处",
  current: "现行性",
  label: "标签",
  bits: "五位",
  body: "正文",
  quote: "引文回验",
  manuscript: "稿 / V 签",
};

/** 这一批行会渲染出来的列（`field` 对应页面列，`title` 是表头）。 */
export function ledgerColumns(rows: StatementRow[]): Array<{ field: LedgerField; title: string }> {
  return ledgerFields(rows).map((field) => ({ field, title: LEDGER_TITLES[field] }));
}

/** 现行性那一格：active 写 `—`（兜底名不印），其余用后端算好的那句话。 */
export function currentnessText(row: StatementRow): string {
  return row.current_word === "" ? "—" : row.current_word;
}

/** 档位那一格：现算读不到 ⇒ 「没查成」；算出来了但档位为空 ⇒ 「未判」。
 *
 * 2026-12-02 读数审计 R09：这一格显示的必须是五元位现算出来的等级（后端 `grade`），
 * 不是盘上 `evidence_kind` 那列旧值（2704 行里 238 行与现算不符）。
 * `grade_checked === false` 只可能是现算那一步失败 —— 它与「未判」（算出来了但为空）
 * 是两件事，不许折成同一个词。
 */
export function gradeText(row: StatementRow): string {
  if (!row.grade_checked) {
    return "没查成";
  }
  return row.grade_label === "" ? "未判" : row.grade_label;
}

/** 等级那一格的短词（格内只印这一档；全称与解释在 :func:`gradeNontrivialityTitle`）。
 *
 * 为什么不直接印 `grade_label`：后端的全称里带着解释（`不适用（概念行不参与等级）`、
 * `未判（等级算不出来）`），一格塞两句话会把整列撑宽。短词仍是同一个档位，
 * 不是把三态词换成空串：`没查成` / `未判` / `错误` 各自还在。
 */
const GRADE_CELL_WORDS: Record<string, string> = {
  theorem: "定理",
  pre_theorem: "预备定理",
  strong_conjecture: "强猜想",
  conjecture: "猜想",
  "错误": "错误",
  unjudged: "未判",
};

/** 这一行是不是概念行（不参与等级链的那一档）。 */
export function isConceptGrade(row: StatementRow): boolean {
  return row.kind === "concept" || row.grade === "not_applicable";
}

/** 等级那一格的短词：概念行写 `—`（与后面的「概念行」拼成 `—（概念行）`）。 */
export function gradeCellLabel(row: StatementRow): string {
  if (!row.grade_checked) {
    return "没查成";
  }
  if (isConceptGrade(row)) {
    return "—";
  }
  return GRADE_CELL_WORDS[row.grade] ?? (row.grade_label === "" ? "未判" : row.grade_label);
}

/** 非平凡度那一格的三词（`T0`…`T4` / `不适用` / `未判`），与 `Nontriviality.tierWord`
 * 同一份兜底；这里不 import 那个组件（它带 JSX，纯函数要能在 node 里直接跑）。 */
export function tierCellWord(row: StatementRow): string {
  if (row.nontriviality_word !== "") {
    return row.nontriviality_word;
  }
  return row.nontriviality_label === "" ? "未判" : row.nontriviality_label;
}

/** 等级与非平凡度并在一格时的格内文本（≤ 12 字；全称与两轴解释在悬停里）。
 *
 * 形态：
 * - 概念行 ⇒ `—（概念行）`（等级不参与，非平凡度也结构上不成立）；
 * - 有等级 ⇒ `定理 / T2`（短词 + 档位；两轴仍是两个读数）；
 * - 现算失败 / 还没判 ⇒ `没查成` / `未判`（三态词不许折成空串）。
 *
 * 解释不在这里展开：`不适用（概念行不参与等级）` 这类全称由
 * :func:`gradeNontrivialityTitle` 放进 `title`。判据
 * `tests/test_webui_ledger_columns.py` 量这一格的字符数，并把解释搬回格内当作反真空。
 */
export function gradeCellText(row: StatementRow): string {
  if (!row.grade_checked) {
    return "没查成";
  }
  if (isConceptGrade(row)) {
    return "—（概念行）";
  }
  const grade = gradeCellLabel(row);
  const tier = tierCellWord(row);
  if (grade === "未判" && tier === "未判") {
    return "未判";
  }
  return `${grade} / ${tier}`;
}

/**
 * 类别那一格：盘上的 `kind` 与读侧投影并列（KINDREAD，2026-11-20）。
 *
 * 历史行是在写侧判据落地之前入库的（真机 lp-ball-13 的 6 行文献定理写着
 * `conjecture`）。读侧只现算一个并列值、不改盘 —— 所以这一格必须把两个词都印出来：
 * 原值在前、投影在后，差异用箭头与「读侧投影」标出。投影与盘上相同（绝大多数行）
 * 时不画箭头、也不加注，免得让每一行都看起来被改过。
 *
 * 不许把 `kind_projected` 单独印出来：那等于拿投影冒充原值，读者再也看不出
 * "盘上还写着旧词"这件事。后端两格都在（`kind` / `kind_projected`），这一格只负责
 * 把差异显示出来。
 */
export function kindText(row: StatementRow): string {
  const disk = row.kind === "" ? "unknown" : row.kind;
  if (!row.kind_projection_changed) {
    return disk;
  }
  return `${disk} → ${row.kind_projected === "" ? "unknown" : row.kind_projected}（读侧投影）`;
}

/** 出处那一格：两个受控词译成人话，词表外的原样印（不折成"文献"）。 */
export function originText(row: StatementRow): string {
  if (row.origin === "external_lit") {
    return "文献";
  }
  if (row.origin === "own_result") {
    return "自产";
  }
  return row.origin === "" ? "unknown" : row.origin;
}

/** 「有没有稿」那一格（只对自产行有意义）。
 *
 * 2026-12-12：括号里的解释移到悬停（`manuscriptVsignTitle`），格内只留三态词。
 * `不适用` / `无稿` 都是三态词，不折成空串；`有稿（路径）` / `稿没落盘（路径）`
 * 里的路径是读数，留在格内。
 */
export function manuscriptText(row: StatementRow): string {
  if (row.manuscript_state === "found") {
    return `有稿（${row.manuscript_path}）`;
  }
  if (row.manuscript_state === "missing") {
    return `稿没落盘（${row.manuscript_path}）`;
  }
  if (row.manuscript_state === "none") {
    return "无稿";
  }
  if (row.manuscript_state === "unknown") {
    return "稿读数没查成";
  }
  return "不适用";
}

/** 「稿上有无 V 签」那一格（只对自产行有意义）。
 *
 * 与 `manuscriptText` 同一档处置：解释进悬停，格内只留三态词；
 * `V 已签（说明）` 里的说明是读数，留在格内。
 */
export function vsignText(row: StatementRow): string {
  if (row.vsign_state === "signed") {
    return row.vsign_detail === "" ? "V 已签" : `V 已签（${row.vsign_detail}）`;
  }
  if (row.vsign_state === "unsigned") {
    return "无 V 签";
  }
  if (row.vsign_state === "unknown") {
    return "签表没查成";
  }
  return "不适用";
}

/** 页区间：盘上是 `{start,end}`，老行可能是字符串；读不出来就不写这一截。 */
function pageText(row: StatementRow): string {
  const raw: unknown = row.page_range;
  if (typeof raw === "string") {
    return raw === "" ? "" : ` · ${raw}`;
  }
  if (raw !== null && typeof raw === "object") {
    const got = raw as Record<string, unknown>;
    const start = got["start"];
    const end = got["end"];
    if (typeof start === "number" && typeof end === "number") {
      return ` p${start}–${end}`;
    }
  }
  return "";
}

/** 出处那一行的细节（详情，不上主表）。 */
function originDetail(row: StatementRow): string {
  if (row.origin === "external_lit") {
    const lit = row.source_lit_id === "" ? "（没记文献号）" : row.source_lit_id;
    return `文献 ${lit}${pageText(row)}`;
  }
  if (row.origin === "own_result") {
    return "自产（本台账自己的结果）";
  }
  return row.origin === "" ? "unknown" : row.origin;
}

/**
 * provenance 那一段（详情 / tooltip 的唯一文本）：谁写的、台账编号、收录时间、出处。
 *
 * 为什么是一整句而不是几列：这几格回答的是"这一行从哪来"，不是"这一条命命题
 * 判成什么" —— 它们与 grade / optimized 抢列位时，读的人先看到的是"B 秘书写的"，
 * 而不是"还没判"。合成一句挂在命题号上，要找的人点一下就有。
 */
export function provenanceText(row: StatementRow): string {
  const who = row.by_role === "" ? "—（盘上没记）" : row.by_role;
  const source = row.by_role_source === "" ? "（来源没记）" : `（来源 ${row.by_role_source}）`;
  const task = row.by_task_id === "" ? "—（台账里查不到这一行的任务号）" : row.by_task_id;
  const at = row.created_at === "" ? "unknown" : row.created_at;
  return [
    `写它的实例：${who}${source}`,
    `台账编号：${task}`,
    `收录：${at}`,
    `出处：${originDetail(row)}`,
  ].join(" · ");
}

// ============================================================== 五位（折成一列）
/** 五位的位名（后端 `evidencebits.BIT_NAMES` 的同一组词，页面只用来写悬停全称）。 */
export type BitKey = "numeric" | "proof" | "reviewed" | "formal" | "audited";

/** 一格里一个位的读数：`attr` 是 `data-bit-*` 的名字，`state` 是逐位保留的原始读数。 */
export interface BitBadge {
  key: BitKey;
  attr: string;
  label: string;
  state: string;
  tone: string;
  title: string;
}

const BIT_FULL: Record<BitKey, string> = {
  numeric: "第 1 位 numeric（数值实验）",
  proof: "第 2 位 proof（有证明）",
  reviewed: "第 3 位 reviewed（按证明逐条签）",
  formal: "第 4 位 formal（按路径逐条验）",
  audited: "第 5 位 audited（正式审查）",
};

/** 逐位 `data-*` 的名字（判据与排障按位取；写成字面量，页面渲染时不会拼错）。 */
const BIT_ATTRS: Record<BitKey, string> = {
  numeric: "data-bit-numeric",
  proof: "data-bit-proof",
  reviewed: "data-bit-reviewed",
  formal: "data-bit-formal",
  audited: "data-bit-audited",
};

/** 每一档状态在页面上的意思（悬停里逐位都给这一句，不另编一套词）。 */
const BIT_STATE_NOTE =
  "状态词：verified（已做）/ failed（没通过）/ na（不适用）/ pending（未做）/" +
  "unknown（空串：这一位没读出来，不当成 pending）";

const BIT_TONES: Record<string, string> = {
  verified: "bit-pass",
  failed: "bit-fail",
  na: "bit-na",
  pending: "bit-pending",
};

/** 状态到徽标样式（认不出的 token 走 bit-unknown，不冒充 pending / verified）。 */
function bitTone(state: string): string {
  return BIT_TONES[state] ?? "bit-unknown";
}

/** 这一位的原始读法（空串仍是空串：data-* 保留读数，不在属性里折成 pending）。 */
function bitStateWord(state: string): string {
  return state === "" ? "unknown（这一位没读出来）" : state;
}

/** 第 1 / 2 / 5 位：一个短词。 */
function scalarBadge(key: BitKey, prefix: string, state: string): BitBadge {
  return {
    key,
    attr: BIT_ATTRS[key],
    label: `${prefix}:${state === "" ? "unknown" : state}`,
    state,
    tone: bitTone(state),
    title: `${BIT_FULL[key]}：${bitStateWord(state)}。${BIT_STATE_NOTE}`,
  };
}

/** 第 3 位：按证明逐条签；没有逐条记录才退回汇总位（明说"说不出是哪一份"）。 */
function reviewedBadge(row: StatementRow): BitBadge {
  if (row.reviewed_paths.length === 0) {
    return {
      key: "reviewed",
      attr: BIT_ATTRS.reviewed,
      label: `R:${row.bit_reviewed === "" ? "unknown" : row.bit_reviewed}`,
      state: row.bit_reviewed,
      tone: bitTone(row.bit_reviewed),
      title:
        `${BIT_FULL.reviewed}：汇总位 ${bitStateWord(row.bit_reviewed)}` +
        `（这一条没有逐证明的签名记录，说不出是哪一份签的）。${BIT_STATE_NOTE}`,
    };
  }
  const signed = row.reviewed_paths.filter((p) => p.reviewed).length;
  const detail = row.reviewed_paths
    .map((p) => `#p${p.proof_no} ${p.reviewed ? "已签" : "未签"}`)
    .join(" ｜ ");
  return {
    key: "reviewed",
    attr: BIT_ATTRS.reviewed,
    label: `R:${signed}/${row.reviewed_paths.length}签`,
    state: row.reviewed_paths
      .map((p) => `p${p.proof_no}:${p.reviewed ? "已签" : "未签"}`)
      .join(";"),
    tone: signed === row.reviewed_paths.length ? "bit-pass" : "bit-pending",
    title:
      `${BIT_FULL.reviewed}：${detail}。一份证明一格，任一份签过即算过；` +
      `签的是不是现在这一份正文，看「证明级」那一卡的证明一致。${BIT_STATE_NOTE}`,
  };
}

/** 第 4 位：按路径逐条验（二维读数，一条路径一个词）。 */
function formalBadge(row: StatementRow): BitBadge {
  if (row.formal_paths.length === 0) {
    return {
      key: "formal",
      attr: BIT_ATTRS.formal,
      label: "F:—",
      state: "",
      tone: "bit-na",
      title:
        `${BIT_FULL.formal}：这一条还没有形式化的路径读数（不适用，不是 pending）。` +
        BIT_STATE_NOTE,
    };
  }
  const passed = row.formal_paths.filter((p) => p.state === "verified").length;
  const failed = row.formal_paths.filter((p) => p.state === "failed").length;
  const detail = row.formal_paths.map((p) => `路径${p.proof_no} ${p.state}`).join(" ｜ ");
  return {
    key: "formal",
    attr: BIT_ATTRS.formal,
    label: `F:${passed}/${row.formal_paths.length}过`,
    state: row.formal_paths.map((p) => `p${p.proof_no}:${p.state}`).join(";"),
    tone: passed === row.formal_paths.length ? "bit-pass" : failed > 0 ? "bit-fail" : "bit-pending",
    title:
      `${BIT_FULL.formal}：${detail}。任一路径通过即算过，验的是哪一条逐条可读。` +
      BIT_STATE_NOTE,
  };
}

/** 五位的紧凑徽标（按位序；每一位带自己的 `data-bit-*` 与悬停全称）。 */
export function fiveBitBadges(row: StatementRow): BitBadge[] {
  return [
    scalarBadge("numeric", "N", row.bit_numeric),
    scalarBadge("proof", "P", row.bit_proof),
    reviewedBadge(row),
    formalBadge(row),
    scalarBadge("audited", "A", row.bit_audited),
  ];
}

// ============================================================== 合并格与正文
/** 派生等级与非平凡度并在一格时的悬停：明说两根轴不是同一个数。 */
export function gradeNontrivialityTitle(row: StatementRow): string {
  const tier =
    row.nontriviality_word === ""
      ? row.nontriviality_label === ""
        ? "未判"
        : row.nontriviality_label
      : row.nontriviality_word;
  const meaning = row.nontriviality_meaning === "" ? "" : `（${row.nontriviality_meaning}）`;
  return (
    `派生等级：${gradeText(row)} —— 由五位现算。` +
    `非平凡度：${tier}${meaning} —— 由秘书按 T0–T4 判。` +
    "两者是两根不同的轴，不是同一个数：等级说的是证据强度，非平凡度说的是这条结果有多不平凡。"
  );
}

/** 正文短版优先、缺席退回全文（与页面那一格逐字一致）。
 *
 * 2026-12-12：两处都空时格内只写「未写正文」，解释进悬停（`bodyTooltip`）。
 */
export function bodyText(row: StatementRow): string {
  if (row.statement_text !== "") {
    return row.statement_text;
  }
  if (row.statement_full !== "") {
    return row.statement_full;
  }
  return "未写正文";
}

/** 正文的悬停全文：有全文给全文，并说明摘要档是否把全文截断。 */
export function bodyTooltip(row: StatementRow): string {
  const cut = row.statement_full_truncated
    ? "（摘要档把全文截断了：点这张卡上面的「取全部」看整段）"
    : "";
  if (row.statement_text === "" && row.statement_full === "") {
    return `这一行没写正文（statement_text / statement_full 都是空串）${cut}`;
  }
  if (row.statement_text === "" && row.statement_full !== "") {
    return `短版没写；这里是含假设的全文：\n${row.statement_full}${cut}`;
  }
  if (row.statement_full !== "" && row.statement_full !== row.statement_text) {
    const short = row.statement_text === "" ? "（短版没写）" : row.statement_text;
    return `短版：${short}\n全文：${row.statement_full}${cut}`;
  }
  return `${bodyText(row)}${cut}`;
}

/** 稿与 V 签并成一列时的悬停（两格读数各自保留，不折成一句"有稿"）。
 *
 * 2026-12-12：两格在 `manuscriptText` / `vsignText` 里只印三态词，这里把
 * 「这一档为什么不适用 / 为什么没记」补回来 —— 格内不塞解释，悬停仍读得到。
 */
export function manuscriptVsignTitle(row: StatementRow): string {
  const docWhy = row.manuscript_state === "none"
    ? "（台账没记稿路径）"
    : row.manuscript_state !== "found" && row.manuscript_state !== "missing"
      && row.manuscript_state !== "unknown"
      ? "（文献命题没有自产稿）"
      : "";
  const signWhy = row.vsign_state === "signed" || row.vsign_state === "unsigned"
    || row.vsign_state === "unknown"
    ? ""
    : "（文献命题没有自产稿）";
  return `稿：${manuscriptText(row)}${docWhy} · V 签：${vsignText(row)}${signWhy}`;
}
