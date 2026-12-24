# 安装与第一次运行：从 clone 到一次试运行

## 背景与最短路径

装好 agentflow 之后，第一步不应该是“真跑一趟研究”。研究跑一趟要模型 key、要花钱、要几十步；第一次接触应该先用零模型调用、零花费的几步确认三件事：包装得上、工作区建得对、收工门在这台机器上怎么读数。下面五步就是这条最短路径，工作区请用一个空目录，不要用仓库目录。

命令都在 `agentflow/` 目录下运行，并让 Python 找到源码（`PYTHONPATH=src`）；在 Windows 的 PowerShell 里另设 UTF-8 输出。

## 一、安装

前提是 Python 3.11 及以上，以及运行期依赖 `filelock` 与 `PyYAML`；操作系统以 Windows 10/11 为参考平台。模型 key 只在真跑时需要；Node.js 仅在改前端时用，Lean 仅在形式化时用，前端构建产物已入库，都不影响本节的五步。

在仓库根（`agentflow/` 的上一级）运行：

```powershell
python -m pip install -e agentflow
```

这一条会把交付物装成可编辑包并生成 `agentflow` 命令。想先确认会装什么而不落盘，可以加 `--dry-run --no-deps`；确认装的是这份源码的读数在 `python -m pip show agentflow` 的 `Editable project location` 一行。不想安装也可以直接 `$env:PYTHONPATH = "<仓库根>/agentflow/src"` 从源码树运行，只是没有 `agentflow` 这个可执行名。

## 二、确认三个入口

```powershell
python -B -m agentflow --version      # 期望：agentflow 1.0.0
```

`agentflow`、`python -m agentflow`、`python -m agentflow.cli` 三个入口逐字等价，都转到同一个 `main`（`pyproject.toml` 的 `[project.scripts]` 与 `__main__.py` 都指向它）。命令行按用途分成四组：`incubate`（孵化：`init`、`start`、`stop`、`status`、`answer`、`inbox`、`submit`、`interject`）、`inspect`（查看：`status-report`、`stats`、`evidence`、`artifacts`、`analyze`、`tools`、`cache`、`budget`、`doctor`、`verify`）、`run`（执行与维护：`topic`、`pipeline`、`run-a`、`run-b`、`run-agent`、`repair`、`rebuild`、`project`、`closing`、`reconcile-orphans`）、`serve`（服务：`web`、`demo`）。旧名（如 `init`、`status`、`closing`、`web`）仍可直接敲，与新路径逐字等价；`agentflow --help-legacy` 给出旧名到新路径的完整对照。

## 三、建一个工作区

工作区是一个任何空目录：

```powershell
python -B -m agentflow --root <工作区> init
```

`init` 只在这个目录里创建系统文件，不往工作区之外写一个字节。它生成 `data/` 下的 16 张空表（`{"schema_version": …, "rows": []}`）与 `data/events.jsonl`、`counters.json`、锁目录与 `.agentflow-workspace` 标记，并写一份给人和模型读的 `README.md`（已存在则不覆盖）。新工作区不会生成已退役的 `data/eval_results.json`。

`--root` 是全局旗标，必须写在子命令之前：`--root <工作区> status` 正确，`status --root <工作区>` 会被 argparse 拒绝（退出码 2）。不给 `--root` 时缺省是当前目录；唯一的例外是只开网页或不带任务的 `start --watch`，它们会找当前目录下最近的已初始化工作区。

## 四、第一次试运行

```powershell
python -B -m agentflow --root <工作区> start --task "研究一个有限群的问题" --dry-run
```

这是真正不写盘、不调模型的一步。`--dry-run` 会把将要发生的事逐项列出：缺省 `--mode auto` 会把任务投给 M，进入 `research`（十角色循环）；列出了模型（缺省 `deepseek-flash` 与端点）、预算（不给 `--budget-usd` 时这个模式没有缺省上限）、Lean 开关（默认关，来源记作 settings）、M 可以召唤的角色（A、B、C、D、E、G、H）以及会写入哪些路径。跑完 `Test-Path <工作区>\projects` 应当仍为 False，说明试运行确实一个字节都没写。

