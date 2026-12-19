# Phase 4.1 前后端真实集成独立验收

**日期**：2026-12-19；**后端**：PR #9 `fe1751b`（独立 worktree，未修改 Codex 工作区）；**前端**：main `ae6dfea`（未修改协作者源码；真实 HTTP 适配测试在独立临时副本进行）。
**证据**：`docs/phase4_1-audit-verification.json`、`docs/phase4_1-http-benchmark.json`；真实 HTTP 50 年 summary/full 响应与临时前端副本位于本机临时目录（未提交逐户/完整响应样本到仓库或 Dropbox）。

## 1. 真实 HTTP 服务与输出

- 用隔离 venv 启动最新 `backend.api:app` uvicorn，真实 POST 生成 3 户（low/lower_mid/high，含空组）×50 年、干预年 15、强度 2 的 HTTP 响应：
  - summary：约 0.18s、**1,972,756 bytes**、51 帧 × baseline/intervention；
  - full：约 0.29s、**4,165,164 bytes**、51 帧 × baseline/intervention。
  - 3000 户 50 年另见性能报告：summary 5.312s、full 5.444s；命中 48ms/49ms。
- 两个等级均返回 `capabilities`（health/parameters/compare 同源）、`cache/off`、`outputLevel`、`metadata`；`supportedParameters` 含 `amount`/`scenario`/`strength`/`intervention`/`aliases` 等；不含 `tax0..tax4`/`tax0Limit..`（P41-03）。
- 真实 HTTP 的 51 帧、第 0 年一致、干预年 15 当前年末仍一致、第 16 年首次允许变化；适配器与独立测试均验证。

## 2. 前端测试/构建结果（main 工作树，未改源码）

| 命令/项 | 结果 |
| --- | --- |
| `node node_modules/typescript/bin/tsc --noEmit` | 通过（exit 0） |
| `node node_modules/eslint/bin/eslint.js src vite.config.ts` | 通过（exit 0） |
| `node node_modules/vitest/vitest.mjs run`（默认） | **48 项通过 + 1 项按设计跳过（49）**，9 文件通过 |
| `VITE_BACKEND_INTEGRATION=true`（main 现有夹具） | **1 失败 / 48 通过**：现有 `backend-payload.json` 缺 `funding`/`charts`，旧集成用例要求 PR #7 完整夹具；`tsc/eslint` 不受影响 |
| `node node_modules/vite/bin/vite.js build` | 成功（仅有 >500kB chunk 警告） |
| 真实浏览器/投影/教室设备 | **未执行**（无课堂场景/设备；本轮只做 HTTP+适配器与临时副本测试） |

main 前端 `main.tsx:7` 仍是 `<App />`，未注入 `loadSimulation`（MAP-01 未修复）；正式构建默认 demo。`App({loadSimulation})`、错误不静默回退 demo、AbortSignal 路径在源码中存在，但正式入口未接线。

## 3. 真实 HTTP → 现有前端适配器（独立临时副本）

为不改协作者源码，复制 `frontend/src` 等至临时目录（node_modules 用 junction），把真实 HTTP summary/full 输出分别放入夹具，并添加临时测试 `phase41Adapter.test.ts`（未提交前端业务变更）：

- **full 输出 + `VITE_BACKEND_INTEGRATION=true`**：现有 9 个测试文件加临时适配测试，共 **10 文件 53 项全部通过**（含 main 原先因夹具陈旧失败的真实集成用例；完整 full 带 funding/charts）。
- **summary 输出 + 默认环境（不启用仅 full 的集成用例）**：**10 文件 52 项通过 + 1 项跳过**；summary 适配器基本读取通过；现有 second 集成用例明确要求 full 的 `charts`，不应在 summary 上开启。
- 临时适配检查结论：
  - 51 帧、5 组、第 0 年与第 15 年一致、第 16 年不同；units/capabilities 可读；`source="backend"`；`amount` 在 supportedParameters 中；`wealthBasis="net_wealth"`、净财富/总资产/人口口径通过适配器测试；
  - 5 个组级传导字段（effectiveTaxRate、taxableIncome、taxPaid、socialSecurityIncome、propertyIncome）可读且 available=true；
  - 组级 `socialSecurityFund`/`socialSecurityUse` 按设计 unavailable（value=null），但**帧级**字段在 payload 中 available=true；现有前端 `backendTimeline.ts:7-15` 只从 group 读这 7 个字段，未把帧级 fund/use 映射进 UI 数据；因此 UI 若使用组级字段会得到不可用（MAP-02 后端已补、前端未改）；
  - 前端 `taxRateCapabilityKey(i)`/`taxLimitCapabilityKey(i)` 生成 `tax0..tax4`/`tax0Limit..`，真实后端 supportedParameters 无这些键；临时副本实测 `isParameterWired` 对 `tax0`、`tax0Limit` 均为 **false**（P41-03）；
  - `wealthShare===null` 时 `backendTimeline.ts:117-121` 仍抛错，整份数据集失败（MAP-05 仍待前端/负责人决定按图降级或 fail-closed）。

