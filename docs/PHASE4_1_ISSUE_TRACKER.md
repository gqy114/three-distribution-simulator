# Phase 4.1 问题闭环追踪表

**审查日期**：2026-12-19（Asia/Shanghai）
**审查对象**：PR #9 `feature/phase4-backend-integration`，`b904823 → fe1751b`（fe1751b 为实际 fetch 到的 head）；历史基线 main `ae6dfea`。PR #10 `feature/phase4-audit-and-handoff` 的 Dropbox/根交接为独立审查分支。
**独立验证**：`tests/test_phase4_audit.py`（旧版 15 项 OK expected failures=4；新版 15/15 通过）、`tests/test_phase4_audit_phase41.py`（13 项：9 通过 + 4 expected failures 对应新发现 P41-01/02/03）、`scripts/phase4_audit_pr9_verify.py`（新版 58/58 通过）、`scripts/phase4_audit_snapshot.py`（52,183 共同数值字段最大绝对差 0.0）、`scripts/phase4_audit_phase41.py`、真实 HTTP/前端临时副本测试。
**状态取值**：VERIFIED_FIXED / PARTIALLY_FIXED / NOT_FIXED / REGRESSION / NEW_FINDING / PENDING_DECISION / FRONTEND_PENDING / NOT_VERIFIED。未把 Codex 自报当作关闭依据。

## 一、历史问题闭环

