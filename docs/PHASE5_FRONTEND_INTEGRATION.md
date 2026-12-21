# Phase 5.1 前端接入手册

Phase 5.4B 增量见[预设 API](CLASSROOM_PRESET_API.md)和[预览部署及单位映射](PHASE54_FRONTEND_HANDOFF.md)。强度为倍数，旧界面50%应传0.5。

后端分支 feature/phase42-economic-model，独立审查基线 4db35e5。请使用 [PR #11](https://github.com/gqy114/three-distribution-simulator/pull/11) 中包含 Phase 5.1 的提交，旧基线缺少精细错误路径、关联缓存释放及 phase51_fixtures。响应契约 1.0。示例和生成样本仅用于教学联调，不代表真实家庭、正式分布或教师确认参数。

## 快速启动

在仓库根目录用 Python 3.11 以上版本。以下为 Windows PowerShell 命令。若已安装项目依赖，可直接启动服务。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[api,test]"
.\.venv\Scripts\python.exe -m uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

另开一个终端，仍在根目录。默认允许 localhost 和 127.0.0.1 的 HTTP 5173 与 4173 来源。正式入口须显式连接 API，不可在网络错误时切换为演示数据。

```powershell
$api = "http://127.0.0.1:8000/api"
Invoke-RestMethod "$api/health"
Invoke-RestMethod "$api/parameters"
$r = Invoke-RestMethod "$api/compare" -Method Post -ContentType application/json -InFile examples/phase421-request.json
$r.baseline[1].groups[0].behavior
```

[可直接提交的一年请求](../examples/phase421-request.json)和[对应响应](../examples/phase421-response.json)包含五个组。更小的单户可运行请求如下，使用绝对捐赠模式，省略候选包。

<!-- minimal -->
```json
{
  "years": 1,
  "households": [{"id":"H1","group":"high","people":2,"weight":1,"labor0":180000,"savings":20000,"fixed_assets":80000,"epsilon":0}],
  "accounts": {"medical":0,"government":0,"charity":0},
  "baseline": {
    "rates":[0.05,0.10,0.20,0.30,0.35],"thresholds":[30000,60000,100000,200000],
    "tax_schedule":"five_bracket","tax_base":"primary_income","wealth_basis":"net_wealth",
    "debt_half_width":0,"deduction":"same_year_no_carry","spending_fraction":0.6,
    "medical_standard":1500,"medical_scope":"low","medical_surplus":"carry",
    "charity":"cash_equal_low","donation_funding":"liquid_before_deduction",
    "intensity":1,"donation_yuan":500
  },
  "grouping":{"mode":"fixed_initial","income_measure":"annual_income","update_timing":"each_snapshot"},
  "intervention_year":0,"policy":{"intensity":2},"output_level":"summary"
}
```

## 课堂负载和样例

推荐 3000 户 × 50 年。低配置设备选 1000 户，5000 户仅供扩展实验，超过 5000 户拒绝，暂不支持 10000 户。固定种子 42 由脚本生成样本，API 的 seed 仅记录标识。比较政策时复用原样本。下列脚本仅新建文件，重跑请换文件名。不要将大请求、响应或真实家庭数据提交 Git。

```powershell
$file = Join-Path $env:TEMP "tds-classroom-51.json"
.\.venv\Scripts\python.exe -B -m scripts.phase51_fixtures classroom --size 3000 --years 50 --out $file
$r = Invoke-RestMethod "$api/compare" -Method Post -ContentType application/json -InFile $file
$r.baseline.Count
$r.funding.intervention.Count
```

将 classroom 换为下列名称即可生成对应请求。省略规模参数默认 5 户、4 年，empty 会移除低收入户。加 --level full 可生成完整模式请求。

|场景|验收|
|---|---|
|classroom|两条年度路径、五组、两套资金流|
|zero|年初净财富为零，保留第 0 帧和 null 财富占比|
|empty|低收入组 empty 为真，受益户均额不可用|
|unchanged|policy 为空对象，年度路径相同，基准仍有三次分配|
|tax|调整五档税率，生效后实缴税变化|
|gift|只改捐赠强度，核对实捐和节税|
|timing|最后一年首次受影响|
|invalid|负强度返回 422，定位 policy.intensity|

## POST /api/compare

发送 UTF-8 application/json，体积上限 4 MiB，有明确 Content-Length。完整类型见 http://127.0.0.1:8000/docs 的 Comparison。顶层必填 years（0 至 50）、households、accounts、baseline、grouping、intervention_year（0 至 years）、policy。家庭 id 唯一，people 为正整数，weight 为正数，初始金额为元。账户是期初余额。基准情景沿用初始三次分配，政策干预情景只提交变化项。policy 允许 rates、thresholds、tax_threshold_schedule、medical_standard、medical_surplus、intensity、charity。

可选 seed、mode（ordinary 或 professional）、cache（默认 false）、output_level（默认 full）、track（最多 10 个 ID）、include_replay（仅 full）、template（tax、gift、reset、joint、timing）、initial_incomes。动态分组 fixed_threshold 或 weighted_quantile 须给全户 ID 到初始收入的映射及对应分组配置。分组按当年展示，资格按初始组。候选参数在 baseline.candidate，依赖详见[上版字段表](PHASE4_2_1_FRONTEND_HANDOFF.md)。未启用的可选参数省略，不传 null。

|UI|实际提交字段|单位和权限|
|---|---|---|
|tax0～tax4|baseline.rates 或 policy.rates 的 0～4|提交完整五项，百分数除以 100 一次，严格递增|
|tax0Limit～tax3Limit|baseline.thresholds 或 policy.thresholds 的 0～3|四个递增正数，单位元，万元输入乘 10000。不可与年度表混用|
|strength|baseline.intensity 或 policy.intensity|非负倍数，1 表示一倍，不按税率换算|
|amount|baseline.donation_yuan|元/户/年，统一数值或高收入户 ID 对应的逐年数组，首项为第 1 年，不能放入 policy|
|动态捐赠率|baseline.candidate.donation_base_rate|比例，与 donation_yuan 二选一。切换时删除另一字段|
|intervention|顶层 intervention_year|第 k 年末切换。若界面表示首次生效年 y，则提交 y−1|
|medical_standard|比较基准 baseline.medical_standard 为 1500，调整写 policy.medical_standard|元/户/年，现有暂定标准|

以上 UI 别名不能作为请求键。先看 health.parameterCapabilities 和 parameters.capabilities，再看每项的 implemented、availability、baselineEditable、supportsIntervention、requiredWhen、candidateOverride。recommendedValue 只展示，不能自动写入请求。示例值也不能回填。实验值读 metadata.settings 和 metadata.interventionYear。完整存档另存样本并核对摘要。

## 读图与对账

普通交互明确请求 summary。保留 API 省略时的 full。两者均有 baseline、intervention、funding、policyEffects.current_group、diagnostics、interpretation。summary 不要求 charts，直接绑定帧和 groups。full 增加 charts、初始组效果及更多行为指标。逐户追踪用 full 加 track，完整导出用 POST /api/export 加 full，下载 JSON。

- 50 年有 51 帧。第 y 帧取 baseline[y] 或 intervention[y]。第 0 帧只有初始存量，流量和 behavior 不可用。年度资金流各 50 项，第 y 年取 funding.baseline[y-1] 与 funding.intervention[y-1]，先核对 year。k=15 时第 16 年首次应用调整，k=50 时全程沿用基准。政策效果按当年政策干预情景减基准情景，读 effect 的 unit，占比差为 percentage_point，勿再次乘 100。
- 五组用 id 关联，依次 low、lower_mid、mid、upper_mid、high，对应低、中低、中等、中高、高收入。code 为 01 至 05。空组也保留。households 为加权户数，sampleHouseholds 为实际样本户数，population 为加权人数，populationShare 为人数占比，householdShare 为户数占比。纺锤图使用人口字段，检查 populationAvailable 和 populationShareAvailable，不能用户数代替人数。
- 趋势图总资产用帧 totalAssets 和组 assets 或 grossAssetsWan，净财富用帧 totalNetWealthWan 和组 netWealthWan，以上均为万元。组 totalAssets、netWealth 和帧 totalNetWealth 是 Metric，按 unit 读取。不可混用总资产、净财富与 GDP。savings、fixedAssets、debt、medicalBalance 为元。totalIncome、incomeTotal、taxTotal、donationTotal、medicalTransferTotal、charityTransferTotal 及消费、可支配收入等年度金额按 CNY/year 读取。meanIncome 为元/户/年，meanNetWealth 为元/户。
- 饼图先看 wealthSharesVisualizable 和 wealthSharesReason，再看组 wealthShareAvailable、wealthShareReason 与 wealthShare。合法 null 只暂停对应饼图并展示原因，其他图和时间轴继续。保留真实零值。Metric 检查 available、reason、value、unit，ratio 展示时乘 100 一次。微小差异显示低于展示精度。
- 帧 socialSecurityFund、socialSecurityUse 为当年计提和实发，medicalBalance 为期末余额。组读 socialSecurityIncome，不能将组级专项不可用当成全社会缺数据。两条路径均从 funding 读 government.taxTotal、newMedicalAllocation、medicalActualPayment、medicalClosingBalance 以及 charity.openingBalance、newDonations、householdTransfers、otherSupportedExpenses、closingBalance。余额为元，年度收支为元/年。不得重复加总。
- 候选从第 1 年查 behaviorAvailable 和 behaviorReason。帧有汇总，summary 的 groups[].behavior 有 targetConsumption、actualConsumption、savingsDrawdown、consumptionShortfall、charityReceived、donationBase、desiredDonation、actualDonation、taxSaving 九项加权年度金额，以及 shortfallHouseholds、exhaustedHouseholds 两项加权户数。普通历史配置没有这些候选指标。

## 请求调度和错误

建议滑块停止 300 毫秒后发请求，使用 AbortController 取消旧请求，并用递增请求编号丢弃迟到响应。缓存按需开，基准可跨显示级别复用，响应按请求隔离。cache=hit 也可能只命中基准。单进程一个计算任务，相同请求最多四人等待，最后一人离开才协作取消，线程退出前名额不释放。

- 422 读 error.code、field、message、details，按点号路径定位，数组从 0 开始。捐赠金额 INVALID_DONATION_AMOUNT，强度 INVALID_DONATION_INTENSITY，医疗标准 INVALID_MEDICAL_STANDARD，税率类型 INVALID_PARAMETER_TYPE，数值越界 INVALID_TAX_RATE_RANGE，顺序 INVALID_TAX_RATE_ORDER。旧服务路径可能较短，保留表单级提示。
- 429 BUSY 时保留最后一次操作，等待后有限重试。504 TIMEOUT 表示等待超过 90 秒，提示缩小规模。不要连续重发。413 检查请求大小或路径总量，415 检查 Content-Type。
- 低内存设备先用 1000 户、summary、关闭缓存，避免多进程及同时保留多份 full。基准缓存上限两条、估算预算 256 MiB，响应四条共 16 MiB，均非进程内存上限。DSH 在 5000 户扩展实验观察到约 685 MiB 峰值，实际还要为浏览器、JSON 和系统留空间。

## 2026-12-20 本地验收

Windows Python 3.14.6，候选样本 3000 户、50 年，种子 42，干预位置 15。Uvicorn 回环 HTTP 串行运行，单位秒，关闭缓存三次取中位。第一轮独立进程测得 summary 峰值 130.4 MiB，full 316.7 MiB。响应体分别 2696182 和 5274595 字节。另从 Git 归档提取原版做同机对照，不更改工作区。

|版本和轮次|模式|关闭缓存三次|中位|首次未命中|命中中位|
|---|---|---|---|---|---|
|本地首次|summary|2.2425 / 2.9704 / 2.2081|2.2425|1.7128|0.1001|
|本地首次|full|7.2610 / 5.2266 / 7.1008|7.1008|6.1093|0.0787|
|原版 4db35e5 对照|summary|1.7811 / 1.7816 / 1.6045|1.7811|1.7667|0.0604|
|本地复测|summary|2.0779 / 1.5998 / 1.4186|1.5998|2.4289|0.0750|
|原版 4db35e5 对照|full|7.4604 / 5.9856 / 5.8496|5.9856|7.1458|0.1171|
|本地复测|full|6.9361 / 6.5033 / 5.3003|6.5033|5.6873|0.0598|

本机 summary 中位均在 3 秒内。full 较慢，波动较大，不能保证课堂设备达到相同时延。本轮未重测 5000 户。复跑时先安装项目依赖，再运行下列命令。将 summary 改成 full 可测完整输出，内存另跑 --repeat 1 --memory。

    python -B scripts/phase421_bench.py --repo . --candidate --size 3000 --years 50 --job summary --repeat 3

本地仓库 195 项通过，包含 10 项集成回归。独立审计通过 48 项，1 项旧 P11-08 仍期望 422，新契约允许独立 net_wealth 返回 200。历史与候选对照分别 57401、57473 项，另有 36282 项边界与候选输出，最大绝对和相对误差均为零。前端正式入口与合法 null 处理尚待协作者验收。
