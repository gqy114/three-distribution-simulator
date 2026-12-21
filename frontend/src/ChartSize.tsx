import { useState } from "react";

export function useChartSize(name: string) {
  const key = "classroom.size." + name;
  const [size, setSize] = useState(() => {
    try {
      const value = Number(sessionStorage.getItem(key));
      return [-1, 0, 1, 2].includes(value) ? value : 0;
    } catch { return 0; }
  });
  function update(value: number, button: HTMLButtonElement) {
    const panel = button.closest("article");
    requestAnimationFrame(() => panel?.scrollIntoView({block:"start", inline:"nearest"}));
    setSize(value);
    try { sessionStorage.setItem(key, String(value)); } catch { /* 禁用存储时仍可调整当前图表 */ }
  }
  const buttons = <div className="chart-size segmented" role="group" aria-label={name+"尺寸"}>
    <button type="button" disabled={size===-1} aria-label={"缩小"+name} title="缩小" onClick={e=>update(size-1, e.currentTarget)}>−</button>
    <button type="button" aria-label={"恢复"+name+"默认尺寸"} title="恢复自适应尺寸" onClick={e=>update(0, e.currentTarget)}>
      {["紧凑","自适应","大图","特大"][size+1]}
    </button>
    <button type="button" disabled={size===2} aria-label={"放大"+name} title="放大" onClick={e=>update(size+1, e.currentTarget)}>＋</button>
  </div>;
  return { buttons, size: size || undefined };
}
