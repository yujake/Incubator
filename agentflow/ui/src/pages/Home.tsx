/*
 * 首页 = 对话（用户和主控的对话不该只做成"一句话启动任务"，应该能对话 ——
 * 所以这一页把前端做成对话框）。
 *
 * 这一页把"跟系统说话"收进**一个输入框**，按当刻状态自动选路，并把"这一下会做什么"
 * 写在按钮旁边（四处，逐条对应一条真端点）：
 *
 * | 当刻状态 | 这一句话会走到哪 |
 * |---|---|
 * | 有提问在等回答 | `POST /answer`（qid + 这一句当自由回答） |
 * | 这一段会话的循环还在盘上跑 | `POST /api/task` 插话（下一步开头读到，不打断当前步） |
 * | 循环不在了、这一段有原来的任务 | 先 `POST /api/task` 记进收件箱，再 `POST /api/run` 带 `sid` + `resume` 唤醒它 |
 * | 还没有会话（或选了"新的一段"） | `POST /api/run` 起一趟 |
 *
 * 「循环还在跑」读的是 `GET /api/live` 的 `running`（`stopctl.running_loops` 的会话面），
 * 它是**进程/会话面**的读数，不是名册卡那一格代理三态：挂机（待机）的那一趟循环仍然
 * 活着（进程在、只是这一拍不调模型），所以这一页不说「主控在飞」—— 那句话该由三态说。
 *
 * 来回那一段由后端 `GET /api/chat` 逐条给（投影口径见 `readers.chat_face` 的 docstring）：
 * 用户的线与主控的线分列，团队动态（别的角色在频道里说的话）默认折起来、可展开。
 *
 * 三态纪律：这一页不把"没查成"画成"没有" —— 会话面读不出来显 `TriState` + 理由；
 * 没有会话显"还没有会话（合法初态）"；提问在等回答时显它阻塞了哪一趟。
 *
 * 为什么续跑要带**原来那句话**：`agent_loop.resume_messages` 按"role 相同 + task 原文
 * 相同 + 是全新开始"挑重建窗口，换了任务就是另一趟（`--resume` 会以指纹不符拒掉）。
 * 收件箱那一段是**现读**的，所以刚说出口的那句话正好落在 M 醒来的第一步里。
 */
import { useState } from "preact/hooks";

import { api, postAnswer, postInterject, postRun } from "../api";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { ConfirmButton } from "../components/ConfirmButton";
import { ErrorBlock, faceOfError, faceOfOutcome, faceOfWrite } from "../components/ErrorBlock";
import type { ErrorFace } from "../components/ErrorBlock";
import { CachePanel } from "../components/PromptCache";
import { formatUsd } from "../components/Money";
import { Table, cell } from "../components/Table";
import { TriState, isUnreadable } from "../components/TriState";
import { useFace, useLive } from "../live";
import type { ChatLine, PendingQuestion, RunRow, StateSnapshot } from "../types";

/** 这条待答问题正被哪一趟等（`RunRow.waiting_on` 里有它的 qid）。 */
function blockedRun(snapshot: StateSnapshot, q: PendingQuestion): RunRow | null {
  for (const run of snapshot.runs) {
    if (run.sid === q.sid && run.waiting_on.includes(q.qid)) {
      return run;
    }
  }
  return null;
}

/** 绝对编号那一格印什么：`A · t-000002` 的右半边（三档来源见 `ChatLine.task_id_source`）。
 *
 * - `event`：事件自己记着编号 ⇒ 正常印（`t-000002`），不加括注；
 * - `inherited`：老事件没记，从本段同一岗唯一那一趟的 `agent_run_start` 回填的
 *   （`readers._single_run_start_ids`）⇒ 编号照印，另加一个括注当记号，让读的人
 *   知道这一格不是这条事件自己记的；
 * - `interjection`：插话没有台账号，它有自己的编号 `i-NNNNNN`（`readers._chat_line`
 *   的 `agent_interjection` 那一支）⇒ 编号照印，括注「（插话编号）」把"这不是台账号"
 *   说清楚 —— 与 `event` 同形却不加括注，读者会把它当成某一趟的台账号；
 * - `missing`（以及认不出的来源）：明写「（未记录编号）」—— 留空会被读成"这个代理
 *   没有编号"，那是另一句话；也不许替它编一个。
 */
function idCell(taskId: string, source: string): string {
  if (source === "event") {
    return taskId === "" ? "（未记录编号）" : taskId;
  }
  if (source === "inherited") {
    return taskId === "" ? "（未记录编号）" : `${taskId}（承自本趟起跑）`;
  }
  if (source === "interjection") {
    // 插话没有台账号，但它有自己的编号：印它，并标清这不是台账号。
    return taskId === "" ? "（未记录编号）" : `${taskId}（插话编号）`;
  }
  return "（未记录编号）";
}

