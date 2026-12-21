# 本地教学服务契约 · Phase 5.1

Phase 5.4B 增量见[预设 API](CLASSROOM_PRESET_API.md)和[预览部署及单位映射](PHASE54_FRONTEND_HANDOFF.md)。强度为倍数，旧界面50%应传0.5。

> Phase 5.1 沿用契约 1.0。课堂显式请求 summary，省略仍返回 full。候选行为从第 1 年开始提供，summary 有帧汇总和 11 项组级指标。 详见[前端接入手册](PHASE5_FRONTEND_INTEGRATION.md)。

启动后 GET /openapi.json 输出可生成客户端的请求 Schema，/docs 提供交互表单。响应在[原聚合契约](BACKEND_DATA_CONTRACT.md)上增补。参见[虚拟输入](../examples/phase4-test.json)与[引擎实际响应](../examples/phase4-response.json)。均为教学测试，非统计数据。

| 路径 | 方法与请求 | 返回内容 |
|---|---|---|
| /api/health | GET | 状态、版本、能力和规模限制 |
| /api/parameters | GET | 参数元数据、五个实验模板、恢复指令和测试文件来源 |
| /api/simulate | POST Run | single 数组、专项及公益流水、可选追踪 |
| /api/compare | POST Comparison | baseline、intervention、policyEffects、diagnostics、funding、interpretation |
| /api/export | POST Comparison | 同一比较结构的 UTF-8 JSON 附件 |
| /api/experiments | POST Batch | experiments 中各项终期和累计指标 |
| /api/interaction | POST Interaction | years 中逐年四情景交互项和确定性说明 |

## 请求

用 application/json，提供 Content-Length，最大 4 MiB。拒绝未知字段、布尔冒充数值和非有限数值。金额输入为元，率为小数。仅使用匿名虚拟编号。

- Run 必填 years（0～50）、households（1～5000户）、accounts、baseline、grouping。可选 seed 仅用于标记外部固定样本，mode 为 ordinary 或 professional，cache 默认关闭，track 是最多10个家庭编号。户字段和账户见样例。不会生成或上传样本。
- baseline 显式指定税表、财富基数、消费、负债扰动带、捐赠及给付选项。donation_yuan 为统一元值或高收入户 ID 映射至长度为 years 的年度金额数组。spending_fraction 支持比例或按五组英文标识给出的对象。tax_threshold_schedule 按第1至N年列出四个门槛。独立敏感性实验仅走 simulate，指定 no_redistribution、零税率与零强度，省略税档和转移项。
- grouping 仅支持 annual_income。fixed_initial 沿用初始组。fixed_threshold 或 weighted_quantile 必须另给 initial_incomes 对象，覆盖全部 ID。动态分组阈值数组从第0年开始。分组仅用于统计，不改变税、捐赠及给付资格。
- Comparison 另传 intervention_year 和 policy（只写要调整的字段）。基准须为 five_bracket 和 1500。可选 template 为 reset、tax、gift、joint、timing。reset 传空 policy，其他模板显式传数值，timing 复用相同非空政策，只改变切换年份。两个模式使用同一计算服务。
- Batch 在 Run 上加入 intervention_year 和 experiments，如 [{"id":"A","changes":{"intensity":2}}]，各项可另给 intervention_year，最多8项。Interaction 加入 intervention_year、secondary 和 third，例如 {"medical_standard":2000} 与 {"intensity":2}。四情景交互至少1年。两类分析使用固定初始组，不开启缓存和追踪。数值仅为测试示例。

## 响应

第0年为初始快照，年度流量不可用。第1年劳动收入使用基期值。切换 N 表示第 N 年末仍相同，首个可能变化为 N+1。年份切换直接索引返回数组。

