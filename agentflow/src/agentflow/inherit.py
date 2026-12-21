# -*- coding: utf-8 -*-
"""经验继承（inherit）：把一个既有工作区里"被台账引用"的资产复制进目标工作区。

## 为什么要有这一层

业主 2026-11-30 的需求逐字：「对于空工作区初始化时，可选择一个现有工作区，将其文献库、
命题台账以及所引手稿、程序等尽数复制到空工作区，但剔除未被引的手稿和其它文件。」
继承之后的新工作区没有会话记录，但已经有一批资产 —— 智能体系统处理新需求时先清点
已有资产再补充完善。

## 继承 = 在目标台账里「注册」来源的命题（业主 2026-12-02 统一口径）

业主逐字：「相当于继承时是在命题台账里「注册」来源的命题，这会导致命题号漂移且依赖面
号漂移等，这需要和稿号漂移一致处理，且继承命题台账时只继承有真 V 签的，不继承 refuted
和猜想或是假 V 签占位之类的」。落点：追加不是替换（`inherit_guard.registered_cover_
reading`）；命题 / 依赖 / 稿三类号一起漂（`inherit_renumber`）；筛选口径只有一处
（`inherit_filter`：refuted / 猜想 / 假签占位各有拒因，读数落进台账 `triage`）。

编号（业主 2026-11-30 裁定）：每一个带号的东西都走系统分配器。

「文献号、稿号等可让系统现场注册计算 …… 走申请下一个文献号恰好得到 000011，
同时走编号申领可完美规避编号跳跃或重复的问题」。

所以这一层不计算下一个号：手稿逐族调 :func:`manuscriptids.next_manuscript_id`、
七张表的实体逐条调 :meth:`store.Tx.alloc_id`，`counters` 由分配器自己维护。于是：

- 第一次继承 10 篇文献 ⇒ 文献号是分配器发的前 10 个；第二次继承接着发，既不跳号也不
  撞号（每族一条计数器），且不需要先算出"下一个号是多少"；同一族内与其它族无关。

## 幂等：源 → 目标 的继承只发生一次（`data/inherit-ledger.json`）

"哪些源实体已经继承过"是这个目标工作区自己的账（源工作区只读，不能往源里写标记）。
台账按源工作区绝对路径分段，记三样：表主键映射、手稿映射、已搬过的文件。
第二次继承（同一源、同一目标）读它 ⇒ 已继承的行不重领号、不重压、不重搬；
源里新增的实体才领号。缺台账（第一次继承）⇒ 全部当新实体。

## 三条纪律（都是既有判据推出来的，不是本模块自定的）

1. 映射必须落盘前算好：`statements.manuscripts` 没有运行期写口
   （`secretary_statement.py` 的白名单只有 status/kind/quote_reason），所以继承在
   生成新工作区的 statements 行时就写新值，不"先拷后改"；
2. 被 V 签绑定的正文不改：`statements.proof_sha256` 是 `proof_text` 的 sha，改一个字
   那一签就不再覆盖它（继承没有签发的权力）⇒ 那几格保持原字节并逐格留读数；
3. 程序与 Lean 原样迁移：`code_hash` 是内容 sha256（E 取前 16、L 取全长），
   路径一字不改 ⇒ 复制后仍成立（反过来说，为了"整理目录"挪路径就得改 `code_path`）。

## 落点（业主点名要明确的四处）

| 东西 | 落点 |
|---|---|
| 证明手稿 | `manuscripts/<角色>/<前缀><新号>.md`（族与目录的唯一真身：`manuscriptfamily.DIR_OF`） |
| e-num 手稿 | `manuscripts/E/e-num-<号>.md`（旧落点：草稿区 `work/` 下的 `E/`；不做兼容读，继承时顺手搬） |
| E 的数值脚本 | `code/exp/exp-<6位>.py`（业主 2026-11-30：程序名走六位编号；本模块按台账路径原样复制，不猜名字、不改名） |
| L 的 Lean | `code/formal/formal-<6位>.lean` + `out/formal-logs/formal-<6位>.steps.jsonl`（伴随件一起继承；号源 `formal` 由 `inherit_land` 抬到"搬进来的最大号 + 1"） |
| 实验日志 | `out/exp-logs/exp-<6位>.log`（`experiments.artifact_paths`） |
| 签凭据 | `verifications/pending/<正文sha>.jsonl` + `out/vsigns/<正文sha>.json` |

## 落盘三列表

- 整表复制：:data:`INHERIT_TABLES` 五张（statements / literature / relations /
  experiments / dependencies），逐行按新号重写路径格；
- 事件日志：upsert/counters 事件保留、同批末附 `inherit_baseline` 锚点，`rebuild` 到锚点校验、
  不符即 fail-closed（决策 11）；`runs/manuscript-claims.json` 不存在、`ARTIFACTS.jsonl` 为空；
- 重映射：主键、`statements.manuscripts` / `manuscript_id` / `quote_carrier` /
  `line_range.label` / `bits.evidence.numeric.*`、`experiments.manuscript` /
  `observations.numeric_manuscript.*`、`literature.path`、`dependencies` 的两侧号、
  `documents.claims[].citations`、正文里的 `stmt:` / `rel:` / `exp:` / `doc:` / `lit:`，
  以及签凭据里的路径字段、档位台账（`out/secretary/nontriviality.jsonl`）的号与依赖指纹。

## 拆分（2026-11-30，业主 800 行软基线）

本文件只留入口与编排；算法在四个实现半里：`inherit_closure`（引用闭包）、
`inherit_renumber`（领号顺序 + 分配 + 引用重写）、`inherit_land`（文件落盘）、
`inherit_assets`（`manuscript_assets` 读数）。公开面在这里再导出。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any, Mapping

from . import schema as S
from . import inherit_filter as FILTER
from . import inherit_guard as GUARD
from . import inherit_land as LAND
from . import inheritbaseline as _IB
from .inherit_assets import (_family_files, cited_manuscript_paths,  # noqa: F401
                             manuscript_assets, wellformed_preview)
from .inherit_closure import (IGNORE_DIRS, INHERIT_TABLES, KNOWN_TOPS,  # noqa: F401
                              PATH_CELLS, RUNTIME_TABLES, _as_rel, cited_closure)
from .inherit_land import (_dump_json, _dump_jsonl, _rewrite_pending,  # noqa: F401
                           _rewrite_sign, _rewrite_verification, _stage_and_move)
from .inherit_renumber import (BARE_ID_CELLS, ID_TABLES,  # noqa: F401
                               PREFIX_OF_TABLE, SIGN_CELL_RE, allocate_manuscripts,
                               allocate_tables, allocation_order, filing_paths,
                               merge_maps, merge_nested, rel_map_of, renamed_readings,
                               rewrite_manuscript_bytes, rewrite_obj, rewrite_row,
                               rewrite_text)
from .inherit_renumber import _family_and_id, _id_of_rel  # noqa: F401
from .store import Store, StoreError

#: 继承台账（目标工作区自己的账，不是表）：`{schema_version, sources: {源: {...}}}`。
LEDGER_REL = "data/inherit-ledger.json"


# ---------------------------------------------------------------- 台账（幂等）

def _source_key(source: Path) -> str:
    """台账按源工作区绝对路径分段（同一份源、同一份目标才复用已继承的号）。"""
    return str(Path(source).expanduser().resolve())


def _read_ledger(root: Path) -> dict[str, Any]:
    """读目标工作区的继承台账；没有 ⇒ 空台账；有但读不成 ⇒ 受控失败（三态）。"""
    path = Path(root) / LEDGER_REL
    if not path.is_file():
        return {"checked": True, "problems": [], "doc": {"schema_version": S.SCHEMA_VERSION,
                                                         "sources": {}}}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {"checked": False,
                "problems": [f"{LEDGER_REL} 读不出来（{type(exc).__name__}: {exc}）—— "
                             "它记着哪些源实体已经领过号；读不成就不敢再发一次号"
                             "（那会撞号或重压已继承行）"],
                "doc": {"sources": {}}}
    if not isinstance(doc, dict) or not isinstance(doc.get("sources"), dict):
        return {"checked": False,
                "problems": [f"{LEDGER_REL} 里没有 sources 字典 —— 不能当成'没继承过'"],
                "doc": {"sources": {}}}
    return {"checked": True, "problems": [], "doc": doc}


def _write_ledger(root: Path, source: Path, view: Mapping[str, Any]) -> str:
    """把这一趟的继承记进台账（按源分段覆盖）；返回写进去的相对路径。"""
    path = Path(root) / LEDGER_REL
    doc = {"schema_version": S.SCHEMA_VERSION, "sources": {}}
    if path.is_file():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(old, dict) and isinstance(old.get("sources"), dict):
                doc["sources"] = dict(old["sources"])
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            doc["sources"] = {}
    doc["sources"][_source_key(source)] = dict(view)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True,
                               default=str) + "\n", encoding="utf-8", newline="\n")
    return LEDGER_REL


def _view_of(known: Mapping[str, Any]) -> dict[str, Any]:
    """台账里某一份源的三段读数（缺 ⇒ 空映射）。"""
    return {"tables": dict(known.get("tables") or {}),
            "manuscripts": dict(known.get("manuscripts") or {}),
            "files": dict(known.get("files") or {})}


def _merge_nested(base: Mapping[str, Any], extra: Mapping[str, Any]) -> dict[str, dict]:
    """`{键: {旧: 新}}` 叠加（后写覆盖前写）；不改入参。"""
    return merge_nested(base, extra)


# ---------------------------------------------------------------- 入口

def inherit_workspace(source_root: str | Path, target_root: str | Path, *,
                      dry_run: bool = False, force: bool = False,
                      preserve_ids: bool = False) -> dict[str, Any]:
    """把源工作区里被引用的资产继承进目标工作区（`dry_run=True` 时一个字节都不写）。

    返回一份读数：`{checked, problems, closure, plan, counters, ledger, written, readings}`。
    拒绝（`checked=false`）时 `problems` 指名缺哪张表 / 哪个文件，并且不写任何东西。
    """
    source = Path(source_root).expanduser().resolve()
    target = Path(target_root).expanduser().resolve()
    if not dry_run:
        return _inherit_into(source, target, force=force, dry_run=False,
                             preserve_ids=preserve_ids)
    # 试运行也要走同一份分配器（否则"下一个号是多少"会变成第二份实现）：
    # 在一个临时工作区里照目标当前状态跑一遍，再整个删掉 —— 目标一个字节都不碰。
    scratch = _scratch_from(target)
    try:
        got = _inherit_into(source, scratch, force=force, dry_run=True,
                            preserve_ids=preserve_ids)
        if got.get("checked"):
            got.setdefault("readings", {})["wellformed_preview"] = \
                wellformed_preview(scratch, source)
        return got
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def preflight(source_root: str | Path, target_root: str | Path, *,
              force: bool = False) -> dict[str, Any]:
    """继承前的守卫读数（目标必须空 / 同源可再继承 / 源与目标同版）。

    公开给 CLI 在 `init_workspace` 之前调用：非空目标的受控拒必须赶在任何写盘
    （建表 / 落工作区标记）之前，否则"一个字节都没写"就成了假话。实现只有一处
    （`inherit_guard.preflight`），`:func:`_inherit_into` 里再调一次是防御深度。
    """
    return GUARD.preflight(source_root, target_root, force=force)


def _scratch_from(target: Path) -> Path:
    """按目标的当前状态造一个临时工作区（只拷 `data/` 与小文件的形状）。"""
    scratch = Path(tempfile.mkdtemp(prefix="agentflow-inherit-dryrun-"))
    if (target / "data").is_dir():
        shutil.copytree(target / "data", scratch / "data")
    manuscripts = target / "manuscripts"
    if manuscripts.is_dir():
        for path in manuscripts.rglob("*.md"):
            dest = scratch / path.relative_to(target)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"")      # 占号检查只看"这一份在不在"
    claims = target / "runs" / "manuscript-claims.json"
    if claims.is_file():
        (scratch / "runs").mkdir(parents=True, exist_ok=True)
        shutil.copy2(claims, scratch / "runs" / "manuscript-claims.json")
    return scratch


def _inherit_into(source: Path, work: Path, *, force: bool, dry_run: bool,
                  preserve_ids: bool = False) -> dict[str, Any]:
    """真跑（`work` 是目标或试运行的临时工作区；两者走同一段代码）。"""
    guard = GUARD.preflight(source, work, force=force)
    if not guard.get("checked"):
        return {"checked": False, "problems": list(guard.get("problems") or []),
                "closure": {}, "plan": {}, "counters": {}, "ledger": {},
                "written": {}, "readings": {}, "guard": guard}
    # 业主 2026-12-02：命题台账「只继承有真 V 签的」（refuted / 猜想 / 假签占位不继承）。
    # 筛选不是"另读一遍表"：这一份闭包的行与文件都从留下来的行走（同一段 `_build_closure`）。
    closure = FILTER.registrable_closure(source)
    if not closure.get("checked"):
        return {"checked": False, "problems": list(closure.get("problems") or []),
                "closure": closure, "plan": {}, "counters": {}, "ledger": {},
                "written": {}, "readings": {}, "guard": guard}
    order = allocation_order(closure)
    if not order.get("checked"):
        return {"checked": False, "problems": ["领号顺序算不出来"],
                "closure": closure, "plan": order, "counters": {}, "ledger": {},
                "written": {}, "readings": {}}

    store = Store(work)
    try:
        store.init(force=force)
    except StoreError as exc:
        return {"checked": False, "problems": [f"目标工作区没能初始化：{exc}"],
                "closure": closure, "plan": order, "counters": {}, "ledger": {},
                "written": {}, "readings": {}}
    if force and (work / LEDGER_REL).is_file():
        (work / LEDGER_REL).unlink()          # 覆盖式重建：旧台账与旧号一起作废
    ledger = _read_ledger(work)
    if not ledger.get("checked"):
        return {"checked": False, "problems": list(ledger.get("problems") or []),
                "closure": closure, "plan": order, "counters": {}, "ledger": {},
                "written": {}, "readings": {}}
    known = _view_of((ledger["doc"].get("sources") or {}).get(_source_key(source)) or {})
    if preserve_ids and (known.get("tables") or known.get("manuscripts")):
        return {"checked": False,
                "problems": ["preserve_ids 只支持空目标的单源首次继承："
                             "目标里已有该源的继承账，保留旧号会与已继承行/新号冲突"],
                "closure": closure, "plan": order, "counters": {}, "ledger": {},
                "written": {}, "readings": {}}
    audits: list[dict[str, str]] = []
    # ---- 旧继承工作区的追加继承：有台账无锚点、快照里还有行 ⇒ 先补录基线再追加（决策 11）
    baseline_problems = _IB.append_baseline_problems(store, ledger["doc"])
    if baseline_problems:
        return {"checked": False, "problems": baseline_problems, "closure": closure,
                "plan": {}, "counters": {}, "ledger": {}, "written": {}, "readings": {},
                "guard": guard}

    # ---- ① 手稿号：逐族逐份 `next_manuscript_id`（它自己推 counters，发完落盘）
    if preserve_ids:
        ms_alloc = allocate_manuscripts(order, root=work, known=known,
                                        preserve_ids=True)
    else:
        # 兼容既有测试/调用方对 allocate_manuscripts 的打桩签名（不传新关键字）。
        ms_alloc = allocate_manuscripts(order, root=work, known=known)
    ms_maps = _merge_nested(known.get("manuscripts") or {}, ms_alloc)
    # ---- ② 台账号 + 映射 + 行/稿头重写 + 落盘（在 `inherit_land` 里；与搬文件同一处）
    triage = FILTER.triage_summary(closure.get("triage") or {})

    def _write_landing_ledger(view: dict) -> dict:
        # 提交前写继承台账（回调）：写失败时 `write_plan` 会把表/文件/台账一起回滚。
        path = _write_ledger(work, source, {**view, "triage": triage})
        return {"path": path, "source": _source_key(source),
                "sources": sorted((_read_ledger(work).get("doc") or {}).get("sources", {}))}
    try:
        got = LAND.write_plan(closure, order, store, work, source, dry_run=dry_run,
                              known=known, ms_maps=ms_maps, ms_alloc=ms_alloc,
                              audits=audits, ledger_write=_write_landing_ledger,
                              ledger_rel=LEDGER_REL, preserve_ids=preserve_ids)
    except LAND.InheritStaleReferences as exc:
        return {"checked": False,
                "problems": [
                    "inherit_stale_references：重编号后，签绑定证明正文里的旧 stmt 引用会"
                    "撞上语义不同的新行（静默保留会造成概念错位）—— "
                    + "；".join(f"stmt:{one['stmt_id']} 的正文引用 `{one['ref']}`，"
                               f"但新 `{one['ref']}` 是旧 {one['new_owner']} 的行"
                               for one in exc.collisions)
                    + "。默认编号申领不允许这种静默错位：改用 `--preserve-ids` 保留源号"
                      "（空目标单源首次继承），或先修订源证明正文再继承。"],
                "closure": closure, "plan": order, "counters": {}, "ledger": {},
                "written": {}, "readings": {"stale_references": exc.collisions}}
    except LAND.InheritFileCollision as exc:
        return {"checked": False,
                "problems": [
                    "inherit_file_collision：目标落点已经有内容不同的文件 —— "
                    + "；".join(f"`{one['path']}`（已有 {one['existing_bytes']} 字节 / "
                               f"本次 {one['incoming_bytes']} 字节）"
                               for one in exc.collisions)
                    + "。多源追加不许把它覆盖掉（那就是「追加」变「替换」）："
                      "换一个目标，或把撞车的那一份改名/移走再继承。"],
                "closure": closure, "plan": order, "counters": {}, "ledger": {},
                "written": {}, "readings": {"collisions": exc.collisions}}
    if not got.get("checked"):
        return got
    # ---- ③ 台账已在 `write_plan` 提交前写好（同一失败域）；筛选读数随台账落盘，这里整理读数。
    got["ledger"] = dict(got.get("ledger") or {})
    got["triage"] = triage
    got.setdefault("readings", {})["triage"] = triage
    got.setdefault("readings", {})["dropped_rows"] = closure.get("filtered") or {}
    got["guard"] = guard
    return got
