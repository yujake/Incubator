/*
 * 义务表的「默认列」与「明细行」数据（纯函数，不 import preact、不碰 DOM）。
 *
 * 为什么单独一份：幂等键（`ObligationRow.key`，形如 `b-register@000014@<64 位 sha>`）
 * 默认占一整列，把表格撑宽、挤掉真正要看的「说明」。它在盘上的用途只有排障：
 * 去重（`obligations._register_item_by_key` 同键不重开）、对账（`registration_digest`
 * 按前缀归族）与判据取样 —— 用户读义务时不需要它。所以默认列里没有它，只在
 * 点开一行的明细里给一行「幂等键（排障用）」+ 复制按钮。
 *
 * 这里只产出数据（列定义、明细行），渲染在 `components/Table.tsx` /
 * `components/ObligationDetail.tsx`。判据可以在 node 里直接喂人造行，验
 * 「默认不出现 / 明细读得到 / 把那一列加回去必红」三条，不必起浏览器。
 */
import type { Column } from "./components/Table";
import type { ObligationRow } from "./types";

/** 「说明」列默认显示多少字符（完整正文由展开控件给出，数据在 `row.detail`）。 */
export const NOTE_SHOWN_CHARS = 96;

/** 明细里能给用户 / 排障人看的行：标签 + 值 + 是否等宽 + 是否给复制按钮。 */
export interface ObligationDetailLine {
  label: string;
  value: string;
  mono: boolean;
  copy: boolean;
}

/** 明细里那一行的标签逐字如此（判据按它找）。 */
export const DETAIL_KEY_LABEL = "幂等键（排障用）";

/** 父台账号为空时的词（与后端 `readers.OBLIGATION_FRAMEWORK_OPEN` 同一句）。 */
export const FRAMEWORK_OPEN_WORD = "框架开项";

/** 读不出出生号时的词。 */
export const UNRECORDED_WORD = "未记";

function shown(value: string): string {
  return value === "" ? "unknown" : value;
}

function valueOr(value: string, fallback: string): string {
  return value === "" ? fallback : value;
}

/** 投给谁的徽标词；`instance` 不印（收件实例那一格已经回答了它）。 */
function addressedBadge(addressed: string): string {
  if (addressed === "parent") return "父台账号代收";
  if (addressed === "unowned") return "没人收";
  if (addressed === "unknown") return "判不了";
  return "";
}

/** 父台账号那一格的显示：码 / 框架开项 / 未记（老行）。 */
export function parentCell(row: ObligationRow): { text: string; kind: string } {
  const kind = row.parent_kind === undefined ? "" : row.parent_kind;
  const code = row.parent_code === undefined ? "" : row.parent_code;
  if (kind === "framework") return { text: FRAMEWORK_OPEN_WORD, kind };
  if (kind === "instance" && code !== "") return { text: code, kind };
  return { text: `${UNRECORDED_WORD}（老行）`, kind: kind === "" ? "unresolved" : kind };
}

/** 收件实例那一格的文字：出生号（名册名）+ 异常徽标。 */
export function recipientCellText(row: ObligationRow): string {
  const code = row.recipient_code === undefined ? "" : row.recipient_code;
  const name = row.recipient_code_name === undefined ? "" : row.recipient_code_name;
  const badge = addressedBadge(row.addressed === undefined ? "" : row.addressed);
  const head = code === "" ? UNRECORDED_WORD : code;
  const named = name !== "" && name !== code ? `（${name}）` : "";
  return badge === "" ? head + named : `${head}${named} · ${badge}`;
}

/** 父台账号那一格的文字：出生号（名册名）/ 框架开项 / 未记（老行）。 */
export function parentCellText(row: ObligationRow,
                               frameworkWord: string = FRAMEWORK_OPEN_WORD): string {
  const cell = parentCell(row);
  if (cell.kind === "framework") return frameworkWord;
  const code = row.parent_code === undefined ? "" : row.parent_code;
  const name = row.parent_code_name === undefined ? "" : row.parent_code_name;
  if (cell.kind === "instance" && name !== "" && name !== code) {
    return `${cell.text}（${name}）`;
  }
  return cell.text;
}

/**
 * 一行的 `data-*`：判据取样读这里，页面主显示不读它。
 *
 * 原值（`parent_task_id` / `recipient_instance`）一个都不改写：父台账号的空与
 * 收件实例的地址仍是盘上那一份，页面只是不再把它们当身份上屏。
 */
export function obligationRowAttrs(row: ObligationRow): Record<string, string> {
  const cell = parentCell(row);
  return {
    "data-obligation-task-id": row.task_id,
    "data-recipient-code": row.recipient_code === undefined ? "" : row.recipient_code,
    "data-recipient-label": row.recipient_instance === undefined
      ? "" : row.recipient_instance,
    "data-recipient-source": row.recipient_code_source === undefined
      ? "" : row.recipient_code_source,
    "data-addressed": row.addressed === undefined ? "" : row.addressed,
    "data-parent-task-id": row.parent_task_id === undefined ? "" : row.parent_task_id,
    "data-parent-code": row.parent_code === undefined ? "" : row.parent_code,
    "data-parent-kind": cell.kind,
    "data-item-close": row.item_close === undefined ? "" : row.item_close,
    "data-wake-task-id": row.wake_task_id === undefined ? "" : row.wake_task_id,
  };
}

