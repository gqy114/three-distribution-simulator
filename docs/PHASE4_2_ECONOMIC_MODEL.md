# Phase 4.2 候选家庭经济模型

本页描述可运行的专业实验。正式记录以原确认文件为准。参见[逐项状态](PHASE4_2_RULE_STATUS.md)与[测试样例](PHASE4_2_EXPERIMENTS.md)。收益基数可单独选择。显式提交 baseline.candidate 才启用分税、最低需求和动态捐赠等行为扩展，此时要求五档税制。旧版 net 和 assets、零干预敏感性路径保留。

## 年度顺序与财富

快照 0 只含存量。年度索引 t 从 0 开始，计算结果写入快照 t+1，干预 N 最早影响快照 N+1。资格、消费档均取初始组，动态组只作展示。输入为户，金额元，w 为代表户数。

1. 期初储蓄 S、固定资产 F、既有负债 B 给出 W=S+F−B。负债沿用原逐户约束。L=L₀×1.05^t。财产性收入 P=0.02×K，推荐 net_wealth 取 K=max(W,0)，gross_assets 取 S+F，fixed_assets 取 F。原 net 取 W，assets 取 S+F。仅截断收益基数，真实财富不变。Y=L+P。
2. 先算捐前税基和税款，再确定支付能力、实际捐赠和捐后税。随后归集、拨付，最后结算消费、储蓄和期末财富。年内不回算收益。

## 税表和扣除

令 b₀=0，b₅=∞。五级税额函数 T(x)=Σₖ rₖ max(0,min(x,bₖ)−bₖ₋₁)，k=1…5。初始税率 5%、10%、20%、30%、35%，各档上下 5 个百分点且严格递增。税档独立于社会分层。

- 固定门槛直接用 thresholds。tax_growth 显式启用 bₖ(t)=bₖ(0)×(1+g)^t，与按年完整 tax_threshold_schedule 互斥。免征额 E(t)=exemption×(1+exemption_growth)^t，固定填 0 年率。完整 exemption_schedule 优先且须填零年率。两类序列均从快照 1 开始。年率须有限且大于 −1，独立于劳动增长。
- primary_income 沿用 X=Y、资本税 A=0，扩展下须指定 primary_income 扣除、零免征额与零资本税率。labor_capital 取 X=max(L−E,0)、A=capital_tax_rate×P。labor_only 取相同 X、A=0。分列时 deduction_basis=labor。household_year 按户只是团队提案。
- 仅初始高收入户捐赠。M 为外部元值或 donation_base_rate×X，二选一。意愿 H=λM。支付前保守预留 T(X)+A，不提前花费节税额。donation_first 下 D=min(H,max(0,S+Y−T(X)−A))。basic_first 再预留最低需求，若最低需求非零且禁用储蓄补消费，保守地仅用税后当期收入超过需求部分捐赠。
- 当期扣除 min(D,X)，实税 Q=T(max(0,X−D))+A，节税 T(X)−T(max(0,X−D))。不跨年、不负税。基准额、支付能力、扣除额约束分别处理，未新增 30% 上限。

## 分配账户及消费

R=ΣwQ，G=ΣwD，n 为初始低收入户权重和。政府其他余额增加 0.9R。专项可用 U=期初余额+0.1R，应发 J=标准×n。carry 实付 Z=min(U,J)，余 U−Z 结转，缺口 max(J−Z,0) 只作诊断。覆盖率 Z/J，实付户均 Z/n。独立 redistribute_low 实验有受益户时发完 U，覆盖率可能超过 1。没有额外财政资金或利息。

公益可用 V=期初公益余额+G。cash_equal_low 且 n>0 时拨付 V，每户 V/n，否则留存。reserve 全部留存。专项和公益无受益户时不拨付，分母为零返回不可用原因。无管理费、项目支出或重复直付。

当期资源 y=Y−Q−D+社保实收+公益实收。目标 C*=max(最低消费,c组×max(y,0))。可补时 C=min(C*,max(S+y,0))，禁补时 C=min(C*,max(y,0))。若 S+y 实质为负则报错。实际用于消费的储蓄为 max(C−max(y,0),0)，缺口为 C*−C。S'=S+y−C，W'=S'+F−B。仅归零 1e−9 元内负舍入误差。不贷款、不卖资产、不将缺口记为消费。耗尽户指 S>0 且 S'=0，缺口户数和占比按户权重统计。

逐年核验 ΣwΔS+Δ政府其他+Δ专项+Δ公益=Σw(Y−C)，另核对收入、捐款与账户净流量以及分段税款。这里的家庭样本和模型只用于教学。
