# 第三阶段开发报告

状态：**待审查**。本文件随提交更新；测试结果为实际运行输出，未伪造。

## 1. 基线与分支依赖

| 项 | 值 |
| --- | --- |
| PR #5 基线 | `codex/backend-simulation-core` = `6f6891d` |
| PR #6 分支 | `fix/pr5-pr2-pr3-contradictions-20261215`（前端界面与适配器；已更新至 `d9993d8`，包含本轮 P0 前端修复及后续 3 个提交） |
| PR #7 分支 | `feature/backend-statistics-and-policy-analysis`（后端统计与序列化；基于 PR #5，draft；本轮更新至 `283cb64`，包含 P0 后端修复、契约夹具与跨 PR CI） |
| 第三阶段新分支 | `feature/backend-phase3-policy-experiments`：基于 PR #7 `283cb64`（已合并最新 PR #7 提交），实现任务 7–14 与文档 |
| 修复落点 | 前端修复提交在 PR #6；后端 P0、契约字段与集成 CI 提交在 PR #7；新增第三阶段功能在独立分支，等待负责人决定合并顺序 |

依赖关系：`#7 → #5`；`#6 → main`。PR #7 与 PR #6 的跨 PR CI 会检出 PR #6 分支执行真实 JSON 适配测试。
本阶段未合并任何 PR、未推送 main、未 force push、未重写共享分支历史。

## 2. 修改与新增文件

**PR #6 分支（前端 P0）**
- `frontend/src/domain/backendTimeline.ts`：读取 Metric 对象（保留 unit/available/reason），不可用不补 0，校验单位与财富/资产口径，透传人口与净财富字段。
- `frontend/src/DistributionCharts.tsx`、`frontend/src/data.ts`：图二金额/占比/差值按 `wealthBasis` 取净财富口径；图三纺锤按 `populationShare`，人口不可用时显示不可用而非回退户数；新增 `DistributionCharts.test.tsx`。
- `frontend/src/domain/__fixtures__/backend-payload.json`、`backendFixture.test.ts`、`docs/frontend-data-contract.md`：真实后端夹具与字段文档。

**PR #7 分支（后端 P0 与集成）**
- `backend/simulation.py`、`grouping.py`、`serialization.py`、`policy_analysis.py`：`income_measure` 白名单；年份语义 `first_affected_snapshot`；`wealthBasis`、`grossAssetsWan`、`netWealthWan`、人口可用性与 `taxThresholds` 字段。
- `scripts/export_contract_fixture.py`、`tests/test_contract_fixture.py`、`.github/workflows/tests.yml`：正式序列化 JSON 夹具、摘要防漂移、跨 PR 前端适配 CI。
- `docs/BACKEND_DATA_CONTRACT.md`、`docs/MODEL_ASSUMPTIONS.md`、`backend/README.md`、`demo/index.html`、`frontend/dist/*`（移出跟踪，本地保留）。

**第三阶段分支（任务 7–14，新增）**
- `backend/consumption.py`：`ConsumptionPolicy`（uniform/group，候选机制拒绝）。
- `backend/thresholds.py`：税档与收入阶层阈值时间序列规范化与校验。
- `backend/inequality.py`：加权基尼、五组占比、中等收入占比、高低收入比、组有效税率、实际捐赠成本。
- `backend/interaction_analysis.py`：S0/S2/S3/S23 四情景与交互效应。
- `backend/experiments.py`：批量实验与终期/年度聚合指标。
- `backend/experiment_store.py`：实验 JSON 保存/加载/复现、`DonationPolicy`、样本摘要。
- `backend/timing_analysis.py`：政策实施时间对比与等持续年数数据。
- `backend/exporters.py`：CSV/JSON 导出与六文件捆绑导出。
- `scripts/benchmark_phase3.py`：性能基线（虚拟测试数据）。
- `tests/test_backend_phase3.py`（10）、`tests/test_contract_fixture.py`（3）、`tests/test_backend_phase3_ext.py`（47）。
- `docs/POLICY_EXPERIMENTS.md`、`docs/BACKEND_PHASE3_REPORT.md`、`docs/MODEL_ASSUMPTIONS.md`、`backend/README.md`、`docs/BACKEND_DATA_CONTRACT.md` 更新。

## 3. 各任务状态

