# 后端开发与验收

## 术语

- **基准情景**：维持干预前规则、政策从不调整的那条路径。
- **政策干预情景**：自 `intervention_year` 起改用另一套规则的路径。
- **政策效果**：政策干预情景减基准情景（同年同组）；占比类单位为百分点，金额类为元/户。
- **模型基准规则**：本模型采用的初始参数与规则集合，服务教学对比，不代表完整还原现实制度。
- 禁用词：未干预世界、无政策。

### 新旧术语对照

| 旧表述 | 现行表述 |
| --- | --- |
| 未干预世界 / 未干预 | 基准情景 |
| 干预 / 政策世界 | 政策干预情景 |
| A 情景「无政策」 | A 情景「基准情景」 |
| 政策前后对比 | 政策干预前后对比 |
| 政策效果 = 干预 − 未干预 | 政策效果 = 政策干预情景 − 基准情景 |
| 现行制度 / 现实制度参数 | 模型基准规则 |

完整定义与说明见根目录 `AGENTS.md` 的「术语口径」。归档材料保留旧词时须附本表。

## 仓库审查（2026-12-14）

主分支基线 5e0ae6d 含中文规格、DSH 的 reference/model.py 和 30 项参考测试。前端 PR #3 的版本 7482f35 包含 React、ECharts、情景控件与离线 HTML 构建入口；页面使用前端演示数据。主分支此前没有后端服务、持久层或前后端 API。本轮交付可直接调用的 Python 标准库领域接口。HTTP 协议、部署方式及最终生产选型留待集成阶段决定。

## 调用约定

- 从仓库根目录导入 backend.simulation。HouseholdAgent 表示样本户，必须提供唯一标识、分组、人数、户权重、基期劳动收入、储蓄、固定资产及初始负债扰动。净财富由资产减逐户债务派生。样本和三个账户期初余额由调用方提供。五级税制另需四个税档门槛。
- Rules() 表示待配置。启动前按路径校验必填字段；缺项一次列出，暂不支持的取值报错。数值 0 也须显式选择。阈值、分组及权重应附情景依据。规则的经济含义以 docs/OPEN_QUESTIONS.md 和数学审查稿为准。
- Scenario 指定年数、规则、五个边际税率、第三次分配强度和按户按年度返回基准捐赠金额（元）的纯函数。函数应可重复调用并返回相同结果，随机性在生成初始样本时解决。
- simulate(sample, accounts, baseline) 返回年度结果元组。输入样本是第 0 年快照，结果 year=1 对应首次年末。compare(sample, accounts, baseline, policy, intervention_year=15) 返回两条同期限路径；零起始的第 15 个时点切换，首次受影响的是第 16 个年末快照。现金流以元/户/年记录，余额以元表示，汇总乘户权重。
- 可执行示例在 tests/test_backend.py。用 python -B -m unittest discover -s tests -v 运行参考测试与后端测试。测试夹具中的门槛、扰动带、消费率只用于验算。

## 公式与候选规则

formulas.py 对参考内核的税额、扣除差额和逐户负债算式提供显式参数接口。工资按基期年增 5%，资产收益按期初配置的总资产或净财富计提 2%。两者逐年分别计算。参考内核的演示税档、1 个百分点调节步长、样本生成器和整条演示路径均不进入接口默认值。

### 情景选择

- Rules 请用关键字传参，两个路径都要指定 wealth_basis、debt_half_width、spending_fraction。
- `tax_schedule="no_redistribution"` 是**无再分配敏感性情景，不是基准情景**：必须传五个零税率、零捐赠强度和可调用的基准金额函数；函数不会执行，税档及给付配置可省略，三账户原余额冻结，税、捐赠、转移均为零。劳动收入、资产收益和消费仍逐年计算。单独运行敏感性实验用 `simulate()`。`compare()` 要求基准情景显式传入 `medical_standard=1500` 和 `tax_schedule="five_bracket"`，即维持干预前规则、二次与三次分配照常运行。
- `tax_schedule="five_bracket"` 要求五档严格递增，分别在 5%、10%、20%、30%、35% 上下 5 个百分点内。后端未校验步长，参考内核演示调节步长为 1 个百分点。测试夹具展示全部必填项。税基取初次收入，同年扣除不结转，捐款以捐前税后现金及储蓄为限。公益款可留存或当年等额转给低收入户。
- 每户实缴税用参考税额减跨档节税额复核。分别对比加权税额与政府及专项账户增量加社保支出、加权捐赠与公益余额增量加公益给付。另保留年度总守恒差 balance_error，浮点误差按容差检查。

### 社保医保现金给付（候选口径）

显式传 `medical_standard`（元/户/年）、`medical_scope="low"`（低收入户）和以下一种 medical_surplus。**基准情景取 1500**（模型基准规则，暂定值，不代表完整还原现实制度）；政策干预情景可覆盖，例如改为 2000 或 3000 作为课堂干预。预算为期初专项余额加实收税的 10%，其余 90% 留在政府账户。需求等于 medical_standard 乘受益户权重之和。预算不足时按代表户数均分，无受益户时全额结转。

