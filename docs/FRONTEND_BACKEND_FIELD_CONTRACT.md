# 年度传导字段与三图

在 baseline[y] 或 intervention[y] 取年度帧。组字段取 frame.groups 中对应 id，权重为代表户数，年度流量均为元/年。第 0 年流量不可用。按年末展示组汇总，捐赠与社保资格始终取初始组。以下为教学模型。

| 字段 | 位置与来源 | 单位与分母 |
|---|---|---|
| effectiveTaxRate | 组实缴税额 / 组初次收入，分母非正不可用 | ratio，展示百分数乘100一次 |
| taxableIncome | 组内逐户 max(扣除前累进税基−实际捐赠,0) 加权求和，关闭所得税时不可用 | CNY/year |
| taxPaid | 组 taxTotal，含适用的资本税 | CNY/year |
| socialSecurityFund | 帧，全社会当年新增计提，来自 funding 对应年 government.newMedicalAllocation | CNY/year |
| socialSecurityIncome | 组 medicalTransferTotal，家庭实收 | CNY/year |
| socialSecurityUse | 帧，全社会实际给付 government.medicalActualPayment | CNY/year |
| propertyIncome | 组初次收入扣除当期劳动收入，已含在 incomeTotal 内 | CNY/year |

同名的组级专项计提和支出保留不可用状态，展示时从帧单独读取，禁止复制后跨组相加。medicalBalance 为帧期末余额（CNY），等于上期余额加计提减实际给付。第0年取期初余额。

```ts
type Metric = {value:number|null; unit:string; available:boolean; reason:string|null}
type GroupChannels = Record<'effectiveTaxRate'|'taxableIncome'|'taxPaid'|'socialSecurityIncome'|'propertyIncome', Metric>
type FiscalFrame = Record<'socialSecurityFund'|'socialSecurityUse'|'medicalBalance',Metric>
type Frame = FiscalFrame & {year:number; groups:(GroupChannels & {id:string;empty:boolean})[]}
```

[实际响应](../examples/phase4-response.json)中 baseline[1] 的节选如下。

```json
{"socialSecurityFund":{"value":6763.02437372092,"unit":"CNY/year","available":true,"reason":null},"socialSecurityUse":{"value":1500,"unit":"CNY/year","available":true,"reason":null},"medicalBalance":{"value":5263.02437372092,"unit":"CNY","available":true,"reason":null}}
```

- 图一总资产 totalAssets 与组 grossAssetsWan 为万元。净财富 totalNetWealthWan 与组 netWealthWan 也为万元，已扣债。totalIncome 是年度初次收入 Metric。净财富总量为候选展示口径，GDP 缺独立核算而不可用。
- 图二以组 wealthShare 展示净财富占比。总量为零、为负或有负财富组时读 wealthSharesVisualizable 与 wealthSharesReason，暂停该图并保留其他数据。禁止强制归一化。empty 标明空组，户均值不可用，人口和总额可以是零。
- 图三 population 和 populationShare 使用加权人口。households 是加权户数。grouping.emptyGroups 给出空组，动态分组 ties.maxBlock 为最大同收入样本户数，atThresholds 为各门槛相等户数。fixed_initial 用于跟踪初始组，fixed_threshold 是课堂候选，weighted_quantile 仅对照目标份额，同值整块归组可能偏离目标。initial_only 沿用首次分组。

## Phase 4.2.1

[联调契约](PHASE4_2_1_FRONTEND_HANDOFF.md)列出条件必填项与 11 个组级行为字段。候选年度从第 1 年开始提供 groups[].behavior。先检查 behaviorAvailable，缺失时查看 behaviorReason。推荐值只展示。
