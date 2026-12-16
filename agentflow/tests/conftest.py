"""公共 fixture 与构造工具。

设计约束：所有测试都在 ``tmp_path`` 下自建工作区，绝不碰 ``test/test1/data/`` 或
``test/test1/demo/run/``（演示数据必须保持干净）；只通过 ``sys.path`` 注入 ``src/``、不要求安装包；
时间戳一律写死为常量，避免测试依赖"当前时间/时区"。

为什么这里要显式钉临时根（`X-2` 的剩余面）：`draft/25` 的 `X-2` 登记过一处残留 —— 仓库根冒出
`pytest-of-unknown/`。读 pytest 9.1.0 的 `TempPathFactory.getbasetemp` 可以看清成因：没有显式
`--basetemp` 时它算 `tempfile.gettempdir()` 下的 `pytest-of-<user>`，而 `tempfile.gettempdir()` 在
没有任何可写临时目录时会退回当前工作目录（Python 既有行为）⇒ basetemp 落在仓库根；
`PYTEST_DEBUG_TEMPROOT` 若给相对路径，`.resolve()` 也会把它解到 cwd。
本文件因此在导入期把 `PYTEST_DEBUG_TEMPROOT` 钉到一个先验证过可写的绝对路径。为什么是导入期：
`getbasetemp()` 是惰性的（第一次用 `tmp_path` 才调用）且每次都现读这个变量，而 conftest 的导入早于
任何用例执行 ⇒ 这个写入一定在它之前生效。为什么不用 `pytest_load_initial_conftests` 往 args 里插
`--basetemp`：第一版这么写过、实测不生效（pytest 9.1.0 下 `tests/conftest.py` 的这个 hook 根本没被
调用，加调试打印也一行不出）—— 教训与 `draft/28` 的"装置陷阱"同族，注入要证明它真的生效，
`test_x2_temp_root_is_pinned` 就是钉这件事的自测用例。
候选临时根一个都写不了时退回包内固定目录 `.pytest-tmp/`（已在仓库根 `.gitignore` 登记）⇒
"跑一次全量 ⇒ 仓库根不新增目录"这条判据不再依赖环境变量对不对。"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
import traceback
from pathlib import Path

import pytest

#: 把 src/ 注入 sys.path（src 是 agentflow 的父目录）。
_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

#: 包根（`agentflow/`）：临时根全都不可写时的兜底落点就在它下面。
_PROJ = Path(__file__).resolve().parents[1]

#: 关掉钉临时根这一手（只为负控用：让"残留会不会出现"这件事能被观察一次）。
_NO_PIN_ENV = "AGENTFLOW_NO_TEMPROOT_PIN"


def _writable_temp_root() -> Path | None:
    """挑一个真的能写的临时根；一个都没有时返回 None。

    为什么不用 `tempfile.gettempdir()` 当判据：它只回答"我认为哪个目录能当临时目录"，
    在没有可写候选时它自己就退回 cwd，于是"用它再拼一层"并不能躲开那个坑。
    这里的判据是写一个探针文件再删掉。
    """
    candidates = [
        os.environ.get("TMPDIR"),
        os.environ.get("TEMP"),
        os.environ.get("TMP"),
        str(Path(os.environ["USERPROFILE"]) / "AppData" / "Local" / "Temp")
        if os.environ.get("USERPROFILE") else "",
        "/tmp",
    ]
    for raw in candidates:
        if not raw:
            continue
        root = Path(raw)
        try:
            root.mkdir(parents=True, exist_ok=True)
            probe = root / f".agentflow-temp-probe-{os.getpid()}"
            probe.write_bytes(b"")
            probe.unlink()
        except OSError:
            continue
        return root
    return None


def _pin_temp_root() -> str:
    """把 `PYTEST_DEBUG_TEMPROOT` 钉成绝对路径；返回这一次钉到的值（空串 = 没钉）。"""
    if os.environ.get(_NO_PIN_ENV):
        return ""
    if os.environ.get("PYTEST_DEBUG_TEMPROOT"):
        return os.environ["PYTEST_DEBUG_TEMPROOT"]
    root = _writable_temp_root()
    target = (root / "agentflow-pytest") if root is not None else (_PROJ / ".pytest-tmp")
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        return ""
    os.environ["PYTEST_DEBUG_TEMPROOT"] = str(target.resolve())
    return os.environ["PYTEST_DEBUG_TEMPROOT"]


PINNED_TEMP_ROOT = _pin_temp_root()

# ---------------------------------------------------------------------------
# 机器级设置与"这台机器上装了东西"类的环境变量：判据一律在"什么都没配"里跑
# ---------------------------------------------------------------------------

#: 关掉设置钉（只为负控用：让"没钉会怎样"这件事能被观察一次）。
_NO_SETTINGS_PIN_ENV = "AGENTFLOW_NO_SETTINGS_PIN"

#: 本机事实类的环境变量：判据不该受"开发者的 shell 里 export 过什么"影响。
#: 逐条与 `agentflow/settings.py` 的档位对应（模型 key 与四档工具链查找里的前两档）。
_MACHINE_ENV_NAMES = (
    "AGENTFLOW_SETTINGS",
    "AGENTFLOW_MODEL_API_KEY",
    "AGENTFLOW_LEAN_BIN",
    "AGENTFLOW_COQ_BIN",
    "AGENTFLOW_ISABELLE_BIN",
    "AGENTFLOW_PROVER_PATH",
    "AGENTFLOW_MATHLIB_ROOT",
    "AGENTFLOW_PROJECTS_DIR",
    # 连接类失败的等待闸（`reconnect.BackoffGate`）：先清掉开发者 shell 里的值，
    # 再由下面 `_pin_settings_path` 统一钉到毫秒级（判据不随本机配置变形，也不真睡）。
    "AGENTFLOW_RECONNECT_BASE_SEC",
    "AGENTFLOW_RECONNECT_MAX_SEC",
    "AGENTFLOW_RECONNECT_TOTAL_SEC",
)


def _pin_settings_path() -> str:
    """把"设置文件在哪"钉到一个不存在的路径，并清掉本机事实类的环境变量。

    为什么必须有这一手（2026-10-07 全量门的真事故，12 条红全是它）：机器级设置文件
    （`agentflow/settings.json`）落地后这台机器上真的有那份文件（含真 API key 与 Lean / Mathlib 落点），
    而一批断言的是"没配的时候"的行为：`agentflow run` 没有 key ⇒ 退出码 2 且报 `no_key`、
    `detect_verifier` 报"没装"、"build 期不碰模型"……它们全部变红（实测 `test_agent_cli` / `test_cli_run` /
    `test_cli_console_encoding` / `test_host_wiring`×3 / `test_formalgw` / `test_tools_audit_fixes`×2 /
    `test_user_quickstart` / `test_user_channel_stop_and_resume` 共 12 条）。
    为什么"把判据改成看环境"是错的：那些判据守的是代码分支（没配 ⇒ 三态里的"没查成"），不是"这台机器
    上装了什么"；让它们随本机配置变形 ⇒ 把"这条分支还在不在"变成一台机器上一个答案，CI 与开发机
    会给出不同结论。所以：判据在确定性环境里跑，要测设置层的判据自己造文件 —— `tests/test_settings.py`
    用 `monkeypatch.setenv(SET.ENV_SETTINGS, <自己造的>)`（结束时还原成这里钉的值），
    守卫在 `tests/test_settings.py::test_the_suite_pins_the_machine_settings_away`。"""
    if os.environ.get(_NO_SETTINGS_PIN_ENV):
        return ""
    for name in _MACHINE_ENV_NAMES[1:]:
        os.environ.pop(name, None)
    base = Path(PINNED_TEMP_ROOT) if PINNED_TEMP_ROOT else _PROJ / ".pytest-tmp"
    target = base / "no-settings.json"
    try:
        target.unlink()          # 上一趟跑剩的会被读成"配了文件" ⇒ 先清掉
    except OSError:
        pass
    os.environ["AGENTFLOW_SETTINGS"] = str(target)
    # 判据里不许真睡几分钟：把连接等待闸钉到毫秒级。缺省的 5 / 60 / 300 由
    # `tests/test_reconnect_backoff.py` 用 `env={}` 直接钉住（它读的是注入环境，
    # 不读这里）；这一钉只是让"永远连不上"那类夹具跑到总等待上限时不用真等 300 秒。
    # 三个数都从环境变量给（与设置文件同一条梯子），免得某台机器的 settings.json
    # 把判据的时长改掉。
    os.environ["AGENTFLOW_RECONNECT_BASE_SEC"] = "0.01"
    os.environ["AGENTFLOW_RECONNECT_MAX_SEC"] = "0.01"
    os.environ["AGENTFLOW_RECONNECT_TOTAL_SEC"] = "0.05"
    return str(target)


PINNED_SETTINGS_PATH = _pin_settings_path()

#: 真 Lean 的缺省落点（本机那一版的固定路径）。全测试面只有这一处写绝对值 ——
#: `tests/test_settings.py` 的残渣登记面（`_RESIDUE_REGISTER`）会对新增的本机绝对路径报红，
#: 而改前有 13 份测试文件各写一句同样的本机路径（都是 `_env/lean470` 那一棵树下的 `lean`）：
#: 换一台机器要改 13 处，登记面也要跟着长 13 条。收成这一处之后，"本机路径"只剩一份。
LOCAL_LEAN = Path(r"D:\Incubator\_env\lean470\lean-4.7.0-windows\bin\lean.exe")


def lean_path() -> Path:
    """真 Lean 的落点：环境变量 `AGENTFLOW_LEAN_BIN` 优先，没设才退回 `LOCAL_LEAN`。

    口径与产品那根梯子同形（`settings.py` 的环境变量档 / `toolchain.py` 的查找梯子）：
    环境变量是"换一台机器"的唯一开关，本机路径只是缺省。判据自己也别替用例决定跑不跑 ——
    调用方拿到路径后仍然自己 `is_file()` 判断并如实 skip（跳过不等于通过）。
    """
    got = os.environ.get("AGENTFLOW_LEAN_BIN", "").strip()
    return Path(got) if got else LOCAL_LEAN

#: 判据套件跑在「Lean 形式化开着」那一档（产品缺省是关的，业主 2026-10-12：「默认设置中 Lean 关闭帮用户 在无严苛要求时省钱」）。为什么套件与产品缺省不同：这一套判据守的是形式化那条路的接线（桥接层
#: `formalgw` / `verify_tools`、E 的动作与受控理由、提示词里的"怎么写"那段、收工门的承重格、`runflow` 的
#: Lean 段、两份冻结快照里的形式化声明）。产品缺省关掉它只是"默认不烧那笔钱"，不是"这条路没有了" ——
#: 业主写 `lean_enabled: true` 时全流程必须逐字回到老套路；若整批跑在关掉那一档，几百条判据会去测一个
#: "这条路不存在"的世界，"开着时逐字不变"就再没有判据看着（2026-10-12 实测：翻缺省那一刻 98 条判据变红，
#: 全部落在这一档）。两个方向都有判据：`tests/test_lean_switch.py` 自己设置/删除这个环境变量并按用例显式 钉住"产品缺省是 `False`"与"设置文件示例里写的是 `false`"；本行由
#: `test_settings.py::test_the_suite_pins_the_lean_switch_on` 守着。子进程（`python -m agentflow.agent_e`
#: 这类自检）继承 `os.environ`，所以它们也在这条钉上。
os.environ["AGENTFLOW_LEAN_ENABLED"] = "1"

#: 套件基线档（就是上面那一行钉的值；夹具收尾要显式回到它，见 :func:`restore_lean_baseline`）。
LEAN_BASELINE_ENABLED = "1"

#: 落点闸（B2b-1，`tools/fs_tools.py` 的 `AGENTFLOW_STRICT_LANDING`）在判据里钉成"拒写"档。
#:
#: 为什么判据里还要显式钉：B2b-1 立闸时产品缺省是"只记读数"（时序：教 `reports/` 的字还在
#: `specs/` / `agent_skills.py` / `agent_prompts.py` 里，B4 才改），判据要验的是闸开着时的判据
#: 本身（拒哪个、码是什么、出路是什么）。B4/p317 已把教法与缺省一起翻转（现盘产品缺省 =
#: 拒），这里仍显式钉开：别让将来任何一次缺省松动把整套判据静默降成"只记读数"。
#: "缺省是拒、`=0` 才是只记读数档"由
#: `tests/test_b2b1_landing_gate.py::test_the_gate_ships_open_and_zero_is_the_readings_tier`
#: 显式 `delenv` / `setenv("0")` 之后自己验。两个方向都有判据，缺一个都会让"开关"变成
#: 没人看着的一行。
#: 用 `setdefault`：外层显式设了就以它为准（负控与手工复算要能关掉它）。
os.environ.setdefault("AGENTFLOW_STRICT_LANDING", "1")


def restore_lean_baseline(monkeypatch) -> None:
    """把 Lean 开关与提示词层的读数显式放回套件基线（关档夹具的收尾统一走这里）。

    ## 为什么必须显式回到基线（monkeypatch 的 undo 在本 fixture 之后才跑）

    `monkeypatch.setenv` / `delenv` 记下的是"怎么撤销"，而撤销发生在夹具收尾之后：
    夹具函数体里那一刻，环境变量仍是这条用例设的那一档（关档 ＋ 临时设置文件）。
    所以收尾不能按"当前环境"重载 —— 那样算出来的"基线"其实是关档那一份。

    ## 只 `importlib.reload(settings)` 不够：读数不在 settings 里

    `settings` 是现读的（没有模块级缓存），重载它等于什么都没做。真正留在进程里的是
    `agent_prompts` 的那几个 `lru_cache`（`_lean_switch` / `_toolchain_readings` /
    `toolchain_facts_text`）：关档下渲染过一次提示词之后，缓存里就是关档那一份，
    后面的用例再渲染时读到的是它，而不是环境变量。2026-11-05 全量实测的形态：
    `test_lean_file_is_taught_by_channel` 单独跑绿，串跑缺五条只在开档出现的锚点
    （`numeric（数值证明` / `formal（形式化）` / `` `lean_target` 必填 `` /
    `无依据的声称` / `自称有数值证据`）。

    ## 三件事按这个顺序做

    1. 显式 `setenv` 回基线档 —— 不依赖"撤销会把它放回去"（那一刻还没撤销）；
    2. 把 `AGENTFLOW_SETTINGS` 从夹具指过去的临时文件上摘掉（那份文件里写着
       `lean_enabled=false`，而且它在 `tmp_path` 下、下一次会话就没了），
       再钉回套件基线 —— 本文件导入期钉的是一个不存在的设置文件；不钉回去，
       接下来的读会退到本机那份 `agentflow/settings.json` 上（判据随机器变形）；
    3. 依次重载 `settings` / `agent_prompts` / `verifications`：前两个清缓存是必须的；
       `verifications` 与提示词同属"会被夹具重载"的那一族，一起重载回来才不会有第二次
       —— `test_lean_modes_matrix` 2026-11-04 的修法就是这三件，现在收成这一处。
    """
    from agentflow import agent_prompts as _AP
    from agentflow import settings as _SET
    from agentflow import verifications as _VR

    monkeypatch.setenv(_SET.ENV_LEAN_ENABLED, LEAN_BASELINE_ENABLED)
    monkeypatch.delenv(_SET.ENV_SETTINGS, raising=False)
    if PINNED_SETTINGS_PATH:
        monkeypatch.setenv(_SET.ENV_SETTINGS, PINNED_SETTINGS_PATH)
    importlib.reload(_SET)
    importlib.reload(_AP)
    importlib.reload(_VR)

from agentflow import conceptrows as _CR  # noqa: E402  （并表过渡期：夹具也要两处同号）
from agentflow import locallib as _LL  # noqa: E402  （落点名唯一真身：夹具不手写扁平名）
from agentflow import schema as S  # noqa: E402
from agentflow.store import Store  # noqa: E402

#: 逐字节快照要覆盖的数据文件（"回滚后磁盘完全没变"的断言依赖它）。
#: 新增表必须加进来 —— `test_atomic_write_leaves_no_tmp_residue` 会断言
#: data/ 下恰好只有这些文件，漏加会以"多出文件"的形式报错（这正是我们想要的：
#: 防止初始化时悄悄多出意料之外的文件）。
#: S1r 并表（2026-10-10）：改成从 `schema.TABLES` 现推，不再手抄第二份名单 ——
#: 这份名单当年抄了一份，于是 `concepts` 从 `TABLES` 退役之后它还断言着
#: 一个已经不存在的文件（"抄第二份名单"在本仓已经栽过一次，见 `sync_counters`
#: 的 docstring）。顺序按 `TABLES` 的声明序，末尾两个是存储层自己的文件。
DATA_FILES = tuple(spec["file"] for spec in S.TABLES.values()) + ("counters.json", "events.jsonl")

#: 固定时间戳：不依赖当前时间，保证可复现。
TS = "2026-01-01T00:00:00+00:00"


# --------------------------------------------------------------------------- 工具


def read_data_bytes(store: Store) -> dict[str, bytes]:
    """读取所有数据文件的原始字节，用于事务前后逐字节比对。"""
    out: dict[str, bytes] = {}
    for name in DATA_FILES:
        p = store.data / name
        out[name] = p.read_bytes() if p.exists() else b"<absent>"
    return out


def write_library_file(store: Store, rel: str, text: str) -> Path:
    """在 library/ 下写一个素材文件，返回其绝对路径。"""
    p = store.library / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def entry_name(name: str, text: str = "", *, lit_id: str = "000000") -> str:
    """一条文献在 `library/` 下的相对名：`<文献号>/<清洗过的名>`，只算不写。

    现行规范是 2026-11-25 业主裁定（`<6位号>/<名>` 回归正确形态）：
    `locallib.library_landing_name(名, 文献号)` 是唯一实现，夹具不另拼一份。
    `text` 形参只为老调用点保留（它们按"名字由字节决定"的旧口径传正文）；落点名
    现在由文献号决定，内容不再参与命名。缺省号 `000000` 是 6 位新号。
    """
    return _LL.library_landing_name(name, lit_id)


def land_entry(store: Store, text: str, *, name: str = "a.txt",
               lit_id: str = "000000") -> str:
    """把正文按现行落点写进 `library/`，返回相对名（`<文献号>/<名>`）。

    夹具的行上号若与 `lit_id` 不同（老判据里常有 4 位号），形状仍然是合法的
    （`store.library_path` 只看首段是不是 2–6 位数字）；要不要钉"目录名 == 行上号"
    是另一条轴，本夹具不替它做主。
    """
    landing = entry_name(name, text, lit_id=lit_id)
    write_library_file(store, landing, text)
    return landing


def write_paper(store: Store, body: str | None = None, *, name: str = "main.tex") -> Path:
    """在 `<工作区>/out/package/` 下落一份论文正文（H 的审校对象）。

    业主 2026-10-24 裁定之后，H 审的是论文正文（`out/package/main.tex`，退到
    `main.pdf` 的文本层），`documents` 那一行只是它的登记行。所以"要调
    `AgentH.review` / `review.review_document`"的夹具必须先把正文写下来：
    一个没有正文的工作区，H 给出的正确结论是"没有可审的论文"（`checked=False` +
    `verdict="unreviewable"`，不落发现、不动状态）—— 那是正确行为，但不是这些用例
    想测的东西。落点与真实路径同源（`papercompile.package_dir`），不另写一份路径。

    `body` 缺省给一份最小但合法形状的 tex（有导言区、有正文、以换行结尾）。
    """
    from agentflow import papercompile as PC

    text = body if body is not None else (
        "\\documentclass{article}\n"
        "\\begin{document}\n"
        "\\section{摘要}\n"
        "这一份是最小论文正文（夹具）。\n"
        "\\end{document}\n"
    )
    p = PC.package_dir(store.root) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    # 按字节写：`write_text` 在 Windows 上会把 "\n" 翻成 "\r\n"，而这一份正文的
    # sha256 / 行数都是判据（`D-44`：sha 是盘上那份文件的字节摘要）—— 夹具自己
    # 先把字节定死，判据才不用为平台让路。
    p.write_bytes(text.encode("utf-8"))
    return p


def seed_writing_material(store: Store, *, manuscript: str = "manuscripts/F/f-proof-000000.md",
                          sha: str = "d" * 64) -> Path:
    """给成文门铺一份"签"（夹具用；2026-11-17 DOCGATE1）。

    判据：零签且零有效地基 ⇒ `doc.build_document` 受控拒（`kind="no_evidence_chain"`，
    见 `tests/test_build_document_needs_sign_or_base.py` 的 a 格）。那些不测成文门的用例
    （引用核对 / 渲染 / 覆盖率读数…）此前在空台账上就能写稿 —— 那是判据的漏洞，不是
    它们的装置。这里只补"料"，用例的断言一个字都不改。

    为什么补签而不补一条命题：补命题会改 `statements` 的读数，而好几个用例断言的正是
    那些读数（含"一行都没有"）。签只落在 `out/vsigns/`，台账一行都不加。

    为什么手写 JSON 而不走 `vsigns.issue`：`issue` 现在要求先有可复算的台账票
    （`sign_counting.count_ledger_file`），那会把三行 `verifications` 塞进夹具。本函数
    只造"签文件在"这个前置条件（成文门读的就是 `vsigns.signed_table` 的条目数），签的
    可复算性由 `tests/test_the_signed_table_*` 那一族自己测。
    """
    d = Path(store.root) / "out" / "vsigns"
    d.mkdir(parents=True, exist_ok=True)
    doc = {"schema": "vsign/1", "artifact_sha": sha, "artifact_path": manuscript,
           "statement_id": "", "at": "2026-11-17T19:43:40+08:00", "verdict": "成立",
           "streak": 3, "need": 3, "ledger": "", "written_by": "secretary:F"}
    path = d / f"{sha}.json"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return path


def sync_counters(store: Store) -> None:
    """把 counters.json 对齐到"max(已用 4 位 ID) + 1"。

    verify 会检查 counters 与表内已用 ID 的一致性；测试里手工插行必须同步它，否则会引入与"本次要
    验证的不变量"无关的 ``counter_behind`` 噪音。

    覆盖范围由 `S.ID_COUNTERS` 反查，不在这里另写一张 (kind, table) 表：原先这里写死 3 个 kind
    （lit/concept/relation），于是新增 `experiment` / `plan` / `doc` / `dep` / `finding` 五类之后，用本
    函数同步过的库仍报 counter_behind，而报错内容与测试真正想验证的东西无关，纯属噪音。这正是
    "跨模块约定必须只有一处定义"（FC-03）在测试代码里的形态：测试代码也是代码，写死第二份名单同样
    会漂移。S1r 并表之后 `concept` 这一档随表退役（`ID_COUNTERS` 里已经没有它）⇒ 本函数自动不再写
    那一格，调用方一个字都不用改（这正是"反查"的用处）。"""
    counters: dict[str, int] = {}
    for kind, field in S.ID_COUNTERS.items():
        table = next((t for t, spec in S.TABLES.items() if spec["id_field"] == field), None)
        if table is None:
            continue
        ids = [int(r[field]) for r in store.rows(table) if field in r]
        counters[kind] = (max(ids) + 1) if ids else 0
    (store.data / "counters.json").write_text(
        json.dumps(
            {"schema_version": S.SCHEMA_VERSION, "counters": counters},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


# --------------------------------------------------------------------------- 构造行


def sign_for_the_gate(root, *, statement_id: str, proof_text: str,
                       proof_no: int = 1, times: int | None = None,
                       store=None, manuscript: str = "") -> int:
    """把一条命题的第 3 位签住（夹具用）：连续几次干净的「成立」，返回签了几行。

    为什么夹具需要它（2026-11-01，业主裁定「每个命题和证明的产出最终必须以V签收尾，
    拿不到V签就得一直改，或者放弃原命题」）：收工门多了一格拦门读数
    `statements_unsigned` —— 一条在册、有证明、却没有 V 签的命题会让 `machine_pass`
    变假。凡是断言"门是绿的"的夹具都必须先把这一格造绿；这不是放宽断言，而是把
    "绿"造全（原来那些断言一个字都不改）。

    2026-11-02 准入闸默认 strict 之后它还有第二个用处：「已在册的命题」再交证明时，
    这一份正文必须先有签（`register_statement._unsigned_proof_gate`）。`proof_no`
    指"签的是第几份"（缺省 1 = canonical）：多证明的夹具按份签，不许借光。

    走真写口 `verifications.record_verification`：第 3 位要连续
    `verifications.SIGN_STREAK_NEED` 次「成立」才翻，所以缺省就写那么多次。
    秘书轴写 `clean`（不写就按"没判过"计入；写上更接近真机）。

    ## `store` 那一格（2026-11-03）
    不给 `store` 时只追加台账（`record_verification` 的老行为）：位不翻、签文件也不发。
    而"换正文要打 `optimized=true`"这条判据要的是真签（`reviewed_by_proof` /
    `reviewed_sha_by_proof` 都落），所以需要那两格的夹具必须把 `store` 传进来 ——
    否则造出来的是"审过几次、没有签"，而用例说的却是「这一份签过了」。

    ## 2026-11-10（D268 批 2）："够票"不再等于"已签"
    批 2 起「签」只认可复算的凭据（`out/vsigns/<正文 sha>.json`，`vsigns.sign_reading`
    的 `state` 才是判据）；`record_verification` 落的三行只是台账票数。而票数这一格在
    两种真实形态上不会顺手发签：

    - 行上还没有这一份正文（`body_gate=missing_body`，例如"先落一行空命题、再按份签"），
    - 签的是新正文而盘上还是旧正文（`body_gate=sha_mismatch`，改稿那一档）。

    这两档的签本来就该"先颁发、等 B 把正文写进命题行之后按 sha 认领"（实现里
    `_vsigns_write_after_flip` 的注释是这么写的），但 `signs_bit3` 在缺正文时会提前
    return ⇒ 签文件根本没写。于是旧夹具造出来的是 `unissued`（够票、没有签文件），
    而用例说的是「这一份签过了」—— 调用方的 `_unsigned_proof_gate` 会照新口径拒。

    所以"签满"这一档在台账票数之外再补一份真凭据：三票同源 + `vsigns.issue`
    （`tests/_credential_fixture.issue_credential`，批 2 那一份公共夹具，不新造第二套）。
    签的正文取 `strip("\n")` 之后的那一段：`vsigns.sign_reading` 对"一段正文"按
    `manuscript_proof_body` 归一（首尾空行不算正文差异），签只认那一把尺。
    这不是放宽：凭据是改前就"应该"有的那一份（注释里承诺的"签照旧颁发"），现在让夹具
    真的把它造出来；`times < need`（一票 / 两票）这一档一个字不变 —— 那正是"还没签"。
    """
    # 2026-12-06：签记的那份载体稿必须真的在盘上（收录时框架会把正文写进它）。
    # 签记的载体可能是"第一个 B 稿号"（`f-proof-000000.md`）：也给它落一份，
    # 因为真机里那份稿本来就该在盘上（2026-12-06 夹具随动）。
    # 只在"这份稿确实是这一行的"时才落：给别条命题的稿当签载体是判据故意造的现场
    # （认签要看路径），不许被夹具补出来（2026-12-06）。
    _own = False
    if manuscript and store is not None and str(statement_id or ""):
        try:
            for _row in store.rows("statements"):
                if str(_row.get("stmt_id") or "") != str(statement_id):
                    continue
                _mss = _row.get("manuscripts") or {}
                _vals = [str(v) for v in (_mss.values() if isinstance(_mss, dict) else [])]
                # 行上还没有任何稿记录（新建命题那一档）=> 没有可冲突的对象，允许落；
                # 行上已有自己的稿、而这次点名的是别的稿 => 那是判据故意造的现场，不许补。
                _rel_now = str(manuscript).replace("\\", "/")
                # B 自己的改写稿（`manuscripts/B/b-proof-<这条命题的号>.md`）也算"这一行的稿"：
                # 那是收方将要落的载体，不是别条命题的稿。
                _own = ((not [v for v in _vals if v]) or (_rel_now in _vals)
                        or _rel_now == f"manuscripts/B/b-proof-{statement_id}.md")
        except Exception:  # noqa: BLE001
            _own = False
    # 落盘集：调用方点名的（且属于这一行）那一份，或它没点名时"本函数自己会记"的默认那一份
    _default_rel = f"manuscripts/F/f-proof-{statement_id}.md" if str(statement_id or "") else ""
    _seed_rels = ([str(manuscript).replace("\\", "/")] if (manuscript and _own)
                  else ([] if manuscript else ([_default_rel] if _default_rel else [])))
    for _rel in _seed_rels:
        _mp = Path(str(root)) / _rel
        try:
            if not _mp.is_file():
                _mp.parent.mkdir(parents=True, exist_ok=True)
                _mp.write_text(
                    "# 证明手稿（夹具）\n\n"
                    "- 依赖面洗稿：已洗=true；执行者=secretary-F；补节=empty_by_secretary\n\n"
                    "## 命题\n\n夹具命题。\n\n"
                    f"## 证明\n\n{proof_text}\n\n"
                    "## 依赖\n\n| 引用 | 命题号 | 用在哪一步 |\n|---|---|---|\n",
                    encoding="utf-8")
        except OSError:
            pass
    from agentflow import verifications as VR

    need = int(times if times is not None else VR.SIGN_STREAK_NEED)
    # 2026-11-04（甲）：正路那一签审的是手稿。夹具默认把它记在
    # `manuscripts/F/f-proof-<号>.md` 上 —— 不写这一格，新正文闸会把它读成"内联签"。
    rel = str(manuscript or f"manuscripts/F/f-proof-{statement_id}.md")
    for _ in range(need):
        VR.record_verification(
            str(root), statement_id=str(statement_id), proof_text=str(proof_text),
            verdict={"verdict": "成立"},
            secretary_judge={"axis": "clean", "checked": True,
                             "reason": "夹具：把第 3 位签住"},
            proof_no=int(proof_no), store=store, manuscript=rel)
    if store is not None and need >= int(VR.SIGN_STREAK_NEED):
        from agentflow import vsigns as VS

        body = str(proof_text).strip("\n")
        reading = VS.sign_reading(str(root), statement_id=str(statement_id),
                                  proof_text=body, proof_no=int(proof_no))
        if str(reading.get("state") or "") != "signed":
            from _credential_fixture import issue_credential

            issue_credential(root, proof_text=body,
                             statement_id=str(statement_id),
                             manuscript=rel, proof_no=int(proof_no))
    return need


class CleanVerdictSecretary:
    """p247 的测试替身：V 的秘书给指定轴（缺省 clean）、三转即签发（不调真模型）。

    为什么放在 conftest：`test_longrun_offline_multiround` / `test_verified_theorem_*`
    这类端到端夹具只关心"签落没落"，不应该各自再抄一份秘书替身。
    """

    def __init__(self, axis: str = "clean", store=None) -> None:
        self.axis = axis
        self._real = None
        if store is not None:
            from agentflow import secretary as SEC

            self._real = SEC.Secretary("V", root=store.root, store=store,
                                       seam=None, enable_model=False)

    @property
    def actor_label(self):
        return self._real.actor_label if self._real is not None else ""

    def land_unregistered_sign(self, envelope):
        if self._real is None:
            return {"landed": False, "state": "refused", "code": "no_landing_method",
                    "reason": "夹具：没有真实秘书", "manuscript_write": {},
                    "ledger_bit": "not_attempted"}
        return self._real.land_unregistered_sign(envelope)

    def judge_v_reply(self, *, defect_step=None, **_kw):
        bad = self.axis == "fault"
        return {"checked": True, "axis": self.axis,
                "decision": "有缺陷要指出" if bad else "没问题",
                "reason": "夹具：秘书判 " + self.axis, "basis": ["夹具"],
                "defect_step": (defect_step if isinstance(defect_step, int) else 2)
                if bad else None}

    def wash_v_reply(self, **_kw):
        return {"checked": True, "washed": True, "text": "（夹具：无需洗稿）",
                "findings": [], "dropped": [], "refused": ""}

    def decide_sign_issuance(self, *, within_call=None, **_kw):
        from agentflow import verifications as VR

        ok = (self.axis == "clean" and within_call is not None
              and int(within_call) >= int(VR.SIGN_STREAK_NEED))
        return {"checked": True, "issue": ok, "issued": False,
                "decision": "签发" if ok else "不签发",
                "streak": int(within_call or 0), "projected": int(within_call or 0),
                "need": int(VR.SIGN_STREAK_NEED), "streak_ok": ok,
                "reason": "夹具：够就签发", "basis": ["夹具"]}


class FormOkSecretary:
    """`AgentE` 形态闸的测试替身：判"合格"，其余一概不碰（业主 2026-11-07 第二刀）。

    为什么要有它：E 的数值证明路线在落库之前过一道形态闸（判据本体是
    `Secretary.judge_proposition_form`）。本仓大量用例测的是数值证明链路本身
    （②③ 落盘 / V 的签 / 入库闸 / 收工读数），而那些用例的工作区里没有配模型 key ——
    真秘书派生出来没有判断面，闸会 fail-closed 把整条链路拒掉。那些用例钉这个替身，
    表示"形态这一关已经过了"；闸本身（含没判成 / 判不过 / 反真空）由
    `tests/test_e_side_proposition_form_gate.py` 用真的 `Secretary` + 假模型缝覆盖。

    用法：`e = e_form_gate_ok(AgentE(store, ...))`，或构造之后
    `e.e_secretary = FormOkSecretary()`（`AgentE.e_secretary` 是注入点）。
    """

    role = "E"

    def judge_proposition_form(self, **_kw):
        return {"checked": True, "well_formed": True,
                "conditions": "夹具：设…", "conclusion": "夹具：则…",
                "problems": [], "decision": "夹具：形态合规",
                "refused": "", "reason": "夹具：形态合规", "cached": False}


def e_form_gate_ok(agent):
    """给一个 `AgentE` 钉上"形态合格"的秘书替身（返回同一个 agent，便于链式写法）。"""
    agent.e_secretary = FormOkSecretary()
    return agent


def b_form_gate_ok(agent):
    """给一个 `AgentB` 钉上"形态合格"的那一问（其余写口仍走真秘书）。

    与 :func:`e_form_gate_ok` 同一条取舍：B 的按稿收录现在也会问一次命题形态闸
    （`_manuscript_form_refusal`），判据本体与 F / E 是同一个
    `Secretary.judge_proposition_form`。大量用例测的是收录链路本身（路径号 / 依赖面 /
    逐路径记录 / 提交记号），而夹具的 `## 命题` 本来都是规范陈述 —— 钉这一格表示
    "形态这一关已经过了"；闸本身（判不过 / 没判成 / 反真空）由
    `tests/test_b_proposition_form_refusal_says_the_fix.py` 用真秘书 + 假模型缝覆盖。

    为什么不像 E 那样整个换掉秘书：B 的收录要真的读稿（`Secretary.extract_manuscript`）
    与真的写台账（`Secretary.record_statement`），所以这里只替换判定那一问，别的照旧。

    为什么把秘书派生推迟到第一次用（而不是在这里就造一个）：同一批用例会先把
    `LlmSeam.for_secretary` 换成替身再收录（`_same_statement_stub.wire_for_secretary`）；
    此刻就把秘书钉下来的话，本模块造出来的那一名没有缝，同一命题检索会跟着"没判成"。
    """
    real = agent._statement_secretary
    if getattr(real, "b_form_gate_ok", False):   # 已经包过一层
        return agent

    form_ok = {"checked": True, "well_formed": True,
               "conditions": "夹具：设…", "conclusion": "夹具：则…",
               "problems": [], "decision": "夹具：形态合规",
               "refused": "", "reason": "夹具：形态合规", "cached": False}

    def _judge(**_kw):
        return dict(form_ok)

    def _secretary():
        sec = real()
        if sec is not None and "judge_proposition_form" not in getattr(sec, "__dict__", {}):
            sec.judge_proposition_form = _judge
        return sec

    _secretary.b_form_gate_ok = True             # type: ignore[attr-defined]
    agent._statement_secretary = _secretary
    return agent


def seed_proposition_form_ok(root, statement_full, *, kind: str = "conjecture",
                             label: str = "", role: str = "E"):
    """在工作区里预置一条"形态判定合格"的读数（给只能经工具面构造 E 的用例）。

    为什么要这一手：`verify.run_experiment` 那条工具路径自己造 `AgentE`，测试注入不进
    秘书；而 `Secretary.judge_proposition_form` 先读
    `out/secretary/proposition_form.jsonl` 的缓存（`checked=True` 的行命中即不再问模型、
    也不需要缝）⇒ 预置一条"判过、合格"的行，等价于"这条命题此前已经过闸"。

    `role` 只影响台账那一行的"谁判的"（2026-11-08：B 的普通数值通道也读同一份缓存）。
    """
    from agentflow import secretary as SEC

    return SEC.append_proposition_form(
        root, statement_full=str(statement_full), checked=True, well_formed=True,
        conditions="夹具：设…", conclusion="夹具：则…", problems=[],
        decision="夹具：形态合规", refused="", reason="夹具：形态合规（预置）",
        label=str(label), kind=str(kind), stmt_id="", role=str(role), task_id="")


def sign_before_registration(root, *, proof_text: str,
                             times: int | None = None,
                             object_path: str | None = None) -> dict:
    """「命题还没在册」时 V 审的那一签：先落 pending 台账，登记时按正文 sha 认领。

    为什么夹具需要它（2026-11-02 准入闸默认 strict）：新建命题时 `stmt_id` 还没发，
    `register_statement._unsigned_proof_gate` 的在册台账那一路读不到号（`unsigned`），
    而这一份正文要进台账就必须有一份覆盖它的签。合法的两条路里，文献侧占位签
    （`external_lit` + 文献编号）只属于引用命题；自产命题走的正是「先签后登记」——
    V 在命题还没在册时审过、落在 `verifications/pending/<正文 sha>.jsonl`，
    B 登记时按 sha 认领（`vsigns.bits_after_sign` 的 pending 那一档）。

    这不是"绕过闸"的开关：它写的是真的 pending 台账（走 `record_pending_sign`），
    认领与否由正文 sha 决定 —— 改一个字就认不到。

    ## `times`（2026-11-11，p284）：票数现在也数

    改前 pending 这一档"不看连续次数"（认领只够过准入闸、不抬 kind），所以 `times`
    只是与 :func:`sign_for_the_gate` 同形的占位。p283 起已认领的 pending 签会被当作
    升档依据，`verifications._gap_from_pending` 于是要求满 `SIGN_STREAK_NEED` 票、
    同一份正文 sha —— 夹具要造"够升档的先签"就必须真落够票数。缺省仍落 1 行
    （旧调用点的盘上形状一个字不变）；要造"签满"的现场传
    `times=VR.SIGN_STREAK_NEED`。返回最后那一行（`record_pending_sign` 的返回值）。

    ## `object_path`（2026-12-09）

    认签的唯一键是（稿相对路径, 正文 sha）—— 2026-12-09 起写位在写之前核这一对
    （`vsigns.sign_manuscript_matches`）。所以"V 审的是哪一份稿"必须与这一笔要登记的
    那一份是同一个路径：默认的 `f-proof-999999.md` 是"另一份稿"，只有正文 sha
    相同 —— 那一档现在按 `signed_other_copy` 处置（不认）。要造"先签后登记"的正常
    现场，调用方要把这一笔要登记的那份稿的路径传进来（`object_path`）。
    """
    from agentflow import verifications as VR

    # 2026-11-04（业主裁定 ⑥-2）：正常夹具必须落一份真手稿文件（"不落盘也能签"只许
    # 以 `sign_before_registration_legacy` 的形式存在）。
    #
    # 2026-12-09：认签的键是（稿路径, 正文 sha），写位在写之前核这一对 ⇒ "V 审的是哪
    # 一份稿"必须就是这一笔要登记的那一份。缺省值因此不能再是"另一份稿"
    # （`f-proof-999999.md`）、而要落在按号命名的规范稿上；需要别的路径的调用方
    # 用 `object_path` 点名。
    rel = str(object_path or "manuscripts/F/f-proof-000000.md")
    target = Path(str(root)) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        # 调用方点名的那一份已经落好了（它自己写的那份才是"这一笔要登记的稿"）——
        # 不拿夹具正文把它盖掉（盖掉之后签块没了、正文也可能不是那一份）。
        target.write_text(
            "# F 的证明手稿（夹具，pending）\n\n"
            "- 依赖面洗稿：已洗=true；执行者=secretary:F\n\n"
            "## 命题\n\n（夹具：这一份审的是证明正文）\n\n"
            f"## 证明\n\n{proof_text}\n\n"
            "## 依赖\n\n| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 | 路径号（第几条证明） |\n"
            "|---|---|---|---|\n\n（这一份证明没有引用任何在册命题 —— 空表就是声明。）\n",
            encoding="utf-8")
    need = int(times if times is not None else 1)
    out: dict = {}
    for _ in range(max(1, need)):
        out = VR.record_pending_sign(
            str(root), proof_text=str(proof_text),
            verdict={"verdict": "成立", "findings": []},
            object_path=rel,
            #: p247：轴只由秘书给；夹具给 clean（不是由 `verdict` 字面推）。
            secretary_judge={"checked": True, "axis": "clean",
                             "decision": "没问题", "reason": "夹具：clean"}, manuscript="", legacy_inline=True)
    return out


def sign_before_registration_legacy(root, *, proof_text: str,
                                    times: int | None = None) -> dict:
    """历史形态的 pending 签（没有载体文件）。只给"要读旧 pending 行"的用例显式使用。

    正常夹具一律走 :func:`sign_before_registration`（必须有一份稿）。名字里带
    `legacy` 是为了让"这是一条历史形态、不是正路"在调用点就看得见。
    """
    from agentflow import verifications as VR

    out = VR.record_pending_sign(
        str(root), proof_text=str(proof_text),
        verdict={"verdict": "成立", "findings": []},
        object_path="manuscripts/F/f-proof-000000.md",
        secretary_judge={"checked": True, "axis": "clean",
                         "decision": "没问题", "reason": "夹具：clean"}, manuscript="", legacy_inline=True)
    _ = times
    return out


def seed_statement_row(store, *, proof_text: str = "", statement_full: str = "",
                       statement_text: str = "", kind: str = "conjecture",
                       label: str = "", origin: str = "own_result",
                       quote_verified=None,
                       quote_reason: str = "夹具：直接铺行（历史形态：无 V 签）",
                       status: str = "active", stmt_id: str = "",
                       **extra) -> dict:
    """直接铺一行 `statements`（夹具用：造"无签成果"的历史形态）。

    为什么夹具需要这一格（2026-11-02 准入闸默认 strict）：闸把"没有签的证明正文"
    整笔拒在 B 的登记入口上 ⇒ 「经正路再也造不出"无签的证明"这个状态」。而
    `test_f_*` / `test_d37` / `r3_bits_producer` 这些判据测的正是"这个状态被读成
    什么"（未签 / 待签 / 不叫证明）—— 它们要的是一条已经躺在盘上的历史行
    （真机 3134 行 own_result 正是这么来的），不是一次登记。

    所以这一格绕开的是"怎么造现场"，不是判据：写出来的行与真机历史行同形
    （`bits={}`、没有台账、没有签），读侧照常按现算判它未签。用例的期望值一个字
    都不用改 —— 这正是迁 A 组要守的那条分工。
    """
    with store.tx("statements", actor="secretary-B") as tx:
        sid = str(stmt_id or tx.alloc_id(S.TABLES["statements"]["id_kind"]))
        row = {
            "stmt_id": sid, "origin": str(origin), "kind": str(kind),
            "label": str(label), "statement_text": str(statement_text or statement_full),
            "statement_full": str(statement_full), "proof_text": str(proof_text),
            "status": str(status), "created_at": S.now_iso(), "created_by": "secretary-B",
            "quote_verified": quote_verified, "quote_reason": str(quote_reason),
            "bits": {},
        }
        row.update(extra)
        tx.upsert("statements", row)
    return row


def reset_bit3_cache(store, statement_id: str, *, proof_no: int = 1) -> dict:
    """把某一号证明的"第 3 位已签"「缓存」退回假（夹具用：让 V 的现场连判跑得动）。

    为什么需要这一格（2026-11-02 准入闸 strict）：整条链"F 写稿 → D 携带 → B 登记
    → V 现场连判 3 转发签"在 strict 下断在 B 那一步 —— 证明正文要先有签才写得进去。
    夹具因此先用一份「真」签把 B 那一笔放行（`sign_before_registration` / 手稿签块），
    于是 `bits.reviewed` 已经是真；而 V 的 `verify_proof` 见到"位已签"就不再连判
    （`already_signed`，台账一行不落）。

    这一格把「读侧缓存」退回假：pending/台账里那一份签仍在（闸已经用过它），只是
    "位"这一格暂时不声称已签 —— 用例接着让 V 对同一份正文真判 3 转（真台账、真秘书
    判定），V 自己把位再翻回来。它不是绕过闸（闸在 B 那一步已经跑过，签是真的），
    也不是伪造结论（V 的三转与发签都要真跑）。

    只改 `bits.reviewed` 与逐份表里的 `reviewed_by_proof` 那一号；别的格不动。
    """
    from agentflow import evidencebits as _EB

    sid = str(statement_id or "")
    row = next((dict(r) for r in store.rows("statements")
                if str(r.get("stmt_id") or "") == sid), None)
    if row is None:
        raise AssertionError(f"reset_bit3_cache：盘上没有命题 {sid}")
    bits = dict(row.get("bits") or {})
    bits["reviewed"] = False
    ev = dict(bits.get("evidence") or {})
    by_proof = dict(ev.get(_EB.REVIEWED_BY_PROOF_KEY) or {})
    by_proof.pop(str(int(proof_no)), None)
    ev[_EB.REVIEWED_BY_PROOF_KEY] = by_proof
    bits["evidence"] = ev
    bits["grade"] = _EB.derive_grade(bits)
    with store.tx("statements", actor="test") as tx:
        tx.upsert("statements", dict(row, bits=bits))
    return bits


def sign_all_statements_for_the_gate(root, times: int | None = None) -> int:
    """把工作区里每条非概念命题都签住（夹具用），返回签了几条。

    与 :func:`sign_for_the_gate` 同一个口；这一条只是"哪些行要签"的省事写法（读盘上
    的 `statements`，概念行跳过 —— 概念不参与等级链、也没有可签的证明）。
    """
    from agentflow.store import Store

    store = Store(str(root))
    signed = 0
    for row in store.rows("statements"):
        if str(row.get("kind") or "") == "concept":
            continue
        sign_for_the_gate(root, statement_id=str(row.get("stmt_id") or ""),
                          proof_text=str(row.get("proof_text") or ""), times=times)
        signed += 1
    return signed


# --------------------------------------------------------------------------- 稿路径形态


def _row_manuscript_rel(row) -> str:
    """这一行自己记着的那份稿（逐路径记录优先，其次按稿身份拼规范名）。"""
    row = dict(row or {})
    mss = row.get("manuscripts") or {}
    vals = ([str(v) for v in mss.values()] if isinstance(mss, dict)
            else [str(v) for v in (mss or [])])
    for one in vals:
        if one.strip():
            return one.strip().replace("\\", "/")
    mid = str(row.get("manuscript_id") or "").strip()
    if not mid:
        return ""
    try:
        from agentflow import manuscriptids as _MID

        return str(_MID.canonical_rel(
            mid, family=str(row.get("manuscript_family") or "f-proof") or "f-proof"))
    except Exception:  # noqa: BLE001 —— 拼不出就用调用方的缺省
        return ""


def _same_by_proposition_key(store):
    """内联形态迁移用：没有模型缝时，同一性改回"命题键相同就并"的确定性兜底。

    2026-12-09：路径形态让 `_resolve_same_statement` 真的跑起来（内联形态改前不进
    这一问），而大量夹具并没有接模型缝 —— 让它们逐条去补一个模型替身，改的是夹具
    的前提而不是被测事实。这一格只服务"把内联内容换成路径"的那几笔：没有缝时按
    `propositionkey`（与 `record_statement` 的确定性兜底同一把尺）回答；有缝时原样
    走真秘书（不覆盖任何用例自己的替身）。
    """
    from agentflow import propositionkey as _PK
    from agentflow.secretary import PROPOSITION_KINDS

    def _resolve(*, full: str = "", label: str = "", kind: str = "",
                 task_id: str = "", **_kw) -> dict:
        key = _PK.proposition_key(str(full or ""))
        found = ""
        row: dict = {}
        if key:
            for one in store.rows("statements"):
                got = dict(one)
                if str(got.get("kind") or "") not in PROPOSITION_KINDS:
                    continue
                if str(got.get("status") or "active") != "active":
                    continue
                if _PK.proposition_key(str(got.get("statement_full") or "")) == key:
                    found = str(got.get("stmt_id") or "")
                    row = got
                    break
        return {
            "checked": True, "found": found, "_row": row, "refused": "",
            "why": ("夹具：命题键相同 ⇒ 并进在册那一条" if found
                    else "夹具：命题键不同 ⇒ 新建（没有模型缝时的确定性兜底）"),
            "adjudication": {
                "checked": True, "attempted": True,
                "verdict": _PK.STATE_SAME if found else _PK.STATE_DIFFERENT,
                "same_as": found, "canonical_name": "", "route": "",
                "condition": "", "conclusion": "",
                "basis": "夹具：命题键（与确定性兜底同一把尺）",
                "reason": "夹具：内联形态迁移的确定性同一性",
                "candidates": ([{"stmt_id": found}] if found else []),
            },
        }

    return _resolve


@pytest.fixture
def manuscript_path_form(monkeypatch):
    """把"把一份手稿内容当 `proof_manuscript` 递进来"的旧夹具改成"先落稿、交路径"。

    2026-12-09 业主口径的彻底版：登记必须给稿路径，带三节形状的手稿内容也一样。
    这一格只换"递进去的形态"，不改被测事实：

    - 内容原样写进 `manuscripts/F/f-proof-<号>.md`（在册命题按它自己的号；新建命题
      用 `000000`，与 `sign_before_registration` / `sign_for_the_gate` 记的载体同一份），
      调用方手里的正文 / 依赖段一个字不改；
    - 被拒时把这一趟新写的文件删掉（"受控拒一个字节都不写"这条判据不许被夹具破坏）。

    用法：在需要迁移的文件顶上挂
    `pytestmark = pytest.mark.usefixtures("manuscript_path_form")`。
    要测"内联形态被拒"的判据不要挂它。
    """
    from agentflow.agent_b.register_statement import _RegisterStatement
    from _proof_manuscript_fixture import write_manuscript_text

    real = _RegisterStatement._register_statement_impl

    def _converted(self, **kw):
        inline = str(kw.get("proof_manuscript") or "")
        if not (inline.strip() and "\n" in inline):
            return real(self, **kw)
        full = str(kw.get("statement_full") or "")
        if not full.strip():
            # 空命题那一档的拒信在入口更早处（`empty_statement_text`），不要把它
            # 变成"按稿收录"的另一条路。
            return real(self, **kw)
        sid = ""
        if full:
            try:
                sid = str((self._existing_statement_for(full) or {}).get("stmt_id") or "")
            except Exception:  # noqa: BLE001 —— 读不到就当"新建命题"那一档
                sid = ""
        rel = ""
        if full:
            try:
                _row = dict(self._existing_statement_for(full) or {})
            except Exception:  # noqa: BLE001
                _row = {}
            sid = str(_row.get("stmt_id") or "")
            rel = _row_manuscript_rel(_row)
        rel = rel or f"manuscripts/F/f-proof-{sid or '000000'}.md"
        target = Path(str(self.store.root)) / rel
        created = not target.exists()
        if created:
            write_manuscript_text(self.store.root, rel, inline)
        kw["proof_manuscript"] = rel
        # 没有模型缝时，同一性按命题键的确定性兜底（改前内联形态不进那一问，
        # 量到的就是这套兜底）；有缝则原样走真秘书，不覆盖用例自己的替身。
        _override = None
        try:
            _sec = self._statement_secretary()
        except Exception:  # noqa: BLE001
            _sec = None
        if _sec is None or getattr(_sec, "seam", None) is None:
            _override = _same_by_proposition_key(self.store)
        had_own = "_resolve_same_statement" in self.__dict__
        prev = self.__dict__.get("_resolve_same_statement")
        if _override is not None:
            self._resolve_same_statement = _override
        try:
            out = real(self, **kw)
        finally:
            if _override is not None:
                if had_own:
                    self._resolve_same_statement = prev
                else:
                    self.__dict__.pop("_resolve_same_statement", None)
        if created and not out.get("ok"):
            try:
                target.unlink()
            except OSError:
                pass
        return out

    monkeypatch.setattr(_RegisterStatement, "_register_statement_impl", _converted)
    return _converted


@pytest.fixture
def signed_v_handoffs(monkeypatch):
    """夹具前提：B 登记的那一份证明正文，V 已经签过（2026-11-02 准入闸 strict）。

    为什么做成这一格而不是在每个用例里手算正文：F / D / 秘书那几条路交给 B 的正文
    是「它们自己的写口拼出来的」（`agent_f._proof_outlet` 把 steps 拼成 "1. …（前提）"、
    秘书洗过之后正文又变过）。在用例里抄一遍拼法，等于把生产口径抄成第二份
    —— 那是这个仓库反复登记过的缺陷形态（"跨模块约定必须只有一处定义"）。

    所以这一格钉在「入口」上：`AgentB.register_statement` 被包一层，先把"这一笔
    即将写的那几份正文"用真写口签住（已在册 ⇒ `sign_for_the_gate` 落该命题台账；
    还没在册 ⇒ `sign_before_registration` 落 pending 台账），再原样调用真方法。

    这不是"绕过闸"：`_unsigned_proof_gate` 一个字都没动、照常判；签的正是
    "这一份正文"，改一个字就签不住（sha 不符）。它只是把新口径下的前提
    「V 已经签过这一份」在夹具里造出来 —— 用例原本假设的"无签也能入台账"
    在 strict 下不再成立，这正是本批迁移要修的那件事。

    不适用于"无签必须被拒"那一类判据（那些用例直接调 `register_statement`，
    别挂这个 fixture）。
    """
    from agentflow.agent_b import AgentB

    real = AgentB.register_statement

    def signed(self, **kw):
        # ---- 2026-11-08（D 只递指针）：指针形态的签名前提 ----------------
        #
        # D 现在只给 `proof_manuscript=<手稿相对路径>`：`statement_full` / `proof_text`
        # 不再随参数来（那是"把手稿内容抄进参数"）。夹具要签的仍然是这一份正文，
        # 所以按 B 同一处切法从稿里读出来（`## 命题` / `## 证明`）—— 只用于本夹具，
        # 不回写 `kw`：回写会把这一笔变成"正文登记"，指针形态就测不到了。
        _pointer_stmt = ""
        _pointer_text = ""
        _pointer_sid = ""
        _rel = str(kw.get("proof_manuscript") or "").strip().replace("\\", "/")
        if (not str(kw.get("statement_full") or "").strip() and _rel
                and "/" in _rel and _rel.endswith(".md")):
            from agentflow import depsection as _DS
            from agentflow import proofregistry as _PR

            try:
                _ms = (Path(str(self.store.root)) / _rel).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                _ms = ""
            if _ms:
                _head, _secs = _PR.split_sections(_ms)
                _pointer_stmt = next(
                    (str(_b).strip() for _n, _b in _secs if _n == "命题"), "")
                _pointer_text = _DS.proof_body(_ms).strip("\n")
                # 稿里没有命题号（业主 2026-11-13）⇒ 这里不再读稿头那一行；
                # "这一笔的目标行"只由调用方给的 `line_range.label`（`stmt:<号>`）回答。
        text = str(kw.get("proof_text") or "") or _pointer_text
        if not text.strip():
            for _item in list(kw.get("proofs") or []):
                _one = dict(_item) if hasattr(_item, "items") else {}
                try:
                    _no = int(_one.get("proof_no") or _one.get("no") or 1)
                except (TypeError, ValueError):
                    continue
                if _no == 1:
                    text = str(_one.get("text") or "")
                    if text:
                        break
        row = self._existing_statement_for(
            str(kw.get("statement_full") or "") or _pointer_stmt) or {}
        sid = str(row.get("stmt_id") or "")
        if not sid:
            # 指针形态：调用方给的 `stmt:<号>` 出处（`line_range.label`）就是这一笔的
            # 目标行（与 B 的 `_register_pointer_manuscript` 同一处判据）。稿头那一行
            # 已退役（业主 2026-11-13）⇒ 不再从稿里读命题号。
            _label = str((kw.get("line_range") or {}).get("label") or "")
            if _label.startswith("stmt:"):
                sid = _label.split(":", 1)[-1].strip()
        # 2026-12-09（业主口径的彻底版）：要写正文的这一笔必须带 `proof_manuscript`
        # 的路径 —— 连"带三节形状的手稿内容"也不算. 夹具替它落一份真稿、交路径
        # （见下面 `_inject_carrier`；内容与原先逐字相同，只换递进去的形态）。
        #
        # 只在"这一笔真的要写新正文 / 挂新证明 / 改证据档"时补：同一条正文原样再交
        # 一次是 duplicate（`test_duplicate_refusal…`）或"收方读稿登记"那一支
        # （`test_intake_actions` 的 bad_page_range 第二次、own_bare）—— 无条件补稿
        # 会把这些负控提前推进收稿分支，量不到它们本来要测的拒绝。
        # 五元位 / 新证明号也按同一口径判：new_texts 里任何一份在册没有 ⇒ 要载体。
        existing_texts = {str(row.get("proof_text") or "")}
        for _item in list(row.get("proofs") or []):
            existing_texts.add(str((dict(_item) if hasattr(_item, "items") else {}).get(
                "text") or ""))
        new_texts: list[str] = [text] if text.strip() else []
        for _item in list(kw.get("proofs") or []):
            _one = dict(_item) if hasattr(_item, "items") else {}
            _body = str(_one.get("text") or "")
            if _body.strip():
                new_texts.append(_body)
        wants_carrier = bool(new_texts) and (
            not sid
            or any(_body not in existing_texts for _body in new_texts)
            or (str(kw.get("evidence_kind") or "")
                and str(kw.get("evidence_kind") or "") != str(row.get("evidence_kind") or "")))

        def covered(body: str, no: int) -> bool:
            if not sid or not body.strip():
                return False
            try:
                got = self._signature_covers(self.store, stmt_id=sid,
                                             proof_no=no, text=body)
            except Exception:  # noqa: BLE001 —— 读不出来就照原样补签（补签不会撒谎）
                return False
            return bool(got.get("signed"))

        _pending_manuscripts: list[Path] = []
        #: 这一趟夹具替调用方落的那份稿（工作区相对路径；没有替它落稿时是空串）。
        _injected_rel = ""
        #: 这一笔的 `proof_manuscript` 原本是"一份手稿内容"（迁移后改交路径）。
        _inline_converted = False

        def _carrier_holding_the_body(body: str) -> str:
            """盘上哪一份真稿的 `## 证明` 就是这一段正文（找不到 ⇒ 空串）。

            认签的唯一键是（稿路径, 正文 sha）：签要落在「真的装着这段正文的那一份稿」
            上。F 的稿按自己的稿号命名（`manuscripts/F/f-proof-<稿号>.md`），稿号与命题号
            无关 —— 于是"新建命题"这一档不能拿一个固定名字当载体，只能回盘上找。
            找不到（这一份正文还没落过稿）才由 `sign_before_registration` 落缺省那一份。

            2026-12-09 修：`body` 是调用方手里那段裸正文（没有 `## 证明` 节），
            `manuscript_proof_body(body)` 对它返回空串；改前拿空串的 sha 去比，
            永远找不到载体 ⇒ 前提签落回了缺省的 `f-proof-000000.md`（同一段正文的另一份
            副本）。现在两侧同一把尺：目标侧取"这一节，没有就整段"，候选侧取稿里的那一节
            （与 `secretary_evidence.write_text_into_carrier` 同一个写法）。
            """
            try:
                from agentflow import vsigns as _VS

                _want_body = (_VS.manuscript_proof_body(str(body))
                              or str(body).strip("\n"))
                want = _VS._sign_sha(_want_body)
            except Exception:  # noqa: BLE001 —— 找不出 sha 就不猜，走缺省载体
                return ""
            root = Path(str(self.store.root))
            base = root / "manuscripts"
            if not base.is_dir():
                return ""
            try:
                cands = sorted(base.glob("*/*-proof-*.md"))
            except OSError:
                return ""
            for one in cands:
                try:
                    text = one.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                try:
                    got = _VS._sign_sha(_VS.manuscript_proof_body(text))
                except Exception:  # noqa: BLE001
                    continue
                if got == want:
                    return one.relative_to(root).as_posix()
            return ""

        def _inject_exact(text: str, preferred_rel: str = "") -> str:
            """把一份现成的手稿内容原样落成文件，返回路径（迁移显式内联用）。

            与 `_inject_carrier` 的区别：这里一个字都不改（不补 `## 依赖` 节、
            不重写稿头）—— 被测的就是那份内容的形状（例如"缺依赖段"的负控）。
            """
            from _proof_manuscript_fixture import write_manuscript_text

            root = Path(str(self.store.root))
            base = root / "manuscripts"
            if base.is_dir():
                for one in sorted(base.glob("*/*.md")):
                    try:
                        if one.read_text(encoding="utf-8") == text:
                            return one.relative_to(root).as_posix()
                    except (OSError, UnicodeDecodeError):
                        continue
            preferred = str(preferred_rel or "").strip().replace("\\", "/")
            if preferred and not (root / preferred).exists():
                write_manuscript_text(self.store.root, preferred, text)
                _pending_manuscripts.append(root / preferred)
                return preferred
            from hashlib import sha256

            key = sha256(str(text or "").encode("utf-8")).hexdigest()
            from agentflow import depsection as _DS  # noqa: F401 —— 保持与上面同一套导入

            n = int(key[:8], 16) % 900000 + 100000
            rel = f"manuscripts/F/f-proof-{n:06d}.md"
            while (root / rel).exists():
                n = 100000 + (n + 1 - 100000) % 900000
                rel = f"manuscripts/F/f-proof-{n:06d}.md"
            write_manuscript_text(self.store.root, rel, text)
            _pending_manuscripts.append(root / rel)
            return rel

        def _inject_carrier(body: str, proposition: str, preferred_rel: str = "") -> str:
            """把"这一笔要写的正文"落成一份真稿，返回它的工作区相对路径。

            2026-12-09 业主口径的彻底版：登记必须给稿路径 —— 连"带三节形状的手稿
            内容"也不再当 `proof_manuscript` 递进去。夹具因此不能再把内容直接塞进
            参数，而要"先落一份稿、再交路径"：内容与原先逐字相同，只换递进去的形态。

            盘上已经有一份装着这段正文的稿时，交那一份（不另写副本）；调用方点名的
            `preferred_rel`（通常就是签名夹具记的那份载体）空着就写它，否则按正文 sha
            命名的临时稿，调用返回后由 `_pending_manuscripts` 清掉。
            """
            named = _carrier_holding_the_body(body)
            if named:
                return named
            from hashlib import sha256

            from agentflow import depsection as _DS
            from _proof_manuscript_fixture import write_manuscript_text

            preferred = str(preferred_rel or "").strip().replace("\\", "/")
            if preferred:
                path = Path(str(self.store.root)) / preferred
                if not path.exists():
                    content0 = (
                        "# F 的证明手稿（夹具）\n\n"
                        "- 依赖面洗稿：已洗=true；执行者=secretary:F\n\n"
                        f"## 命题\n\n{proposition}\n\n"
                        f"## 证明\n\n{body}\n\n"
                        + _DS.render_dependency_section([]))
                    write_manuscript_text(self.store.root, preferred, content0)
                    _pending_manuscripts.append(path)
                    return preferred
            key = sha256(str(body or "").encode("utf-8")).hexdigest()
            # 稿号必须认得出（`sign_carrier_reading` 只认按号命名的真稿）：
            # 拿正文 sha 折成一个六位号，撞上盘上已有的那份就往后挪。
            n = int(key[:8], 16) % 900000 + 100000
            rel = f"manuscripts/F/f-proof-{n:06d}.md"
            while (Path(str(self.store.root)) / rel).exists():
                n = 100000 + (n + 1 - 100000) % 900000
                rel = f"manuscripts/F/f-proof-{n:06d}.md"
            content = (
                "# F 的证明手稿（夹具）\n\n"
                "- 依赖面洗稿：已洗=true；执行者=secretary:F\n\n"
                f"## 命题\n\n{proposition}\n\n"
                f"## 证明\n\n{body}\n\n"
                + _DS.render_dependency_section([]))
            write_manuscript_text(self.store.root, rel, content)
            _pending_manuscripts.append(Path(str(self.store.root)) / rel)
            return rel

        def _pending_sign(body: str, times: int | None = None) -> None:
            """落一份 pending 签，并记下它写的那份稿（收尾要清）。

            `sign_before_registration` 的缺省载体是
            `manuscripts/F/f-proof-000000.md`（2026-12-09 起：认签的唯一键是
            （稿路径, 正文 sha），载体必须就是这一笔要登记的那一份，缺省值不能再是
            "另一份稿"的 999999）。盘上已经有装着这段正文的稿时，载体取那一份
            （`_carrier_holding_the_body`）—— 否则签会盖在一个名字对不上真稿的副本上，
            认领时按（路径, sha）当场对不上，第 3 位不写。

            同一份正文第二次递交时，B 的兜底读盘会按 `## 证明` 认出它、把这一笔读成
            "收方读稿登记"（`ok=True / received_manuscript=True`），于是 duplicate /
            页码那类负控量不到原本要测的拒绝。这一份稿只是签名时的载体，调用返回后
            就不该再留在工作区里冒充"这一笔带了稿"。

            2026-12-09 补：只清这一趟自己新建的那一份。`f-proof-000000.md` 同时是
            F 真稿可能用的名字（稿号 000000）—— 它本来就在盘上时，那是别人产出的稿，
            夹具一个字节都不许动（清掉它等于把被测现场的稿删了）。
            """
            named = _injected_rel or _carrier_holding_the_body(body)
            carrier = (Path(str(self.store.root)) / named if named
                       else Path(str(self.store.root)) / "manuscripts" / "F" / "f-proof-000000.md")
            created = not carrier.exists()
            if named:
                sign_before_registration(self.store.root, proof_text=body,
                                         object_path=named, times=times)
            else:
                sign_before_registration(self.store.root, proof_text=body,
                                         times=times)
            # 并进在册命题的那一档：三票之后还要真的颁发签文件（`sign_before_registration`
            # 只落 pending 台账；"够票但没有签文件"读成 `unissued`，不是已签）。
            from agentflow import verifications as _VRF2
            from agentflow import vsigns as _VSF2

            if times and int(times) >= int(_VRF2.SIGN_STREAK_NEED):
                # 用刚才那三行 pending 当"三票同源"的凭据（不再另写三行 `v-`）：
                # 合并那一档的台账形状是「前提签 1 行 + 后来按份签的 3 行」，
                # 多写一组会把它变成 6 行（判据量的是每份恰好三票）。
                _carrier = named or "manuscripts/F/f-proof-000000.md"
                _sha = _VSF2._sign_sha(str(body).strip("\n"))
                _prows, _pproblems = _VRF2.pending_rows(self.store.root)
                _passes = [
                    {"verification_id": str(r.get("verification_id") or ""),
                     "at": str(r.get("at") or ""), "proof_sha256": _sha}
                    for r in _prows
                    if str(r.get("proof_sha256") or "").lower() == _sha.lower()]
                if len(_passes) >= int(_VRF2.SIGN_STREAK_NEED):
                    _VSF2.issue(
                        self.store.root, artifact_sha=_sha, streak=3, need=3,
                        ledger=(f"verifications/pending/{_sha}.jsonl#"
                                f"{_passes[-1]['verification_id']}"),
                        statement_id="", proof_no=1, passes=_passes,
                        artifact_path=_carrier, by="secretary:B")
            if created:
                _pending_manuscripts.append(carrier)

        # 2026-12-09（业主口径的彻底版）：`proof_manuscript` 里塞的是一份手稿内容
        # （带 `## 证明` 那一节）也不再放行 —— 先落成一份真稿、改交路径。
        # 显式内联的调用点因此不用逐个改：夹具在入口处把"形态"换掉，内容与断言不动。
        def _canonical_proposition(full: str) -> str:
            """这一笔要并进/登记的那条命题的在册正文（空串 = 没有在册的那一条）。

            2026-12-09（迁移夹具）：新口径下 `## 命题` 是稿归属的内容证据
            （`_manuscript_is_own` 第五条）。改前内联形态不进那一问，夹具按调用方
            递来的"这一笔的写法"写 `## 命题` 就够了；换成交路径之后，第二种写法
            （同一命题的另一种表述）必须先归一到在册那一版的正文，否则整笔被
            `manuscript_owner_mismatch` 拒 —— 那不是被测的事实变了，是夹具还在造
            "另一种写法当另一种命题"的旧现场。这里只换稿里那一节，不改调用方递的
            `statement_full`（它仍是被判"是不是同一条"的对象）。
            """
            want = str(full or "").strip()
            if not want:
                return ""
            exact = str((row or {}).get("statement_full") or "").strip()
            if exact:
                return exact
            try:
                from agentflow import propositionkey as _PK
                from agentflow.secretary import PROPOSITION_KINDS as _PKS

                key = _PK.proposition_key(want)
                if not key:
                    return ""
                for _r in self.store.rows("statements"):
                    one = dict(_r)
                    if str(one.get("kind") or "") not in _PKS:
                        continue
                    if str(one.get("status") or "active") != "active":
                        continue
                    if _PK.proposition_key(str(one.get("statement_full") or "")) == key:
                        return str(one.get("statement_full") or "")
            except Exception:  # noqa: BLE001 —— 找不出在册那一版就不改稿
                return ""
            return ""

        _canon_prop = _canonical_proposition(
            str(kw.get("statement_full") or "") or str(row.get("statement_full") or ""))
        #: 这一笔会并进一条在册命题（稿的内容证据落在"另一种写法"上）⇒ 那一签要按
        #: 发签门槛签满：合并之后它是这一行的第 N 份证明，1 票只是 holding。
        from agentflow import verifications as _VRF

        _merge_sign_times = (int(_VRF.SIGN_STREAK_NEED) if _canon_prop else None)

        _inline = str(kw.get("proof_manuscript") or "")
        if (_inline.strip() and "\n" in _inline
                and str(kw.get("statement_full") or "").strip()):
            from agentflow import depsection as _DS

            _body = _DS.proof_body(_inline).strip("\n")
            if not text.strip():
                text = _body
            # 内容一个字都不改：写进去的就是调用方递进来的那一份（缺 `## 依赖`
            # 这一类"形状即被测事实"的现场也不许被夹具补全）。唯一的例外是
            # "这一份内容没有 `## 命题`、而这一笔并进了一条在册命题"：补上那一节
            # （在册正文），否则稿归属判据读不出"这是同一条的第二份稿"。
            if _canon_prop and "## 命题" not in _inline:
                _inline = ("# 证明手稿（夹具）\n\n## 命题\n\n" + _canon_prop
                           + "\n\n## 证明\n\n" + _inline)
            _preferred = (_row_manuscript_rel(row)
                          or (f"manuscripts/F/f-proof-{sid}.md" if sid else ""))
            _injected_rel = _inject_exact(_inline, _preferred)
            kw["proof_manuscript"] = _injected_rel
            _rel = _injected_rel
            _inline_converted = True
        if (wants_carrier and not str(kw.get("proof_manuscript") or "").strip()
                and str(kw.get("statement_full") or "").strip()):
            # 彻底版：交路径，不再把三节内容塞进 `proof_manuscript`。
            _mpref = (_row_manuscript_rel(row)
                      or (f"manuscripts/F/f-proof-{sid}.md" if sid else ""))
            _full_now = (str(kw.get("statement_full") or "")
                         or str(row.get("statement_full") or ""))
            _injected_rel = _inject_carrier(
                text, _canonical_proposition(_full_now) or _full_now, _mpref)
            kw["proof_manuscript"] = _injected_rel
            _rel = _injected_rel
            _inline_converted = True
        if text.strip() and not covered(text, 1):
            if sid:
                # ---- 2026-11-08（D 只递指针）：这一笔要换掉 canonical 正文 -------------
                #
                # 指针形态下 D 交来的是稿里那一份证明（不是把在册那一行原样再交一遍）。
                # 在册那一行的 `proof_text` 与它不同 ⇒ B 会走「换 canonical 正文」那条路，
                # 而那条路要求这一份新正文真的签过（`optimized` 的两格
                # `reviewed_by_proof` / `reviewed_sha_by_proof` 要落）—— 一票 `holding`
                # 不够。所以这一档按发签门槛签满，并把 `store` / `manuscript` 传进去
                # （与"换正文"的真实前提同一个形状）；非指针形态一个字不变。
                _replace_canonical = bool(_rel) and str(
                    row.get("proof_text") or "") != str(text)
                sign_for_the_gate(
                    self.store.root, statement_id=sid, proof_text=text,
                    manuscript=_rel or "",
                    **({"times": None, "store": self.store}
                       if _replace_canonical else {"times": 1}))
            else:
                _pending_sign(text, _merge_sign_times)
        for item in list(kw.get("proofs") or []):
            one = dict(item) if hasattr(item, "items") else {}
            body = str(one.get("text") or "")
            try:
                no = int(one.get("proof_no") or 1)
            except (TypeError, ValueError):
                # 负控（坏号 `"abc"` / 0）：这一份本来就该被 B 的参数校验拒掉，
                # 夹具不猜它想签哪一份 —— 不签，让那条判据照原样红/绿。
                continue
            if not body.strip():
                continue
            if sid:
                if not covered(body, no):
                    sign_for_the_gate(self.store.root, statement_id=sid, proof_text=body,
                                      proof_no=no)
            else:
                # 新建命题：这一份还没号可挂 ⇒ 先落 pending 那一签（`#p1` 的免签门
                # 走的正是它）；`#p2` 及以后靠下面那段"先落行、再按份签"。
                # 并进在册命题的那一档签满（合并后是第 N 份证明，1 票只是 holding）。
                _pending_sign(body, _merge_sign_times)
        # ---- 新命题一次交多份证明：先落一行"证明还空着"的命题，再按份签 ----
        #
        # 为什么这一档要特殊处理：准入闸的免签门只给 `#p1`（手稿签块 / pending 认领
        # 都只盖 canonical），`#p2` 及以后只能靠「在册台账」那一签
        # （`_signature_covers` 要一个有号的命题）。而新建命题时号还没发 ⇒
        # "一次交 #p1+#p2 且两份都有签"在结构上只能走两步：命题先行、签后落证明。
        # 这正是业主两阶段录入的真实次序（机械录入那一版先入册，洗过、签过再交正文）。
        #
        # 2026-11-03（87 的漏洞）：换正文那一笔要打 `optimized=true`，而那一格现在
        # 要求 `reviewed_by_proof` / `reviewed_sha_by_proof` 真的覆盖新正文。一票
        # （`holding`）不落这两格 ⇒ 这里的"已签"必须按发签门槛签满，否则夹具造出来的
        # 是"审过一票、没有签"，而用例要的是「两份各自签过再交正文」。
        # 只在这一笔「真的合法」时走这一档：`proofs` 里两份以上 / 有 `#p2` 及以后、
        # 号不重复、正文非空。负控（重号 / 空正文 / 坏号）不许先落一行 ——
        # 那些用例断言的就是"整笔不写"，夹具替它铺行会把那条判据造坏。
        _plist = [dict(p) for p in (kw.get("proofs") or []) if hasattr(p, "items")]
        _nos: list[int] = []
        _no_ok = True
        for _p in _plist:
            try:
                _nos.append(int((_p or {}).get("proof_no") or (_p or {}).get("no") or 1))
            except (TypeError, ValueError):
                _no_ok = False
        _valid_multi = (
            _no_ok
            and len(_plist) >= 2
            and all(str((p or {}).get("text") or "").strip() for p in _plist)
            and all(no >= 1 for no in _nos)
            and len(set(_nos)) == len(_nos)
        )
        if not sid and _valid_multi:
            from agentflow import schema as _S

            stub = {
                "stmt_id": "", "origin": str(kw.get("origin") or "own_result"),
                "kind": str(kw.get("kind") or "conjecture"),
                "label": str(kw.get("label") or ""),
                "statement_text": str(kw.get("statement_text") or ""),
                "statement_full": str(kw.get("statement_full") or "") or _pointer_stmt,
                "proof_text": "", "status": "active",
                "created_at": _S.now_iso(), "created_by": "secretary-B",
                "quote_verified": kw.get("quote_verified"),
                "quote_reason": str(kw.get("quote_reason") or ""),
                "bits": {},
            }
            with self.store.tx("statements", actor="secretary-B") as tx:
                sid = tx.alloc_id(_S.TABLES["statements"]["id_kind"])
                stub["stmt_id"] = sid
                tx.upsert("statements", stub)
            for item in list(kw.get("proofs") or []):
                one = dict(item) if hasattr(item, "items") else {}
                body = str(one.get("text") or "")
                if body.strip():
                    # 签满（不是一票）：见上面那一段 —— `optimized=true` 的判据要求
                    # `reviewed_by_proof` / `reviewed_sha_by_proof` 真的覆盖这一份正文。
                    # 传 `store` 才会发签文件（不给就只追加台账，位不翻）。
                    sign_for_the_gate(self.store.root, statement_id=sid,
                                      proof_text=body,
                                      proof_no=int(one.get("proof_no") or 1),
                                      store=self.store)
        _same_had = "_resolve_same_statement" in self.__dict__
        _same_prev = self.__dict__.get("_resolve_same_statement")
        _override = None
        if _inline_converted:
            try:
                _sec = self._statement_secretary()
            except Exception:  # noqa: BLE001
                _sec = None
            if _sec is None or getattr(_sec, "seam", None) is None:
                _override = _same_by_proposition_key(self.store)
        if _override is not None:
            self._resolve_same_statement = _override
        try:
            return real(self, **kw)
        finally:
            if _override is not None:
                if _same_had:
                    self._resolve_same_statement = _same_prev
                else:
                    self.__dict__.pop("_resolve_same_statement", None)
            for _path in _pending_manuscripts:
                try:
                    _path.unlink()
                except FileNotFoundError:
                    pass

    monkeypatch.setattr(AgentB, "register_statement", signed)


def add_request(
    store: Store,
    request_id: str,
    *,
    topic: str = "群论",
    mode: str = "broad",
    content_description: str = "",
    done: bool = False,
    result_lit_ids: list[str] | None = None,
    last_error: str | None = None,
    attempts: int = 0,
    claimed_by: str | None = None,
    lease_until: str | None = None,
    providers: list[str] | None = None,
) -> dict:
    """插入一条合法的 search_requests 行（自带校验，防止测试数据本身不合法）。

    `providers` 是"这一行点名的检索源"（空 = 按角色级接线查，与加这一格之前
    的行为一致）。它必须能在这里给出来：领取侧按行上的名字选源，
    而别的入队口（CLI `submit` / 别的角色的 gap 分支）写的也是同一种行。
    """
    row = S.SearchRequest(
        request_id=request_id,
        timestamp=TS,
        topic=topic,
        mode=mode,  # type: ignore[arg-type]
        content_description=content_description,
        done=done,
        result_lit_ids=list(result_lit_ids or []),
        last_error=last_error,
        attempts=attempts,
        claimed_by=claimed_by,
        lease_until=lease_until,
        providers=list(providers or []),
    )
    row.validate()
    with store.tx("search_requests", actor="test") as tx:
        tx.upsert("search_requests", row.to_dict())
    return row.to_dict()


def set_request_done(store: Store, request_id: str, done: bool) -> None:
    """把请求的 done 置回指定值（模拟"崩溃后重跑"或"重新入队"）。"""
    with store.tx("search_requests", actor="test") as tx:
        row = tx.find("search_requests", request_id=request_id)
        assert row is not None, f"请求 {request_id} 不存在"
        row["done"] = done
        row["claimed_by"] = None
        row["lease_until"] = None
        if not done and not row.get("result_lit_ids") and not row.get("last_error"):
            row["last_error"] = "requeued_for_test"
        tx.upsert("search_requests", row)


def add_literature(
    store: Store,
    lit_id: str,
    *,
    title: str = "T",
    type_code: str = "J",
    path: str | None = None,
    processed: bool = False,
    source_request_ids: list[str] | None = None,
    dedup_key: str = "",
    doi: str | None = None,
    year: int | None = None,
    download: dict | None = None,
    sync: bool = True,
) -> dict:
    """插入一条合法的 literature 行。"""
    row = S.Literature(
        lit_id=lit_id,
        title=title,
        type=type_code,
        summary="",
        path=path,
        processed=processed,
        source_request_ids=list(source_request_ids or []),
        dedup_key=dedup_key,
        doi=doi,
        year=year,
        added_at=TS,
        download=dict(download or {}),
    )
    row.validate()
    with store.tx("literature", actor="test") as tx:
        tx.upsert("literature", row.to_dict())
    if sync:
        sync_counters(store)
    return row.to_dict()


def add_concept(
    store: Store,
    concept_id: str,
    name: str,
    *,
    definition: str = "",
    related_concepts: list[str] | None = None,
    aliases: list[str] | None = None,
    sync: bool = True,
) -> dict:
    """插入一条合法的 concepts 行。"""
    row = S.Concept(
        concept_id=concept_id,
        name=name,
        definition=definition,
        related_concepts=list(related_concepts or []),
        normalized_name=name,
        aliases=list(aliases or []),
        created_at=TS,
        updated_at=TS,
    )
    row.validate()
    _data = row.to_dict()
    # 夹具是"生产写侧"的替身，所以它走过渡层的入口（`upsert_legacy_shaped`）：
    # 老表还在（并表过渡期）⇒ 老表照旧写全 + 同一笔事务里同步一份新标准（两处同号）；
    # 老表已退役（S1r 落刀之后）⇒ 只写新标准。一处判断，夹具在落刀前后一个字都不用改。
    # 只写老表的话，测试世界里的概念永远只活在老表那一侧，于是所有"读侧走合成视图"
    # 的判据在夹具里都只测了一半。
    with store.tx(*_CR.tables_for_concept_write(), actor="test") as tx:
        _CR.upsert_legacy_shaped(tx, _data, actor="test")
    if sync:
        sync_counters(store)
    return _data


def add_relation(
    store: Store,
    relation_id: str,
    concept_ids: list[str],
    lit_id: str,
    *,
    quote: str = "",
    description: str | None = None,
    status: str = "active",
    page_range: tuple[int, int] = (1, 1),
    group_key: str | None = None,
    quote_verified: bool | None = None,
    duplicate_of: str | None = None,
    sync: bool = True,
) -> dict:
    """插入一条合法的 relations 行。"""
    from agentflow import textutil as T

    pr = S.PageRange(page_range[0], page_range[1], f"pp. {page_range[0]}-{page_range[1]}")
    row = S.Relation(
        relation_id=relation_id,
        concept_ids=list(concept_ids),
        description=description if description is not None else (quote or "-"),
        lit_id=lit_id,
        page_range=pr,
        quote=quote,
        quote_normalized=T.normalize_for_quote(quote),
        quote_verified=quote_verified,
        statement=description if description is not None else (quote or "-"),
        concept_group_key=group_key if group_key is not None else T.concept_group_key(concept_ids),
        dedup_key=f"{T.concept_group_key(concept_ids)}::{T.short_hash(quote)}",
        status=status,
        duplicate_of=duplicate_of,
        created_at=TS,
    )
    row.validate()
    with store.tx("relations", actor="test") as tx:
        tx.upsert("relations", row.to_dict())
    if sync:
        sync_counters(store)
    return row.to_dict()


# --------------------------------------------------------------------------- J2/K2 夹具
# 裁定 J2 / K2：六件产物与 V 的验证台账真机没有样本（`draft/74 §0.3` 实测：全树 `/run-manifest.json` 搜到
# 0 个、`verifications/` 目录 0 个）⇒ 判据输入由夹具造，并在页面上标明"夹具样本"。造在 `tests/conftest.py`
# 的理由是 `draft/78 §2` 的边界：这个文件归 B 线独有，A/C 要造夹具就造在自己文件的局部 fixture 里 —— 一份 共享样本只有一个落点，改了不会只改一半。形状逐个有出处：六件产物的名字 ← `runflow.ARTIFACTS`；台账行的
# 9 个键 ← `artifacts.FIELDS`；交接行的键 ← `manuscripts.write` 写的那个 dict；秘书决策行 ←
# `secretary.Secretary.note_decision`；验收表的行键 `id/kind/min/name/note` ← `draft/75 §1.3` 的 8 行真机
# 读数；体例四节名字 ← `draft/74 §0.4`；检查点的 13 个键 ← `agent_loop.save_run_checkpoint`（第 10 个
# `prompt_cache` 是 2026-10-19 补的，形状 = `promptstability.summarize_prompt_cache` 的 11 格；
# 2026-11-02 起 `started_at` / `end_ts` / `step_source` 三格也在，见 `save_run_checkpoint` 的收口段）；验证行的键 ← `verifications.record_verification`。

#: 六件产物的名字（`runflow.ARTIFACTS`；真机没有样本 ⇒ 裁定 J2 用夹具造）。
RUN_PRODUCT_NAMES: tuple[str, ...] = (
    "run-manifest.json", "model-transcript.jsonl", "evidence.json", "claims.json",
    "cost.json", "report.md",
)

#: 验收表的机器可判行（真机 `p9b/out/package/ACCEPTANCE-TARGETS.json` 是 8 行 C1–C8）。
#: 这里造同样的形状。2026-11-03（E4）：第四行是上限档（只有 `max`、没有 `min`）——
#: 真机 99 份验收表里有 60 份含这种行（98 行），而夹具原先三行全 `min`，于是
#: `types.ts` 把 `min` 写成必填也永远绿、页面印出 `undefined`。形状真身：
#: `closing.py` 的 `min` / `max` / `na` 三档阈值。
ACCEPTANCE_CHECKS_SAMPLE: tuple[dict, ...] = (
    {"id": "C1", "kind": "research_question_rows", "min": 1,
     "name": "立题：研究问题已立", "note": "夹具样本"},
    {"id": "C2", "kind": "literature_rows", "min": 1,
     "name": "取材：文献已入库", "note": "夹具样本"},
    {"id": "C3", "kind": "experiment_rows", "min": 1,
     "name": "实验：至少跑过一次", "note": "夹具样本"},
    {"id": "C4", "kind": "unfinished_request_rows", "max": 0,
     "name": "请求闭环", "note": "夹具样本：只有上限（max-only 行）"},
)

#: 报告体例的四节名字（真机 `p9b/out/report/REPORT-STYLE.json` 逐字）。
REPORT_STYLE_SECTIONS: tuple[str, ...] = (
    "一、任务与范围", "二、逐条读数", "三、谁做了什么（含 input_key 与花销）",
    "四、证据不足与未做",
)


def make_run_products(root: Path, *, run: str = "out/run-1") -> Path:
    """造一份"跑过一次"的六件产物样本（裁定 J2），返回那个运行目录。

    内容刻意短而确定（`report.md` 是一行可断言的中文），因为判据要按字节核对它。
    `model-transcript.jsonl` 造两行，于是 `RunProduct.lines` 那一栏有一个非空读数
    （其余五件是 `.json`/`.md`，`lines` 按设计是 `None` —— 三态，不是 0）。
    """
    d = root / run
    (d / "assets").mkdir(parents=True, exist_ok=True)
    (d / "run-manifest.json").write_text(
        json.dumps({"run": run, "topic": "夹具样本：群论", "calls": 2},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (d / "model-transcript.jsonl").write_text(
        json.dumps({"i": 1, "role": "M", "text": "夹具样本第一轮"},
                   ensure_ascii=False) + "\n"
        + json.dumps({"i": 2, "role": "M", "text": "夹具样本第二轮"},
                     ensure_ascii=False) + "\n", encoding="utf-8")
    (d / "evidence.json").write_text(
        json.dumps({"claims": 1, "note": "夹具样本"}, ensure_ascii=False) + "\n",
        encoding="utf-8")
    (d / "claims.json").write_text(
        json.dumps([{"claim_key": "c-1", "claim": "夹具样本命题"}],
                   ensure_ascii=False) + "\n", encoding="utf-8")
    (d / "cost.json").write_text(
        json.dumps({"spent_usd": 0.25}, ensure_ascii=False) + "\n", encoding="utf-8")
    (d / "report.md").write_text("夹具样本：这一趟的交付说明。\n", encoding="utf-8")
    return d


def make_artifacts_sample(root: Path, *, sid: str = "fix-sid") -> Path:
    """在临时工作区里造出六个只读面各自的样本（裁定 J2）。

    造出来的东西逐项对应一个读者：`out/run-1/` 六件产物 → `readers.run_products`；`ARTIFACTS.jsonl`
    （`artifacts.record` 写）→ `readers.artifacts_face` 的 `ledger`；`work/handoffs.jsonl`
    （`manuscripts.write`）→ `handoffs`；`out/package/ACCEPTANCE-TARGETS.json` → `checks`；
    `out/report/REPORT-STYLE.json` + `REPORT.md` → `style` / `RunView.report`；`out/secretary/M.jsonl`
    （`Secretary.note_decision`）→ `secretary`；`out/experiments/*.log` + `out/tasks/t-.json` → 产物面的
    "M 那一路真机产物"；`runs/agent-<角色>-<sid>.json`（`save_run_checkpoint`）→ `readers.run_view` 的
    检查点；`data/tasks.json` 一行（`S.Task`）→ 产物面的 `tasks`；一场会话（提问 + 一趟）→ 证据面的
    `triage_branch_recorded`。

    返回工作区根。顺序有讲究：文件先落盘，`artifacts.record` 才登记得进去（它拒绝登记不存在的路径 —— 那是它的核心纪律）。"""
    from agentflow import agent_loop as AL
    from agentflow import artifacts as AR
    from agentflow import manuscripts as MS
    from agentflow import secretary as SEC
    from agentflow import sessions as SESS
    from agentflow import userio as U
    from agentflow import verifications as V

    root.mkdir(parents=True, exist_ok=True)
    st = Store(root)
    st.init()

    # ---- 六件产物 + M 那一路的真机产物（out/experiments · out/tasks · out/package）
    run_dir = make_run_products(root)
    (root / "out" / "experiments").mkdir(parents=True, exist_ok=True)
    (root / "out" / "experiments" / "e-0001.log").write_text(
        "夹具样本：实验日志一行。\n", encoding="utf-8")
    (root / "out" / "tasks").mkdir(parents=True, exist_ok=True)
    (root / "out" / "tasks" / "t-0001.json").write_text(
        json.dumps({"task_id": "t-0001", "status": "done"},
                   ensure_ascii=False) + "\n", encoding="utf-8")
    # 验收表的落点只有一个来源：`closing.ACCEPTANCE_TARGETS_NAME`（2026-11-22 从
    # `out/paper/` 挪到 `out/package/` —— 夹具若另抄一份字面量，就会与 `artifacts.record`
    # 那一行（以及 `readers._acceptance_checks`）分叉，页面的 checks 永远是"没写"）。
    from agentflow import closing as _CL

    checks_rel = Path(_CL.ACCEPTANCE_TARGETS_NAME)
    (root / checks_rel).parent.mkdir(parents=True, exist_ok=True)
    (root / checks_rel).write_text(
        json.dumps({"checks": list(ACCEPTANCE_CHECKS_SAMPLE)},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (root / "out" / "report").mkdir(parents=True, exist_ok=True)
    (root / "out" / "report" / "REPORT.md").write_text(
        "夹具样本交付说明：三条读数、两条没查成。\n", encoding="utf-8")
    (root / "out" / "report" / "REPORT-STYLE.json").write_text(
        json.dumps({"sections": list(REPORT_STYLE_SECTIONS)},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---- 台账（走 artifacts.record 这一个写入口，不手拼 JSON 行）
    for rel, producer, kind in (
        (f"{run_dir.relative_to(root).as_posix()}/run-manifest.json", "runflow", "manifest"),
        (f"{run_dir.relative_to(root).as_posix()}/model-transcript.jsonl",
         "runflow", "transcript"),
        ("out/experiments/e-0001.log", "agent-e", "log"),
        ("out/tasks/t-0001.json", "agent-m", "task"),
        (checks_rel.as_posix(), "agent-m", "checks"),
    ):
        AR.record(root, path=rel, producer=producer, kind=kind, task_id="t-0001",
                  at=TS)

    # ---- 交接手稿（走 manuscripts.write；它自己校验必填的三栏）
    MS.write(root, sender="M", recipient="E", summary="夹具样本：把口径交给 E",
             body="夹具样本正文：这一条交接是判据输入，不是真机产物。",
             refs=("out/run-1/report.md",), task_id="t-0001", sid=sid, note="夹具样本")

    # ---- 秘书决策台账（走 Secretary.note_decision 这一个写入口）
    sec = SEC.Secretary("M", root=root, store=st)
    sec.note_decision(duty=1, decision="可派", reason="夹具样本：还有余量",
                      basis=("tasks",), before="idle")
    sec.note_decision(duty=2, decision="已提醒", reason="夹具样本：预算快到了",
                      basis=("usage_ledger",), before="0.20")

    # ---- 检查点（走 agent_loop.save_run_checkpoint）
    AL.save_run_checkpoint(root, "M", sid, task="夹具样本：写一份交付说明",
                           step=3, stop_reason="waiting_for_user",
                           waiting_for="q0001",
                           spend={"calls": 2, "tokens_in": 30, "tokens_out": 40,
                                  "usd": 0.25, "unknown_usd_calls": 0},
                           # 2026-10-19：缓存汇总与 `spend` 并列（11 格，
                           # `promptstability.summarize_prompt_cache` 的形状）。
                           # 夹具造的是"上游给了读数"那一档：hit+miss == tokens_in。
                           prompt_cache={"calls": 2, "no_request_calls": 0,
                                         "hit": 20, "miss": 10, "unknown_calls": 0,
                                         "tokens_in": 30, "hit_rate": 0.6667,
                                         "mismatched_calls": 0, "saved_usd": 0.000002,
                                         "saved_unknown_calls": 0, "why": ""})

    # ---- 任务台账一行（走 schema + store.tx）
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id="t-0001", role="M", action="run", called_by="user",
            status="done", outcome="ok", input_key="M.run", detail="夹具样本：顶趟行",
            started_at=TS, ended_at=TS).to_dict())

    # ---- 一场会话：开场 → 一步 → 收尾，外加一条没答的提问（撑起 triage 那一格）
    SESS.append(root, {"kind": "agent_run_start", "role": "M", "task": "夹具样本",
                       "ts": TS}, sid=sid)
    SESS.append(root, {"kind": "agent_step", "role": "M", "index": 0,
                       "shape": "fs.write", "ts": TS}, sid=sid)
    SESS.append(root, {"kind": "agent_run_end", "role": "M", "stop_reason": "final",
                       "steps": 1, "final_chars": 6, "summons": 1, "messages": 0,
                       "elapsed_sec": 2.0, "ts": TS}, sid=sid)
    U.ask_user(root, role="M", question="夹具样本：这四处改动要不要保留？",
               options=({"label": "保留", "description": "第一档"},), timeout_sec=0,
               sid=sid)

    # ---- V 的验证台账（裁定 K2：造一行，含 verdict 与 proof_sha256）
    #
    # 2026-11-06（业主裁定 2）：台账行的轴只能由秘书给。写口改前是"不给就不写这一格"，
    # 而读侧对"没有这一格"的行按 `verdict` 字面给轴 —— 于是三行不经秘书的「成立」就能
    # 签住第 3 位。夹具要的是"秘书判过 clean 的那一行"，所以这里显式给轴（不是绕过）。
    V.record_verification(root, statement_id="0001", proof_text="夹具样本：证明正文",
                          verdict={"verdict": "成立"}, verifier="V",
                          secretary_judge={"checked": True, "axis": "clean",
                                           "decision": "没问题",
                                           "reason": "夹具：秘书判 clean"})
    return root


@pytest.fixture(autouse=True)
def _reset_provider_cooldowns():
    """每条判据前后都清空 provider 冷却表（缺陷 ⑰ 的副作用隔离）。

    `providers` 的冷却是进程级的字典（生产里正是要"这一趟记住这个源被限流了"），
    但判据之间必须互不污染：先前跑过的那条判据把一个 provider 打进冷却，
    下一条就会拿到 `ProviderError: …正在限流冷却`，看起来像本身的断言失败。
    """
    from agentflow import providers as _P

    _P.clear_provider_cooldowns()
    yield
    _P.clear_provider_cooldowns()


def _role_registry_state() -> dict:
    """读一遍「逐角色」的两张进程级注册表（快照/还原的唯一清单：只有这一处知道要存什么）。

    两张表都在 `llmseam` 里、都是进程级 dict：
    - `_ROLE_SEAMS`：逐角色默认模型缝（`attack_tools._agent_for` → `agent_f.default_llm()`）；
    - `_ROLE_CONFIGS`：逐 `(角色, 工作区根)` 的装配期配置（`attack_tools._agent_for` →
      `role_config("F", root)`；`test_agent_f_inference` 的 J-07 判据直接登记它）。

    为什么两张表共用一份清单（2026-11-09，业主裁定）：它们是同一类东西 —— 进程级、
    按角色索引、由装配期写入。只还原其中一张，另一张就是同一类"污染变基线"隐患的
    下一个落点；`_ROLE_CONFIGS` 现在没有生产写入点，不代表以后不会有（没有还原面时，
    那种缺陷要等到某条判据串跑变红才暴露，而失败信息指不到起点）。
    """
    from agentflow import llmseam as _LS

    return {"seams": dict(_LS._ROLE_SEAMS), "configs": dict(_LS._ROLE_CONFIGS)}


def _apply_role_registry_state(saved: dict) -> None:
    """把两张表装回给定的那一份（原地清空再填，保持同一个 dict 对象）。"""
    from agentflow import llmseam as _LS

    _LS._ROLE_SEAMS.clear()
    _LS._ROLE_SEAMS.update(saved["seams"])
    _LS._ROLE_CONFIGS.clear()
    _LS._ROLE_CONFIGS.update(saved["configs"])


#: 两张逐角色进程级注册表的会话基线：拍摄时点 = 本文件导入期（不是每条判据 setup 时，理由见下）。
#:
#: ## 为什么"进来时拍一张"不够（2026-11-09 的顺序敏感缺陷，最小复现见下）
#:
#: `scope="module"` 的夹具先于任何函数级夹具装配。`tests/test_l_formalizes_what_b_says.py`
#: 的 `good_run`（`:156`）在夹具体里跑一趟进程内 `run-agent L`，而装配层
#: `host.wired_llm_conductor` 会无条件 `_AF.set_default_llm(f_llm)`（`host.py:553`）——
#: 于是改前那版夹具"setup 时拍到的起点"本身就是这个被装配出来的缝，此后每条判据都
#: 忠实地把它还原回去：污染变成了基线，而且再也没有人负责抹掉。
#:
#: 现场读数（最小复现：`tests/test_l_formalizes_what_b_says.py::test_l_exists_as_a_role_and_runs_a_scripted_round`
#: 在前、`tests/test_agent_f_inference.py::test_the_tool_layer_path_gets_the_registered_seam` 在后）：
#: 目标判据 setup 时 `_ROLE_SEAMS={'F': LlmSeam@…, 'E': None}`（基线应为 `{}`）。
#: 那条判据①的前提是"没登记缝 ⇒ `dead_end(缺工具)`"；前提被换掉之后工具路径真的去问
#: 那个缝（剧本给的是 `{"final": …}`，不是受控四档），`history` 上于是没有 `product` 键
#: ⇒ `KeyError: 'product'`（`tests/test_agent_f_inference.py::test_the_pre_spend_gate_stops_the_call_before_any_money_is_spent`）。失败信息完全指不到
#: "前提被别人的装配改掉了"。
#:
#: ## 所以三件事
#:
#: 1. 基线在任何测试模块被导入之前拍（与下面的 `_WRITE_PATH_HOOK_BASELINE`、
#:    `_CLOCK_BASELINE` 同一条纪律：此刻 `sys.modules` 里只有产品代码）；
#: 2. setup 也装回基线 —— 模块级夹具的副作用发生在"上一条判据收尾之后、这一条判据
#:    setup 之前"，只在收尾还原挡不住它（这一条就是本缺陷的另一条污染路径）；
#: 3. 收尾照旧装回基线（判据自己在用例里登记/撤销缝的自由一字不减）。
#:
#: ## 分工（业主 2026-11-09 裁定）：模块级夹具可以装配，脏东西由基线兜住
#:
#: 模块级夹具里做装配（跑进程内 `run-agent`、`wired_llm_conductor` 一类）是允许的形态，
#: 本仓还有其它用处，不禁；但装配留下的一切进程级状态由这里的基线兜住。反过来说：
#: 新开一张进程级表（按角色 / 按根登记的注册表）就要同时进这份基线 —— 只还原一张，
#: 等于给同一类缺陷留了下一个落点，而那种缺陷的失败信息指不到起点
#: （`_ROLE_CONFIGS` 就是这么并进来的：它是第二张表，不是第二个问题）。
#:
#: 判据见 `tests/test_the_role_seam_baseline_is_captured_before_the_imports.py`。
_ROLE_REGISTRY_BASELINE: dict = {}

#: 导入期就拍（理由见上）：晚于此处就会拍到某个测试模块在导入期/模块夹具里的装配副作用。
_ROLE_REGISTRY_BASELINE.update(_role_registry_state())


@pytest.fixture(autouse=True)
def _restore_role_seams():
    """每条判据前后都把「逐角色」两张进程级注册表装回会话基线（副作用隔离）。

    与上面那条同一个理由，只是另一类进程级的表（自 2026-11-09 起是两张：
    `llmseam._ROLE_SEAMS` 与 `llmseam._ROLE_CONFIGS`）。`_ROLE_SEAMS` 是
    F / V 在工具层那条路上取缝的唯一来源（`attack_tools._agent_for` →
    `agent_f.default_llm()`）。有两条判据会把它设成真的缝（`test_host_wiring`
    的「F 无条件装配缝」、`test_f_reasoning_is_its_working_mode` 同族）——
    那是它们该测的东西；但它们跑完之后那个缝留在表里，而下一条依赖
    "没登记缝 ⇒ `dead_end(缺工具)`"的负控（`test_agent_f_inference` 的
    `test_the_tool_layer_path_gets_the_registered_seam`）就换了前提：
    实测 history 上没有 `product` 键，报 `KeyError: 'product'`
    —— 失败信息完全指不到"前提被上一条判据改掉了"（2026-10-27 复现：单独跑绿、
    与那两个文件一起跑红）。

    为什么修在这里而不是逐个改那三条判据：污染源是进程级状态这一类问题，
    以后还会有第五、第六条判据去登记缝；在夹具这一层统一还原，才不必每加一条
    判据就记得"我也要收尾"（`test_verify_proof_takes_text_from_the_shelf` 此前
    就是手写 save/restore 的，那是同一个需求的第三份实现）。

    ## 2026-11-09：还原面从"setup 快照"改成"导入期基线"（本缺陷的另一条污染路径）

    改前 `saved = dict(_LS._ROLE_SEAMS)` 拍在 setup 里，只能挡住"同一条判据里"的写入；
    挡不住模块级夹具（它比任何函数级夹具都先装配，拍的时候污染已经在表里了）。
    最小复现与现场读数写在 `_ROLE_REGISTRY_BASELINE` 上方那段。现在 setup 与收尾都装回
    导入期基线：模块级夹具的副作用在进入判据之前就被抹掉，而判据自己在用例里登记缝
    （包括负控登记 `None`）仍然只在"这一条判据之内"有效。两张表一起装回：
    `_ROLE_CONFIGS` 是同一类注册表（理由与分工见基线那段）。
    """
    _apply_role_registry_state(_ROLE_REGISTRY_BASELINE)
    yield
    _apply_role_registry_state(_ROLE_REGISTRY_BASELINE)


@pytest.fixture
def role_registry_baseline() -> dict:
    """两张注册表会话基线的一份只读副本（给「基线必须干净」那条判据用）。

    只读：内外两层都拷贝，改它不会改到夹具还原用的那一份。
    为什么要有这个出口：`_ROLE_REGISTRY_BASELINE` 是模块私有名，判据不该直接摸它；
    而"基线里有没有别的测试模块的导入期/模块夹具副作用"这件事，只有判据读得出来。
    """
    return {"seams": dict(_ROLE_REGISTRY_BASELINE["seams"]),
            "configs": dict(_ROLE_REGISTRY_BASELINE["configs"])}


#: 四条写路径上全部进程级可变状态的会话基线。清单只有一处，读/写共用
#: `_write_path_hook_state()` —— 两处各抄一份，后加的那一格一定漏。
#:
#: ## 拍摄时点：本文件导入期（不是会话夹具）
#:
#: 这一句是可检验的：pytest 在收集阶段导入测试模块，而
#: `tests/test_agent_prompts.py:1533` 在导入期执行 `REGISTRY = build_registry().registry`
#: ⇒ `tools/__init__.py:726` 的 `build_registry()` 经 `clock_tools._install_append_hook()`
#: 把 `_observe_session_event` 挂到 `sessions._APPEND_HOOK`。基线若交给 session 夹具在
#: 第一条判据 setup 时才拍（2026-11-03 156 ④ 的实现），拍到的就是这条别的测试模块的
#: 导入期副作用；随后每条判据收尾按它把钩子装回槽里 ⇒ `sse.attach()` 如实报
#: `replaced=('append',)`（2026-11-01 实测：`pytest tests/test_agent_prompts.py
#: tests/test_webui_sse.py -q` 改前 1 failed / 85 passed，改后 86 passed）。
#: 所以拍摄必须早于"任何测试模块被导入"。守它的判据：
#: `tests/test_the_hook_baseline_is_captured_before_the_imports.py`。
_WRITE_PATH_HOOK_BASELINE: dict = {}


def _write_path_hook_state() -> dict:
    """读一遍四条写路径的进程级状态（快照/还原的唯一清单）。

    三组：
    - 四个钩子槽：`sessions.append` / `userio.question` / `userio.answered` /
      `stopctl.stop`（`sse.attach()` 装的就是这四个）；
    - 三格"旁路坏没坏"读数（`hook_problems()` 直接读它们）；
    - 装配侧的两份记账：`clock_tools` 的 `_HOOK_INSTALLED` / `_HOOK_PREV`
      （观测器链的下一跳）、`sse` 的 `_ATTACHED` / `_PREV`（"我装的是哪一个、
      我顶掉的是谁"）与它那一代默认广播器 `_DEFAULT` / `_GENERATION`
      （`serve()` 只在"这一代是我开的"时才接钩子 —— 上一代没关掉，下一条判据的
      `serve()` 就静默地一个钩子都不接，`test_closing_the_server_releases_the_hooks`
      实测红在 `assert _attached()`）。
    """
    from agentflow import sessions as _SS
    from agentflow import stopctl as _SC
    from agentflow import userio as _U
    from agentflow.tools import clock_tools as _CT
    from agentflow.webui import sse as _SSE

    return {
        "append": _SS._APPEND_HOOK,
        "question": _U._QUESTION_HOOK,
        "answered": _U._ANSWER_HOOK,
        "stop": _SC._STOP_HOOK,
        "append_problem": _SS._APPEND_HOOK_PROBLEM,
        "userio_problem": _U._HOOK_PROBLEM,
        "stop_problem": _SC._STOP_HOOK_PROBLEM,
        "installed": _CT._HOOK_INSTALLED,
        "hook_prev": _CT._HOOK_PREV,
        "attached": dict(_SSE._ATTACHED),
        "prev": dict(_SSE._PREV),
        "default": _SSE._DEFAULT,
        "generation": _SSE._GENERATION,
    }


#: 导入期就拍（理由见 `_WRITE_PATH_HOOK_BASELINE` 上方那段）：此刻 `sys.modules` 里
#: 还没有任何测试模块 —— 测试模块是 pytest 收集阶段才导入的，晚于本文件。
_WRITE_PATH_HOOK_BASELINE.update(_write_path_hook_state())

#: 时钟单例的会话基线（`R3-10` 的 chunk-1 顺序依赖）：`clock.use(...)` 是进程级替换，
#: 用例写完不还原，下一条判据里的 `store._atomic_write` 退避（走 `CLK.await_io`）就会
#: 在假时钟下立即返回 —— 2026-11-01 实测 `test_clock_governs_all_timed_work.py` 的
#: `test_e2` 留下假时钟后，`test_store_r3_commit_order.py` 的 0.62s 退避被压成 0.000s
#: （全量红、单跑 12 passed）。与钩子基线同一条纪律：拍摄在导入期，逐条判据开始与
#: 收尾都装回。判据见 `tests/test_the_clock_state_does_not_leak_between_tests.py`。
from agentflow import clock as _CLK
from agentflow import clockrun as _CLOCKRUN

_CLOCK_BASELINE = _CLK.RealClock()
_CLOCK_BASELINE_START = _CLOCK_BASELINE.read()


def _apply_clock_baseline() -> None:
    """把时钟单例装回会话基线（真时钟 + 进程启动读数）；不碰计时器簿记。

    `_PROCESS_START` 写在 `clockrun` 上而不是 `clock` 上：`clock` 是门面（再导出），
    `clock._PROCESS_START = ...` 只改到门面自己那一份快照，`process_started()` 读的是
    `clockrun` 里那一份 —— 那样"装回基线"会静默地不生效（2026-11-20 拆 clock.py 时
    的同一类陷阱，见 `clockrun` 模块头的"为什么同处一个模块"那一节）。
    """
    _CLK.use(_CLOCK_BASELINE)
    _CLOCKRUN._PROCESS_START = _CLOCK_BASELINE_START


def _apply_write_path_hook_state(saved: dict) -> None:
    """把上面那一份状态原样装回去（`_ATTACHED` / `_PREV` 原地清空再填，保持同一对象）。"""
    from agentflow import sessions as _SS
    from agentflow import stopctl as _SC
    from agentflow import userio as _U
    from agentflow.tools import clock_tools as _CT
    from agentflow.webui import sse as _SSE

    # 两本账先还原：槽要落回会话基线那一版装配上，账本若还留着这一条判据的闭包，
    # 下一条判据里的 `detach()` 会按它去动槽（见下面那条逐条还原夹具里的实测）。
    _SSE._ATTACHED.clear()
    _SSE._ATTACHED.update(saved["attached"])
    _SSE._PREV.clear()
    _SSE._PREV.update(saved["prev"])
    _SS.set_append_hook(saved["append"])
    _U.set_question_hook(saved["question"])
    _U.set_answer_hook(saved["answered"])
    _SC.set_stop_hook(saved["stop"])
    _SS._APPEND_HOOK_PROBLEM = saved["append_problem"]
    _U._HOOK_PROBLEM = saved["userio_problem"]
    _SC._STOP_HOOK_PROBLEM = saved["stop_problem"]
    _CT._HOOK_INSTALLED = saved["installed"]
    _CT._HOOK_PREV = saved["hook_prev"]
    _SSE._DEFAULT = saved["default"]
    _SSE._GENERATION = saved["generation"]


@pytest.fixture(scope="session", autouse=True)
def _write_path_hooks_baseline():
    """会话基线的应用（拍摄已在导入期，见 `_WRITE_PATH_HOOK_BASELINE` 上方那段）。

    为什么 setup 也要 apply 一次：收集期的导入副作用（任何测试模块在导入期调
    `build_registry()` —— 例如 `tests/test_agent_prompts.py:1533`）不许带进第一条判据；
    不先 apply，第一条判据看到的仍是"收集跑完时"的状态，而那不是产品缺省。

    为什么基线要在会话级、而不是每条判据自己"进来时拍一张"（2026-11-03，156 ④）：
    `scope="module"` 的夹具只装配一次，它们跑在第一条判据的函数级夹具之前。
    于是模块夹具装上的东西（`build_registry()` 顺带把 `clock_tools._observe_session_event`
    挂到 `sessions.append` 上，`test_prompt_cache_active_tier.py` 的 `renders` 就是
    这样）会以"这条判据进来时就是这样"的身份通过逐条快照、一路活到下一个文件。
    逐条快照只保证"这条判据没改坏"，不保证"每条判据从同一个起点出发" ——
    而后者才是隔离。会话基线是那个起点。
    """
    _apply_write_path_hook_state(_WRITE_PATH_HOOK_BASELINE)
    _apply_clock_baseline()
    yield
    _apply_write_path_hook_state(_WRITE_PATH_HOOK_BASELINE)
    _apply_clock_baseline()


@pytest.fixture
def write_path_hook_baseline() -> dict:
    """会话基线的一份只读副本（给「基线必须干净」那条判据用）。

    只读：这里是浅拷贝，改它不会改到夹具还原用的那一份。
    为什么要有这个出口：`_WRITE_PATH_HOOK_BASELINE` 是模块私有名，判据不该直接摸它；
    而"基线里有没有别的测试模块的导入期副作用"这件事，只有判据读得出来。
    """
    return dict(_WRITE_PATH_HOOK_BASELINE)


@pytest.fixture(autouse=True)
def _restore_write_path_hooks():
    """每条判据收尾把"会话写入后的钩子槽"还原到会话基线（进程级状态隔离）。

    为什么需要（draft/156 §3.1 的根因）：`sessions._APPEND_HOOK` 是进程级单槽，
    `clock_tools._observe_session_event` 挂在上面，是把"发消息/派活/回合"喂给时钟的
    唯一入口（`observe_message` / `observe_work` 的唯一调用点）。几条网页端判据会在
    用例里 `sse.detach()` 或 `SS.set_append_hook(None)` 把它清掉，而
    `clock_tools._HOOK_INSTALLED` 的"只装一次"闩锁让后续装配不再装回 ⇒ 同一进程里
    后跑的 `test_park_is_a_real_stop` / `test_purpose_lands...` 读到的 `parked_steps` /
    `delivery` 恒 0（单跑绿、串跑红，2026-11-03 精确定位）。

    产品侧已经改成"槽里不是自己就重装"（`clock_tools._install_append_hook`）；这里再
    把"忘记收尾"的跨用例泄漏关掉。为什么放在 conftest 而不是逐条判据里写收尾：以后
    还会有新的判据去装/清这个槽，逐条写一定漏（与上面 `_reset_provider_cooldowns` /
    `_restore_role_seams` 是同一条纪律）。`_HOOK_PREV` 必须一起还原：它是观测器链的
    下一跳，留下一条指向上一条判据的闭包等于把别人的局部状态带进下一条判据。

    ## 四个槽都要还原，且必须连 `sse` 的两本账一起还原

    只还原 `sessions` 那一槽时，另外三个槽（`userio` 的 question / answered、
    `stopctl` 的 stop）会带着上一条判据装的闭包活到下一条；而 `sse.attach()`
    认"外来钩子"靠的是它自己的两本账（`_ATTACHED` 是我装的、`_PREV` 是被我顶掉的
    那一层），这两本账不还原就会与槽对不上：实测跑完 `tests/test_prompt_cache_active_tier.py`
    （模块级夹具 `renders` 里的 `render_all()` 让时钟观测器留在 `sessions.append` 上）再跑
    `tests/test_webui.py`（`SSE.attach()` 记下 `_PREV["append"]` = 时钟观测器，收尾时
    只有槽被还原成时钟观测器、账本还留着），接着跑
    `tests/test_webui_sse.py::test_attach_wires_all_four_write_paths` 时，那条用例的
    autouse 夹具先 `detach()` ⇒ 把账本里的时钟观测器放回槽里并清空 `_ATTACHED`，
    于是紧接的 `attach()` 把它报成"我顶掉了一个外来钩子"：
    `{'attached': (…四个…), 'replaced': ('append',), 'problem': ''}` ⇒ 判据红在
    `assert got["replaced"] == ()`（单跑绿、串跑红，2026-11-03 精确定位）。
    还原面覆盖"四条写路径的全部进程级可变状态"，下一条判据就不会继承上一条的装配。
    `_HOOK_PROBLEM` 三格一起还原：它们是"旁路坏没坏"的读数，跨用例留着会让
    `hook_problems()` 的断言读到别人的故障。`sse._DEFAULT` / `_GENERATION` 也一起还原：
    `serve()` 只在"这一代是它开的"时才接钩子，上一代没关掉（`test_detach_restores_the
    _foreign_hooks.py` 就是只 `begin_serving()` 不 `close_all()`）⇒ 下一条判据的
    `serve()` 静默地一个钩子都不接，`test_closing_the_server_releases_the_hooks.py`
    红在 `assert _attached()`（单跑绿、串跑红，2026-11-03 同一次定位）。

    ## 时钟单例也在这里还原（`R3-10` 的 chunk-1 顺序依赖）

    `test_clock_governs_all_timed_work.py` 的 `test_e2` 会 `C.use(fake)` 而不收尾；
    同一进程后跑的 `test_store_r3_commit_order.py` 的退避走 `CLK.await_io`，假时钟下
    0.62s 被压成 0.000s（2026-11-01 实测，单跑 12 passed）。逐条还原面在 setup 与收尾
    各把 `clock` 单例装回会话基线 —— 不碰计时器簿记（`_BOOKS` 归各自的夹具管）。
    判据见 `tests/test_the_clock_state_does_not_leak_between_tests.py`。
    """
    _apply_clock_baseline()
    yield
    _apply_write_path_hook_state(_WRITE_PATH_HOOK_BASELINE)
    _apply_clock_baseline()


@pytest.fixture
def artifacts_ws(tmp_path: Path) -> Path:
    """六面只读模型的夹具工作区（裁定 J2/K2；见 :func:`make_artifacts_sample`）。"""
    return make_artifacts_sample(tmp_path / "ws")


# --------------------------------------------------------------------------- fixture


@pytest.fixture
def store(tmp_path: Path) -> Store:
    """一个空的、已 init 的临时工作区（data/ + library/ + .locks/）。"""
    st = Store(tmp_path / "ws")
    st.init()
    return st


# --------------------------------------------------------------------------- 彩排三格


@pytest.fixture(autouse=True)
def _rehearsal_context_triplet(request: pytest.FixtureRequest):
    """彩排专用的三格上下文探针（autouse，只对 `test_rehearsal_*.py` 生效）。

    为什么挂在 conftest 而不是放在某一份测试文件里：fixture 只对定义它的模块可见，
    而三格要包住每一份声称走真机同一条路的彩排（运行期，不是静态）。
    口径全在 `tests/test_rehearsal_same_path.py::triplet_probe`；这里只做两件事：
    认文件名（`rehearsal_contract.is_rehearsal_module`）与透传。
    `CHAIN_ONLY` 里的旧彩排不跑它 —— 它们已登记为「不是同一条路」，
    实测读数走 `temp/rc2/` 的探针，而不是让套件永远红。
    """
    import rehearsal_contract as _RC

    if not _RC.is_rehearsal_module(request.node.path):
        yield
        return
    import test_rehearsal_same_path as _SP

    # 彩排之间必须静置（2026-11-24 全量 #21）：`cli.main` 不等
    # `Conductor.resume_dispatched` 起的 daemon 线程（`agentflow-resume-<号>`），
    # 而 `MG.urllib_transport` 是模块级替身 —— 上一条彩排漏下来的一趟唤醒
    # 线程若在本条起跑后才新建 gateway，它抓到的就是本条的 wire：请求打进
    # 本条的出网、事件与账却落在上一条的工作区。读数因此不是同一趟（现场：
    # 事件 25 / 出网 74、事件 73 / 出网 74，且随读取时刻漂）。
    #
    # 所以每一份彩排：入场先等"上一条的循环走完"，收工再等"本条自己的唤醒链
    # 走完"。等不到就是红（读数不是终态），不许把半程数字当结论。
    entry = _RC.drain(timeout_sec=20)
    assert entry["quiet"], entry["reason"]
    with _SP.triplet_probe(request) as reading:
        yield reading
        exit_ = _RC.drain(timeout_sec=30)
    assert exit_["quiet"], exit_["reason"]


@pytest.fixture
def clean_store(tmp_path: Path) -> Store:
    """一份完全自洽的最小数据集：verify 应当零错误零警告。

    结构：1 条已完成请求 → 1 篇已处理文献 → 2 个互为相关的概念 → 1 条 active 关系。

    `library/` 的落点按 B2a（2026-11-22 业主裁定「旧工作区不必兼容」）只有一个合法
    形态：扁平名 `<内容 hash 前缀>-<名>`（`locallib.library_landing_name`）。夹具的
    落点名由字节现算，不手写一份假 hash：名字是"同内容同名"的判据，抄字面量
    迟早与真算法分家。旧分目录写法（`0000/source.txt`）现在会被
    `store.library_path` 明确拒（`--deep` 那两条此前因此红）。
    """
    st = Store(tmp_path / "ws")
    st.init()
    body = "An abelian group is a group in which the commutative law holds."
    landing = _LL.library_landing_name("source.txt", "0000")
    write_library_file(st, landing, body)
    add_request(st, "r-0001", done=True, result_lit_ids=["0000"])
    add_literature(
        st,
        "0000",
        title="Commutativity in abelian groups",
        path=landing,
        processed=True,
        source_request_ids=["r-0001"],
        dedup_key="doi:10.1000/demo.abelian",
        doi="10.1000/demo.abelian",
        year=1930,
        download={
            "status": "ok",
            "http_status": 200,
            "bytes": 62,
            "sha256": "0" * 64,
            "error": None,
        },
    )
    add_concept(st, "0000", "group", related_concepts=["0001"])
    add_concept(st, "0001", "abelian group", related_concepts=["0000"])
    add_relation(
        st,
        "0000",
        ["0000", "0001"],
        "0000",
        quote="An abelian group is a group in which the commutative law holds.",
        group_key="0000|0001",
        quote_verified=True,
    )
    sync_counters(st)
    return st


# --------------------------------------------------------------------------- 文献自审


def lit_readback(reg, request_id: str):
    """回读回执（业主 2026-11-16 裁定 ①）：提交之前必须 `lit.stage_list` 一次。

    2026-11-16 起 `lit.admit` / `lit.admit_all` 的提交闸验这一份回执；下面那些测的是
    别的闸（配额 / 重叠 / 报告）的用例，用它把"回读"这一格先满足掉，而不是让
    每个用例都被同一条前置条件挡在门外。
    """
    res = reg.call("lit.stage_list", request_id=request_id)
    assert res.ok, res.error
    return res


def lit_availability(store, request_id: str, slots, tier: str = "readable") -> None:
    """把可读性判定写进旁路台账（`data/lit_availability.jsonl`）。

    同上：这是测"别的闸"的用例的接缝 —— 逐条自审本身由
    `tests/test_lit_audit_is_per_item.py` 单独守着。

    2026-11-16（AR1）：`metadata_only` 不再是零读可入，它要一条"试过、拿不到可读
    文本"的 `extract_failed` 回执。所以这个夹具在写 `metadata_only` 时顺手补一条
    同形的尝试回执（真机那一条由 `text.extract(cand:<槽>)` 失败时写）—— 否则
    每个测"别的闸"的用例都会先被 `no_read_evidence` 挡在门外，测出来的不是它要
    测的那件事。

    2026-11-20（ALITCONTENT）：默认档从 `metadata_only` 改成 `readable` ——
    没有正文的候选已经不许判收（业主：「读内容才能判东西」），而本夹具的用途是
    把"别的闸"的前置条件满足掉。`readable` 这一档要有抽读回执 + `fs.read` 观察 +
    不是只有摘要，所以这里现造一份最小但完整的正文证据（真机那三样由
    `text.extract` / `fs.read` 落）。
    """
    from agentflow import litavail as AV
    from agentflow import litread as LR

    for slot in slots:
        AV.record_availability(store.root, request_id, str(slot), tier)
        if tier == AV.METADATA_ONLY:
            AV.record_read(store.root, request_id, str(slot),
                           LR.FULLTEXT_EXTRACT_FAILED,
                           source="fixture:no-bytes", note="text.extract.no_text_layer")
        elif tier == AV.READABLE:
            _fixture_readable(store, request_id, str(slot), AV)


def _fixture_readable(store, request_id: str, slot: str, AV) -> None:
    """给一槽造一份"读过正文"的最小证据（抽读回执 + 版本 + `fs.read` 观察）。

    正文要比 `litavail.MIN_BODY_BEYOND_ABSTRACT` 长（摘要那条线之外还要有正文），
    且抽读件名必须是 `cand-<槽位>.txt`（`check_read` 的绑定判据）。
    """
    import hashlib

    from agentflow import fs_observation as OBS
    from agentflow import litread as LR

    row = next((r for r in store.rows("lit_candidates")
                if str(r.get("slot") or "") == str(slot)), {})
    body = ("Fixture full text body. This sentence stands in for the paper's own "
            "arguments, proofs and examples so that the content gate has real text "
            "beyond the abstract to look at. " * 12)
    target = store.root / "downloads" / f"cand-{slot}.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")
    version = OBS.version_of_path(target)
    OBS.observed_gate().set(OBS.current_owner(), str(target),
                            OBS.Observation(OBS.OBS_PRESENT, version))
    AV.record_read(store.root, request_id, str(slot), LR.FULLTEXT_OK,
                   source=f"downloads/cand-{slot}.txt",
                   text=f"downloads/cand-{slot}.txt", text_abs=str(target),
                   text_version=version, chars=len(body),
                   sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
                   note="fixture:readable", candidate=AV.candidate_digest(row))

# ============================================================ 跑完全量之后仓库根要干净
# OUTPROBE（2026-11-22）：`agentflow/out` 删了又出现的两条写点已修（见
# `tests/test_repo_root_gets_no_runtime_dirs.py` 开头的 R1 读数）。这一对钩子把
# "这一趟 pytest 有没有在仓库根上新造出运行时目录"变成会话级读数：
# 单条判据只能证明"轮到我时还干净"，钩子证明"跑到最后也干净"。
#
# 为什么只判"新造出来的"：开跑前就有的目录不是这一趟造成的（归`test_repo_root_...`
# 那条绝对判据去红）；两条合起来，"删了又出现"这件事才会在下一次跑测试时当场被抓住。

#: 仓库根上不许出现的运行时目录（产品运行的落点，跑判据不需要它们）。
#:
#: ROOT-DIRS-FIX（2026-11-23）：这一格此前只有 `("out", "library")` —— 而
#: `tests/test_repo_root_gets_no_runtime_dirs.py` 的 `RUNTIME_DIRS` 是三个
#: （`out` / `library` / `work`）。缺的那一格正是 2026-11-22 落点迁移之后
#: `Store.init()` 新加的 `work/`（`store.py:961`）⇒ 判据会报它、这个钩子看不见它。
#: 现在两处同一份三个；两处一致由 `tests/test_repo_root_gets_no_runtime_dirs.py`
#: 的 `test_the_session_hook_watches_the_same_dirs` 逐字对拍（改一处忘另一处 ⇒ 红）。
_RUNTIME_DIRS_AT_ROOT: tuple[str, ...] = ("out", "library", "work")

#: 开跑前这三格在不在（`pytest_configure` 填）。
_RUNTIME_BEFORE: dict[str, bool] = {}

#: 当前正在跑的用例 nodeid（`pytest_runtest_setup` 填）与"在产品根上 init() 过"的记账。
_CURRENT_TEST_ID: dict[str, str] = {"id": ""}
_STORE_INIT_AT_ROOT: dict[str, str] = {}

#: "本来就是红的肇事者"：它们造了目录但已经因为别的原因红 ⇒ 不覆盖原红，收工点名。
_ROOTDIRS_OFFENDERS: dict[str, str] = {}


def _runtime_dirs_present(root: Path | None = None) -> dict[str, bool]:
    """这个根上三个运行时目录此刻在不在（`{名字: 在不在}`）。"""
    base = _PROJ if root is None else root
    return {name: (base / name).exists() for name in _RUNTIME_DIRS_AT_ROOT}


def _appeared_runtime_dirs(before: dict[str, bool],
                           root: Path | None = None) -> list[str]:
    """这一段时间里新造出来的运行时目录（"本来就在"不算 —— 那是另一条判据的事）。

    抽成纯函数是为了让它可被负控直接喂：`tests/test_repo_root_gets_no_runtime_dirs.py`
    拿一个临时根 + 一份"开跑前都没有"的快照调它，造出 `work/` 之后必须点名 `work`。
    """
    base = _PROJ if root is None else root
    return [name for name in _RUNTIME_DIRS_AT_ROOT
            if (base / name).exists() and not before.get(name, False)]


def pytest_configure(config) -> None:
    """记下开跑前的状态，并给 `Store.init` 挂一只"在产品根上 init 过"的记账钩子。

    为什么还要挂钩子（而只看目录在不在）：本文件开跑时目录可能本来就在
    （上一趟漏下来的），那时"新造出来的"永远为空，肇事者就抓不到了。
    记账钩子不看目录，只看"这个进程里有没有人对产品根调过 `init()`"，于是
    "目录本来就脏"的情况下也能点名是哪条用例干的。它只记账、不改行为
    （照常 `init`），因为判据的职责是读数，不是替产品改语义。
    """
    _RUNTIME_BEFORE.clear()
    _RUNTIME_BEFORE.update(_runtime_dirs_present())
    try:
        from agentflow.store import Store as _Store
    except Exception:  # pragma: no cover - 导入不到就只剩"目录在不在"这一条读数
        return
    _real_init = _Store.init
    if getattr(_real_init, "_rootdirs_watch", False):  # 别叠第二层
        return

    def _watched_init(self, force: bool = False):  # type: ignore[no-untyped-def]
        try:
            if Path(self.root).resolve() == _PROJ:
                _STORE_INIT_AT_ROOT[_CURRENT_TEST_ID["id"]] = "".join(
                    traceback.format_stack(limit=8))
        except OSError:  # pragma: no cover - 根不可解析时没有可记的东西
            pass
        return _real_init(self, force=force)

    _watched_init._rootdirs_watch = True  # type: ignore[attr-defined]
    _Store.init = _watched_init  # type: ignore[assignment]


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item) -> None:
    """每条用例开跑前拍一张快照（判"这一条有没有新造出来"）。

    `tryfirst`：默认的 `pytest_runtest_setup` 会把夹具装起来 —— 夹具里也可能 `init()`
    一个工作区。快照必须拍在夹具之前，否则"夹具造的"会被算成"开跑前就有"。
    """
    _CURRENT_TEST_ID["id"] = item.nodeid
    item._rootdirs_before = _runtime_dirs_present()  # type: ignore[attr-defined]


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    """运行中抓现行：这条用例跑完就把"新造出运行时目录 / 在产品根 init 过"判成红。

    为什么放在这一层而不是收工会话（`pytest_sessionfinish`）：会话级只能告诉你
    "这一趟脏了"，要点名到具体用例只能靠逐条对拍 —— 而点名才是修得动的前提
    （2026-11-22 那次 `library/` 删了又出现，就是"知道脏了、不知道谁干的"）。
    收工那条仍然保留，当"收尾之后才出现"（或本条读数被绕过）的兜底。

    已经红了的用例也照记：第一条版本只在 `outcome == "passed"` 时判，于是"本来就
    因为别的原因红的肇事者"会静默漏过去（2026-11-23 现场：`test_release_all.py` 里
    一条早已红的散文判据造出了 `library/` + `work/`，钩子一个字都没说）。现在改成：
    红的用例不覆盖它原来的红，但把 nodeid 记进 `_ROOTDIRS_OFFENDERS`，收工时点名 + 判红。
    """
    report = yield
    if report.when != "call":
        return report
    before = getattr(item, "_rootdirs_before", None)
    appeared = [] if before is None else _appeared_runtime_dirs(before)
    hit = _STORE_INIT_AT_ROOT.pop(item.nodeid, "")
    if not appeared and not hit:
        return report
    parts = [
        f"\n[OUTPROBE] {item.nodeid} 在产品根({_PROJ})上留下了运行期目录。\n",
    ]
    if appeared:
        parts.append(f"  这一条新造出的目录：{appeared}\n")
    if hit:
        parts.append("  并且这个进程里对产品根调过一次 `Store.init()`，调用栈：\n"
                     + hit)
    parts.append(
        "  这一格是产品运行的落点，跑判据不该需要它们。改法：给显式 `--root`/`tmp_path`，\n"
        "  或 `monkeypatch.chdir(tmp_path)`；口径与已知写点见\n"
        "  tests/test_repo_root_gets_no_runtime_dirs.py 与\n"
        "  tests/test_cli_console_encoding.py（`cli tools` 只读普查那一格）。\n")
    if report.outcome != "passed":
        # 它已经因为别的原因红了：不覆盖那条红（会丢信息），但收工时必须点名。
        _ROOTDIRS_OFFENDERS[item.nodeid] = "".join(parts)
        return report
    report.outcome = "failed"
    report.longrepr = "".join(parts)
    return report


def pytest_sessionfinish(session, exitstatus) -> None:
    """收工验收：这一趟 pytest 新造出来的运行时目录 / 已红的肇事者 ⇒ 判这次会话红。"""
    appeared = _appeared_runtime_dirs(_RUNTIME_BEFORE)
    if not appeared and not _ROOTDIRS_OFFENDERS:
        return
    sys.stderr.write(
        f"\n[OUTPROBE] 跑测试在仓库根({_PROJ})上造出了运行时目录 {appeared}。\n"
        "  这三格是产品运行的落点，跑判据不该需要它们；已知写点与修法见\n"
        "  tests/test_repo_root_gets_no_runtime_dirs.py 开头（坏回复的根 / 进程缺省工作区）\n"
        "  与 tests/test_cli_console_encoding.py（`cli tools` 只读普查不许建工作区）。\n")
    for nodeid, why in _ROOTDIRS_OFFENDERS.items():
        sys.stderr.write(f"  肇事者（本来就红、逐条读数见下）：{nodeid}\n{why}")
    session.exitstatus = 1

#: 族 ⇒ 正文本目录（2026-11-22 落点规范；夹具共用，避免各文件抄一份字面量）。
_MSS_DIR_OF: dict[str, str] = {
    "f-proof": "manuscripts/F", "b-proof": "manuscripts/B",
    "e-proof": "manuscripts/E", "e-num": "manuscripts/E",
}


def mss_dir(family: object) -> str:
    """族 ⇒ 目录；未知族 ⇒ 空串（不猜一个目录出来）。"""
    return _MSS_DIR_OF.get(str(family or "").strip(), "")
