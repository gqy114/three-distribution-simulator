# 前端数据契约

更新日期：2026-12-20。本文记录前端与真实后端之间的请求、响应、降级和运行边界。经济计算由后端完成，前端只校验形状、读取结果并展示，不从税率或捐赠参数推演模型结果。后端字段全集见[后端数据契约](BACKEND_DATA_CONTRACT.md)。

## 运行边界与数据来源

- 正式入口由 `frontend/src/main.tsx` 注入 `createProductionLoader()`。它把统一输入经 `buildComparisonRequest()` 映射为请求，再调用 `postComparison()`。
- `postComparison()` 使用 `POST {base}/api/compare`、`Content-Type: application/json`，并传递 `AbortSignal`。`base` 优先取 `VITE_API_BASE_URL`，未配置时为 `http://127.0.0.1:8000`。
- 普通课堂默认请求为 3000 户、50 年、`output_level: "summary"`、`cache: true`、`seed: 42`、`mode: "ordinary"`。完整导出或逐户追踪按需显式选择 `full`。
- 正式构建没有 loader、请求失败或载荷校验失败时显示“数据不可用”或“后端计算失败”，不回退演示数据。
- 只有显式开发模式且未注入 loader 时才显示“开发预览 · 演示数据”。离线单文件 Demo 只展示界面和交互，不能作为正式课堂计算依据。
- 请求期间区分首次计算、重新计算、保留的上一次有效结果和请求失败。参数变化后，标记为 `stale` 的旧结果会从课堂画面隐藏，直到新参数结果可用，避免新情景标题与旧数据错配；同一参数重试时可保留与当前输入一致的结果并明确提示。

## 课堂联调样本

`frontend/src/domain/classroomSample.ts` 提供确定性的 3000 户联调样本，供真实接口连接和回归使用。文件内已标明：样本不代表现实家庭分布，也不是教师确认的正式参数。

当前样本参数为：固定初始分组、五组轮转、权重均为 1、种子 42、50 年，模型基准规则使用 `[0.05, 0.10, 0.20, 0.30, 0.35]` 五档税率和 `[36000, 144000, 300000, 420000]` 元门槛，`donation_yuan` 默认 5000 元，`intensity` 在模型基准规则中为 1。最终课堂样本、收入分组和门槛仍待教师确认；替换时只更新样本来源，不在传输层暗改经济规则。

## 请求映射

`createSimulationInput()` 汇总用户输入；`buildComparisonRequest()` 只做字段名、结构和单位转换。

| 前端输入 | API 字段 | 说明 |
| --- | --- | --- |
| `classroom.scenario` | `policy` 是否存在变化项 | `baseline` 时 `policy: {}`，两条情景沿用同一模型基准规则；这不表示模型没有所得税、社保或公益捐赠。`redistribution` 提交税率及已完整录入的门槛；`donation` 还提交 `intensity`。 |
| `classroom.strength` | `policy.intensity`（仅 `donation`） | 课堂滑块范围为 0～2 倍，1 倍为基准；原值透传，不按百分数换算。该范围是界面输入约定，不代表已确认的经济参数范围。 |
| `classroom.amount` | `baseline.donation_yuan` | 单位元/户/年；不能放入 `policy`。 |
| `classroom.intervention` | `intervention_year` | 原值透传，不额外加减 1。`N` 表示第 `N` 年末及以前沿用模型基准规则，第 `N+1` 年末是首个可能受影响的快照。 |
| `taxBrackets[0..4].rate` | `policy.rates` 或模型基准 `rates` | 内部已是 0～1 比率，不再除 100；五档必须严格递增。 |
| `taxBrackets[0..3].upTo` | `policy.thresholds` | 统一输入已从界面万元换算成元，不再乘 10000。四项未填齐时不提交 `policy.thresholds`，由后端沿用模型基准门槛。 |

税率只允许在初始值各档上下 5 个百分点内调整，且必须严格递增。门槛必须是有限正数、前四档严格递增、最后一档固定无上限。门槛尚未填齐时，只要已经填写的内容触发校验错误，请求也会被拒绝，不能静默丢弃用户输入。

请求不发送 `tax0`～`tax4`、`tax0Limit`～`tax3Limit`、`strength`、`amount`、`intervention`、`recommendedValue` 等 UI 或展示别名；这些名称只用于前端输入和界面说明。

后端把 `intensity` 定义为非负倍数，`1` 表示一倍。课堂滑块以 0～2 倍显示并直接传入该字段；最终模型取值范围和参数依据仍待老师确认，不应把界面滑块边界解释为已确认的经济规则。

## 年度响应

后端响应包含 `contractVersion`、`units`、`time`、`groupDefinitions`、`baseline`、`intervention`、`funding`、`capabilities`、`outputLevel`、`metadata` 等字段。

- `baseline` 与 `intervention` 各有 51 个年末快照，对应第 0～50 年；数组下标与 `year` 一致。
- 第 0 年是初始快照，只有初始存量，没有尚未发生的年度流量。第 1～50 年的年度资金流各占 50 项。
- `summary` 提供绘图所需的年度、组级和资金流字段，但不提供仅 `full` 才有的 `charts`、逐户追踪和扩展行为指标。适配器明确不要求 `summary` 返回这些字段。
- `capabilities.supportedParameters` 是参数接入状态来源。推荐值只用于展示，不能自动回填为用户输入。

