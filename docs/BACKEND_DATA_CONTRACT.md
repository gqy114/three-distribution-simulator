# 后端数据契约

版本：`1.0`
状态：待审查。本文定义 Python 聚合与 JSON 序列化接口，不建立 HTTP 服务。

## 1. 运行入口和范围

```python
from backend.grouping import GroupingConfig
from backend.serialization import build_comparison_payload, serialize_comparison

grouping = GroupingConfig(
    mode="fixed_initial",
    income_measure="annual_income",
    update_timing="each_snapshot",
)
payload = build_comparison_payload(
    households,
    opening_accounts,
    baseline_scenario,
    policy_scenario,
    intervention_year=15,
    grouping=grouping,
)
```

`households`、情景、账户余额、分组配置和必要收入口径均由调用方提供。模块不建立 HTTP 服务，不生成正式家庭样本，也不为待老师确认参数设置默认值。

主要入口：

| 模块 | 调用 | 用途 |
| --- | --- | --- |
| `backend.statistics` | `aggregate_snapshot()`、`aggregate_result()`、`statistics_timeline()` | 加权快照与年度统计 |
| `backend.grouping` | `GroupingConfig`、`build_group_history()`、`mobility_between()` | 统计分组及5×5流动矩阵 |
| `backend.policy_analysis` | `analyze_policy()`、`government_and_charity_details()` | 同年同组政策效果、资金对账和敏感性诊断 |
| `backend.serialization` | `build_comparison_payload()`、`serialize_comparison()` | 聚合 JSON 数据契约 |
| `backend.importers` | `load_households_csv()`、`load_households_json()` | 读取用户提供的初始家庭数据 |

## 2. 时间及情景语义

- 0 年是调用方提供的初始家庭状态；第 1～N 年是年末快照。
- 50 年仿真输出第 0～50 年，共 51 个快照。
- 第 0 年不产生年度收入、消费、所得税、捐赠和转移；对应指标为 `available: false`，不是数值零。
- 第 1～N 年必须提供完整的家庭年度流量。若快照混入缺少年度流量的家庭行，收入、消费、税、捐赠和转移的总体及分组指标均返回 `available: false` 和原因，不忽略缺失行，也不把缺失值当作零。
- `baseline` 为基准情景，`intervention` 为政策干预情景。
- 后端 `intervention_year=N` 表示快照年份 `year <= N` 采用基准规则；第 `N+1` 年年末是首个允许受政策影响的快照。前端沿用同一参照年份，不再加减一年；`N=50` 时观测期内无政策效果。
- 入口会验证政策干预前两条结果路径完全一致。政策效果按“政策干预情景 − 基准情景”计算。

## 3. 单位和金额口径

顶层 `units` 与当前前端适配器兼容：

| 键 | 值 | 含义 |
| --- | --- | --- |
| `money` | `wan-yuan` | 图表简表中的金额以万元显示 |
| `shares` | `ratio` | 占比以 0～1 比率表示 |
| `taxRates` | `ratio` | 税率为 0～1 比率 |
| `households` | `household` | 家庭/户数 |
| `population` | `person` | 加权人口数 |
| `policyShareEffects` | `percentage_point` | 占比政策效果以百分点表示 |

扩展统计指标逐项带单位。储蓄、固定资产、总资产、负债、净财富和账户余额为年末存量（`CNY`）；收入、消费、税、捐赠及转移为年度流量（`CNY/year`）；户均年收入为 `CNY/household/year`；户均净财富为 `CNY/household`。JSON 中金额不统一转换为“元/户”。

`totalAssets` / 图表兼容字段 `assets` 指家庭储蓄加固定资产的**总资产**，不扣负债；`netWealth` 指总资产减负债。`wealthShare` 与图二的份额基于净财富，分母为总净财富；其单位、定义及可视化状态均显式提供，不能把净财富写成 GDP 或总资产。