/** 角色那一格印什么：`A · t-000002` 的左半边（三档来源见 `ChatLine.role_source`）。
 *
 * - `event`：事件自带角色 ⇒ 原样印（`A`）；
 * - `from`：`agent_message` 那条记录只写了发件人 `from`，读侧（`readers._chat_role`）
 *   用它补齐 ⇒ 角色照印，另加括注说清这一格是读侧补的（不是这条事件自己记的）；
 * - `missing`（以及认不出的来源）：明写「（未记录角色）」，不留空、也不猜一个。
 */
function roleCell(role: string, source: string): string {
  if (source === "event") {
    return role === "" ? "（未记录角色）" : role;
  }
  if (source === "from") {
    return role === "" ? "（未记录角色）" : `${role}（承自发件人）`;
  }
  if (source === "to") {
    // 插话是"用户对主控说的话"：角色那一格是**收件人**，不是说话人。
    return role === "" ? "（未记录角色）" : `${role}（收件人）`;
  }
  return "（未记录角色）";
}

/** 一条对话线（`谁来的一行 + 正文`）。
 *
 * 头一行除了谁说的，还要印"哪个角色、哪个绝对编号"（「全面接入」那条口径）：
 * 两条对话线的壳里本来就有这两个键，页面若不印，"谁在说话、哪一趟"在屏幕上就
 * 看不见。用户那几条线也照印：它们的 `role` 是
 * "这句话属于哪一趟的角色"，`task_id` 就是那一趟的号 —— 与后端给的口径一致。
 */
