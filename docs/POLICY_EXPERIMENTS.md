# 政策实验与交互效应分析指南（第三阶段）

本文件说明第三阶段新增的实验能力：分层消费、动态阈值、不平等指标、二次/三次分配交互效应、
批量敏感性实验、实验保存与复现、实施时间对比和结果导出。所有参数均为**显式配置**，
不内置任何未经老师确认的经济参数；夹具与基准脚本使用虚拟测试数据，不代表现实家庭分布。

## 1. 二次分配与第三次分配交互效应（`backend/interaction_analysis.py`）

四组情景（均由同一样本、同一期初账户、同一期限与同一非实验参数驱动）：

| 情景 | 含义 |
| --- | --- |
| S0 | 维持模型基准规则（保留完整三次分配机制） |
| S2 | 仅调整二次分配政策，其他参数与基准相同 |
| S3 | 仅调整第三次分配政策，其他参数与基准相同 |
| S23 | 同时调整二次分配与第三次分配政策 |

**允许改变的参数白名单**（其他参数一旦出现即抛 `ValueError`；两组不得同时修改同一参数）：

- 二次分配 `SECONDARY_PARAMETERS`：`rates`、`thresholds`、`tax_threshold_schedule`、
  `medical_standard`、`medical_scope`、`medical_surplus`
- 第三次分配 `THIRD_PARAMETERS`：`intensity`、`donation_amount`、`charity`

政策情景一律“基准规则运行至 `intervention_year`，其后改用政策规则”；不允许借调整一项政策
关闭另一项分配机制。基准情景必须为 `five_bracket` 且社保标准为 1500（模型基准规则）。

**公式**（任意同口径指标 Z）：

- 二次分配单独效果 `E2 = Z2 − Z0`
- 第三次分配单独效果 `E3 = Z3 − Z0`
- 联合政策效果 `E23 = Z23 − Z0`
- 政策交互效应 `E_interaction = Z23 − Z2 − Z3 + Z0`

指标键与单位：`total:net_wealth`（CNY）、`<group>:net_wealth`（CNY）、
`<group>:mean_income`（CNY/household/year）、`<group>:net_wealth_share`（ratio，差值用
percentage_point）、`total:government_tax` / `total:donation` / `total:medical_transfer` /
`total:charity_transfer`（CNY/year）、`total:income_gini_pretax` /
`total:income_gini_posttax` / `total:wealth_gini`（ratio）、
`total:middle_household_share` / `total:middle_population_share`（ratio，差值用百分点）、
`total:high_low_mean_income_ratio`（ratio）。任一 Z 不可用时差值同样不可用并带原因，不补 0。

**校验**：四情景样本一致（户 ID、分组、人数、权重、基期收入、固定资产、扰动）、期限一致、
第 1 年收入一致、政策生效前（快照年 ≤ `intervention_year`）四组结果逐字段一致，否则
`interaction_from_paths` 拒绝比较。四情景完全相同或仅一项政策与基准相同时，交互效应恒为 0。

**解释边界**：交互效应只表示指标层面的非加性变化（正负不自动代表政策优劣），不是现实世界
因果关系的估计；政策效果与交互效应均不得包装成现实预测。

## 2. 批量政策敏感性实验（`backend/experiments.py`）

```python
from backend.experiments import ExperimentSpec, run_experiments

specs = (
    ExperimentSpec("e_rates", "提高税率", {"rates": (.10, .15, .25, .35, .40)}),
    ExperimentSpec("e_medical", "提高社保标准", {"medical_standard": 2000, "intervention_year": 2}),
)
results = run_experiments(
    households, accounts, baseline, specs,
    intervention_year=15, include_annual=True,
)
result = results[0]
result.changed_parameters      # 相对基准实际变化的参数
result.ineffective_parameters  # 显式给出但值与基准相同的参数
result.terminal                # 末年快照指标 + 累计税收/捐赠/社保/公益给付
result.annual                  # 可选：每年聚合指标
```

- 变更键白名单 `ALLOWED_CHANGES`：`rates`、`thresholds`、`tax_threshold_schedule`、
  `medical_standard`、`medical_scope`、`medical_surplus`、`intensity`、`donation_amount`、
  `charity`、`spending_fraction`、`wealth_basis`、`intervention_year`。
- 实验 ID 必须唯一且非空；全部情景先校验，任一项非法则整批拒绝（不产生部分结果）。
- 每个实验使用同一样本的独立副本，不共享可变状态；相同输入可复现。
- 不内置正式实验参数；捐赠金额为回调时按对象身份比较配置差异。

## 3. 实验保存与复现（`backend/experiment_store.py`）

- `ExperimentRecord` 以标准 JSON 保存（`schemaVersion = "1.0"`），字段：实验 ID/名称、
  `contractVersion`、`modelVersion`、统计口径、年限、实施年份、五级税率、完整规则与消费策略、
  所得税档时间表、分组配置、初始样本标识与 SHA-256 摘要、种子、期初账户、输出摘要。
  **不保存逐户明细**。
