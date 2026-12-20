import { money } from "./data";
import type { FundingFlow, FundingSeries } from "./data";

interface FundingSummaryProps {
  funding?: FundingSeries;
  year: number;
}

function amount(value: number | null) {
  return typeof value === "number" && Number.isFinite(value)
    ? money.format(value) + " 万元"
    : "不可用";
}

function FundingCard({ title, flow, year }: { title: string; flow?: FundingFlow; year: number }) {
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
              <h4>政府账户</h4>
              <dl>
                <div><dt>资金来源 · 所得税</dt><dd>{amount(flow.government.taxTotal)}</dd></div>
                <div><dt>划入医保专项</dt><dd>{amount(flow.government.newMedicalAllocation)}</dd></div>
                <div><dt>资金去向 · 医保实付</dt><dd>{amount(flow.government.medicalActualPayment)}</dd></div>
                <div><dt>医保专项期末余额</dt><dd>{amount(flow.government.medicalClosingBalance)}</dd></div>
                <div><dt>政府其他期末余额</dt><dd>{amount(flow.government.otherGovernmentClosingBalance)}</dd></div>
              </dl>
            </div>
            <div>
              <h4>公益机构</h4>
              <dl>
                <div><dt>年初余额</dt><dd>{amount(flow.charity.openingBalance)}</dd></div>
                <div><dt>资金来源 · 新增捐赠</dt><dd>{amount(flow.charity.newDonations)}</dd></div>
                <div><dt>资金去向 · 转给家庭</dt><dd>{amount(flow.charity.householdTransfers)}</dd></div>
                <div><dt>资金去向 · 其他支持</dt><dd>{amount(flow.charity.otherSupportedExpenses)}</dd></div>
                <div><dt>年末余额</dt><dd>{amount(flow.charity.closingBalance)}</dd></div>
              </dl>
            </div>
          </div>
        )}
    </section>
  );
}

export function FundingSummary({ funding, year }: FundingSummaryProps) {
  if (year === 0) {
    return (
      <section className="funding-summary" aria-label="年度资金流摘要">
        <p className="funding-empty" role="status">第 0 年只有初始存量，没有年度资金流；年度资金流从第 1 年开始。</p>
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
  return (
    <section className="funding-summary" aria-label="年度资金流摘要">
      <FundingCard title="政策干预情景" flow={funding.intervention[year - 1]} year={year} />
      <FundingCard title="基准情景" flow={funding.baseline[year - 1]} year={year} />
    </section>
  );
}