- `carry` 按预算与需求较小值给付，余额结转。若期初为零，专项收入 46,515 元、受益户数 10，给付 15,000 元，用掉约 32.2%，结转 31,515 元。连续有盈余时余额会累积，当前没有余额上限。
- `redistribute_low` 在标准给付后将余额当年向同一批低收入户等额补发。上例每户标准 1,500 元、补发 3,151.50 元，期末专项余额为零。补发可能使总额超过暂定标准，仅供情景比较，待老师确认。

### 与前端年份的换算约定

后端 intervention_year 为先按基准结算的年数。取 0、15、50 时，在 50 年路径上首次政策干预快照分别为 1、16、期内无。若前端选的是首次受影响的年末年份 Y，传 `max(0, Y - 1)`。选 0 表示从期初启用，初始快照不改动，选 15、50 分别传 14、49。联调只换算一次。

`donation_amount(h, t)` 接收期初户和从 0 开始的绝对年度索引，不随政策切换归零。结果 year=t+1，household.savings 是年末储蓄。years=0 校验输入后 simulate 返回空元组，compare 返回两个空元组，没有年度误差记录。

### 实现边界

eligibility 和 stock_update 已移除，动态重分组与资产再配置未接线。当前候选路径固定期初阶层，消费按正资源流量乘显式比例，仅更新储蓄，固定资产和负债不变。weighted_population 按 people 乘户权重汇总，给付仍按户。其他外生收入、机构直付、实物估值、融资及其他消费机制尚未接入。样本联合分布、随机种子及分组阈值由调用方负责。

以下三项属未实现或未定口径，读接口时须按候选处理：

- **公益向家庭以外支出、机构直付未实现**：公益款只有留存与当年等额转给低收入户两条路径。若老师选择公益项目支出或政府直接向医疗机构支付，需扩展规则与测试；参考内核的 `external_charity`、`institutional_m` 是现有对照实现，不能据此认为后端已支持。
- **捐赠可动用已有储蓄**。消费只从正资源流量中列支，但捐赠上限含期初储蓄。当捐赠超过当期税后收入及转移之和时，储蓄和净财富都会下降。当前路径不允许储蓄为负，也不新增借款。
- **捐赠支付上限按捐前税**：`储蓄 + 收入 − 捐前税`，比《第一版模型口径建议回复》（PR #2，待合并）§5 的税后候选式更保守，属尚未写入决策记录的候选选择，老师确认后可能调整。

## 协作

Codex 维护公共入口、集成及测试；DSH 按根目录 AGENTS.md 和 DSH_WORKFLOW.md 独立审查。新增规则须列明确认依据或候选状态、单位、适用主体和年份，覆盖缺项拒绝、正常结算与边界。修改账户逻辑时从逐户期末财富与账户余额独立复算加权守恒。前端联调前先约定快照、分组和错误返回格式。

## 第二阶段统计与前端数据接口

第二阶段是独立于仿真引擎的分析层，不会改写 `HouseholdAgent.group`、税收资格、社保资格、捐赠资格或初始负债。接口入口：

- `backend.statistics.aggregate_snapshot()` 汇总年0初始样本或年末结果；年0年度收入、税、捐赠、消费和转移返回不可用状态，不伪造为零。年1以后的输入若缺少年度流量字段，也整体返回不可用状态，不忽略缺失家庭或按零汇总。
- `backend.grouping.GroupingConfig` 显式配置 `fixed_initial`、`fixed_threshold` 或 `weighted_quantile`。门槛、目标比例、分位权重口径、同收入边界及更新时间按模式要求提供；未配置时抛出 `ValueError`。分位分组不拆户，并返回实际比例、目标比例及偏差。
- `backend.grouping.build_group_history()` 同时保留 `initial_group` 与统计用 `current_group`；`mobility_between()` 按稳定家庭 ID 返回 5×5 加权户数及人口迁移矩阵。
- `backend.policy_analysis.analyze_policy()` 计算按初始阶层追踪和按各路径当前阶层比较的政策效果，并生成资金账户对账及可验证诊断；诊断按年识别 `donation_amount` 和 `tax_threshold_schedule` 变化未改变对应逐户结果等情况。
- `backend.serialization.build_comparison_payload()` / `serialize_comparison()` 生成聚合 JSON；不含逐户明细，不提供 HTTP 服务。合同细节见 [`docs/BACKEND_DATA_CONTRACT.md`](BACKEND_DATA_CONTRACT.md)。
- `backend.importers.load_households_csv()` / `load_households_json()` 读取外部明确提供的初始样本。JSON 为顶层对象数组；输入必须包含完整字段，不生成或推定正式样本。

示意调用（`households`、情景及账户余额须由调用方提供，不能使用未确认参数的隐式默认值）：

```python
from backend.grouping import GroupingConfig
from backend.serialization import serialize_comparison

grouping = GroupingConfig(
    mode="fixed_initial",
    income_measure="annual_income",
    update_timing="each_snapshot",
)
payload_json = serialize_comparison(
    households,
    opening_accounts,
    baseline_scenario,
    policy_scenario,
    intervention_year=15,
    grouping=grouping,
)
```

