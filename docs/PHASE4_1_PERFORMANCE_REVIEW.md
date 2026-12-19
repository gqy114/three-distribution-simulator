# Phase 4.1 性能独立复审

**日期**：2026-12-19；**对象**：PR #9 `b904823`（旧）→ `fe1751b`（最新实际 head）。
**方法**：仅使用独立脚本与固定虚拟样本；计时与内存分开；先完成 engine benchmark 再单独运行 HTTP benchmark，避免并行基准。未修改生产源码或经济参数。
**证据**：`docs/phase4_1-engine-benchmark.json`（合并全部 8 组原始调用）、`docs/phase4_1-http-benchmark.json`、`docs/phase4_1-audit-verification.json`。

## 1. 环境与口径

- Windows 11 10.0.26300；Intel64 Family 6 Model 186 Stepping 2；16 逻辑核；15.69 GiB RAM；CPython 3.14.6；venv FastAPI 0.168.3 / Pydantic 2.14.4 / Uvicorn 0.58.0 / httpx 0.29.0。
- Engine 固定 fixture：seed=42，五组循环，权重 1，人数 1–4，扰动 0，净财富基数，消费 0.6，社保结转 1500，公益等额直达，捐赠 500、基准强度 1、政策强度 2，政策年 `years*3//10`；同一 `scripts/phase4_audit_benchmark.py` 分别以 `--repo` 指向两个 detached worktree；每个 workload 在独立子进程中先计时后单独内存进程；计时进程不开 tracemalloc。
- HTTP：独立 `scripts/phase4_audit_http_benchmark.py` 在独立子进程启动目标 uvicorn；3000 户 50 年、seed=42 fixture；客户端 `urlopen(...).read()` 计时包含完整响应体读取；分别记录服务启动到健康、冷首请求、cache=False 首次及后续中位、cache=True 首次填充、命中请求中位、响应字节、服务峰值 RSS。新版本 summary/full 分别测；旧版 b904823 仅 legacy（无 output_level）。
- 规模/期限：100/500/1000/3000 户 × 1/10/50 年；**3000 户 50 年是重点**：旧/新各 3 次重复并单列首次与原始样本，另测独立内存。其他组合为单次/首次，主要用于覆盖要求矩阵，不用于精度结论。

## 2. 3000 户 50 年 Engine（单位：秒；中位为 3 次）

| 负载 | 旧 b904823 首次/中位 | 新 fe1751b 首次/中位 | 中位变化 | 旧/新峰值 MiB | 目标 | 判定 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| single | 1.044 / **1.026** | 1.066 / **1.066** | 约 +4%（噪声/略慢） | 94.34 / 80.34 | ≤1s | 旧/新均未达（新超约 6.6%） |
| compare | 1.631 / **1.879** | 1.884 / **1.774** | -5.6% | 142.29 / 118.29 | ≤2s | 达成 |
| interaction | 8.071 / **7.440** | 5.782 / **5.416** | -27.2% | 240.16 / 197.08 | ≤10s | 达成 |
| batch | 3.789 / **3.772** | 2.753 / **2.753** | -27.0% | 142.55 / 119.13 | — | 显著改善 |
| stats | 1.097 / **1.237** | 0.885 / **0.885** | -28.5% | 96.02 / 82.42 | — | 改善 |
| json（比较+序列化） | 5.249 / **5.281** | 3.606 / **3.701** | -29.9% | 182.89 / 131.45 | — | 改善 |

原始三次样本：
- 旧：single [1.044,0.996,1.026]；compare [1.631,1.879,1.902]；interaction [8.071,7.440,7.387]；batch [3.789,3.772,3.699]；stats [1.097,1.237,1.380]；json [5.249,5.347,5.281]。
- 新：single [1.066,1.061,1.085]；compare [1.884,1.752,1.774]；interaction [5.782,5.416,5.269]；batch [2.753,2.768,2.719]；stats [0.885,0.930,0.884]；json [3.606,3.701,3.732]。

其他规模/期限（中位，秒；完整数据见 JSON/CSV）：新版本在 100/500/1000×50 的 single 约 0.046/0.165/0.356，compare 0.062/0.295/0.612，interaction 0.227/0.997/1.970，batch 0.114/0.561/0.997，stats 0.040/0.158/0.333，json 0.228/0.701/1.359；3000×10 的 single/compare/interaction 约 0.244/0.359/1.285，3000×1 约 0.023/0.042/0.151。旧版同刻度明显更慢（如 3000×10 interaction 1.339 vs 1.285 差异受单次波动影响；1000×50 json 1.671 vs 1.359 等，完整 CSV 已保留）。

