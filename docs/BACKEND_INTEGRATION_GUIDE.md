# 前端接入指南

在仓库根目录使用 Python 3.11 以上版本，建议独立环境。仅对本机课堂使用，无身份认证。服务默认允许 localhost 和 127.0.0.1 的 5173 端口跨域访问。不要开放到公网。

```sh
python -m venv .venv
# Windows PowerShell
.venv/Scripts/python -m pip install ".[api,test]"
.venv/Scripts/python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

另开 PowerShell，使用随附五户测试输入。

```powershell
$api = 'http://127.0.0.1:8000/api'
Invoke-RestMethod "$api/health"
$request = Get-Content examples/phase4-test.json -Raw | ConvertFrom-Json
$request.years = 50
$request.intervention_year = 15
$body = $request | ConvertTo-Json -Depth 20 -Compress
$result = Invoke-RestMethod "$api/compare" -Method Post -ContentType 'application/json' -Body $body
$result.intervention[16].groups[0]
```

1. 将课堂控件值映射到完整请求。模式只调整可见性。GET /api/parameters 的空默认值代表没有获批默认答案。使用显式情景配置，恢复时清空 policy 并选择 reset。模板不自动决定数值。
2. 在 App 的 loadSimulation 回调里 POST 比较请求，传递 AbortSignal，检查 response.ok 并显示 error.message。返回 JSON 给现有 adaptBackendTimeline(payload, intervention)。不要二次偏移年份。当前 UI 要求 51 个快照，联调必须设 years=50。基准展示用空 policy。
3. 使用返回的两个数组切换年份。指标对象按自身 unit 换算，元到万元仅除一次10000。图二用 netWealthWan 和 wealthShare，图三用 population 和 populationShare。遇到不可用份额提示原因。不可静默切回演示数据。
4. 只在需要时设置 track，比较后可读取 tracking.difference。不要把真实身份或外部代码放入请求。重复使用同一基准可显式设 cache=true。

在安装服务依赖的环境中运行 `python -B -m scripts.phase4_http --example` 可通过真实回环端口刷新一年示例。加 `--fixture 临时文件名` 输出三户50年 JSON。CI 在一次性检出中交给前端契约测试。现有页面尚未绑定服务，网络请求、取消和课堂设备显示需由前端协作者验收。

[接口字段与限制](API_CONTRACT.md) · [阶段报告](PHASE4_BACKEND_REPORT.md)

