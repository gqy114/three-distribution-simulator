# main 经济模型独立审计（PR #5–#8 合并后）

> 独立审查结果，不替代正式技术决策；审查日期：2026-12-18。
> 基线：`main` `ae6dfea40ec954308049013aa1a018ff19f339fe`（独立工作树 `phase4-audit`）。
> 方法：只读审查实现 + 本文件配套的独立 oracle 测试
> `tests/test_phase4_audit.py`（不调用被测函数生成预期值；所有样本为虚拟教学样本）。
> 本轮不修改 `backend/`、`reference/`、`frontend/` 生产源码。

## 1. 实际运行结果

| 命令 | 结果 |
| --- | --- |
| `python -B -m unittest tests.test_phase4_audit -v` | **15 项：11 通过 + 4 项 expectedFailure（即有 4 个已确认的验证/诊断/导出口径问题复现）；0 非预期失败** |
| `python -B -m unittest discover -s tests` | **141 项通过（expected failures=4）**：原 126 项 + 本审计 15 项 |
| `python -m compileall -q backend reference tests scripts` | 退出 0 |
| 前端 main 工作树：`npx tsc --noEmit` / Vitest | 类型检查通过；9 文件 48 项通过 + 1 项跳过（前端未改动） |

`expectedFailure` 不是跳过：它们代表已复现、待 Codex 修复的断言；修复后 unittest 会报告
unexpected success，提醒同步更新。对应问题见 AUD-01、AUD-02（两项）及互动验证缺口。

## 2. 独立 oracle 设计与覆盖矩阵

`tests/test_phase4_audit.py` 内独立实现：
- 五级超额累进税额 `oracle_tax`（按区间逐段求和，不调用 `reference.tax`/`backend.formulas`）；
- 节税额 `oracle_tax_saving`、初始负债 `oracle_debt`（仅中间三组 30%+ε、固定资产为 0/两端为 0）；
- 加权 Gini 两两配对公式 `oracle_gini`（与排序累计算法独立）；
- 完整年度逐户演算 `oracle_run`（劳动 5% 复利、2% 期初基数、捐赠扣除与支付上限、医疗/公益预算、消费、三账户结转、储蓄/净财富），用于逐年、逐户、逐账户与实现对照。

