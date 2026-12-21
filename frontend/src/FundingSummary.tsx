import { money } from "./data";
import type { FundingFlow, FundingSeries } from "./data";

interface FundingSummaryProps {
  view?: "intervention" | "baseline" | "effect" | "side";
  funding?: FundingSeries;
  year: number;
}

const precision = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });

function FundingCard({ title, flow, year, compare }: { title: string; flow?: FundingFlow; year: number; compare?: FundingFlow }) {
  function amount(value: number | null, base?: number | null) {
    if (value === null || !Number.isFinite(value)) return "不可用";
    if (compare && (typeof base !== "number" || !Number.isFinite(base))) return "不可用";
    const delta = compare ? value - Number(base) : value;
    if (compare && delta === 0) return "无差异";
    const sign = compare && delta > 0 ? "+" : "";
    if (delta !== 0 && Math.abs(delta) < .01) return (delta < 0 ? "负向" : sign) + "不足0.01 万元";
    return sign + (Number.isInteger(delta) ? money : precision).format(delta) + " 万元";
  }
  return (
    <section className="funding-world" aria-label={title + "年度资金流"}>
      <header className="funding-world-heading">
        <strong>{title}</strong>
        <span>第 {year} 年 · 单位：万元</span>
      </header>
      {!flow
        ? <p className="chart-unavailable" role="status">第 {year} 年年度资金流不可用，未以 0 代替。</p>
        : (
          <div className="funding-groups">
            <div>
              <h4>家庭所得税 → 政府账户 → 医保专项 → 受益家庭</h4>
              <dl>
                <div><dt>资金来源 · 所得税</dt><dd>{amount(flow.government.taxTotal, compare?.government.taxTotal)}</dd></div>
                <div><dt>当年计提 · 划入医保专项</dt><dd>{amount(flow.government.newMedicalAllocation, compare?.government.newMedicalAllocation)}</dd></div>
                <div><dt>资金去向 · 医保实付</dt><dd>{amount(flow.government.medicalActualPayment, compare?.government.medicalActualPayment)}</dd></div>
                <div><dt>医保专项期末余额</dt><dd>{amount(flow.government.medicalClosingBalance, compare?.government.medicalClosingBalance)}</dd></div>
                <div><dt>政府其他期末余额</dt><dd>{amount(flow.government.otherGovernmentClosingBalance, compare?.government.otherGovernmentClosingBalance)}</dd></div>
              </dl>
            </div>
            <div>
              <h4>高收入家庭 → 公益账户 → 受益家庭</h4>
              <dl>
                <div><dt>年初余额</dt><dd>{amount(flow.charity.openingBalance, compare?.charity.openingBalance)}</dd></div>
                <div><dt>资金来源 · 新增捐赠</dt><dd>{amount(flow.charity.newDonations, compare?.charity.newDonations)}</dd></div>
                <div><dt>资金去向 · 转给家庭</dt><dd>{amount(flow.charity.householdTransfers, compare?.charity.householdTransfers)}</dd></div>
                <div><dt>资金去向 · 其他支持</dt><dd>{amount(flow.charity.otherSupportedExpenses, compare?.charity.otherSupportedExpenses)}</dd></div>
                <div><dt>年末余额</dt><dd>{amount(flow.charity.closingBalance, compare?.charity.closingBalance)}</dd></div>
              </dl>
            </div>
          </div>
        )}
    </section>
  );
}

export function FundingSummary({ funding, year, view = "side" }: FundingSummaryProps) {
  if (year === 0) {
    return (
      <section className="funding-summary" aria-label="年度资金流摘要">
        <p className="funding-empty" role="status">尚未发生年度资金流。第 0 年只有初始存量，没有年度资金流。</p>
      </section>
    );
  }
  if (!funding) {
    return (
      <section className="funding-summary" aria-label="年度资金流摘要">
        <p className="chart-unavailable" role="status">后端响应未提供年度资金流，当前不可用；未以 0 代替。</p>
      </section>
    );
  }
  const policy = funding.intervention[year - 1];
  const baseline = funding.baseline[year - 1];
  return (
    <section className="funding-summary" aria-label="年度资金流摘要">
      {(view === "intervention" || view === "side") && <FundingCard title="政策干预情景" flow={policy} year={year} />}
      {(view === "baseline" || view === "side") && <FundingCard title="基准情景" flow={baseline} year={year} />}
      {view === "effect" && <FundingCard title="政策效果（干预减基准）" flow={baseline && policy} compare={baseline} year={year} />}
    </section>
  );
}