GDP 没有独立模型，`gdp` 返回 `available: false` 和原因。总量折线的当前可用指标是家庭总资产，定义和单位由 `totalIndicator` 声明。

## 4. JSON 总体结构

`serialize_comparison()` 返回 JSON 字符串；`build_comparison_payload()` 返回等价 Python 字典。顶层字段：

| 字段 | 说明 |
| --- | --- |
| `contractVersion` | 契约版本，当前为 `1.0` |
| `units` | 简表显示单位 |
| `time` | 时间范围、快照数量和后端政策年份语义 |
| `groupDefinitions` | 五组稳定机器标识、两位编码及中文标签 |
| `totalIndicator` | 家庭总资产总量指标定义 |
| `gdp` | 明确标为不可用 |
| `initialAccounts` | 三类期初账户余额 |
| `baseline`、`intervention` | 同长度情景序列；每项均含同年、同分组的三图数据 |
| `policyEffects` | 初始阶层追踪和当前阶层比较两种口径 |
| `funding` | 两条情景的逐年政府与公益账户明细 |
| `diagnostics` | 有证据支撑的政策敏感性提示 |

序列化仅输出聚合结果，不传输家庭 ID 或逐户数据。`json.dumps(..., allow_nan=False)` 拒绝 NaN 和 Infinity。数值零仍是有效的 `value: 0`；不可用数值使用 `value: null`、`available: false` 及 `reason`。

## 5. 图表数据

### 图一：总量趋势和五组结构

每个情景快照提供：

- `year`、`totalAssets`（万元）、`totalHouseholds`（按户权重加总）。
- `totalPopulation`、`totalNetWealth`、`totalIncome`、各资产负债存量及年度流量。
- 五组 `groups`。每组兼容字段 `code`、`label`、`assets`、`wealthShare`、`households`、`householdShare`，另含人口、净财富、收入、税、捐赠和转移汇总。
- `wealthShareBasis: "net_wealth"` 与 `wealthSharesVisualizable`。

### 图二：净财富占比

`charts.wealth` 包含年份、净财富分母、五组总净财富和占比。图一同年 `groups[*].wealthShare` 与图二 `groups[*].share.value` 使用同一统计值。分母为零或负数时占比不可用；存在负净财富组时 `visualizable` 为 false，不把负值截断为正常蛋糕图。相应兼容字段为 `null` 并给出原因，前端应进入数据不可用态，而不是把 `null` 替换成零。

### 图三：人口和家庭数量

`charts.population` 提供同年五组的加权人口数/占比和加权家庭数/占比，并附分组方法、统计收入口径、更新时间、实际比例、目标比例及偏差。人口数按 `people × household.weight` 求和；户数按 `household.weight` 求和，两者不混用。

## 6. 统计值和边界状态

`backend.statistics.Metric` 的 JSON 形式：

```json
{"value": null, "unit": "CNY/year", "available": false, "reason": "第0年为初始快照，年度流量尚未发生"}
```

- 所有组的计数与金额均使用样本权重。空组的样本数和加权数量为 0；无加权家庭分母时户均数不可用。
- 收入或净财富总量分母为零时，相应占比不可用；负净财富分母也不可用。存在负净财富组或负收入组时，相应构成占比整体不可用。不会强制归一化。
- 当净财富合计为正但个别组净财富为负时，统计层保留有符号净财富总额，但五组财富占比均标为不可用，图表契约标注不可视化；不把负值裁成 0。
- 权重、数值或汇总出现非有限值时拒绝计算或序列化，不返回成功形状的替代结果。

## 7. 动态分组与迁移矩阵

`GroupingConfig` 必须显式指定 `mode`、`income_measure` 和 `update_timing`。可选模式：

