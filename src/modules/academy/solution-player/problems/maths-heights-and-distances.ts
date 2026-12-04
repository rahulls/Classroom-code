import type { Problem } from "../types";

export const problem: Problem = {
  id: "maths-heights-distances",
  title: "Heights and distances: finding a tower's height",
  tag: "Maths · Class 10 · Heights and Distances",
  subject: "Maths",
  type: "Class 10 Board",
  prob: String.raw`From a point on the ground, the angle of elevation of the top of a tower is 30°. After walking 20 m towards the tower, the angle of elevation becomes 60°. Find the height of the tower.`,
  read: "Read the question and picture it: a tower, you standing far away, then walking 20 metres closer. The closer you get, the steeper you look up.",
  given: [String.raw`\(\angle D = 30^\circ\)`, String.raw`\(\angle C = 60^\circ\)`, String.raw`\(DC = 20\ \text{m}\)`],
  find: [String.raw`Height \(AB\)`],
  gnote: "Mark the figure: A is the top, B is the foot of the tower. D is where we start, C is where we stop after walking 20 metres.",
  fig: `<svg class="fg" viewBox="0 0 440 205" role="img" aria-label="Tower with two angles of elevation">
 <defs><marker id="tW" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#c9d3e6"/></marker></defs>
 <g class="f" data-at="4"><polygon points="140,170 350,170 350,49" fill="#9cc9ff" opacity=".16"/></g>
 <g class="f" data-at="3"><polygon points="280,170 350,170 350,49" fill="#e3b341" opacity=".22"/></g>
 <g class="f" data-at="-1" font-size="12">
  <line x1="10" y1="170" x2="430" y2="170" stroke="#ffffff55" stroke-width="1.5"/>
  <rect x="344" y="49" width="12" height="121" rx="1" fill="#c9d3e6" opacity=".85"/>
  <line x1="140" y1="170" x2="350" y2="49" stroke="#f3f5fa" stroke-width="1.5" stroke-dasharray="5 4"/>
  <line x1="280" y1="170" x2="350" y2="49" stroke="#f3f5fa" stroke-width="1.5" stroke-dasharray="5 4"/>
  <path d="M170 170 A30 30 0 0 0 166 155" fill="none" stroke="#9cc9ff" stroke-width="1.5"/>
  <path d="M304 170 A24 24 0 0 0 292 149.2" fill="none" stroke="#9cc9ff" stroke-width="1.5"/>
  <text x="175" y="164" fill="#9cc9ff" font-size="11">30°</text>
  <text x="307" y="161" fill="#9cc9ff" font-size="11">60°</text>
  <path d="M344 160 h-10 v10" fill="none" stroke="#c9d3e6" stroke-width="1.2"/>
  <circle cx="140" cy="170" r="3.5" fill="#e3b341"/><circle cx="280" cy="170" r="3.5" fill="#e3b341"/>
  <g fill="#f3f5fa"><text x="132" y="164" text-anchor="end">D</text><text x="272" y="164" text-anchor="end">C</text><text x="362" y="174">B</text><text x="362" y="54">A</text></g>
  <line x1="144" y1="179" x2="276" y2="179" stroke="#c9d3e6" stroke-width="1.2" marker-start="url(#tW)" marker-end="url(#tW)"/>
  <text x="210" y="194" text-anchor="middle" fill="#9cc9ff">20 m</text>
 </g>
 <g class="f" data-at="2" font-size="13" fill="#e3b341">
  <line x1="284" y1="179" x2="346" y2="179" stroke="#e3b341" stroke-width="1.2"/>
  <text x="308" y="194" text-anchor="middle">x</text>
  <text x="336" y="115" text-anchor="end" font-style="italic">h</text>
 </g>
 <g class="f" data-at="5"><text x="316" y="194" font-size="12" fill="#5fd38d">= 10 m</text></g>
 <g class="f" data-at="6"><text x="364" y="115" font-size="12" fill="#5fd38d" font-weight="600">h = 10√3 m</text></g>
 </svg>`,
  steps: [
    { k: "concept", lb: "Key idea", m: String.raw`Two right triangles share the tower \(AB\). Use \(\tan\theta = \dfrac{\text{opposite}}{\text{adjacent}}\) in each.`, n: "Whenever you see angle of elevation with a height and a distance on the ground, think tan. Here we get two right-angled triangles with the same height." },
    { k: "step", lb: "Name the unknowns", m: String.raw`Let \(AB = h\) and \(CB = x\). Then \(DB = x + 20\).`, n: "We don't know the height or the distance from C to the tower, so call them h and x. The distance from D is x plus 20." },
    { k: "step", lb: "In triangle ABC", m: String.raw`\[\tan 60^\circ = \frac{h}{x} \;\Rightarrow\; h = \sqrt3\,x \qquad (1)\]`, n: "In the smaller triangle, opposite side is h, adjacent is x. Tan 60 is root 3, so h equals root 3 x. Call this equation 1." },
    { k: "step", lb: "In triangle ABD", m: String.raw`\[\tan 30^\circ = \frac{h}{x+20} \;\Rightarrow\; h = \frac{x+20}{\sqrt3} \qquad (2)\]`, n: "In the bigger triangle, the adjacent side is x plus 20. Tan 30 is 1 by root 3. This is equation 2." },
    { k: "step", lb: "Equate (1) and (2)", m: String.raw`\[\sqrt3\,x = \frac{x+20}{\sqrt3} \;\Rightarrow\; 3x = x + 20 \;\Rightarrow\; x = 10\ \text{m}\]`, n: "Both equal h, so put them equal. Multiply both sides by root 3: 3x equals x plus 20, so x is 10 metres." },
    { k: "step", lb: "Find h", m: String.raw`\[h = \sqrt3 \times 10 = 10\sqrt3\ \text{m}\]`, n: "Put x equals 10 back into equation 1." },
    { k: "answer", lb: "Answer", m: String.raw`\[h = 10\sqrt3 \approx 17.32\ \text{m}\]`, n: "So the tower is 10 root 3 metres, about 17.32 metres tall." },
    { k: "check", lb: "Quick check", m: String.raw`\[DB = 30\ \text{m}:\quad \tan 30^\circ = \frac{10\sqrt3}{30} = \frac{1}{\sqrt3}\ \checkmark\]`, n: "Check with the far point: D is 30 metres from the tower. 10 root 3 by 30 is 1 by root 3, which is tan 30. Correct." },
    { k: "mistake", lb: "Common mistake", m: String.raw`Taking \(DB = 20\ \text{m}\). The 20 m is only \(DC\); the full base is \(x + 20\).`, n: "Many students use 20 as the distance from D to the tower. Read carefully: 20 metres is only the distance walked." },
    { k: "practice", lb: "Try this yourself", m: String.raw`Same question with angles \(45^\circ\) and \(60^\circ\) and a 30 m walk. Find the height.`, n: "Pause and try this. Post your answer in the comments." },
  ],
};
