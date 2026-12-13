# -*- coding: utf-8 -*-
"""手稿号源：每一族各有一套号，与命题号 / 计划号 / 实验号都无关。

## 业主口径

「F 的稿自己维护一套号源，不依赖命题号和计划号。」B / E 两族同理：B 侧稿和 F 侧稿
的维护方法一致。

稿名若挂在命题号 / 实验号上（`reports/b-proof-<命题号>.md` 一类），改稿就会去动
别人那个号段；而"稿"与"命题/实验"本来是两个计数面。

## 四条纪律（与 F 那一套逐条相同，判据 `tests/test_manuscript_ids_are_per_family.py`）

1. 每族一条计数器（`:data:`FAMILY_COUNTERS`）：`f-proof` → `manuscript`（F 既有的
   那个键，不改名）、`b-proof` → `bmanuscript`、`e-proof` → `emanuscript`、
   `e-num` → `enummanuscript`；
2. 占用检查：`reports/<前缀><号>.md` 已存在 ⇒ 号继续往前推，绝不覆盖别人的稿；
3. 并发安全：同一进程内串行（模块级 `RLock`）；跨进程并发不在本号源的承诺里
   （`store` 的写者锁管不到 `reports/`）；
4. 越界保护：六位用尽（`999999` 之后）⇒ 受控抛 :class:`ManuscriptIdError`，
   不静默升位宽（与 `store.alloc_id` 的 `IdExhausted` 同一条口径）。

## 为什么另起一个号源、不走 `store.alloc_id`

`store.alloc_id(kind)` 的契约是"取号 + 在建行的那张表里查占用"：它要求事务声明目标表，
否则受控抛 `StoreError`（`F-2`：跳过占用检查会让发号器发出已被占用的号，而 `upsert`
按主键静默覆盖旧行）。手稿没有表 —— 它的占用面是盘上的 `reports/<前缀><号>.md`。
所以手稿号走这里：同一个 `data/counters.json`、同一个六位形制，但占用检查的对象是
`reports/` 里的文件。

## 老盘（只读兼容）

`b-proof-<命题号>` / `e-proof-<实验号>` / `e-num-<实验号>` 这些名字的形状与新名字
逐字相同（都是 `reports/<前缀><六位号>.md`），所以读侧（`manuscriptfamily` 的五档、
`vsigns` 的签载体与签块、`depsection` 的族判定）一个字都不用改：它们只认形状，不认
"这个数字是谁发的"。新号源只是不再把命题号 / 实验号写进稿名。

名字相同不等于身份相同：新稿的号来自本模块的计数器，稿与命题 / 实验的对应关系记在
稿头 `- 命题号：stmt:<号>` / `- 实验号：exp:<号>` 那几行里（读侧按那几行找，不按名字
里的数字猜）。这就是"B 稿号与命题号解耦"的落点：名字只回答"这是第几份稿"。
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping, Sequence

from . import manuscriptfamily as _MFAM
from . import schema as _S

#: 族 ⇒ `data/counters.json` 里这一族的键（每族一条；F 那一格沿用既有的
#: `manuscript`，改名会让老盘上的计数器失去意义）。
#:
#: 为什么键名长这样：`manuscript` 是 F 已在用的那一条（老工作区里已有值）；B / E
#: 用 `<族字母>manuscript` 的形态与它并列。
FAMILY_COUNTERS = MappingProxyType({
    "f-proof": "manuscript",
    "b-proof": "bmanuscript",
    "e-proof": "emanuscript",
    "e-num": "enummanuscript",
    # 2026-11-27（MSOWN，业主「一种角色一套稿号」）：A 的入库汇报稿、C 的分析报告稿
    # 各一套号；与证明族互不共用计数器（裸号跨族会撞，族是身份的一半）。
    "a-report": "amanuscript",
    "c-analysis": "cmanuscript",
    "d-research": "dmanuscript",
})

#: 缺省族（老调用方 `next_manuscript_id(root)` 的语义逐字不变：F 的稿）。
FAMILY_F = "f-proof"

#: `data/counters.json` 里 F 这一档的键（与 `stmt` / `plan` 并列）。
COUNTER_KEY = FAMILY_COUNTERS[FAMILY_F]

#: 手稿落点目录（工作区相对）。与 `manuscriptfamily.MANUSCRIPT_DIR` 同一个值。
MANUSCRIPT_DIR = _MFAM.MANUSCRIPT_DIR

#: 六位形制（`schema.ID_DIGITS` 的唯一来源；这里只做本模块自己的越界判断）。
ID_DIGITS = _S.ID_DIGITS
MAX_ID = 10 ** ID_DIGITS - 1

#: 计数器文件（工作区相对）。
COUNTERS_REL = "data/counters.json"

#: 稿件占用登记（工作区相对）：`{键: {owner, role, task_id, at, ...}}`。
#:
#: 为什么要它（E，2026-11-15）：真机两个并行的 F（`F#1` / `F#2`）把稿落到同一个
#: `reports/f-proof-000001.md` 上（一个起草、一个改稿+转送）—— 两个写者共用一个
#: 文件名。号源只回答"这个号在盘上被占了没有"，回答不了"这一份稿归谁写"。
#:
#: 两种键（K17，2026-11-19）：写者登记的键是裸 `rel`；收编登记（B 读一份 F/E 稿、
#: 把它登成命题）的键是 `intake:<rel>` —— 同一份稿的"谁写"与"谁收编"是两个问题，
#: 不互相覆盖。两种 holder 都带 `owner` / `instance`，收编那一档另带稿身份
#: `sha256` / `family` / `target`。
CLAIMS_REL = "runs/manuscript-claims.json"

#: 同一进程内串行取号（跨进程不在承诺里，见模块 docstring）。
_LOCK = threading.RLock()


class ManuscriptIdError(RuntimeError):
    """手稿号发不出来（号段用尽 / 计数器文件不可用）。受控异常，不是"没号可用"。"""


def families() -> tuple[str, ...]:
    """有自己号段的四族（顺序固定，与 `manuscriptfamily.FAMILY_ORDER` 同一处口径）。"""
    return tuple(_MFAM.FAMILY_ORDER)


def counter_key(family: Any = FAMILY_F) -> str:
    """族 ⇒ 计数器键；未知族 ⇒ :class:`ManuscriptIdError`（不猜一条号段出来）。"""
    got = FAMILY_COUNTERS.get(str(family or "").strip())
    if not got:
        raise ManuscriptIdError(
            f"未知的手稿族 {family!r}：只有 {', '.join(FAMILY_COUNTERS)}；"
            "每一族一条计数器，别的族没有号段")
    return got


def format_id(n: int) -> str:
    """整数 ⇒ 六位手稿号（与 `schema.format_id` 同一形态）。"""
    return _S.format_id(int(n))


def is_manuscript_id(value: Any) -> bool:
    """这个字符串是不是一个合法的六位手稿号（旧四位号不再作为新稿号）。"""
    text = str(value or "").strip()
    return (len(text) == ID_DIGITS and text.isdigit()
            and 0 <= int(text) <= MAX_ID)


def canonical_rel(manuscript_id: Any, proof_no: Any = 1, *,
                  family: Any = FAMILY_F, legacy: bool = False) -> str:
    """手稿号 ⇒ 规范手稿路径：`reports/<前缀><号>.md`（产出侧不产生 `-p<N>`）。

    `family` 缺省是 F（`f-proof-`）—— 老调用方的位置参数与返回值逐字不变。
    一个稿号 = 一份文件 = 一份证明：名字只由稿号决定。`proof_no` / `legacy` 两个形参
    保留只为旧调用点不必改签名，它们不参与命名（对齐之后没有第二种名字）。
    号形不对 / 未知族 ⇒ 空串（不猜、不拼一个看起来像号的路径）。
    """
    mid = str(manuscript_id or "").strip()
    if not is_manuscript_id(mid):
        return ""
    return _MFAM.relpath(str(family or FAMILY_F), mid, strict=False)


def manuscript_path(root: Any, manuscript_id: Any, proof_no: Any = 1, *,
                    family: Any = FAMILY_F, legacy: bool = False) -> str:
    """手稿号 ⇒ 工作区相对路径（`canonical_rel` 的别名，便于调用方读）。"""
    return canonical_rel(manuscript_id, proof_no, family=family, legacy=legacy)


def family_of_rel(rel: Any) -> str:
    """这一份稿属于哪一族（只按名字形状；`reports/` 之外也是这个名字的族）。

    读侧用它把"一份稿"翻译成"该去哪条计数器核号"；认不出 ⇒ 空串（不猜）。
    """
    reading = _MFAM.classify_name(rel)
    fam = str(reading.get("name_family") or "")
    return fam if fam in FAMILY_COUNTERS else ""


def identity_key(family: Any, manuscript_id: Any) -> str:
    """稿身份键：`<族>:<稿号>`（K6② —— 稿身份是 `(族, 稿号)`，不是裸号）。

    `f-proof:000000` 与 `b-proof:000000` 是两个不同的键；同族同号仍是同一个键
    （幂等判据用它）。族或号缺一 ⇒ 空串（不拼一个看起来像身份的键）。
    """
    fam = str(family or "").strip()
    mid = str(manuscript_id or "").strip()
    if not fam or not is_manuscript_id(mid):
        return ""
    return f"{fam}:{mid}"


def _root_of(root: Any) -> Any:
    """`root` 可以是工作区路径，也可以是带 `.root` 的 `Store`。

    注意 `pathlib.Path.root` 是路径锚点（`"\\"` / `"/"`）—— 不能拿 `getattr(root, "root")`
    判类型，否则传路径进来会被读成盘符根，号源写到别处去。
    """
    if isinstance(root, (str, bytes, Path)):
        return root
    return getattr(root, "root", root)


def _counters_path(root: Any) -> Path:
    return Path(str(_root_of(root))) / COUNTERS_REL


def _read_doc(root: Any) -> dict:
    """读 `data/counters.json`；读不出来 ⇒ 空计数器（坏值当 0，与 `store.alloc_id` 同口径）。

    读不出来不是"没有号可用"：占用检查会兜住被占的号，而计数器落后只是多发一次
    候选号。文件坏到完全不是对象时才当空文档（不让一次 `json.JSONDecodeError` 变成
    traceback）。
    """
    path = _counters_path(root)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return {"schema_version": _S.SCHEMA_VERSION, "counters": {}}
    try:
        doc = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return {"schema_version": _S.SCHEMA_VERSION, "counters": {}}
    if not isinstance(doc, dict):
        return {"schema_version": _S.SCHEMA_VERSION, "counters": {}}
    counters = doc.get("counters")
    if not isinstance(counters, dict):
        doc["counters"] = {}
    return doc


def _write_doc(root: Any, doc: dict) -> None:
    """把 counters 文档原子写回（临时名带 pid + 线程 id，`os.replace` 同目录原子）。"""
    path = _counters_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    payload = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=False,
                         default=str) + "\n"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError as exc:  # noqa: BLE001 —— 写不进去要受控报出来，不是"号发完了"
        # 临时文件删不掉不影响主文件是否落盘：它只会在同目录留一个 .tmp，
        # 清理失败不该把"这一号没发出去"的受控异常换成另一个异常。
        try:
            tmp.unlink(missing_ok=True)
        except OSError:  # noqa: BLE001 —— 见上：清理失败不改变本笔的结论
            pass
        raise ManuscriptIdError(
            f"手稿号计数器写不进去（{type(exc).__name__}: {exc}）⇒ 这一号没发出去"
        ) from exc


def _occupied(root: Any, manuscript_id: str, *, family: Any = FAMILY_F) -> bool:
    """`reports/<前缀><号>.md` 在不在（占用检查只看规范名，见模块 docstring）。"""
    rel = canonical_rel(manuscript_id, family=family)
    return bool(rel) and (Path(str(_root_of(root))) / rel).is_file()


# ---------------------------------------------------------------- 稿件归谁写（E）


def claims_path(root: Any) -> Path:
    """稿件占用登记落在哪：`<工作区>/runs/manuscript-claims.json`。"""
    return Path(str(_root_of(root))) / CLAIMS_REL


def _read_claims(root: Any) -> tuple[dict[str, dict[str, Any]], bool]:
    """读占用登记：`({rel: holder}, 查成了没有)`。

    文件不在盘上 = 查成了、没有任何占用（空表）；文件在但读不出来 / 顶层不是对象 =
    没查成（`False`）—— 三态：不许把"读不出来"折成"没人占"。
    """
    path = claims_path(root)
    if not path.is_file():
        return {}, True
    try:
        raw = path.read_text(encoding="utf-8")
        doc = json.loads(raw) if raw.strip() else {}
    except (OSError, ValueError):
        return {}, False
    if not isinstance(doc, dict):
        return {}, False
    claims = doc.get("claims")
    if not isinstance(claims, dict):
        return {}, False
    return {str(k): dict(v) for k, v in claims.items() if isinstance(v, dict)}, True


def _write_claims(root: Any, claims: dict[str, dict[str, Any]]) -> None:
    """把占用登记原子写回（临时名带 pid + 线程 id，`os.replace` 同目录原子）。"""
    path = claims_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    payload = json.dumps({"schema_version": _S.SCHEMA_VERSION, "claims": claims},
                         ensure_ascii=False, indent=2, default=str) + "\n"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except OSError as exc:  # noqa: BLE001 —— 写不进去要受控报出来，不是"没人占"
        try:
            tmp.unlink(missing_ok=True)
        except OSError:  # noqa: BLE001 —— 清理失败不改变本笔结论
            pass
        raise ManuscriptIdError(
            f"稿件占用登记写不进去（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        ) from exc


def _claim_relation(holder: Mapping[str, Any], *, owner: str, task_id: str,
                    instance_code: str = "", store: Any = None,
                    role: str = "") -> str:
    """这一笔登记与当前写者的关系：`same` / `foreign` / `unknown`（写者互斥的唯一判据）。

    2026-12-10 业主口径「口径中所有说绝对编码的地方都不是任务号，而应该是实例级
    绝对编码」：判据键是 `instance_code`（名册项出生号，同一实例跨 summon 不变），
    `task_id` 只作"这一份登记是哪一趟写的"记录格。

    四档：

    - 登记有 `instance_code` 且本笔也有 ⇒ 相等是 `same`，不等是 `foreign`；
    - 登记没有 `instance_code`（老登记）而给了 `store`：拿它记录的 `task_id` 去
      `identity.absolute_identity` 解析出当时那个写者实例的码再比 —— 老行不是
      "拿动作号当键"，是把动作记录解析成实例身份；
    - 老登记解析不出实例码、而这一笔有码 ⇒ `unknown`（判不了；不拿 owner 名字 / task
      号兜底）；
    - 登记连写者指向都没有（旧盘 / 手写稿）⇒ `same`：这一笔登记锁不住任何人（不是
      "认成我的"）；写下的新登记会把码补上。这一档是兼容分支，读数 `why` 里写明。

    `owner` 只进读数（`why` / holder），不参与判定。
    """
    from . import identity as _ID   # 唯一判据：两条实例码是不是同一个

    held = str((holder or {}).get("owner") or "")
    if not held:
        return "same"
    held_code = str((holder or {}).get("instance_code") or "").strip()
    held_task = str((holder or {}).get("task_id") or "").strip()
    if not held_code and held_task and store is not None:
        try:
            held_code = str(_ID.absolute_identity(
                store, str(role or ""), task_id=held_task).get("code") or "").strip()
        except Exception:  # noqa: BLE001 —— 解析不出 ⇒ 走下面的 unknown 分支
            held_code = ""
    if not held_code:
        if not str(instance_code or "").strip():
            # 兼容层（只有"两边都没有实例码"才走）：直调 / 夹具 / 老盘没有名册，
            # 退回旧的动作号比较 —— 它仍然能挡住"两条 task 写同一份稿"，只是
            # 分不开"同一实例跨 summon"。生产路径两边都有码，不走这里。
            if not held_task:
                return "same"
            mine_task = str(task_id or "").strip()
            if not mine_task:
                return "unknown"
            return "same" if held_task == mine_task else "foreign"
        # 老登记：有 task 记录但解析不出实例码 ⇒ 判不了；连记录都没有 ⇒ 锁不住。
        return "unknown" if held_task else "same"
    if not str(instance_code or "").strip():
        return "unknown"
    return _ID.same_task(held_code, instance_code)


def claim_for_write(root: Any, rel: Any, *, owner: Any = "", role: Any = "",
                    task_id: Any = "", instance: Any = "",
                    instance_code: Any = "", store: Any = None,
                    identity: Mapping[str, Any] | None = None,
                    purpose: Any = "", sha256: Any = "", family: Any = "",
                    target: Any = "", takeover: bool = False) -> dict[str, Any]:
    """落稿前登记/核对"这一份稿归谁写"（E；落稿入口的唯一占用判据）。

    ## 互斥键是 (instance_code, 稿路径)，不是 actor 字符串 / 名册名（2026-12-10）

    业主口径（逐字）：「口径中所有说绝对编码的地方都不是任务号，而应该是实例级绝对
    编码」。`owner`（actor 字符串，由名册名派生）只是读数；`task_id` 只是"这一笔是哪
    一趟写的"记录格；决定"这一份是不是我的"的只有 `instance_code`（名册项出生号，
    同一实例跨 summon 不变）。

    为什么改（真机读数）：两个不同的父各自名下的第二个 F 都叫 `F2`，
    `identity.resolve_identity` 按名册名优先把两条 task 都定成 actor `agent-F-F2`
    （`runs/manuscript-claims.json` 里同一个 `owner` 挂着两条不同的 `task_id`）。
    改前只比 `held != who`，同名 actor 的两条 task 互认成"我" ⇒ 两道写口都放行，
    两条 F 任务真的写了同一份稿。要管的是两条 task，不是两个字符串。

    判 `mine` 的次序（形参 `instance_code`）：
    1. 两边都有实例码 ⇒ 相等才算同一个实例（名册名 / 动作号相同都不算）；
    2. 登记没有实例码、给了 `store` ⇒ 拿它记录的 `task_id` 解析出当时写者的实例码；
    3. 登记没有实例码、也没有 store 可解析 ⇒ `unknown`（判不了；不拿动作号 / 名字兜底）；
    4. 两边都没有实例码（直调 / 老盘）⇒ 退回动作号比较的兼容层（仍能挡两条 task
       写同一份稿，只是分不开"同一实例跨 summon"）。

    所以「同一实例重复写同一稿」照旧是 `mine`（续跑不被自己上一次的占用挡住）；
    「两个实例争同一份稿」——哪怕 actor 逐字相同——第二笔是 `other`。

    返回 `{checked, state, rel, holder, why}`，`state` 四档：

    | `state` | 含义 | 调用方 |
    |---|---|---|
    | `free` | 没人占 / 文件不在盘上，这一笔把它登记给我 | 照常写 |
    | `mine` | 原来就是同一条 task（同一写者续写同一份稿） | 照常写 |
    | `other` | 被另一条 task（或另一个写者）占着 | 受控拒（不许共用文件名；`takeover=True` 时见下） |
    | `unknown` | 占用判据没查成（登记读不出/写不进/没有写者身份） | 受控拒（判不了 ≠ 可以写） |

    ## `purpose` / `sha256` / `family` / `target` / `takeover`（K17，2026-11-19）

    收编（B 读一份 F/E 稿、把它登成命题）也要回答"这一笔是谁的稿"，但它与"谁写这份稿"
    是两件事：F 早已按 `rel` 登记成写者，B 若走同一个键会被自己的写者判成 `other`。
    所以 `purpose` 给登记键加一段命名空间（`intake:<rel>`），同一份稿的写者登记与收编
    登记互不覆盖；`sha256` / `family` / `target` 是这一笔收编的稿身份（哪一版、哪一族、
    落到哪一条命题），原样落在 holder 里 —— 回执凭它回答"这一笔是谁的稿"。

    `takeover=True` 只给收编那一档：同一份稿被另一个实例收编过之后，后来的那一笔
    仍要能登记（收编是事件，不是永久所有权）—— 覆盖并把 `previous`（上一笔的 holder）
    带回来；写者登记（`takeover=False`）仍然是"一个名字一个写者"的互斥。

    反真空：把本函数打成恒 `{"state": "free"}` ⇒ 同一路径的第二个写者会照写覆盖
    （判据 `test_two_fs_never_share_one_manuscript_path.py` 的 a 条必红）；把互斥键
    退回只比 `owner` ⇒ 同名 actor 的两条 task 又互认（判据
    `test_claim_mutual_exclusion_is_per_task.py` 的正控必红）。
    """
    rel_txt = str(rel or "").strip().replace("\\", "/")
    purpose_txt = str(purpose or "").strip()
    key = f"{purpose_txt}:{rel_txt}" if purpose_txt and rel_txt else rel_txt
    out: dict[str, Any] = {"checked": True, "state": "free", "rel": rel_txt,
                           "holder": {}, "why": "",
                           "identity": dict(identity or {})}
    if not rel_txt:
        out.update(checked=False, state="unknown", why="没有目标稿件路径 ⇒ 判不了")
        return out
    who = str(owner or "").strip()
    if not who:
        # 没有写者身份就无法判"是不是别人"。不据此互斥（否则直调 / 夹具全被挡），
        # 但要如实说这一格没查成 —— 不许折成"没人占"。
        out.update(checked=False, state="unknown",
                   why=("没有写者身份（owner 为空）⇒ 判不了这一份稿是不是别人的，"
                        "不据此互斥"))
        return out
    with _LOCK:
        # ---- 跨进程互斥（K5，2026-11-18） --------------------------------------
        #
        # 模块级 RLock 只罩得住同一个解释器；真机是两个进程各写各的 claim 文件。
        # 占用登记是"同一路径只允许一个实例写"的判据本体，读-改-写必须在跨进程锁里
        # （与 `vreviews.record_review` 的两层锁同形）。拿不到锁 ⇒ `unknown`（判不了
        # 也是拒，不是"没人占"）。
        lock_path = claims_path(root).with_name(claims_path(root).name + ".lock")
        try:
            from filelock import FileLock, Timeout

            lock_path.parent.mkdir(parents=True, exist_ok=True)
            _gate = FileLock(str(lock_path), timeout=10.0)
            _gate.acquire()
        except Timeout:
            out.update(checked=False, state="unknown",
                       why=(f"`{CLAIMS_REL}` 的写锁等不到（另一个写者卡住了）⇒ "
                            "占用判据没查成（不是「没人占」）"))
            return out
        except OSError as exc:
            out.update(checked=False, state="unknown",
                       why=(f"`{CLAIMS_REL}` 的写锁建不出来（{type(exc).__name__}: {exc}）"
                            "⇒ 占用判据没查成（不是「没人占」）"))
            return out
        try:
            claims, ok = _read_claims(root)
            if not ok:
                out.update(checked=False, state="unknown",
                           why=(f"`{CLAIMS_REL}` 读不出来 ⇒ 占用判据没查成"
                                "（不是「没人占」）"))
                return out
            holder = dict(claims.get(key) or {})
            # ---- 已释放的墓碑（2026-12-13，D2 治本）--------------------------------
            #
            # 释放不删条目（审计要能回答"谁在哪一刻放开过"），但读侧必须把它读成
            # "没有人占着"：
            #   · 同一实例 ⇒ 仍是 `mine`（续写自己刚释放的稿不需要再登记一次）；
            #   · 别的实例 ⇒ 空 holder ⇒ `free`（谁都能接手，这正是释放的目的）。
            # 判据只在 `_claim_relation` 一处；这里只决定要不要把墓碑当成"有人占"。
            if str(holder.get("released_at") or "").strip():
                _rel_released = _claim_relation(
                    holder, owner=who, task_id=str(task_id or "").strip(),
                    instance_code=str(instance_code or "").strip(), store=store,
                    role=str(role or ""))
                if _rel_released != "same":
                    holder = {}
            held = str(holder.get("owner") or "")
            held_task = str(holder.get("task_id") or "")
            held_code = str(holder.get("instance_code") or "")
            mine_task = str(task_id or "").strip()
            mine_code = str(instance_code or "").strip()
            # 互斥键：(instance_code, 稿路径)。判据本体在 `_claim_relation` 一处。
            relation = _claim_relation(holder, owner=who, task_id=mine_task,
                                       instance_code=mine_code, store=store,
                                       role=str(role or ""))
            foreign = relation == "foreign"
            if relation == "unknown" and not takeover:
                out.update(state="unknown", holder=holder,
                           why=(f"`{rel_txt}` 已经有人登记（owner={held or '未记'}，"
                                f"task={held_task or '未记'}，instance_code={held_code or '未记'}），"
                                f"而这一笔的实例码是 {mine_code or '空'} ⇒ 判不了"
                                "「是不是同一个实例」；不拿名册名 / actor / 台账号兜底"
                                "（实例级绝对编码缺失 = 判不了）"))
                return out
            #: 这一笔是不是同一个认领者（同一个实例码、同一个 owner）：决定 `previous` /
            #: `replaced`。收编（`takeover=True`）换实例但码不变时，上一笔仍要带回来
            #: —— 那是"同一份稿上的第二笔事件"，不是"同一笔又写了一次"。
            same_claim = relation == "same" and held == who
            if foreign and not takeover:
                out.update(state="other", holder=holder,
                           why=(f"`{rel_txt}` 已经由另一个实例占着"
                                f"（instance_code={held_code or '未记'}，"
                                f"task={held_task or '未记'}，owner={held or '未记'}，"
                                f"at={holder.get('at') or '未记'}）⇒ 不许两个实例共用同一个"
                                "文件名（互斥键 = 实例编码 + 稿路径：名册名相同不算同一个实例）"))
                return out
            fresh = {"owner": who, "role": str(role or ""),
                     # 本笔没有号（直调）时保留上一笔的号：记录不因一次直调而消失。
                     "task_id": mine_task or held_task,
                     # 实例级绝对编码（2026-12-10）：归属判定的唯一键；`instance` 与它
                     # 同值（兼容既有读者的格名），`roster_name` 才是展示名。
                     "instance_code": mine_code,
                     "instance": str(mine_code or ""),
                     "roster_name": str(instance or dict(identity or {}).get("instance") or ""),
                     "attributed": bool(dict(identity or {}).get("attributed", False)),
                     "identity_conflict": str(dict(identity or {}).get("conflict") or ""),
                     #: 稿身份三格（K17）：这一笔登记的是哪一版 / 哪一族 / 落到哪条命题。
                     #: 写者登记不传它们（空串），收编那一档由 B 交进来。
                     "purpose": purpose_txt,
                     "sha256": str(sha256 or "").strip().lower(),
                     "family": str(family or "").strip(),
                     "target": str(target or "").strip(),
                     #: 这一笔覆盖了谁那一笔（`takeover` 才可能非空）。
                     "previous": {} if (not held or same_claim) else holder,
                     "at": _now_iso()}
            claims[key] = fresh
            try:
                _write_claims(root, claims)
            except ManuscriptIdError as exc:
                out.update(checked=False, state="unknown", why=str(exc))
                return out
            state = ("free" if not held else ("mine" if same_claim else "replaced"))
            out.update(state=state, holder=fresh, why="")
            return out
        finally:
            try:
                _gate.release()
            except Exception:  # noqa: BLE001 —— 释放失败不改变本笔已落盘的结论
                pass


#: 收编占用的命名空间（K17：B 读一份 F/E 稿、把它登成命题时登记的那一笔）。
INTAKE_PURPOSE = "intake"

#: 写权释放的审计台账（append-only）：`runs/manuscript-claim-releases.jsonl`。
#:
#: 为什么另开一份而不是只把 `released_at` 写回 `manuscript-claims.json`：
#: 占用登记回答的是"此刻归谁写"（读侧要能把它读成"没人占"），而释放是一件事
#: （谁、哪一刻、为什么放开）—— 两件事各自有读者，混在一格里会让"当前状态"与
#: "历史事件"共用同一个键。登记文件里仍留 `released_at/by/why` 供人核对，
#: 本文件负责按时间追加。
RELEASES_REL = "runs/manuscript-claim-releases.jsonl"


def _append_release_audit(root: Any, rows: list[dict[str, Any]]) -> str:
    """把这一笔释放逐行追加到审计台账；写不进去 ⇒ 返回问题串（不抛）。

    为什么写失败不改变"释放"这个结论：占用登记已经写回（那一笔才是判据），
    审计只是留痕；但留痕失败必须如实报出来，不许静默吞掉。
    """
    if not rows:
        return ""
    path = Path(str(_root_of(root))) / RELEASES_REL
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as exc:  # noqa: BLE001 —— 留痕失败如实报，不改变已落盘的登记
        return f"{type(exc).__name__}: {exc}"
    return ""


def release_claims_for(root: Any, *, instance_code: Any = "", task_id: Any = "",
                       role: Any = "", reason: str = "", by: str = "",
                       store: Any = None, include_intake: bool = False,
                       restore: Mapping[str, Mapping[str, Any]] | None = None,
                       drop: Sequence[str] | None = None
                       ) -> dict[str, Any]:
    """释放一个实例的写权占用（任务收尾／拒收回滚的唯一入口）。

    ## 判据键（2026-12-10 口径，与 `claim_for_write` 同一把锁、同一份文件）

    - 归谁写只看 `instance_code`（名册项出生号）；`task_id` 是"哪一趟写的"记录格。
      给了 `task_id` 时，只释放"这一趟"或"那一趟已经不在飞"的登记 —— 同一实例
      并发另一趟仍在跑时，不抢它的占用（那一趟收尾时自己会释放）。
    - `include_intake=False`（缺省）只释放写者登记（裸 `rel` 键）；收编登记
      （`intake:<rel>`）是事件，不随写权释放。

    ## 释放的形态：墓碑，不是删除

    条目本身保留，补 `released_at` / `released_by` / `released_why` /
    `released_task_id`。读侧据此把同一实例读成 `mine`、把别的实例读成 `free`
    （见 `claim_for_write`）；审计台账（`RELEASES_REL`）再逐行追加一笔。

    ## `restore`（只给拒收回滚用）

    `{rel: holder}`：先把这些条目原样写回（回滚一笔被覆盖的占用），再做释放。
    它不是第二个写口 —— 与释放同一把锁、同一份文件，调用方只有 `_LandingRollback`。

    返回 `{checked, released, count, rows, why, audit_problem}`。读不出来 /
    写不进去 ⇒ `checked=False`（"没查成"不是"没占用"）。
    """
    out: dict[str, Any] = {"checked": True, "released": [], "count": 0,
                           "rows": [], "why": "", "audit_problem": ""}
    code = str(instance_code or "").strip()
    drop_list = [str(x).replace("\\", "/") for x in (drop or []) if str(x).strip()]
    if not code and not drop_list:
        out.update(checked=False,
                   why="没有实例级绝对编码 ⇒ 不知道释放谁的占用（不拿 task_id 兜底）")
        return out
    mine_task = str(task_id or "").strip()
    restore_map = {str(k): dict(v) for k, v in dict(restore or {}).items()
                   if isinstance(v, Mapping)}
    with _LOCK:
        lock_path = claims_path(root).with_name(claims_path(root).name + ".lock")
        try:
            from filelock import FileLock, Timeout

            lock_path.parent.mkdir(parents=True, exist_ok=True)
            _gate = FileLock(str(lock_path), timeout=10.0)
            _gate.acquire()
        except Timeout:
            out.update(checked=False,
                       why=(f"`{CLAIMS_REL}` 的写锁等不到（另一个写者卡住了）⇒ "
                            "释放没查成（不是「没有占用」）"))
            return out
        except OSError as exc:
            out.update(checked=False,
                       why=(f"`{CLAIMS_REL}` 的写锁建不出来（{type(exc).__name__}: {exc}）"
                            "⇒ 释放没查成（不是「没有占用」）"))
            return out
        try:
            claims, ok = _read_claims(root)
            if not ok:
                out.update(checked=False,
                           why=(f"`{CLAIMS_REL}` 读不出来 ⇒ 释放没查成"
                                "（不是「没有占用」）"))
                return out
            drop_set = set(drop_list)
            now = _now_iso()
            audit: list[dict[str, Any]] = []
            to_drop: list[str] = []
            for rel, holder in sorted(claims.items()):
                if not isinstance(holder, Mapping):
                    continue
                if rel in restore_map:
                    # 回滚写回的那一条不参与本次释放（它是"写之前"的状态，
                    # 不是这一趟要放开的占用）。
                    continue
                purpose = str(holder.get("purpose") or "")
                if purpose and not include_intake:
                    continue
                if not include_intake and purpose == INTAKE_PURPOSE:
                    continue
                if str(holder.get("released_at") or "").strip():
                    continue
                held_code = str(holder.get("instance_code") or "").strip()
                held_task = str(holder.get("task_id") or "").strip()
                if not held_code and held_task and store is not None:
                    try:
                        from . import identity as _ID

                        held_code = str(_ID.absolute_identity(
                            store, str(role or ""), task_id=held_task).get("code") or "").strip()
                    except Exception:  # noqa: BLE001 —— 解析不出 ⇒ 不认这一条
                        held_code = ""
                if rel not in drop_set:
                    # 释放（墓碑）必须按实例码认；`drop` 是回滚专用的显式目标，
                    # 调用方已经知道"写之前没有这一条"，不再要求实例码。
                    if not held_code or not _same_code(held_code, code):
                        continue
                    if mine_task and held_task and held_task != mine_task:
                        # 同一实例的另一趟仍在飞 ⇒ 不抢它的占用；终态 / 读不到 ⇒ 释放。
                        if store is not None and _task_is_running(store, held_task):
                            continue
                if rel in drop_set:
                    # 回滚用：写之前没有这一条 ⇒ 摘掉，而不是留墓碑（"无新增行"）。
                    to_drop.append(rel)
                else:
                    row = dict(holder)
                    row.update(released_at=now, released_by=str(by or ""),
                               released_why=str(reason or ""),
                               released_task_id=held_task)
                    claims[rel] = row
                    out["released"].append(str(rel))
                audit.append({"at": now, "rel": str(rel), "task_id": held_task,
                              "instance_code": held_code,
                              "owner": str(holder.get("owner") or ""),
                              "purpose": purpose, "by": str(by or ""),
                              "why": str(reason or ""),
                              "release_task_id": mine_task,
                              "tombstone": rel not in drop_set})
            for rel in to_drop:
                claims.pop(rel, None)
            for rel, holder in restore_map.items():
                claims[rel] = dict(holder)
            if out["released"] or restore_map or to_drop:
                try:
                    _write_claims(root, claims)
                except ManuscriptIdError as exc:
                    out.update(checked=False, why=str(exc))
                    return out
            out["rows"] = audit
            out["count"] = len(audit)
            out["audit_problem"] = _append_release_audit(root, audit)
            out["why"] = ("没有要释放的写权占用" if not audit else
                          f"释放了 {len(audit)} 条写权占用（实例 {code}"
                          + (f"，本趟 {mine_task}" if mine_task else "") + "）")
            return out
        finally:
            try:
                _gate.release()
            except Exception:  # noqa: BLE001 —— 释放失败不改变本笔已落盘的结论
                pass


def _same_code(a: str, b: str) -> bool:
    """两个实例码是不是同一个（复用 `identity.same_task` 的唯一判据）。"""
    try:
        from . import identity as _ID

        return _ID.same_task(a, b) == "same"
    except Exception:  # noqa: BLE001 —— 判不了 ⇒ 不当成同一个
        return False


def _task_is_running(store: Any, task_id: str) -> bool:
    """那一趟还在不在飞（读不到 ⇒ `False`：不拿"读不到"当"它在跑"）。"""
    if store is None or not str(task_id or ""):
        return False
    try:
        from .conductor import UNFINISHED_STATUSES

        for row in store.rows("tasks"):
            if str(row.get("task_id") or "") == str(task_id):
                return str(row.get("status") or "") in UNFINISHED_STATUSES
    except Exception:  # noqa: BLE001 —— 读不成 ⇒ 不据此保留占用
        return False
    return False


def claim_intake(root: Any, rel: Any, *, owner: Any = "", role: Any = "B",
                 task_id: Any = "", instance: Any = "",
                 instance_code: Any = "", store: Any = None,
                 identity: Mapping[str, Any] | None = None,
                 sha256: Any = "", family: Any = "", target: Any = "") -> dict[str, Any]:
    """登记"这一笔收编是我做的"（K17；键 = `intake:<rel>`，不挡写者登记）。

    判据本体只有 :func:`claim_for_write` 一处；本函数只固定收编那一档的三个参数：
    命名空间、`takeover=True`（收编是事件，后来的那一笔能覆盖并带回 `previous`）、
    以及稿身份三格。回执凭 holder 里的 `owner` / `instance` / `sha256` / `family`
    回答"这一笔是谁的稿"。

    反真空：把 `claim_intake` 打桩成返回 `{}` ⇒ 收编回执里没有 `intake_claim`
    （`tests/test_k17_b_intake_registers_its_occupancy.py` 的 e 条必红）。
    """
    return claim_for_write(
        root, rel, owner=owner, role=role, task_id=task_id, instance=instance,
        instance_code=instance_code, store=store,
        identity=identity, purpose=INTAKE_PURPOSE, sha256=sha256,
        family=family, target=target, takeover=True)


def write_claim_reading(root: Any, rel: Any) -> dict[str, Any]:
    """读回"这一份稿的写者登记"的三态读数：`{checked, holder, why}`。

    与 :func:`intake_claim_reading` 同形、读的是写者那一格（键 = `rel`，没有命名空间
    前缀）：holder 里有 `owner` / `task_id` / `instance` / `identity_conflict`。

    三态：`checked=False` = 登记读不出来（不是"没人登记"）；`checked=True, holder={}`
    = 查过了、这一份没有写者登记（旧盘 / 手写稿）。送审口的归属闸读它
    （`manuscriptown.writer_task_reading` 的第一顺位）。
    """
    out: dict[str, Any] = {"checked": True, "holder": {}, "why": ""}
    rel_txt = str(rel or "").strip().replace("\\", "/")
    if not rel_txt:
        out["why"] = "没有稿路径 ⇒ 这一行没有写者登记可读"
        return out
    claims, ok = _read_claims(root)
    if not ok:
        out.update(checked=False,
                   why=(f"`{CLAIMS_REL}` 读不出来 ⇒ 这一份稿的写者没查成"
                        "（不是「没有写者」）"))
        return out
    out["holder"] = dict(claims.get(rel_txt) or {})
    if str(out["holder"].get("released_at") or "").strip():
        # 已释放（墓碑）：写者这一格读成"查过了、现在没有写者"。墓碑留在文件里
        # 供审计，但不参与"这份稿归谁写"—— 否则释放对读侧等于没发生。
        out["holder"] = {}
        out["why"] = (f"`{rel_txt}` 的写者登记已在 "
                      f"{str(claims.get(rel_txt, {}).get('released_at') or '')} 释放"
                      "（墓碑供审计，不再占写权）")
    return out


def write_claim_conflicts(root: Any) -> dict[str, Any]:
    """写者登记里「身份归因有冲突」的那些行（读数，不判处置、不改名册机制）。

    现场：两个父各自名下的第二个 F 都叫 `F2`，而 `identity.resolve_identity` 按
    「名册名 > 召唤标签 > `tasks.instance` > 台账号」定规范标签 —— 名册名是按父唯一的，
    于是两条 task 定出同一个 actor `agent-F-F2`。这不是名册机制的 bug（那是设计），
    但它是"两条 task 同名"的成因，得有一条可读的读数：冲突串由 `resolve_identity`
    生成、由 :func:`claim_for_write` 原样落进 holder 的 `identity_conflict` 一格，
    这里只把那一格读出来。

    返回 `{checked, rows, count, why}`；`rows` 每行
    `{rel, task_id, owner, instance, conflict, at}`（按 `rel` 排序）。
    `checked=False` = 登记读不出来（不是"没有冲突"）。
    """
    out: dict[str, Any] = {"checked": True, "rows": [], "count": 0, "why": ""}
    claims, ok = _read_claims(root)
    if not ok:
        out.update(checked=False,
                   why=(f"`{CLAIMS_REL}` 读不出来 ⇒ 身份冲突这一格没查成"
                        "（不是「没有冲突」）"))
        return out
    rows: list[dict[str, Any]] = []
    for rel, holder in claims.items():
        if str(holder.get("purpose") or ""):
            continue            # 收编那几格不是写者登记，不在这一格
        if str(holder.get("released_at") or "").strip():
            continue            # 已释放的墓碑不占写权，也不是"身份冲突"
        conflict = str(holder.get("identity_conflict") or "").strip()
        if not conflict:
            continue
        rows.append({"rel": str(rel),
                     "task_id": str(holder.get("task_id") or ""),
                     "owner": str(holder.get("owner") or ""),
                     "instance": str(holder.get("instance") or ""),
                     "instance_code": str(holder.get("instance_code") or ""),
                     "roster_name": str(holder.get("roster_name") or ""),
                     "conflict": conflict,
                     "at": str(holder.get("at") or "")})
    rows.sort(key=lambda r: (r["rel"], r["task_id"]))
    out.update(rows=rows, count=len(rows),
               why=("没有写者登记带身份冲突" if not rows else
                    f"{len(rows)} 份稿的写者登记带身份冲突（同名 actor、不同 task）"))
    return out


def intake_claim_reading(root: Any, rel: Any) -> dict[str, Any]:
    """读回"这一份稿最近一笔收编"的三态读数：`{checked, holder, why}`。

    与 :func:`intake_claim` 读的是同一份登记（同一个键、同一把读侧函数），区别只在
    三态：`intake_claim` 为兼容旧调用方把"读不出来"折成 `{}`；而收工门要回答
    "这一份稿是不是我提交的"，读不出来必须看得见 —— 把"归属没查成"折成"不是我的"，
    就等于让 B 在占用登记坏掉时躲过它自己那批欠优化的账。

    `checked=False` = `runs/manuscript-claims.json` 读不出来 / 顶层不是对象；
    `checked=True, holder={}` = 查过了、这一份没有收编登记（不是"没查成"）。
    """
    out: dict[str, Any] = {"checked": True, "holder": {}, "why": ""}
    rel_txt = str(rel or "").strip().replace("\\", "/")
    if not rel_txt:
        out["why"] = "没有稿路径 ⇒ 这一行没有收编占用可读"
        return out
    claims, ok = _read_claims(root)
    if not ok:
        out.update(checked=False,
                   why=(f"`{CLAIMS_REL}` 读不出来 ⇒ 这一份稿的收编者没查成"
                        "（不是「没有收编者」）"))
        return out
    out["holder"] = dict(claims.get(f"{INTAKE_PURPOSE}:{rel_txt}") or {})
    if str(out["holder"].get("released_at") or "").strip():
        out["holder"] = {}
        out["why"] = (f"`{rel_txt}` 的收编登记已释放"
                      "（墓碑供审计，不再占这一格）")
    return out


def intake_claim(root: Any, rel: Any) -> dict[str, Any]:
    """读回"这一份稿最近一笔收编"（没登记过 ⇒ `{}`；读不出来也 `{}` —— 读侧不抛）。

    需要分清"没登记"与"没查成"的调用方用 :func:`intake_claim_reading`（三态）。
    """
    return dict(intake_claim_reading(root, rel).get("holder") or {})


def claim_refusal(claim: Mapping[str, Any], rel: Any, *, path_taken: str,
                  unchecked: str) -> dict[str, Any] | None:
    """占用判定的受控拒读数（`None` = 放行）；两个受控码由调用方给。

    把 `claim_for_write` 的 `other` / `unknown` 两档翻成同一形状，供 F 写稿口
    的两支（新稿 / 重写）共用 —— 两支各写一遍必然漂，而漂的那一支正好会漏判。
    """
    state = str((claim or {}).get("state") or "")
    if state not in ("other", "unknown"):
        return None
    holder = dict((claim or {}).get("holder") or {})
    code = str(path_taken if state == "other" else unchecked)
    if state == "other":
        why = (f"`{rel}` 已经归另一个写者（{holder.get('owner') or '未记'}，"
               f"task={holder.get('task_id') or '未记'}）⇒ 这一份稿不落盘："
               "同一路径不许两个写者共用。要写自己的证明，用新的稿号另开一份")
    else:
        why = (f"`{rel}` 的占用判据没查成（{(claim or {}).get('why') or '没有原因'}）"
               "⇒ 这一份稿不落盘：判不了「这一份是不是别人的」就不写")
    return {"refused": code, "kind": code, "claim": dict(claim or {}), "why": why}


def _claimed_by_other(root: Any, manuscript_id: str, *, family: Any,
                      owner: Any = "", task_id: Any = "") -> bool:
    """这个号对应的规范路径已被另一条 task（或归属判不了）登记 ⇒ 发号时跳过它。

    只比绝对编码（`task_id`）；没有号的一边按「不是我的」处理（保守跳号，不拿名字兜底）。
    """
    rel = canonical_rel(manuscript_id, family=family)
    if not rel:
        return False
    claims, ok = _read_claims(root)
    if not ok:
        return False            # 登记读不出来时不据此跳号；落稿入口会受控拒
    holder = claims.get(rel) or {}
    if str(holder.get("released_at") or "").strip():
        # 已释放的号不再被占：发号这一格可以把它发给任何写者（墓碑只留审计）。
        return False
    if not str(holder.get("owner") or ""):
        return False
    if not str(holder.get("task_id") or ""):
        # 没有绝对编码的登记仍算"占用"：发号这一格保守跳号（它不是写锁，但也不许把
        # 一个已经被登记的号再发一次）。
        return True
    return _claim_relation(holder, owner=str(owner or ""),
                           task_id=str(task_id or "").strip()) != "same"

def _now_iso() -> str:
    import datetime as _dt

    return _dt.datetime.now().astimezone().replace(microsecond=0).isoformat()


def reserved_manuscript_id(root: Any, manuscript_id: Any, *,
                           family: Any = FAMILY_F) -> bool:
    """这个号在这一族里已经有一份稿（供调用方判"复用同一份稿"时核占用）。"""
    return _occupied(root, str(manuscript_id or "").strip(), family=family)


def next_manuscript_id(root: Any, *, family: Any = FAMILY_F, owner: Any = "",
                       role: Any = "", task_id: Any = "",
                       instance_code: Any = "", store: Any = None,
                       identity: Mapping[str, Any] | None = None) -> str:
    """发一个这一族自己的手稿号：`counters.<族键>` + 1，占用就继续往前推。

    返回六位号（如 `000003`）；发完把这一族的计数器推到 `号 + 1`。号段用尽 ⇒
    :class:`ManuscriptIdError`（受控，不静默升位宽）。各族互不干扰：B 发号只读
    / 写 `bmanuscript` 那一格，与 F 的 `manuscript`、E 的两条各管各的。

    `owner` 给了 ⇒ 把发出去的号顺手登记给这个写者（与 `claim_for_write` 同一份
    登记、同一把锁）：这是"自动分号"那一半（同一路径被别的写者占着 ⇒ 跳过这个号）；
    落稿入口那一半负责"显式指定了别人的号 ⇒ 受控拒"。
    """
    key = counter_key(family)
    with _LOCK:
        doc = _read_doc(root)
        counters = doc.setdefault("counters", {})
        raw = counters.get(key, 0)
        try:
            nxt = int(raw)
        except (TypeError, ValueError):
            nxt = 0
        if nxt < 0:
            nxt = 0
        # 占用检查：规范名已存在（或已被别的写者登记）⇒ 这不是"空号"，绝不覆盖别人的稿。
        while nxt <= MAX_ID and (_occupied(root, format_id(nxt), family=family)
                                 or _claimed_by_other(root, format_id(nxt),
                                                      family=family, owner=owner,
                                                      task_id=task_id)):
            nxt += 1
        if nxt > MAX_ID:
            raise ManuscriptIdError(
                f"手稿号段（{ID_DIGITS} 位，族 {family}）已用尽（上限 {MAX_ID}）。"
                "请勿静默升位宽 —— 那会破坏所有历史手稿号的解析；"
                f"要么手工归档 `{_MFAM.MANUSCRIPT_DIR}/` 里的旧稿，要么由人裁定新号段。"
            )
        allocated = format_id(nxt)
        counters[key] = nxt + 1
        _write_doc(root, doc)
        if str(owner or "").strip():
            claim_for_write(root, canonical_rel(allocated, family=family),
                            owner=owner, role=role, task_id=task_id,
                            instance_code=instance_code, store=store,
                            identity=identity)
        return allocated


def peek_manuscript_counter(root: Any, *, family: Any = FAMILY_F) -> int:
    """只读：这一族的计数器现在指到哪（不写盘）。

    读不出来 ⇒ 0（"没查成"由调用方按占用面判）。
    """
    key = counter_key(family)
    doc = _read_doc(root)
    try:
        return int((doc.get("counters") or {}).get(key, 0))
    except (TypeError, ValueError):
        return 0


def instance_numbers(root: Any, *, owner: Any = "", family: Any = FAMILY_F) -> list[str]:
    """这个写者在某一族里登记过的号（升序）。空列表 = 它还没拿过这一族的号。

    业主口径（2026-11-27）：「每个实例记录自己拿的稿号列表」—— 清单的唯一真身是
    `claim_for_write` 那份占用登记（`next_manuscript_id` 发号时把号顺手登记给写者，
    两条路同一份登记、同一把锁）。这里只按 `holder.owner` 过滤，不另存一份清单：
    另存一份就是第二个真相源。
    """
    who = str(owner or "").strip()
    fam = str(family or FAMILY_F).strip()
    if not who:
        return []
    claims, ok = _read_claims(root)
    if not ok:
        return []
    out: list[str] = []
    for key, holder in claims.items():
        rel = str(holder.get("rel") or key.split(":", 1)[-1])
        shape = _MFAM.classify_manuscript(rel)
        if shape.get("family") != fam or shape.get("tier") != _MFAM.TIER_FAMILY:
            continue
        if str(holder.get("owner") or "").strip() != who:
            continue
        mid = str(shape.get("manuscript_id") or "")
        if mid:
            out.append(mid)
    return sorted(set(out))
