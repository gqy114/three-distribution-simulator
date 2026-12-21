# Phase 5.2 前端真实接口联调报告

日期：2026-12-20

状态：真实接口接入与契约降级已完成并本地提交；视觉布局、浏览器多分辨率截图和录屏由另一 UI 修改任务继续处理。

## 范围与基线

- 分支：`codex/backend-phase2-integration`
- 初始提交：`653290c`
- 后端联调工作树：独立工作树，HEAD `4e35641`（PR #11 合并提交，历史包含 prompt 指定的已审查版本 `4db35e5`）。
- 本轮只修改 `frontend/` 和前端交接文档，不修改后端模型、API 契约、算法、参数和教师确认规则；不修改根目录三份交接文件和 `CHANGELOG.md`。
- 用户要求本地提交、不推送。本轮没有创建 PR。

## 完成内容

### 正式入口与请求层

- `frontend/src/main.tsx` 注入 `createProductionLoader()`，正式生产入口通过 `POST /api/compare` 获取真实结果。
- 新增请求映射：默认 3000 户、50 年、`summary`、`cache: true`、`seed: 42`、`mode: "ordinary"`；税率保持 0～1，门槛按元传输，`amount` 写 `baseline.donation_yuan`，`intervention` 原值写 `intervention_year`，`strength` 写 `policy.intensity`。
- 不提交 UI 别名；门槛未填齐时不伪造 `policy.thresholds`，已填项非法时拒绝请求；不自动回填 `recommendedValue`。
- 新增 `classroomSample.ts` 作为确定性 3000 户联调样本，文件内明确标注不是现实分布或教师确认参数。
- 新增 300ms 防抖、`AbortController`、递增请求序号、旧结果 `stale` 标记、失败保留上一次有效结果、立即重试和错误分类。
- 正式构建没有 loader、接口失败或适配校验失败时不回退演示数据；开发模式无 loader 才显示明确标识的演示数据。

### 合法 `null` 与数据接入

- `wealthShare` 类型改为 `number | null`，适配器读取 `wealthSharesVisualizable`、`wealthSharesReason`、组级可用性和原因。
- 零净财富帧只暂停依赖财富占比的饼图与相关结论；金额、人口、税收、资金流和时间轴继续显示，后续有效年份自动恢复。真实零值保持为 0，不补零。
- 接入帧级 `socialSecurityFund`、`socialSecurityUse`、`medicalBalance` 和两套各 50 项 `funding` 年度资金流。
- 新增 `FundingSummary`，分别显示政策干预情景与基准情景的政府、公益资金来源、去向、余额和单位；第 0 年不伪造年度资金流。
- 接入真实 `population` / `populationShare`，纺锤宽度按人口占比读取；演示数据补充明确标识的人口夹具，不用户数冒充人口数。
- 图二金额在 `wealthBasis: "net_wealth"` 时使用净财富；`summary` 不要求返回仅 `full` 提供的 `charts`。

### 文件清单

- 入口与请求：`frontend/src/main.tsx`、`frontend/src/domain/productionLoader.ts`、`comparisonApi.ts`、`comparisonRequest.ts`、`classroomSample.ts`、`useBackendSimulation.ts` 及对应测试。
- 数据适配：`frontend/src/data.ts`、`frontend/src/domain/backendTimeline.ts`、`backendFixture.test.ts`、`backendTimeline.test.ts`、`dataCapabilities.ts`、`timeline.test.tsx`、两份真实 summary 投影夹具。
- 页面与图表：`frontend/src/App.tsx`、`App.production.test.tsx`、`FundingSummary.tsx`、`Mechanism.tsx`、`DistributionCharts.tsx`、`TrendChart.tsx`、`PolicyComparison.tsx`、`ExperimentObservation.tsx`、`styles.css` 及对应测试。
- 文档：`docs/frontend-data-contract.md`、本报告。

## 真实后端联调证据

使用临时 Vitest 导出脚本直接调用前端 `createSimulationInput(CLASSROOM_DEFAULTS, DEFAULT_TAX_BRACKETS)` 和 `buildComparisonRequest()`，得到真实 3000 户 × 50 年请求，再在隔离后端工作树的虚拟环境中通过 FastAPI `TestClient(app)` 调用真实 `POST /api/compare`。请求和响应的临时 JSON 文件未进入提交。