| 任务 | 状态 | 证据 |
| --- | --- | --- |
| 1 前后端契约（Metric 对象） | 完成，本地跨 PR 验证通过 | 后端 `test_backend_phase3.py`；前端适配器读取对象并校验单位；正式序列化 JSON 集成模式 49 项通过（PR #6 后续提交；CI 跨 PR job 通过） |
| 2 总资产/净财富口径 | 完成 | 后端 `wealthBasis` + `grossAssetsWan`/`netWealthWan` 一致性测试；前端蛋糕图金额、占比与总量缩放统一为净财富 |
| 3 人口结构图 | 完成 | 后端 `populationAvailable`/`populationShareAvailable`；纺锤只按 `populationShare`，缺失显示不可用、不回退户数 |
| 4 `income_measure` | 完成 | 白名单拒绝空串/空白/未知/非字符串/缺失；`annual_income` 参与计算 |
| 5 年份语义 | 完成 | `first_affected_snapshot` 与 0/1/15/49/50 边界测试；前后端一致，无二次加减 |
| 6 构建产物 | 完成 | `demo/index.html`、`frontend/dist/*` 已停止跟踪，本地文件与源码保留 |
| 7 分组异质消费 | 完成 | `consumption.py` + 6 项测试（统一=五组相同、按初始分组、非法配置、资格不变） |
| 8 动态阈值 | 完成 | `thresholds.py` + 9 项测试（缺年/非递增、固定=等值序列、逐年税务与审计、独立性、记录） |
| 9 不平等指标 | 完成 | `inequality.py` + 9 项测试（手工基尼、加权=展开、负财富不可用、跨档捐赠成本） |
| 10 交互效应 | 完成 | `interaction_analysis.py` + 7 项测试（相同=0、单政策=0、手工非零、样本/期限/生效前校验） |
| 11 批量实验 | 完成 | `experiments.py` + 6 项测试（批量=逐个、可复现、变更参数、原子拒绝、年度指标） |
| 12 实验保存/复现 | 完成 | `experiment_store.py` + 4 项测试（往返、重跑一致、不可复现回调拒绝、篡改拒绝） |
| 13 时点对比 | 完成 | `timing_analysis.py` + 3 项测试 |
| 14 结果导出 | 完成 | `exporters.py` + 3 项测试（六文件、字段结构、零/不可用区分、JSON 严格） |

## 4. 接口调用示例

```python
from dataclasses import replace
from backend.consumption import ConsumptionPolicy
from backend.experiment_store import DonationPolicy, capture_experiment
from backend.experiments import ExperimentSpec, run_experiments
from backend.exporters import export_experiment_bundle
from backend.interaction_analysis import analyze_interaction
from backend.simulation import Accounts, HouseholdAgent, Rules, Scenario

rules = Rules(
    thresholds=(30000.0, 60000.0, 100000.0, 200000.0),
    wealth_basis="net", debt_half_width=0.0,
    tax_base="primary_income", deduction="same_year_no_carry",
    tax_schedule="five_bracket", medical_standard=1500,
    medical_scope="low", medical_surplus="carry", charity="cash_equal_low",
    spending_fraction=ConsumptionPolicy("group_fraction", fractions={...}),  # 五组显式比例
    donation_funding="liquid_before_deduction",
)
baseline = Scenario(
    50, rules, (.05, .10, .20, .30, .35), 0.5,
    DonationPolicy("constant_amount", {"amount": 2000}),
)
report = analyze_interaction(
    households, accounts, baseline, intervention_year=15,
    secondary_changes={"rates": (.10, .15, .25, .35, .40)},
    third_changes={"intensity": 0.8},
)
term = next(t for t in report.years[-1].terms if t.key == "total:government_tax")
term.interaction.value, term.interaction.unit  # 交互效应（CNY/year）

specs = (ExperimentSpec("e1", "提高社保标准", {"medical_standard": 2000}),)
results = run_experiments(households, accounts, baseline, specs,
                          intervention_year=15, include_annual=True)
record = capture_experiment(
    experiment_id="exp-1", name="示例", baseline=baseline,
    households=households, accounts=accounts, intervention_year=15,
)
export_experiment_bundle(
    "out", record=record, households=households, accounts=accounts,
    policy=replace(baseline, rates=(.10, .15, .25, .35, .40)),
    intervention_year=15, specs=specs,
)
```

## 5. 实际测试结果