| 审计范围（任务 4.1–4.8） | 覆盖内容与证据 | 结论 |
| --- | --- | --- |
| 4.1 初始化与资产负债 | 非负校验、净财富恒等式、三组 30%±band 逐户检查、固定资产 0、两户 ±0.15 均值 30% 但个体越界被拒、±0.05 在带内通过、权重/人数、seed 确定性、未配置 `Rules` 报错无默认 | 通过（`test_01`，`test_02`） |
| 4.2 收入与财富演化 | 第 1 年劳动收入不含 5% 增长、第 2 年 1.05 倍；2% 按期初 `assets`/`net` 基数一次计入；无循环；储蓄余额 = 期初+收入−税−捐+医疗+公益−消费；债务只扣一次；`assets` vs `net` 基数差 = 2%×债务；捐赠动储蓄、储蓄/财富下降 | 通过（`test_02`，`test_04`） |
| 4.3 所得税与捐赠 | 五档分段、门槛左右连续、边际斜率、零税基/零捐赠、税率 ±5pp 边界与严格递增；跨档捐赠扣除按 `T(X)−T([X−d]+)`；无 30% 上限（>30% 收入仍扣）；捐赠超过税基时税基截 0；支付上限 `savings+income−before`；税与捐赠交互 | 通过（`test_03`，`test_04`） |
| 4.4 社保与政府账户 | 实际税收的 10% 计提；基准 1500/户/年按低收入权重发放；预算不足只发可用、不超支、无财政补差；无受益户全额结转；`redistribute_low` 付满预算且标准变化无效；无专户利息；`reserve` vs `cash_equal_low`；三账户年度守恒 | 通过（`test_05`） |
| 4.5 动态分组与财富分布 | `annual_income` 唯一实现；三种模式；期初/逐年；等号归属（lower/upper）；固定 vs 动态阈值；流动矩阵与权重/人口总数对账；空组/全部同收入；动态分组不改政策资格；初始比例未被自动扩展为每年固定比例；`weighted_quantile` 同收入整块塌缩观察 | 通过（`test_07`）+ AUD-05 设计风险 |
| 4.6 不平等指标 | 加权 Gini 与独立两两公式对照；权重、负值/零总量不可用、空/不等长/非法权重组；均等值=0；小样本；无裁剪；组收入/财富占比、中间户/人口占比、高低收入比、组有效税率、捐赠成本独立复算；负财富份额不可用不归一化 | 通过（`test_08`，`test_09`） |
| 4.7 基准与政策情景 | 同起点/同 seed；未改政策全等；干预年 0/1/5/9/10/50 边界；`year<=intervention_year` 全等、首受影响为 `N+1`；基线数据不被不同政策污染；`policy_path` 与 `compare` 一致；无再分配敏感性零税率/零强度要求；基线必须五级+1500 | 通过（`test_06`） |
| 4.8 第三阶段高级功能 | 分层消费（显式五组、候选机制拒绝）；动态税档等值序列一致/变化生效/缺年报错；交互 `E=Z23−Z2−Z3+Z0` 独立合成为已知值；四情景同一样本/前置一致校验；批量实验与单跑一致/顺序无关/原子拒绝/无效参数；保存/加载/复现/校验与任意回调拒绝；时点对比边界/不可用/等持续年数；六类导出文件、单位、不可用 vs 零、无逐户行 | 通过（`test_10`，`test_11`）+ AUD-01/02/03/04/07 |

未覆盖/仅设计的边界：真实教师数据（无）、真实课堂设备性能、HTTP 服务（main 尚不存在；
PR #9 单独复审）、随机扰动分布取样（本模型由调用方提供 ε，无内置随机生成）、负储蓄机制
（当前未启用候选）、外生 GDP（不可用）。

## 3. 审查发现

> 所有发现均按统一字段给出；`已运行` 表示本轮有可复现测试/探针；`仅设计` 表示代码审查结论。

### AUD-01（P2）`interaction_from_paths` 未校验初始账户与逐户初始储蓄
- **文件及位置**：`backend/interaction_analysis.py:146-199`（`_household_signature` 与 `_validate_paths`）、`:280-303`；对照 docstring `:186-188`“必须使用相同初始家庭样本”。
- **依据**：任务 4.8“敏感性实验是否保持其他条件一致”；`interaction_analysis` 对外部路径校验声明。
- **触发条件**：调用公共函数 `interaction_from_paths(paths, ...)` 且 `intervention_year=0`；传入 S2/S3/S23 的初始账户或第 1 年家庭储蓄与 S0 不同，同时保持分组/人数/权重/基期收入/固定资产/ε/第 1 年收入相同。
- **输入示例**：见 `tests/test_phase4_audit.py` 中
  `test_finding_interaction_accounts_not_validated`（S2 账户 `Accounts(999,0,0)` vs S0 `(0,0,0)`）与
  `test_finding_interaction_initial_savings_not_validated`（S2 high 户 savings 5000 vs 0）。
- **实际结果**：两个用例均未抛错，`interaction_from_paths` 接受了不一致的四情景路径；测试以 expectedFailure 复现。
- **预期结果**：应在校验阶段拒绝“初始账户或初始家庭储蓄不同”的路径（或明确该函数只做纯聚合、不作样本一致性声明且文档删除对应承诺）。
- **教学影响**：正常 `analyze_interaction` 路径同一入参无此问题；但直接服务/实验/缓存复用若拼接路径，可能把不同初始条件当同一起点做交互分解，误解交互效应。
- **修复建议**：`_validate_paths` 补充 `result.accounts`（第 1 年应与 S0 相同，至少干预前年度）与初始 `household.savings` 一致性校验；或移除该函数的“校验样本”承诺并在 API 文档明确调用方责任。增加正常/异常回归。
- **验证方法**：`python -B -m unittest tests.test_phase4_audit.Phase4AuditModelTests.test_finding_interaction_*`；修复后 expectedFailure 变 unexpected success。
- **状态**：已实际运行（两个 expectedFailure 复现）。

