# 第三阶段开发报告

状态：**待审查**。本文件随提交更新；测试结果为实际运行输出，未伪造。

## 1. 基线、分支依赖与提交

| 项 | 值 |
| --- | --- |
| PR #5 基线 | `codex/backend-simulation-core` = `6f6891d` |
| PR #6 基线 | `fix/pr5-pr2-pr3-contradictions-20261215` = `952fd6a`（基于 `main`，含前端与 12 个提交） |
| PR #7 基线 | `feature/backend-statistics-and-policy-analysis` = `f0d7ec8`（**stacked on PR #5**，draft） |
| 第三阶段新分支 | `feature/backend-phase3-policy-experiments` 基于 PR #7 推送后 head（`da72333`）：`ea9e4d9`、`bd597b9`、`7ad1bb7`、`21de199`、`da72333`、任务 7–14 与文档提交 |

依赖关系：`#7 → #5`；`#6 → main`。PR #7 合并前应先合 #5；PR #6 与 #7 都改过
`backend/README.md`/契约文档，合并顺序由负责人决定。本阶段未合并任何 PR、未推送 main、
未 force push。

**修复落点**
- 前端 P0 修复提交：PR #6 分支 `c73ca86`（`fix(frontend): 适配后端 Metric 对象、统一财富口径并改用人口绘制纺锤`）。
- 后端 P0 与新增功能：PR #7 之后的提交，合并到新分支 `feature/backend-phase3-policy-experiments`。

## 2. 修改与新增文件

| 文件 | 类型 | 说明 |
| --- | --- | --- |
| `backend/simulation.py` | 改 | `tax_threshold_schedule`、消费策略分支、`policy_path`、`validate_scenario`、`first_affected_snapshot`、`tax_thresholds_for` |
| `backend/grouping.py` | 改 | `income_measure` 白名单拒绝未实现口径；`threshold_schedule` 与 `assign_groups(..., year=)`；逐快照记录阈值 |
| `backend/policy_analysis.py` | 改 | 诊断读取同年实际税档 |
| `backend/serialization.py` | 改 | `wealthBasis`/`assetsBasis`/`grossAssetsWan`/`netWealthWan`/人口可用性/`taxThresholds` |
| `backend/consumption.py` | 新增 | `ConsumptionPolicy`（uniform/group，候选机制拒绝） |
| `backend/thresholds.py` | 新增 | 阈值时间序列规范化与校验 |
| `backend/inequality.py` | 新增 | 加权基尼、组占比、中等收入占比、高低收入比、有效税率、实际捐赠成本 |
| `backend/interaction_analysis.py` | 新增 | 四情景 S0/S2/S3/S23 与交互效应 |
| `backend/experiments.py` | 新增 | 批量实验与终期/年度聚合指标 |
| `backend/experiment_store.py` | 新增 | 实验 JSON 保存/加载/复现、`DonationPolicy`、样本摘要 |
| `backend/timing_analysis.py` | 新增 | 政策实施时间对比与等持续年数数据 |
| `backend/exporters.py` | 新增 | CSV/JSON 导出与六文件捆绑导出 |
| `scripts/export_contract_fixture.py` | 新增 | 前端契约夹具投影与摘要 |
| `scripts/benchmark_phase3.py` | 新增 | 性能基线（虚拟测试数据） |
| `tests/test_backend_phase3.py`、`tests/test_backend_phase3_ext.py`、`tests/test_contract_fixture.py` | 新增 | 第三阶段自动化测试 |
| `frontend/src/domain/backendTimeline.ts`、`data.ts`、`DistributionCharts.tsx`、`backendTimeline.test.ts`、`backendFixture.test.ts`、`domain/__fixtures__/backend-payload.json`、`docs/frontend-data-contract.md` | 改/新增（PR #6 分支） | Metric 适配、财富口径、人口纺锤、真实后端夹具测试 |
| `docs/BACKEND_DATA_CONTRACT.md` | 改 | §11 P0 字段 + §12 第三阶段接口 |
| `docs/MODEL_ASSUMPTIONS.md`、`docs/POLICY_EXPERIMENTS.md`、`docs/BACKEND_PHASE3_REPORT.md`、`backend/README.md` | 新增/改 | 假设清单、实验指南、本报告、接口说明 |

未修改：`AGENTS.md` 与四份根目录交接文档、`reference/model.py`、已确认经济规则。

## 3. 各任务状态

