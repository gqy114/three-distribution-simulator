# 前后端数据契约独立审查（第四阶段）

> 独立审查结果，不替代正式技术决策；审查日期：2026-12-18。
> 基线：`main` `ae6dfea40ec954308049013aa1a018ff19f339fe`（工作树 `phase4-audit`）。
> 说明：本轮审查的是 main 现状；`feature/phase4-backend-integration`（PR #9）中的
> API 契约与集成指南尚未合并，作为待合并参考列在文末，不视为当前 main 已具备能力。

## 1. 审查范围与方法

只读检查：
- `frontend/src/App.tsx`、`main.tsx`、`data.ts`、`DistributionCharts.tsx`、`TrendChart.tsx`、
  `ExperimentObservation.tsx`、`PolicyComparison.tsx`、`Settings.tsx`、`settingsData.ts`、
  `domain/backendTimeline.ts`、`domain/timeline.ts`、`domain/parameterCapabilities.ts`、
  `domain/dataCapabilities.ts`、`domain/taxBrackets.ts`；
- `frontend/src/domain/__fixtures__/backend-payload.json`（真实后端序列化投影）；
- `backend/serialization.py`、`statistics.py`、`policy_analysis.py`、`simulation.py`；
- `docs/frontend-data-contract.md`、`docs/BACKEND_DATA_CONTRACT.md`、`docs/VISUALIZATION_SPEC.md`；
- `docs/API_CONTRACT.md`、`docs/BACKEND_INTEGRATION_GUIDE.md`（仅 PR #9 待合并参考）。

实际运行（main 工作树）：`npx tsc --noEmit` 通过；`node node_modules/vitest/vitest.mjs run`
→ 9 文件、48 项通过 + 1 项跨 PR 集成用例按设计跳过；`npm run lint`、`npm run build`
另见总报告记录。

## 2. 字段级映射表

### 2.1 时间轴与快照级

| 前端字段/读取方 | 后端 main 字段 | 单位/类型 | 映射状态与说明 |
| --- | --- | --- | --- |
| `YearFrame.year`（`backendTimeline.readSeries`） | `snapshots[].year` | 整数 0..years | 一致；适配器要求 51 个快照且 `year === 数组下标` |
| `YearFrame.totalAssets`（`TrendChart`、`ExperimentObservation`、`PolicyComparison`） | `totalAssets`（另 `totalNetWealthWan`、`wealthBasis`、`totalAssetsBasis`） | 万元（总资产，不扣负债） | **口径混用风险**：金额来自总资产，占比来自净财富；见 MAP-03 |
| `YearFrame.totalHouseholds` | `totalHouseholds` | 户 | 一致；加权户数 |
| `YearFrame.totalNetWealthWan` | `totalNetWealthWan` | 万元（净财富） | 一致；`wealthBasis="net_wealth"` 时适配器强制要求 |
| `YearFrame.wealthBasis` | `wealthBasis` | `"net_wealth"` | 一致；适配器仅接受 `net_wealth`（缺省视为 gross 兼容） |
| （未消费）`taxThresholds` | `taxThresholds` | 元/数组或 null | 后端提供逐年税档；前端当前使用本地税率表，不从该字段读；见 MAP-04/08 |
| （未消费）`sampleHouseholds`、`totalPopulation`、`totalNetWealth`、`totalIncome` 等 Metric | 后端提供 | 见契约 | 前端未直接展示；可由扩展功能使用 |
| （未消费）`charts.wealth`、`charts.population` | 后端提供 | — | 前端当前使用顶层 `groups` 而非 `charts` 嵌套；旧适配器仍兼容 |

### 2.2 五组字段

