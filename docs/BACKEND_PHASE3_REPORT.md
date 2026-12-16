# 第三阶段开发报告（进行中）

状态：**待审查**。本文件随提交更新，未完成项明确标注，不把计划写成已完成。

## 1. 基线与分支依赖

| 项 | 值 |
| --- | --- |
| PR #5 基线 | `codex/backend-simulation-core` = `6f6891d` |
| PR #6 基线 | `fix/pr5-pr2-pr3-contradictions-20261215` = `952fd6a`（基于 `main`，含前端 Vitest 36 项与 49 项 Python 测试） |
| PR #7 基线 | `feature/backend-statistics-and-policy-analysis` = `f0d7ec8`（**stacked on PR #5**，draft；PR #7 基于 PR #5 开发） |
| 第三阶段起点 | PR #7 = `f0d7ec8`（含 `serialization.py`、`statistics.py`、`grouping.py`、`policy_analysis.py`） |
| 修复落点 | 后端修复提交到 PR #7 分支；前端修复提交到 PR #6 分支；新增功能计划放到 `feature/backend-phase3-policy-experiments`（基于 PR #7 之后的提交） |

依赖关系：`#7 → #5`，`#6 → main`。PR #7 合并前必须先合 #5；PR #6 与 #7 都会改
`backend/README.md` 与数据契约文档，合并顺序需由负责人决定，本阶段不自行合并。

## 2. 修改与新增文件

| 文件 | 类型 | 说明 |
| --- | --- | --- |
| `backend/grouping.py` | 改 | 收入口径白名单，未实现口径拒绝 |
| `backend/simulation.py` | 改 | 年份语义注释 + `first_affected_snapshot()` |
| `backend/serialization.py` | 改 | `wealthBasis`、`grossAssetsWan`、`netWealthWan`、总资产/净财富万元字段、人口可用性字段 |
| `tests/test_backend_phase3.py` | 新增 | P0 后端回归 10 项 |
| `scripts/export_contract_fixture.py` | 新增 | 从前端可读投影生成契约夹具与摘要 |
| `tests/test_contract_fixture.py` | 新增 | 夹具防漂移：摘要与适配器所需字段（3 项） |
| `.gitignore`、`demo/index.html`、`frontend/dist/*` | 改/删索引 | 移出误入库构建产物（本地文件保留） |
| `docs/BACKEND_DATA_CONTRACT.md` | 改 | 新增第三阶段字段说明 |
| `backend/README.md` | 改 | 第三阶段口径与年份说明 |
| `docs/MODEL_ASSUMPTIONS.md` | 新增 | 已确认/未确认口径清单 |
| `docs/BACKEND_PHASE3_REPORT.md` | 新增 | 本文件 |
| pr6 分支：`frontend/src/domain/backendTimeline.ts`、`data.ts`、`DistributionCharts.tsx`、`domain/backendFixture.test.ts`、`domain/__fixtures__/backend-payload.json`、`docs/frontend-data-contract.md` | 改/新增 | 前端 P0：Metric 适配、净财富口径、人口纺锤、真实后端夹具测试 |

## 3. 各任务状态

| 任务 | 状态 | 证据 |
| --- | --- | --- |
| 1 前后端契约（Metric 对象） | 完成 | 后端 `tests/test_backend_phase3.py`；前端 `backendTimeline.ts` + `backendTimeline.test.ts` + `backendFixture.test.ts` |
| 2 总资产/净财富口径 | 完成 | 后端 `wealthBasis` 声明 + `grossAssetsWan`/`netWealthWan` 一致性测试；前端 `amountWan()` 按 `wealthBasis` 取净财富口径 |
| 3 人口结构图 | 完成 | 后端 `populationAvailable`/`populationShareAvailable`；前端纺锤宽度改用 `populationShare`，缺失显式不可用 |
| 4 income_measure | 完成 | 白名单 + 类型/空串/缺失测试 |
| 5 年份语义 | 完成（后端测试） | 0/1/15/49/50 边界测试，`first_affected_snapshot` |
| 6 构建产物 | 完成 | 提交 `chore(repo): 移出误入库的前端构建产物` |
| 7 分组异质消费 | 未开始 | 计划见 §6 |
| 8 动态阈值 | 未开始 | 计划见 §6 |
| 9 不平等指标 | 未开始 | 计划见 §6 |
| 10 交互效应 | 未开始 | 计划见 §6 |
| 11 批量实验 | 未开始 | 计划见 §6 |
| 12 实验保存 | 未开始 | 计划见 §6 |
| 13 时点对比 | 未开始 | 计划见 §6 |
| 14 导出 | 未开始 | 计划见 §6 |