### AUD-02（P2）政策诊断忽略 `tax_threshold_schedule` 与 `donation_amount` 变化
- **文件及位置**：`backend/policy_analysis.py:206-215`（`_changed_parameters` 只比 rates/intensity/`vars(rules)`）、`:270-274`（changed 为空直接返回 `()`）、`:328-359`（参数诊断映射）、`:238-259`（受影响税率档仅按 rates 判断）。
- **依据**：任务 4.4/4.8 诊断完整性；`docs/BACKEND_DATA_CONTRACT.md` §8 诊断应覆盖参数生效/无效证据。
- **触发条件**：`policy` 仅修改 `Scenario.tax_threshold_schedule`（相对 baseline 的固定 thresholds）或仅修改 `Scenario.donation_amount` 回调，其余相同；`compare`/`analyze_policy` 已实际产生不同结果。
- **输入示例**：见 `tests/test_phase4_audit.py` 中
  `test_finding_policy_diagnostics_missing_tax_schedule_change`（逐年门槛递增，政策效果确实存在）与
  `test_finding_policy_diagnostics_missing_donation_amount_change`（基准额 1000→2000）。
- **实际结果**：`analyze_policy(...).diagnostics` 均为空（`len=0`）；`changed` 未包含这两个参数。以 rates 改动为对照时诊断也仅按 rates 产生。
- **预期结果**：`_changed_parameters` 应识别 `tax_threshold_schedule` 与 `donation_amount` 的实际差异（回调按调用方显式身份/不可比较时按“已变更”保守处理），至少生成 `before_intervention` 及相应 `parameter_no_effect`/变更说明，不应让“有效政策改动”得到零诊断。
- **教学影响**：教师若只调整动态税档或捐赠基准，界面/导出没有“政策已变/参数生效”的诊断证据，可能误以为无政策或误读为参数无效。
- **修复建议**：扩展 `_changed_parameters`（比较 `tax_threshold_schedule` 规范化结果；`donation_amount` 不可比较时按已变更标记或保存可比较标识）；更新 `channel_by_parameter`；补测试。
- **验证方法**：上述两个 expectedFailure 测试；修复后应通过。
- **状态**：已实际运行（expectedFailure 复现）。

### AUD-03（P1）`aggregate_results.json` 的 `policyEffects` 内容缺少基准与政策效果，字段名与语义不符
- **文件及位置**：`backend/exporters.py:372-383`（`aggregate["policyEffects"]["byYear"]` 仅对 `comparison_path` 调 `snapshot_metrics`）；对照 `:300-303` 的 `policy_effects.csv`（含 baseline/intervention/effect）及 `:43-44` CSV 字段。
- **依据**：任务 4.8“导出数据是否丢失单位、年份、权重与情景信息”；`docs/POLICY_EXPERIMENTS.md`/导出约定；`docs/BACKEND_DATA_CONTRACT.md` 政策效果定义（政策干预情景−基准情景，占比为百分点）。
- **触发条件**：调用 `export_experiment_bundle` 且政策有效，读取 `aggregate_results.json`。
- **输入示例**：探针调用（5 户虚拟样本、3 年、intervention_year=1；`policy_effects.csv` 正常输出 baseline/intervention/effect）。实际 `aggregate["policyEffects"]["byYear"][0]["metrics"]["total:net_wealth"]` 为
  `{"value": 77919.8005..., "unit":"CNY","available":true,"reason":null}`，只有干预值。