## 3. HTTP（3000 户 50 年，包含响应读取）

| 级别/版本 | 冷首请求 | cache=False 中位 | 首次填充 | cache=True 命中中位（3 次） | 响应 bytes | 服务峰值 MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 新 summary | 5.235s | 5.312s | 5.339s | **0.0483s**（样本 0.0336/0.0483/0.0922） | 1,994,806 | 174.0 |
| 新 full | 5.419s | 5.444s | 5.423s | **0.0490s**（0.0819/0.0490/0.0280） | 4,163,656 | 181.06 |
| 旧 legacy | 8.865s | 9.095s | 9.005s | 7.983s（7.523/7.983/8.005） | 3,583,146 | 220.76 |

- 目标：summary 完整 HTTP ≤3s → **未达**（5.312s，约 1.77× 目标）；完全同请求缓存命中 ≤500ms → **达成**（summary 48ms / full 49ms，包含完整响应体读取；旧版 b904823 无新响应缓存，命中仍约 8s）。
- full 与 summary 响应时间仅差约 0.13s，而响应体积差 2.17MB（约一半），说明 summary 的收益主要来自序列化裁剪，主要计算仍在完整执行。
- 启动到 `/api/health`：summary 约 1.78s、full 约 2.42s、旧版约 1.76s（包含 Python 启动/导入；不计入请求耗时）。

## 4. Codex 自报 vs 独立测量与差异解释

| 项目（3000×50 中位，秒） | Codex 优化前 | Codex 优化后 | DSH 旧 b904823 | DSH 新 fe1751b | 说明 |
| --- | ---: | ---: | ---: | ---: | --- |
| single | 1.611 | 1.042 | 1.026 | 1.066 | 双方都确认新版略高于/接近 1s，目标未达；绝对值旧版差异大（本机旧版更快），DSH 新版约与 Codex 接近 |
| compare | 2.462 | 1.789 | 1.879 | 1.774 | 新版本 DSH 与 Codex 接近；旧版绝对值差异 0.58s |
| interaction | 10.599 | 5.967 | 7.440 | 5.416 | 新版本 DSH 更低（机器/负载差异）；旧版差异 3.16s |
| batch | 5.901 | 3.328 | 3.772 | 2.753 | 方向一致，DSH 新更低 |
| stats | 1.223 | 1.020 | 1.237 | 0.885 | DSH 新更低；旧接近 Codex |
| json | 7.368 | 4.081 | 5.281 | 3.701 | 方向一致，DSH 新更低 |
| summary HTTP | — | 5.555 | — | 5.312 | 接近；均未达 3s |
| full HTTP | — | 6.499 | （旧 13.150*） | 5.444 | DSH 新低于 Codex 约 1.05s；旧版 DSH 9.095s 低于 Codex 自报旧 13.15s（Codex 报告中该数为旧脚本/当时负载） |
| cache hit HTTP | — | 0.036/0.032 | 7.98（旧无响应缓存） | 0.048/0.049 | 均远低于 500ms；DSH 测量包含响应体读取与环境噪声 |

\* Codex 报告中“原版完整”13.150s 与旧版 b904823；DSH 旧版实测 9.095s，说明同一旧提交在不同时间/机器负载/进程环境下绝对值可相差约 30–40%；同样 DSH 旧版 interaction 7.44s 明显低于 Codex 报告 10.599s。**跨机/跨时段绝对值不可直接比较，故最终以同机同脚本旧/新对照和相对改善为主；双方一致确认单情景 ≤1s 与 summary ≤3s 未达。**

## 5. 瓶颈与依据

- **summary 仍构造完整对象后裁剪**：`service.calculate` 先 `comparison_from_paths`（完整两路径、group history、statistics、policy analysis、interpretation）并 `observe` 两路径/tracking，再在 `service.py:271-298` 删 charts、裁剪 inequality/policyEffects/interpretation。代码与 HTTP 数据（5.31s vs 5.44s）一致；这解释了为何 summary 体积约一半但时间几乎相同。
- **基准缓存键的额外失配**：`Baselines.get` 的 `fields = set(Run.model_fields) - {"mode","cache","track"}` 包含 `output_level`；summary 与 full 不共用基准路径；另外 `exclude_unset=True` 使“省略默认 full”和“显式 full”成为不同 JSON 键（DSH 缓存专项探针可见同语义请求可能 miss）。正确性未受影响，但造成重复计算。
- **逐户历史/对象构造与统计扫描**仍是主要成本（Codex 自报分段：summary 中聚合 1.96s、不平等 1.10s、基准 1.07s、政策 0.97s；引擎新版本已复用年度分组历史/前缀统计并优化税表/税检，静态/快照证实数值未变）。
- **交互/批量/ JSON** 已有显著改善；缓存命中已满足课堂即时性；单情景略超 1s 属临界，受测量波动影响。
- 未引入 NumPy/列式数据；没有修改生产实现。

