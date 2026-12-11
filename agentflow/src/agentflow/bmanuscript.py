# -*- coding: utf-8 -*-
"""B 的改写手稿：B 要把「改写后的正文」交给 V 签，先得有可签的载体。

## 为什么需要这一层

B 的改写要有可签的载体：给 B 手稿签块（与 F/E 同形）。

V 的签落点只有两处：在册命题的台账行、或一份手稿里的签块（`vsigns`）。
B 改写在册证明时，正文与在册命题的正文不同 ⇒ 旧签对不上新正文，台账行也盖不住；
它需要的是一份自己的手稿：`reports/b-proof-<B稿号>.md`，与 F / E 同形
（`## 命题` / `## 证明` / `## 依赖` 三节）。V 读这一份、三转成立后由收方秘书
（`secretary:B`）把签块落回稿里；B 再带这份稿调 `own.register_statement`，
`vsigns.manuscript_sign_standing` 读到「签到位」⇒ 第 3 位翻真、`reviewed=true`。

## B 稿号与命题号解耦

B 的稿名曾经是 `reports/b-proof-<命题号>.md`（`relpath(statement_id)` 拼出来的），
与 F 早先"稿名带命题号/计划号"是同一个毛病：名字里的数字同时被当成两种身份。
现在 B 的稿号由 `manuscriptids.next_manuscript_id(root, family="b-proof")` 发
（`counters.bmanuscript` 一条独立号段），稿名只回答"这是第几份 B 稿"。稿与命题的
对应关系不写在稿头（业主 2026-11-13：「稿里没有命题号，任何稿里都没有命题号」），
记在 `statements` 行的逐路径记录里（`manuscriptpaths` 的 `manuscripts`：路径号 ⇒
稿路径，落稿那一刻写一条）；重新落同一命题时按那一格找回它自己那份稿。

一个稿号 = 一份文件 = 一份证明。老盘上的 `reports/b-proof-<命题号>.md` 只读兼容：
名字形状与新名字逐字相同（都是六位），所以分类 / 读正文 / 认签三件事一个字都不用
改；只是新写路径不再把命题号写进稿名。

## 谁写这份稿

B 没有文件写口（工具面只有 `table.*` / `manuscripts.read|list` 这类），所以稿由框架
在 B 的登记入口（`AgentB.register_statement`）里按 B 交上来的正文渲染 ——
B 交的是内容，落盘的是框架，签由收方秘书落。这与 F/E 的分工一致：
作者只写内容，收方读稿落签。

## 与 F 的证明手稿共用一份实现

命名 / 渲染 / 搬签 / 落盘事务 / 拒信码全部在 `agentflow.manuscriptform`（与 F 共用）；
本模块的 `render` / `relpath` / `is_relpath` / `land_rewrite` 只做转发与适配。
`land_rewrite` 的 `write_dependencies` 与 F 的 `promote` 是同一条事务：落边失败
⇒ 刚写的稿回滚，不留半截。

## 三态（写侧）

- `written=True`：这一趟把稿写下了（或重写成新正文，旧稿没有签可毁）；
- `written=False, preserved=True, signed=True`：目标稿已经是同一份正文的已签版
  ⇒ 一个字节都不动（不许用一份新正文盖掉签住的那一份）；
- `written=False, problem={...}`：目标稿已签、而这一笔要写的是另一份正文 ⇒ 不覆盖，
  把冲突留在读数里（签另算不是毁签）；B 要改这一版，得先让旧签失效/换一份稿。

判据：`tests/test_b_rewrite_manuscript_gets_signed.py`（a 正控 / b 无签仍拒 / c 反真空）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from . import depsection as _DS
from . import manuscriptform as _MF
from . import vsigns as _VS

#: 手稿落点（与 F/E 同一个目录；唯一来源在 `manuscriptform`）。
MANUSCRIPT_DIR = _MF.dir_of("b-proof")
#: 文件名前缀（`reports/b-proof-<B稿号>.md`；B 自己那条号段发的号）。
PREFIX = _MF.PREFIX[_MF.FAMILY_B]

#: 稿头里"第几份证明"那一行（渲染与读侧同一个拼法）。
PROOF_NO_PREFIX = _MF.PROOF_NO_MARK


def relpath(statement_id: Any, proof_no: Any = 1) -> str:
    """这一条命题的 B 改写手稿落点（工作区相对）；号不合法 ⇒ 空串（不猜位置）。

    老盘的只读口径（新写路径不再用它）：B 的稿名就是
    `reports/b-proof-<命题号>.md`，老盘上那些稿仍是这个形状，读侧要能拼回它们。新写路径的落点由
    `manuscriptids.canonical_rel(稿号, family="b-proof")` 决定 —— 号来自 B 自己的
    计数器，不是命题号。

    拼名转发到 `manuscriptfamily.relpath` 的 `strict=False` 那一档（同一套校验，
    失败回空串 —— 与既有返回值契约一致）。
    """
    from .manuscriptfamily import relpath as _impl
    return _impl("b-proof", str(statement_id or "").strip(), proof_no or 1,
                 strict=False)


def _b_entry_is_this_proposition(root: Any, rel: Any, row: Mapping[str, Any]) -> bool:
    """这份 B 稿的稿头命题指纹，是不是就是这一行的命题（族缺失那一档的退路）。

    只在"行上没记 `manuscript_family`"时用：族不可读 ⇒ 裸号不能直接当 B 号，但稿
    自己带着 `- 命题指纹：`（`proofregistry.parse_entry` 的既有读数）。指纹对上 ⇒
    这份稿就是这一行的稿，可以复用；对不上 / 稿头没有指纹 ⇒ 不认（调用方发新号）。

    为什么不是"正文 sha 对上"：B 的改写稿正是"正文要换"的那一份，正文 sha 与行上
    现值本来就不同；命题指纹才是"这一份稿讲的是不是同一件事"。

    实现只有一处：:func:`_entry_owner_reading`（它还要给"为什么对不上"的人话）。
    """
    return bool(_entry_owner_reading(root, rel, row).get("owns"))


def _entry_owner_reading(root: Any, rel: Any, row: Mapping[str, Any]) -> dict[str, Any]:
    """`rel` 这份稿讲的是不是 `row` 这一条命题（纯读；三态）。

    ## 为什么这一格必须存在（R3，2026-12-01）

    `manuscript_id_for_statement` 的最后一条退路是"老盘按命题号拼的名字"
    （`manuscripts/B/b-proof-<命题号>.md`）。可新布局的 B 稿号是独立号段
    （`counters.bmanuscript`），那个名字随时可能撞上别条命题的 B 稿：
    真机 `paper-rewrite-2` 的 `manuscripts/B/b-proof-000009.md` 是 stmt:000011 证明的
    副本（稿头 `- 命题指纹：2e44e32b…`），而 B 要优化的是 stmt:000009
    （指纹 `b9939458…`）。旧退路照裸号认 ⇒ `land_manuscript` 拿那份稿的 sha 去比
    （受控拒 `stale_target` 里印的是 04790f21…，那是别人的正文），并把它 `## 命题`
    的指纹当成"登记条目里那一条"（受控拒 `refused`：2e44e32b… → b9939458…）。
    两次拒都指错行。

    所以"按名字认稿"必须再核一次内容身份：稿头 `- 命题指纹：`（
    `proofregistry.parse_entry` 的既有读数），稿头没有就退到稿里 `## 命题` 那一节
    的正文现算。两样都认不出 ⇒ `owns=False`（宁可发新号，不覆盖别人的稿）。

    返回 `{checked, owns, how, fingerprint, want, why}`：
    `checked=False` 只出现在"这份稿读不出来"那一档（没查成，不是"不是它的"）。
    """
    from . import proofregistry as _PR

    out: dict[str, Any] = {"checked": True, "owns": False, "how": "",
                           "fingerprint": "", "want": "", "why": ""}
    want_text = str(row.get("statement_full") or "").strip()
    if not want_text:
        out["why"] = ("这一行没有命题正文（`statement_full` 是空的）⇒ 没有指纹可比，"
                      "不认这份稿（不是「它就是这一行的」）")
        return out
    out["want"] = _PR.proposition_fingerprint(want_text)
    try:
        text = (Path(str(root)) / str(rel)).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        out.update(checked=False,
                   why=(f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）⇒ "
                        "核不了它是谁的稿（没查成）"))
        return out
    entry = _PR.parse_entry(text) or {}
    got = str(entry.get("fingerprint") or "").strip().lower()
    how = "稿头 `- 命题指纹：`"
    if not got:
        _head, sections = _PR.split_sections(text)
        prop = next((str(body) for name, body in sections if name == "命题"), "").strip()
        got = _PR.proposition_fingerprint(prop) if prop else ""
        how = "稿里 `## 命题` 那一节的正文"
    out["fingerprint"] = got
    out["how"] = how if got else ""
    if not got:
        out["why"] = (f"`{rel}` 的身份核不出来：稿头没有 `- 命题指纹：`、稿里也没有 "
                      "`## 命题` 那一节 ⇒ 不按裸号认（同号的两族稿是两个号段）")
        return out
    out["owns"] = got == out["want"]
    out["why"] = (
        f"`{rel}` 的{how}对上这一行的命题" if out["owns"]
        else (f"盘上有 `{rel}`，但它的{how}是 {got[:12]}…，而这一行（stmt 命题）是 "
              f"{out['want'][:12]}… ⇒ 不是它的稿（B 的稿号与命题号是两套号段，裸号撞上了）"))
    return out


def manuscript_id_for_statement(root: Any, statement_id: Any, *,
                                store: Any = None) -> dict[str, Any]:
    """这一条命题「自己那份 B 稿」是哪一份（读 durable 记录，不读稿头）。

    ## 稿里没有命题号（业主 2026-11-13）

    改前这一格扫 `reports/b-proof-*.md`、读稿头 `- 命题号：stmt:<号>` 那一行。裁定
    逐字：「稿里没有命题号，任何稿里都没有命题号」⇒ 那一行不再写，也就不能再拿它
    当证据。现在的证据链按强度：

    1. `manuscriptpaths.path_reading` 的逐路径记录（`statements.manuscripts`：
       路径号 ⇒ 稿路径；B 落稿那一刻就写一条，收录回执再核一次）里属于本族的那一份；
    2. 老盘按命题号拼的名字 `reports/b-proof-<命题号>.md`（只读兼容，不新写）；
    3. 两处都没有 ⇒ `found=False`（查过了、没有）。

    多条同命题（优化副本会让同一命题短暂有两份 B 稿）：未签的那一份优先 —— B 正在改
    的就是它；已签的那一份按冻结纪律只读。三态不折平：`checked=False` ⇒ 这一趟没法查。
    """
    out: dict[str, Any] = {"checked": False, "found": False, "manuscript_id": "",
                           "path": "", "candidates": [], "signed": False, "why": ""}
    sid = str(statement_id or "").strip()
    if not sid:
        out.update(checked=True, why="没给命题号 ⇒ 没有可找的稿（不是「没有这份稿」）")
        return out
    if root is None or str(root) == "":
        out["why"] = "这一趟没有工作区根 ⇒ 查不了（不是「没有这份稿」）"
        return out
    hits: list[tuple[bool, str, str]] = []
    if store is not None:
        from . import manuscriptpaths as _MP

        reading = _MP.path_reading(store, root, statement_id=sid)
        if reading.get("checked"):
            for one in reading.get("paths") or ():
                rel = str((one or {}).get("manuscript") or "").strip().replace("\\", "/")
                if not rel or not is_relpath(rel):
                    continue
                text = ""
                try:
                    text = (Path(str(root)) / rel).read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    # 读不出来就当他没读过这份稿：这一格的结论只会更保守（宁可判没读成），
                    # 不会因此放行任何写入。
                    pass
                block = _VS.manuscript_sign_reading(text, manuscript_path=rel) if text else {}
                hits.append((bool(block.get("found")), rel,
                             str((one or {}).get("manuscript_id") or "")))
        else:
            out["why"] = ("逐路径记录读不出来 ⇒ 查不了（不是「没有这份稿」）："
                          + str(reading.get("why") or "未知原因"))
            return out
    out["candidates"] = [rel for _signed, rel, _mid in hits]
    if hits:
        hits.sort(key=lambda item: (item[0], item[1]))
        signed_any, rel, mid = hits[0]
        out.update(checked=True, found=True, manuscript_id=mid, path=rel,
                   signed=signed_any,
                   why=(f"逐路径记录里 stmt:{sid} 的稿指向 `{rel}`（候选 "
                        f"{len(hits)} 份；这一份{'已' if signed_any else '未'}签）"))
        return out
    # ---- 落稿那一刻记下的 `manuscript_id`（`path_group=0` 那一档的 durable 记录） ----
    #
    # 路径还没分（首次落稿 / 老调用面）时 `manuscripts` 那一格不写（写了会让
    # `path_reading` 把"还没挂进台账的那一份"算成一条路径）。这一档记在行上的
    # `manuscript_id`：只有它确实是「本族」的稿才算 —— 否则那一格是 F 的稿号
    # （同一格两个号段），不能当 B 稿。
    #
    # 2026-11-26（MSIDENT）：改前"确实是本族"的判据是「盘上有没有那个名字」
    # （`manuscripts/B/b-proof-<号>.md` 在不在）。那个判据挡不住"同号属于别的
    # 命题"：真机 sunflower-digest-3 的 stmt:000027 记着 F 的稿号 000004，
    # `b-proof-000004.md` 恰是 stmt:000022 的稿 ⇒ 这一格把 000022 的稿认成 000027
    # 的，下一笔改写就覆盖了别人的正文。稿身份是 `(族, 稿号)`（K6②），所以这里
    # 先问「族」：只有这一行自己记着族是 b-proof（含老行从逐路径记录现认，见
    # `statementledger.statement_manuscript_identity`）时，裸号才是 B 号的候选；
    # 族缺失的老行退一步按「稿头命题指纹」核「这份 B 稿就是这一条命题的」——
    # 指纹也是既有读数（`proofregistry.read_entry` 的 `fingerprint`），不新开一格。
    # 两样都对不上 ⇒ `found=False`（调用方发新号），绝不拿别条命题的稿顶上。
    #: 这一条命题的台账行（读不到就是空 dict；下面"按名字认稿"那一步要用它核身份）。
    _row: dict[str, Any] = {}
    if store is not None:
        try:
            from . import statementledger as _SL

            _row_got = _SL.by_id(store, stmt_id=sid)
        except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
            out["why"] = f"`statements` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
            return out
        if _row_got.get("checked"):
            _row = dict(_row_got.get("row") or {}) if _row_got.get("found") else {}
            _mid_now = str(_row.get("manuscript_id") or "").strip()
            if _mid_now:
                _rel_now = f"{MANUSCRIPT_DIR}/{PREFIX}{_mid_now}.md"
                _path_now = Path(str(root)) / _rel_now
                _fam_now = str(_SL.statement_manuscript_identity(_row).get("family") or "")
                _owns_now = _fam_now == "b-proof"
                if not _owns_now and not _fam_now:
                    _owns_now = _b_entry_is_this_proposition(root, _rel_now, _row)
                if not _owns_now:
                    out["why"] = (
                        f"行上的 `manuscript_id={_mid_now}` 不是这一行的 B 稿"
                        f"（族 {_fam_now or '未记'}，稿头指纹也对不上这一行的命题）⇒ "
                        "不按裸号拼 B 稿名（同号另一族 / 别条命题的稿都不算）")
                elif _path_now.is_file():
                    try:
                        _text_now = _path_now.read_text(encoding="utf-8")
                    except (OSError, UnicodeDecodeError):
                        _text_now = ""
                    _block_now = (_VS.manuscript_sign_reading(
                        _text_now, manuscript_path=_rel_now) if _text_now else {})
                    out.update(checked=True, found=True, manuscript_id=_mid_now,
                               path=_rel_now, candidates=[_rel_now],
                               signed=bool(_block_now.get("found")),
                               why=(f"行上的 `manuscript_id` 指着本族稿 `{_rel_now}`"
                                    "（落稿那一刻记的）"))
                    return out
    # ---- 老盘的只读兼容：按命题号拼的名字（新写路径不再产生这一形状） -----------
    #
    # 2026-12-01（R3）：这一条退路必须核内容身份才认。新布局的 B 稿号是独立号段
    # （`counters.bmanuscript`）⇒ `b-proof-<命题号>.md` 这个名字随时撞上别条命题的稿：
    # 真机 paper-rewrite-2 的 `manuscripts/B/b-proof-000009.md` 是 stmt:000011 的副本，
    # 而 B 要优化 stmt:000009 ⇒ `land_manuscript` 拿那份稿的 sha 去比（`stale_target`
    # 印的是别人的 04790f21…），并把它的 `## 命题` 当成"登记条目里那一条"
    # （`refused`：2e44e32b… → b9939458…）。两次拒都指错行。
    # 所以这里先问 `_entry_owner_reading`：指纹是这一行的才认。
    legacy_rel = f"{MANUSCRIPT_DIR}/{PREFIX}{sid}.md"
    legacy_path = Path(str(root)) / legacy_rel
    if legacy_path.is_file():
        owner = _entry_owner_reading(root, legacy_rel, _row)
        if not owner.get("checked"):
            out.update(checked=False, why=(
                str(owner.get("why") or "")
                + " ⇒ 这一格没查成（不是「没有这份稿」，也不按裸号认）"))
            return out
        if not owner.get("owns"):
            out.update(checked=True, why=(
                str(owner.get("why") or "")
                + f" ⇒ `stmt:{sid}` 还没有自己的 B 稿（按裸号认会改写别人的正文）"))
            return out
        try:
            text = legacy_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            text = ""
        block = _VS.manuscript_sign_reading(text, manuscript_path=legacy_rel) if text else {}
        out.update(checked=True, found=True, manuscript_id=sid, path=legacy_rel,
                   candidates=[legacy_rel], signed=bool(block.get("found")),
                   why=(f"老盘按命题号命名的稿 `{legacy_rel}`（只读兼容；{owner.get('how')}对上）"))
        return out
    out.update(checked=True,
               why=(f"stmt:{sid} 的逐路径记录里没有 B 稿、老盘名字 `{legacy_rel}` 也不在盘上 "
                    "⇒ 这一条命题还没有 B 稿"))
    return out


def manuscript_id_for_path(root: Any, statement_id: Any, path_group: Any,
                          *, store: Any = None) -> dict[str, Any]:
    """这一条路径的 B 改写稿是哪一份（逐路径记录的唯一读口）。

    ## 为什么不能再用 `manuscript_id_for_statement` 当唯一证据
    那个函数回答的是"这一条命题自己那份 B 稿"（按 `statements` 行的逐路径记录找，
    未签优先）。业主 2026-11-12 的裁定是「两条路径各一份 B 改写稿」：同一命题的路径 1
    与路径 2 必须落在两个稿号上。按命题找只会挑中其中一份 ⇒ 第二条路径会覆盖第一条
    的载体。路径身份不写稿头（业主：「路径在产出侧也不标注」），唯一的事实来源是
    `manuscriptpaths` 的逐路径记录（`verifications[].path_group` + `manuscript`）。

    ## 三态（不折平）
    - `checked=False` ⇒ 这一趟读不到路径记录（没给根 / 台账读不出来）—— "没查成"；
    - `checked=True, path_exists=False` ⇒ 查过了、第 n 条路径还没在册（不猜）；
    - `checked=True, path_exists=True, found=False` ⇒ 路径在册、还没有 B 的改写稿
      （调用方应为它新开一份，而不是回头按命题挑一份已有的）；
    - `found=True` ⇒ 这一条路径的 B 改写稿就是 `manuscript_id` / `path`。

    返回键：`checked / found / path_exists / path_group / manuscript_id / path /
    candidates / basis / why`。`basis` 说明这一份是怎么认出来的（`path_manuscript` =
    路径记录第一份稿就是它；`verification_manuscript` = 同号签行里那一份 B 稿）。
    """
    out: dict[str, Any] = {
        "checked": False, "found": False, "path_exists": False,
        "path_group": int(path_group or 0), "manuscript_id": "", "path": "",
        "candidates": [], "basis": "", "why": "",
    }
    try:
        group = int(path_group or 0)
    except (TypeError, ValueError):
        group = 0
    if group < 1:
        out.update(checked=True, why=(
            f"路径号必须是正整数（收到 {path_group!r}）⇒ 路径身份不成立，不按命题猜"))
        return out
    sid = str(statement_id or "").strip()
    if not sid:
        out.update(checked=True, why="没给命题号 ⇒ 没有路径可认（不是「没有这份稿」）")
        return out
    if root is None or str(root) == "":
        out.update(why="这一趟没有工作区根 ⇒ 查不了（不是「没有这份稿」）")
        return out
    from . import manuscriptpaths as _MP

    reading = _MP.path_reading(store, root, statement_id=sid)
    if not reading.get("checked"):
        out.update(why=("路径记录读不出来 ⇒ 不猜第几条："
                        + str(reading.get("why") or "未知原因")))
        return out
    paths = [dict(one) for one in (reading.get("paths") or ())]
    out["candidates"] = [str(one.get("manuscript") or "") for one in paths]
    hit = next((one for one in paths if int(one.get("path_group") or 0) == group), None)
    if hit is None:
        out.update(checked=True, why=(f"第 {group} 条路径还没在册 ⇒ 不落稿"
                                      "（不许落一份稿、回头再猜它是第几条）"))
        return out
    out["path_exists"] = True
    # 1) 路径记录点名的那一份就是 B 的改写稿 ⇒ 就是它
    rel = str(hit.get("manuscript") or "").strip()
    if rel and is_relpath(rel):
        out.update(checked=True, found=True, manuscript_id=_manuscript_id_for_rel(rel),
                   path=rel, basis="path_manuscript",
                   why=f"第 {group} 条路径的稿记录点名 `{rel}`")
        return out
    # 2) `path_reading` 每条路径只留第一份 manuscript（F 的源稿常排在前面）；
    #    B 的改写稿与它同属一条路径，落在同号的 `verifications` 行里。
    from . import verifications as _VR

    try:
        rows, _bad = _VR.list_verifications(root, statement_id=sid, limit=None)
    except Exception:  # noqa: BLE001 —— 读不到签行不算"没有 B 稿"
        out.update(checked=True, why=(
            f"第 {group} 条路径在册，而签行读不出来 ⇒ 不猜它有没有 B 改写稿"))
        return out
    hits: list[str] = []
    for one in rows or ():
        doc = dict(one or {})
        try:
            row_group = int(doc.get("path_group") or 0)
        except (TypeError, ValueError):
            row_group = 0
        if row_group != group:
            continue
        cand = str(doc.get("manuscript") or doc.get("object_path") or "").strip()
        if cand and is_relpath(cand):
            hits.append(cand)
    if hits:
        # 同一路径可能有多份 B 稿（改稿留痕 / 多轮优化）：取最后一条签行那一份
        # （台账行序 = 时间序，最后那一份是这一条路径现在的载体）。
        rel = hits[-1]
        out.update(checked=True, found=True, manuscript_id=_manuscript_id_for_rel(rel),
                   path=rel, basis="verification_manuscript",
                   why=f"第 {group} 条路径的同号签行里有 B 稿 `{rel}`（{len(hits)} 份候选）")
        return out
    out.update(checked=True, why=(
        f"第 {group} 条路径在册，但它的记录里还没有 B 的改写稿 ⇒ B 要为它新开一份"
        "（不许回头按命题挑一份已有的：那会把两条路径合成一份）"))
    return out


def _manuscript_id_for_rel(rel: Any) -> str:
    """`reports/b-proof-<号>.md` ⇒ 号（认不出 ⇒ 空串，不猜）。"""
    parsed = _VS.parse_manuscript_name(str(rel or "").strip())
    if not (parsed.get("checked") and parsed.get("family")):
        return ""
    return str(parsed.get("manuscript_id") or "")


def is_relpath(value: Any) -> bool:
    """这一串字是不是「B 的改写手稿」那一形态（`reports/b-proof-<数字>.md`）。

    与 `er.is_manuscript_relpath` 同一条纪律：只判形态、不判它不在盘上；
    绝对路径 / 含 `..` / 别的目录一律不认（"稿在哪"不许随机器变）。解析只走
    `vsigns.parse_manuscript_name`（与 F 同一处），这里只多判"是不是 b- 这一族"。
    """
    raw = str(value or "").strip().replace("\\", "/")
    parsed = _VS.parse_manuscript_name(raw)
    if not (parsed.get("checked") and parsed.get("family")):
        return False
    return str(parsed.get("name") or "").startswith(PREFIX)


def render(*, statement_full: Any, proof_text: Any, statement_id: Any = "",
           label: Any = "", proof_no: Any = 0,
           dependency_section: str = "", proposition: Any = None,
           plan_id: Any = "", sid: Any = "", wash_actor: Any = "",
           wash_filled: Any = "", title: Any = "") -> str:
    """渲染一份 B 的改写手稿（纯函数，逐字节可复现）。

    三节与 F/E 同形：`## 命题` 是这条命题的完整正文（含假设），`## 证明` 是 B 改写后
    的正文（被签的就是这一节），`## 依赖` 是三列表（三列必填；路径号不进稿，空表也是声明）。
    实现本体是
    `manuscriptform.render_proof_manuscript`（F 的证明手稿走同一段代码），本函数只把
    B 的入参名换成那一套。

    `title` 与 `label` 分开：标题那一段来自来源稿的标题行，而 `- 标签：` 只有来源稿
    真有那一行时才写（b-稿不许凭自己的 `label` 多出一行）。
    """
    full = statement_full if proposition is None else proposition
    return _MF.render_proof_manuscript(
        _MF.FAMILY_B, title=(title or label), statement_id=statement_id,
        proposition=full, proof_text=proof_text,
        dependency_section=dependency_section, plan_id=plan_id, sid=sid,
        label=label, proof_no=proof_no, wash_actor=wash_actor,
        wash_filled=wash_filled)


def land_rewrite(root: Any, *, statement_id: Any, statement_full: Any,
                 proof_text: Any, label: Any = "", proof_no: Any = 0,
                 source_manuscript: Any = "", source_text: Any = "",
                 dependencies: Any = None,
                 plan_id: Any = "",
                 sid: Any = "", wash_actor: Any = "", wash_filled: Any = "",
                 title: Any = "", manuscript_id: Any = "",
                 producer: Any = "", instance: Any = "", task_id: Any = "",
                 instance_code: Any = "", store: Any = None,
                 write_dependencies: Callable[
                     [Sequence[Mapping[str, Any]]],
                     Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """把 B 的改写手稿写到 `reports/b-proof-<B稿号>.md`（三态见模块 docstring）。

    `manuscript_id` 是 B 自己那一条号段发的稿号。给了它，
    落点只按它拼（`:func:`manuscriptids.canonical_rel``）；不给 ⇒ 退回老盘的只读口径
    （`reports/b-proof-<命题号>.md`），那是老调用方的形状，新写路径一律给号。

    返回 `{ok, path, written, preserved, signed, text, why, problem, code, refused,
    manuscript_id, dependency_face, deps_written}`；`problem` 非空时一个字节都不写
    （已签的是另一份正文 / 目标读不出来）。

    ## `source_manuscript` / `source_text`（一条口径，一处解析）

    `source_manuscript` 按 :func:`source_manuscript_reading` 解析（线上是路径，
    进程内调用方也可以给正文）。解析出来的正文先过与 F 同一套 `validate_manuscript`
    （形状 / 依赖段）：来源稿多命题或没有依赖段 ⇒ 两族同一个受控码与同一句 detail。
    路径读不到 ⇒ 受控拒 `source_manuscript_unreadable`（改前它被当成正文静默
    解析成 0 行，B 稿的依赖段因此恒为空表）。

    已经解析过的正文走 `source_text`（显式，不再二次解释 —— 调用方
    `_land_b_manuscript` 已经用同一个解析口读过一次）。

    ## `dependencies`（B 的"补依赖面"参数格）

    显式给的行优先于来源稿抄下来的行（`dependency_rows_param` 接受行序列 /
    一段 `## 依赖` 表 / `cells` 那本登记的形状）；不给 ⇒ 抄来源稿那一节。
    行进了稿的 `## 依赖` 段，同时经 `write_dependencies` 落台账（`commit_manuscript`
    的同一次事务：落边失败 ⇒ 稿回滚），回执在 `dependency_face` 里逐格读数。
    """
    sid_text = str(statement_id or "").strip()
    mid = str(manuscript_id or "").strip()
    # 一个稿号 = 一份文件 = 一份证明：新写路径不按 `proof_no` 拼 `-p<N>` —— 名字只由
    # 稿号（或老盘回退的命题号）决定。`proof_no` 形参保留只为旧调用点不必改签名；
    # 它不参与命名（也不参与渲染：稿头那一行已退役）。
    name = _MF.name_reading(_MF.FAMILY_B, statement_id=sid_text,
                            manuscript_id=mid, proof_no=1)
    out: dict[str, Any] = {"ok": False, "path": str(name.get("path") or ""),
                           "manuscript_id": mid, "written": False, "preserved": False,
                           "signed": False, "text": "", "why": "", "problem": {},
                           "code": "", "refused": "",
                           "dependency_face": {}, "deps_written": 0}
    if not name.get("ok"):
        out.update(code=str(name.get("code") or _MF.BAD_MANUSCRIPT_NAME),
                   refused=str(name.get("code") or _MF.BAD_MANUSCRIPT_NAME),
                   why=str(name.get("why") or ""),
                   problem={"kind": str(name.get("code") or _MF.BAD_MANUSCRIPT_NAME),
                            "stage": "name", "why": str(name.get("why") or "")})
        return out
    if not str(proof_text or "").strip():
        out["why"] = "这一笔没有要改写的正文 ⇒ 不落 B 的手稿"
        return out
    # ---- 来源稿：路径 / 正文一处解析（线上是路径；读不到 ⇒ 受控拒） -------------
    if str(source_text or "").strip():
        src_reading = {"checked": True, "kind": SOURCE_BODY, "path": "",
                       "text": str(source_text or ""),
                       "why": "调用方已经解析过来源稿（`source_text`）"}
    else:
        src_reading = source_manuscript_reading(root, source_manuscript)
    out["source_manuscript_reading"] = dict(src_reading)
    if not src_reading.get("checked"):
        out.update(code=SOURCE_UNREADABLE, refused=SOURCE_UNREADABLE,
                   why=str(src_reading.get("why") or ""),
                   problem={"kind": SOURCE_UNREADABLE, "stage": "source",
                            "why": str(src_reading.get("why") or "")})
        return out
    source = str(src_reading.get("text") or "")
    if source.strip() and any(h in source for h in _SECTION_MARKS):
        verdict = _MF.validate_manuscript(source)
        if not verdict.get("ok"):
            out.update(code=str(verdict.get("code") or ""),
                       refused=str(verdict.get("code") or ""),
                       why=str(verdict.get("why") or ""),
                       problem={"kind": str(verdict.get("code") or ""),
                                "stage": "source", "why": str(verdict.get("why") or "")})
            return out
    # ---- 依赖面：显式给的行优先；否则抄来源稿那一节 -----------------------------
    explicit_rows, expl_reading = dependency_rows_param(dependencies)
    if explicit_rows:
        rows, rows_from = explicit_rows, f"dependencies 形参（{expl_reading.get('source')}）"
    else:
        rows, rows_from = dependency_rows(source), (
            f"来源稿那一节（{src_reading.get('kind') or 'absent'}）")
    out["dependency_face"] = {
        "checked": True, "rows": len(rows), "source": rows_from,
        "source_kind": str(src_reading.get("kind") or ""),
        "source_path": str(src_reading.get("path") or ""),
        "source_why": str(src_reading.get("why") or ""),
        "param_reading": dict(expl_reading),
        "write": {}, "written": 0,
    }
    text = render(statement_full=statement_full, proof_text=proof_text,
                  statement_id=sid_text, label=label, proof_no=proof_no,
                  dependency_section=_DS.render_dependency_section(
                      rows, proof_text=str(proof_text or "")),
                  plan_id=plan_id, sid=sid,
                  wash_actor=wash_actor, wash_filled=wash_filled, title=title)
    got = _MF.commit_manuscript(
        root, family=_MF.FAMILY_B, text=text, statement_id=sid_text,
        manuscript_id=mid, proof_no=1, old_rel="", retitle="none",
        dependency_rows=rows, write_dependencies=write_dependencies,
        producer=str(producer or ""), instance=str(instance or ""),
        task_id=str(task_id or ""), instance_code=str(instance_code or ""),
        store=store)
    out["dependency_face"]["written"] = int(got.get("deps_written") or 0)
    out["deps_written"] = int(got.get("deps_written") or 0)
    if str(got.get("refused") or "") == _MF.DEPENDENCY_EDGES_NOT_WRITTEN:
        out["dependency_face"]["write"] = dict(got.get("deps") or {})
    out["text"] = str(got.get("text") or text)
    out["path"] = str(got.get("path") or out["path"])
    out["manuscript_id"] = str(name.get("manuscript_id") or mid)
    out["written"] = bool(got.get("written"))
    out["preserved"] = bool(got.get("preserved"))
    out["signed"] = bool(got.get("signed"))
    out["problem"] = dict(got.get("problem") or {})
    out["code"] = str(got.get("refused") or "")
    out["refused"] = out["code"]
    if got.get("ok"):
        if out["preserved"] and out["signed"]:
            out["why"] = (f"`{out['path']}` 已经是这一份正文的已签版 ⇒ "
                          "一个字节都不动（签跟着正文走）")
        else:
            out["why"] = f"B 的改写手稿已写成：{out['path']}"
        out["ok"] = True
        return out
    if out["code"] == "target_holds_a_signed_version":
        out.update(preserved=True, signed=True)
    out["why"] = str(got.get("why") or "")
    return out


def promote_formal(root: Any, *, statement_id: Any, source: Any = "",
                   text: Any = "", delete_source: bool = False,
                   manuscript_id: Any = "",
                   write_dependencies: Callable[
                       [Sequence[Mapping[str, Any]]],
                       Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """把 B 这一族的一份稿改成 `reports/b-proof-<B稿号>.md`（转发到唯一实现）。

    F 的 `promote_manuscript` 与它是同一段代码（`manuscriptform.promote_formal`），
    两族各一次改名时签块按同一条判据搬、第 9 格按新名重算。

    `manuscript_id`：给了就只按 B 自己的稿号命名；不给则退回老盘口径
    （`b-proof-<命题号>`，只对老盘有意义）。
    """
    return _MF.promote_formal(
        root, family=_MF.FAMILY_B, statement_id=statement_id, source=source,
        text=text, delete_source=delete_source, manuscript_id=manuscript_id,
        write_dependencies=write_dependencies)


def read_rewrite(root: Any, rel: Any) -> dict[str, Any]:
    """读一份 B 的改写手稿（V 与 B 用同一处口径）。

    三态：文件不在盘上 ⇒ `state=missing`；读不出来 ⇒ `state=unreadable`；
    读到了 ⇒ `state=present`。另带 `proof_state`：
    稿里 `## 证明` 那一节是 `present` / `absent` —— 缺节时 `proof_body=""`，
    不拿 `## 依赖` 或整份全文顶替（调用方必须自己判，不把它读成"证明为空"）。
    """
    raw = str(rel or "").strip().replace("\\", "/")
    out: dict[str, Any] = {"ok": False, "state": "outside", "path": raw, "text": "",
                           "proof_body": "", "proof_state": "", "why": ""}
    # 读数条件（不是模型面）：本函数在 `src/` 里没有产品调用方（只有判据直调），
    # 下面这句拒信不上任何工具面 —— 所以 `reports/...` 旧名留在这里不构成教法。
    if not is_relpath(raw):
        out["why"] = f"{raw!r} 不是 B 的改写手稿形态（`reports/b-proof-<号>.md`）"
        return out
    target = Path(str(root)) / raw
    if not target.is_file():
        out["state"] = "missing"
        out["why"] = f"手稿不在盘上：{raw}"
        return out
    reading = _DS.read_proof_body(root, raw)
    if not reading.get("checked"):
        out["state"] = "unreadable"
        out["why"] = str(reading.get("why") or "手稿读不出来")
        return out
    out["text"] = str(reading.get("text") or "")
    out["proof_body"] = str(reading.get("body") or "").strip("\n")
    out["proof_state"] = str(reading.get("state") or "")
    out.update(ok=True, state="present", why="")
    return out


# 来源稿与依赖面的纯读侧在拆分件里（2026-12-01，SPLIT4）：宿主末尾按名字回引，
# `land_rewrite` / `read_rewrite` 与公开面一个字没变。
from .bmanuscript_read import (  # noqa: F401 — 实现在 bmanuscript_read.py
    SOURCE_ABSENT,
    SOURCE_BODY,
    SOURCE_PATH,
    SOURCE_UNREADABLE,
    _SECTION_MARKS,
    _root_text,
    dependency_rows,
    dependency_rows_param,
    header_reading,
    looks_like_manuscript_path,
    source_manuscript_reading,
)