完整输入字段、单位、不可用值、年份语义和各统计指标见 [后端数据契约](../docs/BACKEND_DATA_CONTRACT.md)。本阶段新增测试使用虚拟测试夹具，不代表现实家庭分布或经老师确认的分组规则。

## 第三阶段 P0 口径（2026-12-16）

- **收入口径**：分组只实现 `annual_income`（家庭年度初次分配收入）。`GroupingConfig.check()`
  对其他取值直接拒绝，并在错误信息中列出待实现口径；不会静默改用其他字段。
- **年份语义**：年度计算索引 `t = 0..years-1`，年末快照 `year = t + 1`；第 1 个快照只含
  0 次复利，政策干预情景首个可能影响的快照为 `intervention_year + 1`。
  `simulation.first_affected_snapshot(n)` 返回 `n + 1`，与前端 `timeline.ts` 的
  `firstAffectedYear` 一致，联调时只换算一次。
- **财富口径**：`wealthBasis: "net_wealth"` 与 `totalAssetsBasis: "gross_assets"` 显式声明；
  每组同时提供 `grossAssetsWan`（总资产，万元）与 `netWealthWan`（净财富，万元），
  `wealthShare` 始终是净财富占比。同一图表的金额、占比与政策差值必须取同一口径。
- **人口字段**：`population`、`populationShare` 与 `populationAvailable`、
  `populationShareAvailable`、`populationReason` 一同输出；不可用时为 `null` 并给原因，
  前端不得把户数当人口数，也不得把不可用填成 0。
- **构建产物**：`demo/index.html` 与 `frontend/dist/` 是生成物，已移出版本库跟踪，
  本地文件与构建脚本保留。

## 第三阶段扩展（2026-12-16）

- **消费**：`backend/consumption.py` 的 `ConsumptionPolicy` 支持 `uniform_fraction` 与
  `group_fraction`；`Rules.spending_fraction` 同时接受浮点比例（旧行为逐字段不变）与策略对象。
  候选机制（基础消费+MPC、动用储蓄、最低流动资产）只报错不启用；按家庭初始分组消费。
- **动态阈值**：`backend/thresholds.py` 校验逐年序列；`Scenario.tax_threshold_schedule`
  键为快照年 `1..years`，`GroupingConfig.threshold_schedule` 键为 `0..years`；固定与等值序列
  结果一致；快照 `taxThresholds` 与分组 `thresholds` 记录实际值。
- **不平等指标**：`backend/inequality.py`（加权基尼 O(n log n)、五组收入/财富占比、中等收入组
  家庭与人口占比、高低收入比、组有效税率、组实际捐赠成本；含负财富/零分母不可用状态）。
- **交互效应**：`backend/interaction_analysis.py`（S0/S2/S3/S23 与 `E23−E2−E3` 交互项；参数
  白名单；样本/期限/生效前一致性校验）。
- **批量实验**：`backend/experiments.py`（`ExperimentSpec`、`run_experiments`，原子拒绝、
  可复现、记录变更参数、终期与年度聚合指标）。
- **保存/复现**：`backend/experiment_store.py`（标准 JSON `schemaVersion 1.0`、`DonationPolicy`
  白名单策略、任意回调抛 `UnreproducibleExperimentError`、样本 SHA-256 摘要校验、无 eval/exec）。
- **时点对比**：`backend/timing_analysis.py`（终期与等持续年数指标，超出观测期不外推）。
- **导出**：`backend/exporters.py`（六文件捆绑导出；CSV 为 utf-8-sig 长表，带 unit/available/reason）。
- 完整说明与调用示例见 [政策实验指南](../docs/POLICY_EXPERIMENTS.md)、
  [第三阶段报告](../docs/BACKEND_PHASE3_REPORT.md) 与 [模型假设清单](../docs/MODEL_ASSUMPTIONS.md)。
- 性能基线：`python -B scripts/benchmark_phase3.py 3000 50`（虚拟测试数据，结果见报告）。

## 第四阶段本地服务

批量计算使用 NumPy 2.3 至 3.0 以下，独立参考内核保留标准库。HTTP 和完整测试请在仓库根目录安装可选依赖并启动单进程服务。

```sh
python -m pip install ".[api,test]"
python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

[接入步骤](../docs/BACKEND_INTEGRATION_GUIDE.md) · [接口与时间约定](../docs/API_CONTRACT.md) · [性能记录](../docs/PERFORMANCE_REPORT.md) · [阶段报告](../docs/PHASE4_BACKEND_REPORT.md)

现有前端用参考年份 N 直接请求，首次可能受影响为 N+1，无需另作偏移。所有回调须为纯函数，外部随机性在创建家庭和年度金额序列时固定。对比、交互和批量路径可复用不可变的期初输入和已结算快照。逐户实缴税经独立分段复算，年度税档节点和最高档样点与参考内核交叉核验。

## Phase 4.2.1

[联调契约](../docs/PHASE4_2_1_FRONTEND_HANDOFF.md)列出条件必填项与 11 个组级行为字段。候选年度从第 1 年开始提供 groups[].behavior。先检查 behaviorAvailable，缺失时查看 behaviorReason。推荐值只展示。
