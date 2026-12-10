# 项目协作规范

本文件适用于整个仓库。新对话接手时依次阅读[当前状态](CURRENT_STATE.md)、[下一步任务](NEXT_TASKS.md)和[已确认的技术决策](TECHNICAL_DECISIONS.md)，再查对应规格和[待确认问题](docs/OPEN_QUESTIONS.md)。

- 本阶段只维护项目结构和中文文档。前端、仿真引擎、生产依赖及最终技术选型均待后续授权。
- 使用英文目录名和文件名。每类信息维护在对应规格中，其他文档优先链接。
- 新出现的未决事项标注“TBD”或“待老师确认”。获得答复后，在问题清单记录日期、结论和依据，同步对应规格及开发状态。
- 公式、参数值和分组阈值须有确认依据。教学假设须明确标注；引用现实统计时另列数据来源、时期和指标定义。
- 分别记录收入、财富与 GDP 的定义和单位。检查跨图引用的时间点与分组是否一致。
- 老师尚未提供的原项目代码不得复制、上传或修改。只提交任务相关文件，提交前检查差异，不执行破坏性 Git 操作，不自动推送。

## 教学目标与产品优先级

平台用于课堂上比较初次分配、再分配和第三次分配对收入与财富结构的长期影响。以易用性、图表可读性和直观交互为主，控制模型复杂度。后续设计按以下顺序权衡，具体实现和排期待老师确认。

1. 易用的界面
2. 清晰、生动的数据可视化
3. 长期财富演化仿真
4. 在可配置的时间点施加政策干预
5. 保存实验并比较不同情景
6. 与教学目标相称的经济机制建模

## 三图联动

三张图使用同一时间轴、政策情景和模型分组。切换时间点时同步更新。指标口径见[可视化规格](docs/VISUALIZATION_SPEC.md)。

- 图一用堆叠面积图呈现五个收入群体的资产总量，用独立折线呈现 GDP 或另行明确定义的总量指标。应能查看指定时点的绝对量与财富占比。
- 图二以蛋糕式图形展示所选时刻五组的财富占比，每组对应一种代表人物形象。交互设计应支持悬停查看详细统计。
- 图三以纺锤形图展示同一时刻五个收入阶层的人口数量与占比。人口统计沿用模型中的收入分组定义。

## 仿真与经济口径

- 预期以数千个初始资产各异的 Agent 观察长期资产演化，并比较不同时间引入分配政策后的结果。模拟结果须标明为教学情景，不能作为现实预测。
- 明确记录公益捐赠从捐赠方经接收方到最终受益方的流向。分别处理从计税基础扣除和从应纳税额抵免的含义，第一版采用税前扣除且不设扣除上限，生效时点待老师确认。
- 区分期间收入流量、时点财富存量和 GDP。核对税款、捐赠、转移与资产变化，避免重复计入。
- Agent 单位已确认为家庭。家庭规模、财富初始化方法、收入分组阈值及 GDP 与财富增长的关系待老师确认。模型和参数以最新规格为准。
- 经确认的公式记入[模型规格](docs/MODEL_SPEC.md)，参数定义及依据记入[参数清单](docs/PARAMETERS.md)。修改已确认假设时记录变更依据，并同步受影响文档。

## 后续架构与文档维护

原项目技术栈待老师确认。取得代码和查阅授权后，先检查结构，再评估可复用部分和最终架构。重写原仿真引擎须先经评审；权属和提交授权明确前不得将原项目源码纳入版本库。后续设计应使前端展示与仿真逻辑职责清晰。

每完成一项重要任务，在同一次变更中更新根目录的三份交接文件：

1. 当前状态写明完成事项、实际验证结果和仍存在的限制。
2. 下一步任务移除已完成项，明确接续工作的优先级、前置条件及完成标志。
3. 技术决策记录已确认的选择、日期和原因。若本次没有新增决策，更新最近核对记录并注明“无新增技术决策”。

范围变化同步到[项目计划](docs/PROJECT_PLAN.md)，未决技术事项记在[技术待定事项](docs/TECH_DECISIONS.md)。

## Cross-Conversation Context Synchronization

After every significant development task:

1. Update CURRENT_STATE.md.
2. Update NEXT_TASKS.md.
3. Record confirmed decisions in TECHNICAL_DECISIONS.md.
4. Record important changes in CHANGELOG.md.
5. Keep all documents synchronized with the actual repository state.

Do not claim a task is completed unless the corresponding
code changes and verification results actually exist.

Dropbox project context directory:
AI-Project-Context/Other-Projects/Three-Distribution-Simulator/

Keep source code in GitHub.
Use Dropbox for shared project documentation and context.

同步时取仓库根目录的三份交接文件和 CHANGELOG.md，以及 docs/ 下的 PROJECT_PLAN.md、MODEL_SPEC.md、PARAMETERS.md、MATHEMATICAL_MODEL.md、VISUALIZATION_SPEC.md，平铺到上述目录。调整副本中的相对链接，同步范围之外的文件注明仓库路径。

## 多 Agent 协作

仓库根目录的本文件是 Codex 与 DSH 共用的项目级指令的唯一权威来源。Codex 主责核心实现、模型落地、架构、测试、集成与总体进度。DSH 按[协作流程](DSH_WORKFLOW.md)启动任务，默认在共享工作区只读，承担独立审查、技术调研与测试设计；指定模块须获明确写入授权。不得擅改待审核心模块、项目规则或技术决策。冲突时保留现场，停止相关写入并报告。未来并行写入使用独立分支或 worktree。

DSH 首先按流程中的顺序读完九份上下文。由 Codex 汇总只读审查结果并维护交接记录。Dropbox 同步范围另含本文件和 DSH_WORKFLOW.md 的阅读副本；任务执行以实际仓库为准。