| 任务 | 状态 | 主要证据 |
| --- | --- | --- |
| 1 前后端契约（Metric 对象） | 完成 | 后端 `test_backend_phase3.py`；前端 `backendTimeline.ts` + 9 项新测试 + `backendFixture.test.ts`（真实后端夹具） |
| 2 总资产/净财富口径 | 完成 | `wealthBasis`+`grossAssetsWan`/`netWealthWan` 一致性测试；前端 `amountWan()`/`totalWan()` 按口径取净财富 |
| 3 人口结构图 | 完成 | 后端 `populationAvailable`/`populationShareAvailable`；前端纺锤宽度改用 `populationShare`，不可用显式提示 |
| 4 `income_measure` | 完成 | 白名单拒绝空串/空白/未知/非字符串/缺失；`annual_income` 参与计算 |
| 5 年份语义 | 完成 | `first_affected_snapshot` 与 0/1/15/49/50 边界测试；前后端一致，无二次加减 |
| 6 构建产物 | 完成 | `ea9e4d9` 移出 `demo/index.html`、`frontend/dist/*`，本地文件与源码保留 |
| 7 分层消费 | 完成 | `ConsumptionPolicy` + 6 项测试（统一=五组相同、按初始分组生效、非法配置、资格不变） |
| 8 动态阈值 | 完成 | `thresholds.py` + 9 项测试（缺年/非递增、固定=等值序列、逐年税务与审计、独立性与记录） |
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

## 5. 实际测试与验证结果

```text
$ python -B -m unittest discover -s tests
Ran 125 tests in 5.0s
OK
$ python -m compileall -q backend reference tests scripts
(exit 0)
```

- 原 65 项参考/第二阶段测试全部保留并通过；第三阶段新增 60 项
  （`test_backend_phase3.py` 10 + `test_contract_fixture.py` 3 + `test_backend_phase3_ext.py` 47）。
- 前端（PR #6 分支，Windows，Node 24 / vitest 5.1.2）：

```text
npx tsc --noEmit                                   → 0
node node_modules/eslint/bin/eslint.js src ...     → 0
node node_modules/vitest/vitest.mjs run            → 8 files, 45 tests passed
node node_modules/vite/bin/vite.js build           → built in 1.1s
```

  说明：`npm run` 在 Windows shim 下曾出现无输出/退出 126，以上为等价 node 入口，退出码均为 0。

### 前后端集成验证

- 夹具 `frontend/src/domain/__fixtures__/backend-payload.json`（193 KB，虚拟样本 3 户 × 50 年）
  由后端真实 `build_comparison_payload` 经 `scripts/export_contract_fixture.py` 投影生成，
  SHA-256 `9fafa0b81017d4e472c1d68d5222e6604298a11581ec636403b22a6de0d4abcb`。
- 前端 `backendFixture.test.ts`：夹具经 `adaptBackendTimeline` 成功解析，51 帧、Metric 对象
  转数字并保留单位、净财富口径与占比一致、人口字段/空组合法。
- 后端 `test_contract_fixture.py` 锁定同一摘要；后端改动导致夹具漂移时测试立即失败。
- 前端生产构建不再静默回退演示数据（既有测试）；Mock 仅保留在开发演示路径。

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
λ 与 M 的生成规则、公益资金最终流向、消费函数/储蓄率与负储蓄、图一总量指标、动态阈值的
外部数据来源、负财富的基尼/占比处理、交互效应的教学表述。所有未确认项均保持显式配置，
未新增默认值。

## 8. 已知风险与未完成事项

1. 前端与真实后端的 HTTP 联调尚未实现（本阶段仍无 HTTP 服务层）；前端已能读取后端序列化
   JSON 夹具并在非法载荷时 fail closed，但生产部署、接口协议与 Mock 构建护栏待集成阶段处理。
2. 交互效应与批量实验为解释器单线程实现；3000 户 50 年交互分析约 161 秒，课堂实时交互
   需预计算或缓存。
3. PR #6 与 PR #7 对 `backend/README.md` 与契约文档的改动合并时可能冲突，需人工解决；
   PR #7 仍为 draft 且依赖 PR #5。
4. 等持续年数比较仅提供同口径数据，不构成因果结论；真实课堂投影与设备验收未验证。
5. PR 创建：若本机无法创建新 PR，将在交付说明中给出 compare 链接由负责人创建。

## 9. PR 链接

- PR #5：https://github.com/gqy114/three-distribution-simulator/pull/5
- PR #6：https://github.com/gqy114/three-distribution-simulator/pull/6
- PR #7：https://github.com/gqy114/three-distribution-simulator/pull/7
- 第三阶段 PR：feature/backend-phase3-policy-experiments → 由负责人/凭据创建
  （compare：https://github.com/gqy114/three-distribution-simulator/compare/feature/backend-statistics-and-policy-analysis...feature/backend-phase3-policy-experiments）