- groups[].assets 和 netWealthWan 分别为总资产与净财富，单位万元。wealthShare 使用净财富分母。householdShare 以户为分母，populationShare 以人数为分母。未定义比率不可用于绘图。GDP 明确不可用。
- incomeTotal、taxTotal、donationTotal、medicalTransferTotal、charityTransferTotal、disposableIncome、debt、netWealth 等指标以各自 unit 为准。可支配资源已扣捐赠，含实际现金转移。专项和公益余额见 funding，年末 y 取下标 y−1。专项未按统计组分摊。第0年不提供年度不平等分析，之后 inequality 含税前、税后资源和净财富基尼。无效指标用 available=false、value=null 和 reason 表示。
- interpretation 比较同年同统计组，绝对变化为政策减基准，占比和税率用百分点。不计算相对增长，不评价优劣。tracking 按情景及 ID 索引，存量元，flows 元/户/年，第0年 flows 为 null。difference 为同户数值差，组别见各自轨迹。
- 每个进程只接受一个计算任务，最多 4 个相同请求共享，最后等待者断连或超时触发协作取消，最多100万户年路径量。90秒后停止等待，后台线程仍持有计算名额直至退出。可继续查询健康状态。无持久队列。错误结构为 {"error":{"code":"BUSY","message":"正在计算其他实验，请稍后重试"}}。413 SIZE_LIMIT 或 WORK_LIMIT，415 JSON_REQUIRED，422 按下表区分，429 BUSY，504 TIMEOUT，500 INTERNAL。

## 4.1 增量契约

保留 contractVersion 1.0 与默认 full。mode 控制普通或专业界面，独立的 output_level 控制数据。summary 适用单路径和比较，保留两路径年度组值、专项账户及三项基尼，省略 charts 副本与高级指标，比较保留 current_group 户均收入、户均净财富及净财富占比效果、末年解读。full 可显式 include_replay=true 导出比较请求配置，另提供 households 后检查样本与账户摘要。逐户捐赠表和初始收入映射可能含匿名编号，复现文件仅供本地保管。常规 metadata 不导出逐户表。

health.parameterCapabilities 与 parameters.capabilities、比较响应 capabilities 同源。supportedParameters 包含 UI 别名，提交 policy 只取 policyFields。以 OpenAPI 校验字段形状，条件限制如下。

| 类别 | 可用入口 |
|---|---|
| POLICY | strength → intensity，tax_rates → rates，tax_thresholds → thresholds，另有 tax_threshold_schedule、medical_standard、medical_surplus、charity。比较基准标准限1500。动态税档传完整年度表。 |
| MODEL | amount → baseline.donation_yuan，baseline.spending_fraction、baseline.wealth_basis 及统计配置重建双路径。 |
| INITIALIZATION | households、seed、accounts、initial_incomes、years、baseline.debt_half_width 重建实验。 |
| READ_ONLY | 确认的固定增长率、收益率、专项比例等。单选规则须按 Schema 传固定值。 |

scenario 对应顶层 template，intervention 对应顶层 intervention_year。timing 的 changes 为空，topLevel 指明切换点，requiresPolicy 要求另传非空 policy。对比组可用 policy={}。交互分栏按 secondary 和 third 能力列表。

错误含 error.{code,field,message,details}。422 细分 INVALID_TAX_RATE_RANGE、INVALID_TAX_RATE_ORDER、INVALID_THRESHOLDS、INVALID_YEAR、INVALID_HOUSEHOLD_COUNT、MISSING_PARAMETER、UNSUPPORTED_POLICY、INVALID_DEBT、INVALID_CONSUMPTION、INVALID_GROUPING、INVALID_EXPERIMENT、UNAVAILABLE_RESULT、INVALID_INPUT。

效果导出版本1.1。aggregate_results.json 的 policyEffects.byYear[].metrics 与 policy_effects.csv 共用行。value 仅作旧干预水平别名，使用 baseline、intervention、absoluteChange（原单位）、relativeChange（正基准小数，否则读 relativeReason）、percentagePointChange（仅份额）。effect 的占比差为 percentage_point，旧 pp 改用此标识。API 同名差值规则，指标名称由组字段及年份定位。标准包 experiment_config.json 用于基准复跑，需摘要匹配样本；自定义分组与回调另行提供。详见[接入说明](FRONTEND_PHASE4_HANDOFF.md)。

## 4.1.2 联调补充