| 前端 `GroupFrame` / 读取方 | 后端 main 字段 | 单位/类型 | 映射状态与说明 |
| --- | --- | --- | --- |
| `code`（按 `GROUPS[index]` 校验） | `groups[].code` | `"01".."05"` | 一致 |
| `label` | `groups[].label` | 中文 | 前端用本地 `GROUPS` 的 label/color/ink；只校验 code |
| `assets`（`TrendChart` 金额、奖金/差异） | `groups[].assets` / `grossAssetsWan` | 万元（总资产） | 一致但为 **gross assets**；`TrendChart` 未按 `wealthBasis` 切换净财富，见 MAP-03 |
| `wealthShare`（图二、图一占比） | `groups[].wealthShare` | ratio（净财富占比） | 一致；前端适配器在 `null` 时抛错并使整套数据不可用（MAP-05） |
| `netWealthWan`（`DistributionCharts.amountWan`） | `groups[].netWealthWan` | 万元（净财富） | 一致；图二金额在 `wealthBasis="net_wealth"` 时使用 |
| `households` | `groups[].households` | 户（加权） | 一致 |
| `householdShare` | `groups[].householdShare` | ratio | 一致；用于户数口径（图三辅助、课堂问题） |
| `population` / `populationShare` | `groups[].population` / `populationShare` | 人 / ratio | 一致；图三纺锤以 `populationShare` 宽度，且要求所有快照 `populationAvailable` 与 `populationShareAvailable` 为 true |
| `populationAvailable` / `populationShareAvailable` | 同名 | bool | 一致；缺失时适配器默认 false |
| `savings`（传导字段） | `groups[].savings` | Metric，元 | **唯一已提供的传导字段**；前端 `readMetricField` 按 CNY 转万元（除以 10000 一次） |
| `effectiveTaxRate`、`taxableIncome`、`taxPaid`、`socialSecurityFund`、`socialSecurityIncome`、`socialSecurityUse`、`propertyIncome` | **后端 main 未提供** | — | 前端读取为 `undefined`，传导链/详情显示“暂无数据”；见 MAP-02 |
| `incomeTotal`、`incomeShare`、`fixedAssets`、`totalAssets`、`debt`、`netWealth`、`netWealthShare`、`meanIncome`、`meanNetWealth`、`taxTotal`、`donationTotal`、`medicalTransferTotal`、`charityTransferTotal` | 后端提供 | Metric | 前端适配器未读取；供后续传导链或详情使用；不影响三张主图 |

### 2.3 参数与控制

| 前端控件/能力 | 后端 main 对应能力 | 状态 |
| --- | --- | --- |
| 情景 A/B/C、捐赠力度 `strength`、基准金额 `amount`、实施年份 `intervention` | `Scenario` 的 `rates`、`intensity`、`donation_amount`、`intervention_year`；main 无 HTTP 接口 | 仅驱动本地 demo 曲线；正式前端尚未注入 `loadSimulation` |
| 五档边际税率、四档税档门槛（专业设置） | `Rules.rates` / `Rules.thresholds` 可由调用方显式配置；main 无 HTTP 请求对象 | 未接入：`FRONTEND_FALLBACK_PARAMETER_CAPABILITIES` 仅列 `scenario/strength/amount/intervention`，Settings 标为“暂不影响曲线” |
| 能力声明 | `readParameterCapabilities` 期望 `payload.capabilities.supportedParameters` | main `serialize_comparison()` 输出中没有 `capabilities`；适配器回退到前端 fallback（MAP-04） |
| `grouping` 动态分组 | main 后端支持 `GroupingConfig`；前端无控件、无请求 | 仅后端能力，未接入前端 |

## 3. 审查发现

### MAP-01（P1）正式入口仍使用 demo 数据，生产页面未注入后端加载器
- 严重程度：P1（正式交付必须由真实后端计算；当前正式构建仍为演示曲线）。
- 文件及位置：`frontend/src/main.tsx:7-8`（`<App />` 无 props）、`frontend/src/App.tsx:46,125,192-195`（`loadSimulation` 可选，未提供时 `source:"demo"`）、`frontend/src/data.ts:146-155`（`demoWorldFrames`）。
- 依据：`docs/frontend-data-contract.md` §分工与当前状态、§三种运行边界；A3 决定（Mock 仅限开发，生产必须真实后端）。
- 触发条件：`npm run dev`、`npm run build`、正式部署入口直接打开页面。
- 输入示例：无 `loadSimulation` prop 的 `<App />`，任意课堂设置。
- 实际结果：`simulation.source === "demo"`，始终使用 `demoWorldFrames`；页面显示“开发预览 · 演示数据”，不会调用任何后端接口。
- 预期结果：正式构建由 `loadSimulation` POST 到本地 FastAPI（PR #9 的 `/api/compare` 与 `BACKEND_INTEGRATION_GUIDE.md`），返回真实 `baseline/intervention` 载荷；仅在显式开发 Mock/离线 Demo 中使用演示数据。
- 教学影响：教师看到的曲线不是由模型计算，无法用于课堂正式演示和结论讨论。
- 修复建议：前端协作者在 `main.tsx` 注入真实 loader（或按部署配置构造），保持 `adaptBackendTimeline` 校验；开发模式允许显式 fallback；补一个 `VITE_*` 开关与端到端测试。
- 验证方法：启动 PR #9 服务 → `loadSimulation` 请求 → 页面 `source` 为 `backend`；断网/非 200/非法负载时显示“数据不可用”；`npm test`/构建通过。
- 状态：已实际运行/只读检查（main）。