- **实际结果**：`aggregate_results.json.policyEffects.description` 写“政策干预情景 − 基准情景”，但 `byYear[].metrics` 只含政策路径指标，无 `baseline`、`effect` 或 `effectUnit`；与同次导出的 `policy_effects.csv` 不一致。
- **预期结果**：`aggregate_results.json.policyEffects` 应与 CSV 语义一致：每个指标包含 baseline/intervention/effect（及单位/可用性/reason），或将其改名为 `interventionMetrics` 并另设真正的 effects 字段。
- **教学影响**：第三方读取聚合 JSON 做教学展示/复核时会把干预水平当成政策效果；无法核对基准与差值，且单位“百分点/pp”易被忽略。
- **修复建议**：Codex 复用 `_policy_effect_rows`/`MetricEffect` 结构生成聚合 JSON（baseline/intervention/effect、effectUnit），或修正字段命名与文档；补 JSON 结构测试与 CSV 一致性测试。
- **验证方法**：导出一组有政策效果的实验，断言聚合 JSON 每个指标含 baseline/intervention/effect 且与 CSV 同值；数值可独立对照。
- **状态**：已实际运行（探针）与只读检查；main 与 PR #9 均涉及（PR #9 未改 exporters.py）。

### AUD-04（P2）导出文件缺少样本权重/人口/情景来源元数据
- **文件及位置**：`backend/exporters.py:32-49,90-138,153-230,356-387`；`backend/experiments.py:100-111`（`ExperimentResult` 只有 terminal/annual 指标）；`backend/exporters.py:367-371` 只有 `initialSample.id/checksum/householdCount`。
- **依据**：任务 4.8“导出数据是否丢失单位、年份、权重与情景信息”；`experiments` 权重在计算中起作用（加权聚合），导出却未携带权重/人口总数。
- **触发条件**：导出任意实验/政策效果/交互结果（CSV 或 JSON）。
- **输入示例**：`export_experiment_bundle(...)` 生成的 `annual_statistics.csv` 表头
  `experimentId,description,year,metric,unit,value,available,reason`，无样本权重、加权户数、人口数、情景标签字段；`aggregate_results.json` 无总加权户数/人口与基准/政策情景名；仅 `experiment_config.json` 有 `householdCount` 与样本 checksum。
- **实际结果**：聚合数值是加权结果，但接收者无法从导出文件知道总权数、总人口或情景/分组定义（分组定义在配置 JSON 的 grouping 中部分存在；样本权重未导出，且规定不导出逐户明细）。
- **预期结果**：至少导出元数据层补充：`weightedHouseholds`、`population`、情景名称（baseline/intervention 或 experiment id/description）、分组定义、单位说明与样本 checksum 关联；不要求逐户权重明细。
- **教学影响**：离线分享/复核时无法判断结果对应的人口/户数权重，难以计算户均或做跨实验对比；可能出现“金额很大但不知代表多少户/人”的误读。
- **修复建议**：在 `aggregate_results.json` 与 CSV 分组/年度表增加加权户数、人口、指标单位与情景标识列（或另附 `metadata.json`，保持不导出逐户）；补测试。
- **验证方法**：读取导出文件核对加权户数/人口与 `aggregate_snapshot` 一致；检查不含 household id。
- **状态**：已实际运行（探针）与只读检查。

