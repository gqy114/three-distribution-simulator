# Phase 4.2.1 前端联调

> Phase 5.1 沿用契约 1.0。课堂显式请求 summary，省略仍返回 full。候选行为从第 1 年开始提供，summary 有帧汇总和 11 项组级指标。 详见[前端接入手册](PHASE5_FRONTEND_INTEGRATION.md)。

使用 PR #11 的 feature/phase42-economic-model。接口修订 1ca4581，性能版 7632e3e。以该分支最新提交为准。模型 phase4.2，契约 1.0，实现 phase4.2.1-r2。启动前在仓库根目录使用 Python 3.11 以上的虚拟环境。

```sh
python -m pip install ".[api]"
python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

基础地址 http://127.0.0.1:8000 。另开终端运行以下命令。Windows PowerShell 可将 curl 换成 curl.exe。

```sh
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8000/api/parameters
curl -H "Content-Type: application/json" --data-binary "@examples/phase421-request.json" http://127.0.0.1:8000/api/compare
```

[一年小样本请求](../examples/phase421-request.json)与[实测响应](../examples/phase421-response.json)仅供测试。最简独立财富切换可从 [legacy 请求](../examples/phase4-test.json) 仅改 baseline.wealth_basis 为 net_wealth。POST /api/simulate 去掉比较专用字段。/api/export 仍下载比较 JSON。/api/experiments 和 /api/interaction 使用固定初始组，无追踪或缓存，字段见 /openapi.json。

## 时间和数据层级

baseline[y] 和 intervention[y] 同步。0 是初始存量，无当年流量。intervention_year=k 表示共享到第 k 年末，首次变化在 k+1。界面选第 15 年首次生效时提交 14。第 50 年末切换不影响本次 50 年。资格按初始组，统计按展示组。各帧读取 behaviorAvailable、behaviorReason。历史配置及第 0 年没有行为对象。Metric 先看 available、reason 和 unit，缺失或 null 显示不可用，不补零。旧服务可先查 health.parameterCapabilities.candidateBehavior.summary 是否包含 groups。

|内容|summary|full（默认）|
|---|---|---|
|年度总量、五组、账户、三项基尼、候选帧 behavior|有|有|
|组 behavior|下列 11 项|上述及 savingsChange、unpaidDonation、deductibleDonation、capitalTax、progressiveTax、preDeductionBase、postDeductionBase、exemption、shortfallShare|
|图表和效果|用 groups 与总量绘图，比较保留当期组核心差值|另有 charts 副本、初始组效果与高级指标|
|复现|不能请求 include_replay|比较可显式请求，另存外部样本并核对摘要|

组级年度加权总额单位 CNY/year。targetConsumption 为目标消费，actualConsumption 为实际消费，savingsDrawdown 为动用储蓄，consumptionShortfall 为缺口，charityReceived 为收到的公益资金，donationBase、desiredDonation、actualDonation 分别为基数、意愿和实捐，taxSaving 为扣除节税。shortfallHouseholds 和 exhaustedHouseholds 是缺口户与期初有储蓄且期末耗尽户的加权户数。金额与户数可跨组相加。户均额除以加权户数，人均额除以加权人数，分母为零时不可用。exemption 是每户年度免征额，比例和每户标准不可加总。组级旧字段不改名。

[七个传导指标](FRONTEND_BACKEND_FIELD_CONTRACT.md)中 effectiveTaxRate、taxableIncome、taxPaid、socialSecurityIncome、propertyIncome 读组。socialSecurityFund 和 socialSecurityUse 读帧，组内同名项不可分摊。分税时 taxableIncome 仅为扣除后的累进税基，taxPaid 包含资本税。

## 请求映射与权限

- tax0 至 tax4 写完整 rates 数组下标 0 至 4，tax0Limit 至 tax3Limit 写 thresholds 下标 0 至 3。税率使用比例。strength 写 intensity。上述字段按用途放入 baseline 或 policy。amount 写 baseline.donation_yuan，intervention 写顶层 intervention_year。别名不能原样发给 API。
- medical_standard 在 compare 基准按 1500，政策可改，simulate 可单路径试验。wealth_basis 不依赖候选包。net 保留有符号净值，net_wealth 负值截零，gross_assets 与旧 assets 取总资产，fixed_assets 取固定资产。普通实验避免旧 net。实际值看 metadata.wealthBasis。
- baseline.tax_base 只在候选实验中开放分税。labor_only 与 labor_capital 均需 candidate 中的 exemption、exemption_unit=household_year 和 deduction_basis=labor。后者另需 capital_tax_rate。固定免征额可省略 exemption_growth，exemption_indexed=true 时须给年率，不能同时提交序列。旧显式增长率继续可用。税档指数化使用 tax_growth，与年度税档表互斥。
- minimum_consumption、allow_savings_drawdown 和 priority 一起给或一起省略。捐赠基数 donation_base_rate 与 baseline.donation_yuan 二选一。分组消费率使用 baseline.spending_fraction。未选机制省略字段，勿传 null 或空候选对象。读取 requiredWhen、candidateOverride 和 error.field，缺项返回 422。
- 推荐值 recommendedValue 或旧 recommended 仅展示。defaultValue 为现有基准，仍须核对 confirmationStatus（医疗标准暂定）。currentValue 和 exampleValue 在无上下文的参数表中为空。实验值从 metadata.settings 及 metadata.interventionYear 恢复，逐户表须外部提供。示例、模板不能回填默认值。availability 区分 confirmed、pending、experimental、read_only。未实现或未声明能力禁用。保存旧请求时保留原字段和样本，无需升级经济配置。

相同请求最多 4 个等待者共享计算，不同任务繁忙时返回 429。最后一人断开或超时后协作取消，等待工作线程退出再试。cache=hit 也可能仅复用基准。尚待前端协作者实机验证交互节流、旧配置恢复、动态组和课堂设备内存。候选经济参数仍待确认。
