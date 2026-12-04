import type { Problem } from "../types";

// The diagram draws the 20 terms as bars (3, 7, 11, … 79), then flips the AP on top so each column pair sums to 82.
function apFigure(): string {
  const B = 180;
  const s = 140 / 82;
  let bars = "";
  let rev = "";
  for (let k = 1; k <= 20; k++) {
    const v = 3 + 4 * (k - 1);
    const x = 20 + (k - 1) * 20;
    const h = v * s;
    const rh = (82 - v) * s;
    bars += `<rect x="${x}" y="${(B - h).toFixed(1)}" width="16" height="${h.toFixed(1)}" rx="2" fill="#9cc9ff"/>`;
    rev += `<rect x="${x + 0.75}" y="${(B - h - rh + 0.75).toFixed(1)}" width="14.5" height="${(rh - 1.5).toFixed(1)}" rx="2" fill="none" stroke="#e3b341" stroke-dasharray="3 2"/>`;
  }
  return `<svg class="fg" viewBox="0 0 440 205" role="img" aria-label="AP shown as bars">
  <g class="f" data-at="-1">${bars}
   <g font-size="10" fill="#f3f5fa" text-anchor="middle"><text x="28" y="171">3</text><text x="48" y="163">7</text><text x="68" y="155">11</text></g>
   <text x="220" y="198" font-size="11" fill="#c9d3e6" text-anchor="middle">20 terms, each 4 more than the last</text></g>
  <g class="f" data-at="1">${rev}<text x="220" y="16" font-size="12" fill="#e3b341" text-anchor="middle">Same AP flipped on top: every column = first + last</text></g>
  <g class="f" data-at="5"><text x="408" y="56" font-size="10" fill="#0f2142" text-anchor="middle" font-weight="600">79</text>
   <text x="220" y="32" font-size="12" fill="#5fd38d" text-anchor="middle">3 + 79 = 82 per column → 2S = 20 × 82 = 1640</text></g>
  </svg>`;
}

export const problem: Problem = {
  id: "maths-ap-sum",
  title: "Sum of the first n terms of an AP",
  tag: "Maths · Class 10 · Arithmetic Progressions",
  subject: "Maths",
  type: "Class 10 Board",
  prob: String.raw`Find the sum of the first 20 terms of the AP: 3, 7, 11, 15, …`,
  read: "Read the question. We need the sum of 20 terms, not the 20th term. Students often confuse the two.",
  given: [String.raw`\(a = 3\)`, String.raw`\(d = 7 - 3 = 4\)`, String.raw`\(n = 20\)`],
  find: [String.raw`\(S_{20}\)`],
  fig: apFigure,
  gnote: "From the series, the first term is 3 and the common difference is 7 minus 3, which is 4.",
  steps: [
    { k: "concept", lb: "Formula", m: String.raw`\[S_n = \frac{n}{2}\big[\,2a + (n-1)d\,\big]\]`, n: "This is the formula for the sum of the first n terms of an AP." },
    { k: "step", lb: "Substitute", m: String.raw`\[S_{20} = \frac{20}{2}\big[\,2(3) + (20-1)(4)\,\big]\]`, n: "Put a equals 3, d equals 4 and n equals 20." },
    { k: "step", lb: "Simplify", m: String.raw`\[S_{20} = 10\,[\,6 + 76\,] = 10\times 82\]`, n: "2 into 3 is 6, and 19 into 4 is 76. Inside the bracket we get 82." },
    { k: "answer", lb: "Answer", m: String.raw`\[S_{20} = 820\]`, n: "So the sum of the first 20 terms is 820." },
    { k: "check", lb: "Quick check", m: String.raw`\[a_{20} = 3 + 19(4) = 79,\quad S = \frac{n}{2}(a + l) = 10(3 + 79) = 820\ \checkmark\]`, n: "Another way: find the last term, then use n by 2 into first plus last. Same answer." },
    { k: "mistake", lb: "Common mistake", m: String.raw`Writing \(n\,d\) instead of \((n-1)\,d\) in the formula.`, n: "Be careful: it is n minus 1, not n." },
    { k: "practice", lb: "Try this yourself", m: String.raw`Find the sum of the first 30 terms of 5, 8, 11, …`, n: "Pause the video and try. Share your answer in the comments." },
  ],
};
