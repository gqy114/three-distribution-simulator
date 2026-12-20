# Phase 4.2.1 复审交付

> 历史记录。下文测试数、耗时和待审状态均只对应当时版本。2026-12-20 DSH 已对 4db35e5 给出 APPROVE WITH COMMENTS。新版本从第 1 年起提供候选帧和组级 behavior，summary 组级有 11 项，full 扩展组级明细与指定家庭追踪。第 0 年不提供行为值。 详见[前端接入手册](PHASE5_FRONTEND_INTEGRATION.md)。

PR #11 从 feature/phase42-economic-model 指向 #9 的 feature/phase4-backend-integration。DSH 审查基线 7183195，本轮接手 be8153c，接口 1ca4581，性能 7632e3e。研究分支 #12 为 6c68b8c。未改前端、参考实现、DSH 工作树或 Dropbox。当前为本地验证记录，发布与 CI 以 PR 当前提交为准。DSH 的 REQUEST_CHANGES 仍待独立复核，负责人尚未批准合并。

|编号|原等级|复现|原因|处理|证据|状态|
|---|---|---|---|---|---|---|
|P11-01|P1|旧版单、双、摘要超标，交互本机达标|逐户快照、反复扫描与统计成本高|批量计算、复用历史与列式摘要、限制并发|[实测和剖析](PHASE4_2_1_PERFORMANCE_REPORT.md)|中位达标，待复测冷调用与内存|
|P11-02|P2|7183195 依赖候选，接手时已解耦|将收益基数与候选包绑定|保留独立入口、旧 net 符号和回放告警|test_separate_basis_without_candidate、test_legacy_replay_and_wealth_sign|本地通过，独立旧断言仍失败|
|P11-03|P2|摘要缺组级行为|组汇总仅在 full 生成|摘要按权重聚合 11 项，帧声明可用性|test_group_identity 比对固定及动态组、标量及批量|待联调|
|P11-04|P3|接手时已改错误提示，仍整包必填|请求层沿用领域构造必填项|条件校验、字段级中文错误、关闭机制用中性操作|test_minimal_options、test_candidate_required、test_candidate_invalid|本地通过|
|P11-05|P3|误用风险，未发现服务自动提交|推荐、当前与示例来源不易区分|独立字段和能力状态、推荐只展示|test_schema_metadata、test_metadata_no_automatic_defaults|待前端复核|

## 回归记录

Python 3.14.6，使用 python -B -m unittest discover -s tests。当前仓库 185/185，10.449 秒。#12 的 test_phase42_audit.py 为 12/12，test_phase42_p1p2.py 为 7/8。#10 的 test_phase4_audit*.py 为 29/29。合计通过 233，失败 1，错误、跳过、预期失败均 0。唯一失败 test_p11_08_wealth_basis_requires_candidate 预期 422，现独立选择 net_wealth 返回 200。请 DSH 保留原记录并按新契约另测。仓库原先两处检查摘要缺少组行为的断言改为要求提供行为，并加入逐项同值和加权对账。条件必填测试显式枚举八个字段，防止空循环通过。

[逐字段对照结果](phase421-parity.json)中的 snap3 和 snap42end 分别为 #10 审计脚本对 11db25a、7183195 的 50 户 12 年快照，排除本地路径后检查 57401 和 57473 个数值。额外 36282 项覆盖 7183195 的历史与候选请求、负净值函数、100 户 6 年异质权重、完整追踪、消费缺口、专项不足、无低收入户、跨档捐赠、指数化、动态分组、交互与批量。只剔除请求结果中的版本配置 metadata 及 capabilities，要求旧结果的每个键仍存在，允许新增键。绝对和相对误差最大值均为 0。未将抽样对照外推到所有输入。

test_vector_audit_rejects_corruption 检查篡改，test_scalar_equivalence_and_prefix 核对标量与分支，test_cross_configuration_cache 核对隔离，回环并发测试核对请求合并、繁忙与轻接口，超时测试核对工作名额。年度资金、独立计税与权重审计保留。真实断网、长期压力与多进程部署未验收。

## 下一步

DSH 对最新 PR 提交独立运行四组测试与串行基准，重点复核负值、税档边界、逐户自定义捐赠、动态分组、缓存和取消。前端协作者按[联调说明](PHASE4_2_1_FRONTEND_HANDOFF.md)核实推荐参数不会自动提交。老师仍需确认收益基数、税档及免征额调整、劳动与资本分税、消费下限及动用储蓄、捐赠基数及支付顺序。负责人评估首轮时延、内存和 #9 依赖后再决定是否批准。本轮不新增经济规则。