### MAP-02（P1）传导链 7 个字段后端未提供
- 严重程度：P1（传导链教学功能不完整；字段合同已声明“待后端提供”）。
- 文件及位置：`frontend/src/domain/backendTimeline.ts:7-27`（`CONDUCTION_FIELDS` 与单位）、`frontend/src/data.ts:13-22`；`backend/serialization.py:_group_payload`（仅 `savings` 等，无 `effectiveTaxRate`、`taxableIncome`、`taxPaid`、`socialSecurityFund`、`socialSecurityIncome`、`socialSecurityUse`、`propertyIncome`）；`docs/frontend-data-contract.md:101-130`。
- 依据：`AGENTS.md` 三图联动与传导链合同；PR #5–#8 契约文档。
- 触发条件：正式前端加载真实后端载荷；用户打开传导链/详情查看这些字段。
- 输入示例：现有 `backend-payload.json` 或 `serialize_comparison(...)` 的任一快照组。
- 实际结果：上述 7 个字段缺失 → `readMetricField` 返回 undefined → 传导链显示“暂无数据/缺失”，无法展示税额、应纳税所得额、社保收支、财产收入等。
- 预期结果：按 `docs/frontend-data-contract.md` 的单位与可用性约定提供（或明确重新定义哪些字段前端改用 `taxTotal`、`savings` 等已有字段映射）。
- 教学影响：无法讲解“税收—社保—公益”传导路径与逐户负担。
- 修复建议：Codex 在后端序列化中补充契约字段（保留 Metric object 与 unavailable 语义）；或前端协作者按已确认字段重新定义传导链映射；需更新 `BACKEND_DATA_CONTRACT.md` 与夹具并跑契约测试。
- 验证方法：夹具/真实 JSON 经 `adaptBackendTimeline` 后 `metrics` 包含全部字段，且单位校验通过；补充字段级回归测试。
- 状态：只读确认（main）；与 `docs/frontend-data-contract.md` 的“待后端提供”一致。

