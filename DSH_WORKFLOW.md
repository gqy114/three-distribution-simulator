# DSH 协作流程

本流程落实仓库根目录的 [AGENTS.md](AGENTS.md)。其中的分工是能力与职责说明，每项任务的范围以实际指派为准。

## 启动与确认版本

从实际仓库根目录按顺序阅读：

1. [AGENTS.md](AGENTS.md)
2. [DSH_WORKFLOW.md](DSH_WORKFLOW.md)
3. [CURRENT_STATE.md](CURRENT_STATE.md)
4. [NEXT_TASKS.md](NEXT_TASKS.md)
5. [TECHNICAL_DECISIONS.md](TECHNICAL_DECISIONS.md)
6. [docs/MODEL_SPEC.md](docs/MODEL_SPEC.md)
7. [docs/PARAMETERS.md](docs/PARAMETERS.md)
8. [docs/MATHEMATICAL_MODEL.md](docs/MATHEMATICAL_MODEL.md)
9. [CHANGELOG.md](CHANGELOG.md)

文件缺失时列出路径，暂停依赖该文件的判断，请负责人确认当前 checkout；不要补写或猜测内容。Dropbox 用于交接，可能与本地未提交版本不同。

在任务起点运行以下只读命令，并在交接中记录仓库根目录、分支、HEAD 和涉及的已有改动：

```sh
git rev-parse --show-toplevel
git status --short --branch --untracked-files=all
git rev-parse HEAD
git log -3 --oneline
git diff
git diff --cached
```

将提交、已暂存改动、未暂存改动及未跟踪文件分别核对。普通 diff 不显示未跟踪文件正文，须直接读取任务涉及的文件。结合变更日志、当前状态及实际文档或实现确定 Codex 最近完成了什么。按符号、路径和测试名搜索已有实现；若已存在，审查差异或缺口，不另建重复模块。差异本身不能证明作者，归属不清时请负责人核实。

## 共享工作区与独立交付

Codex 负责代码修改和集成。DSH 默认只读，可在回复中交付审查意见、调研依据和测试设计。明确授权开发指定模块后，先核对目标、可写路径、验收条件及待审核心模块，再复查 status 和 diff。不得覆盖、重置、删除或暂存他人的未提交工作。发现目标文件出现并发修改或职责重叠，停止相关写入，报告路径、双方修改范围与待协调之处，保留现场。

需要并行开发时，先确定所依赖的基线，再使用独立分支或 worktree；从 HEAD 新建的工作树不含原目录的未提交文件。交付给 Codex 的修改应包含授权范围、起始版本、属于本任务的文件或补丁、实际测试命令与结果、未测项。交付状态记为“待审查”，由 Codex 复核、测试和集成。提交、推送及修改项目规则或技术决策均须相应明确授权。

## 独立审查与记录

- **模型**：对照老师确认记录检查公式、参数和统计单位；逐项核对收入、税款、捐赠与财富是否重复计算。
- **账户**：追踪付款、到账和未分配余额，检查家庭、政府及公益账户能否对账。
- **实现与测试**：核对字段、类型及单位是否对应模型；审查边界用例、回归风险和额外复杂度。当前尚无业务实现的项目注明“暂不适用”。
- **发现格式**：级别、文件及位置、依据、触发条件、预期与实际差异、影响、建议验证方法。标明实际运行与仅设计的测试。未发现问题也应注明审查范围。
- **证据归类**：老师确认的要求注明日期与依据；团队设计注明决策记录；待确认假设标为 TBD 或待老师确认。DSH 建议标为“建议／待审查”，经有权负责人确认后才进入决策记录。

## 进度交接

每项任务写明负责人（Codex、DSH 或人工）、范围、状态和验收证据。状态使用“待处理、进行中、待审查、已完成”。开工转为进行中，交付审查转为待审查，通过对应验证并完成所需审查后才可关闭。未测试的功能不得标记为已完成。

Codex 维护 CURRENT_STATE.md 的整体阶段和验证情况，NEXT_TASKS.md 的负责人、任务状态与接续动作，CHANGELOG.md 的实际变更，以及 TECHNICAL_DECISIONS.md 的已确认选择与原因。只读任务由 DSH 在回复中交接，Codex 更新记录并按项目规则同步 Dropbox。
