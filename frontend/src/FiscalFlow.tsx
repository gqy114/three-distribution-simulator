import type { Row } from "./domain/dynamic";

const routes = [
  ["tax", "纳税家庭", "所得税", "政府账户", "tax"],
  ["medicalAllocation", "政府账户", "医保计提", "医保专项", "medical"],
  ["medicalPayment", "医保专项", "医保实付", "受益家庭", "medical"],
  ["actual", "政府非专项", "低保实付", "受益家庭", "grant"],
  ["gifts", "高收入家庭", "公益捐赠", "公益账户", "charity"],
  ["charityReceived", "公益账户", "公益到账", "受益家庭", "charity"],
] as const;

type Amount = number | null | undefined;
const valid = (n: Amount): n is number => typeof n === "number" && Number.isFinite(n) && n >= 0;
const digits = new Intl.NumberFormat("zh-CN",{maximumFractionDigits:2});
function format(n: Amount, scale=1, unit="") {
  if (!valid(n)) return "不可用";
  const value = n * scale;
  return (value > 0 && value < .01 ? "<0.01" : digits.format(value)) + unit;
}

// 两条路径共用全期最大流量。存量、预算和需求不参与流量标尺。
export function flowPeak(...paths: Row[][]) {
  let peak = 0;
  for (const rows of paths) for (const row of rows) {
    if (!row.year || !row.fiscal) continue;
    for (const [key] of routes) {
      const n = row.fiscal[key];
      if (valid(n)) peak = Math.max(peak,n);
    }
  }
  return peak;
}

export function flowThickness(value: Amount, peak: number) {
  return valid(value) && peak > 0 ? 30 * Math.sqrt(value / peak) : 0;
}

function Arrow({value, peak}: {value: Amount; peak: number}) {
  const thickness = flowThickness(value,peak);
  if (!thickness) return <span className="empty-route" aria-hidden="true"/>;
  const head = Math.max(5, thickness/2+3);
  return <span className="flow-arrow" aria-hidden="true">
    <span style={{height:thickness}}/>
    <span style={{borderBlockWidth:head}}/>
  </span>;
}

export function FiscalFlow({row,title,peak}: {row: Row; title: string; peak:number}) {
  const f = row.fiscal;
  return <section className="module fiscal-flow" aria-label={title+"年度资金流"}>
    <div className="panel-heading"><h2>{title} · 第 {row.year} 年</h2><span>金额单位　万元</span></div>
    {!row.year ? <p>尚未发生年度资金流</p> : !f ? <p>年度资金流不可用</p> : <>
      <div className="flow-summary">
        <p>低保标准 <b>{format(row.standard,1," 元/人/年")}</b> · 受益 {format(f.recipients,1," 户")} / {format(f.people,1," 人")}</p>
        <p>需求 {format(f.required,.0001)} · 预算 {format(f.budget,.0001)} · 缺口 {format(f.unmet,.0001)} · 满足率 {format(f.coverage,100,"%")}</p>
      </div>
      <div className="flow-routes">
        {routes.map(([key,from,label,to,kind])=>
          <div key={key} className="flow-route" data-kind={kind} data-flow={key}>
            <span>{from}</span>
            <div className="flow-stream">
              <div>{label} <b>{format(f[key],.0001)}</b></div>
              <Arrow value={f[key]} peak={peak}/>
            </div>
            <span>{to}</span>
          </div>)}
      </div>
      <div className="flow-balances"><strong>期末余额</strong>
        <span>政府其他 {format(f.governmentClosing,.0001)}</span>
        <span>医保专项 {format(f.medicalClosing,.0001)}</span>
        <span>公益账户 {format(f.charityClosing,.0001)}</span>
      </div>
    </>}
  </section>;
}
