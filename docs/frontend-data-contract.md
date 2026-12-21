# 前端数据契约

更新日期：2026-12-21。本文记录前端与真实后端之间的请求、响应、降级和运行边界。经济计算由后端完成，前端只校验形状、读取结果并展示，不从税率或捐赠参数推演模型结果。后端字段全集见[后端数据契约](BACKEND_DATA_CONTRACT.md)。

## 运行边界与数据来源

- 正式入口由 `frontend/src/main.tsx` 注入 `createProductionApi()`。本地完整模式把统一输入经 `buildComparisonRequest()` 映射为请求，再调用 `postComparison()`；B2 工程预设模式使用另一条独立的精简请求链路。
- `postComparison()` 使用 `POST {base}/api/compare`、`Content-Type: application/json`，并传递 `AbortSignal`。`base` 优先取 `VITE_API_BASE_URL`，未配置时为 `http://127.0.0.1:8000`。
- 普通课堂默认请求为 3000 户、50 年、`output_level: "summary"`、`cache: true`、`seed: 42`、`mode: "ordinary"`。完整导出或逐户追踪按需显式选择 `full`。
- 正式构建没有 loader、请求失败或载荷校验失败时显示“数据不可用”或“后端计算失败”，不回退演示数据。
- 只有显式开发模式且未注入 loader 时才显示“开发预览 · 演示数据”。离线单文件 Demo 只展示界面和交互，不能作为正式课堂计算依据。
- 请求期间区分首次计算、重新计算、等待前一请求结束、保留的上一次有效结果和请求失败。参数变化后，标记为 `stale` 的旧结果会从课堂画面隐藏，直到新参数结果可用，避免新情景标题与旧数据错配；同一参数重试时可保留与当前输入一致的结果并明确提示。跨模式切换先等待当前计算自然结束，再只提交最后选择的目标，不同时占用两个后端计算名额。

## B2 工程预设模式

以下边界只适用于提供 5.4B 接口的后端。默认模式仍是本地 3000 户教学样本的完整请求；B2 必须由用户主动选择，候选标签始终可见但不默认激活。本地教学样本、B2 候选工程样本和 `classroom` 的 `test_only` 工程预设不得互相等同。

### 目录读取与选择

- 用户主动选择 B2 后读取 `GET {base}/api/presets`，并与比较请求共用 `VITE_API_BASE_URL`、默认基址、`AbortSignal`、HTTP 状态和 JSON 错误解析。
- 目录必须是数组；前端只选择 `preset_id: "classroom_b2_candidate"`，并要求：
  - `preset_version: "5.4A-1"`；
  - `status: "candidate"`；
  - `teacher_confirmed: false`；
  - `display_name`、`synthetic`、正整数 `sample_count` 和完整 `baseline` 均存在。
- 界面持续展示目录名称、状态、教师确认状态、合成标记、样本数和版本。合成工程样本明确标注为 `test_only` 联调数据，不代表教师确认参数或现实家庭分布。
- 目录缺失、字段缺失、候选条目缺失、版本/状态不符或 `baseline` 不完整时，停留在当前模式并提示更新；B2 选择入口和“重新读取课堂方案”入口保留，不自动激活候选，也不静默回退。
- 成功选择后，以目录 `baseline` 初始化 B2 草稿。B2 与本地模式使用各自的课堂、税率、门槛和医保标准草稿，互不覆盖。

### 请求构造与字段单位

B2 请求由独立构造器生成，不展开、不复制旧完整请求对象。顶层仅发送：

```json
{
  "preset_id": "classroom_b2_candidate",
  "preset_version": "5.4A-1",
  "years": 50,
  "intervention_year": 15,
  "policy": {},
  "output_level": "summary",
  "cache": true
}
```

