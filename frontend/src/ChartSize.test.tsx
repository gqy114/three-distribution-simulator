// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { useChartSize } from "./ChartSize";

function Panel({name}: {name:string}) {
  const chart = useChartSize(name);
  return <div data-testid={name} data-size={chart.size}>{chart.buttons}</div>;
}

afterEach(() => { cleanup(); sessionStorage.clear(); });

it("三图独立调节，切换视图后保留尺寸，单图可恢复自适应", () => {
  const charts = <><Panel name="趋势"/><Panel name="蛋糕"/><Panel name="人口"/></>;
  const {unmount} = render(charts);
  const button = (name:string) => screen.getByRole("button",{name}) as HTMLButtonElement;
  const size = (name:string) => screen.getByTestId(name).getAttribute("data-size");
  fireEvent.click(button("放大趋势"));
  fireEvent.click(button("放大趋势"));
  fireEvent.click(button("缩小人口"));
  expect(button("放大趋势").disabled).toBe(true);
  expect(button("缩小人口").disabled).toBe(true);
  unmount();
  render(charts);
  expect(size("趋势")).toBe("2");
  expect(size("人口")).toBe("-1");
  expect(size("蛋糕")).toBeNull();
  fireEvent.click(button("恢复趋势默认尺寸"));
  expect(size("趋势")).toBeNull();
  expect(size("人口")).toBe("-1");
});
