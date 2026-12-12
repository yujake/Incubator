/*
 * 证据链（`draft/74 §3.3` 逐行落）。
 *
 * 输入：十一栏各一条 `api.getEvidenceColumn(table)`（`GET /api/evidence?table=<栏>`）
 * → `EvidenceColumnView`（B 线的 `readers.evidence_column`）。改前是一条
 * `api.getEvidence()` 把整面一次取回；真机 `my-research-2` 上那一条要 4.3–5.1 s，
 * 页面等 15 s 拿不到就整面「未读出」。现在页面先画十一张骨架，谁先回来谁先上屏，
 * 单栏失败只坏那一栏（`ColumnShell`）。整面那一条端点仍在（兼容面），页面不再用它。
 * SSE：`state`。
 *
 * 七栏各自带一个 `<栏>_tri`（B 线的口径：整面一个词会吞掉"哪一栏没读成"），
 * 所以这里每一栏都渲染自己那个三态，不拿整面的词顶替：
 *
 * 1. 命题台账 `statements`（真机 0 行 ⇒ 空态写"0 条"，那是"读到了，里面是 0 行"）；
 * 2. 猜想与反例 `conjectures`（`status=refuted` 时要显 `experiment_ids` 与
 *    `counterexample_experiment_id`）；
 * 3. 实验 `experiments`；
 * 4. H 审校发现 `review_findings`（V 的证明级审阅报告是另一本账，见 6）；
 * 5. 引文回验：`relations` 的 `quote_state` 五档（逐字 / 语义 / 不一致 / 未查 /
 *    没有可复核的区间）—— 不是"通过"的那几档必须把 `quote_reason` 一起显出来，
 *    否则读的人不知道为什么；
 * 6. 证明级 `verifications`（裁定 K2：盘上无真机样本 ⇒ 夹具造一行；页面标明）；
 * 7. 秘书决策 `secretary`。
 *
 * ## 每一栏各说各的
 *
 * - sha 原文一律不上屏：证明那一栏只印"一致 / 不一致 / unknown（没得比）"
 *   （比的是 V 签的那一份 vs 命题现在这一份，见那一栏的副标题）；
 * - 命题多两格：非平凡度（`T0`–`T4` 或"未判"）与形式化第 4 位的逐路径读数
 *   （`{证明号: 状态}` 是二维的，折成一条汇总就等于让 `#p2` 借 `#p1` 的光）；
 * - reviewed 按证明逐条显示：逐份证明的号与"签没签"在命题台账那一栏
 *   （`reviewed_paths`）；验证台账那一栏按验证号 / 命题号读，与 `VerificationRow` 现值对齐。
 *
 * ## 列集按 origin / kind 分（2026-11-20，业主 lp-ball-13 现场）
 *
 * 命题台账不再是一套列全行通用（判据见 `tests/test_webui_ledger_columns.py`，
 * 列 id 与条件在 `statementLedger.ts`）：
 * - 判读格优先：档位 / 是否优化 / 类别 / 出处 / 现行性排在最前；
 * - 引文回验只对文献行（且不是概念行）出现，理由进 tooltip；自产行不摆这一列；
 * - 自产结果多两列「稿 / V 签」（文献命题写「不适用」）；
 * - provenance（谁写的、台账编号、哪篇文献哪一页）不占列：挂在命题号的 tooltip
 *   与「详情」里；
 * - 现行性列：active 是补集兜底名，写 `—`；只有被取代 / 被证否 / 被放弃时才写
 *   具体原因与所指编号。
 *
 * ## 五元位与「优化」（2026-12-11 收窄）
 *
 * - 五个位折成一列「五位」：单元格里五个紧凑徽标（`N:pending P:pending R:…`），
 *   悬停逐位给全称与状态说明；每一位的 `data-bit-*`（numeric / proof / reviewed /
 *   formal / audited）仍在，判据与排障按位取得到读数；
 * - 第 3 位与第 4 位仍是二维的：徽标里给签了几份 / 过了几条，悬停给逐证明 / 逐路径；
 * - 命题台账补一列「优化」，读后端逐份的 `optimized_paths`
 *   （`[{proof_no, state}]`，三态由 `evidencebits.optimized_state` 给）；
 * - 三档词逐字是「已优化 / 未优化 / 未记录」：缺格（`not_recorded`）不许折成
 *   「未优化」—— 那一格在存量行上根本不存在，折平会让整库一次全变「未优化」；
 * - 一行证明一格（`#p1 已优化 ｜ #p2 未优化`），`#p2` 不借 `#p1` 的光；
 *   这一条没有逐证明记录时写「未记录（…说不出是哪一份）」，不写「未优化」；
 * - 实验表补「报告」一列：`out/experiments/<号>/exhaustion.md`（②③ 的唯一落点）。
 *   链接指向产物页那张实验落点卡（报告不在 web 服务的静态路由下，直接链文件是死链），
 *   没有报告写「无」而不是留空。
 *
 * ## 台账身份列（2026-12-10）
 *
 * 稿件台账 / 实验 / 验证台账三张表各补一列「绝对编码（身份）」：印的是实例级绝对编码
 * （名册项出生号），不是任务号、不是展示名。四档由后端一处折成上屏词
 * （`readers._code_cell_fields`：有码印码 / 老行「未记（老行）」/「未记（这一档没记）」/
 * 「读不到（原因）」），页面只照印 —— 判"盘上有没有这一格"要读原始行，而页面只拿到
 * 读模型（老行已被补过空串）。三档都不折成空串。
 */
import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";

import { ApiError, REQUEST_TIMEOUT_MS, api, whyOf } from "../api";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { CellText } from "../components/CellText";
import { Consistency } from "../components/Consistency";
import { FiveBits } from "../components/FiveBits";
import { formatUsd } from "../components/Money";
import { PagedTable } from "../components/PagedTable";
import { blank, cell, IdentityCell } from "../components/Table";
import type { Column } from "../components/Table";
import { TriState, isUnreadable } from "../components/TriState";
import { COLUMN_KEYS, COLUMN_PAGE_ROWS, columnTri, SUMMARY_ROWS, useEvidenceColumns }
  from "../evidenceColumns";
import type { ColumnFlag, ColumnKey, ColumnPage, ColumnRequest } from "../evidenceColumns";
import { signerColumn } from "../evidenceSigner";
import { useLive } from "../live";
import {
  bodyText,
  bodyTooltip,
  currentnessText,
  fiveBitBadges,
  gradeCellText,
  gradeNontrivialityTitle,
  gradeText,
  kindText,
  ledgerColumns,
  manuscriptText,
  manuscriptVsignTitle,
  originText,
  provenanceText,
  vsignText,
} from "../statementLedger";
import type { LedgerField } from "../statementLedger";
import type {
  EvidenceBucketView,
  EvidenceColumnView,
  EvidenceView,
  ExperimentRow,
  RelationRow,
  StatementRow,
  Tri,
} from "../types";

/** 单栏取数：摘要档与全量档各走各的查询参数（两次点击、两种档，不混）。
 *
 * 两根轴都在 `req` 里：`full` 是字段档，`offset` / `limit` 是行窗。全字段档一页
 * `COLUMN_PAGE_ROWS` 行（后端同一个页大小），摘要档是首屏 `SUMMARY_ROWS` 行 ——
 * 「取全部」不再一次要整表（那会把重栏打过 8 s 时限，见 `evidenceColumns.ts`）。
 */
function fetchEvidenceColumn(
  key: ColumnKey,
  req: ColumnRequest,
): Promise<EvidenceColumnView> {
  return api.getEvidenceColumn(
    key,
    req.full
      ? { full: true, limit: req.limit, offset: req.offset }
      : { summary: true, limit: req.limit, offset: req.offset },
  );
}

/** 单栏取数失败的那一句（超时与别的失败分开说，且都不折成「没有数据」）。 */
function columnProblem(exc: unknown): string {
  if (exc instanceof ApiError && exc.kind === "timeout") {
    return `这一栏没查成（耗时 > ${Math.round(REQUEST_TIMEOUT_MS / 1000)} 秒）` +
      ` —— 其余栏照常出；这不是「没有数据」`;
  }
  return whyOf(exc);
}

/** 这一栏**真实**有多少行（AUDIT F12 的分页读数：`rows_total[栏]`；全量档与数组等长）。 */
function totalOf(ev: EvidenceView, key: string, shown: number): number {
  const raw = ev.rows_total[key];
  return typeof raw === "number" ? raw : shown;
}

/** 卡片抬头那句「几行 / 共几行」：没读出时写「未读出」，不印 0。
 *
 * 为什么需要它（真机截图：整面 11/11 已回、命题台账那栏 `未读出`，抬头却印着
 * 「0 条 · 共 0 条」）：`rows_total` 在"连一共多少行都没读到"时是 `null`，而
 * 兜底成 0 就把「没查成」读成了「读到了、里面是空的」。这一格只改抬头那句话，
 * 三态与行一个都不动。
 */
