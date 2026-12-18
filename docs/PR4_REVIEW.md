# PR #4 独立评估（ideal_review.md）

> 独立审查结果，不替代正式技术决策；审查日期：2026-12-18。
> PR #4：`aidmkk-patch-1-1` → `main`，作者 `aidmkk`，仅新增 `ideal_review.md`（21 行），
> 提交 `0c51277`，无 CI 检查；本轮只读评估，未评论、未关闭、未合并 PR。

## 1. 背景与范围

`ideal_review.md` 写于 2026-12-14，基于当时参考内核/文档的早期状态。main 已合并
PR #5–#8（后端仿真、统计/序列化、第三阶段任务 7–14）并完成规则/契约调整，因此需逐条
对照当前 main（`ae6dfea`）而非当时状态判断。当前相关文件：`reference/model.py`、
`backend/simulation.py`、`backend/consumption.py`、`backend/grouping.py`、
`backend/inequality.py`、`backend/serialization.py`、`frontend/`、`docs/`、`CITATION`
相关契约与 CI。

## 2. 逐条分类与依据

| # | 原文意见（摘要） | 分类 | 当前仓库依据与判断 | 建议 |
| --- | --- | --- | --- | --- |
| 1 | 收入增长模型不自洽：`run_path` 只把收入×1.05，2% 资产收益未进入收入；规格与实现不一致 | **部分采纳 / 已实现（生产后端）** | `backend/simulation.py:244-247` 生产引擎：`income = labor0×1.05^t + 0.02×basis`，按年计 2% 期初财富；`reference/model.py:438-469` 参考内核仍只做收入×1.05，但 `reference/README` 声明其为税/负债/账户规格 oracle，非生产引擎；`docs/MODEL_ASSUMPTIONS.md` 登记了基数待确认 | 生产已解决；建议在 `reference/README.md`/报告明确“参考内核不实现 2% 资产收益，仅作税额/负债/会计对账 oracle”，避免再误读。不因此改已确认公式 |
| 2 | 捐赠上限（savings+税后收入）是保守占位、无依据，建议列入 OPEN_QUESTIONS | **部分采纳 / 已实现（文档化）** | `backend/simulation.py:252-258` 保留 `gift=min(λ·M, savings+income−捐前税)`；`docs/OPEN_QUESTIONS.md` Q5、`docs/MODEL_ASSUMPTIONS.md` A6/A15 及 `docs/ECONOMIC_RULE_CONFIRMATION.md` 第 7 项已记录支付能力与流向待确认；确认“税前扣除、第一版不设额外扣除上限”已实现（无 30% 上限） | 保留为讨论记录；老师确认捐赠基准/流向时一并处理；不建议现在引入 30% 上限或新上限规则 |
| 3 | 消费率 0.7 不可持续；`max(0,resource)` 截 0 会吞缺口，建议最低消费/动用储蓄 | **部分采纳 / 待老师确认** | `backend/consumption.py` 已引入显式 `ConsumptionPolicy`（uniform/group，无默认值）；`dissaving_from_savings`、`basic_plus_mpc`、`minimum_liquid_buffer` 只报错不启用；`backend/simulation.py:278-283` 消费按 `比例×max(0,资源)`，不从存量支付；捐赠可用储蓄（仅高收入户）；`docs/MODEL_ASSUMPTIONS.md` A7/A10、`docs/OPEN_QUESTIONS.md` Q3 待老师确认 | 建议采纳“显式配置/不默认”的方向（已完成）；“允许动用储蓄/最低消费”属新机制，须老师确认后启用；不要把 0.7 或 0.9/0.5 写成默认 |
| 4 | 社保转移单户上限逻辑需复核：不足时按人头均摊会压低每户标准；是否符合“最低保障” | **部分采纳 / 待老师确认** | `backend/simulation.py:260-276`：可用资金不足时 `medical_total=min(预算, 1500×低收入权重)`，按权重均分；`policy_analysis.py` 有 `medical_shortfall` 诊断；`medical_surplus` 有 `carry`/`redistribute_low` 两候选；无政府补差；`docs/MODEL_ASSUMPTIONS.md` A5、`docs/OPEN_QUESTIONS.md` Q4 待确认 | 保持现状；老师确认社保不足/结转/兜底口径后再改；当前“按可用发放并记缺口”与第三阶段口径一致 |
| 5 | 缺 requirements/pyproject/CI；建议最小 pyproject+CI | **已经实现** | 根目录 `pyproject.toml`；`.github/workflows/tests.yml`（unittest、compileall、前端契约集成）；main 最近 CI 通过（gh run 50082056485 等）；`README` 说明 Node 版本；本轮实际运行 126 项通过 | 无需再提；可在 README/交接补充依赖与 Python 版本（Requires Python ≥3.11，前端 Node 24） |
| 6 | 阈值两套并存：`DOC_TEST_THRESHOLDS` 与 `ILLUSTRATIVE_THRESHOLDS`；`tax()` 默认无量纲值易误用 | **部分采纳** | `reference/model.py:36-42` 保留两套常量，`tax()` 默认仍用 `DOC_TEST_THRESHOLDS`（仅参考 oracle 单测用）；生产侧 `backend/formulas.five_bracket_tax` 要求显式 `thresholds`；`backend/simulation.Rules` 要求四个显式门槛；但参考内核默认值仍可能被误调用 | 建议采纳：给 `reference.model.tax()` 增加“显式阈值”或在 docstring/测试中强化“仅测试常量”；生产路径已无隐式默认，不需改生产引擎 |
| 7 | 负数校验不对称：`balance_sheet` 拒绝负 debt、`Household.wealth` 可负、`new_savings` 用 `max(0,·)` 截断 | **部分采纳 / 工程实现** | `reference/model.py:160-167,349-369` 仍存在该差异（参考内核）；生产 `HouseholdAgent` 拒绝负储蓄/固定资产/劳动收入，`simulate` 中 `liquid` 仅将 -1e-9~0 归零（不截断实质性负值）；`statistics/inequality` 对负净财富显式返回不可用而非裁剪；正常生成样本因债务<固定资产且消费不超正资源，储蓄不出现负值（捐赠可降低但不能低于0） | 建议把“储蓄是否允许负值/财富是否可为负”的会计约定写入 `docs/MATHEMATICAL_MODEL.md`/`MODEL_ASSUMPTIONS`（现已在 A12/会计约定中）；参考内核差异属 oracle 边界，暂不需要改生产；如未来引入负储蓄机制再统一 |
| 8 | 文档冗余：根 `TECHNICAL_DECISIONS.md` 与 `docs/TECH_DECISIONS.md` 两份；CURRENT_STATE/CHANGELOG/DEVELOPMENT_STATUS 重叠 | **建议采纳（P3）** | 根三份交接文件（CURRENT_STATE/ NEXT_TASKS/ TECHNICAL_DECISIONS）与 `docs/DEVELOPMENT_STATUS.md`（3 行，仅指回 CURRENT_STATE）、`docs/TECH_DECISIONS.md`（11 行技术待定）职责有重叠；四份根文档本次已重构并保留历史 | 建议后续版本合并/精简：保留根交接 + `docs/TECH_DECISIONS` 仅技术待定、删除重复状态或在 DEVELOPMENT_STATUS 只留链接；不影响本轮功能 |
| 9 | 随机性可复现且可调：`make_households` 有 seed 但未暴露为 UI/配置；应把 seed/样本量/分布参数暴露 | **部分采纳 / 后续** | `reference/model.make_households(seed,count)` 可复现；生产后端不生成样本（由调用方显式提供 `HouseholdAgent`）；`backend/experiment_store` 保存 seed 元数据与校验摘要但不保存逐户；main 无 HTTP；PR #9 的 API/参数元数据/缓存含 seed 标记，但前端尚未接线 | 部分采纳：第一版明确“样本由外部显式提供/seed仅标记”，不默认生成或上传样本；Classroom UI 暴露 seed/样本量属于后续教学实验功能，需产品/老师确认；不在本轮强推 |
| 10 | 三图联动与前端尚未开工；建议先定最小可跑技术栈跑通“改滑杆→重算→刷新” | **部分采纳 / 前端已实现但未接后端** | `frontend/` 已实现 React+TS+Vite+ECharts、三图、参数面板与测试（48 项通过 + 1 跳过）；但 `main.tsx` 未注入 `loadSimulation`，正式页面仍 demo（见 `FRONTEND_BACKEND_MAPPING.md` MAP-01/04）；PR #9 已提供本地 FastAPI/集成指南但未合并、前端未接线 | 建议采纳：前端协作者按 PR #9 指南完成 loadSimulation、能力声明与参数请求映射；开发预览可继续 demo；正式交付前以“改滑杆→真实后端→三图刷新”为验收条件 |
| 11 | 缺结果可解释性：每张图旁给“为什么变了”的文字解释 | **部分采纳 / 待集成** | 当前前端有 `ExperimentObservation`/传导链/PolicyComparison 等课堂说明，但基于 demo 数据；PR #9 增加 `teaching.py` 与结构化 `interpretation`（百分比/百分点/不评价优劣/不作因果），但未合并、前端未接线 | 建议采纳：PR #9 合并后由前端协作者接入教学解读并验证口径；不得预设立场/把交互说成因果；本轮审计中已把“解读口径正确性”列为 PR #9 复审项 |

