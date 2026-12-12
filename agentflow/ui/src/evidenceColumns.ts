/*
 * 证据面的十一栏：名单、骨架、合并，以及「什么时候重取」这一条策略。
 *
 * ## 取数形状
 *
 * 首屏：十一栏各一条 `?table=<栏>`，先画骨架，谁先回来谁先上屏（这段形状没变）。
 * 重取：只在首次挂载与显式刷新（`reload` / 取全部 / 回到首屏摘要）时各取一轮。
 * live 帧（SSE 每来一条事件 `version` +1）不触发取数，只把「盘上有了新变化」记下来：
 * 页面显示一条提示与「刷新读数」按钮，由人决定什么时候读。
 *
 * 为什么不用节流档：节流仍然会每隔 T 秒把十一栏整轮取一遍、再清一次屏 —— 慢盘上
 * 十一栏并发正是上一轮「整面未读出」的现场，T 调大只是把同一个观感拉长。
 * 为什么不做按事件类型取：证据面的流只有 `state` 帧，帧里没有「哪张表变了」；
 * 要按栏区分必须改后端的推送口径，那不在这一改的范围里。
 *
 * 重取时不清空：第一次没有数据才画骨架；之后旧行一直留在屏上，右上角挂
 * `data-refreshing` 的「更新中」角标，回来再逐栏替换。清空再重填就是
 * 「每收到一帧就重新加载一次」的观感来源 —— 也是重复请求的来源。
 *
 * 为什么把这一段从 `pages/Evidence.tsx` 挪出来：页面的取数策略要能被判据驱动
 * （合成 live 帧、数每栏请求次数、看 `ev` 有没有被清空），而这个模块只依赖
 * `preact/hooks`，判据可以用假 hooks 运行时在 node 里把同一份代码跑一遍。
 * 页面仍然调同一个 `useEvidenceColumns`，不是第二套实现。
 */
import { useCallback, useEffect, useRef, useState } from "preact/hooks";

import type { EvidenceColumnView, EvidenceView, Tri } from "./types";

// ============================================================== 分栏与骨架
// 2026-12-11（真机 `my-research-2` 的「证据面 未读出」）：改前这一页只发一条
// `/api/evidence`，后端在一次请求里把十一栏全算完（实测 4.3–5.1 s）。页面等 15 s
// 拿不到就整面判「未读出」—— 一栏慢，十一栏全没。
//
// 现在的加载形状：
// 1. 页面先渲染十一张骨架（每栏一句「正在读这一栏……」），不等任何一栏；
// 2. 十一栏各发一条 `GET /api/evidence?table=<栏>`，谁先回来谁先上屏；
// 3. 某一条失败/超时只把那一栏写成「这一栏没查成（耗时 > N 秒）」，其余栏照常；
// 4. 后端对单栏另有 8 s 时限（`readers.EVIDENCE_COLUMN_TIMEOUT_SEC`），所以前端这条
//    15 s 的 `ApiError.kind === "timeout"` 是第二道保险，不是常态。
//
// 哪十一栏、什么顺序：`readers.EVIDENCE_COLUMN_KEYS` 是后端的唯一名单，这里照它抄
// 一份字面量（前端拿不到 Python 常量；抄错的后果是 400，后端会把可选栏列出来）。
export const COLUMN_KEYS = [
  "statements",
  "conjectures",
  "experiments",
  "documents",
  "review_findings",
  "relations",
  "verifications",
  "secretary",
  "analysis_reports",
  "research_questions",
  "search_requests",
] as const;

export type ColumnKey = (typeof COLUMN_KEYS)[number];

/** 一栏的加载态：`pending` = 还在读；`problem` = 这一栏没查成（空串 = 读到了）。 */
export interface ColumnFlag {
  pending: boolean;
  problem: string;
}

export type ColumnFlags = Record<ColumnKey, ColumnFlag>;

/** 一栏的三态字段（与 `EvidenceView` 同名字段逐条对齐；`tsc` 会盯着）。 */
export const COLUMN_TRI: Record<ColumnKey, keyof EvidenceView> = {
  statements: "statements_tri",
  conjectures: "conjectures_tri",
  experiments: "experiments_tri",
  documents: "documents_tri",
  review_findings: "review_findings_tri",
  relations: "relations_tri",
  verifications: "verifications_tri",
  secretary: "secretary_tri",
  analysis_reports: "analysis_reports_tri",
  research_questions: "research_questions_tri",
  search_requests: "search_requests_tri",
};