| 模式 | 必需项 | 处理 |
| --- | --- | --- |
| `fixed_initial` | 初始 `HouseholdAgent.group` | 统计组固定为初始组 |
| `fixed_threshold` | 四个有限、严格递增的 `thresholds` 和 `tie_method` | 等于边界时按 `lower` 或 `upper` 显式归组 |
| `weighted_quantile` | 五个正 `target_shares`（和为1）、`quantile_weight`、`tie_method` | 按户权重或人口权重排序，整户分组；不拆分同收入家庭 |

老师提供的是五组比例参考区间，不是最终比例。加权分位不填充默认比例，不把输入目标归一化。实际比例及相对目标的偏差由结果记录。同收入家庭作为一个权重块处理，按该块累计权重中点落组；中点恰落在目标边界时，才用 `tie_method` 的 `lower`/`upper` 决定边界归属。动态模式第 0 年需要调用方提供对应收入值；年末更新使用 `HouseholdYear.income`。`update_timing` 只能明确选 `each_snapshot` 或 `initial_only`。

`GroupSnapshot.households` 同时保存 `initial_group`、统计分析用 `current_group`。统计分组不改变仿真内原始 `group`，因此不会改变税收、社保资格、捐赠资格或初始负债。

`mobility_between(history, households, from_year, to_year)` 以稳定家庭 ID 生成 5×5 矩阵；行是来源组、列是目标组。分别提供加权家庭数量和加权人口数量，并计算上移、下移、保持不变的数量和占总体比例。固定初始分组时矩阵仅有对角线非零。

## 8. 政策效果、资金和诊断

`policyEffects.initial_group` 跟踪同一批初始家庭；`policyEffects.current_group` 按各情景当年统计分组汇总。二者分开标注，以免把成员变化误读为同一批家庭的财富变化。金额总量与户均金额分开；占比差为政策干预情景减基准情景，单位 `percentage_point`。旧版 `pp` 仅迁移名称，数值无需换算。

政府账户逐年披露税收、税收新增专项额度、期初专项余额、专项可用资金、按标准计算需求、实际给付、实际受益户数及加权户数、资金不足、专项结余和其他政府余额。公益账户披露期初余额、捐赠、家庭到账、当前模型支持的其他支出及结余。当前仿真器未实现家庭以外公益项目支出；该项模型内为零，不新增支出路径。资金明细通过账户等式复核，不创建财政资金或兜底来源。

诊断使用稳定 `code`，并包含年份、解释和输入/结果证据。涵盖政策尚未生效、观测期内无政策效果、无低收入受益户、无高收入捐赠户、专项预算不足、全额补发抵消给付标准调整、参数变更未改变对应逐户结果、收入未进入变化税率所影响的区间。变化参数按年核对实际税档；`donation_amount` 基准函数变化和 `tax_threshold_schedule` 年度税档变化即使未改变当年逐户结果，也会产生 `parameter_no_effect`。

## 9. 初始家庭文件导入

CSV 使用以下唯一表头；JSON 使用顶层对象数组。两种格式均要求字段齐全，不接受额外列/字段：

`household_id, initial_group, people, weight, labor0, savings, fixed_assets, epsilon`

导入函数必须显式传 `debt_half_width`，并复用现有 `initial_debt()` 验证。家庭 ID 唯一；组别有效；人口为正整数；权重有限且为正；劳动收入、储蓄及固定资产有限且非负；负债扰动须符合既有边界。低收入和高收入户的非法负债扰动会报告具体文件、行、字段及原因。输入错误抛出 `HouseholdDataError`，不构造部分成功样本。

导入器不推断收入与财富联合分布、不生成正式样本。当前 JSON 导入器要求顶层数组，以便定位每个家庭对象的实际文件行号。

## 10. 前端兼容边界

`baseline` 和 `intervention` 保留 PR #3 `YearFrame` 使用的键名及单位：`year`、`totalAssets`、`totalHouseholds`，以及各组 `code`、`assets`、`wealthShare`、`households`、`householdShare`。附加字段不会修改前端源码。