| 前端情景 | HTTP | `output_level` | 帧数 | 两套资金流 | 响应字节 | TestClient 用时 |
| --- | --- | --- | --- | --- | --- | --- |
| 公益捐赠（默认） | 200 | `summary` | 51 | 各 50 项 | 2,029,492 | 0.801 秒 |
| 再分配 | 200 | `summary` | 51 | 各 50 项 | 2,002,594 | 0.764 秒 |
| 基准情景 | 200 | `summary` | 51 | 各 50 项 | 2,002,563 | 0.759 秒 |

默认公益捐赠响应还由临时 Vitest 用例交给 `adaptBackendTimeline()`。验证结果为：

- `source: "backend"`、`outputLevel: "summary"`；
- 两条情景各 51 帧，两套各 50 项年度资金流；
- 第 15 年末两条情景一致，第 16 年末出现差异；
- 第 0 年五组财富占比和人口字段可用；
- 该临时集成用例 2 项通过。以上是进程内 FastAPI 接口与适配器验证，不是浏览器端到端或性能基准。

零净财富真实响应（5 户 × 50 年、`summary`、2,680,971 字节）投影后作为夹具保留：第 0 年 `wealthSharesVisualizable=false`，五组 `wealthShare=null` 并保留原因；第 1 年恢复，低收入组真实 `0` 与中低收入组有效占比都保留。该行为由 `backendFixture.test.ts` 回归。

## 验证结果

- TypeScript 类型检查：通过。
- ESLint：通过。
- Vitest：15 个测试文件，87 项通过，0 项失败，0 项跳过。
- 正式生产构建：通过；Vite 提示主 JavaScript chunk 为 870.61 kB（gzip 287.58 kB），超过 500 kB 提示阈值为构建警告，不阻塞构建。
- 正式入口数据来源测试：生产无 loader 显示“数据不可用”、开发无 loader 显示“演示数据”，2 项通过。
- 零净财富专项测试：通过。
- 请求竞态、防抖、旧结果标记和重试测试：通过。
- 后端全量单元测试未在本轮重跑；本轮只对真实接口做了上述只读联调。

## 未完成与仍需协调

- 本轮未执行 1920×1080、1366×768、1024×768、390×844、浅色投影、深色主题和展示模式的浏览器截图、录屏与实机验收。这些属于另一 UI 修改任务，不能视为已通过。
- `strength` 当前由界面以百分比显示并按任务要求原值写入 `policy.intensity`；后端将 `intensity` 定义为非负倍数，`1` 表示一倍。界面文案与倍数语义是否继续这样对应，需 UI 对话和教师确认；本轮未自行增加经济换算。
- 后端 `BACKEND_DATA_CONTRACT.md` 中仍有“`wealthShare=null` 应使适配失败”的旧描述；本项目前端已按 Phase 5.2 要求改为局部降级，需要后端文档同步。
- 图一金额目前仍读取总资产口径；图二在 `net_wealth` 声明下使用净财富。图一最终采用总资产、净财富还是另定总量指标，需在视觉修改中明确文案，并待教师确认。
- 3000 户 × 50 年的 `full`、逐户追踪、导出与真实 HTTP 浏览器请求未在本轮另行验收；传输层和请求映射测试已覆盖选项边界。
- 课堂联调样本、3000 户生成分布、税档门槛、人口与收入分组、捐赠参数及 `intensity` 的最终含义均不是教师确认参数，仍待教师确认。

## 2026-12-20 统一版本补充

- `strength` 滑块改为 0～2 倍，1 倍为基准，前端将倍数原值发送为 `policy.intensity`；该输入范围仅为课堂 UI 约定，最终模型参数范围仍待老师确认。
- 参数变化后隐藏带 `stale` 标记的旧结果，避免新情景或参数标题与旧计算数据同时展示；同参数重试时保留的结果仍对应当前输入。
- 前端统一对政策差异执行同一显示量化，非零但低于显示精度时说明方向与精度，不显示成“无差异”或舍入为零。
- 基准情景资金流图明确关闭政策流动画，并与政策干预情景并列；两套年度资金摘要继续读取后端 funding 字段，缺失时显示不可用。