function countLine(ev: EvidenceView, key: ColumnKey, unit: string, withTotal: boolean): string {
  const shown = (ev[key] as unknown as unknown[]).length;
  if (isUnreadable(columnTri(ev, key))) {
    return `未读出（不是 0 ${unit}）`;
  }
  const total = totalOf(ev, key, shown);
  return withTotal ? `${shown} ${unit} · 共 ${total} ${unit}` : `${shown} ${unit}`;
}

/** 一栏的分页读数与「加载更多」：已取多少 / 共多少 / 下一页；页错只写在这一栏里。
 *
 * 摘要档不给「加载更多」：那一档的出口是上面那张卡里的「取全部」（换成全字段档，
 * 每页 `COLUMN_PAGE_ROWS` 行）。全字段档每栏一页一次点击，起点由服务端回的
 * `rows_offset + rows.length` 推 —— 页面不自己数行。
 */
function ColumnPaging(props: {
  columnKey: ColumnKey;
  full: boolean;
  page: ColumnPage;
  shown: number;
  onLoadMore: (key: ColumnKey) => void;
}) {
  const total = props.page.total;
  if (!props.full) {
    if (total === null || total <= props.shown) {
      return null;
    }
    return (
      <div class="readings tri-reason">
        这一栏共 {total} 行，首屏只画了前 {props.shown} 行（摘要档）—— 点这张卡上面的
        「取全部」拉整表（全字段档每页 {COLUMN_PAGE_ROWS} 行，一页一页取）。
      </div>
    );
  }
  return (
    <div class="readings" data-column-page={props.columnKey}>
      <span
        data-rows-shown={String(props.shown)}
        data-rows-total={total === null ? "" : String(total)}
      >
        {total === null
          ? `已取 ${props.shown} 行（这一栏的真实总行数还没读到）`
          : `已取 ${props.shown} / 共 ${total} 行`}
      </span>{" "}
      {props.page.hasMore ? (
        <button
          class="btn"
          type="button"
          disabled={props.page.loading}
          data-column-more={props.columnKey}
          data-loading={props.page.loading ? "1" : "0"}
          onClick={() => props.onLoadMore(props.columnKey)}
        >
          {props.page.loading ? "正在取下一页…" : `加载更多（每页 ${COLUMN_PAGE_ROWS} 行）`}
        </button>
      ) : (
        <span class="tri-reason">{total === null ? "" : "这一栏取完了。"}</span>
      )}
      {props.page.problem === "" ? null : (
        <div class="tri-reason" data-page-problem={props.columnKey}>
          {props.page.problem}（已取的 {props.shown} 行仍在上屏）
        </div>
      )}
    </div>
  );
}

// ============================================================== 分栏与骨架
// 2026-12-11（真机 `my-research-2` 的「证据面 未读出」）：改前这一页只发一条
// `/api/evidence`，后端在一次请求里把十一栏全算完（实测 4.3–5.1 s）。页面等 15 s
// 拿不到就整面判「未读出」—— 一栏慢，十一栏全没。
//
// 现在的加载形状：
// 1. 页面**先渲染十一张骨架**（每栏一句「正在读这一栏……」），不等任何一栏；
// 2. 十一栏各发一条 `GET /api/evidence?table=<栏>`，谁先回来谁先上屏；
// 3. 某一条失败/超时**只**把那一栏写成「这一栏没查成（耗时 > N 秒）」，其余栏照常；
// 4. 后端对单栏另有 8 s 时限（`readers.EVIDENCE_COLUMN_TIMEOUT_SEC`），所以前端这条
//    15 s 的 `ApiError.kind === "timeout"` 是第二道保险，不是常态。
//
// 重取策略见 `evidenceColumns.ts`：只有首次挂载与显式刷新各取一轮；live 帧只记
// 「盘上变了」，不清屏、不重取。取数形状与策略住在那个模块里，页面只消费读数。
//
/** 一栏的卡片外壳：先把骨架/「没查成」画出来，再轮到这一栏的正文。 */
function ColumnShell(props: {
  title: string;
  subtitle: string;
  keyName: string;
  tri: Tri;
  state: ColumnFlag;
  children?: ComponentChildren;
}) {
  if (props.state.pending) {
    return (
      <Card
        title={props.title}
        subtitle={props.subtitle}
        right={
          <span class="tri">
            <Badge kind="badge-unknown" text={`${props.keyName}：正在读…`} />
          </span>
        }
      >
        <div class="readings">正在读这一栏……（骨架已出；这一栏还没回来，其余栏照常）</div>
      </Card>
    );
  }
  if (props.state.problem !== "") {
    return (
      <Card
        title={props.title}
        subtitle={props.subtitle}
        tone="problem"
        right={<TriState tri="unreadable" label={props.keyName} reason={props.state.problem} />}
      >
        <span class="empty">{props.state.problem}（其余栏照常出，不是「证据面未读出」）</span>
      </Card>
    );
  }
  return (
    <Card
      title={props.title}
      subtitle={props.subtitle}
      tone={isUnreadable(props.tri) ? "problem" : "plain"}
      right={<TriState tri={props.tri} label={props.keyName} />}
    >
      {props.children}
    </Card>
  );
}

/** 状态那一格：人话（`status_word`）上屏，原始 token 进 tooltip；命题面另报三态。
 *
 * 为什么不再直接印 `status`：真机上这一列是 `refuted` / `supported_not_proved` /
 * `voided` / `needs_evidence` 这些原始 token 并排（`draft/187` P1-4）—— 读的人得自己
 * 翻译，而 `supported_not_proved` 与 `refuted` 在屏幕上长得一样"都是英文"。
 *
 * 三态只在命题面上有（`lifecycle.state_of_statement`，唯一入口）：
 * `lifecycle_checked === false` ⇒ 这一格判不了（`unknown`），**不折成"活跃"**；
 * 其余几张表没有 lifecycle 入口，`lifecycle_state` 是空串 —— 那不是"判成活跃"。
 */
export function statusCell(r: {
  status: string;
  status_word?: string;
  lifecycle_state?: string;
  lifecycle_checked?: boolean | null;
}) {
  const word = (r.status_word ?? "") === "" ? cell(r.status) : (r.status_word as string);
  const tip = `盘上的原始 status=${r.status === "" ? "（空串）" : r.status}`;
  if (r.lifecycle_checked === false) {
    return (
      <span
        class="tri-reason"
        title={`${tip} · 三态判不了：status 不在词表里，不折成活跃`}
      >
        {word}（判不了）
      </span>
    );
  }
  return (
    <span class="mono" title={tip}>
      {word}
    </span>
  );
}

/** 引文状态的五档（后端 `evidencebits.QUOTE_STATES`；词表外的值原样印，不折成"通过"）。 */
const QUOTE_WORDS: Record<string, { text: string; kind: string }> = {
  verbatim: { text: "逐字通过", kind: "badge-pass" },
  semantic: { text: "语义通过", kind: "badge-pass" },
  mismatch: { text: "不一致", kind: "badge-fail" },
  unchecked: { text: "未查", kind: "badge-na" },
  no_evidence: { text: "没有可复核的区间", kind: "badge-unknown" },
};

/** 「优化」那一格的三档词（后端 `evidencebits.OPTIMIZED_STATES`：true / false / not_recorded）。
 *
 * 后端给 token、词只在这一处映射（与 `QUOTE_WORDS` 同一条纪律）。
 * `not_recorded` 的页面词逐字是「未记录」而不是「未优化」：缺格（存量行还没有这一格）
 * 与"这一份确实还没洗"是两件事 —— 折平会让整库一次全变「未优化」，读的人会去洗
 * 3000+ 条本来没欠账的证明。
 */
const OPTIMIZED_WORDS: Record<string, string> = {
  true: "已优化",
  false: "未优化",
  not_recorded: "未记录",
};

/** 「优化」那一格：按证明逐份（`#p1 已优化 ｜ #p2 未优化`），与第 3 位并排。
 *
 * 这一条没有逐证明记录时（连证明号都读不出来）写「未记录（说不出是哪一份）」：
 * 那是"没有这一格"，不是"没优化"—— 页面不替它编一个「未优化」。
 */
function optimizedCell(r: StatementRow) {
  if (r.optimized_paths.length === 0) {
    // 2026-12-02 读数审计：这一格此前在每一行上印一整句 46 字的说明（真机 10 行 ⇒
    // 同一句话上屏 10 次）。说明移到 `title`（悬浮仍读得到），格子里只留那个词 ——
    // "未记录"仍然是"未记录"，没有被折成"未优化"。
    return (
      <span
        class="tri-reason"
        title="未记录（这一条没有逐证明的记录，说不出是哪一份 —— 与「未优化」是不同的事）"
      >
        未记录
      </span>
    );
  }
  return (
    <span
      class="mono"
      title="是否优化是按证明记的：一份证明一格（已优化 / 未优化 / 未记录）；未记录 = 这一行还没有那一格，不是未优化"
    >
      {r.optimized_paths
        .map((p) => `#p${p.proof_no} ${OPTIMIZED_WORDS[p.state] ?? p.state}`)
        .join(" ｜ ")}
    </span>
  );
}