## 6. 下一轮优化建议（按证据排序）

1. **按需生成 summary**：在 `comparison_from_paths`/`observe` 之前按 output_level 决定是否构建 charts/完整 inequality/initial_group/全部 effects；或单独 summary 聚合路径；目标 summary 完整 HTTP ≤3s。
2. **基准路径缓存键去 output_level、归一化默认值**：让 summary/full 与显式/省略默认 full 共享同一 baseline 路径；保留响应缓存仍按完整请求隔离（含 output_level）。
3. **合并逐户统计/分组/不平等扫描**，减少逐户 `HouseholdYear`/`HouseholdAgent` 对象和 `asdict` 转换；对不变历史复用年度聚合；优化 Gini 排序/前缀。
4. **继续降低单情景/JSON 固定成本**：profile 对照进一步减少税务校验与序列化；若仍无法 ≤1s，由负责人决定是否接受 1.0–1.1s 或继续优化。
5. **HTTP**：仅命中缓存已达标；首次/未缓存仍需优化计算本身，不建议只加压缩掩盖计算。
6. **前端**：异步加载、取消旧请求、缓存命中展示“计算中”、避免重复请求；真实课堂设备/网络另测。

**结论**：PR9-PERF-01 = **PARTIALLY_FIXED**。改进真实且被独立测量确认（interaction/batch/stats/json 约 -27%～-30%，compare 约 -6%），但 single ≤1s（1.066s）与 summary HTTP ≤3s（5.312s）仍未达；缓存命中≤500ms 达标。是否将剩余差距作为合并阻断或由负责人接受，需明示。

## 7. 11db25a 独立复测（2026-12-19 晚，小范围）

对象：旧 `fe1751b` vs 新 `11db25a`；固定 fixture、3000 户 50 年、engine 3 次中位且计时/内存分进程，HTTP 独立 uvicorn、完整响应读取；先 engine 后 HTTP，顺序执行不并行。原始数据：`docs/phase4_1_1-engine-benchmark.json`、`phase4_1_1-http-benchmark.json`。

| Engine 负载 | 旧 fe1751b 中位 s | 新 11db25a 中位 s | 变化 | 新峰值 MiB |
| --- | ---: | ---: | ---: | ---: |
| single | 1.0235 | **0.8670** | -15.3% | 82.24 |
| compare | 1.6514 | **1.5415** | -6.7% | 121.61 |
| interaction | 5.4532 | **5.4055** | -0.9% | 203.68 |
| batch | 2.9669 | 2.9712 | +0.1%（噪声） | 122.20 |
| stats | 0.8880 | **0.4871** | -45.1% | 84.71 |
| json（比较+序列化） | 3.6760 | **2.8933** | -21.3% | 138.01 |

- Codex 自报新值：single 0.882、compare 1.580、interaction 5.419、summary HTTP 关闭缓存 4.311、命中 0.040s；与 DSH 趋势一致，DSH 绝对值略低/受机器状态影响；旧版绝对值与 Codex 旧值也有差异，跨机不可直接比较。
- HTTP（DSH）：summary off 中位 5.1415→**4.0117s**（-22.0%）、full 4.9967→**4.3582s**（-12.8%）；summary 冷首 5.167→4.052s、full 5.159→4.426s；summary 缓存命中 50.3→51.1ms、full 73.8→42.0ms；响应 bytes summary 1,994,807→1,995,193、full 4,163,656→4,164,042；full 服务峰值 180.02→183.27 MiB；summary 峰值测量 4.16 MiB 明显异常，不可作为真实进程峰值（Codex 也报告 4.83 MiB 不可靠）。新增 `donor_bases` 使核心峰值增加约 2–6 MiB。
- **目标判定（新 11db25a）**：single 0.867s **达成≤1s**；compare 1.541s **达成≤2s**；interaction 5.406s **达成≤10s**；summary 完整 HTTP **4.012s 仍 >3s 未达**；cache hit 42–51ms **达成≤500ms**。P41-05 的“完整计算后裁剪/缓存键失配”已修复，remaining 仅为 summary 3s 目标（负责人尚未豁免）及进一步计算成本。PR9-PERF-01 维持 **PARTIALLY_FIXED**；本轮未修改生产代码。
