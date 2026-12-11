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

function shown(value: string): string {
  return value === "" ? "unknown" : value;
}

/**
 * 义务表的默认列。
 *
 * 刻意不包含 `key` 那一列：它是机器键，占宽且用户读不懂。反真空的钩子不在产品里
 * —— 判据自己把 `{ key: "key", title: "幂等键" }` 加回来，证明「默认视图里没有它」
 * 这条断言真的承重。
 */
export function obligationColumns(): Array<Column<ObligationRow>> {
  return [
    { key: "family", title: "族" },
    {
      key: "recipient_instance",
      title: "收件实例",
      mono: true,
      render: (r) => (r.recipient_instance === "" ? "—（角色地址）" : r.recipient_instance),
    },
    {
      key: "parent_task_id",
      title: "父台账号",
      mono: true,
      render: (r) => (r.parent_task_id === "" ? "—（没有父）" : r.parent_task_id),
    },
    { key: "item_state", title: "项状态" },
    { key: "item_close", title: "收口", render: (r) => (r.item_close === "" ? "—" : r.item_close) },
    {
      key: "wake_task_id",
      title: "叫醒行",
      mono: true,
      render: (r) => (r.wake_task_id === "" ? "—（没叫醒过）" : r.wake_task_id),
    },
    { key: "addressed", title: "投给谁" },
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
 */
export function obligationDetail(row: ObligationRow): ObligationDetailLine[] {
  return [
    { label: "任务号", value: shown(row.task_id), mono: true, copy: false },
    { label: "开项时间", value: shown(row.opened_at), mono: true, copy: false },
    {
      label: DETAIL_KEY_LABEL,
      value: shown(row.key),
      mono: true,
      copy: row.key !== "",
    },
  ];
}