### MAP-03（P1）图一金额为总资产而图二/图一占比为净财富口径，存在跨图口径混用风险
- 严重程度：P1（影响课堂对“财富/资产”的讲解，且与待老师确认的图一指标相关）。
- 文件及位置：`backend/serialization.py:127-132`（`totalAssets`/`totalAssetsBasis="gross_assets"`、`wealthBasis="net_wealth"`）、`66-69`（组级 `assets`/`grossAssetsWan` 与 `netWealthWan`）；`frontend/src/TrendChart.tsx:93-101,110,371,401-410`（金额用 `groups[].assets`、`frame.totalAssets`；占比用 `wealthShare`）；`frontend/src/DistributionCharts.tsx:19-31`（图二金额按 `wealthBasis` 切净财富）。
- 依据：`AGENTS.md`“分别记录收入、财富与 GDP 的定义和单位；检查跨图引用的时间点与分组是否一致”；`docs/BACKEND_DATA_CONTRACT.md` §3；`docs/ECONOMIC_RULE_CONFIRMATION.md` 第 8 项（图一指标待老师确认）。
- 触发条件：使用真实后端载荷（`wealthBasis="net_wealth"`）打开图一“金额”模式并同时看占比或图二。
- 输入示例：`serialize_comparison(sample, accounts, baseline, policy, ...)` 的任意快照。
- 实际结果：图一金额（万元/亿元）按总资产（不扣负债）绘制/读数，图一占比与图二按净财富计算；同一图/跨图切换金额/占比时口径改变，标签仍分别写“家庭总资产”与“财富占比”。
- 预期结果：图一总量指标由老师确认（净财富总量或总资产/其他）；在确认前，UI 至少显式标注金额与占比各自口径，避免把“总资产”与“净财富占比”混读；如确认净财富总量，后端已有 `totalNetWealthWan`、`netWealthWan`，图一金额应改用净财富并更新标签/契约。
- 教学影响：学生可能把“总资产”和“财富（扣负债）”当作同一概念，尤其高负债组差异明显；与 Q6/A8 未决事项直接相关。
- 修复建议：负责人/老师确认图一指标；确认前前端协作者至少在 TrendChart 的金额/占比模式显示口径说明，并按 `wealthBasis` 处理；Codex 在契约中保留两种口径字段并明确 `totalIndicator`。
- 验证方法：对同一后端载荷比较图一金额/占比与图二份额；检查标签与 `wealthBasis` 一致；补充前端测试。
- 状态：只读确认；数值口径由契约字段直接验证。

### MAP-04（P1）参数能力声明缺失且税率/门槛控件未传导到引擎
- 严重程度：P1（专业设置中的税率/门槛修改不会影响真实计算，且能力声明与契约不一致）。
- 文件及位置：`frontend/src/domain/parameterCapabilities.ts:11-39`（读取 `payload.capabilities.supportedParameters`，否则 fallback 四个键）；`frontend/src/settingsData.ts`（`tax0..tax4`、`tax0Limit..`）；`frontend/src/Settings.tsx:117-200`（未接入项提示“已记录，当前不会改变图表”）；`backend/serialization.py:build_comparison_payload`（无 `capabilities`）；`frontend/src/main.tsx` 无 loader。
- 依据：`docs/frontend-data-contract.md` §能力声明与参数接入状态；`AGENTS.md` 参数修改须传导；`docs/BACKEND_DATA_CONTRACT.md` 参数能力。
- 触发条件：用户在专业设置修改税率或税档门槛。
- 输入示例：在 Settings 将第 1 档税率从 5% 调到 10%，打开 1920×1080 页面并对比曲线/传导链。
- 实际结果：main 页面 `parameterCapabilities.source="frontend-fallback"`、`supportedParameters` 仅 4 项；税率/门槛项显示“暂不影响曲线”，修改不会发送到后端；且当前正式构建使用 demo，所有参数都不影响引擎。
- 预期结果：正式模式由后端 `GET /api/parameters` 或响应中的 `capabilities` 声明支持项；前端将修改后的 `rates`/`thresholds` 显式映射到请求（PR #9 `Run`/`Comparison` 已支持显式配置）；未接线项不可伪装为已生效；刷新/恢复重置策略清晰。
- 教学影响：教师调整税率做政策实验时，图表不变化或只有 demo 变化，会得出错误因果印象。
- 修复建议：前端协作者按 `BACKEND_INTEGRATION_GUIDE.md` 绑定 loader、`capabilities`、税率/门槛请求映射与错误提示；Codex 确认 `capabilities` 是否随 `compare` 响应返回或由 `/api/parameters` 提供；更新契约测试。
- 验证方法：修改每个控件 → 拦截请求确认字段变化 → 真实服务返回相应政策效果；未支持项 UI 标为只读/未接入；前端测试覆盖。
- 状态：只读检查与前端测试（main）。