### AUD-05（P2）`weighted_quantile` 对同收入整块归组会导致组塌缩/空组；需明确其“目标份额实验模式”定位
- **文件及位置**：`backend/grouping.py:192-234`（同值 block 整体按 midpoint 落一组，`tie_method` 仅处理 midpoint 正好等于边界）；`:284-294`（每年重新按目标份额分配）；`docs/MODEL_ASSUMPTIONS.md` A3/A11；`docs/OPEN_QUESTIONS.md` Q2。
- **依据**：任务 4.5“同收入家庭处理、空群体处理、是否因强制维持固定比例导致纺锤图失去变化能力；初始五档比例约束是否被错误扩展成每年固定比例”。
- **触发条件**：选择 `GroupingConfig("weighted_quantile", ...)` 且在 `each_snapshot` 模式下出现大量同收入家庭；或把该模式当作“按当年收入自然重分组”的默认/推荐配置。
- **输入示例**：5 户收入全为 100、weight=1、target_shares=(0.2,...)、tie_method="lower"；
  `assign_groups` 返回五组实际占比 `(0,0,1,0,0)`（全部落入 `mid`），偏差为 `(-0.2,-0.2,+0.8,-0.2,-0.2)`。
- **实际结果**：同收入整块不会被拆分；`weighted_quantile` 每年追求目标份额而主动分配，`fixed_threshold`/`fixed_initial` 不强制份额（动态阈值测试中实际份额随阈值变化）。**main 中没有任何默认配置自动选择 `weighted_quantile`**；`build_comparison_payload` 需调用方显式传 `GroupingConfig`，`analyze_policy` 未内置该模式。因此“初始五档比例被错误扩展为每年固定比例”在**默认路径上不存在**，但该模式若作为教学“阶层流动”默认会带来此风险。
- **预期结果**：明确 `weighted_quantile` 是“目标份额再分配/实验模式”，不是按收入自然分组；同收入处理应在文档/UI 说明（或提供 ties 警告）；教学默认应使用 `fixed_initial`（固定资格）或 `fixed_threshold`（显式阈值、允许份额变化）；`actual_shares`/`deviations` 已有字段应展示/记录偏差。
- **教学影响**：若课堂用目标份额模式讲“阶层流动”，每年刻意维持固定组比例会让人误以为社会结构被强行配额；同收入块塌缩会造成空组/纺锤图失真；反之固定阈值模式会随收入自然变动，可用于讲流动。
- **修复建议**：负责人/前端与 Codex 在分组选择说明中区分三种模式；API/文档标注 `weighted_quantile` 的实验属性；可对同值过大的块给出诊断（不改变已确认经济规则）；测试/演示选择 `fixed_threshold` 或 `fixed_initial`；不把 `weighted_quantile` 设为默认。
- **验证方法**：`test_07` 的同收入与动态阈值测试；对比同一阈值序列下三种模式的分组历史/份额；补充 UI 说明测试。
- **状态**：已实际运行（`test_07` 复现）+ 只读确认无默认启用。

### AUD-06（P3）参考内核未实现 2% 资产收益等生产规则，存在文档误读风险
- **文件及位置**：`reference/model.py:275-409`（`run_year` 收入外部传入）、`:438-469`（`run_path` 仅 `income*1.05`）；生产 `backend/simulation.py:244-247`（含 2% 资产收益）；`reference/README.md`、`docs/ECONOMIC_RULE_CONFIRMATION.md` 第 1 项。
- **依据**：`reference` 自述为“specification oracle”，只固定已确认公式/会计对账，非生产引擎；文档需准确区分。
- **触发条件**：读者把 `reference/model.py` 当作完整生产模型或性能对照。
- **输入示例**：`python -B -m reference.model` 输出的 `run_path` 场景；与 main `simulate` 同期比较收入轨迹。
- **实际结果**：参考内核 `run_path` 不含 2% 资产收益，仍用旧 `YearPolicy` 默认（消费率 0.7、捐赠上限占位、`q_gov` 等），测试常量 `DOC_TEST_THRESHOLDS` 与 `ILLUSTRATIVE_THRESHOLDS` 并存；生产引擎已按显式 `Rules` 实现 2% 资产收益、税前扣除无额外上限等。
- **预期结果**：参考内核定位/覆盖范围在 README 与交接文档中明确标注（仅税额/负债/会计 oracle，不是完整生产模型）；不再被用来推断生产结果或 2% 收益缺失。
- **教学影响**：潜在误导开发者/审查者以为 2% 资产收益未实现或参考内核数字可直接用于课堂；不影响当前生产引擎数值。
- **修复建议**：文档补充（P3）；可选在 `reference/model.py` 顶部/函数注释明确“不包含 2% 资产收益与第三阶段规则”；不修改其已通过测试的对账语义。
- **验证方法**：文档检查；参考内核测试 `tests/test_model.py` 仍通过。
- **状态**：只读检查 + 基线与审计测试对照。