现有前端适配器要求简表图表数值为有限数字。因此当财富份额没有经济含义时，序列中的份额明确为 `null`，严格适配应失败并让正式界面显示“数据不可用”；集成时需确保页面在此情形检查 `wealthSharesVisualizable` 并 fail closed，不得填零。GDP 保持不可用，不以家庭总资产或收入代替。

传导字段如 `groups[*].savings` 使用 `Metric` 对象。前端适配器按字段校验单位，将 `CNY` / `CNY/year` 的金额值换算为 `wan-yuan` / `wan-yuan/year` 写入 UI 数值字段；比率保持 `ratio`。原始 `Metric` 对象和单位保留，`available: false` 转为 `null`，不补零。

## 11. 第三阶段 P0 附加字段（2026-12-16）

| 位置 | 字段 | 单位 | 说明 |
| --- | --- | --- | --- |
| 快照 | `wealthBasis` | — | 恒为 `net_wealth`；图表金额、占比与政策差值均按此口径 |
| 快照 | `totalAssetsBasis` | — | `gross_assets`，即 `totalAssets` 为总资产（万元） |
| 快照 | `totalNetWealthWan` | 万元 | 净财富合计 |
| 每组 | `assetsBasis` | — | 恒为 `gross_assets` |
| 每组 | `grossAssetsWan` | 万元 | 总资产（不扣负债） |
| 每组 | `netWealthWan` | 万元 | 净财富（扣负债） |
| 每组 | `populationAvailable`、`populationReason` | — | 人口数是否可用及原因 |
| 每组 | `populationShareAvailable`、`populationShareReason` | — | 人口占比是否可用及原因 |

**前端义务**

1. 金额指标以 Metric 对象出现：`{"value", "unit", "available", "reason"}`。适配层必须读取该结构，
   不能假定是数字；按字段验证 `unit` 并将 CNY 金额换算为前端万元单位；`available=false`
   转为 `null` 并进入“数据不可用”态，不得填 0。原始 Metric 保留用于追溯单位和原因。
2. 本序列化器固定声明 `wealthBasis: "net_wealth"`。每组必须有 `netWealthWan`，每个快照必须有
   `totalNetWealthWan`；缺失时拒绝适配。金额、占比、总量缩放与政策差值均使用净财富口径，
   不回退到总资产。
3. 图三宽度按 `populationShare`；缺失时显示不可用，不得回退 `householdShare`。
   户数 `households` 与 `householdShare` 只能作为辅助信息并列展示。
4. 年份语义：快照 `year = 0..years`；政策干预首个可能影响的快照为 `intervention_year + 1`，
   前后端只换算一次。

## 12. 第三阶段补充（2026-12-16）

- 快照新增 `taxThresholds`：该年末快照实际使用的四个所得税档门槛（元，`[b1,b2,b3,b4]`）；
  第 0 年初始状态不涉税，为 `null`；政策生效前的年份按基准情景阈值记录，以后按当年实际
  生效情景（基准或政策）记录。动态税档由 `Scenario.tax_threshold_schedule` 提供，
  固定配置时每年等于 `rules.thresholds`。
- 分组快照 `grouping.thresholds` 记录该年实际使用的收入阶层阈值；动态序列由
  `GroupingConfig.threshold_schedule` 提供，`grouping.mode` 等字段不变。
- 第三阶段新增的统计与实验接口（不平等指标、交互效应、批量实验、保存/导出、时点对比）
  不改变本契约的字段语义，详见 [政策实验指南](POLICY_EXPERIMENTS.md) 与
  [第三阶段报告](BACKEND_PHASE3_REPORT.md)。

## Phase 4.2.1

[联调契约](PHASE4_2_1_FRONTEND_HANDOFF.md)列出条件必填项与 11 个组级行为字段。候选年度从第 1 年开始提供 groups[].behavior。先检查 behaviorAvailable，缺失时查看 behaviorReason。推荐值只展示。
