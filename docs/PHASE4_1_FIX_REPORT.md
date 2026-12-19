# Phase 4.1 修复与交接 · 待独立复审

2026-12-18，Codex，PR #9，基线 b904823。#10 d61e11b 与 #9 共同基于 ae6dfea，文件不重叠，审计脚本通过外部工作树读取。DSH 维护四份根交接与 Dropbox，本轮状态、变更、实现决定和后续任务集中在本报告，避免覆盖 #10 的交接重构。

|编号/原级别|复现与原因|变更位置 backend/|验证与剩余事项|
|---|---|---|---|
|AUD-01 P2|两项反例，缺期初数据|simulation、interaction_analysis 保存并校验逐户样本、账户及规则组合|互换储蓄、人数、权重、账户及错配政策均拒绝；旧手工路径须补期初|
|AUD-02 P2|两项反例，漏年度税档和捐赠回调|policy_analysis 在同一组期初家庭比较年度实际值|等价表示不报，参数与结果分开；回调须纯，未观察到的家庭不推断|
|AUD-03 P1|JSON 只写政策水平|exporters 共用同批效果行，units 和 serialization 补相对变化|逐行比对及 API 抽查；旧 value 保留|
|AUD-04 P2|缺权重人口及政策来源|experiment_store、exporters、service 校验样本，补复跑配置|基准保存读取复跑及 HTTP 双路径复跑通过；需外部样本，任意 Python 回调不可自动复现|
|AUD-05 P2|同收入块跨分位|teaching 增同值、空组诊断|测试覆盖门槛集中，不强拆同收入块|
|AUD-06 P3|reference.model.run_path 无独立2%收益|仅记录边界，保留旧参考内核|仅用于局部税债和对账，不用作生产收入路径验收|
|AUD-07 P2|pp 与顶层不一致|units、policy_analysis、tests/test_backend_phase2.py 统一 percentage_point|等值与比例边界通过，旧单位消费者需迁移|
|PR9-01 P2|政策 Schema 超过引擎权限|requests、parameters 收窄模型假设入口|初始化可用、政策422|
|PR9-02 P2|异常被折叠|api、errors 结构化中文错误|非法参数与异常内容过滤通过|
|PR9-03 P2|能力仅三项|parameters 使用请求字段和别名|健康、参数和比较能力一致|
|PR9-04 P3|时点误列为政策参数|parameters 分开 topLevel 和 changes|0、1、14、15、49、50通过|
|PR9-PERF-01 P1|统计和分组重复|grouping、statistics、inequality、service、api 等|[结果](PERFORMANCE_REPORT.md)，两项目标未达|
|MAP-02 P1|main 缺七字段，#9 已提供五项|teaching、service 补帧级专项收支与余额|组级不分摊；前端待绑定|
|MAP-04 P1|main 缺能力，#9 不全|parameters、service 补映射|控件和生产入口待协作者接入|

## 验证与复审

- `python -B -m unittest discover -s tests` 147/147，含 tests/test_phase41.py 新增10项。编译通过。测试客户端有弃用提示。
- DSH 运行 `python -B <audit>/tests/test_phase4_audit.py`（PYTHONPATH 指向本分支），原版11通过、4预期失败；新版原脚本10通过、4意外成功、1错误。对临时副本去掉4个 expectedFailure，给 test_10 手工构造的四条路径统一提供 opening_sample=(low_h,high_h) 和 opening_accounts=Accounts(0,0,0)，其余断言不变，15/15。请 DSH 在 #10 独立调整，合并前须解决此兼容问题。
- `python -B <audit>/scripts/phase4_audit_pr9_verify.py --repo .` 原版45/47，新版旧契约44/47。临时副本将 timing 改查 changes=[]、topLevel 只有 intervention_year、requiresPolicy 为真；两项 MODEL 改查政策422 UNSUPPORTED_POLICY 且初始化200，47/47。未改 DSH 源文件。
- `python -B <audit>/scripts/phase4_audit_snapshot.py --repo . --out <临时文件>` 比对 b904823。排除新增 parameter_changed 诊断后原有52183数值最大绝对差0，非数值差异为路径及260个单位标识。未更改经济公式、经济默认值、政策资格和统计分母。独立复查应涵盖跨档、三账户、动态税档、分组与缓存隔离。
- 前端按[联调说明](FRONTEND_PHASE4_HANDOFF.md)接入。人工决定性能验收与合并，老师待确认事项见联调说明；未验收真实教室。DSH 请同步共享上下文。