## 4. 七个传导字段独立核对

真实 HTTP/引擎结果（3 户 50 年、含 tracking 请求）与独立重算一致，详见 Phase4.1 测试 `test_transmission_fields_and_funds`：
- `effectiveTaxRate` = 组 `taxPaid / incomeTotal`；分母为组初次分配收入（含财产收入）；收入非正时不可用。
- `taxableIncome` = 组内逐户 `max(income − donation, 0)` 加权求和；关闭所得税时不可用；含税前捐赠扣除。
- `taxPaid` = 组加权实缴税款；`taxTotal` 与实缴一致。
- `socialSecurityFund`（帧）= 0.10 × 当年加权税收（`government.newMedicalAllocation`）；`socialSecurityUse`（帧）= `government.medicalActualPayment`；组级两项不可用并给原因（专项不分摊）；`medicalBalance` = 期初/上期余额 + 计提 − 实际给付；与 funding 明细一致。
- `socialSecurityIncome`（组）= 组加权实际收到的医疗转移；全户合计与帧级 use 一致；专项另含结转/缺口口径；第 0 年年度流量 unavailable、余额为 accounts 期初。
- `propertyIncome` = 初次收入 − 当期劳动收入；已包含在 `incomeTotal` 中，无重复计入；校验 `propertyIncome + 劳动收入 = incomeTotal` 通过。
- 第 0 年：income/tax/donation/medical/property 等年度流量均 available=false、value=null、reason；`medicalBalance` 为期初账户；无不平等分析。检查通过。

## 5. 三张图与动态分组

- 总资产（`totalAssets`/`grossAssetsWan`，万元）与净财富（`totalNetWealthWan`/`netWealthWan`，已扣债）、收入总量、外生 GDP（不可用）严格区分；图二 `wealthShare` 使用净财富分母；图三 population/populationShare 使用加权人口。
- 三图共享年份轴（0..N，51 帧）与前/后端 `year <= intervention_year` 语义；适配器强制 51 帧与预政策一致。
- `fixed_initial`、`fixed_threshold`、`weighted_quantile` 三模式均 200；统计分组不改变 tax/donation/medical/总财富/人口，仅组内统计变化；空组/同值块/目标份额标志已提供。`weighted_quantile` 仅目标份额实验模式，不应表述为自然阶层演化。
- 未真实浏览器截图/设备验收；三图页面级展示不能由适配器测试替代。

## 6. 集成准备度结论

