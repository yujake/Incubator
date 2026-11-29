# tests/ —— 判据（pytest）

> 这个仓库的测试不是"覆盖率工具"，是**判据**：它们大量断言"框架拒绝什么"，
> 而不只是"它能产出什么"。一条判据红，通常意味着某个承诺破了，不是"跑挂了"。

## 谁读

改代码的人（先跑相关文件，再跑全量）、CI、以及要复核"这件事到底有没有判据盯着"的人。

## 里面是什么

| 路径 | 是什么 | 谁生成 |
|---|---|---|
| `test_*.py` | 判据本体。一个文件通常盯一件事；文件名就是它的主题 | 人 |
| `conftest.py` | 公共 fixture 与环境钉桩：把 `src/` 注入 `sys.path`、把临时根钉到可写目录、设置文件钉到不存在、模型事实类环境变量清干净 | 人 |
| `golden/` | **冻结快照**（禁改区，FC-27 的 eval-criteria）。见 [`golden/README.md`](golden/README.md) | 生成（见那份 README） |
| `fixtures/` | 判据用的夹具素材（PDF、行数据、基线 json）；`98b_replay/` 是一份可重放的旧工作区，见 [`fixtures/98b_replay/README.md`](fixtures/98b_replay/README.md) | 人 + 历史导出 |
| `_skeleton.py` / `_*.py` 辅助 | 测试辅助（例如 `docs/INDEX.md` 的"账骨架"渲染） | 人 |
| `paperfixture.py` / `rehearsal_contract.py` / `nodejs.py` / `demo_dataset_helper.py` | 判据辅助（论文夹具、彩排契约、node 探测、演示数据集构造）；都不是判据本体，`test_*.py` 才是 | 人 |

## 怎么用（在 `agentflow/` 下）

```powershell
# 先跑相关的单文件（秒级 / 十几秒）
python -m pytest -q tests/test_user_quickstart.py
python -m pytest -q tests/test_lean_modes_matrix.py

# 全量：默认排除 network 与 browser（pyproject 的 addopts），仍然很慢
python -m pytest -q

# 看当次到底收集了多少条（不真跑）
python -m pytest --collect-only -q

# 显式跑联网那批（要网、可能要 key）
python -m pytest -q -m network

# 分 N 路并行跑全量，把分块/命令/红一起落盘
python scripts/pytest_all.py --jobs 4
```

## 规约（写判据的人读）

- **不许 `skip` / `xfail` / 放宽断言**来让门变绿（`AGENTS.md` R4：门是底线，不是目标）。
  确实跑不了的环境差异要"红着说明"或"记 `unknown`"，不是静默跳过。
- **反真空**：判据要证明"它真的会红"（负控注入），否则一条永远绿的断言没有意义。
  仓库里大量判据自带负控，照那个形状写。
- **一次性探针放 `temp/`**（R2）；**会被重跑第二次的**放 `scripts/`（带 `--help` 与退出码）。

## 邻居

上游：`src/agentflow/`（被测对象）。下游：`scripts/noai_gate.py` 与 `tools/release_all.py`
（发布门会跑这里的一批）。判据与代码冲突时**以代码为准**，但若代码与规范冲突，是规范的 bug
（处置见 `docs/DEVELOPMENT-SPEC.md` §12）。
