import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { FiscalFlow, flowPeak, flowThickness } from "./FiscalFlow";
import type { Row } from "./domain/dynamic";

function row(year:number, fiscal:Row["fiscal"]): Row {
  return {year, fiscal, netWealth:0, groups:[], initialGroups:[]};
}

it("跨情景、跨年度使用同一标尺，排除存量、需求与预算", ()=>{
  const peak = flowPeak([row(1,{tax:100}),row(2,{tax:200})],
    [row(1,{tax:400, budget:500, required:600, governmentClosing:800})]);
  expect(peak).toBe(400);
  expect(flowThickness(100, peak)).toBe(15);
  expect(flowThickness(400, peak)).toBe(30);
  expect(flowThickness(0, peak)).toBe(0);
  expect(flowThickness(null, 0)).toBe(0);
});

it("零年不画箭头，实付为零和数值缺失分别展示", ()=>{
  const render = (r:Row)=>renderToStaticMarkup(<FiscalFlow row={r} title="基准情景" peak={10000}/>);
  expect(render(row(0,null))).toContain("尚未发生年度资金流");
  const html = render(row(1,{medicalAllocation:10000,medicalPayment:0,actual:null}));
  expect(html.match(/class="flow-arrow"/g)).toHaveLength(1);
  expect(html).toContain("医保计提 <b>1</b>");
  expect(html).toContain("医保实付 <b>0</b>");
  expect(html).toContain("低保实付 <b>不可用</b>");
});