1. **可以开始正式前后端联调**（API 契约已具备且可复现）**，但必须按条件推进**：后端七接口/错误契约/summary/full/缓存已可稳定给前端；真实 HTTP summary/full 已被现有适配器（临时副本）读取；但正式入口尚未接线，且存在以下前置/并行修复。
2. **已稳定接口**：`GET /api/health`、`GET /api/parameters`、`POST /api/simulate`、`POST /api/compare`、`POST /api/interaction`、`POST /api/experiments`、`POST /api/export` 正常路径与错误结构；summary/full 共同指标一致；缓存命中正确（48–49ms）。pydantic/fastapi 依赖仅在 PR #9 分支，main 尚不提供。
3. **前端需调整字段/行为**：
   - `main.tsx` 注入真实 `loadSimulation`（POST `/api/compare`、AbortSignal、非 2xx/非法 JSON/断网显示数据不可用，不静默回退 demo）；正式入口禁止默认 demo（MAP-01）。
   - 7 个传导字段：5 个组级字段已可读；`socialSecurityFund`/`socialSecurityUse` 从**帧级**读取，组级不可用；`medicalBalance` 帧级；适配器/类型/传导图同步调整（MAP-02）。
   - 税率/门槛控件使用 `rates`/`thresholds` 与索引或后端补 `tax0..tax4`/`tax0Limit..`；当前能力键不匹配会继续显示“暂不影响曲线”（P41-03）。
   - 明确 `wealthShare:null` 的按图降级或 fail-closed 策略（MAP-05）；demo 缺人口字段/默认演示数据处理（MAP-06）。
   - 图一总量口径待老师/负责人确认后统一（MAP-03）；确认前 UI 标注口径；动态税档展示待确认（MAP-07）。
   - 导出动态分组若要显示 current_group，需与 Codex 对齐 P41-06。
4. **仍会阻断三张图真实展示/课堂验收的问题**：MAP-01（正式入口仍 demo，直接阻断正式三图真实数据）；MAP-02 前端未读取帧级社保字段/组级不可用；P41-03 税率/门槛控件能力键不匹配；MAP-03 图一口径未确认；MAP-05 空份额整页失败。P41-04 基准标准元数据歧义、P41-06 动态导出缺口属于契约/导出风险。
5. **当前不具备课堂演示条件**：前端正式入口未接真实 API；真实浏览器/投影/三种视口/深浅主题/断网与不可用态未验收；老师未确认经济规则（图一口径、税档门槛等）；性能目标 single≤1s、summary≤3s 未达；请勿把适配器测试当作课堂页面验收。

## 7. 11db25a 小范围复审追加（2026-12-19 晚）

- **P41-03 已关闭（P1 → VERIFIED_FIXED）**：真实 HTTP `/api/parameters`/响应 `capabilities` 含 `tax0..tax4` 与 `tax0Limit..tax3Limit`（aliases 指向 `rates.0..4`、`thresholds.0..3`）；在独立临时前端副本用真实 HTTP 文件夹具运行 TypeScript：`taxRateCapabilityKey(0..4)` 与 `taxLimitCapabilityKey(0..3)` 经 `isParameterWired` 全部 true（临时测试 1/1 通过）；实际修改 policy rates/thresholds 后真实 HTTP 干预税收改变。`FRONTEND_BACKEND_FIELD_CONTRACT`/`API_CONTRACT` 4.1.2/`FRONTEND_PHASE4_HANDOFF` 已补充税率/门槛键与单位说明。
- **P41-04 已关闭（P2 → VERIFIED_FIXED）**：元数据同时给 `baselineEditable=false` 与 `simulateBaselineEditable=true`，文档明确比较/批量/交互基准限 1500、单路径 simulate 允许敏感性输入；真实 HTTP `/api/simulate` 基准 2000 返回 200，`/api/compare` 返回 422 `INVALID_EXPERIMENT`。
- **真实 HTTP 输出与现有适配器**：11db25a 3 户（含空组）×50 年 summary（1,973,142 bytes）/full（4,165,550 bytes）51 帧；临时前端副本用新的真实 HTTP 夹具运行：full 现有+Phase4.1 临时适配测试 **54/54 通过**（11 文件）；summary 默认环境 **53 通过 + 1 跳过**（仅 full charts 集成用例跳过）；`phase412Controls.test.ts` 通过。仍属临时副本适配器测试，不是正式页面/课堂验收。
- **仍未变以实现阻断**：`frontend/src/main.tsx:7` 正式入口仍 `<App />`（MAP-01），未改前端；前端帧级 `socialSecurityFund/Use` 未按新字段接入（MAP-02）；图一口径待确认（MAP-03）；`wealthShare:null` 降级策略未定（MAP-05）；demo 人口字段（MAP-06）；动态税档展示（MAP-07）。上述为前端协作者/负责人/老师后续事项，不由 PR #9 后端解决；**尚不能课堂演示**（真实浏览器/投影/设备未验收）。