## 3. 汇总结论与建议

- **已经实现/基本解决**：第 1（生产后端 2% 资产收益）、5（pyproject/CI）、8（部分交接重构）之外，第 2、3、4、6、7 的大部分问题已在后续 PR 中以“显式配置/文档化/候选机制拒绝”的方式落地或转为待老师确认。
- **建议采纳但需跨端协作**：第 3 项消费机制扩展、第 4 项社保兜底/结转选择、第 9 项 seed/样本可调、第 10 项前端正式接线、第 11 项教学解读集成——均在主报告“必须由负责人/老师/前端协作者处理”清单中。
- **与已确认规则冲突**：原文第 2 项无依据上限问题已由文档化处理；若把原文建议直接改成具体规则（如新增 30% 上限、消费率 0.9→0.5、6 万免征额等）会与已确认规则或“待老师确认”边界冲突，**不得直接采纳**。
- **超出第一版教学范围**：随机分布/seed UI、消费负储蓄、慈善管理费用/项目拨付、外生 GDP 核算等属高级扩展，留待老师确认与后续版本。

**对 PR #4 的处理建议：不合并，仅保留为讨论记录（或由负责人关闭）；若要入档，应先改写为带日期、状态与已解决标注的历史评审文档再提交，当前 `ideal_review.md` 不应原样合并进 main。** 理由：内容基于 12-14 旧实现，11 条中多条已解决/过时，且缺少仓库依据与当前状态；PR 无 CI、无关联代码。按任务约束，本轮不评论、不关闭、不合并该 PR，仅提交本评估。
