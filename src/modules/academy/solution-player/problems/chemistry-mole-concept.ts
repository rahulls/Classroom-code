import type { Problem } from "../types";

export const problem: Problem = {
  id: "chemistry-mole-concept",
  title: "Mole concept: mass of product formed",
  tag: "Chemistry · Class 11 · Some Basic Concepts",
  subject: "Chemistry",
  type: "Class 11",
  prob: String.raw`How many grams of carbon dioxide are formed when 6 g of carbon burns completely in excess oxygen? (C = 12, O = 16)`,
  read: "Read the question. Note the words 'completely' and 'excess oxygen'. They tell us carbon is fully used up.",
  given: [String.raw`\(m_{\mathrm{C}} = 6\ \text{g}\)`, String.raw`\(\mathrm{C} = 12,\ \mathrm{O} = 16\)`, String.raw`\(\mathrm{O_2}\) in excess`],
  find: [String.raw`Mass of \(\mathrm{CO_2}\)`],
  fig: `<svg class="fg" viewBox="0 0 440 200" role="img" aria-label="Reaction diagram">
 <defs><marker id="cW" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="#c9d3e6"/></marker></defs>
 <g class="f" data-at="2" font-size="14" text-anchor="middle">
  <circle cx="60" cy="85" r="24" fill="#7d879b"/><text x="60" y="90" fill="#fff">C</text>
  <text x="114" y="92" font-size="24" fill="#c9d3e6">+</text>
  <circle cx="160" cy="85" r="18" fill="#d65f5f"/><circle cx="194" cy="85" r="18" fill="#d65f5f"/>
  <text x="160" y="90" fill="#fff">O</text><text x="194" y="90" fill="#fff">O</text>
  <line x1="232" y1="85" x2="272" y2="85" stroke="#c9d3e6" stroke-width="2" marker-end="url(#cW)"/>
  <circle cx="304" cy="85" r="18" fill="#d65f5f"/><circle cx="384" cy="85" r="18" fill="#d65f5f"/><circle cx="344" cy="85" r="24" fill="#7d879b"/>
  <text x="304" y="90" fill="#fff">O</text><text x="344" y="90" fill="#fff">C</text><text x="384" y="90" fill="#fff">O</text>
  <g fill="#e3b341" font-size="12"><text x="60" y="44">1 mol</text><text x="177" y="44">1 mol</text><text x="344" y="44">1 mol</text></g>
 </g>
 <g class="f" data-at="3" font-size="12" text-anchor="middle" fill="#9cc9ff"><text x="60" y="140">6 g ÷ 12</text><text x="60" y="158">= 0.5 mol</text></g>
 <g class="f" data-at="4" font-size="12" text-anchor="middle" fill="#f3f5fa"><text x="344" y="140">0.5 mol</text></g>
 <g class="f" data-at="5" font-size="12" text-anchor="middle" fill="#f3f5fa"><text x="344" y="158">M = 44 g/mol</text></g>
 <g class="f" data-at="6" font-size="13" text-anchor="middle" fill="#5fd38d" font-weight="600"><text x="344" y="182">0.5 × 44 = 22 g</text></g>
 <g class="f" data-at="8" font-size="12" text-anchor="middle" fill="#8fe0b0"><text x="177" y="140">0.5 mol × 32</text><text x="177" y="158">= 16 g used</text></g>
 </svg>`,
  gnote: "Write the given data. Since oxygen is in excess, carbon decides how much product forms.",
  steps: [
    { k: "concept", lb: "Key idea", m: String.raw`A balanced equation compares <b>moles</b>, not grams.`, n: "Remember: always convert grams to moles, use the equation, then convert back to grams." },
    { k: "step", lb: "Balanced equation", m: String.raw`\[\mathrm{C} + \mathrm{O_2} \longrightarrow \mathrm{CO_2}\]`, n: "One mole of carbon gives one mole of carbon dioxide." },
    { k: "step", lb: "Moles of carbon", m: String.raw`\[n_{\mathrm{C}} = \frac{6}{12} = 0.5\ \text{mol}\]`, n: "Moles equals given mass divided by molar mass. 6 by 12 is 0.5 mole." },
    { k: "step", lb: "Moles of CO₂", m: String.raw`\[n_{\mathrm{CO_2}} = n_{\mathrm{C}} = 0.5\ \text{mol}\]`, n: "The ratio is 1 to 1, so we also get 0.5 mole of CO2." },
    { k: "step", lb: "Molar mass of CO₂", m: String.raw`\[M = 12 + 2(16) = 44\ \text{g/mol}\]`, n: "One carbon and two oxygens: 12 plus 32 is 44." },
    { k: "step", lb: "Mass of CO₂", m: String.raw`\[m = 0.5\times 44 = 22\ \text{g}\]`, n: "Moles into molar mass gives us 22 grams." },
    { k: "answer", lb: "Answer", m: String.raw`\[22\ \text{g of } \mathrm{CO_2}\]`, n: "So 22 grams of carbon dioxide is formed." },
    { k: "check", lb: "Quick check", m: String.raw`\[\mathrm{O_2}\text{ used} = 0.5\times32 = 16\ \text{g};\quad 6 + 16 = 22\ \text{g}\ \checkmark\]`, n: "Check with conservation of mass: carbon plus the oxygen used should equal the product. It does." },
    { k: "mistake", lb: "Common mistake", m: String.raw`Assuming 6 g of C gives 6 g of \(\mathrm{CO_2}\). Equations balance moles, not mass.`, n: "Don't compare grams directly. Always go through moles." },
    { k: "practice", lb: "Try this yourself", m: String.raw`How many grams of \(\mathrm{CO_2}\) form from 18 g of carbon?`, n: "Pause and try this. Answer in the comments." },
  ],
};
