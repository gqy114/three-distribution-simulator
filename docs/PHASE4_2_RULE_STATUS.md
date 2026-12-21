# 4.2 规则来源与确认状态

依据项目负责人提供的《五项待确认经济口径_推荐方案》与原确认记录。状态描述来源，不授予任何正式默认值。

|规则|历史口径|老师推荐|团队候选|代码实现|确认状态|待确认内容|
|---|---|---|---|---|---|---|
|收益|net / assets|非负净财富|保留三口径比较|wealth_basis|2% CONFIRMED_BY_TEACHER，净财富截断 RECOMMENDED_BY_TEACHER|实际基数|
|税档|显式四门槛|36000、144000、300000、420000|年率或逐年序列|thresholds|门槛 RECOMMENDED_BY_TEACHER，五档率 CONFIRMED_BY_TEACHER|边界与指数化率|
|税基|初次收入|劳动扣60000，财产20%示例或免税|按户，捐赠只扣劳动税基|tax_base|推荐金额 RECOMMENDED_BY_TEACHER，按户及扣除对象 TEAM_PROPOSAL|家庭计税单位、资本税率|
|消费|统一或分组|0.9至0.5，储蓄用尽停补|中间0.8/0.7/0.6，两种优先级|spending_fraction、candidate|端点 RECOMMENDED_BY_TEACHER，中间 TEAM_PROPOSAL|最低消费 TBD，测试值 TEST_ONLY|
|专项|carry 或 redistribute_low|按余额限付、结转|无补差和利息|medical_surplus|10% CONFIRMED_BY_TEACHER，1500暂定，结转 RECOMMENDED_BY_TEACHER|兜底|
|捐赠|逐户金额|捐前税基乘5%至10%，统一归集|选5%，当年低收入户均分，零管理费|donation_base_rate、charity|范围 RECOMMENDED_BY_TEACHER，组合 TEAM_PROPOSAL|30%适用对象 TBD，第一版不加额外扣除上限|
