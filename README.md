# 三次分配动态仿真教学平台

Three Distribution Simulator 是面向思政教学的交互式仿真项目，研究初次分配、再分配和第三次分配如何影响居民收入结构与财富结构。当前 main（2026-12-18 核查：`ae6dfea`）已合并后端仿真、统计/动态分组/政策分析/契约与第三阶段任务 7–14；第四阶段本地 HTTP 服务、性能优化、参数元数据、家庭追踪与教学解读在 PR #9 分支待审查（未合并）。老师已确认第一版分配机制和部分参数，其余计算口径与技术要求见[待确认问题](docs/OPEN_QUESTIONS.md)与[经济规则确认表](docs/ECONOMIC_RULE_CONFIRMATION.md)（待老师确认，非既有规则）。[数学模型审查稿](docs/MATHEMATICAL_MODEL.md)保留为设计/审查依据。

新对话接手时依次阅读[当前项目状态](CURRENT_STATE.md)、[下一步任务](NEXT_TASKS.md)和[已确认的技术决策](TECHNICAL_DECISIONS.md)。

## 课堂 UI 原型

完整前端项目位于 [frontend/](frontend/)，采用 React、TypeScript、Vite 和 ECharts。后续开发、验收和交付以 `frontend/` 中的源码、配置与依赖锁文件为准。单文件 HTML 由同一套源码导出，用于离线转发和课堂演示。验证环境为 Node.js 24。首次启动先安装锁定的依赖：

```powershell
cd frontend
npm ci
npm run dev
```

在浏览器打开终端显示的本地地址。原型提供 A 基准、B 再分配、C 叠加捐赠三种演示情景。时间轴可点选政策标记，左右键逐年步进，空格播放、暂停或在第 50 年重播。「实验观察」根据当前年份、第 0 年及选中的对照情景生成文字。课堂投影可切换浅色主题，也可进入展示模式。右上角「专业设置」提供参数依据、五档边际税率配置和恢复推荐值。

使用 `npm run build` 检查类型并生成 `dist/`，再用 `npm run preview` 本地查看构建结果。运行 `npm run demo` 生成可双击打开的单文件 `demo/index.html`，含内嵌英数等宽字体。把这个文件改名带日期后发给试用者即可；生成物不进入版本库，`demo/` 目录只保留占位文件。

当前 main 的 `main.tsx` 尚未注入 `loadSimulation`，开发预览/离线 Demo 使用程序生成的演示数据（页面显示“演示数据”）；正式交付须接入真实后端（PR #9 已提供本地 FastAPI 与[前端接入指南](docs/BACKEND_INTEGRATION_GUIDE.md)，但前端尚未接线，见[前后端映射审查](docs/FRONTEND_BACKEND_MAPPING.md)）。真实后端路径的纺锤图以加权人口占比为宽度、人口不可用时显示不可用而不回退户数；趋势图金额当前使用家庭总资产、占比使用净财富（图一指标待老师确认）。设计和指标口径见[可视化规格](docs/VISUALIZATION_SPEC.md)与[后端数据契约](docs/BACKEND_DATA_CONTRACT.md)。

## 项目导航

- [协作规范](AGENTS.md)说明本阶段的工作边界。
- [项目计划](docs/PROJECT_PLAN.md)与[开发状态](docs/DEVELOPMENT_STATUS.md)分别记录工作顺序和当前进展。
- [模型规格](docs/MODEL_SPEC.md)与[参数清单](docs/PARAMETERS.md)分别记录建模范围和待定输入。
- [可视化规格](docs/VISUALIZATION_SPEC.md)说明三张图如何共用时间轴。
- [技术待定事项](docs/TECH_DECISIONS.md)记录需要进一步讨论的选型问题。
- [待确认问题](docs/OPEN_QUESTIONS.md)用于与老师讨论；[经济规则确认表](docs/ECONOMIC_RULE_CONFIRMATION.md)与[老师简化确认稿](docs/TEACHER_CONFIRMATION_SIMPLIFIED.md)为待确认清单。
- [模型假设清单](docs/MODEL_ASSUMPTIONS.md)、[政策实验指南](docs/POLICY_EXPERIMENTS.md)、[第三阶段报告](docs/BACKEND_PHASE3_REPORT.md)。
- [项目索引](PROJECT_INDEX.md)（文档来源分支、负责人、未决问题与审查报告入口）。
- [第四阶段独立审查总报告](docs/PHASE4_INDEPENDENT_REVIEW.md)、[经济模型审计](docs/ECONOMIC_MODEL_AUDIT.md)、[性能基线](docs/PERFORMANCE_BASELINE.md)。
- [示例目录](examples/README.md)预留模拟数据位置；`examples/phase4-test.json`（PR #9）仅为虚拟教学测试输入。
