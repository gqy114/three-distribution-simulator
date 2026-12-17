# 三次分配动态仿真教学平台

Three Distribution Simulator 是面向思政教学的交互式仿真项目，研究初次分配、再分配和第三次分配如何影响居民收入结构与财富结构。第二阶段[数学模型审查稿](docs/MATHEMATICAL_MODEL.md)已形成，等待人工审查。老师已确认第一版分配机制和部分参数，其余计算口径与技术要求待老师确认。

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

图表使用程序生成的教学演示数据，资金路径动画用于讲解资金方向，专业设置中的税率编辑用于验证配置流程。纺锤图以家庭户数为分母，趋势实线表示样本家庭总资产，虚线对比低收入组。设计和指标口径见[可视化规格](docs/VISUALIZATION_SPEC.md)。

## 项目导航

- [协作规范](AGENTS.md)说明本阶段的工作边界。
- [项目计划](docs/PROJECT_PLAN.md)与[开发状态](docs/DEVELOPMENT_STATUS.md)分别记录工作顺序和当前进展。
- [模型规格](docs/MODEL_SPEC.md)与[参数清单](docs/PARAMETERS.md)分别记录建模范围和待定输入。
- [可视化规格](docs/VISUALIZATION_SPEC.md)说明三张图如何共用时间轴。
- [技术待定事项](docs/TECH_DECISIONS.md)记录需要进一步讨论的选型问题。
- [待确认问题](docs/OPEN_QUESTIONS.md)用于与老师讨论。
- [示例目录](examples/README.md)预留模拟数据位置。
