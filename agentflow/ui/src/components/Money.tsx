/*
 * 花销读数：`usd === null` 显 `unknown`（不是 $0.00），`unknownCalls > 0` 附一句
 * "（N 次算不出价钱）"。这两条都是三态纪律在数字上的落点：
 * "算不出来"不许折成"花了零"。
 *
 * 可选的三栏（`calls` / `tokensIn` / `tokensOut`）也是三态：`null` 显 `unknown`。
 * Run 页把"检查点"与"事件求和"两个来源并排摆，用的就是这个组件（两次渲染）。
 */
export interface MoneyProps {
  usd: number | null;
  unknownCalls: number;
  calls?: number | null;
  tokensIn?: number | null;
  tokensOut?: number | null;
  label?: string;
}

/** 一个数字读数的通用写法：`null` ⇒ `unknown`（不折成 0）。 */
function num(value: number | null | undefined): string {
  return value === null || value === undefined ? "unknown" : String(value);
}

/**
 * 计数 / 数字读数的唯一写法（鲁棒 h：各页不许各写一套）。
 *
 * `null` / `undefined` ⇒ `unknown` —— "没读到"不许折成 0。页面要显示别的词
 * （例如"没读到"）时也只能在这里改一次，不许在页面里再抄一份。
 */
export function formatCount(value: number | null | undefined): string {
  return num(value);
}

/** 文本读数的唯一写法：空串 ⇒ `unknown`（"没写"与"没读到"在读数层是同一条口径）。 */
export function formatText(value: string | null | undefined): string {
  return value === null || value === undefined || value === "" ? "unknown" : value;
}

/**
 * 时刻的唯一写法（`checkpoint.at` 那一类）：盘上没写时区时把它标出来。
 *
 * 为什么要有这一档：同一页里 `ts` 是 `2026-11-19T18:20:43+08:00`，而检查点的 `at`
 * 是 `2026-11-19T18:20:44`（**没有时区**，`runs/<role>-*.json` 里就是这么写的）。
 * 两个格式并排印，读的人会把后者读成同一时区里的一刻 —— 它其实是"本机时刻但没标"。
 * 这一层不改盘上的值（改了就是编一个时区），只把"没写时区"这件事印出来。
 */
export function formatStamp(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") {
    return "unknown";
  }
  // ISO8601 的时区标记：末尾 `Z` 或 `±HH:MM` / `±HHMM`。
  return /(?:Z|[+-]\d{2}:?\d{2})$/.test(value) ? value : `${value}（盘上没写时区）`;
}

/**
 * 一笔金额的写法（`Money` 自己也用它）。
 *
 * 金额的写法只留这一处：散在各页里，同一个读数就会在「预算」页与「一趟详情」
 * 各写各的。页面要"只有字符串"的场合（`impact` 提示、表格里的一格）也走它。
 *
 * 精度只有一条口径（2026-12-15 业主「大额少位、小额保留 6 位」）：
 * - `|值| >= 1 USD`：2 位小数（到「分」）—— 预算 / 累计花销这类大数不再拖 6 位尾零；
 * - `|值| < 1 USD`：6 位小数（到「微元」）—— 单次调用这类小数仍能分出 0.000001。
 * 阈值只看绝对值（负数同一条规则）；判据 `test_webui_money_precision.py` 钉住这几档。
 */
export function formatUsd(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "unknown";
  }
  const digits = Math.abs(value) >= 1 ? 2 : 6;
  return `${value.toFixed(digits)} USD`;
}

/**
 * 一个比例读数的写法（`0..1` ⇒ 百分比；`null` ⇒ `unknown`）。
 *
 * 为什么也收在这里：预算页的"前缀缓存命中率"是 0..1 的比例，页面里再写一次
 * `toFixed` 就又多了一处数字写法（判据 `test_money_and_counts_are_formatted_in_one_place`
 * 钉的正是这件事）。`null` 是"算不出来"，不是 0%。
 */
export function formatRate(value: number | null | undefined): string {
  return value === null || value === undefined ? "unknown" : `${(value * 100).toFixed(2)}%`;
}

export function Money(props: MoneyProps) {
  const amount = formatUsd(props.usd);
  return (
    <span class="mono">
      {props.label === undefined ? null : `${props.label} `}
      {amount}
      {props.unknownCalls > 0 ? `（${props.unknownCalls} 次算不出价钱）` : ""}
      {props.calls === undefined ? null : ` · 调用 ${num(props.calls)} 次`}
      {props.tokensIn === undefined && props.tokensOut === undefined
        ? null
        : ` · tokens 进 ${num(props.tokensIn)} / 出 ${num(props.tokensOut)}`}
    </span>
  );
}
