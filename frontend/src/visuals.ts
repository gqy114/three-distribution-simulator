import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";
import { GROUPS } from "./data";
import type { Theme } from "./data";

export const palette = {
  console: {
    background: "#101a2b", grid: "#293952", text: "#b4c3db",
    line: "#e2f2ff", marker: "#ffc36b", ghost: "#a9c1de", tooltip: "#0d1728",
    positive: "#4ade80", negative: "#fb7185",
  },
  projection: {
    background: "#f8fbff", grid: "#d5dfec", text: "#334c6a",
    line: "#172d48", marker: "#8a4b0c", ghost: "#4a637e", tooltip: "#f8fbff",
    positive: "#067647", negative: "#be123c",
  },
};

export function groupColor(index: number, theme: Theme) {
  return theme === "console" ? GROUPS[index].color : GROUPS[index].ink;
}

export function groupStyle(index: number, theme: Theme) {
  return { "--group": groupColor(index, theme) } as CSSProperties;
}

export interface GroupInteraction {
  active: number | null;
  pinned: number | null;
  onHover: (group: number | null) => void;
  onPin: (group: number) => void;
}

export function useReducedMotion() {
  const [reduced, setReduced] = useState(() => matchMedia("(prefers-reduced-motion: reduce)").matches);
  useEffect(() => {
    const query = matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return reduced;
}

export function useCanvas(draw: (context: CanvasRenderingContext2D, width: number, height: number) => void) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const drawRef = useRef(draw);
  const paintRef = useRef<(() => void) | null>(null);

  useLayoutEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const context = element.getContext("2d");
    if (!context) return;

    const paint = () => {
      const { width, height } = element.getBoundingClientRect();
      if (!width || !height) return;
      const scale = Math.min(2, devicePixelRatio || 1);
      const pixelsWide = Math.round(width * scale);
      const pixelsHigh = Math.round(height * scale);
      if (element.width !== pixelsWide) element.width = pixelsWide;
      if (element.height !== pixelsHigh) element.height = pixelsHigh;
      context.setTransform(scale, 0, 0, scale, 0, 0);
      context.clearRect(0, 0, width, height);
      drawRef.current(context, width, height);
    };

    paintRef.current = paint;
    let frame = 0;
    const schedulePaint = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(paint);
    };
    const observer = new ResizeObserver(schedulePaint);
    observer.observe(element);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      paintRef.current = null;
    };
  }, []);

  useLayoutEffect(() => {
    drawRef.current = draw;
    paintRef.current?.();
  }, [draw]);

  return canvas;
}
