/*
 * 库表登记面（DATAHYGIENE，2026-11-22）：已退役 / 已登记未启用两档。
 *
 * 这两档不是「这个工作区里有什么」，而是「这一档今天该怎么读」：
 * - `eval_results` 已退役（全仓 0 个写点、历史工作区全 0 行）—— 若把它当空表读，
 *   「没有评测」会被读成「评测 0 行」；
 * - `reprocess_requests` 未启用（写点 / 消费点 / 闸都在，只是没有一条请求真的跑过）
 *   —— 收工门 `unfinished_request_rows` 于是永远是 0，那是「这条队列没启用」，
 *   不是「闭环做完了」。
 *
 * 为什么默认不显示（业主 2026-12-11：「这种不用显示」）：上面那几句是维护者读的
 * 登记说明，不是用户读的工作区读数。它留在「本机」页最下面的开发者 / 诊断折叠区里，
 * 默认收起、点了才渲染正文 —— 与 `Table.tsx` 同一条纪律（机器键那类默认不许出现的
 * 东西不靠原生 `<details>` 藏，走「点开才渲染」），也与义务表的幂等键同一做法。
 * 后端读数一格没动（`readers.table_archive_reading()`），判据仍从它取数。
 */
import type { TableArchiveView } from "../types";

import { Badge } from "./Badge";
import { Card } from "./Card";
import { Table } from "./Table";
import { TriState } from "./TriState";

/** 折叠区展开后才渲染的正文：两档登记面 + 三态读数。 */
export function TableArchiveBody(props: { view: TableArchiveView }) {
  const view = props.view;
  return (
    <>
      <div class="readings">
        <b>库表档案（已退役 / 未启用）</b>{" "}
        <TriState
          tri={view.checked ? "computed" : "unreadable"}
          label="库表档案"
          reason={view.reason}
        />
      </div>
      {view.checked !== true ? (
        <div class="empty">
          {view.reason === "" ? "库表档案没读成（不是「没有退役表」）" : view.reason}
        </div>
      ) : (
        <>
          {view.retired.length === 0 ? (
            <div class="readings">没有已退役的表。</div>
          ) : (
            <Table
              rows={view.retired}
              empty="没有已退役的表。"
              columns={[
                {
                  key: "name",
                  title: "表",
                  render: (r) => (
                    <span>
                      <span class="mono">{r.name}</span>{" "}
                      <Badge
                        kind="badge-na"
                        text="已退役"
                        title="写侧一律拒；历史工作区里的那份文件仍按 RETIRED_TABLES 认得出、行照读 —— 它不再产出，所以「0 行」不是「评测过 0 条」"
                      />
                    </span>
                  ),
                },
                { key: "file", title: "文件", render: (r) => <span class="mono">{r.file}</span> },
                { key: "retired_at", title: "退役于" },
                { key: "why", title: "为什么退", render: (r) => r.why },
                { key: "how", title: "历史文件怎么读", render: (r) => r.how },
              ]}
            />
          )}
          {view.not_enabled.length === 0 ? (
            <div class="readings">没有「已登记、未启用」的表。</div>
          ) : (
            <Table
              rows={view.not_enabled}
              empty="没有「已登记、未启用」的表。"
              columns={[
                {
                  key: "name",
                  title: "表",
                  render: (r) => (
                    <span>
                      <span class="mono">{r.name}</span>{" "}
                      <Badge
                        kind="badge-pending"
                        text="未启用（0 行 ≠ 做完了）"
                        title="写点与消费点都在、闸也在，只是从来没有一条请求真的跑过 ⇒ 这一档的 0 是「没启用」，不是「全做完了」"
                      />
                    </span>
                  ),
                },
                { key: "since", title: "判于" },
                { key: "producers", title: "谁会写它", render: (r) => r.producers.join("、") },
                { key: "consumers", title: "谁会读它", render: (r) => r.consumers.join("、") },
                { key: "evidence", title: "证据" },
                { key: "to_enable", title: "要启用怎么做" },
              ]}
            />
          )}
        </>
      )}
    </>
  );
}

/** 开发者 / 诊断折叠区：默认收起，正文只在 `open` 时渲染。
 *
 * `open` 由页面持有（与 `Table` 的 `expandedKey` 同一形态：组件保持纯函数，判据才能
 * 在 node 里直接渲染、分别取「收起」与「展开」两份样本）。收起时页面的序列化文本里
 * 只有这张卡的标题与下面那一行提示，两档登记面的字一个都不出现。
 */
export function TableArchivePanel(props: {
  view: TableArchiveView;
  open: boolean;
  onToggle: (open: boolean) => void;
}) {
  return (
    <Card
      title="开发者 / 诊断"
      subtitle="默认收起：这里放的是维护者读的登记面，不是这个工作区的读数"
    >
      <details
        class="dev-diagnostics"
        data-dev-section="table-archive"
        open={props.open}
        onToggle={(ev) => {
          props.onToggle(ev.currentTarget.open);
        }}
      >
        <summary class="readings">
          {props.open ? "收起：维护者登记面" : "展开：维护者登记面（默认收起）"}
        </summary>
        {props.open ? <TableArchiveBody view={props.view} /> : null}
      </details>
    </Card>
  );
}
