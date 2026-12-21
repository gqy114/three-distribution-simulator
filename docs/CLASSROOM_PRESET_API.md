# B2 课堂候选与预设 API

适用于本分支。GET /api/presets 返回数组，按 preset_id 找到 classroom_b2_candidate 并显示名称与 status。需要明确选择后才使用，teacher_confirmed=false，synthetic=true。版本 5.4A-1。classroom、classroom_1000、classroom_5000 为工程测试，分别为3000、1000、5000户。其基准与原 classroom 一致，原样例的政策需显式发送 intensity=2。

目录 sample_count 为原始家庭样本记录数（正整数）。当前每条记录代表一户，因此与 household_count 相等。population_count 为各户人数之和。B2 分别为 3000、3000、7765。

## POST /api/compare/preset

```json
{"preset_id":"classroom_b2_candidate","preset_version":"5.4A-1","years":50,"intervention_year":15,"policy":{"intensity":2},"output_level":"summary","cache":true}
```

两个标识必填。years 默认50，可选0至50，intervention_year 默认15，必须在0至 years 之间。第15年末保持基准，第16年首次执行调整。policy 默认空对象，基准持续运行原三次分配规则。output_level 默认 summary，可选 full。cache 默认 false。原 POST /api/compare 继续要求完整样本，其输出默认 full。禁止传入文件路径、家庭、账户、基础规则或额外嵌套字段。

| 允许的 policy 字段 | 类型和单位 | 规则 |
|---|---|---|
| rates | 5个小数 | 5/10/20/30/35%各±5个百分点，严格递增 |
| thresholds | 4个元/年数值 | 严格递增正数，按首年切点给出，B2 保持原3%复利时钟 |
| medical_standard | 元/户/年 | 非负，受实际专项预算限制 |
| intensity | 无量纲倍数 | 非负有限数，课堂建议0至2，步长0.1 |

B2 基准采用动态捐前劳动税基5%，强度1，先计算意愿捐赠，再按流动性限制实付。固定金额 donation_yuan 与动态率互斥，固定模式只在原完整请求中配置。扣除减少计税基础，节税等于扣除前后税差，净负担为实付减节税。behavior 中分别看 desiredDonation、actualDonation、deductibleDonation 和 taxSaving。50 表示50倍，超出课堂上限返回 metadata.intensityWarning，不自动换算。0 关闭调整期捐赠，0.5、1、1.5、2 分别对应一半、基准、一倍半、两倍。实际捐赠可受资金限制。

## 来源与重放

B2 使用 Phase53 合成样本（初始种子20261220，资产重配种子42）。backend/b2.csv 按原顺序固定组、人数、劳动、储蓄和固定资产。行号从0恢复字符串 ID，权重1、扰动0。中间三组按各户固定资产30%计债，两端零债。起始三账户为0。540/810/900/510/240户，共7765人。backend/b2.json 固定试用规则，税档与6万元免征额年增3%，医保1500元/户。样本与规则变更必须升级预设版本。

上轮有序对象摘要 e693f2137d2c950bd3cd6f15d178621cf76c6c9cf4a0e8030c0a1436c8c9f315。目录 sample_hash 与 metadata.preset.sample_hash 是包含账户的规范 sampleChecksum，值 c89ad0dfaa4173c7babaa62a2821e249ef71111d4f43231ee34dc99d266c7e16。metadata.preset 另含编号、版本、source=backend.compare。可运行 python -B -m scripts.classroom_b2_candidate gift gift.json 生成原请求，输出文件必须不存在。支持 base、top、gift、secondary、joint。五份文件的原始 SHA-256 已锁入测试。

## 异常与缓存

未知编号或版本返回422，分别为 UNKNOWN_PRESET 和 UNKNOWN_PRESET_VERSION。示例

```json
{"error":{"code":"INVALID_DONATION_INTENSITY","message":"捐赠强度须为非负有限数，请勿填写字符串或百分号。","field":"policy.intensity","details":{}}}
```

响应缓存按预设、版本、样本摘要和请求字段隔离。基准复用不含政策、实施年和输出层级，仍包含基准、年份与预设身份。顶层 cache=hit 也可能仅复用基准。相同请求并发可合并，429 请等待当前计算，504 表示超时，保留已显示结果并提示重试。

## 联调核对

顶层 cache=hit 只表示基准情景缓存复用，不能据此判断完整政策响应命中。改变政策参数仍可命中同一基准，政策结果按请求隔离。
