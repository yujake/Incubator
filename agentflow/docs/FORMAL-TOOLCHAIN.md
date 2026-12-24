# 形式化验证工具链：版本、安装与自检

## 背景与范围

本系统可以用 Lean 4 对命题做机器核验。Lean 形式化默认关闭；开关打开后，L（Lean 形式化者）用 `formal.formalize`、`formal.check_formal`、`formal.record` 三件工具落代码、核代码、记实验行。要让检查器真正跑起来，需要三件事同时成立：Lean 与 Mathlib 装到了与代码约定一致的版本；`settings.json` 里写明了它们的位置；`formalgw.check_toolchain()` 自检返回 `installed_ok`。本文说明这三件事，以及装完怎么验证。

“什么算证明”的判定不在本文展开，归 `formalgw` 与 `toolchain` 模块；版本与自检的唯一实现是 `src/agentflow/formalgw.py` 的 `check_toolchain()`，安装、模型与路径配置的唯一读口是 `src/agentflow/settings.py`。

## 一、约定版本

| 组件 | 要求 | 为什么 |
|---|---|---|
| Lean | `4.7.0`，commit `6fce8f7d5cd18a4419bca7fd51780c71c9b1cc5a` | `lean --version` 里带的是 commit 短哈希；版本号相同而 commit 不同仍算不符，只有 commit 能逐位区分两次构建 |
| Mathlib | commit `a45ae63747140c1b2cbad9d46f518015c047047a`（tag `v4.7.0`） | Mathlib 必须与 Lean 版本配对，`import Mathlib` 能否成立由这一对决定 |

四个常量 `PINNED_LEAN_VERSION`、`PINNED_LEAN_COMMIT`、`PINNED_MATHLIB_COMMIT`、`PINNED_MATHLIB_TAG` 定义在 `formalgw.py` 里，代码以它们为判据。Lean 的版本与 commit 是两条独立检查：版本号对了而 commit 不对，仍然判 `version_mismatch`。

## 二、安装

### Lean

取 Lean `v4.7.0` 的官方发行包（Windows 是 `lean-4.7.0-windows.zip`），解压到任意目录即可，不需要修改代码。装好后把落点写进 `agentflow/settings.json` 的 `toolchain.lean_bin`：值可以是 Lean 可执行文件本身，也可以是它所在的目录。临时试用也可以设环境变量 `AGENTFLOW_LEAN_BIN`，它的优先级高于设置文件。不要把某台机器的绝对路径写进代码或本文档。

### Mathlib

Mathlib 不是一堆现成的库文件，而是一个 lake 工程：需要与 Lean 配对的 commit、齐全的依赖与 `.olean` 缓存，`import Mathlib` 才成立。

1. 取 tag `v4.7.0` 的 Mathlib 源码树（`leanprover-community/mathlib4` 的 tag 归档）。
2. 按该树的 `lake-manifest.json` 取齐依赖到 `.lake/packages/`。
3. 用官方 `lake exe cache get` 取缓存并解包，或本地 `lake build Mathlib`（约一小时量级）。
4. 在工程根写入版本戳文件 `.lake/agentflow-mathlib-rev`，内容只有一行 commit：`a45ae63747140c1b2cbad9d46f518015c047047a`。解包出来的树通常没有 `.git`，没有版本元数据不等于“不知道版本”；不写这一行时检查会报 `check_failed`（未核实），既不是“没装”也不是“版本不符”。
5. 把工程根写进 `settings.json` 的 `toolchain.mathlib_root`（该目录同时含 `lakefile.lean` 与 `lean-toolchain`）；临时指定可用 `AGENTFLOW_MATHLIB_ROOT`。

### 让检查器找得到 Mathlib

`formalgw.check_lean` 默认**不注入**任何导入（`imports=()`）：源码写什么就是什么，要 `import Mathlib` 就由源码自己写，或调用方显式传 `imports=("Mathlib",)`。裸 `lean` 不会自动跑 `lake`，在非 lake 工程目录里直接运行 `lean x.lean` 可能得到 `error: unknown package 'Mathlib'`；需要 Mathlib 时让检查走工程 lake 环境（由 `toolchain` 根据 `mathlib_root` 解析 `LEAN_PATH`）。只验证内核级命题、不依赖任何库时，用 `imports=()`，不要求 Mathlib。

