# -*- coding: utf-8 -*-
"""成文这道门：M 的行动菜单（只有读数与下一步，不新增任何硬闸）。

## 这一屏回答什么

真机第二趟（`projects/paper-rewrite-3`，2026-12-02）的现场：47 步里 35 步（74.5%）在轮查，
一次 G 都没派、`out/report/ASSET-BASIS.json` 没写、`out/package/` 一个字都没有；
而 M 在 10:07:58 那一拍的 reasoning 里逐字写着要交的东西：

> Critical: I need to eventually produce the delivery: out/package/ACCEPTANCE-TARGETS.json,
> ACCEPTANCE.md, ASSET-BASIS.json, and the paper (G) with MAPPING.json. Budget $14.72 left.

同一段往下几行的 `Options:` 清单里只有三个候选 —— （a）再一轮轮查、（b）批量销号、（c）等三个 D
—— 「派 G 成文」不在里面。取证报告把这一条钉成「它的行动菜单里没有『成文』这一项」
（`temp/forensic-r2/REPORT.md` §问4、`temp/forensic-inherit/REPORT.md` Q4），而不是
「没东西可派」。所以处方不是"再加一道门"，是把那一项写进它的菜单：

1. 把「什么时候派 G」的触发条件（三条，逐条可读）念给它；
2. 条件成立时，把「派 G 成文是下一步的默认动作之一」写成菜单里的一行，并给出
   这一步怎么做（写 `ASSET-BASIS` → `conductor.summon(target_role="G")` → G 落
   `documents` / `doc.write_mapping` / `doc.paper_compile`）；
3. 无论成不成立，都列「还缺什么才能收工」：缺包 / 缺成文依据 / 缺验收表 /
   缺论文对应表 / 收工门没跑过 —— 缺哪条列哪条。

## 三条边界（业主 2026-12-02 裁定）

- 盘上有没有论文包都不挡派 G：没有包 ⇒ 去成文；包在但缺件 / 要改 ⇒ 去完善。
  所以 `offer_dispatch` 不看包在不在，只看「题面要论文 ∧ 你自己判断够写了 ∧ 至少一条落地」。
- 研究一条都没落地时别派 G（`LANDING_FLOOR`）：那时没有承重的结论可写，写出来是空壳。
- `sufficient` 是 M 的主观判断（写进 `ASSET-BASIS.json` 的那一格），不是框架的机械读数：
  本模块只把它抄回来，不替它算，也不替它下"够了"的结论。

## 为什么不做成硬闸

业主的口径是「让它看得见、选得到、有优先级」，不是「必须派 G」：研究手稿、清单型交付、
纯证题的任务也必须能一路做到收工。所以本模块只产出文本，没有任何拒绝面；
`write_menu()` 也只回读数，不判「能不能收工」、不判「够不够」（那是 M 的判断权，
与 `ledgerassets` 同一份口径）。

## 三态

| 盘上情形 | 返回 | 不许写成 |
|---|---|---|
| 题面为空 / 读不成 | `wants_paper.state="unknown"` | 「题面不要论文」 |
| `documents` 读不出来 | `documents.paper_row=null` + `why` | 「还没有论文行」 |
| `ASSET-BASIS` 没写 | `basis.present=false, sufficient=null` | 「资产不够」（那是 M 的自述，不是我们的判定） |
| `ASSET-BASIS` 写了但读不出来 | `basis.checked=false` | 「没写」 |
| 签台账读不出来 | `landing.checked=false` + `landed_count=None` | 「一条都没落地」 |

`render_write_menu()` 在「题面不要论文」时返回空串 —— 不往不该看的角色 / 任务里塞噪音，
也就不存在"非论文任务被卡住"这一档。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from . import ledgerassets as _LA
from . import lifecycle as _LC

#: 题面里出现这些词 ⇒ 这次要交付的是论文（与 `specs/m.py` 的措辞同族：
#: 「整理成论文 / 交付论文 / 稿件」）。刻意不含「整理成」这一类半句：
#: 「整理成表格」也是合法交付，把它读成论文就会给清单型任务塞错菜单。
PAPER_TOKENS = ("论文", "稿件", "成文")

#: 题面里出现这些 ⇒ 明确不要论文（优先于 `PAPER_TOKENS` 判）。
PAPER_NEGATIONS = ("不写论文", "不要论文", "不需要论文", "无需论文", "不是论文",
                   "不做论文", "不用论文", "不交论文", "不产出论文")

#: 判据 a 的锚：这一行是「成文 / 派 G 的触发条件」。
#:
#: 它不是装饰：`render_write_menu` 把「下一步默认动作」那一行挂在它下面 ——
#: 没有触发条件这一行，就不给"派 G"那一行（没有条件的菜单不是菜单）。
#: 反真空（把这一格摘成空串）因此必须让判据 b 一起红；判据在
#: `tests/test_m_write_menu_offers_dispatch_g.py` 的 c。
TRIGGER_HEAD = "什么时候派 G（触发条件，三条同时成立）"

#: 判据 b 的读点：「派 G 成文」作为「下一步的默认动作之一」的那一句。
#:
#: 最后一句（"已有落地的成果、但还有方向在飞时可以先派"）是照真机现场加的：第二趟的 M 把 G
#: 串在"D 收敛 → B 登记 → G 写"之后（10:07:58 的 reasoning 逐字），而三个 D 到收工那一刻
#: 都还是 `cut_off_by_parent` ⇒ 它等的那个"到点"整趟没出现过。同一份判断在教法里已经写过
#: 一次（"别把 G 留到「全部研究落定」之后再派"），这里把它变成每拍菜单上的条件，
#: 而不是一条要它自己想起来的长句。
OPTION_LINE = ("**「派 G 成文」是下一步的默认动作之一**（不是等所有子代理都停了才做，"
               "也不是只在收工前才想）：① 先把 `out/report/ASSET-BASIS.json` 写出来"
               "（没有就这一拍写）；② 一次 `conductor.summon(target_role=\"G\", task=\"…\")`，"
               "task 写清依赖面 / 证明链 / 环境与台账号；③ G 交 `documents` 稿、"
               "`doc.write_mapping` 落论文对应表、`doc.paper_compile` 出 "
               "`out/package/main.tex` + `main.pdf`。"
               "**已有落地的成果、但还有方向在飞时可以先派**（论文里并列呈现，"
               "在 G 的 task 里写清哪几条还在飞）—— 等所有方向落定再派，"
               "等于把成文挤到墙钟末尾。")

#: 底线（业主 2026-12-02）：研究一条都没落地时不许拿"派 G"当下一步 ——
#: 那时没有一条承重结论，G 写出来的只会是空壳。它随 OPTION_LINE 一起给，
#: 读的是 `landing_reading` 的 `landed_count`（有稿有签，或明确放弃）。
LANDING_FLOOR = ("研究**一条都没落地**时别派 G：那时没有承重的结论可写，写出来是空壳 —— "
                 "先把至少一条方向做到「有稿、有签（或明确放弃）」再谈成文。")

#: 收工时缺什么（逐条一个键 + 一句人话）。渲染只列缺的那几条。
CLOSING_ITEM_TEXTS: dict[str, str] = {
    "paper_package": ("论文包本体 `out/package/main.tex` + `main.pdf`"
                      "（G 写正文、`doc.paper_compile` 出 PDF）"),
    "acceptance": "验收表 `out/package/ACCEPTANCE-TARGETS.json`",
    "mapping": "论文对应表 `out/package/MAPPING.json`（`doc.write_mapping` 落）",
    "asset_basis": "成文依据 `out/report/ASSET-BASIS.json`（你自己写）",
    "closing": "收工门 `conductor.closing` 这一趟还没跑过",
}


def task_wants_paper(task_text: Any) -> dict[str, Any]:
    """题面要不要论文（三态：`paper` / `not_paper` / `unknown`）。"""
    text = str(task_text or "").strip()
    if not text:
        return {"state": "unknown",
                "why": "这一趟没有题面文本 ⇒ 判不了要不要论文（不折成「不要」）"}
    for word in PAPER_NEGATIONS:
        if word in text:
            return {"state": "not_paper", "why": f"题面里逐字写着「{word}」"}
    hits = [word for word in PAPER_TOKENS if word in text]
    if hits:
        return {"state": "paper",
                "why": "题面里出现 " + "、".join(f"「{word}」" for word in hits)}
    return {"state": "not_paper",
            "why": "题面里没有「论文 / 稿件 / 成文」这类字样 ⇒ 这次不是论文交付"}


def _rel_paths(root: str) -> dict[str, Path]:
    """论文包与收工落点的绝对路径（路径常量只从权威处取，不在这里抄第二份）。"""
    from . import closing as _CL  # 局部导入：closing 的依赖面大（与 ledgerassets 同一条口径）
    from . import papercompile as _PC

    base = Path(root)
    package = base.joinpath(*_PC.PACKAGE_REL)
    return {
        "package_dir": package,
        "tex": package / _PC.TEX_NAME,
        "pdf": package / _PC.PDF_NAME,
        # `ACCEPTANCE_TARGETS_NAME` / `PAPER_MAPPING_REL` 都是工作区相对路径
        "acceptance": base / _CL.ACCEPTANCE_TARGETS_NAME,
        "mapping": base / _LA.PAPER_MAPPING_REL,
    }


def package_reading(root: Any) -> dict[str, Any]:
    """盘上有没有论文包 / 验收表 / 对应表（只读；没有工作区根才是"没查成"）。"""
    base = str(root or "")
    if not base:
        return {"checked": False, "tex": None, "pdf": None, "acceptance": None,
                "mapping": None, "package_dir": None,
                "why": "没有工作区根 ⇒ 盘上有没有论文包没查成（不是「没有包」）"}
    try:
        paths = _rel_paths(base)
    except Exception as exc:  # noqa: BLE001 —— 路径常量读不出来 = 没查成
        return {"checked": False, "tex": None, "pdf": None, "acceptance": None,
                "mapping": None, "package_dir": None,
                "why": f"论文包的落点常量读不出来（{type(exc).__name__}: {exc}）"}
    out: dict[str, Any] = {"checked": True, "why": ""}
    for key, path in paths.items():
        out[key] = path.is_dir() if key == "package_dir" else path.is_file()
    return out


def package_state_of(package: Mapping[str, Any]) -> dict[str, Any]:
    """论文包的三档读数：`absent` / `partial` / `complete`（读不成 ⇒ `state=None`）。

    业主 2026-12-02：包在不在不挡派 G —— 没有包是"去成文"，缺件/要改是"去完善"。
    所以这一格要能分开这三档，而不是一个"有没有 `main.tex`"的布尔。
    """
    if package.get("checked") is False:
        return {"state": None, "missing": [],
                "why": str(package.get("why") or "论文包没查成")}
    missing: list[str] = []
    if package.get("tex") is not True:
        missing.append("main.tex")
    if package.get("pdf") is not True:
        missing.append("main.pdf")
    if package.get("acceptance") is not True:
        missing.append("验收表")
    if package.get("mapping") is not True:
        missing.append("论文对应表")
    if not missing:
        return {"state": "complete", "missing": [], "why": ""}
    if package.get("tex") is not True:
        return {"state": "absent", "missing": missing, "why": ""}
    return {"state": "partial", "missing": missing, "why": ""}


def _documents_paper_row(store: Any) -> dict[str, Any]:
    """`documents` 里有没有论文行（三态）。那一行不等于盘上有包：继承来的
    `kind=paper, status=accepted` 也可能指向一个根本不存在的 `main.tex`
    （真机第二趟就是这样：M 按它去找 `out/package/main.tex` 扑了空，然后在
    第 9 步直接放弃成文）。所以这里的 `paper_row` 只当读数用。"""
    if store is None:
        return {"checked": False, "paper_row": None, "count": None,
                "why": "没有 store ⇒ documents 读不成（不是「没有论文行」）"}
    try:
        rows = [dict(r) for r in store.rows("documents")]
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成
        return {"checked": False, "paper_row": None, "count": None,
                "why": f"documents 表读不出来（{type(exc).__name__}: {exc}）"}
    papers = [r for r in rows if str(r.get("kind") or "") == "paper"]
    first = None
    if papers:
        from . import papermapping as _PM
        # 同一篇论文重新登记会留下多行：这一格下面写的是"最近一条"，就必须取现行
        # 那一行（与 papermapping.current_paper_documents / closing 同一口径），
        # 不能拿 store 里的第一条冒充最近一条。
        first = (_PM.current_paper_documents(papers) or [None])[0]
    return {"checked": True, "paper_row": (None if first is None else {
        "doc_id": str(first.get("doc_id") or ""),
        "status": str(first.get("status") or ""),
        "title": str(first.get("title") or "")[:60],
    }), "count": len(papers), "why": ""}


def landing_reading(store: Any, root: Any = "") -> dict[str, Any]:
    """「已经落地了几条」：有稿有签，或已被明确放弃（业主 2026-12-02 的落地下限）。

    口径与 `ledgerassets` 逐条同源（`_row_paths` / `_sign_index` / `_sign_of`），
    不另写第二套"签住"判据：

    - 一条命题行算落地 = 它的稿在盘上、且签台账里有干净的一签（`signed`）；
    - 或者这一行已被明确放弃（`status=abandoned`）—— 放弃也是"这条方向有结论"。

    三态：`statements` 读不出来、或签台账没查成 ⇒ `checked=False` + `landed_count=None`
    （不折成「一条都没落地」——那会让菜单说一句它没有依据的话）。
    """
    out: dict[str, Any] = {"checked": True, "landed_count": 0,
                           "signed_count": 0, "abandoned_count": 0, "why": ""}
    base = str(root or getattr(store, "root", "") or "")
    if store is None or not base:
        return {**out, "checked": False, "landed_count": None,
                "why": "没有 store / 工作区根 ⇒ 落地这一格没查成（不是「一条都没落地」）"}
    try:
        rows = [dict(r) for r in store.rows("statements")]
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成
        return {**out, "checked": False, "landed_count": None,
                "why": f"statements 表读不出来（{type(exc).__name__}: {exc}）"}
    try:
        index = _LA._sign_index(base)
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成（不折成「一条都没落地」）
        return {**out, "checked": False, "landed_count": None,
                "why": (f"签台账没查成（{type(exc).__name__}: {exc}）⇒ 落地这一格判不了"
                        "（不是「一条都没落地」）")}
    if not isinstance(index, Mapping):
        return {**out, "checked": False, "landed_count": None,
                "why": "签台账读不出索引 ⇒ 落地这一格判不了（不是「一条都没落地」）"}
    if not index.get("checked"):
        return {**out, "checked": False, "landed_count": None,
                "why": ("签台账没查成（" + "；".join(
                    str(p) for p in (index.get("problems") or [])[:2])
                    + "）⇒ 落地这一格判不了（不是「一条都没落地」）")}
    signed = abandoned = 0
    for row in rows:
        # 三态判定只走 lifecycle（`test_lifecycle_three_states_single_source` 的 g）：
        # 这里不拿 `"abandoned"` 字面比 —— 那一档由 `lifecycle.STATEMENT_STATE_OF` 认。
        if _LC.STATEMENT_STATE_OF.get(str(row.get("status") or "")) == _LC.ABANDONED:
            abandoned += 1
            continue
        paths = _LA._row_paths(row)
        present = [rel for rel in paths if (Path(base) / rel).is_file()]
        if not present:
            continue
        if _LA._sign_of(base, present, index).get("state") == "signed":
            signed += 1
    out.update(signed_count=signed, abandoned_count=abandoned,
               landed_count=signed + abandoned)
    return out


def write_menu(task_text: Any, store: Any, root: Any = "", *,
               closing_consulted: bool | None = None) -> dict[str, Any]:
    """成文这道门的读数（只读、不给结论）。返回见模块 docstring。

    `closing_consulted`：这一趟跑过 `conductor.closing` 没有（调用方从循环自己的
    账上读，`agent_loop.closing_gate_consulted`）。`None` = 这一趟没有那一格读数
    （不是「没跑过」）。
    """
    want = task_wants_paper(task_text)
    base = str(root or getattr(store, "root", "") or "")
    package = package_reading(base)
    package_state = package_state_of(package)
    if base:
        basis = _LA.asset_basis_of(base)
    else:
        basis = {"checked": False, "present": False, "sufficient": None,
                 "why": "没有工作区根 ⇒ 成文依据没查成（不是「没写」）"}
    documents = _documents_paper_row(store)
    landing = landing_reading(store, base)

    # ---- 三条触发条件逐条判（包在不在不参与：业主 2026-12-02） --------------
    not_yet: list[str] = []
    if want["state"] != "paper":
        not_yet.append(f"题面没要论文（{want['why']}）")
    if basis.get("sufficient") is None:
        not_yet.append(("`out/report/ASSET-BASIS.json` 没写" if not basis.get("present")
                        else "成文依据读不出来") + "（读不到你自己判断的 `sufficient`）")
    elif basis.get("sufficient") is False:
        not_yet.append("你自己判断的资产还不够（`sufficient=false`，先把缺口补上）")
    if landing.get("checked") is False:
        not_yet.append("落地这一格没查成（判不了有没有一条可写的结论）")
    elif int(landing.get("landed_count") or 0) <= 0:
        not_yet.append("研究一条都没落地（还没有一条做到的结论可写）")

    #: 三条都成立就把它当"下一步的默认动作之一"；包在不在不参与这一判。
    offer = bool(want["state"] == "paper"
                 and basis.get("sufficient") is True
                 and landing.get("checked") is not False
                 and int(landing.get("landed_count") or 0) > 0)

    # ---- 还缺什么才能收工（只列缺的那几条） --------------------------------
    missing: list[str] = []
    if package.get("tex") is not True or package.get("pdf") is not True:
        missing.append("paper_package")
    if package.get("acceptance") is not True:
        missing.append("acceptance")
    if package.get("mapping") is not True:
        missing.append("mapping")
    if not (basis.get("present") and basis.get("checked")):
        missing.append("asset_basis")
    if closing_consulted is False:
        missing.append("closing")

    return {
        "checked": bool(package.get("checked") or want["state"] != "unknown"),
        "wants_paper": want,
        "package": package,
        "package_state": package_state,
        "basis": {k: basis.get(k) for k in ("checked", "present", "sufficient", "why")},
        "documents": documents,
        "landing": landing,
        "offer_dispatch": offer,
        "not_yet": not_yet,
        "missing": missing,
    }


def _trigger_line(reading: Mapping[str, Any]) -> str:
    """判据 a 的那一行（带触发条件）。`TRIGGER_HEAD` 被摘成空串 ⇒ 整行不给。"""
    if not TRIGGER_HEAD:
        return ""
    return (f"- {TRIGGER_HEAD}：题面要论文（\"整理成论文 / 交付论文 / 稿件\"）"
            "∧ **盘上有没有论文包都不挡派 G**（没有包 ⇒ 去成文；包在但缺件 / 要改 ⇒ 去完善）"
            "∧ **你自己判断资产够写了**（写进 `out/report/ASSET-BASIS.json` 的 `sufficient`"
            " —— 那一格是你的判断，框架不替你算）。")


def _package_text(reading: Mapping[str, Any]) -> str:
    """论文包那一段的读数（三档 + 缺哪几件）。"""
    package = dict(reading.get("package") or {})
    state = dict(reading.get("package_state") or {})
    if package.get("checked") is False:
        return "没查成（" + str(package.get("why") or "") + "）"
    kind = state.get("state")
    if kind == "complete":
        return ("四件齐（`out/package/main.tex` / `main.pdf` / 验收表 / 对应表）"
                "—— 要改正文 / 补对应表 / 重编，照样派 G")
    if kind == "partial":
        return ("包在但缺件（缺：" + "、".join(str(x) for x in (state.get("missing") or []))
                + "）—— 派 G 去完善")
    return "没有（`out/package/main.tex` 不在）—— 派 G 去成文"


def _basis_text(reading: Mapping[str, Any]) -> str:
    """资产判断那一段的读数：`sufficient` 是 M 自己的判断，框架只抄不算。"""
    basis = dict(reading.get("basis") or {})
    if bool(basis.get("present")) and bool(basis.get("checked")):
        if basis.get("sufficient") is True:
            return ("你自己判断=`sufficient=true`（`out/report/ASSET-BASIS.json`；"
                    "那一格是你的判断，框架不替你算）")
        if basis.get("sufficient") is False:
            return ("你自己判断=`sufficient=false`（`out/report/ASSET-BASIS.json`；"
                    "先把缺口补上）")
        return "写了但没写 `sufficient` 这一格"
    if bool(basis.get("present")):
        return "读不出来（" + str(basis.get("why") or "") + "）"
    return "没写（盘上没有 `out/report/ASSET-BASIS.json`）"


def _landing_text(reading: Mapping[str, Any]) -> str:
    """落地那一段的读数（三态如实：读不成写读不成）。"""
    landing = dict(reading.get("landing") or {})
    if landing.get("checked") is False:
        return "没查成（" + str(landing.get("why") or "") + "）"
    landed = int(landing.get("landed_count") or 0)
    if landed <= 0:
        return "一条都没落地"
    return (f"已落地 {landed} 条（有稿有签 {int(landing.get('signed_count') or 0)} 条"
            f" + 明确放弃 {int(landing.get('abandoned_count') or 0)} 条）")


def _reading_line(reading: Mapping[str, Any]) -> str:
    """这一拍三条各读到什么（三态如实：读不成写读不成）。"""
    want = dict(reading.get("wants_paper") or {})
    documents = dict(reading.get("documents") or {})
    want_text = {"paper": "要论文", "not_paper": "不要论文",
                 "unknown": "判不了（没题面）"}.get(str(want.get("state") or ""), "判不了")
    if documents.get("checked") is False:
        docs_text = "documents 读不成"
    elif documents.get("paper_row"):
        row = dict(documents.get("paper_row") or {})
        docs_text = (f"documents 里有 {documents.get('count')} 条 `kind=paper`"
                     f"（最近一条 `doc:{row.get('doc_id')}`，status={row.get('status')}）"
                     "——有一行不等于盘上有包")
    else:
        docs_text = "documents 里没有 `kind=paper` 的行"
    return ("- 这一拍三条各读到什么：题面=" + want_text
            + "；论文包=" + _package_text(reading)
            + "；资产判断=" + _basis_text(reading)
            + "；落地=" + _landing_text(reading)
            + "；" + docs_text + "。")


def _option_line(reading: Mapping[str, Any]) -> str:
    """判据 b 的那一行：条件成立 ⇒ 派 G 是下一步的默认动作之一。

    两行一起给：先"什么时候可以派"，再"一条都没落地时别派"（`LANDING_FLOOR`）。
    后者是业主 2026-12-02 的边界：研究全没落地时成文没有承重结论可写，写出来是空壳。
    """
    if reading.get("offer_dispatch"):
        main = "- " + OPTION_LINE
    else:
        primary = [str(x) for x in (reading.get("not_yet") or [])]
        if any(x.startswith("研究一条都没落地") for x in primary):
            main = ("- 这一拍**还不到派 G 的时候**：还没有一条方向做到「有稿、有签"
                    "（或明确放弃）」—— 先从至少一条方向做起。")
        else:
            why = "；".join(primary) or "有一条读不到"
            main = ("- 这一拍三条还没同时成立（" + why + "）⇒ 先把缺的那一条补上；"
                    "补上之后**派 G 成文**就是下一步的默认动作之一。")
    if LANDING_FLOOR:
        return main + "\n- " + LANDING_FLOOR
    return main


def render_write_menu(reading: Mapping[str, Any]) -> str:
    """把读数渲染成 M 提示词里那一段（非论文任务 ⇒ 空串）。

    两行是一对：触发条件那一行（判据 a）在，才给"下一步"那一行（判据 b）。
    反真空就是摘掉前者 —— 后者必须跟着消失，否则判据 b 会靠半句话活着。
    """
    want = dict(reading.get("wants_paper") or {})
    if want.get("state") != "paper":
        return ""
    lines = ["【成文这道门（你的行动菜单，不是闸）】"]
    trigger = _trigger_line(reading)
    if trigger:
        lines.append(trigger)
        lines.append(_option_line(reading))
    lines.append(_reading_line(reading))
    missing = [str(x) for x in (reading.get("missing") or [])]
    if missing:
        body = "；".join(f"{i + 1}) {CLOSING_ITEM_TEXTS.get(key, key)}"
                         for i, key in enumerate(missing))
        lines.append("- 还缺什么才能收工：" + body + "。")
    else:
        lines.append("- 还缺什么才能收工：这一屏的四个落点都在盘上、收工门也跑过了 —— "
                     "逐格结论看 `conductor.closing` 的读数。")
    return "\n".join(lines) + "\n"


__all__ = ["CLOSING_ITEM_TEXTS", "LANDING_FLOOR", "OPTION_LINE", "PAPER_NEGATIONS",
           "PAPER_TOKENS", "TRIGGER_HEAD", "landing_reading", "package_reading",
           "package_state_of", "render_write_menu", "task_wants_paper", "write_menu"]