### AUD-07（P2）政策效果占比单位 `pp` 与契约 `percentage_point` 不一致（JSON 与 CSV/交互）
- **文件及位置**：`backend/policy_analysis.py:113-115`（`unit="pp"`）、`backend/serialization.py:220-221`（`netWealthSharePp`/`populationSharePp` 直接输出 `MetricEffect` 的 `effect.unit`）；`backend/interaction_analysis.py:254,267` 与 `backend/exporters.py:142` 使用 `"percentage_point"`；`backend/serialization.py:299-301` 顶层 `units.policyShareEffects="percentage_point"`；`docs/BACKEND_DATA_CONTRACT.md` §3/§8。
- **依据**：`docs/BACKEND_DATA_CONTRACT.md` 与任务 P1 契约单位一致性要求；前端尚未消费 `policyEffects`，但外部客户端/未来 UI 会按顶层单位声明解析。
- **触发条件**：`serialize_comparison` 输出 `policyEffects.current_group[].netWealthSharePp.effect.unit` / `initial_group`。
- **输入示例**：任意 `compare` 载荷（政策改变份额时），读取 `policyEffects.initial_group[y].groups[0].netWealthSharePp.effect.unit`。
- **实际结果**：该值为 `"pp"`；同一载荷顶层 `units.policyShareEffects` 为 `"percentage_point"`，交互/导出的占比差为 `"percentage_point"`。
- **预期结果**：占比变化统一使用一种单位字符串（建议统一 `"percentage_point"`，或顶层声明实际使用 `"pp"` 并在文档/前端校验映射；不得同一载荷两种声明）。
- **教学影响**：客户端若按 `"percentage_point"` 校验，会把占比政策效果当非法单位/拒绝解析；或误把 `pp` 当普通比例。
- **修复建议**：Codex 统一 `policy_analysis._group_effects` 占比单位与顶层单位/CSV/交互一致；增加契约字段测试；前端适配器接入政策效果时按统一单位校验。
- **验证方法**：`serialize_comparison` 断言所有 `*Pp` 指标 `effect.unit == units.policyShareEffects`；CSV effectUnit 与之一致。
- **状态**：只读检查（代码行对照，未修改数据）；建议与 AUD-03 一并由 Codex 修复。

## 4. 独立复核结论（与 Codex/负责人/老师交接）

1. **模型核心已确认规则**：初始化、5% 劳动复利、2% 资产收益（显式基数）、五档税/±5pp、税前捐赠扣除无额外上限、社保 10%/1500、三账户守恒、基准与政策路径、年份边界、动态分组统计/资格隔离、不平等指标不可用语义——**独立 oracle 测试全部通过**，未发现 P0 数值错误/账户不守恒/情景对比失真。
2. **需要 Codex 修复（按本报告）**：AUD-01（校验缺口，P2）、AUD-02（诊断漏报，P2）、AUD-03（聚合 JSON 政策效果语义错误，P1）、AUD-04（导出元数据缺失，P2）、AUD-07（单位不一致，P2）。
3. **需要负责人/前端决定**：AUD-05（分组模式教学定位与默认选择，P2/教学有效性）、AUD-06（参考内核文档说明，P3）。
4. **仍待老师确认（不能由代码/审查代替裁定）**：见 `docs/TEACHER_CONFIRMATION_SIMPLIFIED.md` 第 1、2（门槛/免征额/税基）、3、4、5、6、7、8 项的 C 类问题；未确认前不得把建议值写成默认或修改已确认参数。