## 4. 接口调用示例

```python
from backend.grouping import GroupingConfig, assign_groups
from backend.serialization import build_comparison_payload

config = GroupingConfig("fixed_initial", "annual_income", "each_snapshot")
assignments, targets, actual, deviations = assign_groups(
    households, None, config  # fixed_initial 不需要 incomes
)

payload = build_comparison_payload(
    households, accounts, baseline, policy,
    intervention_year=15, grouping=config,
)
payload["units"]["money"]                     # "wan-yuan"
payload["baseline"][16]["wealthBasis"]        # "net_wealth"
payload["baseline"][16]["groups"][0]["grossAssetsWan"]
payload["baseline"][16]["groups"][0]["netWealthWan"]
payload["baseline"][16]["groups"][0]["populationAvailable"]
```

## 5. 实际测试结果

```text
$ python -B -m unittest discover -s tests
Ran 78 tests in 4.2s
OK
$ python -m compileall -q backend reference tests scripts
(exit 0)
```

前端（pr6 分支，Windows，Node 24 / vitest 5.1.2）：

```text
npx tsc --noEmit                                   → 0
node node_modules/eslint/bin/eslint.js src ...     → 0
node node_modules/vitest/vitest.mjs run            → 8 files, 45 tests passed
node node_modules/vite/bin/vite.js build           → built in 1.1s
```

说明：`npm run` 在 Windows shim 下曾出现无输出/退出 126，以上为等价 node 入口，退出码均为 0。
夹具 `frontend/src/domain/__fixtures__/backend-payload.json` 摘要 `9fafa0b8…` 由
`scripts/export_contract_fixture.py` 生成，`tests/test_contract_fixture.py` 锁定同一摘要。

- 新增 `tests/test_backend_phase3.py` 10 项与 `tests/test_contract_fixture.py` 3 项；原 65 项全部保留并通过。
- `python -m compileall -q backend reference tests`：见最终验收记录。
- 前端修复与测试在 PR #6 分支的提交中；本分支不含前端源码。

## 6. 剩余任务（下一批）

1. **任务 7**：`backend/consumption.py` 提供 `uniform_fraction` 与 `group_fraction`，
   五组比例显式传入，缺项报错，相等时与原结果逐位一致。
2. **任务 8**：`backend/thresholds.py` 提供固定序列与逐年序列，缺失年度/非递增拒绝，
   并让税额复核与账户核算读取同年实际税档。
3. **任务 9**：`backend/inequality.py` 加权基尼（排序 + 累计权重）、五组收入/财富占比、
   中等收入户数与人口占比、高低收入比、组有效税率、组实际捐赠成本。
4. **任务 10**：`backend/interaction_analysis.py` 四情景（S0/S2/S3/S23）与
   `E_interaction = Z23 − Z2 − Z3 + Z0`，四情景同初值、同账户、同口径。
5. **任务 11**：`backend/experiments.py` 批量实验、唯一 ID、变更参数记录、可复现。
6. **任务 12–14**：实验 JSON 保存/加载（不序列化回调）、实施年份对比、CSV/JSON 导出。

## 7. 未确认参数与风险

- 未确认：2% 收益基数、家庭收入定义、阶层比例与阈值、税档门槛与步长、社保分配与结转、
  λ 与 M、消费函数、图一总量指标（见 `docs/MODEL_ASSUMPTIONS.md`）。
- 风险：PR #6 与 #7 都改 `backend/README.md` 与契约文档，合并时需人工解决冲突；
  PR #7 仍为 draft 且 stacked，先合 #5 才能合 #7。
- 风险：前端严格适配器（PR #6）当前只接受数字，遇到后端 Metric 对象会报错；
  本分支给出的字段已可用于修复，前端修复提交在 PR #6 分支。

## 8. PR 链接

- PR #5：https://github.com/gqy114/three-distribution-simulator/pull/5
- PR #6：https://github.com/gqy114/three-distribution-simulator/pull/6
- PR #7：https://github.com/gqy114/three-distribution-simulator/pull/7