| 编号 | 原级别 | 原问题 | Codex 修复方式 | 独立复现/验证方法 | 实际结果 | 剩余风险 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AUD-01 | P2 | `interaction_from_paths` 不校验初始政府/医疗/公益账户与逐户初始储蓄 | `simulation.py` 增加 `opening_sample`/`opening_accounts`/`applied_rules`；`interaction_analysis._validate_paths` 校验期初账户、逐户样本、签名、干预前一致、第 1 年收入、实际规则 | 旧版 b904823 原 2 反例 expectedFailure；新版 base 15/15（原 4 反例变普通通过）；新 Phase41 测试覆盖账户/储蓄/互换/固定资产/扰动/人数/权重/阶层/期限/顺序/标签/缺失期初 | 原始反例已拒绝；但保留 metadata 篡改受影响年度结果、省略 `applied_rules` 仍被接受（见 P41-01/02） | 校验只绑定元数据，不绑定年度实际结果；Python 公开接口可被伪造路径绕过 | **PARTIALLY_FIXED** |
| AUD-02 | P2 | 政策诊断漏报 `tax_threshold_schedule`/`donation_amount` 变化 | `policy_analysis._changed_parameters` 按年比较实际规则/税档/逐户高收入捐赠值；诊断含 `parameter_changed`/`before_intervention`/`resultChanged` | Phase41 诊断矩阵：10 字段逐项、等值数组/等值回调不误报、仅一年/仅一户、干预前不显示、缺失/边界；base 诊断 2 原反例通过 | 全部按预期；回调须纯函数（见 P41-08） | 逐户回调在诊断中被重复调用；非纯回调有副作用风险 | **VERIFIED_FIXED** |
| AUD-03 | P1 | `aggregate_results.json.policyEffects` 只含干预水平、无基准/效果 | `exporters.py` 共用效果行；`units.py` 增加 absolute/relative/pp 字段；aggregate 1.1 | 导出测试逐行核对 JSON/CSV/API/Python；API 同指标比对；snapshot 旧新对照 | baseline/intervention/effect/absoluteChange/relativeChange/percentagePointChange 对齐；旧 `value` 仅干预别名；相对基准 0/负不可用原因正确 | 旧字段 `value` 仍保留，需消费者按文档迁移；`BACKEND_DATA_CONTRACT.md` 残留旧 `pp`（P41-07） | **VERIFIED_FIXED** |
| AUD-04 | P2 | 导出缺权重、人口、政策/情景元数据 | `sample_metadata` 加权户数/人口/权重规则/来源；experiment_store/exporters 补 `sampleMetadata`、`policyConfiguration`、`effectGrouping`、`initialSample` | 导出 bundle 测试检查 weightedHouseholds=5、weightedPopulation=11、policyConfiguration、initialSample；replay + 外部样本复跑；重载基准复跑 | 元数据完整；`experiment_config.json` 明确仅基准复跑（需外部且摘要匹配样本）；任意回调需另行提供；无完整逐户样本内嵌 | 完整政策复现需外部样本（API `replay.request` + households/accounts）或外部回调；不能把配置包当完整实验复现文件 | **VERIFIED_FIXED**（边界已显式记录） |
| AUD-05 | P2 | `weighted_quantile` 同收入整块塌缩/目标份额模式定位不清 | `teaching.tie_info` 增 maxBlock、atThresholds、targetSharesOnly；字段契约文档说明目标份额仅对照、同值整块可能偏离 | 同值 `fixed_threshold` 诊断测试：atThresholds=[0,5,0,0]、emptyGroups；weighted_quantile targetSharesOnly 标志；三模式统计不改变政策资格测试 | 诊断与文档已补齐；三模式统计不改变 tax/donation/medical/total 指标；目标份额仍是实验模式 | 目标份额与自然阶层不可混淆；教师/负责人仍需决定默认/展示策略 | **VERIFIED_FIXED**（PENDING_DECISION 教学定位） |
| AUD-06 | P3 | `reference/model.py` 仍为旧收入口径（无 2% 资产收益） | 未改参考内核；PR #9 修复报告仅记录边界，保留局部税/债/对账用途 | 代码只读核对；snapshot 与独立 oracle 对照；报告说明 | 旧内核仍在；生产正确性由独立 base oracle/新测试验证，未把旧内核完整收入路径当 oracle | 后续误用旧参考内核做完整收入验收的风险仍在 | **NOT_FIXED**（P3 文档边界；不阻断） |
| AUD-07 | P2 | 政策效果占比单位 `pp` 与顶层/交互/导出 `percentage_point` 不一致 | `units.py` 统一常量；policy_analysis/serialization/exporters/tests 统一 `percentage_point` | snapshot 旧新对照：260 个单位标识变化；导出/API/交互测试；API 顶层 units 核对 | 统一为 `percentage_point`；数值不变（52,183 共同数值差 0.0）；旧消费者需迁移 | `docs/BACKEND_DATA_CONTRACT.md:137` 仍写旧 `pp`（P41-07）；旧客户端可能未迁移 | **VERIFIED_FIXED**（迁移/文档注意） |
| PR9-01 | P2 | policy 中 `spending_fraction`/`wealth_basis` 被 `Changes` 接受却 422 拒绝；权限契约不一致 | `requests.py` 将二者移出 `Changes`、仅在 `Settings` 初始化；`parameters.py` 标 MODEL/`supportsIntervention=false`；`errors.classify` 返回 `UNSUPPORTED_POLICY` | 新版 verify：policy 两字段 422 UNSUPPORTED_POLICY、baseline 两字段 200 且结果改变；OpenAPI `Changes`/`Settings` 属性核对；base 参数测试 | policy 422 明确中文；baseline 生效；元数据/OpenAPI/实际行为一致；verify 58/58 | `baseline.medical_standard` 元数据与 `/api/simulate` 行为仍有歧义（P41-04） | **VERIFIED_FIXED** |
| PR9-02 | P2 | `INVALID_MODEL` 折叠所有异常，错误信息过泛/可能泄露风险 | 新增 `errors.py` 白名单分类；`api.py` 100+ 错误码、中文消息、field/details；异常不转发；日志隔离 | Phase41 错误矩阵（未知/年份/税率顺序范围/负数/追踪/家庭数/缺失/动态分组/模型字段/NaN/媒体类型/超限/BUSY/TIMEOUT/异常注入）；无 Traceback/路径/SECRET；verify | 中文错误码稳定，无堆栈/路径/内部异常原文；非法请求后恢复；超时 504 且 slot 释放 | 日志仍记录内部异常（不返回给客户端）；部分条件错误映射为通用 INVALID_EXPERIMENT（安全但信息有限） | **VERIFIED_FIXED** |
| PR9-03 | P2 | `capabilities.supportedParameters` 仅 3 项，缺 `amount` 等 | `parameters.py` `capabilities()` 汇总可编辑字段、别名、policyFields、secondary/third/outputLevels；health/parameters/compare 同源 | verify：amount/aliases/policyFields/outputLevels 检查；health/parameters/compare 一致；OpenAPI 对照；前端临时适配读取 | 后端能力声明完整并与参数/OpenAPI 对齐；前端可读取（source=backend） | 前端税率控件使用 `tax0`/`tax0Limit`，后端能力列表无这些键（P41-03） | **VERIFIED_FIXED**（后端侧；前端映射见 P41-03） |
| PR9-04 | P3 | timing 模板 `changes=["intervention_year"]` 与 Changes/实际请求不符 | `parameters.TEMPLATES` timing 改 `changes=[]`、`topLevel=["intervention_year"]`、`requiresPolicy=true` | verify timing 元数据与请求；Phase41 timing 测试（空 policy 422、policy 内 intervention_year 422、顶层切换、首个生效年、year=50 无变化） | 元数据与实际一致；首个可能变化为 N+1；verify 58/58 | 无 | **VERIFIED_FIXED** |
| PR9-05 | P2 | 原报告与 PR9-06 合并书写的“继承 main 发现”（AUD-01/02/03/04/07 在 PR #9 未修） | 由上述 AUD 修复覆盖；本轮按 AUD 逐项独立验证 | 原报告条目与当前源码/测试对照 | AUD-02/03/04/07 已验证修复；AUD-01 原始反例通过但残留 P41-01/02 | 见 AUD-01/P41-01/02 | **PARTIALLY_FIXED**（由 AUD-01 残留导致；其余构成项已关闭） |
| PR9-06 | P2 | 原报告编号重复/伞形条目（无独立反例；与 PR9-05 同段） | 未单独实现；内容归并到 AUD 子项与 PR9-05 | 原报告条款与当前 tracker 对照 | 归并条目；不重复计缺陷；其覆盖的 AUD-02/03/04/07 已验证、AUD-01 见 P41 | 无独立新增风险 | **VERIFIED_FIXED**（归并说明，不重复计数） |
| PR9-PERF-01 | P1 | 3000 户 50 年未达 1/2/10 秒目标 | 复用年度分组历史/前缀统计、税表/税检优化、summary/full、响应/基准缓存、open/closed 对象减少 | 独立同 fixture 对照 b904823 vs fe1751b（3000×50 三次中位+首次+独立内存）；HTTP summary/full/legacy；缓存命中；profile/代码审查 | 优化有效：compare 1.879→1.774s、interaction 7.440→5.416s、batch 3.772→2.753s、stats 1.237→0.885s、json 5.281→3.701s；single 1.026→1.066s（约噪声/略慢）；summary HTTP 5.312s、full 5.444s；cache hit 48ms。single ≤1s 未达，summary ≤3s 未达；compare≤2s、interaction≤10s、cache hit≤500ms 达标。Codex 自报与本次绝对值有差异（环境/负载/版本），但均确认 single 与 summary 未达 | summary 仍完整计算后裁剪（P41-05）；single 临界；需按优化建议继续或负责人接受差距 | **PARTIALLY_FIXED** |