/** 一栏的骨架态：还没回来、也还没出错。 */
export function allPending(): ColumnFlags {
  const out = {} as ColumnFlags;
  for (const key of COLUMN_KEYS) {
    out[key] = { pending: true, problem: "" };
  }
  return out;
}

/** 骨架那一份 `EvidenceView`：十一栏都是空数组 + `unknown`，页面据此先画卡。 */
export function emptyEvidence(full: boolean): EvidenceView {
  return {
    tri: "computed",
    reason: "",
    store_problems: [],
    statements: [],
    statements_tri: "not_applicable",
    conjectures: [],
    conjectures_tri: "not_applicable",
    experiments: [],
    experiments_tri: "not_applicable",
    documents: [],
    documents_tri: "not_applicable",
    review_findings: [],
    review_findings_tri: "not_applicable",
    relations: [],
    relations_tri: "not_applicable",
    verifications: [],
    verifications_tri: "not_applicable",
    secretary: [],
    secretary_tri: "not_applicable",
    analysis_reports: [],
    analysis_reports_tri: "not_applicable",
    research_questions: [],
    research_questions_tri: "not_applicable",
    search_requests: [],
    search_requests_tri: "not_applicable",
    rows_mode: full ? "full" : "page",
    rows_limit: 0,
    rows_offset: 0,
    rows_total: {},
    rows_fields: full ? "full" : "compact",
    rows_omitted: {},
    rows_clipped: {},
    rows_nested: {},
  };
}

/** 把一栏的响应并进整面（只动这一栏的格；别的栏原样留着）。 */
export function mergeColumn(prev: EvidenceView, got: EvidenceColumnView): EvidenceView {
  const key = got.table as ColumnKey;
  const next: EvidenceView = { ...prev };
  // 两种形状在这里合流：`EvidenceView` 是十一栏的整面，`EvidenceColumnView` 是
  // 一栏的 `{table, rows, ...}`。`rows` 的行形状由 `table` 决定（后端同一批行），
  // 所以这里按栏名写回，并用 `unknown` 中转一次 —— 后端已经用同一个 `table` 认过栏，
  // 真正的类型约束在 `EvidenceView` 的十一个字段上（`tsc` 仍会检查那一份）。
  const bag = next as unknown as Record<string, unknown>;
  bag[key] = got.rows;
  bag[`${key}_tri`] = got.tri;
  next.rows_total = { ...prev.rows_total, [key]: got.rows_total ?? 0 };
  next.rows_mode = got.rows_mode;
  next.rows_limit = got.rows_limit;
  next.rows_offset = got.rows_offset;
  next.rows_fields = got.rows_fields;
  next.rows_omitted = { ...prev.rows_omitted, [key]: got.rows_omitted[key] ?? [] };
  next.rows_clipped = { ...prev.rows_clipped, [key]: got.rows_clipped[key] ?? [] };
  next.rows_nested = { ...prev.rows_nested, [key]: got.rows_nested[key] ?? [] };
  const merged = [...prev.store_problems];
  for (const one of got.store_problems) {
    if (!merged.includes(one)) {
      merged.push(one);
    }
  }
  next.store_problems = merged;
  return next;
}

/** 某一栏的三态词（`unknown` = 还没回来/没查成，页面不会把它折成 0）。 */
export function columnTri(ev: EvidenceView, key: ColumnKey): Tri {
  return String(ev[COLUMN_TRI[key]] ?? "unknown") as Tri;
}

/** 一栏的取数口（页面传 `api.getEvidenceColumn`；判据传一个计数的假口）。 */
export type FetchColumn = (
  key: ColumnKey,
  full: boolean,
) => Promise<EvidenceColumnView>;

/** 把一次取数失败翻成这一栏要上屏的那句话（页面传 `whyOf` / 超时口径）。 */
export type DescribeFailure = (exc: unknown) => string;

export interface ColumnsState {
  ev: EvidenceView;
  flags: ColumnFlags;
  /** 十一栏里已经落定的栏数（首次读取时报进度；之后恒为十一）。 */
  loaded: number;
  /** 正在取新读数：旧读数仍在上屏，页面挂「更新中」角标。 */
  refreshing: boolean;
  /** 上次取数之后 live 帧来过（盘上可能变了，但页面没有自动重取）。 */
  stale: boolean;
  /** 自上次开始取数起收到的 live 帧数（与 `stale` 一起显示，不触发取数）。 */
  changes: number;
  reload: () => void;
}

