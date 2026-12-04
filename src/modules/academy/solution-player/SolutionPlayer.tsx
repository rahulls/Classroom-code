"use client";

// Solution Player (SOLUTION_PLAYER.md). A 16:9 board where each step of a solution appears as the teacher speaks it.
// Reveal steps (spec section 2), controls (section 3), MathJax (section 6). Changes from the spec: white board, logo
// and subject/type top right, and scribbling in full screen.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import "./player.css";
import { clampIdx, counterText, isCurrent, isRevealed, notesFor } from "./steps";
import { MATHJAX_READY_EVENT } from "./constants";
import { ScribbleBar, ScribbleCanvas, useScribble } from "./Scribble";
import { lightSvg } from "../schema";
import type { Problem } from "./types";

type MathJaxApi = {
  startup?: { promise: Promise<unknown> };
  typesetPromise?: (els?: Element[]) => Promise<void>;
  typesetClear?: (els?: Element[]) => void;
};

function mathJax(): MathJaxApi | undefined {
  return (window as unknown as { MathJax?: MathJaxApi }).MathJax;
}

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

/** The board's markup for one problem: the left column (question, given, diagram) and the right column (header, steps). */
function boardHtml(p: Problem): string {
  const fig = typeof p.fig === "function" ? p.fig() : (p.fig ?? "");
  const steps = p.steps.map((s) => `<div class="it k-${s.k ?? "step"}"><div class="lb">${s.lb}</div><div class="mx">${s.m}</div></div>`).join("");
  const subjectLine = [p.subject, p.type].filter(Boolean).map((x) => esc(x as string)).join(" · ");
  return `<div class="l">
      <div class="brand"><i>RS</i>Rahul Shah Classes</div>
      <div class="tag">${p.tag ?? ""}</div>
      <div class="ttl">${p.title}</div>
      <div class="prob">${p.prob}</div>
      <div class="gf it"><div><b>Given</b>${(p.given ?? []).join(",&ensp;")}</div><div><b>To find</b>${(p.find ?? []).join(",&ensp;")}</div></div>
      ${fig ? `<div class="figbox">${lightSvg(fig)}</div>` : ""}
    </div><div class="rc">
      <div class="rh">
        <div class="sh">Solution</div>
        <div class="rbrand">
          <img class="rlogo" src="/academy/vendor/rs-logo.png" alt="">
          <div><b>Rahul Shah Academy</b>${subjectLine ? `<small>${subjectLine}</small>` : ""}</div>
        </div>
      </div>
      <div class="r">${steps}</div>
    </div>`;
}

/** The full speaking script: read, given, then each step's narration. */
function scriptHtml(p: Problem): string {
  return [
    `<li><b>Read the question:</b> ${p.read}</li>`,
    `<li><b>Given and to find:</b> ${p.gnote}</li>`,
    ...p.steps.map((s) => `<li><b>${s.lb}:</b> ${s.n}</li>`),
  ].join("");
}

/** The problem at position i, falling back to the first. The page always passes at least one. */
function pick(list: Problem[], i: number): Problem {
  const hit = list[i] ?? list[0];
  if (!hit) throw new Error("No problems to play.");
  return hit;
}