## 二、MAP 问题闭环

| 编号 | 原级别 | 原问题 | 本轮独立验证 | 实际结果 | 状态 |
| --- | --- | --- | --- | --- | --- |
| MAP-01 | P1 | 正式入口 `main.tsx` 未注入 `loadSimulation`，生产默认 demo | 只读 main 前端 + main 检查；临时副本仅测试适配器 | `frontend/src/main.tsx:7` 仍 `<App />`；main 前端未改；真实 HTTP 适配器测试需在临时副本注入；正式入口仍无真实 API | **FRONTEND_PENDING**（未修复） |
| MAP-02 | P1 | 传导链 7 字段缺失 | 真实 HTTP 3 户 50 年 summary/full + 临时前端适配器；独立按 tracking 重算 7 字段/守恒 | 后端补 5 个组字段（effectiveTaxRate/taxableIncome/taxPaid/socialSecurityIncome/propertyIncome）+ 帧级 socialSecurityFund/Use + medicalBalance；组级 fund/use 保持 unavailable；前端 `backendTimeline.ts:7-15` 仍从组读取 fund/use，未读取帧级；结果组级 fund/use available=false、帧级字段未被适配器保留 | **PARTIALLY_FIXED**（后端已完成；前端需读帧级并处理组级不可用） |
| MAP-03 | P1 | 图一金额总资产、占比/图二净财富，口径混用；图一指标待确认 | main 前端只读；字段契约与响应核对 | 后端严格区分 grossAssetsWan/totalAssets 与 netWealthWan/wealthShare；前端未改，图一口径仍待老师/负责人确认 | **PENDING_DECISION** |
| MAP-04 | P1 | 参数能力/税率门槛未传导；正式入口未接 | capabilities/OpenAPI/前端 key 对照；临时前端读取真实 capabilities | 后端 capabilities 可读、amount/scenario/strength/intervention 等可识别；但前端 `taxRateCapabilityKey`/`taxLimitCapabilityKey` 生成 `tax0..tax4`/`tax0Limit..`，后端 supportedParameters 不含（P41-03）；正式入口仍未接 | **PARTIALLY_FIXED**（能力后端完成；税率键与入口待前端/契约协调） |
| MAP-05 | P2 | `wealthShare:null` 时适配器抛错导致整页不可用 | main 前端 `backendTimeline.ts:117-121` 只读；未改前端 | 仍直接抛错；后端在负财富/非正总量时给 unavailable 原因；按图降级/失败策略未决 | **FRONTEND_PENDING**（待负责人/前端决定） |
| MAP-06 | P2 | demo 缺人口字段，纺锤图不可用；无户数回退 | main 前端只读（本轮不加业务代码） | 未变化；main 默认测试通过（演示数据不含人口字段行为按设计）；正式模式应走后端 | **FRONTEND_PENDING** |
| MAP-07 | P3 | 后端逐帧 taxThresholds 未消费 | main 前端只读；真实响应含 taxThresholds；临时适配器不读取 | 后端提供逐年 `taxThresholds`；前端未消费；动态税档展示仍待老师确认后接入 | **FRONTEND_PENDING** |