## 三、验证

在 `agentflow/` 下运行（`PYTHONPATH=src`，Windows 下另设 UTF-8 输出）：

```powershell
python -B -m agentflow.formalgw --toolchain
python -B -m agentflow.formalgw --toolchain --import-check
```

第一条在几秒内给出三态结论，第二条额外真跑一次 `import Mathlib`（约一分钟）。退出码是判据，不能只看文字：

| 退出码 | 结论 | 处置 |
|---|---|---|
| 0 | `installed_ok` | 已安装且版本与约定逐位一致，可以使用 |
| 2 | `not_installed` | 没装，按第二节安装 |
| 3 | `version_mismatch` | 装了但版本不符，换版本（不是重装，也不是继续用） |
| 4 | `check_failed` | 探测没做成，属于“没查成”，不能读成上面任何一种 |
| 1 | 自检失败 | 本模块的某条自检没通过，必须有人检查 |

`not_installed` 与 `version_mismatch` 的处置方向相反，不能折叠成一个“能用/不能用”；`check_failed` 是没查成，借用任何一态都是假话。

## 四、检查失败怎么读

`formalgw.check_lean` 把结果分成受控状态：`verified`、`compile_error`、`uses_sorry`、`extra_axioms`、`decl_mismatch`、`timeout`、`import_unavailable`、`no_backend`、`tool_crashed`、`source_unreadable`、`lean_disabled`。其中有两组必须分清：

- `import_unavailable` 表示库不可得，编译根本没有开始；`compile_error` 表示查过了、没通过。前者要装库或换 import，后者要改数学或代码，处置不同，不能把前者说成后者。
- `no_backend`、`tool_crashed`、`timeout`、`source_unreadable` 都是“没查成”的具体原因，不等于命题不成立。

## 五、设置文件

工具链位置、模型 key 与各类开关都写在机器级设置文件里，不写进代码和文档。默认落点是 `agentflow/settings.json`（`src/` 的上一级），可用环境变量 `AGENTFLOW_SETTINGS=<路径>` 指到别处；文件不存在时使用内置默认值，这是正常形态而不是错误；解析失败时报出真实错误（JSON 语法错误带行列号，“合法 JSON 但不是对象”是另一种错）。`settings.example.json` 给出示例，其中的 `api_key` 是空串。

| 段落 | 键 | 含义 |
|---|---|---|
| `toolchain` | `lean_bin` | Lean 可执行文件或它所在的目录 |
| `toolchain` | `mathlib_root` | Mathlib 工程根（同时含 `lakefile.lean` 与 `lean-toolchain`） |
| `toolchain` | `coq_bin` / `isabelle_bin` | Coq / Isabelle 的同类落点 |
| `toolchain` | `lean_enabled` | Lean 开关，缺省 `false`；也可用环境变量 `AGENTFLOW_LEAN_ENABLED` 设置 |
| `model` | `api_key` | 模型 API key |
| `model` | `base_url` / `name` | 端点与模型名，留空则用内置默认 |
| `model` | `reasoning_effort` | `off` / `low` / `high` / `max`，留空用缺省 `high`；词表外的值在构造配置时当场报错 |

优先级只有一条：环境变量 > 设置文件 > 内置默认与自动探测。`ModelSpec.key_source` 记录 key 取自 `env`、`settings` 还是空串，`redacted()` 只显示 `***` 或是否已配置，任何打印与读数都不回显 key；真正的 `settings.json` 被 `.gitignore` 排除，仓库里只有空 key 的示例。

## 六、当前参考机器的读数（观测，不是要求）

在本机按上面的命令实际运行，读数为 `status=installed_ok`：Lean 为 `4.7.0`（commit `6fce8f7d5cd1`），Mathlib 的 commit 与约定一致。落点由本机 `settings.json` 的 `toolchain.lean_bin` 与 `toolchain.mathlib_root` 给出，换一台机器只需改设置文件，代码与文档不必改。