### MAP-05（P2）`wealthShare` 不可用时适配器抛错导致整套数据不可用
- 严重程度：P2（失败关闭可接受，但损失其他图表的可用展示，且与 `wealthShareAvailable` 字段语义不完全一致）。
- 文件及位置：`frontend/src/domain/backendTimeline.ts:117-121`（`wealthShare === null` 时抛出“净财富占比不可用”）；`backend/serialization.py:70-74`（`wealthShare` 可为 null 并带 `wealthShareReason`）；`backend/statistics.py:307-318`（负/零净财富时整组份额不可用）。
- 依据：`docs/BACKEND_DATA_CONTRACT.md` §6 边界状态；`docs/frontend-data-contract.md` §校验、来源与回退。
- 触发条件：任一年份任一组的净财富总量非正或出现负净财富组（例如外部导入样本含负财富）。
- 输入示例：组净财富为负的合成载荷，或零净财富样本。
- 实际结果：`adaptBackendTimeline` 抛错，`App` 进入 `source:"unavailable"` 页面，所有图/传导链均不显示；而载荷本身对图一金额、人口、收入等仍可能可用。
- 预期结果：按契约应明确：是 fail-closed 整页不可用（当前行为）还是图二显示“不可用”而其它图正常；至少与 `wealthShareAvailable` 语义、文档和测试保持一致。
- 教学影响：负财富或全零样本时整页不可用；若老师想展示“负财富”教学案例，无法看到收入/人口等其他图。
- 修复建议：负责人/前端协作者确认可用性策略；若按图降级，适配器保留 null 与 reason，图表显示不可用面板；若坚持整页 fail-closed，应更新契约与文档并在 UI 明确说明。
- 验证方法：构造 `wealthShare:null` 夹具，断言 UI 行为与所选策略一致。
- 状态：只读检查/设计建议。

### MAP-06（P2）演示数据缺少人口字段，开发预览中纺锤图显示不可用
- 严重程度：P2（仅开发/离线演示；符合“不以户数替代人口”的原则，但演示体验不完整）。
- 文件及位置：`frontend/src/data.ts:99-134`（demo 生成 `YearFrame` 仅含 `households`/`householdShare` 和 assets 份额，无 `population`/`populationShare`/`available`）；`frontend/src/DistributionCharts.tsx:379-397,497-506`（缺人口即显示“人口数据不可用：后端未提供…”）。
- 依据：A3/负责人决定（开发预览允许 demo；正式交付必须真实后端）；`docs/VISUALIZATION_SPEC.md` 图三人口口径。
- 触发条件：无后端 loader 的 `npm run dev` 或离线 Demo。
- 输入示例：默认页面 / `npm run demo`。
- 实际结果：dev/离线 demo 打开后图三显示人口不可用（不冒充户数）；图二以 demo 的“资产份额”替代净财富份额。
- 预期结果：作为演示可接受（无额外 UI 标识要求外的“演示数据”已显示）；若演示需展示纺锤，应在 demo 数据中显式合成人口与 populationShare 并标注虚拟；正式模式必须使用后端数据。
- 教学影响：开发预览只看到 2/3 图有效，影响内部验收；不影响正式口径，但可能误导协作者。
- 修复建议：在 demo 数据中补充明确标注的虚拟人口（可选）或文档注明预览限制；正式接入按 MAP-01。
- 验证方法：`npm run dev`/`npm run demo` 检查图三状态；正式接入后检查人口来源为后端。
- 状态：已实际运行（此前 dev server 预览）/只读检查。

### MAP-07（P3）后端 `taxThresholds` 未被前端消费，动态税档无法在专业设置显示
- 严重程度：P3（当前动态税档仅后端实验能力；若老师确认后需展示再接入）。
- 文件及位置：`backend/serialization.py:115-118,133`（逐年 `taxThresholds`）；`frontend/src/domain/backendTimeline.ts`（未读取）；`frontend/src/settingsData.ts`（`tax0Limit..` 为本地静态配置）。
- 依据：第三阶段动态阈值功能；`docs/BACKEND_DATA_CONTRACT.md` §12。
- 触发条件：后端使用 `tax_threshold_schedule` 且前端展示“专业设置→税档门槛”。
- 输入示例：动态门槛实验载荷（年份 1 起阈值变化）。
- 实际结果：前端仍显示默认/手工门槛，无法看到后端实际使用的逐年门槛。
- 预期结果：若教师确认动态税档，前端从快照 `taxThresholds` 读取并标注不可用/变化年份。
- 教学影响：教师看不到动态门槛，可能误以为门槛固定；当前动态阈值仍为实验能力，可延后。
- 修复建议：前端接入阶段一并处理；当前文档注明限制。
- 验证方法：动态门槛载荷经适配器后 UI 显示逐年门槛；补充测试。
- 状态：只读检查；建议后续版本。

