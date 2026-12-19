# 下一步任务

**核查日期**：2026-12-19；**main**：`ae6dfea`；**本轮审查对象**：PR #9 head `11db25a`（fe1751b→11db25a 小范围复审）；**审查分支**：`feature/phase4-audit-and-handoff`（PR #10，待合并）。
状态使用：待处理 / 进行中 / 待审查 / 已完成。

## 一、已完成并归档（不再作为下一步）

- PR #5/#6/#7/#8 已合并 main；PR #2/#3 随 #6 标记 merged。
- 八项经济规则确认表已合入 `docs/ECONOMIC_RULE_CONFIRMATION.md`（内容仍待老师确认；未改代码/规则）。
- 2026-12-18 第四阶段首次独立审查与 PR #10 初版（历史见 `CHANGELOG.md`、`docs/PHASE4_INDEPENDENT_REVIEW.md`）。
- 2026-12-19 Phase 4.1 独立复审完成：旧 b904823 复现、新版 fe1751b 验证、兼容性测试/runner、snapshot、verify、性能/HTTP、前端临时副本、报告与 Dropbox（见 `docs/PHASE4_1_*`）。
- 2026-12-19 晚 11db25a 小范围复审完成：P41-01～03 四反例关闭（旧 fe1751b 复现/新 11db25a 通过）、回调/导出警告/跨等级缓存/性能/组合树验证（`docs/PHASE4_1_1_REVERIFY.md`）；P41-01～08 全部 VERIFIED_FIXED。

## 二、仍待解决的经济规则（不得擅自填入默认值）

见 `docs/OPEN_QUESTIONS.md`、`docs/MODEL_ASSUMPTIONS.md` 与 `docs/TEACHER_CONFIRMATION_SIMPLIFIED.md`：
1. 2% 资产收益基数：总资产 / 净财富（建议）；负财富收益处理。
2. 所得税：四档门槛、是否 6 万/年免征额、税基是否仅劳动收入、资产收益是否单列 20%/免税；已确认五档税率 5/10/20/30/35% ±5pp 不重复询问（除非明确改规则）。
3. 五档收入阶层：精确比例/阈值、是否每年按当年收入重分组（仅统计，不改资格）；`weighted_quantile` 仅目标份额实验模式，不作自然分组默认。
4. 阈值是否随通胀/收入指数化（当前无通胀率、不自动调整）。
5. 社保医保：余额结转 vs 预算全部补发；是否政府补差；不加入专户利息。
6. 家庭消费：统一/分档消费率、是否允许消费动用储蓄（当前未启用负储蓄）。
7. 第三次分配：保持 λ×M（元）与第一版无额外扣除上限；公益款流向/管理费待确认（已确认规则不重问）。
8. 图一总量：居民净财富总量（建议）/家庭总资产（当前）/外生 GDP（不可用）。

## 三、Phase 4.1 后任务表

