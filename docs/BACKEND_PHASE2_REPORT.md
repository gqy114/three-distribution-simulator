# 后端第二阶段交付报告

日期：2026-12-16
状态：待审查

## 分支与基线

- 开发分支：`feature/backend-statistics-and-policy-analysis`
- 基线提交：`6f6891d910ebfbc596d4e54f844c2f85985dbdd7`（PR #5 最新提交）
- PR #5 当前仍未合并；本分支应以 `codex/backend-simulation-core` 为目标分支，并注明依赖 PR #5。
- 第二阶段 PR：待分支推送和创建后补录链接。

## 文件清单

- 新增 `backend/statistics.py`：逐快照加权统计、空分组/分母状态及财富占比可视化判定。
- 新增 `backend/grouping.py`：三种独立统计分组、初始/当前组别记录、实际与目标比例偏差及家庭迁移矩阵。
- 新增 `backend/policy_analysis.py`：初始分组和当前分组两种政策效果、政府与公益账户对账、结构化政策诊断。
- 新增 `backend/serialization.py`：版本化聚合 JSON 契约及三图共用年份、分组和情景序列。
- 新增 `backend/importers.py`：标准库 CSV/JSON 初始家庭数据导入与逐行字段错误。
- 新增 `tests/test_backend_phase2.py`：统计、分组、迁移、政策、账户、序列化和导入测试。
- 新增 `docs/BACKEND_DATA_CONTRACT.md`：字段、单位、时间语义、错误状态和接口说明。
- 新增并更新 `backend/README.md`：调用入口和示意示例。
- 未修改 `reference/model.py`、仿真规则、前端文件或四份根目录交接文档。

## 实现情况

- 全体与五组统计均使用家庭权重；人口另按 `people × weight` 汇总。第0年年度流量明确不可用。
- 收入、净财富、家庭数、人口的无效占比分母返回 `null`、`available: false` 和原因；不做归一化或负值截断。
- 分组口径、四个门槛、目标比例、分位权重、同收入处理和更新时间需要显式配置。加权分位不拆户，并记录目标偏差。
- 动态分组只影响统计分析，不改变仿真家庭的原始组别、税收/社保/捐赠资格或初始负债。
- 流动矩阵按稳定家庭 ID 关联，提供5×5加权户数和人口数、上移/下移/保持不变数量及占比。
- 政策效果明确采用“政策干预情景 − 基准情景”；占比差以百分点表示，并分别按初始组和当前组输出。
- 政府及公益资金明细按账户恒等式复核；敏感性诊断附参数和逐户结果证据。
- 三图共享 0～N 年快照；50年输出51个快照。GDP明确不可用，不以家庭总资产或收入代替。
- 输入导入拒绝非法字段、数值、权重、分组、负债扰动及重复 ID，不生成正式家庭样本。

## 调用示例

```python
from backend.grouping import GroupingConfig
from backend.serialization import serialize_comparison

grouping = GroupingConfig(
    mode="fixed_initial",
    income_measure="annual_income",
    update_timing="each_snapshot",
)
payload_json = serialize_comparison(
    households,
    opening_accounts,
    baseline_scenario,
    policy_scenario,
    intervention_year=15,
    grouping=grouping,
)
```

完整结构见 [`BACKEND_DATA_CONTRACT.md`](BACKEND_DATA_CONTRACT.md)。

## 验证结果

- 基线测试：开发前 `python -B -m unittest discover -s tests -v`，49项通过。
- 第二阶段新增测试：16项通过。
- 完整测试：`python -B -m unittest discover -s tests -v`，65项通过。
- 编译：`python -m compileall -q backend reference tests`，通过。
- 差异检查：`git diff --check`，通过。
- 前端未修改；真实 HTTP 联调未执行（本阶段明确不建 HTTP 服务）。

## 未实现事项、确认项及风险

- 最终收入定义、五组比例、分界点、按户或按人口分位口径及分组更新时间仍待老师确认；实现要求调用方显式传入。
- 既有仿真仍固定政策资格组别；本阶段动态组别仅作统计，不授权更改政策资格。
- GDP未建模；公益对家庭部门外项目支出未由现有模拟器支持，不能从零值推断现实中没有支出。
- 财富占比不可视时，当前前端适配器会拒绝非数字份额并使正式数据不可用；前后端联调需验证这一 fail-closed 行为。
- JSON 导入当前限定为顶层家庭对象数组，以提供准确行号。
- 本次测试使用小型虚拟夹具，不构成现实家庭收入/财富分布、参数或政策效果依据。

## GitHub PR

待创建；创建后在本节记录链接、目标分支及对 PR #5 的依赖关系。