### MAP-08（通过项，非缺陷）
- 时间轴：前端 `FRAME_COUNT=51`、`isAffected(year, policyYear) = year > policyYear`、`firstAffectedYear=n+1` 与后端 `year <= intervention_year` 基线及 `first_affected_snapshot=n+1` 一致；适配器强制 51 快照与 `year === index`；预政策年 `sameSnapshot` 校验通过（`docs/frontend-data-contract.md`、`frontend/src/domain/timeline.ts:1-44`、`backend/simulation.py:17-27`；本轮后端边界测试与前端 48 项测试通过）。
- 三图同帧同情景：`App` 用单一 `year` 位置同时传给三图；`worlds.baseline/intervention` 来自同一载荷；图二 `year`/`group` 与图一/三一致；适配器先校验两情景第 0 年相同与预政策年相同。
- 图三人口口径：正式后端路径以 `populationShare` 为宽度；缺人口/占比不可用时整页显示原因，**没有回退户数**（`DistributionCharts.tsx:379-397,497-506`）——符合要求。
- 过期术语：`grep` `frontend/src` 的 `未干预|无政策|未干预世界` **0 命中**；仅在归档/术语对照文档（`docs/FRONTEND_LOG.md`、`AGENTS.md`、`backend/README.md` 的对照表与 `CURRENT_STATE.md` 历史说明）出现，属于禁止性/归档说明，不是现行 UI 文案。
- 单位一次换算：适配器对 `savings` 等 CNY Metric 除以 10000 一次；`DistributionCharts.amountWan` 在净财富口径直接使用 `netWealthWan`（已是万元），不重复除；`TrendChart` 将 `totalAssets` 万元除以 10000 显示亿元一次。当前未发现重复换算；但传导字段缺失（MAP-02）导致除 `savings` 外无法验证换算。
- 前端构建/测试：main 工作树 `npx tsc --noEmit` 退出 0；Vitest 9 文件 48 项通过 + 1 项跳过；`vite build` 见总报告。

## 4. 结论与归属

| 问题 | 级别 | 归属 | 处理建议 |
| --- | --- | --- | --- |
| MAP-01 正式入口仍 demo | P1 | 前端协作者 | 注入真实 loader，按 PR #9 集成指南联调；正式构建禁止默认 demo |
| MAP-02 传导字段缺失 | P1 | Codex + 前端协作者 | 后端补契约字段或双方重定映射；补契约测试 |
| MAP-03 图一金额总资产 vs 占比净财富 | P1 | 负责人/老师 + 前端协作者 | 先确认图一指标；确认前 UI 标注口径，勿混读 |
| MAP-04 参数能力/税率门槛未传导 | P1 | 前端协作者 + Codex | 绑定 capabilities 与请求映射；未接入项提示保持 |
| MAP-05 wealthShare null 整页不可用 | P2 | 负责人/前端协作者 | 明确按图降级或 fail-closed 策略并文档化 |
| MAP-06 demo 缺人口 | P2 | 前端协作者 | 可选合成虚拟人口或文档说明；正式模式走后端 |
| MAP-07 动态税档未显示 | P3 | 前端协作者 | 待老师确认动态税档后接入 |

**图一/图二/图三特别核查结论**：图二份额来自与后端同一年份同一情景（适配器与测试通过，但正式入口尚未接后端，见 MAP-01）；图三正确使用人口口径并拒绝户数回退（通过）；图一总量指标当前为“家庭总资产”，经济含义与老师确认的图一指标仍待定，且与图二净财富份额口径不一致（MAP-03）；过期术语扫描通过；正式构建存在默认使用 Mock/demo 的风险（MAP-01）。

## 5. Phase 4.1 前后端契约复审追加（2026-12-19，PR #9 `fe1751b`）

> 保留上文 main `ae6dfea` 历史审查；PR #9 仍未合并。本节针对最新后端 + 现有 main 前端（未改）真实 HTTP 适配验证。