### 帧与群体字段

| 字段 | 口径 |
| --- | --- |
| `year` | 年末快照年份，0～50。 |
| `totalAssets`、`groups[].assets` | 总资产（储蓄加固定资产，不扣负债），单位万元。 |
| `totalNetWealthWan`、`groups[].netWealthWan` | 净财富总量，单位万元；当响应声明 `wealthBasis: "net_wealth"` 时必须有值。 |
| `wealthBasis` | 财富口径。图二的金额、占比和政策效果必须与 `wealthShare` 同口径，不把净财富称为总资产。 |
| `wealthShare` | 净财富占比，0～1 或合法 `null`。 |
| `wealthSharesVisualizable`、`wealthSharesReason` | 帧级占比是否可绘制及原因。 |
| `wealthShareAvailable`、`wealthShareReason` | 组级占比可用性与原因。 |
| `households`、`householdShare` | 加权家庭户数和户数占比。 |
| `population`、`populationShare` | 加权人口数和人口占比；图三只按人口占比映射，不用户数替代。 |
| `populationAvailable`、`populationShareAvailable` | 人口字段可用性；缺失或不可用时显示不可用，不补零。 |

`null` 或不可用必须保持为不可用。真实零值保留为 0。零净财富年份的 `wealthShare` 可为 `null`，仅暂停依赖占比的图二和占比政策效果；金额、人口、税收、资金流与时间轴继续读取，并在后续有效年份恢复。

### Metric 对象与传导字段

后端传导字段和统计指标可能输出 Metric 对象：

```json
{ "value": 200, "unit": "CNY", "available": true, "reason": null }
```

适配器同时接受 Metric 对象和旧版纯数字夹具。`available=false` 时 `value` 必须为 `null`，适配后保持 `null`，不补 0。金额类 Metric 按声明单位从元换算为万元或万元/年；比率保持不变。组级 `metrics` 保留原始 Metric、单位和原因。

传导链读取组级 `effectiveTaxRate`、`taxableIncome`、`taxPaid`、`socialSecurityIncome`、`propertyIncome`、`savings` 等字段；帧级 `socialSecurityFund`、`socialSecurityUse` 和 `medicalBalance` 与组级同名项不能混用。某个值缺失时该节点显示“暂无数据”，其他有效节点继续展示。

### 年度资金流

`funding.baseline` 和 `funding.intervention` 各有 50 项，数组下标 `i` 对应第 `i+1` 年，读取第 `year` 年时使用下标 `year-1`。第 0 年没有年度资金流，不伪造全零记录。

政府账户读取所得税、新增专项划入、医保实际给付、医保专项余额和其他政府余额等字段；公益账户读取年初余额、新增捐赠、转给家庭、其他支持和年末余额。金额按后端口径换算为万元，`paymentCoverage` 等比率不当作金额，缺少字段显示“不可用”。

## 校验、请求调度与错误

适配器检查单位声明、两条序列各 51 帧、年份和组别顺序、有限数值、`wealthBasis`、可选字段形态，以及政策实施年份及以前两条情景逐项一致。校验失败抛出带字段或年份的“仿真序列校验失败”，正式入口不得切换为演示数据。

输入变化后约 300ms 防抖；拖动时间轴、播放/暂停、重播、切换金额与占比、切换并列/叠加/差值、选择群体和悬停不重新请求完整仿真。每次新输入会取消旧请求并用递增序号丢弃迟到响应。重算失败时保留上次有效结果，同时明确标记它来自上一次计算，并提供立即重试当前参数。

传输层保留后端错误信息并分类：

- `422` 参数校验失败：保留 `code`、`field`、`message`、`details`。
- `429` 服务繁忙、`504` 超时：提示稍后重试或缩小规模。
- `413` 请求体超限、`415` Content-Type 错误：提示检查请求。
- `5xx` 服务异常、网络失败、非法 JSON 响应：显示对应错误和重试入口。

请求被主动取消时保留 `AbortError`，不伪装成网络故障。

## 测试夹具与真实联调

- `backend-payload.json` 是历史投影夹具，用于兼容旧字段。
- `backend-summary-payload.json` 由真实 `POST /api/compare` 的 5 户 × 50 年 `summary` 响应投影生成，保留 51 帧、两套各 50 项资金流及关键 Metric 形态。
- `backend-zero-summary-payload.json` 由真实零净财富 `summary` 响应投影生成，用于验证第 0 年合法 `null` 占比、原因保留和后续年份恢复。

真实前端生成的 3000 户 × 50 年请求也已由独立后端进程的 FastAPI `TestClient` 调用 `/api/compare` 验证，并由前端适配器读取返回结果。记录见[Phase 5.2 前端联调报告](FRONTEND_PHASE5_2_INTEGRATION_REPORT.md)。夹具和临时响应只用于联调，不代表现实家庭分布或教师确认参数，也不提交大型请求与响应文件。