## 三、新发现问题（P41-xx）

| 编号 | 级别 | 文件/精确位置 | 最小复现输入 / 实际行为 | 预期行为 | 教学/工程影响 | 修复建议 | 回归测试建议 | 是否阻断合并 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| P41-01 | P2 | `backend/interaction_analysis.py:158-212`，尤其 180-212 | 用 `interaction_paths` 生成合法 S0/S2/S3/S23（intervention_year=1），替换 S2 第 2 年（首个受影响年）结果的家庭 tax/wealth/savings、账户或 S3 第 2 年 donation，保留原 `opening_sample`/`opening_accounts`/`applied_rules`；`interaction_from_paths` 仍返回报告（expectedFailure：`test_p41_01_interaction_metadata_tamper_bypass`、`test_p41_02b_interaction_tampered_donation_accepted`） | 拒绝与期初/规则元数据不一致的受影响年度结果 | Python 公开交互路径校验可被“保留元数据、篡改结果”绕过，交互效应可被伪造；HTTP `/api/interaction` 内部自算路径不受影响，但外部/试验结果文件/未来直通路径有可信度风险 | 除元数据外，校验/绑定受影响年度实际结果（重算关键守恒/收入/税款，或校验输入摘要/结果签名）；重新计算并与路径结果比对；对 donation 逐户校验 | 在 `test_phase4_audit_phase41.py` 增加受影响年度篡改/捐赠篡改/账户篡改回归，预计替换 expectedFailure | 否（P2；若要求公开 Python 路径完整性，应作为合并条件） |
| P41-02 | P2 | `backend/interaction_analysis.py:323-326` | 将合法四路径各年度 `applied_rules` 置为 `None` 后调用 `interaction_from_paths`；仍接受（expectedFailure：`test_p41_02_interaction_missing_applied_rules_accepted`） | 缺 `applied_rules` 的 Phase 4.1 路径应明确拒绝（或对旧版路径走显式兼容接口） | 规则审计可被省略元数据绕过；无法确认政策标签与实际规则 | 将缺失 `applied_rules` 视为错误；若需兼容旧路径，单独 legacy 参数/入口并显著标记 | 新增 missing applied_rules 拒绝测试；保留旧版兼容测试 | 否（P2） |
| P41-03 | P1 | `frontend/src/domain/taxBrackets.ts:136-142`、`frontend/src/App.tsx:313-338`、`frontend/src/Settings.tsx:170-174`；`backend/parameters.py:326-343` | `GET /api/parameters` 的 `capabilities.supportedParameters` 不含 `tax0..tax4`/`tax0Limit..tax3Limit`；前端 `isParameterWired(taxRateCapabilityKey(0))` 与 `taxLimitCapabilityKey(0)` 均为 false（临时副本输出 `[['tax0', false], ['tax0Limit', false]]`；expectedFailure：`test_p41_03_frontend_tax_capability_keys`） | 能力声明与前端控件键一致：后端提供 `tax0..tax4/tax0Limit..` 或前端按 `rates`/`thresholds` 与索引映射；接通的控件不再显示“暂不影响曲线” | 即使后端已支持 policy.rates/thresholds 且真实 HTTP 有效，前端仍把五档税率/四门槛标为未接入，直接阻断正式税率/门槛教学联调 | 二选一：后端 capabilities 增加前端稳定键映射（或前端改用 `rates`/`thresholds` 键）；在契约文档写明映射；加前后端契约测试 | 在真实 HTTP 前端副本测试中断言 `tax0/tax0Limit` 已接通且修改税率/门槛后请求改变；CI 加契约测试 | **是（前端正式接入 P1，需在联调前关闭）** |
| P41-04 | P2 | `backend/parameters.py:63`；`backend/errors.py:105-113`；`backend/requests.py:96-107` | `/api/simulate`（Run）提交 `baseline.medical_standard=2000` 返回 200 并按 2000 计算；`/api/compare` 同配置 422 `INVALID_EXPERIMENT`；而参数元数据 `baseline.medical_standard.baselineEditable=false`、category=POLICY、supportsIntervention=true | 元数据/文档/各入口对基准 medical_standard 的权限一致；若 simulate 允许敏感性基准，明确记录为单路径特例；否则拒绝 | 教师/前端可能误解基准标准可否修改；`baselineEditable=false` 与 `/api/simulate` 行为不一致 | 明确契约：或 `/api/simulate` 也限定 1500，或在 metadata/文档标注仅 compare 限定；补 OpenAPI/参数测试 | 参数权限矩阵加 simulate baseline medical_standard 测试；契约测试同步 | 否（P2） |
| P41-05 | P2 | `backend/service.py:194-238`、`:271-298`；缓存键 `backend/service.py:65` | `service.calculate` 先完整构造两路径/observe/统计/效果，再在 271-298 裁剪 summary；summary 与 full 3000×50 HTTP 中位分别 5.312s/5.444s（体积 1,994,806/4,163,656 bytes）；`Baselines.get` 的 `fields` 含 `output_level`，且 `exclude_unset=True`，相同语义的“省略默认 full”与“显式 full”/summary 与 full 基准路径不共用 | summary 按需生成（不构造最终丢弃对象）；基准缓存键不应包含只影响输出等级的字段；默认归一化减少伪 miss | summary 目标 ≤3s 未达；内存与 CPU 仍按 full 量级；缓存存在额外基准重算，影响课堂响应 | 按需 summary（先裁剪/后聚合或独立 summary 构建）；基准缓存键排除 output_level 并归一化 default；合并逐户扫描/减少历史对象 | 增加 summary 不调用全量构建的 profile/断言、缓存显式/省略默认等价测试、summary/full 复用基准测试 | 否（P2；性能目标 PR9-PERF-01 仍 P1） |
| P41-06 | P2 | `backend/exporters.py:369`；API `current_group` 对照 | `capture_experiment` 使用 `fixed_threshold` 动态分组并 `export_experiment_bundle`（group_of=None）：`aggregate_results.json.effectGrouping="initial"`、`policyEffects`/CSV 为初始组效果；`metadata.grouping.mode="fixed_threshold"`；API 才有 `current_group` 动态效果（测试 `test_dynamic_grouping_export_scope`） | 导出显式区分并支持 initial_group/current_group/fixed 导出，或至少在导出中明确警告不能把 initial 当 current | 动态分组的课堂导出无法复核按当年阶层的政策效果；若读者看到 grouping=fixed_threshold 而 effectGrouping=initial 可能误读口径 | `export_experiment_bundle` 支持 `effect_grouping` 选项并输出 current_group；或文档/元数据增加 `currentGroupExported:false` 与原因；CSV 增加口径列 | 增加动态记录 initial/current 双口径导出测试；用 tracking 独立核算当前组效果 | 否（P2） |
| P41-07 | P3 | `docs/BACKEND_DATA_CONTRACT.md:137` | 文档仍写“占比差…单位 `pp`”；实际 API/CSV/aggregate 输出 `percentage_point`（API_CONTRACT 已声明旧 `pp` 改用 `percentage_point`；snapshot 260 处单位标识变化） | 文档与实现统一为 `percentage_point` 并保留旧字段迁移说明 | 消费者按旧文档解析可能拒绝新单位；文档内自相矛盾 | 更新 `BACKEND_DATA_CONTRACT.md` 单位及导出说明；保留旧版迁移注记 | 文档检查/契约测试断言所有 `*Pp` effect.unit 与顶层一致 | 否（P3） |
| P41-08 | P3 | `backend/policy_analysis.py:208-233`（`_changed_parameters` 的 223-225 行） | 纯函数计数探针：`compare` 调用 baseline 3 次/policy 2 次；再 `analyze_policy` 后变为 baseline 6 次/policy 5 次（诊断再次调用逐户高收入回调）；代码注释要求“回调须为纯函数”但未强制 | 诊断应缓存/只调用一次回调值，或对回调副作用设限；文档明确仅接受纯函数 | 仅影响传入有副作用 Python 回调的调用者；HTTP 数组输入不受影响；可能导致诊断期间状态变化 | 每户每年只解析一次回调值并复用；文档/类型层强调纯函数；或对重复调用检测/拒绝 | 增加回调调用次数/副作用测试（已有 expected counts 探针，可升级为回归） | 否（P3） |