## 5. Phase 4.1 独立复审追加（2026-12-19，适用 PR #9 `b904823 → fe1751b`）

> 以下为追加审查结果；上文第 1–4 节保留 2026-12-18 main `ae6dfea` 的历史结论。PR #9 仍未合并，不视为 main 已具备。

- **复测范围**：旧 `b904823` / 新 `fe1751b` 公共引擎快照（50 户×12 年）及独立 oracle 测试；`tests/test_phase4_audit.py` 在旧版 11 通过 + 4 expectedFailure，在新版 **15/15 普通通过**；`tests/test_phase4_audit_phase41.py` 新增 13 项（9 通过 + 4 expectedFailure 新发现）；Codex 自有 147 项通过；`compileall` 通过。
- **数值/经济规则**：新旧共同 **52,183 个数值字段最大绝对差 0.0、最大相对差 0.0**；非数值差异 261 条 = `meta.repo` 1 条 + 260 个单位标识 `pp→percentage_point`；新增字段 8,314 个（opening/applied 元数据/诊断/效果字段等），无删除字段。18 条冻结规则由独立 oracle/守恒测试复核通过，未发现 P0 数值/守恒/情景语义错误；未新增未经授权经济参数。
- **AUD 状态更新**：
  - AUD-01（P2）→ **PARTIALLY_FIXED**：期初账户/储蓄/样本、干预前一致、规则 `applied_rules` 已校验，原两反例关闭；但保留相同 metadata 可篡改受影响年度结果/捐赠，且 `applied_rules=None` 被接受（新增 P41-01/02，P2，均 P2）。
  - AUD-02（P2）→ **VERIFIED_FIXED**：新 `_changed_parameters` 覆盖年度税档/捐赠逐户回调，等值数组/回调不误报、仅一年/仅一户、干预前不显示均通过；诊断会重复调用纯回调，副作用风险见 P41-08（P3）。
  - AUD-03（P1）→ **VERIFIED_FIXED**：导出 JSON/CSV/API 共用效果行，baseline/intervention/effect/absoluteChange/relativeChange/percentagePointChange 语义通过；旧 `value` 保留为干预别名。
  - AUD-04（P2）→ **VERIFIED_FIXED**（边界显式）：导出补 weightedHouseholds/weightedPopulation/sampleMetadata/policyConfiguration；标准配置包仅基准复跑、需摘要匹配外部样本；任意回调需另行提供；无逐户样本内嵌。
  - AUD-05（P2）→ **VERIFIED_FIXED**：同值/空组/`targetSharesOnly` 诊断与文档补齐；`weighted_quantile` 仍仅目标份额实验模式，不作为自然阶层演化；教学定位留负责人决定。
  - AUD-06（P3）→ **NOT_FIXED**：未改 `reference/model.py` 旧收入口径；保留作局部税/债/会计 oracle，不作为完整生产收入路径依据；不阻断。
  - AUD-07（P2）→ **VERIFIED_FIXED**：全链路统一 `percentage_point`，260 处单位标识变化，数值不变；`docs/BACKEND_DATA_CONTRACT.md:137` 仍残留旧 `pp`（P41-07，P3）。
- **新增模型/接口相关发现**：P41-01/02（交互路径元数据完整性，P2）、P41-08（诊断重复调用回调，P3）；其余 P41-03/04/05/06 属能力/权限/性能/导出接口范围，详见 `PHASE4_1_ISSUE_TRACKER.md`。
- **结论**：模型核心与冻结规则可信任（无 P0）；但“当前仿真结果值得信任”需附限定：常规 HTTP 计算路径的数值/守恒通过，Python 公开 `interaction_from_paths` 的 metadata-only 校验仍可被篡改结果绕过（P41-01/02）；未确认经济规则仍不得写入默认。