function Line(props: { line: ChatLine }) {
  const l = props.line;
  const who = l.who === "user" ? "你" : l.who === "conductor" ? "主控" : "团队";
  const cls = l.who === "user" ? "chat-user" : l.who === "conductor" ? "chat-m" : "chat-team";
  return (
    <div class={`chat-line ${cls}${l.run_empty === true ? " chat-empty-run" : ""}`}>
      <div class="readings">
        <b>{who}</b>
        <span class="tri-reason"> {l.title}</span>
        {/* 这一条属于第几趟（`ChatLine.run_seq` 由 `readers._chat_run_pairs` 现算）：
            同一秒、同一岗、同一个编号的两条交付（一条 5 步、一条 0 步）只靠角色与编号
            分不开 —— 页面上必须答得出"这是哪一趟"。不适用于"那一趟"的线（插话 / 提问 /
            留言 / 配不上起跑事件的收工）是 `null`，这时什么都不印，也不替它猜一个趟次。 */}
        {l.run_seq === null ? null : (
          <span class="mono"> 第 {l.run_seq} 趟</span>
        )}
        {" "}
        <span class="mono">{roleCell(l.role, l.role_source)}</span>
        <span class="tri-reason"> · </span>
        <span class="mono">{idCell(l.task_id, l.task_id_source)}</span>
        {" "}
        <span class="mono tri-reason">{l.ts}</span>
        {l.clipped ? <span class="tri-reason">（正文截断过）</span> : null}
      </div>
      {/* 这一趟的来历（`ChatLine.run_note` 由 `readers._chat_trip_note` 现算）：印在正文
          前面 —— "第 1 趟，这一趟从「…」开始，共 5 步。" 或空跑那句。它是读侧的一句注解，
          不是交付原文（原文在下面那个 `chat-body` 里，逐字不动）。非交付 / 配不上起跑
          事件时是空串，这时什么都不印。 */}
      {l.run_note === "" ? null : <div class="tri-reason">{l.run_note}</div>}
      <div class="chat-body">{l.text === "" ? "（这一条没有正文）" : l.text}</div>
      {l.options === undefined || l.options.length === 0 ? null : (
        <div class="opts">
          {l.options.map((o, i) => (
            <span class="opt" key={`${l.index}-${i}`}>
              <span class="mono">{o.label}</span>
              {o.description === "" ? null : <span class="desc">{o.description}</span>}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

/** 一条待答问题（全局面板上的一格）。
 *
 * 锚点带**会话号 + 问题号**两样：`qid` 只在会话内唯一（`sessions` 每段各自从 q0001
 * 起编），只按 qid 定位会撞；判据 `test_pending_list_is_never_filtered_by_session`
 * 钉着这一条。回答也一律带**这一条自己的** `sid`（不许拿当前选中的会话去顶）。
 */
function PendingBlock(props: {
  q: PendingQuestion;
  snapshot: StateSnapshot;
  busy: boolean;
  onAnswer: (q: PendingQuestion, selected: string[]) => void;
}) {
  const run = blockedRun(props.snapshot, props.q);
  return (
    <div class="chat-line" id={`q-${props.q.sid}-${props.q.qid}`}>
      <div class="readings">
        <b>主控在问</b> 会话 <span class="mono">{props.q.sid}</span> · 问题号{" "}
        <span class="mono">{props.q.qid}</span> · 谁问的 <span class="mono">{props.q.role}</span>
        {run === null ? null : <Badge kind="badge-fail" text="正阻塞一趟" />}
      </div>
      <div class="chat-body">{props.q.text}</div>
      {props.q.options.length === 0 ? (
        <div class="readings tri-reason">
          这条问题没有给选项（自由作答；「空表」是读到了 0 个选项）—— 用下面那个框回。
        </div>
      ) : (
        <div class="opts">
          {props.q.options.map((opt, i) => (
            <button
              class="btn"
              type="button"
              key={`${props.q.qid}-${i}`}
              disabled={props.busy}
              onClick={() => {
                props.onAnswer(props.q, [opt.label]);
              }}
            >
              {opt.label}
              {opt.description === "" ? "" : `（${opt.description}）`}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** 会话来源那一格的人话（码表见 `CURRENT_SOURCES`：cli / newest_session / none）。 */
function sourceWord(source: string): string {
  if (source === "cli") return "";
  if (source === "newest_session") return "自动取最近一场";
  if (source === "none") return "（盘上还没有会话）";
  return source;
}

export function Home() {
  const live = useLive();
  const snapshot = live.snapshot;
  const [target, setTarget] = useState("");
  const [text, setText] = useState("");
  const [team, setTeam] = useState(false);
  const [busy, setBusy] = useState(false);
  // 一次写动作的结局（成功回执或失败异常）归一成一块：`ErrorBlock` 只在失败时
  // 把状态码 / 后端档名 / how_to_fix 一起摆出来（鲁棒 e）。
  const [feed, setFeed] = useState<ErrorFace | null>(null);
  // 答完之后"它不会自己动"这件事（AUDIT F13）：记下刚答的那一条（会话号 + 问题），
  // 于是页面能如实说「回答已记录」，并在那一趟**没在跑**时给出「继续」按钮。
  // 为什么不是自动续跑：续跑就是 `POST /api/run`，会真花预算 —— 本页的另一条铁律是
  // 「会花钱的两条（起一趟 / 续跑）走两次确认」（见下面那个 `ConfirmButton`）。
  // 自动续跑 = 用户点一个"提交回答"的按钮，系统却在后台起一趟模型调用：那是把人
  // 没按过的钱花掉。所以选「明示 + 按钮」：回答一定记下了，接着干与否由人按。
  const [answered, setAnswered] = useState<{ sid: string; qid: string } | null>(null);
  // 只读档：写按钮直接禁用并写出理由（鲁棒 f）。
  const readOnly = live.writesAllowed === false;
  const writesWhy = readOnly ? live.writesReason : "";
  // 「当前会话」由服务端交代（`serve(sid=…)` ← `start --watch --project P` 定的那个号）。
  // 只在它**真的在盘上**时才拿它当默认选中项（`current.found`）：命令行先起网页、
  // 再开跑的那一刻这一段会话文件还不存在，此时硬钉一个空会话会让对话面报
  // 「没查成」—— 而那其实是「还没有会话（合法初态）」。
  const pinnedSid =
    snapshot !== null && snapshot.current.found ? snapshot.current.sid : "";
  // 选了哪一段就取哪一段；没选（`target` 空）就跟着服务端交代的当前会话走。
  // 切换时 `onChange` 会调 `chat.reload()`（`useFace` 的依赖只有流版本与 tick，
  // 不包含闭包 —— 见 `live.tsx` 那段说明），所以这里换值必须配一次显式重取。
  const sessionParam = target === "" ? pinnedSid : target;
  const chat = useFace(() => api.getChat(sessionParam));
  const liveFace = useFace(() => api.getLive());
  const budgetFace = useFace(() => api.getBudget());

  if (snapshot === null) {
    return (
      <Card
        title="读数"
        right={<TriState tri="unreadable" reason={live.problem} label="工作区读数" />}
      >
        <span class="readings">正在读盘……（还没读到就是「还没读到」，不是「空工作区」）</span>
      </Card>
    );
  }

  const chatData = chat.data;
  const allLines = chatData === null ? [] : chatData.lines;
  const sid = chatData === null ? "" : chatData.sid;
  // `team` 那一档默认折起来（D-62）：它收的是"不是对你说的话"—— 主控的公共频道广播
  // （`to=ALL`，发给树上的人）、别的角色发给主控的私聊、别的角色的交付。改前主控的
  // 广播按发信人落进了「主控」那一档，于是派活通告被印成"主控对你说的话"。
  // 折起来不等于藏掉：勾上这个开关就把它们放出来，上面那行读数还会写现在折着几条。
  const lines = team ? allLines : allLines.filter((l) => l.who !== "team");
  const folded = allLines.length - lines.length;
  const sessions = chatData === null ? [] : chatData.sessions;
  // 待答问题是**全局**的（不按当前选中的会话过滤）：别的会话在等人回答也是事实，
  // 而且 qid 只在会话内唯一 —— 所以每一条各自带着自己的 sid 提交（判据同族）。
  const pending = snapshot.pending_questions;
  const firstQ = pending[0];
  // 这一段会话的循环还在不在盘上跑（`live_face.running` 的会话面）。
  // 刻意不叫 `running` 也不叫 `flying`：它读的既不是"代理三态"，也不是"名下有几件活"；
  // 它唯一决定的是这一句话走"插话"还是"续跑"（见上面那张表）。
  // READFIX-A：`stale_rows` 也要看 —— 改前只看 `running`，于是"盘上还有 7 条未收尾的
  // 循环记录"被写成「循环不在盘上」（假话）。
  // 2026-12-10：后半句不再断言"宿主进程已退出" —— 这一格拿不到 pid 就不许替它判死
  // （真机 my-research-2：pid 一直活着，而那句话写的是"已退出"）。
  const loopRows = liveFace.data === null
    ? []
    : [...liveFace.data.running, ...liveFace.data.stale_rows];
  const sidLoopRows = loopRows.filter((r) => r.sid === sid);
  const loopRunning = (liveFace.data === null ? [] : liveFace.data.running).some(
    (r) => r.sid === sid && (r.loop_state === "running" || (!r.loop_state && !r.stale_loop)),
  );
  // D9（2026-12-10）：宿主 pid 活着只说明宿主还在。这一趟已无活动（`inactive`）时
  // 不能再写「在跑」—— 它既不是"已退出"，也不是"还在推进"，它是未收口（记账债）。
  const loopInactive = (liveFace.data === null ? [] : liveFace.data.running).some(
    (r) => r.sid === sid && r.loop_state === "inactive",
  );
  const loopWord = loopRunning
    ? "在跑"
    : loopInactive
      ? "未收口（进程在但这一趟已无活动）"
      : sidLoopRows.length > 0
        ? `不在跑（盘上还有 ${sidLoopRows.length} 条未收尾的循环记录）`
        : "不在盘上（没有未收尾的循环记录）";
  // 刚刚答过的那一条（AUDIT F13）：它自己那一段的循环还在不在盘上、原来那句话是什么。
  // 为什么不拿当前选中的 `sid` 去顶：待答清单是**全局**的，用户完全可能在 A 段里
  // 答掉 B 段的问题 —— 用 `sid` 会去叫醒错的那一段（与回答本身带自己 sid 同一条纪律）。
  const answeredRunning =
    answered === null
      ? false
      : (liveFace.data === null ? [] : liveFace.data.running).some((r) => r.sid === answered.sid);
  const answeredTask =
    answered === null
      ? ""
      : (snapshot.runs.find((r) => r.sid === answered.sid && r.role === "M")?.task ?? "");
  // 续跑要用**这一段原来那句话**（见文件头那张表下面那段）：先看台账那一栏，
  // 再退回对话里第一条属于用户的线。
  const topRun = snapshot.runs.find((r) => r.sid === sid && r.role === "M");
  const originalTask =
    topRun !== undefined && topRun.task !== ""
      ? topRun.task
      : (allLines.find((l) => l.kind === "agent_run_start" && l.who === "user")?.text ?? "");
  // 预算寄存器没设时 total/remaining 是 null，但 source="unlimited" 说的是一个
  // 已知事实（无上限），不是「没读到」—— 别把它印成 unknown。
  const budgetUnlimited = budgetFace.data !== null && budgetFace.data.source === "unlimited";
  const newSession = target === "__new__";
  const mode =
    pending.length > 0 ? "answer"
      : newSession || sid === "" ? "start"
        : loopRunning ? "interject"
          : originalTask === "" ? "start" : "wake";

  const MODE_WORDS: Record<string, string> = {
    answer: `会把这句当回答提交给 ${firstQ === undefined ? "" : `${firstQ.sid}/${firstQ.qid}`}（走 /answer 那条写路径）`,
    interject: "会插话给正在跑的这一趟（下一步开头读到，不打断当前这一步）",
    wake: "先把这句话记进主控的收件箱，再用原来那句话唤醒这一段（续跑）—— 会花预算",
    start: newSession
      ? "会新起一趟（新的一段会话）—— 会花预算"
      : "还没有会话（或读不到原来的任务）⇒ 这一句会起一趟 —— 会花预算",
  };

  const done = (f: ErrorFace): void => {
    setFeed(f);
    live.refresh();
    chat.reload();
    liveFace.reload();
  };

  const send = (): void => {
    const body = text.trim();
    if (body === "" || readOnly) {
      return;
    }
    setBusy(true);
    setFeed(null);
    const fail = (exc: unknown): void => {
      setFeed(faceOfError(exc));
    };
    if (mode === "answer") {
      if (firstQ === undefined) {
        setBusy(false);
        return;
      }
      postAnswer({ qid: firstQ.qid, sid: firstQ.sid, custom: body, selected: [] })
        .then((got) => {
          done(faceOfOutcome(got));
          if (got.ok) {
            setAnswered({ sid: firstQ.sid, qid: firstQ.qid });
          }
        })
        .catch(fail)
        .finally(() => {
          setBusy(false);
        });
      return;
    }
    if (mode === "interject") {
      postInterject({ body, sid })
        .then((got) => done(faceOfWrite(got)))
        .catch(fail)
        .finally(() => {
          setBusy(false);
        });
      return;
    }
    if (mode === "wake") {
      postInterject({ body, sid })
        .then(() =>
          postRun({
            task: originalTask,
            sid,
            resume: true,
          }),
        )
        .then((got) => done(faceOfWrite(got)))
        .catch(fail)
        .finally(() => {
          setBusy(false);
        });
      return;
    }
    postRun({ task: body })
      .then((got) => done(faceOfWrite(got)))
      .catch(fail)
      .finally(() => {
        setBusy(false);
      });
  };

  /** 点选项 = 用**这一条问题自己的** sid/qid 提交 `selected`。 */
  const answerOption = (q: PendingQuestion, selected: string[]): void => {
    setBusy(true);
    setFeed(null);
    postAnswer({ qid: q.qid, sid: q.sid, selected, custom: "" })
      .then((got) => {
        done(faceOfOutcome(got));
        if (got.ok) {
          setAnswered({ sid: q.sid, qid: q.qid });
        }
      })
      .catch((exc: unknown) => {
        setFeed(faceOfError(exc));
      })
      .finally(() => {
        setBusy(false);
      });
  };

  /** 答完之后按「继续」：只 `POST /api/run`（带原句 + resume），不再写收件箱。 */
  const wakeAfterAnswer = (): void => {
    if (answered === null || answeredTask === "") {
      return;
    }
    setBusy(true);
    setFeed(null);
    postRun({ task: answeredTask, sid: answered.sid, resume: true })
      .then((got) => {
        done(faceOfWrite(got));
        setAnswered(null);
      })
      .catch((exc: unknown) => {
        setFeed(faceOfError(exc));
      })
      .finally(() => {
        setBusy(false);
      });
  };

  return (
    <>
      {/* 工作区与花费（2026-11-24 重写）：业主指这一段「一直感觉莫名其妙」——
          旧版把「项目 / 工作区 / 裸工作区」三套概念堆在一句里，还给一个「项目：不适用」的
          三态徽标：读的人不知道它说的是不是自己打开的那个目录。
          现在只回答三个问题：这个服务在看哪个目录、跑的是哪一场、花了多少。
          「项目」那两行只在根**真的是**项目文件夹时才画（否则整块不出现，而不是画成"不适用"）。 */}
      <Card
        title="工作区与花费"
        subtitle="和命令行 `agentflow start` 打印的是同一批数：工作区在哪、跑的是哪一场、花了多少"
        tone={snapshot.project.tri === "unreadable" ? "problem" : "plain"}
        right={
          snapshot.project.tri === "unreadable" ? (
            <TriState tri="unreadable" label="工作区" reason={snapshot.project.reason} />
          ) : null
        }
      >
        {snapshot.project.is_project ? (
          <>
            <div class="readings">
              项目 <b class="mono">{snapshot.project.name}</b>
              <span class="tri-reason"> · 名字来源 {snapshot.project.source}</span>
            </div>
            <div class="readings">
              项目落点 <span class="mono">{snapshot.project.path}</span>
            </div>
          </>
        ) : null}
        <div class="readings">
          会话{" "}
          <span class="mono">
            {snapshot.current.sid === "" ? "（还没有会话）" : snapshot.current.sid}
          </span>{" "}
          · 第 <span class="mono">{snapshot.current.round}</span> 轮
          {sourceWord(snapshot.current.source) === "" ? null : (
            <>
              {" "}· {sourceWord(snapshot.current.source)}
            </>
          )}
          {snapshot.current.sid !== "" && !snapshot.current.found ? (
            <span class="tri-reason">（会话文件还不在盘上：网页先起、还没开跑就是这一档）</span>
          ) : null}
        </div>
        <div class="readings">
          预算 总额度{" "}
          <span class="mono">
            {budgetFace.data === null
              ? "（还没读到）"
              : budgetUnlimited
                ? "无上限"
                : formatUsd(budgetFace.data.total_usd)}
          </span>{" "}
          · 已花{" "}
          <span class="mono">
            {budgetFace.data === null ? "（还没读到）" : formatUsd(budgetFace.data.spent_usd)}
          </span>{" "}
          · 剩余{" "}
          <span class="mono">
            {budgetFace.data === null
              ? "（还没读到）"
              : budgetUnlimited
                ? "—（无上限）"
                : formatUsd(budgetFace.data.remaining_usd)}
          </span>{" "}
          <a class="mono" href="/budget">
            去预算窗口追加
          </a>
        </div>
        {budgetFace.problem === "" ? null : (
          <div class="readings tri-reason">预算面没查成：{budgetFace.problem}</div>
        )}
        {budgetFace.data !== null && isUnreadable(budgetFace.data.tri) ? (
          <div class="readings tri-reason">{budgetFace.data.reason}</div>
        ) : null}
      </Card>
      {/* 两档提示词缓存的面板（2026-10-23）：落在首页最上面 —— 用户一进来就看得到
          "两档落没落地、新不新鲜、缺谁"，两个按钮就在下面（真预热要二次确认）。 */}
      <CachePanel />
      <Card
        title="对话"
        subtitle={
          chatData === null
            ? ""
            : `${sid === "" ? "还没有会话" : sid} · 共 ${chatData.total} 条来回` +
              (loopRunning ? " · 这一段的循环在跑" : "")
        }
        tone={chatData !== null && isUnreadable(chatData.tri) ? "problem" : "plain"}
        right={
          chatData === null ? (
            chat.problem === "" ? null : (
              <TriState tri="unreadable" reason={chat.problem} label="对话面" />
            )
          ) : (
            <TriState tri={chatData.tri} label="对话面" reason={chatData.reason} />
          )
        }
      >
        <div class="readings">
          <label class="opt">
            <span>会话</span>
            <select
              value={newSession ? "__new__" : sid}
              onChange={(ev) => {
                setTarget(ev.currentTarget.value);
                chat.reload();
              }}
            >
              {sessions.map((s) => (
                <option value={s.sid} key={s.sid}>
                  {s.sid} · 事件条数（会话） {s.events} · {s.last_ts}
                </option>
              ))}
              <option value="__new__">新的一段（起一趟）</option>
            </select>
          </label>
          <label class="opt">
            <input
              type="checkbox"
              checked={team}
              onChange={(ev) => {
                setTeam(ev.currentTarget.checked);
              }}
            />
            <span class="readings">
              连团队动态一起看{folded > 0 ? `（现在折着 ${folded} 条）` : ""}
            </span>
          </label>
        </div>
        {/* 这一段会话是怎么挑出来的（`chat_face` 的 `reason`）由卡片头上那个
            `TriState` 的 reason 显示 —— 2026-12-02 读数审计：此前同一句话在这里
            又印了一遍（"没指定会话 ⇒ 取了最近起过一趟的那一段"连出两次）。 */}
        {lines.length === 0 ? (
          <span class="empty">
            还没有会话（合法初态）—— 在下面写一句话就能起一趟；主控的问与答都会出现在这里。
          </span>
        ) : (
          lines.map((l) => <Line line={l} key={`${l.index}-${l.kind}`} />)
        )}
      </Card>

      <Card
        title="说一句"
        subtitle={`M 这一段的循环${loopWord} · ${pending.length} 条待回答（全局待答清单）`}
      >
        {pending.length === 0 ? (
          <span class="empty">暂无待回答的问题（合法初态）。</span>
        ) : (
          pending.map((q) => (
            <PendingBlock
              q={q}
              snapshot={snapshot}
              busy={busy}
              key={`${q.sid}-${q.qid}`}
              onAnswer={answerOption}
            />
          ))
        )}
        <div class="row">
          <input
            class="input"
            type="text"
            placeholder={
              mode === "answer"
                ? "回答主控的问题（也可以直接点上面的选项）"
                : mode === "interject"
                  ? "插一句话给正在跑的那一趟"
                  : mode === "wake"
                    ? "接着说（会把这句话交给主控，让它接着干）"
                    : "例如：帮我把工作区里那篇论文从头到尾审核一遍，修改掉里面的错误和不恰当表述。"
            }
            value={text}
            onInput={(ev) => {
              setText(ev.currentTarget.value);
            }}
          />
          {/* 会花钱的两条（起一趟 / 续跑）走两次确认；回答与插话不花钱，一下即可。 */}
          {mode === "wake" || mode === "start" ? (
            <ConfirmButton
              action="送出"
              impact={MODE_WORDS[mode] ?? ""}
              onConfirm={send}
              disabled={busy || readOnly || text.trim() === ""}
              note={
                readOnly
                  ? writesWhy
                  : busy
                    ? "正在提交……"
                    : text.trim() === ""
                      ? "先写一句要说的话"
                      : "会花预算：写面没开时按钮会先被禁用，不必按出 403"
              }
            />
          ) : (
            <button
              class="btn"
              type="button"
              disabled={busy || readOnly || text.trim() === ""}
              onClick={send}
              title={readOnly ? writesWhy : undefined}
            >
              {busy ? "提交中……" : mode === "answer" ? "提交回答" : "送出"}
            </button>
          )}
        </div>
        <div class="readings">{MODE_WORDS[mode]}</div>
        {feed === null ? null : <ErrorBlock face={feed} />}
      </Card>

      {/* 答完之后的那一格（AUDIT F13：用户会觉得"答了没反应"）。
          两种当刻事实分开说，不许折成一句"已提交"：
          · 那一段的循环还在盘上 ⇒ 回答会被它读到，不需要人再做什么；
          · 它已经停了 ⇒ 回答**只在下一趟运行**被读到，页面必须说出口并给「继续」。
          为什么不做自动续跑：续跑（`POST /api/run`）会真花预算，而"提交回答"不是一个
          授权花钱的动作 —— 这一页的规矩是花钱的按钮走二次确认（见上面那个
          `ConfirmButton`）。所以这里明示 + 按钮，让人自己决定按不按。 */}
      {answered === null ? null : (
        <Card
          title="回答已记录"
          subtitle={`会话 ${answered.sid} · 问题号 ${answered.qid}`}
          tone={answeredRunning ? "plain" : "problem"}
        >
          <div class="readings">
            <span class="mono">POST /answer</span> 已经把这条回答写进会话事件
            （<span class="mono">user_answer</span>）—— 这一笔不会再丢，刷新页面它仍在盘上。
          </div>
          {answeredRunning ? (
            <div class="readings">
              这一段的循环还在盘上跑：它下一次走到读回答那一步就会读到，不需要人再点。
            </div>
          ) : (
            <>
              <div class="readings">
                但这一段没有在跑的循环 ⇒ 回答只会在下一趟运行被读到，它现在不会
                自己动。要现在让它接着干，按下面这个（会用原来那句话续跑，会花预算）：
              </div>
              <div class="readings">
                <ConfirmButton
                  action="继续（接着干）"
                  impact={
                    answeredTask === ""
                      ? "读不到这一段原来的任务，续跑会让 --resume 以指纹不符拒掉"
                      : `会用原来那句话续跑这一段（${answeredTask}）—— 会真花预算`
                  }
                  onConfirm={wakeAfterAnswer}
                  disabled={busy || readOnly || answeredTask === ""}
                  note={
                    readOnly
                      ? writesWhy
                      : busy
                        ? "正在提交……"
                        : answeredTask === ""
                          ? "这一段读不到原来的任务（snapshot.runs 里没有 M 的那一趟）⇒ 不猜，按钮点不动"
                          : "会花预算：写面没开时按钮会先被禁用，不必按出 403"
                  }
                />
                <button
                  class="btn"
                  type="button"
                  onClick={() => {
                    setAnswered(null);
                  }}
                >
                  先不动，我自己起
                </button>
              </div>
            </>
          )}
        </Card>
      )}

      {snapshot.problems.length > 0 ? (
        <Card
          title="没查成"
          tone="problem"
          subtitle={`${snapshot.problems.length} 条读盘问题（不是「没有」，是「没读到」）`}
        >
          {snapshot.problems.map((p, i) => (
            <div class="row" key={i}>
              <span class="mono">{p}</span>
            </div>
          ))}
        </Card>
      ) : null}

      <Card
        title="会话概览"
        subtitle={`${snapshot.sessions.length} 段 · 「事件条数（会话）」是按段数的，不是下面台账那一卡的写入笔数`}
      >
        {snapshot.sessions.length === 0 ? (
          <span class="empty">暂无会话（读到了，里面是 0 段）。</span>
        ) : (
          <Table
            rows={snapshot.sessions}
            empty="暂无会话。"
            columns={[
              {
                key: "sid",
                title: "会话",
                render: (s) => (
                  <a class="mono" href={`/run/${encodeURIComponent(s.sid)}`}>
                    {s.sid}
                  </a>
                ),
              },
              {
                // D22（2026-10-23 业主：这一列与台账的"写入笔数"并排易混）：逐字叫
                // 「事件条数（会话）」。它数的是这一段会话的事件（`sessions/<sid>.jsonl`
                // 的行数，`SessionRow.events_seen`）；下面「台账」卡那个数数的是整个工作区
                // 的写入事务（`upserts`）+ commit 标记行 —— 两个数不是一回事，
                // 说明写在「使用说明」那一页（两种条数不是一回事）。
                key: "events_seen",
                title: "事件条数（会话）",
              },
              {
                key: "bad_lines",
                // 这一格数的是「坏行说明」的条数（后端折段之后：连续同因的一整段
                // 折成一条，那条里带「N 行」）。物理行数看右边那一列。
                title: "坏行说明（条）",
                render: (s) =>
                  s.bad_lines > 0 ? (
                    <Badge kind="badge-fail" text={cell(s.bad_lines)} />
                  ) : (
                    <span class="mono">0</span>
                  ),
              },
              {
                // 第 9 项（会话只有一份 `sessions/<sid>.jsonl`，坏行要说清"哪几行"）：
                // 逐字显示后端给的「第 A–B 行读不出来（N 行；首条：…）」，不是空白、
                // 也不是一个只有条数的红点。行界口径与后端同一份实现
                // （`jsonlfile.read_jsonl_state` 只按 `\n` 切，U+0085 不再切断）。
                key: "bad_line_notes",
                title: "坏在哪几行",
                render: (s) =>
                  s.bad_line_notes.length === 0 ? (
                    <span class="mono">—</span>
                  ) : (
                    <div class="readings">
                      {s.bad_line_notes.map((note, i) => (
                        <div class="mono" key={i}>{note}</div>
                      ))}
                    </div>
                  ),
              },
              { key: "pending", title: "待答（全局待答清单）" },
              { key: "runs", title: "趟数" },
              { key: "orphans", title: "轮次之外" },
              { key: "last_kind", title: "盘上最后一条" },
              { key: "last_ts", title: "最后时间" },
            ]}
          />
        )}
      </Card>

      <Card title="台账">
        {/* D21（2026-10-22 读数）：这一格此前数的是 `data/events.jsonl` 的总行数 ——
            每次写入占两行（一行事件 + 一行 commit 标记），于是它把"写了多少笔"
            翻倍地回答，标题还写成"事件 N 条"。现在读的是 `upserts`（写入笔数），
            并把其中的 commit 标记行数一并写出来。口径的字在 `ledger.events_note` 里，
            这一句只是把它摆到数字旁边。 */}
        <div class="readings">
          台账写入{" "}
          <span class="mono">{snapshot.ledger.upserts === null ? "unknown" : snapshot.ledger.upserts}</span>{" "}
          笔（其中 commit 标记{" "}
          <span class="mono">{snapshot.ledger.commit_markers === null ? "unknown" : snapshot.ledger.commit_markers}</span>{" "}
          行）· tasks 行数{" "}
          <span class="mono">{snapshot.ledger.tables === null ? "unknown" : snapshot.ledger.tables}</span>{" "}
          · 读不出的行{" "}
          <span class="mono">{snapshot.ledger.corrupt_rows === null ? "unknown" : snapshot.ledger.corrupt_rows}</span>{" "}
          行（坏行不计进「写入」那一格）· 落点 <span class="mono">{snapshot.ledger.path}</span>
        </div>
        {snapshot.ledger.events_note === "" ? null : (
          <div class="readings">{snapshot.ledger.events_note}</div>
        )}
        {snapshot.ledger.tables_note === "" ? null : (
          <div class="readings">{snapshot.ledger.tables_note}</div>
        )}
        {snapshot.ledger.note === "" ? null : <div class="readings">{snapshot.ledger.note}</div>}
      </Card>

      <Card title="落点">
        <div class="readings">
          工作区根 <span class="mono">{snapshot.root}</span> · 生成于{" "}
          <span class="mono">{snapshot.generated_at}</span>
        </div>
      </Card>
    </>
  );
}