- **真实 HTTP**：最新后端启动本地 uvicorn，3 户（含空组）×50 年 summary/full 均 200、51 帧；full 尺寸 4,165,164 bytes，summary 1,972,756 bytes（3000 户 50 年见性能报告）；经独立临时前端副本（不修改 `frontend/`）替换夹具测试：full 现有+新增适配测试 **53/53 通过**，summary 默认环境 **52 通过+1 跳过**（仅 full 的 charts 集成用例）。详见 `docs/PHASE4_1_INTEGRATION_REVIEW.md`。
- **传导字段**：后端已提供组级 `effectiveTaxRate`、`taxableIncome`、`taxPaid`、`socialSecurityIncome`、`propertyIncome` 与帧级 `socialSecurityFund`、`socialSecurityUse`、`medicalBalance`；组级 fund/use 明示 unavailable（专项不分摊）；独立按 tracking 加权重算、账户守恒、第 0 年不可用、`propertyIncome` 不重复计入均通过。前端 `backendTimeline.ts:7-15` 仍只从组级读取 7 字段（含 fund/use），未读取帧级；`MAP-02` 状态更新为 **PARTIALLY_FIXED（后端完成、前端待改并读取帧级）**。
- **能力/权限键**：后端 `capabilities`、OpenAPI、元数据/实际校验一致性通过（policy 的 `spending_fraction`/`wealth_basis` 422 UNSUPPORTED_POLICY，baseline 生效；timing 元数据修正）。但前端 `taxRateCapabilityKey`/`taxLimitCapabilityKey` 使用 `tax0..tax4`/`tax0Limit..`，后端 supportedParameters 无这些键；真实 HTTP 下 `isParameterWired` 均为 false（新增 **P41-03，P1**）。`MAP-04` 更新为 **PARTIALLY_FIXED（后端能力/参数完成；税率键与正式入口待前端/契约协调）**。
- **MAP 状态更新**：
  - MAP-01 **FRONTEND_PENDING（未修复）**：`frontend/src/main.tsx:7` 仍 `<App />`；正式入口未注入 `loadSimulation`，默认 demo；现有 main `VITE_BACKEND_INTEGRATION=true` 因旧夹具缺 funding/charts 出现 1 失败/48 通过（旧夹具陈旧，不应作为真实后端通过依据）。
  - MAP-02 **PARTIALLY_FIXED**：见上。
  - MAP-03 **PENDING_DECISION**：图一总资产 vs 净财富口径仍待老师/负责人，前后端未改；后端字段已严格区分。
  - MAP-04 **PARTIALLY_FIXED**：capabilities 可读、amount/scenario/strength/intervention 等可映射；tax0/tax0Limit 键缺口（P41-03）、正式入口未接。
  - MAP-05 **FRONTEND_PENDING**：`backendTimeline.ts:117-121` 对 `wealthShare:null` 仍抛错（main 前端未改）；按图降级/fail-closed 策略仍待负责人/前端。
  - MAP-06 **FRONTEND_PENDING**：demo 缺人口字段等 main 前端未改；正式模式需走后端。
  - MAP-07 **FRONTEND_PENDING**：后端逐帧 `taxThresholds` 已提供；前端未消费，待老师确认动态税档后接入。
- **权限/契约新增问题**：P41-04（`baseline.medical_standard` 元数据 `baselineEditable=false` 但 `/api/simulate` 接受 2000；compare 422），P2；P41-06（动态分组导出仅 initial/external_fixed，无 current_group），P2；P41-07（`BACKEND_DATA_CONTRACT.md:137` 残留旧 `pp`），P3；完整字段见 `PHASE4_1_ISSUE_TRACKER.md`。
- **前端接入结论**：可以开始正式前后端联调（后端 7 接口/错误契约/summary/full/缓存稳定；真实 HTTP 已被现有适配器在临时副本读取），但**尚不具备课堂演示条件**：正式入口仍 demo、前端帧级社保字段/税率能力键/不可用态未处理、图一口径未确认、无真实浏览器/教室设备验收、single≤1s 与 summary≤3s 未达。适配器测试不能替代页面验收。**MAP-01/02/03/05 与 P41-03 是真实三图展示/联调的关键阻断项（按归属分工处理）。**