/**
 * 十一栏的取数策略：首屏与显式刷新各一轮；live 帧只记「盘上变了」，不取数、不清屏。
 *
 * `version` 是 live 层的计数器（SSE 每来一条事件 +1）。它在这里只有一个用途：
 * 让页面知道「上屏的这批读数可能已经旧了」。它不在取数 effect 的依赖里 ——
 * 这一条正是本模块存在的理由，反真空用例会把它改回去并证明判据变红。
 */
export function useEvidenceColumns(
  full: boolean,
  version: number,
  fetchColumn: FetchColumn,
  describeFailure: DescribeFailure,
): ColumnsState {
  const [ev, setEv] = useState<EvidenceView>(() => emptyEvidence(full));
  const [flags, setFlags] = useState<ColumnFlags>(allPending);
  const [tick, setTick] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [stale, setStale] = useState(false);
  const [changes, setChanges] = useState(0);
  // 上一波还没回来时只记一个「还有新事件」，等这一波全部落定再补一波（显式刷新
  // 连点时合并成一轮，而不是十一栏 x N 条堆起来）。
  const inFlight = useRef(false);
  const dirty = useRef(false);
  // 第一次还没有任何读数：这一轮才画骨架。之后每一轮都保留旧值，只标记「更新中」。
  const loadedEver = useRef(false);
  const fullRef = useRef(full);
  fullRef.current = full;
  const fetchRef = useRef(fetchColumn);
  fetchRef.current = fetchColumn;
  const describeRef = useRef(describeFailure);
  describeRef.current = describeFailure;
  // 当前 live 版本与「这一轮开始时」的版本：两者不等 ⇒ 取数期间盘上又变了，
  // 回来的这一份可能已经是旧的（如实留下提示，不自动再取一轮）。
  const versionRef = useRef(version);
  versionRef.current = version;
  const seenVersion = useRef(version);
  const startedVersion = useRef(version);
  const frames = useRef(0);

  // live 帧：只记账。这里没有 fetch、没有 setEv(empty)，也没有 tick 自增。
  useEffect(() => {
    if (version === seenVersion.current) {
      return;
    }
    seenVersion.current = version;
    frames.current += 1;
    setChanges(frames.current);
    setStale(true);
  }, [version]);

  useEffect(() => {
    if (inFlight.current) {
      dirty.current = true;
      return;
    }
    inFlight.current = true;
    dirty.current = false;
    frames.current = 0;
    startedVersion.current = versionRef.current;
    // 这一轮取数的档位在开始时定住：中途点「取全部」不会让同一轮里两种档混着回来。
    const fullNow = fullRef.current;
    if (!loadedEver.current) {
      // 只有第一次（还没有任何读数）才出骨架。
      setEv(emptyEvidence(fullNow));
      setFlags(allPending());
    } else {
      // 再次取数：旧读数原样留着，只把「更新中」挂在角标上。
      setRefreshing(true);
    }
    let left = COLUMN_KEYS.length;
    const settle = () => {
      left -= 1;
      if (left > 0) {
        return;
      }
      inFlight.current = false;
      loadedEver.current = true;
      setRefreshing(false);
      if (versionRef.current !== startedVersion.current) {
        // 取数期间又来了 live 帧：这一份读数可能已经旧了，提示留着。
        setStale(true);
      } else {
        setStale(false);
        frames.current = 0;
        setChanges(0);
      }
      if (dirty.current) {
        dirty.current = false;
        setTick((n) => n + 1);
      }
    };
    for (const key of COLUMN_KEYS) {
      fetchRef
        .current(key, fullNow)
        .then((got) => {
          setEv((prev) => mergeColumn(prev, got));
          setFlags((prev) => ({ ...prev, [key]: { pending: false, problem: "" } }));
        })
        .catch((exc: unknown) => {
          const problem = describeRef.current(exc);
          setFlags((prev) => ({ ...prev, [key]: { pending: false, problem } }));
        })
        .finally(settle);
    }
  }, [tick, full]);

  const reload = useCallback(() => {
    setTick((n) => n + 1);
  }, []);
  const loaded = COLUMN_KEYS.filter((key) => !flags[key].pending).length;
  return { ev, flags, loaded, refreshing, stale, changes, reload };
}
