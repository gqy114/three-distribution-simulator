# PR #11 独立复审：Phase 4.2 家庭经济候选机制

> 独立审查结果，不替代 Codex 自测/老师决定；不修改生产源码。  
> 审查对象：PR #11 `feature/phase42-economic-model`，head **`7183195`**（基于 PR #9 `11db25a`）。  
> 状态：open、non-draft、**MERGEABLE / mergeState CLEAN**；CI `unittest` + `frontend-contract-integration` 均 pass（run 50481738915）；**未合并**。  
> 独立 worktree：`phase42-codex-verify`（detached `7183195`）；未触碰 Codex 工作区。

> **2026-12-20 补记（历史状态，勿作为最新结论）：** 本报告对应 `7183195`，其 `REQUEST_CHANGES` 结论已被同日 DSH 对 PR #11 `4db35e5` 的修复后复审取代。最新结论为 **APPROVE WITH COMMENTS**，证据见 Dropbox 项目目录 `DSH_PR11_POST_FIX_REVIEW_20261220.md`；本文件保留原始审查正文，供追踪 P11-01～P11-05 历史，不删除或改写历史判断。P11-02/P11-03/P11-04/P11-05 已在 `4db35e5` 关闭；P11-01 以中位门槛关闭，仍有 full HTTP/内存 P2 评论。2026-12-20 晚进一步对 Phase 5.1 `7c40bda` 做增量复审，结论同为 **APPROVE WITH COMMENTS**，证据见 `DSH_PHASE51_INCREMENTAL_REVIEW_20261220.md`；新测试与旧契约的兼容分支见本目录 `tests/test_phase42_p1p2.py`。

## 1. 结论（先行）

- **不建议现在合并**。核心经济计算（分列税、跨档扣除、消费/捐赠不重复占用储蓄、20 年部门守恒）在独立用例中通过；但 **3000 户 × 50 年性能明显回退并超出目标**，且存在 2 项 P2 契约/权限问题。
- **无 P0**（本轮 20 项独立用例范围内）；但性能与契约问题足以按用户建议**冻结经济机制扩展、先修性能/口径**，再复审合并。
- 若负责人坚持合并，至少应接受：single/compare/interaction 全部超目标、summary HTTP 9.773s（Codex 自报）、`net_wealth` 必须随 candidate 启用、summary 组级 `behavior` 缺失。

## 2. 实际执行

| 项目 | 结果 |
| --- | --- |
| Codex 自有测试 | **169 项通过**（149 原有 + 20 新增；venv Python） |
| 独立 Phase 4.2 用例 | `test_phase42_audit.py` **12/12 通过** |
| 独立 PR #11 P1/P2 用例 | `test_phase42_p1p2.py` **8/8 通过** |
| main / `11db25a` 兼容 | 两个文件均显式 **skipped 12 / skipped 8**，不伪装通过 |
| 数值快照 | `11db25a` vs `7183195`：**57,401** 个共同数值字段最大绝对/相对差 **0.0**；新增 288 字段、删除 0；非数值仅工作目录路径 |
| 编译 | `compileall` 通过 |
| 真实浏览器/课堂设备 | **未执行** |

## 3. P1 结果

### P1-1 消费与捐赠是否重复占用储蓄：**通过**

独立用例（高收入户 100k 劳动、0 储蓄、最低消费 90k、捐赠基准率 100%）：

- `basic_first`：捐赠 7,800 元（预留最低消费后）；消费 90,000；期末储蓄 0。
- `donation_first`：捐赠 40,000；消费仅 57,800；期末储蓄 0。
- 两者均满足 `期末储蓄 = 期初 + 收入 − 税 + 医疗/公益到账 − 消费 − 捐赠`，且 `消费+捐赠 ≤ 可用现金`；无透支、无同一笔储蓄重复使用。
- `allow_savings_drawdown=false` 时捐赠上限不假设“捐后还能用储蓄补基本消费”（代码注释与实现一致）。

### P1-2 劳动/财产分列计税、跨档扣除：**通过**

独立 oracle（不调用生产税函数）：

