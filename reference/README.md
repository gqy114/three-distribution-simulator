# Reference kernel (specification oracle)

本目录是 **P1–P4 的参考实现**，只用于核对规格与生成可复现的测试证据。
它**不是生产实现**，也**不选定最终技术栈**；最终技术选型仍待老师确认。

与 backend 对照时，`run_path` 只用于核对税、债和对账，不校验收入生成。其演示收入整体乘 1.05，后端分别计算劳动收入复利和期初财富的 2% 收益。对照时向 `tax`、`tax_saving`、`debt_for` 传入相同输入，避免直接比较整条年度路径。

## 覆盖范围

| 模块 | 内容 | 对应 |
| --- | --- | --- |
| `tax` | 五级超额累进税、跨档捐赠抵税、边际税率校验 | P1 / D-1、D-2 |
| `debt_for`、`balance_sheet` | 八项逐户负债边界夹具（含 30% 基准与扰动界） | P1 / D-5 |
| `adjust_rates` | 滑杆 ±5 个百分点、1 个百分点步长、严格递增校验 | P1 / D-10 |
| `run_year` | 现金／公益直达／机构直付三路径的年度对账（三种实物计量约定） | P2 / D-3、D-4 |
| `build_report` | 固定种子与容差的确定性报告 | P4 |

## 不属于本目录的内容

- 不包含生产用前端、图表或持久化；
- 不包含尚未确认的政策选择（消费函数、初始分布、社保金额规则、第三次分配基准等）；
  `ILLUSTRATIVE_THRESHOLDS`、`YearPolicy` 的默认值只是测试夹具，**不是项目参数**；
- 不修改正式数学模型；`docs/MATHEMATICAL_MODEL.md` 的符号与措辞修订见提交说明。

## 运行

```sh
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v
PYTHONDONTWRITEBYTECODE=1 python -m reference.model
```

第二条命令输出确定性 JSON 报告：种子、容差、Python 版本、六个情景的最大残差。
`include_no_impute` 情景被标记为缺陷示例（真实残差 `-m`）；`exclude` 与 `impute`
两个有效情景的真实残差应为 0。

## 已知边界

- 50 年夹具的收入按 5% 增长、储蓄按 `max(0, S+s)` 更新，只用于检验对账恒等式，
  不代表已确认的收入生成或消费规则；
- 机构直付 `m` 只在小夹具与 50 年报告中使用 `m=30`，用于展示三种实物计量约定；
- 图表、初始化与政策金额规则仍依赖 A 类待确认事项。
