/*
 * 泛型表：`columns[].key` 受 `keyof T` 约束 ⇒ 列名不可能写成不存在的键。
 * 这是"类型层对齐"的最便宜一档（对齐判据 E：`tsc --noEmit`）。
 *
 * 三态纪律在单元格上也成立：`null` / `undefined` / 空串一律渲染成 `unknown`
 * （不是 `0`、不是空、不是 `false`）。"这一格没读到"与"这一格是零"在读数上
 * 必须分得开 —— 后端把读不到的东西写成 `None`，前端不许在最后一跳把它折平。
 *
 * 两件事在这一层：
 *
 * 1. `clip`：长正文（例如义务的「说明」）默认只显示前 N 字，`<details>` 展开全文。
 *    展开是浏览器原生的披露控件，不引入受控状态；机器键那类"默认不许出现"的东西
 *    不靠它藏 —— 那种走 `detail`（点开一行才渲染，默认视图里连文字都没有）。
 * 2. `detail` + `expandedKey`：点开一行时在下面追加一行明细。展开状态由调用方
 *    （`PagedTable`）持有，本组件保持纯函数，判据才能在 node 里直接渲染并取样文本。
 */
import type { ComponentChildren } from "preact";

export interface Column<T> {
  key: keyof T;
  title: string;
  /** 自定义单元格（不给就按 `cell()` 的通用读法渲染）。 */
  render?: (row: T) => ComponentChildren;
  /** 这一列不加粗展示（机器号、实例码、题名里的标识符）。 */
  mono?: boolean;
  /** 这一列额外挂的 class（列宽 / 换行策略在 `theme/app.css` 里定）。 */
  className?: string;
  /** 长正文默认只显示这么多字符（剩下的由「展开全文」给出）。 */
  clip?: number;
  /** 整格的悬停文字（给并进这一格的读数用：收口 / 叫醒行 / 来源）。 */
  cellTitle?: (row: T) => string;
}

export interface TableProps<T> {
  rows: T[];
  columns: Array<Column<T>>;
  /** 空态那句话（必须是"读到了、里面是 0 行"，不是"没查成"）。 */
  empty: string;
  /** 一行的稳定键（点开明细时用来记住哪一行开着）。 */
  rowKey?: (row: T) => string;
  /** 行级 `data-*`（判据取样用；不改写任何显示值）。 */
  rowAttrs?: (row: T) => Record<string, string>;
  /** 点开一行之后追加的那一行明细（不给 ⇒ 这一行不可点开）。 */
  detail?: (row: T) => ComponentChildren;
  /** 当前展开的那一行的键（由调用方持有；默认视图里不给 = 全部收起）。 */
  expandedKey?: string | null;
  /** 点一行 / 键盘回车时切换展开。 */
  onToggleRow?: (key: string) => void;
}

/** 一个单元格的通用读法：读不到 ⇒ `unknown`（三态，不折成 0 / 空 / false）。 */
export function cell(value: unknown): string {
  if (value === null || value === undefined) {
    return "unknown";
  }
  if (typeof value === "string") {
    return value === "" ? "unknown" : value;
  }
  if (typeof value === "boolean") {
    return value ? "true" : "false";
  }
  if (Array.isArray(value)) {
    return value.length === 0 ? "（空表）" : value.map((x) => cell(x)).join("、");
  }
  if (typeof value === "object") {
    // R90：对象不许落到 `String(value)` —— 那会印出 `[object Object]`（本机实测：
    // Mathlib 探针那一格就是这样上的屏）。JSON 至少是真的读数，读得懂。
    return JSON.stringify(value);
  }
  return String(value);
}

/** 一格里放的是**别人写的 markdown 正文**时用它：把强调记号去掉再上屏（R93）。
 *
 * 为什么要有这一档：交接手稿的 `summary` / `body` 是各角色自己写的 markdown
 * （本机实测：产物页那两列里就有 `**…**`）。表格里印 markdown 记号 = 读者看到一堆
 * 星号；而"去掉记号"只是**排版**选择，正文一个字都不改（盘上那份原件照旧）。
 * 与 `cell()` 的分工：`cell()` 管三态（读不到 ⇒ `unknown`），`plain()` 管排版。
 */
export function plain(value: unknown): string {
  return cell(value).replace(/\*\*([^*\n]+)\*\*/g, "$1");
}

/** 一格「没有正文」时的显示：`—`（**不是** `unknown`）。
 *
 * 为什么不能借 `unknown`：`cell()` 的 `unknown` 专指"这一格没读到"（三态里那一档）。
 * 而"这一格没有正文可给"（例如内容级判据过了、没有要说的细节）**不是**没读到 ——
 * 把它印成 `unknown` 会让同一行自相矛盾（结论：过了 / 读数：unknown）。
 *
 * 与 `cell()` 的分工：
 * - `cell()` 管"读不到" ⇒ `unknown`（三态那一档，读的人知道该去查为什么没读到）；
 * - `blank()` 管"没有正文" ⇒ `—`（这一格本来就不该有字，不必去查）。
 * 两个词分得开，读的人才分得开这两件事；空/缺 ≠ 没查成，这条就是 `blank()` 的全部理由。
 */
export function blank(value: unknown): string {
  if (value === null || value === undefined) {
    return "—";
  }
  if (typeof value === "string") {
    return value.trim() === "" ? "—" : value;
  }
  return cell(value);
}

