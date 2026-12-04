import type { Problem } from "../types";

export const problem: Problem = {
  id: "physics-projectile",
  title: "Projectile motion: time, height and range",
  tag: "Physics · Class 11 · JEE Main",
  subject: "Physics",
  type: "JEE Main",
  prob: String.raw`A ball is projected from the ground with a speed of 20 m/s at 30° above the horizontal. Find (a) the time of flight, (b) the maximum height and (c) the horizontal range. Take \(g = 10\ \text{m/s}^2\).`,
  read: "Read the question slowly. Underline the three things asked: time of flight, maximum height and range.",
  given: [String.raw`\(u = 20\ \text{m/s}\)`, String.raw`\(\theta = 30^\circ\)`, String.raw`\(g = 10\ \text{m/s}^2\)`],
  find: [String.raw`\(T,\ H,\ R\)`],
  fig: `<svg class="fg" viewBox="0 0 440 205" role="img" aria-label="Projectile diagram">
 <defs>
  <marker id="aB" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#9cc9ff"/></marker>
  <marker id="aG" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#e3b341"/></marker>
  <marker id="aW" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#c9d3e6"/></marker>
 </defs>
 <g class="f" data-at="-1">
  <line x1="66" y1="160" x2="432" y2="160" stroke="#ffffff55" stroke-width="1.5"/>
  <line x1="90" y1="160" x2="174" y2="111.5" stroke="#9cc9ff" stroke-width="2.5" marker-end="url(#aB)"/>
  <path d="M116 160 A26 26 0 0 0 112.5 147" fill="none" stroke="#9cc9ff" stroke-width="1.5"/>
  <text x="121" y="155" fill="#9cc9ff" font-size="11">θ = 30°</text>
  <text x="182" y="108" fill="#9cc9ff" font-size="13">u = 20 m/s</text>
  <circle cx="90" cy="160" r="5" fill="#e3b341"/>
 </g>
 <g class="f" data-at="2">
  <line x1="176.6" y1="110" x2="176.6" y2="160" stroke="#e3b341" stroke-dasharray="3 3" opacity=".55"/>
  <line x1="90" y1="110" x2="176.6" y2="110" stroke="#e3b341" stroke-dasharray="3 3" opacity=".55"/>
  <line x1="90" y1="160" x2="174" y2="160" stroke="#e3b341" stroke-width="2.5" marker-end="url(#aG)"/>
  <line x1="90" y1="160" x2="90" y2="113" stroke="#e3b341" stroke-width="2.5" marker-end="url(#aG)"/>
  <text x="133" y="177" text-anchor="middle" fill="#e3b341" font-size="12">uₓ = 10√3 m/s</text>
  <text x="82" y="125" text-anchor="end" fill="#e3b341" font-size="12">u<tspan dy="3" font-size="9">y</tspan><tspan dy="-3"> = 10 m/s</tspan></text>
 </g>
 <g class="f" data-at="3">
  <path class="draw" pathLength="1" d="M90 160 Q240 73.4 390 160" fill="none" stroke="#f3f5fa" stroke-width="2"/>
  <circle cx="390" cy="160" r="4" fill="#f3f5fa"/>
  <text x="394" y="150" font-size="12" fill="#f3f5fa">t = 2 s</text>
 </g>
 <g class="f" data-at="4">
  <line x1="240" y1="160" x2="240" y2="120" stroke="#e3b341" stroke-width="1.5" stroke-dasharray="4 3" marker-end="url(#aG)"/>
  <text x="246" y="146" font-size="12" fill="#e3b341">H = 5 m</text>
 </g>
 <g class="f" data-at="5">
  <line x1="92" y1="192" x2="388" y2="192" stroke="#c9d3e6" stroke-width="1.5" marker-start="url(#aW)" marker-end="url(#aW)"/>
  <text x="300" y="185" text-anchor="middle" font-size="12" fill="#c9d3e6">R = 20√3 ≈ 34.6 m</text>
 </g>
 </svg>`,
  gnote: "Write down what is given, with units, and what we have to find. Doing this first avoids half the silly mistakes.",
  steps: [
    { k: "concept", lb: "Key idea", m: String.raw`Horizontal and vertical motions are independent: \(a_x = 0,\ a_y = -g\)`, n: "The key idea: split the motion into two parts. Horizontally there is no force, so speed stays constant. Vertically, gravity slows the ball down and brings it back." },
    { k: "step", lb: "Resolve the velocity", m: String.raw`\[u_x = u\cos\theta = 20\times\tfrac{\sqrt3}{2} = 10\sqrt3\ \text{m/s}\]\[u_y = u\sin\theta = 20\times\tfrac12 = 10\ \text{m/s}\]`, n: "Since the angle is measured from the horizontal, the horizontal part uses cos theta and the vertical part uses sin theta." },
    { k: "step", lb: "Time of flight", m: String.raw`\[T = \frac{2u_y}{g} = \frac{2\times10}{10} = 2\ \text{s}\]`, n: "The ball takes u_y by g, that is 1 second, to go up, and the same time to come down. So the total is 2 seconds." },
    { k: "step", lb: "Maximum height", m: String.raw`\[H = \frac{u_y^2}{2g} = \frac{10^2}{2\times10} = 5\ \text{m}\]`, n: "At the top, the vertical velocity becomes zero. Using v squared equals u squared minus 2gH, we get H equals u_y squared over 2g." },
    { k: "step", lb: "Range", m: String.raw`\[R = u_x\times T = 10\sqrt3\times 2 = 20\sqrt3 \approx 34.6\ \text{m}\]`, n: "Horizontal speed is constant, so range is just horizontal speed into total time." },
    { k: "answer", lb: "Answer", m: String.raw`\[T = 2\ \text{s},\quad H = 5\ \text{m},\quad R = 20\sqrt3 \approx 34.6\ \text{m}\]`, n: "So the final answers: 2 seconds, 5 metres, and 20 root 3, about 34.6 metres." },
    { k: "check", lb: "Quick check", m: String.raw`\[R = \frac{u^2\sin 2\theta}{g} = \frac{400\times\sin 60^\circ}{10} = 20\sqrt3\ \checkmark\]`, n: "Let's verify with the direct range formula. Same answer, so we are confident." },
    { k: "mistake", lb: "Common mistake", m: String.raw`Using \(\cos\theta\) for the vertical part. When \(\theta\) is from the horizontal, vertical goes with \(\sin\theta\).`, n: "Many students mix up sin and cos here. Always check where the angle is measured from." },
    { k: "practice", lb: "Try this yourself", m: String.raw`Find the range when the angle is \(60^\circ\). Why is it the same as for \(30^\circ\)?`, n: "Pause the video and try this one. Write your answer in the comments." },
  ],
};