/** 「报告」那一格指向产物页那张实验落点卡（`Artifacts.tsx` 给那张卡挂了这个 id）。
 *
 * 为什么不直接链到文件：web 服务只发 `/static/` 与页面（`routes.ROUTES`），
 * 仓库相对路径当 `href` 点下去只会回到应用 —— 那是死链。链接指向"这一处在盘上
 * 有没有、多大"那张卡，链接文字仍是业主点名的那份报告的仓库相对路径。
 */
const REPORT_SPOT_HREF = "/artifacts#experiment-spots";

/** 实验表的「报告」那一格：`out/experiments/<号>/exhaustion.md`（②③ 的唯一落点）。
 *
 * 三档各说各的：有 ⇒ 链接；没有 ⇒ 写「无」（不是空白）；读不出来 ⇒ 写"没查成"
 * （不许把"没读到"与"没有报告"折成同一个「无」）。
 */
/** 实验表的「代码一致」那一格：四档（一致 / 已撤销 / 不一致 / unknown）。
 *
 * 第四档「已撤销」不是红 —— 它说的是"这件事已经处置过：老登记作废、新登记接上"，
 * 而「不一致」说的是"脚本改过却没重新登记"，是异常。折平之后读者看见一片红，
 * 分不清哪一条要动手。「已撤销」还要印出从哪一份换到哪一份（两个 sha 前 16 位与
 * 撤销理由）—— 只写「已撤销」三个字，读者仍然不知道它换成了哪一份脚本。
 */
function codeCell(r: ExperimentRow) {
  if (r.code_sha_consistency === "revoked") {
    const detail = r.void_reason !== "" ? r.void_reason : `${r.code_sha_from} → ${r.code_sha_to}`;
    // 2026-12-11：`void_reason` 在 code_changed 档是 canonical 串（两个 sha）；
    // 模型说的那句「这一改是什么」在 `void_reason_note`。两句都印，别让人以为
    // 撤销只有机器串、没有理由。
    const human =
      r.void_reason_note !== "" && r.void_reason_note !== r.void_reason
        ? `；人话：${r.void_reason_note}`
        : "";
    return (
      <span class="consistency" title={`已撤销：${detail}${human}（这一行不再算作该结论的证据）`}>
        <Badge kind="badge-unknown" text={`已撤销（脚本已改：${detail}${human}）`} />
      </span>
    );
  }
  return (
    <Consistency
      value={r.code_sha_consistency}
      note="台账钉住的代码 sha 与盘上现在这一份脚本（脚本不在盘上或那一行没记 sha ⇒ 没得比）"
    />
  );
}

function reportCell(r: ExperimentRow) {
  if (r.exhaustion_tri === "unreadable") {
    return (
      <span class="tri-reason" title="没查成：这一份报告读不出来，不是「无」">
        没查成
      </span>
    );
  }
  if (r.exhaustion_tri !== "computed" || r.exhaustion_path === "") {
    const why =
      r.exhaustion_path === ""
        ? "台账里的实验号不成形，判不出落点"
        : `${r.exhaustion_path} 还没落盘`;
    return <span class="tri-reason" title={`无：${why}`}>无</span>;
  }
  return (
    <a class="mono" href={REPORT_SPOT_HREF} title={`${r.exhaustion_path} —— 与产物页「实验产物的落点」那张卡是同一处`}>
      {r.exhaustion_path}
    </a>
  );
}

/** 一行的引文状态：新后端给 `quote_state`，老后端没有这一格就按布尔读（三态不折平）。 */
function quoteStateOf(r: StatementRow | RelationRow): string {
  if (r.quote_state !== "") {
    return r.quote_state;
  }
  if (r.quote_verified === true) {
    return "verbatim";
  }
  return r.quote_verified === false ? "mismatch" : "unchecked";
}

/** 引文那一格：五档各有自己的词（`no_evidence` 与"未查"欠的东西不同，不许合并）。
 *
 * 自产结果结构上没有逐字引文（业主 2026-11-20 ③：「引文这个状态在自产定理里
 * 肯定没有，不该作为展示格」）：混排表里它写「不适用」，词表外的值原样印。
 * 回验理由不再单独占一列，挂在徽标的 tooltip 上。
 */
function quoteCell(r: StatementRow) {
  if (r.origin === "own_result") {
    return (
      <span class="tri-reason" title="不适用：自产结果没有引文（这一格对它不成立，不是「未查」）">
        不适用
      </span>
    );
  }
  if (r.proof_text === "" && quoteStateOf(r) === "unchecked") {
    return (
      <span class="tri-reason" title="不适用：这一行没有逐字摘录（不是「未查」）">
        不适用
      </span>
    );
  }
  const state = quoteStateOf(r);
  const got = QUOTE_WORDS[state];
  return got === undefined ? (
    <span class="tri-reason" title={r.quote_reason}>{state === "" ? "unknown" : state}</span>
  ) : (
    <span title={r.quote_reason}>
      <Badge kind={got.kind} text={got.text} />
    </span>
  );
}

/** 引文五档计数（这一页的行）＋ 不是「逐字 / 语义」通过的那些行。
 *
 * 两件事本来各扫一遍（`quoteTally` 一趟 + `filter` 一趟，每行各算一次
 * `quoteStateOf`）。合到一趟里：`quoteStateOf` 每行只算一次，`notClean` 的
 * 行序仍是 `relations` 的行序。
 *
 * 2026-12-12（业主：「149+0+0+1+0 = 150，而正文说 158 条关系」）：词表外的状态
 * 不再写进 `tally[state]` 这个"第六个没人印的键"—— 它进 `other` 并计数，页面对它
 * 印「其它 N」。这一份是**这一页**的兜底读数（后端 `buckets` 才是全表口径）；
 * 旧后端没有 `buckets` 时，它至少不会把未知档静默吞掉。
 */
function quoteScan(rows: RelationRow[]): {
  tally: Record<string, number>;
  other: number;
  notClean: RelationRow[];
} {
  const tally: Record<string, number> = {
    verbatim: 0,
    semantic: 0,
    mismatch: 0,
    unchecked: 0,
    no_evidence: 0,
  };
  let other = 0;
  const notClean: RelationRow[] = [];
  for (const r of rows) {
    const state = quoteStateOf(r);
    if (Object.prototype.hasOwnProperty.call(tally, state)) {
      tally[state] = (tally[state] ?? 0) + 1;
    } else {
      other += 1;
    }
    if (state !== "verbatim" && state !== "semantic") {
      notClean.push(r);
    }
  }
  return { tally, other, notClean };
}

/** 引文五档的展示口径：后端 `buckets`（全表）优先，没有才退回这一页的扫描。
 *
 * 为什么优先后端：摘要档只给 20 行，而五档要说清整栏 150 行各落哪一档。只看
 * `ev.relations` 会把"这一页的 20 行"印成"全表的 150 行"（业主 2026-12-12：
 * 「没完整显示」）。
 *
 * `sum` 与 `total` 不等 = 这一栏的读数不自洽（有行没落进任何档，或有一档被漏印）。
 * 页面不许只印五个档就完事：那正是「8 条差」看不见的地方。
 */
function quoteCounts(
  bucket: EvidenceBucketView | undefined,
  scan: { tally: Record<string, number>; other: number; total: number },
): {
  counts: Record<string, number>;
  other: number;
  blank: number;
  total: number;
  sum: number;
  whole: boolean;
} {
  const counts = bucket === undefined ? scan.tally : bucket.counts;
  const other = bucket === undefined ? scan.other : bucket.other;
  const blank = bucket === undefined ? 0 : bucket.blank;
  const total = bucket === undefined ? scan.total : bucket.rows;
  const sum = Object.values(counts).reduce((n, one) => n + one, 0) + other + blank;
  return { counts, other, blank, total, sum, whole: bucket !== undefined };
}


/** 命题台账的列定义表：列 id 与顺序由 `statementLedger.ledgerColumns()` 给。
 *
 * 判读格在前（等级 / 非平凡度 / 优化 / 类别 / 出处 / 现行性）；provenance（谁写的、
 * 台账编号、哪篇文献哪一页）不占列 —— 挂在命题号的 tooltip 与「详情」里。
 * 五个位折成「五位」一列；稿与 V 签并成一列；引文只在文献行（且不是概念行）出现。
 * 混排表最多 11 列（`statementLedger.BASE_FIELDS` 九列 + quote + manuscript），
 * 窄屏靠 `.ledger-scroll` 横向滚，不再把表头压成竖排字。
 */
