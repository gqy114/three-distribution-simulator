// @vitest-environment jsdom
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("正式入口的数据来源", () => {
  it("生产构建没有 loader 时显示数据不可用，不静默回退演示数据", () => {
    vi.stubEnv("DEV", false);
    const markup = renderToStaticMarkup(<App />);

    expect(markup).toContain("数据不可用");
    expect(markup).toContain("当前构建未注入真实后端 loader");
    expect(markup).not.toContain("开发预览 · 演示数据");
    expect(markup).toContain('data-source="unavailable"');
    expect(markup).not.toContain("政策效果总览");
  });

  it("开发模式没有 loader 时明确标记为开发预览", () => {
    vi.stubEnv("DEV", true);
    const markup = renderToStaticMarkup(<App />);

    expect(markup).toContain("开发预览 · 演示数据");
    expect(markup).toContain("演示数据");
  });
});
