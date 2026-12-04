"use client";

// Scribble over the board in full screen: coloured pens, a width choice, an eraser, undo and clear.
// Strokes are stored as fractions of the board size, so they stay in place when the window is resized.
import { useEffect, useReducer, useRef, useState } from "react";

export const PENS = [
  { name: "Black", color: "#111111" },
  { name: "Red", color: "#dc2626" },
  { name: "Blue", color: "#1d4ed8" },
  { name: "Green", color: "#15803d" },
  { name: "Orange", color: "#ea580c" },
];
/** Line widths as thousandths of the board width. */
export const WIDTHS = [4, 8, 14];

type Stroke = { color: string; width: number; erase: boolean; pts: [number, number][] };

export type Scribble = ReturnType<typeof useScribble>;

/** Pen state for one problem. Clears the strokes when resetKey (the problem id) changes. */
export function useScribble(resetKey: string) {
  const [drawing, setDrawing] = useState(false);
  const [pen, setPen] = useState(0);
  const [width, setWidth] = useState(1);
  const [erase, setErase] = useState(false);
  const [, bump] = useReducer((n: number) => n + 1, 0);
  const strokes = useRef<Stroke[]>([]);
  const repaint = useRef<() => void>(() => {});

  useEffect(() => {
    strokes.current = [];
    repaint.current();
    bump();
  }, [resetKey]);

  return {
    drawing,
    setDrawing,
    pen,
    setPen,
    width,
    setWidth,
    erase,
    setErase,
    strokes,
    repaint,
    hasStrokes: () => strokes.current.length > 0,
    changed: bump,
    undo: () => {
      strokes.current.pop();
      repaint.current();
      bump();
    },
    clear: () => {
      strokes.current = [];
      repaint.current();
      bump();
    },
  };
}

function draw(ctx: CanvasRenderingContext2D, st: Stroke, w: number, h: number) {
  if (st.pts.length === 0) return;
  ctx.save();
  ctx.globalCompositeOperation = st.erase ? "destination-out" : "source-over";
  ctx.strokeStyle = st.color;
  ctx.fillStyle = st.color;
  ctx.lineWidth = (st.width * w) / 1000;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  const first = st.pts[0];
  if (!first) return;
  ctx.beginPath();
  ctx.moveTo(first[0] * w, first[1] * h);
  if (st.pts.length === 1) ctx.lineTo(first[0] * w + 0.01, first[1] * h + 0.01);
  for (const [x, y] of st.pts.slice(1)) ctx.lineTo(x * w, y * h);
  ctx.stroke();
  ctx.restore();
}

/** The drawing surface. Put it inside the board's stage, over the board. Only takes pointer input while drawing. */
export function ScribbleCanvas({ s }: { s: Scribble }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const current = useRef<Stroke | null>(null);

  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const paint = () => {
      const r = c.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      c.width = Math.max(1, Math.round(r.width * dpr));
      c.height = Math.max(1, Math.round(r.height * dpr));
      const ctx = c.getContext("2d");
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, r.width, r.height);
      for (const st of s.strokes.current) draw(ctx, st, r.width, r.height);
    };
    s.repaint.current = paint;
    paint();
    const ro = new ResizeObserver(paint);
    ro.observe(c);
    return () => ro.disconnect();
  }, [s.strokes, s.repaint]);

  const point = (e: React.PointerEvent<HTMLCanvasElement>): [number, number] => {
    const r = e.currentTarget.getBoundingClientRect();
    return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height];
  };

  return (
    <canvas
      ref={ref}
      className={`sc-canvas${s.drawing ? " on" : ""}`}
      aria-label="Drawing layer"
      onPointerDown={(e) => {
        if (!s.drawing) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        const st: Stroke = { color: (PENS[s.pen] ?? PENS[0] ?? { color: "#111111" }).color, width: WIDTHS[s.width] ?? 8, erase: s.erase, pts: [point(e)] };
        current.current = st;
        s.strokes.current.push(st);
        s.repaint.current();
      }}
      onPointerMove={(e) => {
        const st = current.current;
        if (!st) return;
        st.pts.push(point(e));
        s.repaint.current();
      }}
      onPointerUp={() => {
        if (!current.current) return;
        current.current = null;
        s.changed();
      }}
      onPointerCancel={() => {
        current.current = null;
      }}
    />
  );
}

/** The pen toolbar. Shown only in full screen (see player.css). */
export function ScribbleBar({ s }: { s: Scribble }) {
  return (
    <div className="sc-bar" role="toolbar" aria-label="Scribble tools">
      <button type="button" aria-pressed={s.drawing} onClick={() => s.setDrawing((v) => !v)}>
        {s.drawing ? "Stop drawing" : "Draw"}
      </button>
      <span className="sc-sep" aria-hidden="true" />
      {PENS.map((p, i) => (
        <button
          key={p.name}
          type="button"
          className="sc-sw"
          aria-label={`${p.name} pen`}
          aria-pressed={!s.erase && s.pen === i}
          style={{ background: p.color }}
          onClick={() => {
            s.setPen(i);
            s.setErase(false);
            s.setDrawing(true);
          }}
        />
      ))}
      <span className="sc-sep" aria-hidden="true" />
      {WIDTHS.map((w, i) => (
        <button key={w} type="button" aria-label={`Line width ${i + 1}`} aria-pressed={s.width === i} onClick={() => s.setWidth(i)}>
          <span className="sc-dot" style={{ width: w + 2, height: w + 2 }} />
        </button>
      ))}
      <span className="sc-sep" aria-hidden="true" />
      <button
        type="button"
        aria-pressed={s.erase}
        onClick={() => {
          s.setErase((v) => !v);
          s.setDrawing(true);
        }}
      >
        Eraser
      </button>
      <button type="button" onClick={s.undo} disabled={!s.hasStrokes()}>
        Undo
      </button>
      <button type="button" onClick={s.clear} disabled={!s.hasStrokes()}>
        Clear
      </button>
    </div>
  );
}