## 四、计数与归属

- 新发现：**P0 0；P1 1（P41-03）；P2 5（P41-01、P41-02、P41-04、P41-05、P41-06）；P3 2（P41-07、P41-08）**。
- 历史遗留：AUD-06（P3，NOT_FIXED 文档边界）、MAP-01/03/05/06/07 尚有前端/负责人待办；PR9-PERF-01（P1）PARTIALLY_FIXED。
- 已关闭（独立验证）：AUD-02/03/04/05/07、PR9-01/02/03/04、PR9-06 归并；部分关闭：AUD-01、PR9-05、MAP-02/04、PR9-PERF-01。
- 所有 `expectedFailure` 均为**未关闭**新发现，不计入“通过”；旧版/旧 main 上四个历史 expectedFailure 与新版 4 个新 expectedFailure 在最终测试统计中分别列明。

## 五、11db25a 小范围复审状态更新（2026-12-19 晚）

**对象**：PR #9 `fe1751b → 11db25a`；独立验证：`tests/test_phase4_audit_phase41.py` 在旧 fe1751b 仍 4 expectedFailure + 1 显式 skip，在新 11db25a **14/14 普通通过（0 expectedFailure/0 skip/0 unexpected success）**；base 15/15；Codex 149 通过；verify 58/58；快照 56,801 共同数值最大差 0.0、非数值仅 `meta.repo`、新增字段 1,200（含 `donor_bases`）；真实 HTTP + 前端临时副本 9 个税率/门槛控件键全部 wired；3000×50 engine/HTTP 独立复测见 `docs/PHASE4_1_1_REVERIFY.md`。