`--mode` 的合法值是 `auto`、`topic`、`role`、`research`、`project`、`cold`、`warm`，缺省 `auto`；`research` 仍然有效，是十角色循环的写法。`--lean` 在 `topic`、`role`/`research`、`project` 三档有效；只开单个角色的 `run-agent` 不接受它，智能体循环要开 Lean 请用环境变量 `AGENTFLOW_LEAN_ENABLED=1` 或设置文件 `toolchain.lean_enabled`（见 [`LEAN-MODES.md`](LEAN-MODES.md)）。

## 五、读记录：空工作区的基线

```powershell
python -B -m agentflow --root <工作区> status
```

输出逐行列出 16 张在用表的行数与摘要，最后一行是 `events` 追加日志；空工作区里的 16 张表都是 0 行。`events` 不是表，是追加式事件流。

```powershell
python -B -m agentflow --root <工作区> inspect stats gates
python -B -m agentflow --root <工作区> run closing --no-index
```

对空工作区，八格的读数是 `substance=fail`、`delivery` 与 `user_pending` 因为这次调用没有会话身份（没给 `--sid`）是 `unknown`、`acceptance` 与 `artifact_ledger` 因为没给项目根是 `unknown`、`contradictions`、`load_bearing`、`literature_pending` 因为没有可判对象是 `na`；没有一格是 `pass`。所以收工结论是 `unknown`，退出码 2：`--no-index` 让它只读、不写索引。空工作区收工故意以 2 结束——没有可判对象时，“没查成”不能写成“通过”。

## 六、配置模型（真跑前）

上面五步都不需要模型 key。要从 `--dry-run` 走到真跑，给模型网关提供凭据即可；优先级是 **环境变量 > `settings.json` > 内置默认**（`modelgw.py::spec_from_env`、`settings.py`）：

```powershell
$env:AGENTFLOW_MODEL_API_KEY = "<your key>"
# 可选：端点与模型名（不给就用内置默认）
$env:AGENTFLOW_MODEL_BASE_URL = "https://api.deepseek.com/v1"   # 默认值
$env:AGENTFLOW_MODEL_NAME = "deepseek-flash"                    # 默认值
python -B -m agentflow inspect doctor   # 免费：看本机 key/工具链是否就绪（0 全齐 / 1 有缺 / 2 没查成）
```

- 环境变量：`AGENTFLOW_MODEL_API_KEY`（密钥）、`AGENTFLOW_MODEL_BASE_URL`（缺省 `https://api.deepseek.com/v1`）、`AGENTFLOW_MODEL_NAME`（缺省 `deepseek-flash`）；另有 `AGENTFLOW_MODEL_TIMEOUT_SEC`、`AGENTFLOW_MODEL_MAX_RETRIES`、`AGENTFLOW_MODEL_REASONING_EFFORT`、`AGENTFLOW_MODEL_TEMPERATURE`（`modelgw.py` 的 `ENV_*`）。
- 也可以写到机器级 `agentflow/settings.json`（模板 `agentflow/settings.example.json`；该文件被 `.gitignore` 忽略，可用 `AGENTFLOW_SETTINGS` 指定路径）：`model.{api_key,base_url,name,vendor,reasoning_effort,temperature}`，或按角色 `models.<角色>.<键>`；设置里写 `api_key` 有落盘/误提交风险，读数只回显 `***`，优先用环境变量。
- `--model` 只覆盖**模型名**；key/base_url 仍来自环境或设置。网页「本机」页也可写设置（`POST /api/settings`，`api_key` 只写不读）。
- 没有 key 时真跑会以退出码 `2` 明说「没接模型」，不是崩溃，也不是 `0`；`--dry-run` 仍可正常看计划。

## 七、下一步

| 想做的事 | 去看 |
|---|---|
| 真跑一趟（需要 key，会花钱） | `agentflow start --task "…"`；`--dry-run` 先看计划，预算通过 `--budget-usd` 给出 |
| 体检这台机器 | `python -B -m agentflow inspect doctor`（0 全齐 / 1 有缺 / 2 没查成） |
| 起网页 | `python -B -m agentflow --root <工作区> serve web`（旧名 `web`；缺省只读，要写加 `--allow-writes`） |
| 查限制、术语与验收 | [`LIMITS-AND-NON-GOALS.md`](LIMITS-AND-NON-GOALS.md)、[`GLOSSARY.md`](GLOSSARY.md)、[`USER-TEST.md`](USER-TEST.md) |
| 判断能不能交付 | `agentflow run closing`，读 `can_close` 与八格读数，不读 `machine_pass` |