```text
$ python -B -m unittest discover -s tests
Ran 125 tests in 19.2s
OK
$ python -m compileall -q backend reference tests scripts
(exit 0)
```

- 原 65 项参考/第二阶段测试全部保留并通过；第三阶段新增 60 项
  （`test_backend_phase3.py` 10 + `test_contract_fixture.py` 3 + `test_backend_phase3_ext.py` 47）。
- 前端（PR #6 分支，Windows，Node 24 / vitest 5.1.2）：`npm run typecheck` 0、
  `npm run lint` 0、vitest 9 文件 48 项通过 + 1 项集成用例按设计跳过；
  本地按 CI 流程用 `serialize_comparison()` 生成 2.6 MB 完整 JSON 运行适配器集成模式：
  9 文件 49 项全部通过。
- CI：PR #7 的 `frontend-contract-integration` job 与 `unittest` 通过
  （[run](https://github.com/gqy114/three-distribution-simulator/actions/runs/49832792177)；
  PR #6 的 `unittest` 通过
  [run](https://github.com/gqy114/three-distribution-simulator/actions/runs/49832244308)）。
- 夹具 `frontend/src/domain/__fixtures__/backend-payload.json` 摘要 `9fafa0b8…`
  由 `scripts/export_contract_fixture.py` 生成，`tests/test_contract_fixture.py` 锁定同一摘要。
- 说明：`npm run` 在 Windows shim 下曾出现无输出/退出 126，等价 node 入口退出码均为 0。

## 6. 性能测试结果（虚拟测试数据）

命令：`python -B scripts/benchmark_phase3.py 3000 50`
环境：Windows 11，Python 3.14.6，单线程；样本为固定种子虚拟数据，非真实分布。

| 阶段 | 耗时 | tracemalloc 峰值 |
| --- | --- | --- |
| simulate 基准（3000 户 × 50 年） | 17.9 s | 61.5 MB |
| compare 基准 vs 政策（两条路径） | 38.0 s | 122.5 MB |
| 交互效应（四情景路径） | 161.3 s | 263.4 MB |
| 批量实验（2 个实验，含年度指标） | 80.5 s | 123.0 MB |

## 7. 尚未确认的经济学参数

见 `docs/MODEL_ASSUMPTIONS.md`：2% 收益基数（总资产/净财富）、家庭收入定义（仅
`annual_income` 已实现）、五档比例与收入阈值、税档门槛与调整步长、社保受益范围与结余规则、
λ 与 M 的生成规则、公益资金最终流向、消费函数/储蓄率与负储蓄、图一总量指标、动态阈值的外部
数据来源、负财富的基尼/占比处理、交互效应的教学表述。所有未确认项均保持显式配置，未新增默认值。

## 8. 已知风险与未完成事项

1. 前端与真实后端的 HTTP 联调尚未实现（本阶段仍无 HTTP 服务层）；前端能读取后端序列化 JSON
   夹具并在非法载荷时 fail closed；生产部署、接口协议与 Mock 构建护栏待集成阶段处理。
2. 交互效应与批量实验为解释器单线程实现；3000 户 50 年交互分析约 161 秒，课堂实时交互需
   预计算或缓存。
3. PR #7 的 CI 暂时固定检出 PR #6 分支；两 PR 合并或分支名变化后，需按负责人确定的顺序更新
   或移除跨 PR job。PR #6/#7 对 `backend/README.md` 与契约文档的改动合并时可能冲突，需人工解决。
4. PR #7 仍为 draft 且基于 PR #5；合并顺序由负责人统一决定。
5. 等持续年数比较仅提供同口径数据，不构成因果结论；真实课堂投影与设备验收未验证。
6. 第三阶段 PR 已创建为 PR #8（2026-12-17），基于 `feature/backend-statistics-and-policy-analysis`，依赖 PR #5/#7 先合并。

## 9. PR 链接

- PR #5：https://github.com/gqy114/three-distribution-simulator/pull/5
- PR #6：https://github.com/gqy114/three-distribution-simulator/pull/6
- PR #7：https://github.com/gqy114/three-distribution-simulator/pull/7
- PR #8（第三阶段）：https://github.com/gqy114/three-distribution-simulator/pull/8
  分支 `feature/backend-phase3-policy-experiments` → `feature/backend-statistics-and-policy-analysis`