/**
 * 台账身份格（实例级绝对编码）的上屏：后端已经把四档折成一句 `*_word` 与一个机器档
 * `*_tri`（`readers._code_cell_fields` 一处定），这里只按档上样式，不再自己判档。
 *
 * 为什么页面不自己判档：判"盘上这一格在不在"要读原始行，而页面只拿到读模型 ——
 * 读模型给老行补过空串之后，页面再也分不出"老行没有这一格"与"这一档没记"。
 * 所以词在后端定、页面照印。`task_id` / 名册名 / `producer` 一个都不许拿来顶：
 * 那三格是记录与展示，身份只有实例级绝对编码。
 *
 * 词为空时不印空串（那正是"读不到"的样子）：印「读不到（这一格没有上屏词）」，
 * 把"后端漏给词"变成看得见的一句话。
 */
export function IdentityCell(props: { tri: string; word: string }) {
  if (props.tri === "recorded" && props.word !== "") {
    return <span class="mono">{props.word}</span>;
  }
  return (
    <span class="tri-reason">
      {props.word === "" ? "读不到（这一格没有上屏词）" : props.word}
    </span>
  );
}

/** 长正文：默认前 N 字 + 原生的「展开全文」（点击不会连带展开行明细）。 */
function ClipCell(props: { text: string; limit: number }) {
  return (
    <details
      class="cell-clip"
      data-detail-clip={String(props.limit)}
      data-detail-shown={String(props.limit)}
      data-detail-total={String(props.text.length)}
      onClick={(ev) => {
        ev.stopPropagation();
      }}
    >
      <summary>
        {props.text.slice(0, props.limit)}…
        <span class="clip-more">展开全文</span>
      </summary>
      <span class="clip-full">{props.text}</span>
    </details>
  );
}

function ColumnCell<T>(props: { row: T; column: Column<T> }) {
  const col = props.column;
  const raw = col.render === undefined ? cell(props.row[col.key]) : col.render(props.row);
  let body: ComponentChildren = raw;
  if (col.clip !== undefined && typeof raw === "string" && raw.length > col.clip) {
    body = <ClipCell text={raw} limit={col.clip} />;
  } else if (col.mono && typeof raw === "string") {
    body = <span class="mono">{raw}</span>;
  }
  return (
    <td key={String(col.key)} data-col={String(col.key)} class={col.className}
      title={col.cellTitle === undefined ? undefined : col.cellTitle(props.row)}>
      {body}
    </td>
  );
}

export function Table<T>(props: TableProps<T>) {
  if (props.rows.length === 0) {
    return <div class="empty">{props.empty}</div>;
  }
  const keyOf = (row: T, index: number): string => (
    props.rowKey === undefined ? String(index) : props.rowKey(row)
  );
  return (
    <table class="grid">
      <thead>
        <tr>
          {props.columns.map((col) => (
            <th key={String(col.key)} data-col={String(col.key)} class={col.className}>
              {col.title}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {props.rows.map((row, i) => {
          const rowId = keyOf(row, i);
          const open = props.detail !== undefined && props.expandedKey === rowId;
          const clickable = props.detail !== undefined && props.onToggleRow !== undefined;
          const toggle = (): void => {
            if (clickable) {
              props.onToggleRow?.(rowId);
            }
          };
          return [
            <tr
              key={`${rowId}:row`}
              {...(props.rowAttrs === undefined ? {} : props.rowAttrs(row))}
              data-row-key={rowId}
              data-expanded={open ? "true" : "false"}
              class={clickable ? "row-openable" : undefined}
              tabIndex={clickable ? 0 : undefined}
              aria-expanded={clickable ? open : undefined}
              onClick={clickable ? toggle : undefined}
              onKeyDown={clickable ? (ev) => {
                if (ev.key === "Enter" || ev.key === " ") {
                  ev.preventDefault();
                  toggle();
                }
              } : undefined}
            >
              {props.columns.map((col) => (
                <ColumnCell row={row} column={col} />
              ))}
            </tr>,
            open ? (
              <tr key={`${rowId}:detail`} class="grid-detail-row" data-detail-row={rowId}>
                <td colSpan={props.columns.length} class="grid-detail">
                  {props.detail?.(row)}
                </td>
              </tr>
            ) : null,
          ];
        })}
      </tbody>
    </table>
  );
}

/** 一格"按 X 拆解"的桶（`tokenmeter.by_role` / `by_scope` 的一格，四格读数都收成串）。 */
export interface BucketRow {
  name: string;
  usd: string;
  tokens: string;
  entries: string;
  attempts: string;
}

/**
 * 把 `{名字: {tokens, usd, entries, attempts}}` 摊成表格行。
 *
 * 为什么抽到这里：`pages/Live.tsx` 与 `pages/Budget.tsx` 都要这张表，各写一份就会
 * 漂 —— 漂了没有任何地方会报错（两页各印一张看起来都正常的表）。四格都从 `cell()`
 * 走，于是"读不到"仍是 `unknown`，不会被折成 0。
 */
export function buckets(rec: Record<string, unknown>): BucketRow[] {
  return Object.keys(rec)
    .sort()
    .map((name) => {
      const one = (rec[name] ?? {}) as Record<string, unknown>;
      return {
        name,
        usd: cell(one.usd),
        tokens: cell(one.tokens),
        entries: cell(one.entries),
        attempts: cell(one.attempts),
      };
    });
}
