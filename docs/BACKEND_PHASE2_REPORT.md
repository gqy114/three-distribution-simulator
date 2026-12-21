# 后端第二阶段交付报告

日期：2026-12-20
状态：待审查

## 分支与基线

- 原第二阶段成果已通过 PR #5 → PR #7 并入 `main`；本轮不再重复建立同一套模块。
- 本轮复核分支：`codex/backend-phase2-integration`
- 基线提交：`ae6dfea`（当时 `origin/main`）
- 目标分支：`main`
- 本轮范围：补齐复核发现的年度流量不可用边界及政策诊断缺口，并同步契约和阶段报告；未修改前端与四份根目录交接文档。
- 本轮 PR：待分支推送和创建后补录链接。

## 文件清单

- `backend/statistics.py`：年度流量缺失时返回不可用状态，不再忽略缺失行或按零汇总。
- `backend/policy_analysis.py`：逐户诊断按年核对实际税档，并识别 `donation_amount`、`tax_threshold_schedule` 等变化参数。
- `tests/test_backend_phase2.py`：新增 3 项回归测试，覆盖缺失年度流量、捐赠基准函数无效变化和动态税档无效变化。
- `docs/BACKEND_DATA_CONTRACT.md`：补充缺失年度流量及逐户诊断参数覆盖说明。
- `backend/README.md`：同步第二阶段调用约定。
- 本轮复核既有模块：`backend/grouping.py`、`backend/serialization.py`、`backend/importers.py`。
- 未修改 `reference/model.py`、仿真规则、前端文件或四份根目录交接文档。

## 实现情况

- 全体与五组统计均使用家庭权重；人口另按 `people × weight` 汇总。第0年年度流量明确不可用；第1年以后若缺少任一家庭的年度流量，总体与分组流量均不可用，不产生伪零值。
- 收入、净财富、家庭数、人口的无效占比分母返回 `null`、`available: false` 和原因；不做归一化或负值截断。
- 分组口径、四个门槛、目标比例、分位权重、同收入处理和更新时间需要显式配置。加权分位不拆户，并记录目标偏差。
- 动态分组只影响统计分析，不改变仿真家庭的原始组别、税收/社保/捐赠资格或初始负债。
- 流动矩阵按稳定家庭 ID 关联，提供5×5加权户数和人口数、上移/下移/保持不变数量及占比。
- 政策效果明确采用“政策干预情景 − 基准情景”；占比差以百分点表示，并分别按初始组和当前组输出。
- 政府及公益资金明细按账户恒等式复核；敏感性诊断附参数和逐户结果证据，并覆盖捐赠基准函数与动态税档的变化。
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

- 基线测试：本轮开发前 `python -B -m unittest discover -s tests -v`，126项通过。
- 第二阶段定向测试：`python -B -m unittest tests.test_backend_phase2 -v`，19项通过，其中本轮新增3项。
- 完整测试：`python -B -m unittest discover -s tests -v`，129项通过。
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

待创建；创建后在本节记录链接。原第二阶段实现已由 PR #7 合入，本 PR 仅包含本轮复核补充，不依赖未合并的前置分支。
