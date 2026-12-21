import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { FundingSummary } from "./FundingSummary";
import type { FundingFlow } from "./data";

function flow(year: number, taxTotal: number | null = 1234): FundingFlow {
  return {
    year,
    government: {
      taxTotal,
      newMedicalAllocation: 100,
      medicalOpeningBalance: 200,
      medicalAvailableFunds: 300,
      medicalDemand: 120,
      perEligibleHousehold: 0.15,
      paymentCoverage: 1,
      medicalActualPayment: 120,
      medicalRecipientHouseholds: 10,
      medicalRecipientWeight: 10,
      medicalShortfall: 0,
      medicalClosingBalance: 180,
      otherGovernmentClosingBalance: 400,
    },
    charity: {
      openingBalance: 50,
      newDonations: 20,
      perEligibleHousehold: 0.1,
      householdTransfers: 15,
      otherSupportedExpenses: 5,
      closingBalance: 50,
    },
  };
}

describe("年度资金流摘要", () => {
  it("第 0 年明确没有年度资金流", () => {
    const markup = renderToStaticMarkup(
      <FundingSummary funding={{ baseline: [flow(1)], intervention: [flow(1)] }} year={0} />,
    );
    expect(markup).toContain("第 0 年只有初始存量，没有年度资金流");
    expect(markup).not.toContain("税");
  });

  it("显示政策干预与基准两套资金来源、去向、余额和单位", () => {
    const markup = renderToStaticMarkup(
      <FundingSummary
        funding={{ baseline: [flow(1, 1000)], intervention: [flow(1, 2000)] }}
        year={1}
      />,
    );
    expect(markup).toContain("政策干预情景");
    expect(markup).toContain("基准情景");
    expect(markup).toContain("第 1 年 · 单位：万元");
    expect(markup).toContain("资金来源 · 所得税");
    expect(markup).toContain("资金去向 · 医保实付");
    expect(markup).toContain("资金来源 · 新增捐赠");
    expect(markup).toContain("资金去向 · 转给家庭");
    expect(markup).toContain("2,000 万元");
    expect(markup).toContain("1,000 万元");
  });

  it("缺失字段或整套资金流时显示不可用，不补零", () => {
    const missingField = renderToStaticMarkup(
      <FundingSummary funding={{ baseline: [flow(1, null)], intervention: [flow(1)] }} year={1} />,
    );
    expect(missingField).toContain("不可用");
    expect(missingField).not.toContain("<dd>0 万元</dd>");

    const missingSeries = renderToStaticMarkup(<FundingSummary year={1} />);
    expect(missingSeries).toContain("后端响应未提供年度资金流");
  });
});

it("资金流对照分开读取实付与计提，微小差额不显示成零", () => {
  const policy = flow(1, 1000.001);
  policy.government.medicalActualPayment = 107;
  const funding = { baseline: [flow(1, 1000)], intervention: [policy] };
  const html = renderToStaticMarkup(<FundingSummary year={1} funding={funding} view="effect" />);
  expect(html).toContain("不足0.01 万元");
  expect(html).toContain("医保实付</dt><dd>-13 万元");
  expect(html).toContain("划入医保专项</dt><dd>无差异");
  const one = renderToStaticMarkup(<FundingSummary year={1} funding={funding} view="baseline" />);
  expect(one).toContain("120 万元");
  expect(one).not.toContain("107 万元");
});