- 高收入户：劳动 300k、固定 100k、高收入组负债 0；财产收益 2,000、资本税 400；劳动税基 240,000；捐赠 12,000；
- 实缴 = `T(228,000) + 400 = 29,800`；节税 = `T(240,000) − T(228,000) = 2,400`；与独立计算一致。
- 五档边界（60k/96k/204k/360k/480k）与手工超额累进一致；资本税单列，未再并入劳动税基（无重复）。
- 捐赠跨 144k/300k 门槛的节税与 `T(pre)−T(max(0,pre−gift))` 一致；`deduction_basis=labor` 只扣劳动税基；分税模式下不允许资本收入抵捐赠。

### P1-3 家庭/政府/公益长期守恒：**通过（20 年独立复核）**

逐年加权恒等式：

- 政府：`gov_t = gov_{t−1} + 0.9×tax_total`
- 医疗：`med_t = med_{t−1} + 0.1×tax_total − medical_paid`
- 公益：`charity_t = charity_{t−1} + donations − charity_paid`
- 家庭：`Σw·(期末储蓄−期初储蓄) = Σw·(income−tax−donation+medical+charity−consumption)`
- 总账：`Σ家庭储蓄 + gov + med + charity = 期初总资产 + Σincome − Σconsumption`

20 年逐年通过；医疗/公益只发低收入组，无受益户时余额保留；账户非负。Codex 内置 `_audit_flows` 还校验税/捐赠，但不替代上述全账复核。

### P1-4 3000 户 × 50 年性能：**未通过（P11-01，P1）**

同一 seed=42 fixture、同机、顺序运行、3 次中位（独立脚本）：

| 负载 | 旧 `11db25a` | 候选 `7183195` | 变化 | 目标 | 判定 |
| --- | ---: | ---: | ---: | ---: | --- |
| single | **1.548s** | **1.995s** | +29% | ≤1s | 未达（两者均超） |
| compare | **2.591s** | **3.773s** | +46% | ≤2s | 未达 |
| interaction | **8.654s** | **11.226s** | +30% | ≤10s | **未达**（候选超 10s） |
| summary HTTP | — | Codex 自报 **9.773s** | 旧 5.600s | ≤3s | 未达 |
| 缓存命中 | — | Codex 自报 0.083s | — | ≤500ms | 达成 |

- 与 Codex 报告（候选 2.018/2.960/9.403s、summary 9.773s）方向一致；本轮独立机器上 compare/interaction 更慢，说明候选开销稳定存在，不是单次波动。
- 主要成本：每户每年新增 `CandidateYear` 8 个字段、分列税、最低消费、审计；未做列式/按需汇总。
- **结论**：P42-01/P11-01 成立；不支持“性能已可接受”的合并结论。

## 4. P2 结果

### P2-1 历史存档恢复及缓存隔离：**通过**

- `capture_experiment`（CandidateRules）→ `save_experiment` → `load_experiment` → `rerun` 与直接 `simulate` 完全一致；`model_version` 自动为 `phase4.2`；schema 仍 1.0，无 candidate 的旧记录可加载（旧路径结果不变）。
- 缓存：候选 summary 首次 `miss`，full 复用基准 `hit` 但响应隔离（summary 无 charts、full 有）；修改 `candidate.capital_tax_rate` 后 `miss`；去掉 candidate 的旧规则请求 `miss`，不串候选结果。
- 未独立复测：缓存淘汰/异常恢复、响应对象被调用方修改后的污染（Codex 新测试覆盖，Phase 4.1 结论可参考）。

### P2-2 推荐参数与正式规则状态隔离：**通过（附提示）**

- `/api/parameters` 中 candidate 的 `defaultValue` 均为空；60,000/20%/true/5–10% 只出现在 `recommended`，且 `confirmationStatus`/`ruleStatus` 不是 `CONFIRMED_BY_TEACHER`；`minimum_consumption` 为 TBD、无 `recommended`。
- **提示（P11-05，P3）**：`recommended` 字段可能被前端误当默认自动填入；前端接入时应只展示、不自动提交。当前后端不强制该值，风险可控。