| 任务 | 负责人 | 状态 | 依赖 | 验收标准 |
| --- | --- | --- | --- | --- |
| **P41-03（P1）** 能力键统一 | Codex + 前端协作者 | **已完成（11db25a VERIFIED_FIXED）** | 真实 HTTP + 前端临时副本 | `tax0..tax4`/`tax0Limit..tax3Limit` 已支持；9 控件键 `isParameterWired=true`；税率/门槛改变结果 |
| **P41-01/02（P2）** 交互路径元数据完整性 | Codex | **已完成（11db25a VERIFIED_FIXED）** | `interaction_analysis.py` 外部重放 | 旧 fe1751b 4 expectedFailure 复现；11db25a 篡改年度结果/账户/donor_bases/缺 applied_rules 全部拒绝；合法路径/行重排通过 |
| **P41-04（P2）** `baseline.medical_standard` 权限一致 | Codex | **已完成（11db25a VERIFIED_FIXED）** | 元数据 + simulate/compare | `simulateBaselineEditable=true`/`baselineEditable=false`；simulate 200、compare 422；文档 4.1.2 明确 |
| **P41-05 / PR9-PERF-01（P2/P1）** summary/缓存/性能 | Codex + 负责人 | **部分完成**：P41-05 已关闭；summary 3s 仍未达 | 性能复审报告 | single 0.867≤1s、compare/interaction/cache hit 达成；summary HTTP 4.012s 仍需继续优化或负责人明确接受；缓存跨等级隔离通过 |
| **P41-06（P2）** 动态导出警告 | Codex | **已完成（11db25a VERIFIED_FIXED）** | aggregate/CSV | `currentGroupExported=false`/`groupingWarning`/`effectGrouping`（initial/external_fixed）；API current_group 仍可用 |
| **P41-07（P3）** `BACKEND_DATA_CONTRACT` 单位 | Codex/文档 | **已完成（11db25a VERIFIED_FIXED）** | PR #9 文档 | 已统一 `percentage_point`；迁移说明一致 |
| **P41-08（P3）** 诊断复用回调值 | Codex | **已完成（11db25a VERIFIED_FIXED）** | `policy_analysis.py` | compare/analyze 回调计数均 3/2（零额外调用）；诊断识别 year2 变化 |
| **AUD-06（P3）** 参考内核边界说明持续保留（不将旧收入路径作生产 oracle） | Codex/DSH | **待处理（文档边界）** | `reference/model.py` | 文档/报告持续说明；无需改生产经济公式 |
| 前端正式接入真实后端：`loadSimulation`、capabilities/税率映射、帧级社保字段、图一口径、不可用态、课堂设备 | 前端协作者 | **待处理**（税率能力键已由 11db25a 后端支持；前端正式入口/帧级字段等仍未改） | PR #9 合并/联调；MAP-01/02/04/05/06/07 | 正式构建不再默认 demo；真实 HTTP 联调与断网/非法载荷；三图真实展示；`tsc`/ESLint/Vitest/build；设备验收 |
| 图一总量指标与口径统一（总资产 vs 净财富） | 负责人/老师 + 前端协作者 | **待处理** | MAP-03 | 老师第 8 项确认；确认前 UI 标注口径；确认后同步前后端/文档 |
| 前端读帧级 `socialSecurityFund`/`socialSecurityUse`、组级显示不可用原因；`wealthShare:null` 降级策略；demo 人口字段 | 前端协作者 + 负责人 | **待处理** | MAP-02/05/06；PR #9 响应 | 适配器/组件/类型更新；真实 HTTP 适配测试；页面不可用态验收 |
| PR #9 合并与条件关闭、PR #10 合并与顺序 | 负责人 | **待决定** | `PHASE4_1_1_REVERIFY.md` | PR #9 仅余 summary≤3s/负责人接受条件；PR #9 → PR #10；组合树 178 项通过；不绕过保护 |
| PR #4 处理 | 负责人 | **待处理** | `PR4_REVIEW.md` | 建议不合并/保留讨论记录或关闭；本轮未操作 |
| 老师八项 C 类确认 | 老师/负责人 | **待处理** | `TEACHER_CONFIRMATION_SIMPLIFIED.md` | 逐项确认；确认前保持显式配置/无默认 |
| 教室投影、真实设备、完整浏览器验收 | 负责人/前端协作者 | **待处理** | 前端接入真实后端 | 三视口/深浅主题/断网/不可用/投影验收记录；不以适配器测试替代 |

## 四、完成标志（Phase 4.1 / 第四阶段）

1. PR #9 在满足剩余合并条件（PR9-PERF-01 summary≤3s 或负责人明确接受；P41 其余问题已关闭）后由负责人决定合并；合并后 149+测试、审查 base 15、Phase4.1 14 与组合树 178 项全部通过；同 fixture 数值差 0；CI 通过。
2. 前端正式入口接真实本地 API，无静默 demo 回退；参数（含税率/门槛）与传导字段真实生效；三图口径确认；真实 HTTP 适配与浏览器设备验收通过。
3. 新发现问题均有归属、修复或负责人/老师决策记录；未确认经济规则仍未进入默认。
4. 性能达 target 或负责人明确接受剩余差距；课堂演示条件具备并有验收记录。
