# 下一步任务

**核查日期**：2026-12-19；**main**：`ae6dfea`；**本轮审查对象**：PR #9 head `fe1751b`；**审查分支**：`feature/phase4-audit-and-handoff`（PR #10，待合并）。
状态使用：待处理 / 进行中 / 待审查 / 已完成。

## 一、已完成并归档（不再作为下一步）

- PR #5/#6/#7/#8 已合并 main；PR #2/#3 随 #6 标记 merged。
- 八项经济规则确认表已合入 `docs/ECONOMIC_RULE_CONFIRMATION.md`（内容仍待老师确认；未改代码/规则）。
- 2026-12-18 第四阶段首次独立审查与 PR #10 初版（历史见 `CHANGELOG.md`、`docs/PHASE4_INDEPENDENT_REVIEW.md`）。
- 2026-12-19 Phase 4.1 独立复审完成：旧 b904823 复现、新版 fe1751b 验证、兼容性测试/runner、snapshot、verify、性能/HTTP、前端临时副本、报告与 Dropbox（见 `docs/PHASE4_1_*`）。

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
| **P41-03（P1）** 能力键统一：后端 `supportedParameters` 增 `tax0..tax4`/`tax0Limit..` 或前端按 `rates`/`thresholds` 映射 | Codex + 前端协作者 | **待处理** | PR #9 fe1751b 契约 | 真实 HTTP 下 `isParameterWired(tax0/tax0Limit)` 为 true；税率/门槛修改改变结果；契约测试；不再显示“暂不影响曲线” |
| **P41-01/02（P2）** 交互路径元数据完整性：拒绝保留 metadata 篡改受影响年度结果/捐赠、`applied_rules=None` | Codex | **待处理** | `interaction_analysis.py` | `test_p41_01/02/02b` 转普通通过；合法四情景/旧版明确兼容策略；新模型校验 |
| **P41-04（P2）** `baseline.medical_standard` 元数据/入口权限一致（simulate 2000 vs compare 422） | Codex | **待处理** | PR #9 | simulate/compare 权限矩阵与文档一致；不破坏已确认规则 |
| **P41-05 / PR9-PERF-01（P2/P1）** summary 按需构建、基准缓存键排除 output_level/归一化；single≤1s、summary≤3s 继续优化或负责人接受差距 | Codex + 负责人 | **待处理** | 性能复审报告 | summary 3000×50 HTTP ≤3s 或负责人书面接受；独立同 fixture 复测；缓存正确复用；不改样本/参数 |
| **P41-06（P2）** 动态分组导出支持 initial/current_group 或明确 currentGroupExported=false/警告 | Codex | **待处理** | PR #9 导出 | 导出测试核对动态 initial/current 差异；元数据/CSV 明示口径 |
| **P41-07（P3）** `BACKEND_DATA_CONTRACT.md:137` 更新 `pp→percentage_point` | Codex/文档 | **待处理** | PR #9 | 文档与 API_CONTRACT/实现一致 |
| **P41-08（P3）** 诊断复用逐户回调值，避免重复调用副作用；文档纯回调 | Codex | **待处理** | `policy_analysis.py` | 回调计数探针通过；结果不变 |
| **AUD-06（P3）** 参考内核边界说明持续保留（不将旧收入路径作生产 oracle） | Codex/DSH | **待处理（文档边界）** | `reference/model.py` | 文档/报告持续说明；无需改生产经济公式 |
| 前端正式接入真实后端：`loadSimulation`、capabilities/税率映射、帧级社保字段、图一口径、不可用态、课堂设备 | 前端协作者 | **待处理** | PR #9 合并/联调；MAP-01/02/04/05/06/07；P41-03 | 正式构建不再默认 demo；真实 HTTP 联调与断网/非法载荷；三图真实展示；`tsc`/ESLint/Vitest/build；设备验收 |
| 图一总量指标与口径统一（总资产 vs 净财富） | 负责人/老师 + 前端协作者 | **待处理** | MAP-03 | 老师第 8 项确认；确认前 UI 标注口径；确认后同步前后端/文档 |
| 前端读帧级 `socialSecurityFund`/`socialSecurityUse`、组级显示不可用原因；`wealthShare:null` 降级策略；demo 人口字段 | 前端协作者 + 负责人 | **待处理** | MAP-02/05/06；PR #9 响应 | 适配器/组件/类型更新；真实 HTTP 适配测试；页面不可用态验收 |
| PR #9 合并与条件关闭、PR #10 合并与顺序 | 负责人 | **待决定** | `PHASE4_1_INDEPENDENT_REVIEW.md` 第十一节 | 建议 PR #9 → PR #10；APPROVE_WITH_CONDITIONS；合并后回归清单通过；不绕过保护 |
| PR #4 处理 | 负责人 | **待处理** | `PR4_REVIEW.md` | 建议不合并/保留讨论记录或关闭；本轮未操作 |
| 老师八项 C 类确认 | 老师/负责人 | **待处理** | `TEACHER_CONFIRMATION_SIMPLIFIED.md` | 逐项确认；确认前保持显式配置/无默认 |
| 教室投影、真实设备、完整浏览器验收 | 负责人/前端协作者 | **待处理** | 前端接入真实后端 | 三视口/深浅主题/断网/不可用/投影验收记录；不以适配器测试替代 |

## 四、完成标志（Phase 4.1 / 第四阶段）

1. PR #9 在满足合并条件（P41-03、P41-01/02、P41-04/06 及性能差距明确）后由负责人决定合并；合并后原 147+ 测试、审查 base 15、Phase4.1 13（除已接受项）与组合树全部通过；同 fixture 数值差 0；CI 通过。
2. 前端正式入口接真实本地 API，无静默 demo 回退；参数（含税率/门槛）与传导字段真实生效；三图口径确认；真实 HTTP 适配与浏览器设备验收通过。
3. 新发现问题均有归属、修复或负责人/老师决策记录；未确认经济规则仍未进入默认。
4. 性能达 target 或负责人明确接受剩余差距；课堂演示条件具备并有验收记录。