- 不发送 `households`、`accounts`、完整 `baseline`、`grouping`、`seed`、`mode`、固定金额或旧 UI 别名。
- `policy: {}` 表示沿用目录工程基准；只有政策情景不是基准且输入相对目录 `baseline` 发生变化时，才发送对应覆盖项。
- `policy.intensity` 是非负倍数，界面 `strength` 已按 0～2 倍保存，直接透传；建议步长 0.1，`1` 为原强度，实付仍受资金约束。目录基准为 1 倍时，1 倍保持空 `policy`，2 倍显式发送 `policy.intensity: 2`；零强度作为合法覆盖发送 `0`。
- `policy.rates` 是五项 0～1 小数。税率每档只允许围绕目录 baseline 上下 5 个百分点并严格递增；构造器不再次除以 100。
- `policy.thresholds` 是四项严格递增的首年金额，单位元。界面万元输入只由统一输入对象转换一次，构造器不再次乘以 10000；后续按原时钟年增 3% 由后端处理。
- `policy.medical_standard` 单位元/户/年，以目录 baseline 为默认；不自动抄入任何推荐值。
- 动态捐赠在 B2 中固定按捐前劳动税基 5% 计算。B2 模式隐藏并清除 `amount`，不发送 `amount`、`donation_yuan`、`donation_base_rate` 或完整 `baseline`。固定金额只走旧完整请求模式。

每次 B2 计算前重新读取并校验目录；如果目录版本或 baseline 已相对界面选择发生变化，在 POST 前拒绝并要求重新选择，不沿用旧版本。版本和状态错误、字段缺失、1/2 倍与零强度、实施年 0/15/50、恢复目录基准及联合覆盖均有注入式契约测试；两边占比显示相同但原始效果非零时，展示层继续使用“增加/减少不足 0.1 个百分点”。

### 响应复用与调度

- B2 联合响应继续交给 `adaptBackendTimeline()`：保留 51 帧、第 0 年快照、五组、人口与户数分列、合法 `null` 及原始原因。
- 第 15 年末仍与基准一致，第 16 年末首次允许出现差异。年度 `y` 对应 `funding` 下标 `y - 1`，第 0 年没有年度资金流。
- 请求键区分数据模式、预设版本、目录 baseline、全部课堂/税率/门槛覆盖项及医保标准。同一模式内版本、参数或覆盖项变化时取消旧请求，并以递增序号忽略迟到结果；跨模式切换时不中止仍在计算的前一请求，先进入等待状态，前一请求自然结束后只提交最后一次选择的目标。
- 422 字段提示、429 繁忙提示和 504 超时重试沿用通用传输层，不偷偷回退本地样本或演示数据。429 不自动循环提交，错误态保留可见的重试入口；首次加载等待和队列状态也可直接识别。

### 真实联调缺口

截至本轮，仓库和已抓取分支中仍没有可启动的 5.4B 后端服务，因此 `GET /api/presets`、`POST /api/compare/preset` 的真实 HTTP 与浏览器端到端尚未执行。含 5.4B 的服务须允许以下四个浏览器来源进行 CORS 预检和请求：

- `http://localhost:5173`
- `http://127.0.0.1:5173`
- `http://localhost:4173`
- `http://127.0.0.1:4173`

本轮验证使用注入式 fetcher 契约测试，不能替代上述四个来源的真实验收。详细结果见 [B2 工程预设前端联调报告](FRONTEND_B2_PRESET_INTEGRATION_REPORT.md)。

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
| `wealthBasis` | 财富口径。财富趋势、分配图、本年读数及政策效果必须与 `wealthShare` 同口径，不把净财富称为总资产。 |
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

输入变化后约 300ms 防抖；拖动时间轴、播放/暂停、重播、切换金额与占比、切换并列/叠加/差值、选择群体和悬停不重新请求完整仿真。同一模式内每次新输入会取消旧请求并用递增序号丢弃迟到响应；跨模式切换则等待当前计算结束，排队期间只保留最后目标，避免同时占用两个后端计算名额。重算期间撤下不匹配的旧图，失败时显示错误说明，并提供重试当前参数或恢复基准的入口。首次加载失败同样显示可见重试入口。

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