- 捐赠金额必须是内置 `DonationPolicy`（白名单策略 ID + 可序列化参数，如
  `DonationPolicy("constant_amount", {"amount": 2000})`，它本身可作为 `donation_amount`
  调用）；任意 Python 回调保存时抛 `UnreproducibleExperimentError`，不伪造可复现状态。
- `capture_experiment` / `save_experiment` / `load_experiment`；加载仅接受显式字段与白名单
  策略，不使用 `eval`/`exec`；未知/缺失字段、错误类型、未知策略、摘要不符均拒绝。
- `verify_sample(households, accounts)` 校验样本摘要；`rerun(...)` 重建情景并重跑，
  结果与保存前逐字一致；`build_grouping()` 还原分组配置。

## 4. 政策实施时间对比（`backend/timing_analysis.py`）

```python
from backend.timing_analysis import compare_timing

comparison = compare_timing(
    households, accounts, baseline, policy, [0, 5, 10],
    horizons=(5, 10, 20),
)
```

- 终期指标：家庭净财富总量、五组净财富占比、中等收入组人口占比、累计所得税、累计公益捐赠、
  累计社保医保给付、收入与财富基尼。
- 等持续年数数据：`equal_duration[h]` 是“首次受影响年后第 h 个年末快照”
  （快照年 = `intervention_year + h`）的同口径指标；超出观测期列入 `unavailable_horizons`，
  不外推。
- `policy_active_years_at_terminal = years − intervention_year`。终期指标同时混有持续年数
  与实施时点差异；等持续年数比较才控制持续年数。**不得据此断言“越早实施越好”**。

## 5. 结果导出（`backend/exporters.py`）

`export_experiment_bundle(directory, record=..., households=..., accounts=..., policy=...,
intervention_year=..., specs=..., secondary_changes=..., third_changes=..., group_of=...)`
导出六类文件：

| 文件 | 内容 | 结构 |
| --- | --- | --- |
| `annual_statistics.csv` | 实验 × 年份 × 指标 | `experimentId, description, year, metric, unit, value, available, reason` |
| `group_statistics.csv` | 实验 × 年份 × 五组 × `net_wealth/mean_income/net_wealth_share` | `experimentId, description, year, group, metric, unit, value, available, reason` |
| `policy_effects.csv` | 政策干预情景 − 基准情景 | `experimentId, description, year, metric, unit, baseline, baselineAvailable, intervention, interventionAvailable, effect, effectUnit, effectAvailable, effectReason` |
| `interaction_effects.csv` | 交互效应逐项 | `experimentId, description, year, metric, valueUnit, differenceUnit, baseline, baselineAvailable, eSecondary, eThird, eJoint, interaction, interactionAvailable, interactionReason` |
| `experiment_config.json` | 实验配置 | 同 `ExperimentRecord.to_dict()` |
| `aggregate_results.json` | 终期指标、政策效果、交互效应、配置汇总 | JSON，`allow_nan=False` |

约定：CSV 使用 `utf-8-sig`（中文 Excel 兼容）；不可用指标写空单元格 + `available=false` +
原因；零值写 `0` + `available=true`；缺失指标写空 + `reason=missing`；占比差值单位为
`percentage_point`；默认不导出逐户明细；不同实验的字段结构一致。

## 6. 分层消费与动态阈值（任务 7、8 摘要）

- `ConsumptionPolicy`：`uniform_fraction`（等价旧浮点 `spending_fraction`）与
  `group_fraction`（五组比例必须恰好齐全、各为 `[0,1]` 有限数）；候选机制
  `basic_plus_mpc`、`dissaving_from_savings`、`minimum_liquid_buffer` 尚未确认，仅报错不启用。
  消费按家庭初始分组，统计层重新分组不改变政策资格；五组相同比例与旧统一模式结果逐字段一致。
- 动态阈值：`Scenario.tax_threshold_schedule`（键为年末快照年份 `1..years`，必须完整覆盖）、
  `GroupingConfig.threshold_schedule`（仅 `fixed_threshold`，键为 `0..years`，与固定
  `thresholds` 二选一）。缺年、多年、非递增、非有限均报错，不自动随收入增长或延用；
  固定阈值与等值序列结果逐字段一致；快照中 `taxThresholds` 与分组 `thresholds` 记录当年实际值。

## 7. 性能基线（实测，虚拟测试数据）

脚本：`python -B scripts/benchmark_phase3.py 3000 50`（Windows 11，Python 3.14.6，本机）：

| 阶段 | 耗时 | tracemalloc 峰值 |
| --- | --- | --- |
| simulate 基准（3000 户 × 50 年） | 17.9 s | 61.5 MB |
| compare 基准 vs 政策（两条路径） | 38.0 s | 122.5 MB |
| 交互效应（四情景路径） | 161.3 s | 263.4 MB |
| 批量实验（2 个实验，含年度指标） | 80.5 s | 123.0 MB |

上述为单线程 Python 解释器下的本机实测，**未经课堂设备验证**；批量实验通过聚合指标避免
常驻逐户逐年对象，但交互效应需要同时计算四条完整路径，内存与耗时约为单路径的 4 倍。
样本为固定种子的虚拟测试数据，非真实人口或财富分布。
