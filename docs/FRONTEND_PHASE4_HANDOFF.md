# 前端联调 · Phase 4.1

> Phase 5.1 沿用契约 1.0。课堂显式请求 summary，省略仍返回 full。候选行为从第 1 年开始提供，summary 有帧汇总和 11 项组级指标。 详见[前端接入手册](PHASE5_FRONTEND_INTEGRATION.md)。

安装 Python 3.11 或更高版本，在 PR #9 仓库根目录用 PowerShell 运行。仅本机，开发页面使用 localhost 或 127.0.0.1 的 5173 端口。

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install ".[api,test]"
.venv/Scripts/python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

访问 http://127.0.0.1:8000/docs 或 /openapi.json 。GET /api/health 查版本与能力，GET /api/parameters 查权限和模板。POST /api/simulate 算单路径，/api/compare 比较两路径，/api/interaction 算四情景联动，/api/experiments 跑批量实验，/api/export 下载比较结果。

另开终端。第一个请求为[五户虚拟样本](../examples/phase4-test.json)，返回[引擎实算示例](../examples/phase4-response.json)。也可单独运行 `.venv/Scripts/python -B -m scripts.phase4_http` 测试临时端口。

```powershell
$url = "http://127.0.0.1:8000/api/compare"
$raw = Get-Content examples/phase4-test.json -Raw
Invoke-RestMethod $url -Method Post -ContentType application/json -Body $raw
$q = $raw | ConvertFrom-Json -AsHashtable
$q.years=50
$q.intervention_year=14
$q.mode="ordinary"
$q.output_level="summary"
$q.cache=$true
$r=Invoke-RestMethod $url -Method Post -ContentType application/json -Body ($q|ConvertTo-Json -Depth 20)
$r.intervention[15].socialSecurityUse
$q.mode="professional"
$q.output_level="full"
Invoke-RestMethod $url -Method Post -ContentType application/json -Body ($q|ConvertTo-Json -Depth 20)
```

示例使用 PowerShell 7。前端在正式入口注入 loadSimulation，传 AbortSignal；确认 response.ok 后交给 adaptBackendTimeline。第0年是初始状态。若控件给出切换时点 N，直接传 N，首个可能变化在 N+1。若文案为“第15年开始实施”，传14，适配器也用14。切换50在50年内无变化。切换年份直接索引两组51帧。

[字段表与 TypeScript](FRONTEND_BACKEND_FIELD_CONTRACT.md)列出三图与七字段。金额核实单位，null 展示 reason，按图降级。正式页面还需绑定税档、取消与异常状态并验收课堂设备。错误读取 error.code、field、message；429 等待，504 避免连续重试，不静默回退演示数据。

按[权限与接口](API_CONTRACT.md)区分初始化和政策调整。财富基数、收入分组阈值及指数化、正式税档门槛、社保结余、消费、捐赠基数及流向、图一总量待老师确认。

## 4.1.2 联调补充

- tax0 至 tax4 对应 rates[0..4] 的小数；tax0Limit 至 tax3Limit 对应 thresholds[0..3]。控件门槛单位为万元/户/年，提交前乘一次10000。aliases 用点号标下标。提交完整数组至 baseline 或 policy，不直接提交控件名。Node 24 可运行 `python -B -m scripts.phase4_http --check-controls` 验证真实 HTTP 与前端能力函数。
- medical_standard 的 baselineEditable=false 适用于比较、批量和交互基准，固定1500。单路径 simulateBaselineEditable=true 仅用于五档税制敏感性分析。政策情景可单独调整给付标准。
- cache 表示基准路径是否命中，summary 与 full 可共用基准；完整响应按请求隔离。展示等级变化时不要沿用上一份响应。摘要省略高级统计、初始组效果和 charts 副本。
- 静态导出包及政策效果 CSV 用 effectGrouping 标明 initial 或 external_fixed，currentGroupExported=false 和 groupingWarning 表明没有年度动态分组。逐年展示组取比较接口 policyEffects.current_group。占比差使用 percentage_point。
- 外部交互路径必须含期初家庭、账户和逐年 applied_rules，旧版缺项应从输入重跑。外部路径按稳定编号重放核对。捐赠回调必须确定且无副作用；重放会重新计算，诊断只读当年实际记录的基数，不单独调用回调。

## 2026-12-19 · Phase 4.2 候选扩展

参见[接口扩展](API_CONTRACT.md)与[规则来源](PHASE4_2_RULE_STATUS.md)。保留普通模式的五税率、给付标准、λ 和年份。专业模式选择候选，动态基准率启用时省略 donation_yuan。不要把候选输入当作政策变更。mode、output_level 和经济用途独立。用 metadata.ruleSet 判断实验，财产性收入展示计提基数。按需读取 behavior 的 targetConsumption、actualConsumption、savingsDrawdown、consumptionShortfall、shortfallHouseholds、shortfallShare、exhaustedHouseholds、savingsChange、donationBase、desiredDonation、actualDonation、unpaidDonation、deductibleDonation、taxSaving、capitalTax、progressiveTax、preDeductionBase、postDeductionBase 和 exemption。历史及第 0 年无 behavior，缺失不补零。

## Phase 4.2 复审修订（待审查）

以本节为准。禁止将 recommended 传入默认值或在缺少输入时自动回填，referenceOnly.usage 为 display_only。按 autoApplyRecommendation=false 和 requiredWhen 提示用户明确输入。普通模式不展示旧 net 作为可选推荐，回放旧配置提示 metadata.warnings。单独使用 net_wealth 无需附加候选包。仅显式选择候选模型后根据 candidateOverride 允许编辑计税方式。summary 同时提供帧级和组级核心 behavior。第 0 年和历史帧无行为值，不能补零。

## Phase 4.2.1

[联调契约](PHASE4_2_1_FRONTEND_HANDOFF.md)列出条件必填项与 11 个组级行为字段。候选年度从第 1 年开始提供 groups[].behavior。先检查 behaviorAvailable，缺失时查看 behaviorReason。推荐值只展示。