- tax0 至 tax4 对应 rates[0..4] 的小数；tax0Limit 至 tax3Limit 对应 thresholds[0..3]。控件门槛单位为万元/户/年，提交前乘一次10000。aliases 用点号标下标。提交完整数组至 baseline 或 policy，不直接提交控件名。Node 24 可运行 `python -B -m scripts.phase4_http --check-controls` 验证真实 HTTP 与前端能力函数。
- medical_standard 的 baselineEditable=false 适用于比较、批量和交互基准，固定1500。单路径 simulateBaselineEditable=true 仅用于五档税制敏感性分析。政策情景可单独调整给付标准。
- cache 表示基准路径是否命中，summary 与 full 可共用基准；完整响应按请求隔离。展示等级变化时不要沿用上一份响应。摘要省略高级统计、初始组效果和 charts 副本。
- 静态导出包及政策效果 CSV 用 effectGrouping 标明 initial 或 external_fixed，currentGroupExported=false 和 groupingWarning 表明没有年度动态分组。逐年展示组取比较接口 policyEffects.current_group。占比差使用 percentage_point。
- 外部交互路径必须含期初家庭、账户和逐年 applied_rules，旧版缺项应从输入重跑。外部路径按稳定编号重放核对。捐赠回调必须确定且无副作用；重放会重新计算，诊断只读当年实际记录的基数，不单独调用回调。

## 2026-12-19 · Phase 4.2 候选扩展

契约仍为 1.0。参见[可提交的 compare 请求](../examples/phase42-test.json)与[公式](PHASE4_2_ECONOMIC_MODEL.md)。省略 baseline.candidate 继续原行为。候选参数依启用机制条件必填，参见下文。动态率与 baseline.donation_yuan 必须二选一。baseline.tax_base 可选 primary_income、labor_capital、labor_only。扩展仅支持 five_bracket。以上模型字段不能放在 policy。

GET /api/parameters 增加 ruleStatus、affects 和部分 recommended、recommendationStatus。状态指规则来源，用户输入不自动获得该状态。metadata.ruleSet 区分 legacy 与 candidate，settings 记录实际配置，modelVersion 为 phase4.2。候选从第 1 年起在帧的 behavior 输出目标、实际消费、补消费、缺口户权重、耗尽户权重、储蓄变化、捐赠及分税明细。两种输出均有 groups[].behavior，full 提供更多细项 与 tracking 路径的 flows。金额按各 Metric 单位读取，追踪流量为元。funding 各年度的 government.paymentCoverage 为实发/应发，government 与 charity 均返回 perEligibleHousehold，分母为零看 available 和 reason。

## Phase 4.2 复审修订（待审查）

模型版本 phase4.2，implementationVersion 为 phase4.2.1-r2。wealth_basis 的 net_wealth、gross_assets、fixed_assets 可以单独选择，不要求 baseline.candidate。只有收益口径扩展时 ruleSet 仍为 legacy，实际生效基数看 metadata.wealthBasis。net 会返回 metadata.warnings。无扩展时 tax_base 只读为 primary_income，candidateOverride 明确分税权限，不能通过 policy 改写。候选条件看 requiredWhen。仅 exemption_indexed=true 要求 exemption_growth，固定额可省略年率，勿传 null。校验失败查看 error.field 及中文 message。

recommended 只作显示，autoApplyRecommendation=false，referenceOnly.kind 区分示例、范围及选项。严禁用推荐值填充请求缺项。按 capabilities.candidateBehavior 选择统计层级。summary 给年度帧与组级核心 behavior，full 提供组级扩展。新候选存档将配置摘要与样本摘要分开，旧 1.0 格式仍可加载。配置摘要检查意外编辑，不用于证明来源。

## Phase 4.2.1

[联调契约](PHASE4_2_1_FRONTEND_HANDOFF.md)列出条件必填项与 11 个组级行为字段。候选年度从第 1 年开始提供 groups[].behavior。先检查 behaviorAvailable，缺失时查看 behaviorReason。推荐值只展示。

## Phase 5.1 错误定位

422 仍为 error.code、field、message 和 details。字段路径带作用域及数组下标，如 policy.rates.2。逐户表只指向表名，不回显用户编号。新增 INVALID_DONATION_AMOUNT、INVALID_DONATION_INTENSITY、INVALID_MEDICAL_STANDARD 和税率类型 INVALID_PARAMETER_TYPE。合法数字的范围与顺序仍分别用 INVALID_TAX_RATE_RANGE、INVALID_TAX_RATE_ORDER。