| 编号 | 上轮状态 | 11db25a 状态 | 关闭证据 / 剩余 |
| --- | --- | --- | --- |
| P41-01 | NEW_FINDING(P2) | **VERIFIED_FIXED** | 外部路径逐年重放核对 household/accounts/balance_error/donor_bases；旧反例 expectedFailure 仍复现，新测试普通通过；行重排接受 |
| P41-02 | NEW_FINDING(P2) | **VERIFIED_FIXED** | `applied_rules=None`/缺期初元数据拒绝；不再 `is not None` 跳过 |
| P41-03 | NEW_FINDING(P1) | **VERIFIED_FIXED** | `tax0..tax4`/`tax0Limit..tax3Limit` aliases/supportedParameters；真实 HTTP 下前端 `isParameterWired` 全 true；税率/门槛改变结果；契约文档 4.1.2 |
| P41-04 | NEW_FINDING(P2) | **VERIFIED_FIXED** | `simulateBaselineEditable=true`/`baselineEditable=false`；simulate 200、compare 422；文档明确单路径敏感性例外 |
| P41-05 | NEW_FINDING(P2) | **VERIFIED_FIXED**（原缺陷） | summary 按需构建；基准缓存键排除 output_level 并补默认；跨等级隔离测试通过；summary 时间下降约 22%，3s 目标未达仍由 PR9-PERF-01 跟踪 |
| P41-06 | NEW_FINDING(P2) | **VERIFIED_FIXED** | aggregate/CSV 含 `currentGroupExported=false`、`groupingWarning`、`effectGrouping`；initial/external_fixed 均测试 |
| P41-07 | NEW_FINDING(P3) | **VERIFIED_FIXED** | `docs/BACKEND_DATA_CONTRACT.md:137` 改为 `percentage_point`，迁移说明与 API 一致 |
| P41-08 | NEW_FINDING(P3) | **VERIFIED_FIXED** | 独立计数 compare/analyze 均 baseline 3 / policy 2（诊断零额外调用）；仍识别 year2 donation 变化 |
| PR9-PERF-01 | PARTIALLY_FIXED(P1) | **PARTIALLY_FIXED** | DSH 3000×50 新中位：single 0.867s（≤1s 达成）、compare 1.541s（≤2 达成）、interaction 5.406s（≤10 达成）、batch 2.971s、stats 0.487s、json 2.893s；HTTP summary 4.012s（>3s 未达）、full 4.358s；cache hit 51/42ms（≤500ms 达成）；峰值内存因 donor_bases 增加约 2–6 MiB |
| AUD-01 | PARTIALLY_FIXED(P2) | **VERIFIED_FIXED**（残留 P41-01/02 已关闭） | 原期初反例 + 新 metadata 篡改/缺 applied_rules 全部拒绝 |
| AUD-06 | NOT_FIXED(P3) | **NOT_FIXED**（文档边界） | 未改旧参考内核；仍不作完整收入 oracle |
| MAP-01/02/03/05/06/07 | 见上 | 未变（前端未改） | 仍待前端/负责人/老师；MAP-04 的税率能力键部分随 P41-03 关闭，正式入口仍未接 API |

- 新发现计数：**P0 0；P1 0（P41-03 已关闭；仅余历史 PR9-PERF-01 P1 性能条件）；P2 0；P3 0**。旧 main/AUD-06/前端 MAP 待办保持原归属。
- 旧 `fe1751b` 证据仍可复现（4 expectedFailure + 1 skip），但**不把旧版 expectedFailure/跳过算作通过**；11db25a 上全部普通通过。
