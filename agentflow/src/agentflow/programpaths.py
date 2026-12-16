# -*- coding: utf-8 -*-
"""程序文件的命名：路径拼装的唯一实现（E 的数值实验程序、L 的 Lean 程序、E 的日志）。

## 业主裁定（2026-11-30，逐字）

> 「我最怕的是那些命名不规范的数值实验程序和 lean 程序出现命名重复的问题，我想统一口径
> 将它们的命名也走 6 位编号。请实现这一点，做好对齐，改造测试数据即 ode 真机中相关命名，
> 并进行实验」

## 标准形状

| 东西 | 形状 | 号从哪来 |
|---|---|---|
| E 的数值实验程序 | `code/exp/exp-<6位>.py` | `experiments.experiment_id`（首次落这份程序的那一行） |
| E 的实验日志 | `out/exp-logs/exp-<6位>.log` | 同一行的实验号（一次实验一份日志） |
| L 的 Lean 程序 | `code/formal/formal-<6位>.lean` | `data/counters.json` 的 `formal` 号段（本模块发号） |
| L 的逐步对照 | `out/formal-logs/formal-<6位>.steps.jsonl` | 同上（与 `.lean` 同一个号；与 E 的日志同一族：产物在 `out/` 下、不与源码混放） |
| `#p2` 起的 Lean 程序 | `code/formal/formal-<6位>__p<n>.lean` | 同上（`__p<n>` 是 `formalize` 既有约定，见那一处） |

## 为什么 E 不新开号段、L 要新开

- E 的程序与它那条实验行是同一份工作：一跑就有一条行、一条行就指一份程序。所以程序的号
  直接取行号 —— 同一份工作区里不可能出现两份同号的程序（主键唯一），跨工作区继承时行号
  随之搬，也不撞。若另开一个计数器，就要维护"行号 ↔ 程序号"两张表，而它们漂移的那天没有任何
  东西会红。
- L 的程序先于它的实验行存在（`formalize` 写盘 + 真跑，`record` 才登记行）。此时还没有行号
  可借，所以它必须有自己的发号器：`formal` 号段，与手稿族号源（`manuscriptids`）同形 ——
  同一个 `data/counters.json`、同一个六位形制、占用检查的对象是盘上的文件（`code/formal/`），
  而不是某张表的行。六位用尽 ⇒ 受控抛错，不静默升位宽（与 `store.alloc_id` 同口径）。

## 为什么"程序号 = 行号"不等于"每条行各有一份程序"

真机上"同一份脚本多条实验"是常态（`projects/lp-ball-8` 有 4 条行共用一份 `code_path`）。
所以号绑的是这份程序第一次落库的那一行：重跑同一份程序沿用同一个号（不新造第二份、不撞名），
而"改脚本 ⇒ 撤销老登记"那条判据仍然按同一个 `code_path` 比 —— 若每次重跑都换号，那条判据
会在结构上失效（它靠 code_path 相等识别"同一份程序被改过"）。

## 唯一实现

全仓拼程序路径的地方只许调本模块（判据
`tests/test_prog6_program_names_are_numbered.py::test_c_*` 在源码上现算：把拼装写回别处 ⇒ 红）。
读口（`webui.readers` 的产物页、`wellformed.naming` 的命名规范、`inherit` 的号源搬运）
一律调这里的函数取形状，不各拼一份字符串。
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import schema as _S
# `data/counters.json` 的读/写实现只有一处（`manuscriptids`）：本模块不抄第二份 ——
# 抄一份之后两边各自 fsync/临时名，同一个文件就会有两种写法（而它们都对）。
from .manuscriptids import _read_doc as _read_counters_doc
from .manuscriptids import _write_doc as _write_counters_doc

#: E 的数值实验程序落点（工作区相对）。
EXP_DIR = "code/exp"
#: L 的 Lean 程序落点（工作区相对）。`agent_l._support.FORMAL_DIR` 与
#: `papermapping.LEAN_ARTIFACT_DIRS` 都读这一处，不各写一份。
FORMAL_DIR = "code/formal"
#: E 的实验日志落点（工作区相对）。
LOG_DIR = "out/exp-logs"
#: L 的逐步对照表落点（工作区相对）。2026-12-16 业主：「Lean的log同E侧一样放在out里
#: 而非和代码混放」—— 与 E 的 `out/exp-logs/` 同族：产物在 `out/` 下、不与源码混放。
STEPS_DIR = "out/formal-logs"

#: 程序名的前缀：`exp-<号>.py` / `formal-<号>.lean`。两族前缀互不相同 —— 这正是
#: "同一号段内两族同名不可能"的在结构上的那一半（另一半是同族同号只能有一份文件）。
EXP_PREFIX = "exp-"
FORMAL_PREFIX = "formal-"

#: 后缀（程序 / 逐步对照 / 日志）。读口只认这三个。
PY_SUFFIX = ".py"
LEAN_SUFFIX = ".lean"
STEPS_SUFFIX = ".steps.jsonl"
LOG_SUFFIX = ".log"

#: `data/counters.json` 里 Lean 程序那一格的键（与 `manuscript` / `bmanuscript` 并列同形）。
FORMAL_COUNTER_KEY = "formal"

#: 六位形制（与 `schema.ID_DIGITS` 同一处口径；这里只做本模块自己的越界判断）。
ID_DIGITS = _S.ID_DIGITS
MAX_ID = 10 ** ID_DIGITS - 1


class ProgramNameError(RuntimeError):
    """程序号发不出来 / 程序落不成（受控异常，不是"没号可用"）。"""


# ---------------------------------------------------------------- 形状（唯一拼装点）


def _six(value: Any) -> str:
    """六位号；认不出的值 ⇒ 空串（不猜一个号出来）。

    `0` 是合法号（`000000`）—— 不能写成 `value or ""`（那会把 0 读成空串，
    于是发号器从 0 起时永远发不出第一个号，表现为 `next_formal_id` 返回空串）。
    """
    text = str(value if value is not None else "").strip()
    if not text.isdigit():
        return ""
    if len(text) > ID_DIGITS:
        return ""
    return _S.format_id(int(text))


def experiment_program_rel(experiment_id: Any) -> str:
    """实验号 ⇒ 数值实验程序的规范路径：`code/exp/exp-<6位>.py`（认不出号 ⇒ 空串）。"""
    eid = _six(experiment_id)
    if not eid:
        return ""
    return f"{EXP_DIR}/{EXP_PREFIX}{eid}{PY_SUFFIX}"


def experiment_log_rel(experiment_id: Any) -> str:
    """实验号 ⇒ 原始输出日志的规范路径：`out/exp-logs/exp-<6位>.log`。"""
    eid = _six(experiment_id)
    if not eid:
        return ""
    return f"{LOG_DIR}/{EXP_PREFIX}{eid}{LOG_SUFFIX}"


def formal_program_rel(formal_id: Any, proof_no: int = 1) -> str:
    """Lean 程序号 ⇒ 规范路径：`code/formal/formal-<6位>.lean`。

    `proof_no > 1` 时加 `__p<n>` 后缀（`formalize` 的既有约定：第二条证明不许覆盖第一条）。
    """
    fid = _six(formal_id)
    if not fid:
        return ""
    suffix = "" if int(proof_no) <= 1 else f"__p{int(proof_no)}"
    return f"{FORMAL_DIR}/{FORMAL_PREFIX}{fid}{suffix}{LEAN_SUFFIX}"


def formal_steps_rel(formal_id: Any, proof_no: int = 1) -> str:
    """Lean 程序号 ⇒ 逐步对照表：`out/formal-logs/formal-<6位>.steps.jsonl`（同号同后缀）。

    落点在 `out/` 下（与 E 的日志 `out/exp-logs/exp-<6位>.log` 同族）：日志性产物不与
    源码混放。2026-12-16 业主：「Lean的log同E侧一样放在out里而非和代码混放」。旧版本的
    `code/formal/*.steps.jsonl` 读侧仍认（`program_reading` 标 `legacy=True`）。
    """
    fid = _six(formal_id)
    if not fid:
        return ""
    suffix = "" if int(proof_no) <= 1 else f"__p{int(proof_no)}"
    return f"{STEPS_DIR}/{FORMAL_PREFIX}{fid}{suffix}{STEPS_SUFFIX}"


def _stem(rel: Any) -> str:
    """文件名（不带目录）。"""
    return str(rel or "").replace("\\", "/").rsplit("/", 1)[-1]


def program_reading(rel: Any) -> dict[str, Any]:
    """一份路径的"程序读数"：`{kind, id, proof_no, dir, canonical, prefix, legacy}`。

    三态：认不出 ⇒ `kind=""`（不猜）。`legacy=True` 表示它是一份旧形态的路径
    （描述式名字，或旧落点目录）—— 迁移要把它搬成规范名，读口照旧读得懂。
    """
    text = str(rel or "").strip().replace("\\", "/")
    out: dict[str, Any] = {"kind": "", "id": "", "proof_no": 0, "dir": "", "canonical": "",
                           "prefix": "", "legacy": False, "suffix": ""}
    if not text:
        return out
    folder, _, leaf = text.rpartition("/")
    out["dir"] = folder
    lowered = leaf.lower()
    if lowered.endswith(STEPS_SUFFIX):
        kind, suffix = "formal", STEPS_SUFFIX
    elif lowered.endswith(LEAN_SUFFIX):
        kind, suffix = "formal", LEAN_SUFFIX
    elif lowered.endswith(PY_SUFFIX):
        kind, suffix = "exp", PY_SUFFIX
    elif lowered.endswith(LOG_SUFFIX):
        kind, suffix = "log", LOG_SUFFIX
    else:
        return out
    out["kind"] = kind
    out["suffix"] = suffix
    body = leaf[: -len(suffix)]
    prefix = FORMAL_PREFIX if kind == "formal" else (EXP_PREFIX if kind == "exp" else "")
    out["prefix"] = prefix
    number_text = ""
    proof_no = 0
    if kind == "log":
        # 日志：`exp-<号>`（规范）或 `<号>`（旧形态）。两档都读得出号。
        out["prefix"] = EXP_PREFIX
        number_text = body[len(EXP_PREFIX):] if body.startswith(EXP_PREFIX) else body
        if not number_text.isdigit():
            return out
        prefix = EXP_PREFIX
    else:
        head = body[: len(prefix)]
        rest = body[len(prefix):]
        number_text = rest[: ID_DIGITS] if rest[: ID_DIGITS].isdigit() else ""
        tail = rest[ID_DIGITS:] if number_text else ""
        if not number_text:
            # 旧形态：描述式名字。号取第一个 6 位数字段（`__p2` 之外）；没有号 ⇒ 只认 kind。
            out["legacy"] = True
            return out
        if tail:
            if not tail.startswith("__p"):
                return out
            digits = tail[3:]
            if not digits.isdigit():
                return out
            proof_no = int(digits)
        if head != prefix:
            return out
        if kind == "exp" and folder != EXP_DIR:
            out["legacy"] = True
        if kind == "formal":
            # 2026-12-16：逐步对照表搬到 `out/formal-logs/`（与 E 的日志同族）；旧版落在
            # `code/formal/` 的仍读得懂（`legacy=True`，迁移会搬过去）。
            want_dir = STEPS_DIR if suffix == STEPS_SUFFIX else FORMAL_DIR
            if folder != want_dir:
                out["legacy"] = True
    eid = _six(number_text)
    if not eid:
        return out
    out["id"] = eid
    out["proof_no"] = proof_no
    if kind == "exp":
        out["canonical"] = experiment_program_rel(eid)
    elif kind == "log":
        out["canonical"] = experiment_log_rel(eid)
    elif suffix == STEPS_SUFFIX:
        out["canonical"] = formal_steps_rel(eid, proof_no)
    else:
        out["canonical"] = formal_program_rel(eid, proof_no)
    if out["canonical"] and text != out["canonical"]:
        out["legacy"] = True
    return out


def is_canonical_program(rel: Any) -> bool:
    """这一份路径是不是规范的程序/日志名（且落在规范目录里）。"""
    got = program_reading(rel)
    return bool(got["kind"]) and not got["legacy"]


def log_id_of_name(name: Any) -> str:
    """`out/exp-logs/` 里一个文件名的号（`exp-000003.log` 与旧形态 `000003.log` 都认）。"""
    got = program_reading(f"{LOG_DIR}/{str(name or '').strip()}")
    return got["id"] if got["kind"] == "log" else ""


# ---------------------------------------------------------------- E：落程序（按号）


def bound_program(rows: Iterable[Mapping[str, Any]], source_rel: Any) -> str:
    """这份源路径以前落过库吗（是 ⇒ 它的规范程序路径；否 ⇒ 空串）。

    绑定记在台账自己身上（`experiments.observations.program.adopted_from`），不另开
    一张映射表：同一件事两个落位时，漂移的那一天没有任何东西会红。只认规范名的行
    （旧行的 `code_path` 由迁移改写；迁移没跑过时旧行没有这一格 ⇒ 自然不绑定）。
    """
    src = str(source_rel or "").strip().replace("\\", "/")
    if not src:
        return ""
    for row in rows or ():
        if not isinstance(row, Mapping):
            continue
        obs = row.get("observations")
        program = obs.get("program") if isinstance(obs, Mapping) else None
        if not isinstance(program, Mapping):
            continue
        if str(program.get("adopted_from") or "").strip().replace("\\", "/") != src:
            continue
        rel = str(row.get("code_path") or "").strip().replace("\\", "/")
        if is_canonical_program(rel):
            return rel
    return ""


def adopt_experiment_program(root: Any, *, source_rel: Any, experiment_id: Any,
                             rows: Iterable[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """把一份数值实验程序落成 `code/exp/exp-<实验号>.py`，返回读数。

    四条规矩（每条都有判据，见模块 docstring 与 tests/test_prog6_*）：

    1. 源路径已经是规范名（`code/exp/exp-<号>.py`）⇒ 原样指它，一个字节都不动
       （重跑 / 迁移之后按规范名再跑，都走这一支）；
    2. 源路径以前落过库（台账里有 `adopted_from` 相等且 `code_path` 规范的行）⇒ 沿用
       那一份的号与路径；内容变了就把规范文件按现在这份字节重写（"改脚本"仍然是同一份
       程序的同一个号 —— 撤销判据靠 `code_path` 相等识别它）；
    3. 否则新落一份：`code/exp/exp-<本行号>.py`，字节逐字复制（不改内容 ⇒ `code_hash`
       不变，判据 f）；源文件在程序目录里时搬走（不在程序目录里的草稿原样留着，它是调用方
       的工作副本，不是台账身份）；
    4. 目标名已被占用而内容不同 ⇒ 受控拒绝（`ProgramNameError`）：绝不覆盖一份来路不明的程序。

    返回值：`{rel, adopted, adopted_from, reused, bytes, source_moved}`。`adopted_from`
    只在第 3 支非空（它是"这份程序从哪个源路径落进来的"，落进 `observations.program`
    供下一次重跑绑定）；`source_moved` 只在第 3 支且源文件真的被搬走时为真 ——
    调用方要把它写进回执（"原路径不再存在，以后读 `rel`"），否则模型会去读一个刚被
    自己这一趟搬走的路径。
    """
    root_p = Path(str(root))
    src = str(source_rel or "").strip().replace("\\", "/")
    if not src:
        raise ProgramNameError("没有源程序路径 ⇒ 落不了程序（这一趟没有可登记的程序）")
    out: dict[str, Any] = {"rel": src, "adopted": False, "adopted_from": "",
                           "reused": False, "bytes": None, "source_moved": False}
    if is_canonical_program(src):
        out.update(rel=src, reused=True)
        return out
    known = bound_program(rows, src)
    if known:
        out.update(rel=known, reused=True)
        _rewrite_if_changed(root_p / src, root_p / known)
        return out
    target_rel = experiment_program_rel(experiment_id)
    if not target_rel:
        raise ProgramNameError(
            f"实验号读不出来（收到 {experiment_id!r}）⇒ 拼不出程序名；"
            "程序名只由实验号决定，不替它编一个号")
    source_path = root_p / src
    try:
        payload = source_path.read_bytes()
    except OSError as exc:
        raise ProgramNameError(
            f"读不了源程序 {src}（{type(exc).__name__}: {exc}）⇒ 没有可落的字节") from exc
    target = root_p / target_rel
    if target.is_file():
        try:
            if target.read_bytes() != payload:
                raise ProgramNameError(
                    f"{target_rel} 已经存在且内容不同 ⇒ 不覆盖（它是另一份程序的号；"
                    "要落一份新的就换一个实验号）")
        except OSError as exc:
            raise ProgramNameError(
                f"读不了既有的 {target_rel}（{type(exc).__name__}: {exc}）⇒ 判不了能不能落") from exc
        out.update(rel=target_rel, adopted=True, adopted_from=src, bytes=len(payload))
        return out
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    except OSError as exc:
        raise ProgramNameError(
            f"写不出 {target_rel}（{type(exc).__name__}: {exc}）⇒ 这一份程序没落成") from exc
    # 源文件就在程序目录里 ⇒ 它是规范名的前身，搬走（同一份程序不许在程序目录里留两个名字）。
    # 程序目录之外的源文件原样保留：那是调用方的草稿，不是台账身份。
    #
    # `source_moved` 是对调用方的读数（2026-12-08，真机 `my-research-1`）：搬走之后
    # 原路径就不存在了，而回执只写「源 X」会让写它的模型以为 X 还在 —— 那两趟
    # `fs.read code/exp/<草稿名>` 的 `tool_refused_path` 就是这么来的。搬没搬必须说出来，
    # 而且要说「以后读哪一份」（`rel`）。
    moved = False
    if src != target_rel and src.startswith(f"{EXP_DIR}/"):
        try:
            source_path.unlink()
            moved = True
        except OSError:  # noqa: BLE001 —— 搬不动只是多一份草稿，台账身份不受影响
            pass
    out.update(rel=target_rel, adopted=True, adopted_from=src, bytes=len(payload),
               source_moved=moved)
    return out


def _rewrite_if_changed(source: Path, target: Path) -> None:
    """内容变了才重写（同一份字节重写一次会把 mtime 推上去，幂等读数就不干净了）。"""
    try:
        payload = source.read_bytes()
    except OSError:
        return
    try:
        if target.is_file() and target.read_bytes() == payload:
            return
    except OSError:  # noqa: R001 —— 读不出旧字节就照写：这一支只回答要不要省一次写
        pass
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    except OSError:  # noqa: R001 —— 写不进去不让这一趟实验失败：code_hash 是跑的那一份
        # 的哈希，行仍然成立；盘上与行不一致由读侧（webui 的 code_sha_consistency）如实报出。
        return


# ---------------------------------------------------------------- L：formal 号段


def _formal_dir(root: Any) -> Path:
    return Path(str(root)) / FORMAL_DIR


def _occupied_formal(root: Any, formal_id: str) -> bool:
    """这个号被占了没有：`code/formal/` 的 `.lean` / `__p<n>.lean` 与 `out/formal-logs/`
    的 `.steps.jsonl`（+ 旧落点的 steps）都算。"""
    base = Path(str(root))
    for folder_name in (FORMAL_DIR, STEPS_DIR):
        folder = base / folder_name
        if not folder.is_dir():
            continue
        for path in folder.iterdir():
            got = program_reading(f"{folder_name}/{path.name}")
            if got["kind"] == "formal" and got["id"] == formal_id and not got["legacy"]:
                return True
    return False


def peek_formal_counter(root: Any) -> int:
    """只读：`formal` 计数器现在指到哪（读不出来 ⇒ 0）。"""
    doc = _read_counters_doc(root)
    try:
        return int((doc.get("counters") or {}).get(FORMAL_COUNTER_KEY, 0))
    except (TypeError, ValueError):
        return 0


def next_formal_id(root: Any) -> str:
    """发一个 Lean 程序号：`counters.formal` + 1，占用就继续往前推（六位、只增不复用）。

    占用检查的对象是盘上 `code/formal/` 里的文件 —— 与手稿号源同一条理由：程序没有表，
    它的占用面就是那些文件。号段用尽 ⇒ :class:`ProgramNameError`（受控，不静默升位宽）。
    """
    with _FORMAL_LOCK:
        doc = _read_counters_doc(root)
        counters = doc.setdefault("counters", {})
        try:
            nxt = int(counters.get(FORMAL_COUNTER_KEY, 0))
        except (TypeError, ValueError):
            nxt = 0
        if nxt < 0:
            nxt = 0
        while nxt <= MAX_ID and _occupied_formal(root, _six(nxt)):
            nxt += 1
        if nxt > MAX_ID:
            raise ProgramNameError(
                f"Lean 程序号段（{ID_DIGITS} 位）已用尽（上限 {MAX_ID}）。"
                "请勿静默升位宽 —— 那会破坏所有历史程序号的解析；"
                f"要么归档 `{FORMAL_DIR}/` 里的旧程序，要么由人裁定新号段。")
        allocated = _six(nxt)
        counters[FORMAL_COUNTER_KEY] = nxt + 1
        _write_counters_doc(root, doc)
        return allocated


def formal_counters_for(files: Iterable[Any]) -> dict[str, int]:
    """一组文件里 `formal-<号>` 的最大号 + 1（继承时把号源搬到目标工作区用）。

    不搬的话目标工作区的 `formal` 计数器会从 0 起，而继承来的 `formal-000002.lean`
    正躺在那里 —— 发号器的占用检查会兜住它（跳过），但那是一次"计数器落后"的白跳过；
    这里直接把号源对齐到"已用最大号 + 1"。
    """
    top = -1
    for rel in files or ():
        got = program_reading(rel)
        if got["kind"] == "formal" and got["id"]:
            top = max(top, int(got["id"]))
    out: dict[str, int] = {}
    if top >= 0:
        out[FORMAL_COUNTER_KEY] = top + 1
    return out


def raise_formal_counter(root: Any, files: Iterable[Any]) -> dict[str, Any]:
    """把 `formal` 计数器抬到"这些文件里已用最大号 + 1"（只抬不降，不发号、不烧号）。

    继承落完文件之后调它：目标工作区的号源因此与盘上的程序对齐，下一次 `formalize`
    从"下一号"起发，不靠占用检查一个个跳。
    """
    want = formal_counters_for(files)
    if not want:
        return {"checked": True, "raised_to": 0, "changed": False}
    target = int(want[FORMAL_COUNTER_KEY])
    with _FORMAL_LOCK:
        doc = _read_counters_doc(root)
        counters = doc.setdefault("counters", {})
        try:
            current = int(counters.get(FORMAL_COUNTER_KEY, 0))
        except (TypeError, ValueError):
            current = 0
        if target <= current:
            return {"checked": True, "raised_to": current, "changed": False}
        counters[FORMAL_COUNTER_KEY] = target
        _write_counters_doc(root, doc)
        return {"checked": True, "raised_to": target, "changed": True}


def reuse_formal_program(root: Any, *, proof_no: int, payload: bytes) -> str:
    """盘上已有一份字节逐字相同的同后缀 Lean 程序吗（有 ⇒ 它的相对路径）。

    为什么按内容认而不是按"这次是谁的"认：`formalize` 先落盘、`record` 才登记行，
    重跑一次 `formalize` 时台账上还没有可绑定的行。两次给同一份源码发两个号，就是在
    "程序目录里同内容多份、号也白烧一个" —— 那正是本笔要消掉的那件事（业主：命名重复）。
    同内容 = 同一份程序，共用一个号；登记行仍然是两行（那是台账的事）。
    """
    folder = _formal_dir(root)
    if not folder.is_dir():
        return ""
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        rel = f"{FORMAL_DIR}/{path.name}"
        got = program_reading(rel)
        if got["kind"] != "formal" or got["legacy"]:
            continue
        if int(got["proof_no"] or 0) != (0 if int(proof_no) <= 1 else int(proof_no)):
            continue
        try:
            if path.read_bytes() == payload:
                return rel
        except OSError:
            continue
    return ""


#: 同一进程内串行发号（跨进程不在承诺里：号源是文件，与手稿族号源同一条边界）。
_FORMAL_LOCK = threading.RLock()


__all__ = [
    "EXP_DIR",
    "EXP_PREFIX",
    "FORMAL_COUNTER_KEY",
    "FORMAL_DIR",
    "FORMAL_PREFIX",
    "LEAN_SUFFIX",
    "LOG_DIR",
    "LOG_SUFFIX",
    "MAX_ID",
    "PY_SUFFIX",
    "ProgramNameError",
    "STEPS_SUFFIX",
    "adopt_experiment_program",
    "bound_program",
    "experiment_log_rel",
    "experiment_program_rel",
    "formal_counters_for",
    "formal_program_rel",
    "formal_steps_rel",
    "is_canonical_program",
    "log_id_of_name",
    "next_formal_id",
    "peek_formal_counter",
    "program_reading",
    "raise_formal_counter",
    "reuse_formal_program",
]
