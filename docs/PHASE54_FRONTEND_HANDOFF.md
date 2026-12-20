# 前端联调交接

在本分支仓库根目录使用已安装 API 依赖的环境，新环境先执行 python -m pip install ".[api,test]"。启动命令为 python -B -m uvicorn backend.api:app --host 127.0.0.1 --port 8000。检查 http://127.0.0.1:8000/api/health 和 /api/presets。

开发页面可用 http://localhost:5173 或 http://127.0.0.1:5173，预览用相同主机的4173。未设置 TDS_CORS_ORIGINS 时仅放行这四个精确来源。设置后完全替换，逗号分隔，重启生效。正式同源通过反代将 /api 转发至后端，建议设置为空白值关闭跨域。若确需跨域，显式列出站点，例如 PowerShell 中 $env:TDS_CORS_ORIGINS='https://class.example.edu'。不得填星号、路径或端口范围。CORS 不替代认证。

## 前端示例

明确选择 B2 后从目录读取版本。UI 建议标注“捐赠强度（倍）”。若旧组件保留百分比输入，50% 必须在前端显式除100。不要把倍数再次除100。只提交被用户修改的字段。

```ts
async function compare(origin: string, version: string, strengthPercent: number, signal: AbortSignal) {
  const intensity = strengthPercent / 100
  if (!Number.isFinite(intensity) || intensity < 0 || intensity > 2)
    throw new Error("课堂强度请选 0–2 倍")
  const res = await fetch(origin + "/api/compare/preset", {
    method: "POST", signal, headers: {"Content-Type":"application/json"},
    body: JSON.stringify({preset_id:"classroom_b2_candidate",preset_version:version,
      years:50, intervention_year:15, policy:{intensity},output_level:"summary",cache:true})
  })
  const body = await res.json()
  if (!res.ok) throw new Error(body.error?.message ?? String(res.status))
  return body
}
```

tax0 至 tax4 的百分数按下标除100组成 policy.rates，tax0Limit 至 tax3Limit 的万元乘10000组成 policy.thresholds。intervention 原值传 intervention_year。B2 隐藏固定金额 amount；不提交别名或自动填入 recommendedValue。强度推荐见 health.parameterCapabilities.intensity。滑块松开后防抖，取消过期请求并按序号忽略迟到响应。请求失败显示错误，不回退演示数据。

## 读数

baseline 和 intervention 各51帧，年 y 的资金流在 funding 对应数组 y−1。第0年只有存量，年度流量不可用。帧 totalAssets 为含固定资产和储蓄的总资产万元，totalNetWealthWan 和组 netWealthWan 为扣债后万元。wealthShare 分母是全体净财富，返回小数，合法 null 时展示原因。占比之差用百分点。households 按家庭权重，population 按权重乘各户人数，populationShare 除总人口。G0 初始组固定，未启用 G3。

帧 socialSecurityFund 为当年新增专项，socialSecurityUse 为当年实付，均元/年，medicalBalance 为年末余额元。组级专项不可用，受益读 socialSecurityIncome。税收、捐赠和转移不重复相加。详见 [预设 API](CLASSROOM_PRESET_API.md)。

## 联调核对

顶层 cache=hit 只表示基准情景缓存复用，不能据此判断完整政策响应命中。改变政策参数仍可命中同一基准，政策结果按请求隔离。
PR #13 的内部 strength 已是倍数，bracket.rate 是小数、upTo 是元，直接提交相应值。上面的百分数和万元换算只适用于尚未转换的原始输入。