/** 项状态那一格的悬停文字：收口与叫醒行在这里，不占独立列。 */
export function itemStateTitle(row: ObligationRow): string {
  const close = row.item_close === undefined ? "" : row.item_close;
  const wake = row.wake_task_id === undefined ? "" : row.wake_task_id;
  const opened = row.opened_at === undefined ? "" : row.opened_at;
  return `收口：${close === "" ? "未收口" : close}；`
    + `叫醒行：${wake === "" ? "没叫醒过" : wake}；`
    + `开项：${opened === "" ? "未记" : opened}`;
}

/**
 * 义务表的默认列。
 *
 * 刻意不包含 `key` 那一列：它是机器键，占宽且用户读不懂。反真空的钩子不在产品里
 * —— 判据自己把 `{ key: "key", title: "幂等键" }` 加回来，证明「默认视图里没有它」
 * 这条断言真的承重。
 *
 * 收口（`item_close`）与叫醒行（`wake_task_id`）并进「项状态」的悬停；投给谁
 * （`addressed`）变成收件实例那一格的徽标。三列都不再单列 —— 它们在这张表上
 * 82/82 恒空（收口只在 done 行有值、叫醒行全盘只出现过 1 次且义务已收口）。
 */
export function obligationColumns(
  frameworkWord: string = FRAMEWORK_OPEN_WORD,
): Array<Column<ObligationRow>> {
  return [
    { key: "family", title: "族" },
    {
      key: "recipient_instance",
      title: "收件实例（投给谁）",
      mono: true,
      cellTitle: (r) => (r.recipient_code_why === undefined ? "" : r.recipient_code_why),
      render: (r) => recipientCellText(r),
    },
    {
      key: "parent_task_id",
      title: "父台账号",
      mono: true,
      cellTitle: (r) => (r.parent_why === undefined ? "" : r.parent_why),
      render: (r) => parentCellText(r, frameworkWord),
    },
    {
      key: "item_state",
      title: "项状态",
      cellTitle: (r) => itemStateTitle(r),
      render: (r) => (r.item_state === "" ? "unknown" : r.item_state),
    },
    {
      key: "detail",
      title: "说明",
      className: "col-note",
      clip: NOTE_SHOWN_CHARS,
      render: (r) => (r.detail === "" ? "—" : r.detail),
    },
  ];
}

/**
 * 点开一行之后看到的那几行。
 *
 * 「幂等键（排障用）」只在这里出现：用户默认读义务不需要它；排障时（同一个任务
 * 重复开项 / 对账对不上 / 判据要取证）才需要把这一串原样抄走，所以它带复制。
 * 身份两格与父台账号的原值也只在明细里出现（默认列只给出生号）。
 */
export function obligationDetail(row: ObligationRow): ObligationDetailLine[] {
  const code = row.recipient_code === undefined ? "" : row.recipient_code;
  const name = row.recipient_code_name === undefined ? "" : row.recipient_code_name;
  const label = row.recipient_instance === undefined ? "" : row.recipient_instance;
  const parentCode = row.parent_code === undefined ? "" : row.parent_code;
  const parentTask = row.parent_task_id === undefined ? "" : row.parent_task_id;
  const key = row.key === undefined ? "" : row.key;
  const close = row.item_close === undefined ? "" : row.item_close;
  const wake = row.wake_task_id === undefined ? "" : row.wake_task_id;
  return [
    { label: "任务号", value: shown(row.task_id), mono: true, copy: false },
    {
      label: "收件实例（出生号）",
      value: valueOr(code, UNRECORDED_WORD),
      mono: true,
      copy: code !== "",
    },
    {
      label: "收件实例（名册名 / 地址）",
      value: shown(name !== "" ? name : label),
      mono: true,
      copy: false,
    },
    {
      label: "收件实例（为什么是它）",
      value: shown(row.recipient_code_why === undefined ? "" : row.recipient_code_why),
      mono: false,
      copy: false,
    },
    {
      label: "父台账号（出生号）",
      value: valueOr(parentCode, parentCell(row).text),
      mono: true,
      copy: parentCode !== "",
    },
    {
      label: "父台账号（任务号，排障用）",
      value: shown(parentTask),
      mono: true,
      copy: parentTask !== "",
    },
    {
      label: "父台账号（为什么空）",
      value: shown(row.parent_why === undefined ? "" : row.parent_why),
      mono: false,
      copy: false,
    },
    { label: "投给谁", value: shown(row.addressed), mono: false, copy: false },
    {
      label: "收口",
      value: valueOr(close, "未收口"),
      mono: false,
      copy: false,
    },
    {
      label: "叫醒行",
      value: valueOr(wake, "没叫醒过"),
      mono: true,
      copy: wake !== "",
    },
    { label: "开项时间", value: shown(row.opened_at), mono: true, copy: false },
    {
      label: DETAIL_KEY_LABEL,
      value: shown(key),
      mono: true,
      copy: key !== "",
    },
  ];
}