### P2-3 Summary / Full / 前端契约：**基本通过，有 1 项 P2 缺口**

- summary/full 共同经济字段（总资产、净财富、户数、收入、税、捐赠、医疗/公益转移、储蓄、frame `behavior`）逐值一致；summary 无 `charts`、full 有；`units`/`capabilities` 一致；候选 `behavior`（target/actual/drawdown/shortfall 等）在 summary/full frame 级均存在。
- **P11-03（P2）**：组级 `behavior` 只在 full 的 `groups[]` 出现，summary 的组级没有；若前端要在 summary 下展示组级最低消费/动用储蓄，会缺失。需明确 summary 契约是否包含组级 candidate 字段，或前端只读 frame 级。
- **P11-02（P2）**：`wealth_basis="net_wealth"` 只在 candidate 存在时被允许；无 candidate 时提交 net_wealth → 422。老师推荐的“净财富截断”无法单独启用，必须整包 candidate；参数元数据/文档应明确，否则前端/用户会误判。
- **P11-04（P3）**：`Candidate.exemption_growth` 实际必填；省略时报“免征额序列与年率不能同时生效”，错误信息与原因不符；建议默认 0 或给准确提示。
- 未执行：真实浏览器/课堂设备、前端正式入口接线；本轮仅 JSON 契约 + 后端 TestClient，不等于页面验收。

## 5. 新发现汇总

| 编号 | 级别 | 发现 | 证据 | 建议 | 阻断合并 |
| --- | --- | --- | --- | --- | --- |
| P11-01 | **P1** | 候选路径 3000×50 性能回退：single 1.995s、compare 3.773s、interaction 11.226s（旧 1.548/2.591/8.654）；summary HTTP Codex 9.773s；均超 1/2/10/3s | 独立 3 次中位；Codex 报告 | 冻结扩展，先做按需汇总/列式/减少 CandidateYear 字段；或负责人明确接受 | 是 |
| P11-02 | P2 | `net_wealth` 仅随 candidate 启用；单独提交 422，推荐口径无法独立使用 | `simulation.py:100-110`；API 422 用例 | 允许独立开关，或元数据/文档明确“必须整包 candidate” | 否 |
| P11-03 | P2 | summary 组级缺少 `behavior`（full 有）；summary 契约不完整 | TestClient summary/full JSON | 明确 summary 是否含组级 candidate；前端只读 frame 或补组级 | 否 |
| P11-04 | P3 | `Candidate` 的 `exemption_growth` 必填、错误消息不准确 | `candidate.py:52-55` | 默认 0 或准确提示 | 否 |
| P11-05 | P3 | `recommended` 可能被前端当默认自动填入 | `/api/parameters` 元数据 | 前端只展示不自动提交；文档注明 | 否 |

## 6. 合并建议

- **PR #11：REQUEST_CHANGES（暂缓合并）**。理由：P11-01 性能为 P1 且三项核心目标全部未达；P11-02/P11-03 为 P2 契约缺口。核心经济正确性在独立用例中通过（无 P0），所以不是“经济公式错误”，而是“性能/契约未达合并条件”。
- 建议顺序：**先冻结经济机制扩展 → Codex 优化 candidate 性能/摘要 → 负责人确认参数 → 复审 → 再考虑 PR #9/#10/#11 合并顺序**。
- 复审通过的最低条件：single≤1s、compare≤2s、interaction≤10s、summary HTTP≤3s（或负责人书面接受）；`net_wealth` 权限/文档明确；summary 组级 candidate 契约明确；169+20 项测试、独立 20 项、快照 0 差、CI 全绿。

## 7. 未执行/限制

- 真实浏览器/教室投影/设备验收；前端正式入口接线。
- 缓存淘汰/异常恢复、响应对象污染、完整 50 年多情景分布未独立复测。
- 性能为单机单次环境，绝对时间受负载影响；已保留原始三次样本与 fixture，可复跑。
- 未合并/关闭 PR、未推 main、未修改 Codex 工作区/Dropbox 历史；Dropbox 由 DSH 审查后追加记录。