const STATEMENT_COLUMNS: Record<LedgerField, Column<StatementRow>> = {
  stmt_id: {
    key: "stmt_id",
    title: "命题号",
    className: "col-stmt-id",
    render: (r) => (
      <div>
        <span class="mono" title={provenanceText(r)}>{cell(r.stmt_id)}</span>
        <details class="ledger-detail">
          <summary>详情</summary>
          <div class="readings">{provenanceText(r)}</div>
        </details>
      </div>
    ),
  },
  // 等级与非平凡度并成一格：等级由五位现算，非平凡度是秘书按 T0–T4 判的另一根轴。
  // 2026-12-02 读数审计 R09：这一格读的是后端现算的 `grade`，盘上 `evidence_kind`
  // 那列旧值只进 tooltip 的「历史列」那半句（不进格子 —— 旧值不许冒充档）。
  // 2026-12-12：格内只印短形态（`—（概念行）` / `定理 / T2`），全称与「两根不同的轴」
  // 那句解释进 `title`；`data-tier` / `data-tier-label` 留着后端原词，判据与排障按它取。
  grade: {
    key: "grade_label",
    title: "派生等级 / 非平凡度",
    className: "col-grade",
    render: (r) => {
      const basis = r.grade_checked
        ? `现算 grade=${r.grade === "" ? "（空）" : r.grade}（空档写「未判」）` +
          ` · 盘上历史 evidence_kind=${
            r.evidence_kind_stored === "" ? "（空）" : r.evidence_kind_stored
          }（只作历史，不参与本格）`
        : `没查成：${r.grade_reason}`;
      const concept = r.kind === "concept" || r.grade === "not_applicable";
      return (
        <span
          class="grade-pair"
          title={`${gradeNontrivialityTitle(r)} · 全称：${gradeText(r)} · ${basis}`}
          data-tier={r.nontriviality_word}
          data-tier-label={r.nontriviality_label}
        >
          <span class={concept ? "tri-reason" : "mono"}>{gradeCellText(r)}</span>
        </span>
      );
    },
  },
  // 是否优化：按证明逐份（`#p1 已优化 ｜ #p2 未优化`）。
  // 三档词：已优化 / 未优化 / 未记录（缺格不许折成「未优化」）。
  optimized: {
    key: "optimized_paths",
    title: "优化",
    className: "col-optimized",
    render: (r) => optimizedCell(r),
  },
  // 类别：盘上 `kind` 与读侧投影并列（差异用箭头 +「读侧投影」标出，投影不冒充原值）。
  kind: {
    key: "kind",
    title: "类别",
    className: "col-kind",
    render: (r) => (
      <span class="mono" title={r.kind_projection_basis}>
        {kindText(r)}
      </span>
    ),
  },
  // 出处：external_lit / own_result 译成人话，原始 token 进 tooltip。
  origin: {
    key: "origin",
    title: "出处",
    className: "col-origin",
    render: (r) => (
      <span class="mono" title={`盘上的原始 origin=${r.origin === "" ? "（空）" : r.origin}`}>
        {originText(r)}
      </span>
    ),
  },
  // 现行性：active 是补集兜底名 ⇒ 页面写 `—`；只有非 active 才印具体原因与所指编号。
  current: {
    key: "current_word",
    title: "现行性",
    className: "col-current",
    render: (r) => (
      <span title={r.current_detail === "" ? r.status_word : r.current_detail}>
        {currentnessText(r)}
      </span>
    ),
  },
  label: {
    key: "label",
    title: "标签",
    className: "col-label",
    render: (r) => cell(r.label),
  },
  // 五个位折成一列：每个徽标带自己的 data-bit-*，悬停给全称 / 三态说明 / 逐证明读数。
  bits: {
    key: "bit_numeric",
    title: "五位",
    className: "col-bits",
    render: (r) => <FiveBits badges={fiveBitBadges(r)} />,
  },
  // 正文：宽度有下限、单行省略号；悬停给短版与全文（摘要档截断时明说）。
  body: {
    key: "statement_text",
    title: "正文",
    className: "col-body",
    render: (r) => bodyText(r),
    cellTitle: (r) => bodyTooltip(r),
  },
  // 引文回验（五档）：只对文献行出现；理由进 tooltip，不再单独占一列。
  quote: {
    key: "quote_state",
    title: "引文回验",
    className: "col-quote",
    render: (r) => quoteCell(r),
  },
  // 稿与 V 签并成一列：V 签本来就在那份稿上，两格读数各自保留。
  manuscript: {
    key: "manuscript_path",
    title: "稿 / V 签",
    className: "col-manuscript",
    render: (r) => (
      <div class="doc-sign">
        <span class="mono">{manuscriptText(r)}</span>
        <span class="doc-sign-vsign">V 签：{vsignText(r)}</span>
      </div>
    ),
    cellTitle: (r) => manuscriptVsignTitle(r),
  },
};

/** 这一批命题行的主表列集（按 origin / kind 算，不是一套列全行通用）。 */
function statementColumns(rows: StatementRow[]): Array<Column<StatementRow>> {
  return ledgerColumns(rows).map(({ field, title }) => ({
    ...STATEMENT_COLUMNS[field],
    title,
  }));
}

