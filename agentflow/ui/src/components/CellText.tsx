/*
 * 正文格：一格一行、超宽单行省略号，全文在悬停里（2026-12-12，真机 my-research-3
 * 的证据链页：「猜想与反例」那一栏的中文列名与单元格被压成一列一个字）。
 *
 * 为什么裁的是里层这个 span 而不是 `td`：自动表格布局里 `max-width` 放在 `td` 上
 * 不保证生效（Chrome 常常直接忽略），于是"省略号"退化成"整张表被撑宽"。
 * `inline-block` 上的 `max-width` 是可靠的 —— 裁在这里，td 只管给一个下限宽度
 * （`theme/app.css` 的 `td.col-text`）。
 *
 * 与 `Table.tsx` 的分工：`cell()` 管三态与对象上屏（读不到 ⇒ unknown，对象 ⇒ JSON），
 * 这一层只管排版；全文仍逐字取自 `cell()`，不改一个字符。
 */
import { cell } from "./Table";

export function CellText(props: { value: unknown }) {
  const text = cell(props.value);
  return (
    <span class="cell-text" title={text}>
      {text}
    </span>
  );
}