export function SolutionPlayer({ problems, initialId }: { problems: Problem[]; initialId?: string }) {
  const start = Math.max(0, problems.findIndex((x) => x.id === initialId));
  const [cur, setCur] = useState(start);
  const [idx, setIdx] = useState(-1);
  const [notesOn, setNotesOn] = useState(true);
  const [mjReady, setMjReady] = useState(false);
  const [copyMsg, setCopyMsg] = useState("");
  const wrapRef = useRef<HTMLDivElement>(null);
  const boardRef = useRef<HTMLDivElement>(null);
  const allRef = useRef<HTMLOListElement>(null);
  const scribble = useScribble(problems[cur]?.id ?? "");

  const p = pick(problems, cur);
  const html = useMemo(() => boardHtml(p), [p]);
  const scripts = useMemo(() => scriptHtml(p), [p]);

  /** Choose a problem and show its question (no steps yet). Keeps the link in the address bar. */
  const choose = useCallback(
    (i: number) => {
      setCur(i);
      setIdx(-1);
      const id = problems[i]?.id;
      if (id && location.hash !== `#${id}`) history.replaceState(null, "", `#${id}`);
    },
    [problems],
  );

  // Open the problem named in the URL hash (#id), now and whenever the hash changes.
  useEffect(() => {
    const fromHash = () => {
      const id = decodeURIComponent(location.hash.slice(1));
      const i = problems.findIndex((x) => x.id === id);
      if (i >= 0) {
        setCur(i);
        setIdx(-1);
      }
    };
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, [problems]);

  // MathJax may already be ready, or become ready after this component mounts. Checks the event and also polls,
  // so a missed event (or a script that loads late) still lets the maths typeset.
  useEffect(() => {
    let timer: number | undefined;
    const ready = () => {
      if (!mathJax()?.typesetPromise) return false;
      setMjReady(true);
      if (timer !== undefined) window.clearInterval(timer);
      return true;
    };
    if (ready()) return;
    window.addEventListener(MATHJAX_READY_EVENT, ready);
    let tries = 0;
    timer = window.setInterval(() => {
      tries += 1;
      if (ready() || tries > 300) window.clearInterval(timer);
    }, 100);
    return () => {
      window.removeEventListener(MATHJAX_READY_EVENT, ready);
      window.clearInterval(timer);
    };
  }, []);

  // Show or hide the board's parts for the current reveal index, and keep the current step in view.
  const applyState = useCallback(() => {
    const board = boardRef.current;
    if (!board) return;
    board.querySelectorAll<HTMLElement>(".it").forEach((el, i) => {
      el.classList.toggle("on", isRevealed(i, idx));
      el.classList.toggle("now", isCurrent(i, idx));
    });
    board.querySelectorAll<SVGGElement>(".fg .f").forEach((g) => {
      g.classList.toggle("on", Number(g.dataset.at) <= idx);
    });
    const col = board.querySelector<HTMLElement>(".r");
    if (!col) return;
    const current = board.querySelectorAll<HTMLElement>(".it")[idx];
    if (current && col.contains(current)) {
      const bottom = current.offsetTop + current.offsetHeight + 12;
      if (bottom > col.scrollTop + col.clientHeight) col.scrollTo({ top: bottom - col.clientHeight, behavior: "smooth" });
    }
    if (idx < 1) col.scrollTo({ top: 0 });
  }, [idx]);

  useEffect(() => {
    applyState();
  }, [applyState, html]);

  // Typeset the board and the script once per problem (not per step), after the new markup is in place.
  useEffect(() => {
    const mj = mathJax();
    const els: Element[] = [boardRef.current, allRef.current].filter((e): e is HTMLDivElement | HTMLOListElement => e !== null);
    if (!mjReady || !mj?.typesetPromise || els.length === 0) return;
    let live = true;
    (async () => {
      await mj.startup?.promise;
      if (!live) return;
      mj.typesetClear?.(els);
      try {
        await mj.typesetPromise?.(els);
      } catch (err) {
        console.error("MathJax:", err);
      }
    })();
    return () => {
      live = false;
    };
  }, [html, scripts, mjReady]);

  const next = useCallback(() => setIdx((i) => clampIdx(i + 1, p)), [p]);
  const back = useCallback(() => setIdx((i) => clampIdx(i - 1, p)), [p]);
  const reset = useCallback(() => setIdx(-1), []);

  const toggleFullScreen = useCallback(() => {
    const el = wrapRef.current;
    if (!el) return;
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
    else void el.requestFullscreen().catch(() => {});
  }, []);

  // Leaving full screen turns drawing off (the strokes stay).
  const { setDrawing } = scribble;
  useEffect(() => {
    const onChange = () => {
      if (!document.fullscreenElement) setDrawing(false);
    };
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, [setDrawing]);

  // Keyboard: arrows, space and page keys move through the steps; R, F and N act on the board. Ignored while a dropdown has focus.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target?.tagName === "SELECT" || e.metaKey || e.ctrlKey || e.altKey) return;
      const k = e.key;
      if (k === "ArrowRight" || k === " " || k === "PageDown" || k === "ArrowDown") {
        e.preventDefault();
        next();
      } else if (k === "ArrowLeft" || k === "PageUp" || k === "ArrowUp") {
        e.preventDefault();
        back();
      } else if (k === "r" || k === "R") {
        reset();
      } else if (k === "f" || k === "F") {
        toggleFullScreen();
      } else if (k === "n" || k === "N") {
        setNotesOn((v) => !v);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [next, back, reset, toggleFullScreen]);

  const copyScript = async () => {
    const text = allRef.current?.innerText ?? "";
    try {
      await navigator.clipboard.writeText(text);
      setCopyMsg("Copied.");
    } catch {
      setCopyMsg("Copy blocked. Select the text above instead.");
    }
  };

  return (
    <div className="sp">
      <div className="band">
        <div className="top">
          <div>
            <h1>
              <span className="mono">RS</span>Solution Player
            </h1>
            <p>Choose a problem, start recording, then press → or Space for each step and explain it in your voice.</p>
          </div>
          <select aria-label="Choose problem" value={cur} onChange={(e) => choose(Number(e.target.value))}>
            {problems.map((x, i) => (
              <option key={x.id} value={i}>
                {`${x.subject ?? (x.tag ?? "").split(" · ")[0]}${x.subject || x.tag ? ": " : ""}${x.title}`}
              </option>
            ))}
          </select>
        </div>

        <div className="wrap" ref={wrapRef}>
          <div className="stage" onClick={() => !scribble.drawing && next()} title="Click for next step">
            <div className="board" ref={boardRef} dangerouslySetInnerHTML={{ __html: html }} />
            <ScribbleCanvas s={scribble} />
          </div>
          <ScribbleBar s={scribble} />
        </div>

        <div className="ctl">
          <button onClick={back} aria-label="Previous step">
            ← Back
          </button>
          <button className="go" onClick={next}>
            Next →
          </button>
          <button onClick={reset}>Start over</button>
          <button onClick={toggleFullScreen}>Full screen</button>
          <button aria-pressed={notesOn} onClick={() => setNotesOn((v) => !v)}>
            {notesOn ? "Hide notes" : "Show notes"}
          </button>
          <span className="cnt">{counterText(p, idx)}</span>
        </div>

        <div className="notes" hidden={!notesOn}>
          <h2>What to say now</h2>
          <p>{notesFor(p, idx)}</p>
        </div>

        <div className="keys">
          <kbd>→</kbd> / <kbd>Space</kbd> / <kbd>PgDn</kbd> next · <kbd>←</kbd> back · <kbd>R</kbd> start over · <kbd>F</kbd> full screen · <kbd>N</kbd> notes. In full screen, use the toolbar to scribble.
        </div>
      </div>

      <div className="band">
        <details className="script">
          <summary>Full speaking script for this problem</summary>
          <ol ref={allRef} dangerouslySetInnerHTML={{ __html: scripts }} />
          <button onClick={copyScript}>Copy script</button> <span className="cmsg">{copyMsg}</span>
        </details>
      </div>
    </div>
  );
}