export function Evidence() {
  // 首屏摘要 vs 整表（AUDIT F12：真机上这一条端点回 2.1 MB / 2.6 s，一进入页面就卡）。
  // `false` ⇒ 首屏只要每栏前 `readers.SUMMARY_ROWS` 行（`?summary=1`），字段也是
  // compact 档（长字段省掉/截断，后端 `rows_omitted` / `rows_clipped` 点名）；
  // `true` ⇒ 全量行 + 全字段（`?full=1`）。两根轴各走各的，"要读全"必须是一次点击
  // 就能做到的事，否则这一改就是把"慢"换成"看不全"。
  const [full, setFull] = useState(false);
  const live = useLive();
  // 十一栏各一条请求（`?table=<栏>`）：骨架先出，哪一栏先回来哪一栏先上屏。
  // `live.version` 只用来提示「盘上变了」，不触发取数（策略在 `evidenceColumns.ts`）。
  const { ev, flags, loaded, pages, buckets, reload, loadMore, refreshing, stale, changes } =
    useEvidenceColumns(
      full,
      live.version,
      fetchEvidenceColumn,
      columnProblem,
    );

  // 五档计数与「不是逐字 / 语义通过」的那批行由同一趟扫出来（每行只算一次引文状态）。
  // 五档**数字**优先读后端 `buckets`（全表口径）；这一页的扫描只为下面的行表与旧后端兜底。
  const quote = quoteScan(ev.relations);
  const quotes = quoteCounts(buckets.relations, {
    tally: quote.tally,
    other: quote.other,
    total: ev.relations.length,
  });
  const quoteSubtitle = isUnreadable(ev.relations_tri)
    ? "未读出（不是 0 条）"
    : `${quotes.whole ? "全表" : "本页"} ${quotes.total} 条：` +
      `逐字 ${quotes.counts.verbatim ?? 0} · 语义 ${quotes.counts.semantic ?? 0} · ` +
      `不一致 ${quotes.counts.mismatch ?? 0} · 未查 ${quotes.counts.unchecked ?? 0} · ` +
      `没有可复核的区间 ${quotes.counts.no_evidence ?? 0}` +
      (quotes.other > 0 ? ` · 其它 ${quotes.other}` : "") +
      (quotes.blank > 0 ? ` · 空 ${quotes.blank}` : "") +
      (quotes.sum !== quotes.total
        ? ` · 合计 ${quotes.sum} ≠ ${quotes.total}（读数不自洽）`
        : "");
  // 哪些栏被首屏摘要切过（按真实总行数与数组长度比，不按 `rows_mode` 猜）。
  const cutColumns: string[] = [
    ["命题", ev.statements.length, totalOf(ev, "statements", ev.statements.length)],
    ["猜想", ev.conjectures.length, totalOf(ev, "conjectures", ev.conjectures.length)],
    ["实验", ev.experiments.length, totalOf(ev, "experiments", ev.experiments.length)],
    ["稿件", ev.documents.length, totalOf(ev, "documents", ev.documents.length)],
    ["H 审校", ev.review_findings.length, totalOf(ev, "review_findings", ev.review_findings.length)],
    ["关系", ev.relations.length, totalOf(ev, "relations", ev.relations.length)],
    ["验证", ev.verifications.length, totalOf(ev, "verifications", ev.verifications.length)],
    ["秘书", ev.secretary.length, totalOf(ev, "secretary", ev.secretary.length)],
    ["报告", ev.analysis_reports.length,
      totalOf(ev, "analysis_reports", ev.analysis_reports.length)],
    // 2026-12-11（审计 `temp/audit-de/REPORT.md` §1.4）：D 的两张自写表接进证据面。
    ["研究问题", ev.research_questions.length,
      totalOf(ev, "research_questions", ev.research_questions.length)],
    ["检索请求", ev.search_requests.length,
      totalOf(ev, "search_requests", ev.search_requests.length)],
  ]
    .filter(([, shown, total]) => Number(total) > Number(shown))
    .map(([name]) => String(name));
  // 整面的三态由十一栏现算：有一栏没查成 ⇒ unreadable（并点名几栏）；还有栏没回来
  // ⇒ 不写"已读出"（骨架期它还不是结论）。
  const failed = COLUMN_KEYS.filter(
    (key) =>
      flags[key].problem !== "" ||
      (!flags[key].pending && isUnreadable(columnTri(ev, key))),
  ).length;
  const headerTri: Tri =
    failed > 0 ? "unreadable" : loaded < COLUMN_KEYS.length ? "not_applicable" : "computed";
  const headerReason =
    failed > 0
      ? `${failed} 栏没查成（逐栏说明见各自卡片）—— 其余栏照常出`
      : "";

  return (
    <>
      <Card
        title="证据链"
        subtitle={`十一栏 · 已回 ${loaded} / ${COLUMN_KEYS.length} 栏 · 整面 tri=${headerTri}`}
        tone={failed > 0 ? "problem" : "plain"}
        right={
          <span class="tri" data-refreshing={refreshing ? "1" : "0"}>
            {refreshing ? (
              <Badge kind="badge-unknown" text="更新中…（旧读数仍在上屏）" />
            ) : loaded < COLUMN_KEYS.length ? (
              <Badge kind="badge-unknown" text={`正在读 ${loaded}/${COLUMN_KEYS.length} 栏`} />
            ) : (
              <TriState tri={headerTri} label="证据面" reason={headerReason} />
            )}
          </span>
        }
      >
        <div class="readings" data-stale={stale ? "1" : "0"}>
          {refreshing
            ? "正在取新一版读数：旧读数仍在上屏，回来之前不清空。"
            : stale
              ? `盘上有了新变化（自上次取数起收到 ${changes} 条 live 事件）—— ` +
                "这一面不自动重取，点「刷新读数」取最新；上屏的仍是上一次的读数。"
              : "每栏一条请求，首屏先画骨架，谁先回来谁先上屏；之后只在点「刷新读数」时重取。"}
          <button
            class="btn"
            type="button"
            onClick={reload}
            disabled={refreshing}
            data-refreshing={refreshing ? "1" : "0"}
          >
            {refreshing ? "正在更新…" : "刷新读数"}
          </button>
        </div>
        {/* 首屏摘要（AUDIT F12）：这一格必须说清"这一份是全量还是摘要、一共多少行"，
            否则"命题台账 40 条"会把真实总数读没。四格读数全部来自后端的
            `rows_mode` / `rows_limit` / `rows_offset` / `rows_total`。
            2026-12-12：全字段档按页取（后端 `FULL_PAGE_ROWS`），所以这一行说"每栏
            每页 N 行、切过哪几栏"，不再说"最多全部 行"（那句在全字段档已经是假的）。 */}
        <div class="readings">
          读数档 <span class="mono">{ev.rows_mode}</span>（
          {full
            ? <>每栏每页 <span class="mono">{COLUMN_PAGE_ROWS}</span> 行，一页一页取</>
            : <>每栏首屏 <span class="mono">{SUMMARY_ROWS}</span> 行</>}
          ）· 字段档 <span class="mono">{ev.rows_fields}</span>
          {ev.rows_fields === "compact"
            ? "（长字段省掉/截断：省了哪些见 rows_omitted，截了哪些见 rows_clipped；要全文点「取全部」）"
            : "（全字段）"} ·{" "}
          {cutColumns.length === 0 ? (
            <span>{full ? "每一栏一页就取完了。" : "这一份是全量：每一栏给全了。"}</span>
          ) : (
            <span>
              {full ? "这一页之外还有行的栏：" : "首屏摘要切过这几栏："}
              <span class="mono">{cutColumns.join(" / ")}</span>
              （每栏下面的「已取 M / 共 N 行」都是真实读数；要接着取点各栏的「加载更多」）
            </span>
          )}{" "}
          {full ? (
            <button
              class="btn"
              type="button"
              onClick={() => {
                setFull(false);
                reload();
              }}
            >
              回到首屏摘要（快）
            </button>
          ) : (
            <button
              class="btn"
              type="button"
              onClick={() => {
                setFull(true);
                reload();
              }}
            >
              取全部（全字段档，每页 {COLUMN_PAGE_ROWS} 行）
            </button>
          )}
        </div>
        {ev.store_problems.length === 0 ? null : (
          <div class="readings">
            读盘问题 <span class="mono">{ev.store_problems.join("；")}</span>
          </div>
        )}
      </Card>

      <ColumnShell
        title="命题台账"
        subtitle={`${countLine(ev, "statements", "条", true)}`}
        keyName="statements"
        tri={ev.statements_tri}
        state={flags.statements}
      >
        <ColumnPaging columnKey="statements" full={full} page={pages.statements} shown={ev.statements.length} onLoadMore={loadMore} />
        {isUnreadable(ev.statements_tri) ? (
          <span class="empty">这一栏没查成（不是"0 条"）。</span>
        ) : ev.statements_tri === "not_applicable" ? (
          <span class="empty">还没有这张表（这个工作区里这一栏一次都没落过盘） —— 不是"读到了、里面是 0 行"。</span>
        ) : (
          <div class="ledger-scroll">
            <PagedTable
              rows={ev.statements}
              empty="暂无命题（已读出）。"
              columns={statementColumns(ev.statements)}
            />
          </div>
        )}
      </ColumnShell>

      <ColumnShell
        title="猜想与反例"
        subtitle={`${countLine(ev, "conjectures", "条", false)}`}
        keyName="conjectures"
        tri={ev.conjectures_tri}
        state={flags.conjectures}
      >
        <ColumnPaging columnKey="conjectures" full={full} page={pages.conjectures} shown={ev.conjectures.length} onLoadMore={loadMore} />
        {isUnreadable(ev.conjectures_tri) ? (
          <span class="empty">这一栏没查成（不是"0 条"）。</span>
        ) : ev.conjectures_tri === "not_applicable" ? (
          <span class="empty">还没有这张表（这个工作区里这一栏一次都没落过盘） —— 不是"读到了、里面是 0 行"。</span>
        ) : (
          // 2026-12-12（真机 my-research-3）：这一栏改前没有滚动容器、也没有列宽
          // 下限，`table.grid` 的 `width: 100%` 把六个列名压成一列一个字。
          // 现在与命题台账同一套口径：`.evidence-scroll` 横滚 + 每列 class
          // （`col-id` / `col-word` / `col-status` / `col-text`），正文列走
          // `CellText`（单行省略号 + 悬停全文），表头与格内 `nowrap` 在 CSS 里。
          <div class="evidence-scroll">
            <PagedTable
              rows={ev.conjectures}
              empty="0 条猜想（读到了，里面是空的）。"
              columns={[
                { key: "conjecture_id", title: "猜想号", className: "col-id" },
                {
                  key: "status_word",
                  title: "状态",
                  className: "col-status",
                  render: (r) => statusCell(r),
                },
                {
                  key: "form",
                  title: "形态",
                  className: "col-word",
                  render: (r) => cell(r.form),
                },
                {
                  // `testable` 的真身是 dict（`{"params","bounds","why"}`，`schema.Conjecture`）。
                  // 改前这里是 `String(r.testable)` ⇒ 真机 13 行全印 `[object Object]`；
                  // `cell()` 对对象走 `JSON.stringify`，至少是真的读数、读得懂。
                  // 空对象印「—（盘上没写）」—— 那是"这一格没有内容"，不是"没读到"。
                  key: "testable",
                  title: "可检验",
                  className: "col-text",
                  render: (r) => {
                    const t: Record<string, unknown> = r.testable ?? {};
                    return Object.keys(t).length === 0 ? (
                      <span class="tri-reason" title="盘上没写（testable 是空对象）">—</span>
                    ) : (
                      <CellText value={cell(t)} />
                    );
                  },
                },
                {
                  key: "statement",
                  title: "陈述",
                  className: "col-text",
                  render: (r) => <CellText value={r.statement} />,
                },
                {
                  key: "counterexample_experiment_id",
                  title: "反例实验",
                  className: "col-status",
                  render: (r) =>
                    r.counterexample_experiment_id === null ? (
                      <span class="tri-reason" title="没有反例实验（未反驳，或这一档没记）">
                        没有
                      </span>
                    ) : (
                      r.counterexample_experiment_id
                    ),
                },
                {
                  key: "experiment_ids",
                  title: "相关实验",
                  className: "col-text",
                  render: (r) => <CellText value={r.experiment_ids} />,
                },
              ]}
            />
          </div>
        )}
      </ColumnShell>

      <ColumnShell
        title="实验"
        subtitle={`${countLine(ev, "experiments", "条", false)}`}
        keyName="experiments"
        tri={ev.experiments_tri}
        state={flags.experiments}
      >
        <ColumnPaging columnKey="experiments" full={full} page={pages.experiments} shown={ev.experiments.length} onLoadMore={loadMore} />
        {isUnreadable(ev.experiments_tri) ? (
          <span class="empty">这一栏没查成（不是"0 条"）。</span>
        ) : ev.experiments_tri === "not_applicable" ? (
          <span class="empty">还没有这张表（这个工作区里这一栏一次都没落过盘） —— 不是"读到了、里面是 0 行"。</span>
        ) : (
          <div class="evidence-scroll">
            <PagedTable
              rows={ev.experiments}
              empty="0 条实验（读到了，里面是空的）。"
              columns={[
                { key: "experiment_id", title: "实验号", className: "col-id" },
                {
                  // E 实例的归属身份（实例级绝对编码，`owner_instance_code`）；
                  // 词与三档在后端（`owner_instance_code_word` / `_tri`），页面照印。
                  key: "owner_instance_code_word",
                  title: "绝对编码（身份）",
                  className: "col-status",
                  render: (r) => (
                    <IdentityCell
                      tri={r.owner_instance_code_tri}
                      word={r.owner_instance_code_word}
                    />
                  ),
                },
                {
                  key: "status_word",
                  title: "状态",
                  className: "col-status",
                  render: (r) => statusCell(r),
                },
                {
                  // 2026-12-11：谁撤的。展示名 + 身份码；老行 / 直调没有身份码时印后端
                  // 给的上屏词（「未记」），不印空串 —— 空串与「没撤」在页面上分不开。
                  key: "voided_by",
                  title: "撤销者",
                  className: "col-status",
                  render: (r) =>
                    r.voided_by === ""
                      ? blank(r.voided_by)
                      : r.voided_by_instance_code !== ""
                        ? `${r.voided_by}（${r.voided_by_instance_code}）`
                        : `${r.voided_by}（${r.voided_by_instance_code_word}）`,
                },
                {
                  key: "method",
                  title: "方法",
                  className: "col-word",
                  render: (r) => cell(r.method),
                },
                {
                  key: "result",
                  title: "结论",
                  className: "col-text",
                  render: (r) => <CellText value={r.result} />,
                },
                // 2026-12-02 读数审计 R09 把这一行当成"命题的 evidence_kind 被当档显示"；
                // 复算后它是**实验行自己的** `evidence_kind`（E 登记时按 method/result 定的
                // 那一格，不是 `statements.evidence_kind` 那份历史副本）。命题的档在上面的
                // 命题表「派生等级」那一列（后端现算 `grade`），两处不是同一件事。
                {
                  key: "evidence_kind",
                  title: "实验证据类型",
                  className: "col-word",
                  render: (r) => cell(r.evidence_kind),
                },
                {
                  key: "negation_kind",
                  title: "否定档",
                  className: "col-word",
                  render: (r) => cell(r.negation_kind),
                },
                {
                  key: "exit_code",
                  title: "退出码",
                  className: "col-word",
                  render: (r) => (r.exit_code === null ? "unknown" : String(r.exit_code)),
                },
                {
                  key: "code_path",
                  title: "代码",
                  className: "col-text",
                  render: (r) => <CellText value={r.code_path} />,
                },
                {
                  // 这一格只说"台账钉的代码 sha 与盘上现在这一份脚本"一致不一致。
                  // 三种"没得比"（没记 sha / 脚本不在盘上 / 读不出来）都落 unknown，
                  // 不冒充"不一致"。第四档「已撤销」（脚本已改：旧 → 新）不是红。
                  key: "code_sha_consistency",
                  title: "代码一致",
                  className: "col-status",
                  render: (r) => codeCell(r),
                },
                {
                  // ②③ 的落点是 `out/experiments/<号>/exhaustion.md`
                  // （V 会照它判证据档）。这一格把那份报告挂出来，没有就写「无」。
                  // 它不是正文格（`col-path` 只给下限宽度）：格内是一个三态链接，
                  // 全文与解释在 `reportCell` 自己的悬停里。
                  key: "exhaustion_path",
                  title: "报告",
                  className: "col-path",
                  render: (r) => reportCell(r),
                },
                {
                  key: "artifact_paths",
                  title: "产物",
                  className: "col-text",
                  render: (r) => <CellText value={r.artifact_paths} />,
                },
              ]}
            />
          </div>
        )}
      </ColumnShell>

      <ColumnShell
        title="H 审校发现（review_findings 表）"
        subtitle={`${countLine(ev, "review_findings", "条", false)}`}
        keyName="review_findings"
        tri={ev.review_findings_tri}
        state={flags.review_findings}
      >
        <ColumnPaging columnKey="review_findings" full={full} page={pages.review_findings} shown={ev.review_findings.length} onLoadMore={loadMore} />
        {/* 2026-12-12（业主：盘上有 findings 而这里 0，是不是读错表）：这一栏只读
            H 落库的 `review_findings` 表；V 的证明级审阅报告是另一本账
            （`verifications/reviews/v-review-*.md` + `index.jsonl`，逐份记 findings），
            两者不合并计数。把名字写进卡片，读的人才不会把「H 这栏 0 行」读成
            「盘上没有审校发现」。 */}
        <div class="readings tri-reason">
          H 落库的审校发现（`review_findings` 表）。V 的证明级审阅报告是另一本账
          （`verifications/reviews/` 下的 v-review 报告，逐份记 findings）—— 两本账
          不合并计数；要读 V 的审阅见「证明级」那一栏。
        </div>
        {isUnreadable(ev.review_findings_tri) ? (
          <span class="empty">这一栏没查成（不是"0 条"）。</span>
        ) : ev.review_findings_tri === "not_applicable" ? (
          <span class="empty">还没有这张表（这个工作区里这一栏一次都没落过盘） —— 不是"读到了、里面是 0 行"。</span>
        ) : (
          <div class="evidence-scroll">
            <PagedTable
              rows={ev.review_findings}
              empty="0 条 H 审校发现（`review_findings` 读到了，里面是空的；V 的审阅报告不在这本账里）。"
              columns={[
                { key: "finding_id", title: "发现号", className: "col-id" },
                { key: "round", title: "轮次" },
                { key: "level", title: "档", className: "col-word", render: (r) => cell(r.level) },
                { key: "kind", title: "类别", className: "col-word", render: (r) => cell(r.kind) },
                { key: "axis", title: "轴", className: "col-word", render: (r) => cell(r.axis) },
                {
                  key: "line",
                  title: "行",
                  render: (r) =>
                    r.line === null ? (
                      <span class="tri-reason" title="盘上没记行号（line 是 null）">unknown</span>
                    ) : (
                      String(r.line)
                    ),
                },
                {
                  key: "message",
                  title: "正文",
                  className: "col-text",
                  render: (r) => <CellText value={r.message} />,
                },
                {
                  key: "status_word",
                  title: "状态",
                  className: "col-status",
                  render: (r) => statusCell(r),
                },
              ]}
            />
          </div>
        )}
      </ColumnShell>

      <ColumnShell
        title="稿件台账"
        subtitle={`${countLine(ev, "documents", "份", false)}`}
        keyName="documents"
        tri={ev.documents_tri}
        state={flags.documents}
      >
        <ColumnPaging columnKey="documents" full={full} page={pages.documents} shown={ev.documents.length} onLoadMore={loadMore} />
        {isUnreadable(ev.documents_tri) ? (
          <span class="empty">这一栏没查成（不是"0 份"）。</span>
        ) : ev.documents_tri === "not_applicable" ? (
          <span class="empty">还没有这张表（这个工作区里这一栏一次都没落过盘） —— 不是"读到了、里面是 0 行"。</span>
        ) : (
          <div class="evidence-scroll">
            <PagedTable
              rows={ev.documents}
              empty="0 份稿件（读到了，里面是空的）。"
              columns={[
                { key: "doc_id", title: "稿件号", className: "col-id", render: (r) => cell(r.doc_id) },
                {
                  // 归属身份 = 实例级绝对编码（`owner_instance_code`，写侧 `rowscope` 的
                  // OWNER_CODE 那一格）。词在后端定（`owner_instance_code_word`）：
                  // 有码印码 / 老行「未记（老行）」/「未记（这一档没记）」/「读不到（原因）」。
                  // 不拿 `created_by`（展示名）顶。
                  key: "owner_instance_code_word",
                  title: "绝对编码（身份）",
                  className: "col-status",
                  render: (r) => (
                    <IdentityCell
                      tri={r.owner_instance_code_tri}
                      word={r.owner_instance_code_word}
                    />
                  ),
                },
                { key: "kind", title: "种类", className: "col-word", render: (r) => cell(r.kind) },
                {
                  key: "title",
                  title: "标题",
                  className: "col-text",
                  render: (r) => <CellText value={r.title} />,
                },
                {
                  key: "status_word",
                  title: "状态",
                  className: "col-status",
                  render: (r) => statusCell(r),
                },
                { key: "review_rounds", title: "审校轮次" },
                {
                  // 2026-12-12（业主：审校结论「unknown」是没查还是查了没有）：
                  // 三档分开印 —— 轮次 0 = 还没审过（not_applicable）、审过而盘上没记
                  // 结论 = 没读到结论（unreadable + 原因）、有结论 = 盘上那个词。
                  // 不拿空串硬印成「unknown」。
                  key: "review_verdict_word",
                  title: "审校结论",
                  className: "col-status",
                  render: (r) =>
                    r.review_verdict_tri === "computed" ? (
                      cell(r.review_verdict_word)
                    ) : (
                      <span class="tri-reason" title={r.review_verdict_reason || "这一格对它不成立"}>
                        {r.review_verdict_word}
                      </span>
                    ),
                },
                { key: "revision", title: "修订号" },
                {
                  key: "updated_at",
                  title: "最后改于",
                  className: "col-time",
                  render: (r) => cell(r.updated_at),
                },
              ]}
            />
          </div>
        )}
      </ColumnShell>

      <ColumnShell
        title="引文回验（relations 的五档 quote_state）"
        subtitle={quoteSubtitle}
        keyName="relations"
        tri={ev.relations_tri}
        state={flags.relations}
      >
        <ColumnPaging columnKey="relations" full={full} page={pages.relations} shown={ev.relations.length} onLoadMore={loadMore} />
        {isUnreadable(ev.relations_tri) ? (
          <span class="empty">这一栏没查成 —— 那几个数不是 0，是没读到。</span>
        ) : ev.relations_tri === "not_applicable" ? (
          <span class="empty">还没有这张表（这个工作区里这一栏一次都没落过盘） —— 不是"读到了、里面是 0 行"。</span>
        ) : (
          <>
            <div class="readings">
              <span class="mono">{quotes.total}</span> 条关系
              {ev.relations.length < quotes.total ? `（本页 ${ev.relations.length} 行）` : ""}；
              五档计数是<span class="mono">{quotes.whole ? "全表" : "本页"}</span>口径，
              不是「逐字 / 语义」通过的那些须连同理由阅读。五档里「没有可复核的区间」与
              「未查」是不同的事：前者说通过了、却指不出核的是哪一段（欠一次重核），
              后者是还没人查（欠一次回验）。词表外的状态进「其它」档，不静默丢。
            </div>
            {quote.notClean.length === 0 ? (
              <span class="empty">
                本页没有不是「逐字 / 语义」通过的引文。
              </span>
            ) : (
              <div class="evidence-scroll">
                <PagedTable
                  rows={quote.notClean}
                  empty="没有不是「逐字 / 语义」通过的引文。"
                  columns={[
                    { key: "relation_id", title: "关系号", className: "col-id" },
                    {
                      key: "quote_state",
                      title: "回验",
                      className: "col-status",
                      render: (r) => {
                        const state = quoteStateOf(r);
                        const got = QUOTE_WORDS[state];
                        return got === undefined ? (
                          <span class="tri-reason">{state === "" ? "unknown" : state}</span>
                        ) : (
                          <Badge kind={got.kind} text={got.text} />
                        );
                      },
                    },
                    {
                      key: "quote",
                      title: "引文",
                      className: "col-text",
                      render: (r) => <CellText value={r.quote} />,
                    },
                    {
                      key: "statement",
                      title: "断言",
                      className: "col-text",
                      render: (r) => <CellText value={r.statement} />,
                    },
                  ]}
                />
              </div>
            )}
          </>
        )}
      </ColumnShell>

      <ColumnShell
        title="证明级（V 的验证台账）"
        subtitle={`${countLine(ev, "verifications", "条", false)} · reviewed 按证明逐条`}
        keyName="verifications"
        tri={ev.verifications_tri}
        state={flags.verifications}
      >
        <ColumnPaging columnKey="verifications" full={full} page={pages.verifications} shown={ev.verifications.length} onLoadMore={loadMore} />
        <div class="readings">
          这一栏是 V 的签名行：<span class="mono">verdict</span> 只有「成立」显绿，其余档显黄
          （不假装通过）；<span class="mono">unresolved_errors</span> 与「证明一致」那一格要一起读，
          才知道这一行可不可回验。逐份证明的号与"签没签"在命题台账那一栏
          （<span class="mono">reviewed_paths</span>）；验证台账行按验证号 / 命题号读。
          sha 原文不上屏：那一格只说
          「一致 / 不一致 / unknown（没得比）」，比的是 V 签的那一份与命题现在这一份。
        </div>
        {isUnreadable(ev.verifications_tri) ? (
          <span class="empty">这一栏没查成（不是"0 条"）。</span>
        ) : ev.verifications_tri === "not_applicable" ? (
          <span class="empty">还没有这张表（这个工作区里这一栏一次都没落过盘） —— 不是"读到了、里面是 0 行"。</span>
        ) : (
          <div class="evidence-scroll">
            <PagedTable
              rows={ev.verifications}
              empty="暂无验证台账（合法初态）。"
              columns={[
                { key: "verification_id", title: "验证号", className: "col-id" },
                { key: "statement_id", title: "命题号", className: "col-id" },
                // 签名者两半并成一列：主显示实例级绝对编码，展示名进括号、演员标签
                // 与编码出处进悬停。词与三档在后端（`webui/signercell.py`），页面照印。
                signerColumn(),
                {
                  key: "verdict",
                  title: "结论",
                  className: "col-status",
                  render: (r) => (
                    <Badge
                      kind={r.verdict === "成立" ? "badge-pass" : "badge-unknown"}
                      text={cell(r.verdict)}
                    />
                  ),
                },
                {
                  // 这一格只说两份是不是同一份（sha 原文不上屏）。
                  key: "proof_sha_consistency",
                  title: "证明一致",
                  className: "col-status",
                  render: (r) => (
                    <Consistency
                      value={r.proof_sha_consistency}
                      note="V 签的那一份证明与命题现在这一份（同一个证明号；命题正文没读到或那一行没记 sha ⇒ 没得比）"
                    />
                  ),
                },
                { key: "unresolved_errors", title: "未解错误数" },
                {
                  key: "at",
                  title: "时间",
                  className: "col-time",
                  render: (r) => cell(r.at),
                },
              ]}
            />
          </div>
        )}
      </ColumnShell>

      <ColumnShell
        title="秘书决策"
        subtitle={`${countLine(ev, "secretary", "条", false)}`}
        keyName="secretary"
        tri={ev.secretary_tri}
        state={flags.secretary}
      >
        <ColumnPaging columnKey="secretary" full={full} page={pages.secretary} shown={ev.secretary.length} onLoadMore={loadMore} />
        {isUnreadable(ev.secretary_tri) ? (
          <span class="empty">这一栏没查成（不是"0 条"）。</span>
        ) : ev.secretary_tri === "not_applicable" ? (
          <span class="empty">还没有这张表（这个工作区里这一栏一次都没落过盘） —— 不是"读到了、里面是 0 行"。</span>
        ) : (
          <div class="evidence-scroll">
            <PagedTable
              rows={ev.secretary}
              empty="还没有秘书决策台账（合法初态）。"
              columns={[
                { key: "role", title: "角色", className: "col-word" },
                { key: "seq", title: "序号" },
                { key: "duty", title: "职责号", className: "col-id" },
                {
                  key: "decision",
                  title: "决定",
                  className: "col-word",
                  render: (r) => cell(r.decision),
                },
                {
                  // 判据那一栏（R93 体检）：盘上它是一个整份判定记录（`basis`/`checked`/
                  // `cost`/`decision`/`reason`…），只有"建议不派"那一类才有；"已执笔"这类
                  // 不经判据的行它是 `null`。直接 `cell()` 会把对象印成 JSON 一大坨、
                  // 把 `null` 印成 `unknown` —— 两种都不是给人看的。这里只读人真正要问的
                  // 两件事：这一行经不经判据、判过没有；细节（依据/花销）折在理由那一栏里。
                  key: "judge",
                  title: "判据",
                  className: "col-status",
                  render: (r) => {
                    const j = r.judge as Record<string, unknown> | null;
                    if (j === null || j === undefined) {
                      return <span class="tri-reason">不适用（这一行不经判据）</span>;
                    }
                    const checked = j["checked"];
                    const cost = j["cost"] as Record<string, unknown> | undefined;
                    const usd = cost === undefined ? undefined : cost["usd"];
                    return (
                      <>
                        <Badge
                          kind={checked === true ? "badge-pass" : "badge-unknown"}
                          text={checked === true ? "查过" : "没查成"}
                        />
                        {typeof usd === "number" ? (
                          <span class="mono"> {formatUsd(usd)}</span>
                        ) : null}
                      </>
                    );
                  },
                },
                {
                  key: "reason",
                  title: "理由",
                  className: "col-text",
                  render: (r) => <CellText value={r.reason} />,
                },
                {
                  key: "basis",
                  title: "依据",
                  className: "col-text",
                  render: (r) => <CellText value={r.basis} />,
                },
                {
                  key: "fail_open",
                  title: "fail_open",
                  className: "col-word",
                  // 走 `cell()`，与同页其余列同一个取值器：`out/secretary/` 下那份旁支台账
                  // （`nontriviality.jsonl` / `proposition_verdicts.jsonl`）的行根本没有
                  // `fail_open` 这一栏（真机读数：613 行里 143 行没有），`String()` 会把它们
                  // 印成字面量 `undefined`。`undefined` 是"没读到"，不是"false"：这一列的
                  // 三态就是 cell() 承诺的那三档。
                  render: (r) => cell(r.fail_open),
                },
                {
                  key: "target",
                  title: "对象",
                  className: "col-id",
                  render: (r) => cell(r.target),
                },
                {
                  key: "at",
                  title: "时间",
                  className: "col-time",
                  render: (r) => cell(r.at),
                },
              ]}
            />
          </div>
        )}
      </ColumnShell>

      <ColumnShell
        title="分析报告（C 的产出登记行）"
        subtitle={`${countLine(ev, "analysis_reports", "份", false)}`}
        keyName="analysis_reports"
        tri={ev.analysis_reports_tri}
        state={flags.analysis_reports}
      >
        <ColumnPaging columnKey="analysis_reports" full={full} page={pages.analysis_reports} shown={ev.analysis_reports.length} onLoadMore={loadMore} />
        <div class="readings">
          这一栏是 C 的产出登记行（<span class="mono">analysis_reports</span>）：每个 ok 的
          分析动作都会 <span class="mono">persist()</span> 一行，所以「关系分析跑没跑」在这一栏里
          读得到报告本身，不是只读有没有派过 C。它与「产物」那一面分工不同：那一面读的是盘上的
          文件行（<span class="mono">ARTIFACTS.jsonl</span>），这一面读的是台账行 ——
          报告进表而稿没落盘（或反过来）并不等同，这里与那里各说各的一件。
          <span class="mono">payload</span> / <span class="mono">params</span> 是给 D 的机读形状，
          首屏摘要档省掉，要读全点上面的「取全部」。
        </div>
        {isUnreadable(ev.analysis_reports_tri) ? (
          <span class="empty">这一栏没查成（不是"0 份"）。</span>
        ) : ev.analysis_reports_tri === "not_applicable" ? (
          <span class="empty">还没有这张表（这个工作区里这一栏一次都没落过盘） —— 不是"读到了、里面是 0 行"。</span>
        ) : (
          <div class="evidence-scroll">
            <PagedTable
              rows={ev.analysis_reports}
              empty="0 份分析报告（读到了，里面是空的）。"
              columns={[
                {
                  key: "report_id",
                  title: "报告号",
                  className: "col-id",
                  render: (r) => cell(r.report_id),
                },
                { key: "kind", title: "种类", className: "col-word", render: (r) => cell(r.kind) },
                {
                  key: "summary",
                  title: "摘要",
                  className: "col-text",
                  render: (r) => <CellText value={r.summary} />,
                },
                {
                  key: "markdown_path",
                  title: "稿",
                  className: "col-text",
                  // `null` = 这一行没记稿（`schema.AnalysisReport.markdown_path` 可空），
                  // 与"没读到这一格"不是同一件事，所以给它一句自己的话，不印 unknown。
                  render: (r) =>
                    r.markdown_path === null ? (
                      <span class="tri-reason" title="这一行没记稿（markdown_path 为 null）">
                        未记
                      </span>
                    ) : (
                      <CellText value={r.markdown_path} />
                    ),
                },
                {
                  key: "created_by",
                  title: "产出者",
                  className: "col-word",
                  render: (r) => cell(r.created_by),
                },
                {
                  key: "created_at",
                  title: "时间",
                  className: "col-time",
                  render: (r) => cell(r.created_at),
                },
              ]}
            />
          </div>
        )}
      </ColumnShell>

      <ColumnShell
        title="研究问题（D 的自写台账）"
        subtitle={`${countLine(ev, "research_questions", "条", false)}`}
        keyName="research_questions"
        tri={ev.research_questions_tri}
        state={flags.research_questions}
      >
        <ColumnPaging columnKey="research_questions" full={full} page={pages.research_questions} shown={ev.research_questions.length} onLoadMore={loadMore} />
        <div class="readings">
          D 的研究问题台账（<span class="mono">research_questions</span>）：从零做研究的第一步是
          把「要研究什么」立成一行可追踪的问题，这一栏读的就是那些行本身 —— 问题号 / 题面 /
          状态 / 类别 / 还在于哪几条检索请求 / 缺口理由。收工门那一格
          （<span class="mono">research_question_rows</span>）只数行数，答不了「停在哪个状态、
          在等哪条请求」；这两面在这一栏里各有自己的格子，且与收工门同源
          （同一处 <span class="mono">store.rows("research_questions")</span>）。
        </div>
        {isUnreadable(ev.research_questions_tri) ? (
          <span class="empty">这一栏没查成（不是"0 条"）。</span>
        ) : ev.research_questions_tri === "not_applicable" ? (
          <span class="empty">还没有这张表（这个工作区里 D 一次都没立过题） —— 不是"读到了、里面是 0 行"。</span>
        ) : (
          <div class="evidence-scroll">
            <PagedTable
              rows={ev.research_questions}
              empty="0 条研究问题（读到了，里面是空的）。"
              columns={[
                {
                  key: "question_id",
                  title: "问题号",
                  className: "col-id",
                  render: (r) => cell(r.question_id),
                },
                {
                  key: "question",
                  title: "问题",
                  className: "col-text",
                  render: (r) => <CellText value={r.question} />,
                },
                {
                  key: "status_word",
                  title: "状态",
                  className: "col-status",
                  render: (r) => statusCell(r),
                },
                { key: "kind", title: "类别", className: "col-word", render: (r) => cell(r.kind) },
                { key: "priority", title: "优先级", render: (r) => cell(r.priority) },
                {
                  key: "waiting_request_ids",
                  title: "在等",
                  className: "col-text",
                  render: (r) => <CellText value={r.waiting_request_ids} />,
                },
                {
                  key: "gap_reason",
                  title: "缺口理由",
                  className: "col-text",
                  render: (r) => <CellText value={r.gap_reason} />,
                },
                {
                  key: "created_at",
                  title: "时间",
                  className: "col-time",
                  render: (r) => cell(r.created_at),
                },
              ]}
            />
          </div>
        )}
      </ColumnShell>

      <ColumnShell
        title="检索请求（D 提交的队列）"
        subtitle={`${countLine(ev, "search_requests", "条", false)}`}
        keyName="search_requests"
        tri={ev.search_requests_tri}
        state={flags.search_requests}
      >
        <ColumnPaging columnKey="search_requests" full={full} page={pages.search_requests} shown={ev.search_requests.length} onLoadMore={loadMore} />
        <div class="readings">
          D 提交的检索请求台账（<span class="mono">search_requests</span>）：D 的 <span class="mono">submit_gaps</span>
          把缺口写成这里的行，A 领走跑完再写回终局。这一栏读的是「提交了什么 / 做没做 /
          终局在哪一档 / 试了几次 / 取回了哪些文献 / 定位与反证的终局档」。收工门那两处
          （<span class="mono">retrieval_attempts</span> 与 <span class="mono">unfinished_request_rows</span>）
          各数一个子集（做过的 / 没做的），「一共提交了几条」只有这一栏给 ——
          两处读的是同一份 <span class="mono">store.rows("search_requests")</span>。
        </div>
        {isUnreadable(ev.search_requests_tri) ? (
          <span class="empty">这一栏没查成（不是"0 条"）。</span>
        ) : ev.search_requests_tri === "not_applicable" ? (
          <span class="empty">还没有这张表（这个工作区里一条检索请求都没提交过） —— 不是"读到了、里面是 0 行"。</span>
        ) : (
          <div class="evidence-scroll">
            <PagedTable
              rows={ev.search_requests}
              empty="0 条检索请求（读到了，里面是空的）。"
              columns={[
                {
                  key: "request_id",
                  title: "请求号",
                  className: "col-id",
                  render: (r) => cell(r.request_id),
                },
                {
                  key: "topic",
                  title: "题面",
                  className: "col-text",
                  render: (r) => <CellText value={r.topic} />,
                },
                { key: "mode", title: "方法", className: "col-word", render: (r) => cell(r.mode) },
                { key: "done", title: "做完了", className: "col-word", render: (r) => cell(r.done) },
                {
                  key: "outcome",
                  title: "终局",
                  className: "col-word",
                  render: (r) => cell(r.outcome),
                },
                { key: "attempts", title: "试了几次", render: (r) => cell(r.attempts) },
                {
                  key: "for_question_id",
                  title: "为哪个问题",
                  className: "col-id",
                  render: (r) => cell(r.for_question_id),
                },
                {
                  key: "submitted_by",
                  title: "提交者",
                  className: "col-word",
                  render: (r) => cell(r.submitted_by),
                },
                {
                  key: "result_lit_ids",
                  title: "取回文献",
                  className: "col-text",
                  render: (r) => <CellText value={r.result_lit_ids} />,
                },
                { key: "located", title: "定位", className: "col-word", render: (r) => cell(r.located) },
                {
                  key: "refutation",
                  title: "反证",
                  className: "col-word",
                  render: (r) => cell(r.refutation),
                },
                {
                  key: "timestamp",
                  title: "提交时间",
                  className: "col-time",
                  render: (r) => cell(r.timestamp),
                },
              ]}
            />
          </div>
        )}
      </ColumnShell>
    </>
  );
}
