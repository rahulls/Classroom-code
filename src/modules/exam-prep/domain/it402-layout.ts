// IT 402 (Class X Information Technology) question paper layout, from the school sample:
// 50 marks, 2 hours, Section A objective (24 marks, 5 questions), Section B subjective (26 marks, 16 questions, attempt 10).
// Pure functions only, so the tests and the PDF code can both use them.

export const IT402_SUBJECT = "IT";
export const IT402_SECTIONS: { name: string; type: "mcq" | "short" }[] = [
  { name: "A", type: "mcq" },
  { name: "B", type: "short" },
];

export type It402Block = {
  group: string; // printed group label: Q.1 ... Q.17
  section: "A" | "B";
  title: string; // printed instruction line
  first: number; // paper number of the block's first item (1-based, across the whole paper)
  count: number; // items in the block
  take: number; // students answer this many
  perItem: number; // marks per item (or per answered question)
  printedFirst: number; // printed number of the first item (Section B questions are numbered Q.6 ... Q.21)
};

// Section A: each block is one group of 6 items (parts i-vi). Students answer `take` of them.
// Section B: one question per number, so the printed label is printedFirst + (number - first).
export const IT402_BLOCKS: It402Block[] = [
  { group: "Q.1", section: "A", title: "Answer any 4 out of the given 6 questions on Employability Skills:", first: 1, count: 6, take: 4, perItem: 1, printedFirst: 1 },
  { group: "Q.2", section: "A", title: "Answer any 5 out of the given 6 questions on LibreOffice Writer:", first: 7, count: 6, take: 5, perItem: 1, printedFirst: 2 },
  { group: "Q.3", section: "A", title: "Answer any 5 out of the given 6 questions on LibreOffice Calc:", first: 13, count: 6, take: 5, perItem: 1, printedFirst: 3 },
  { group: "Q.4", section: "A", title: "Answer any 5 out of the given 6 questions on LibreOffice Base:", first: 19, count: 6, take: 5, perItem: 1, printedFirst: 4 },
  { group: "Q.5", section: "A", title: "Answer any 5 out of the given 6 questions on Employability Skills:", first: 25, count: 6, take: 5, perItem: 1, printedFirst: 5 },
  { group: "Q.6", section: "B", title: "Answer any 3 out of the given 5 questions on Employability Skills in 20 – 30 words each:", first: 31, count: 5, take: 3, perItem: 2, printedFirst: 6 },
  { group: "Q.11", section: "B", title: "Answer any 4 out of the given 6 questions in 20 – 30 words each:", first: 36, count: 6, take: 4, perItem: 2, printedFirst: 11 },
  { group: "Q.17", section: "B", title: "Answer any 3 out of the given 5 questions in 50 – 80 words each:", first: 42, count: 5, take: 3, perItem: 4, printedFirst: 17 },
];

export const IT402_GENERAL = [
  "Please read the instructions carefully.",
  "This question paper consists of 21 questions in two sections: Section A & Section B.",
  "Section A has objective type questions whereas Section B contains subjective type questions.",
  "Out of the given (5 + 16 =) 21 questions, a candidate has to answer (5 + 10 =) 15 questions in the allotted (maximum) time of 2 hours.",
  "All questions of a particular section must be attempted in the correct order.",
  "Section A: Objective Type Questions (24 marks): (a) This section has 5 questions. (b) There is no negative marking. (c) Do as per the instructions given. (d) Marks allotted are mentioned against each question/part.",
  "Section B: Subjective Type Questions (26 marks): (a) This section has 16 questions. (b) A candidate has to do 10 questions. (c) Do as per the instructions given. (d) Marks allotted are mentioned against each question/part.",
];

export type It402Item = { number: number; marks: number; type: string; text: string; options: string[] };

export const isIt402 = (subject: string) => subject === IT402_SUBJECT;

/** The paper must match the layout exactly: items 1-46 in order, each block's count and marks. Returns the problems (empty when it fits). */
export function it402Problems(items: It402Item[]): string[] {
  const out: string[] = [];
  const byNumber = new Map(items.map((i) => [i.number, i]));
  const expected = IT402_BLOCKS.reduce((a, b) => a + b.count, 0);
  if (items.length !== expected) out.push(`The IT 402 layout needs ${expected} questions (found ${items.length}).`);
  for (const b of IT402_BLOCKS) {
    for (let n = b.first; n < b.first + b.count; n++) {
      const it = byNumber.get(n);
      if (!it) {
        out.push(`Question ${n} is missing (${b.group}).`);
        continue;
      }
      if (it.marks !== b.perItem) out.push(`Question ${n} should be worth ${b.perItem} mark(s), not ${it.marks}.`);
      if (b.section === "A" && it.type !== "mcq") out.push(`Question ${n} must be an objective (MCQ) item.`);
      if (b.section === "B" && it.type === "mcq") out.push(`Question ${n} must be a written question.`);
    }
  }
  return out;
}

const esc = (s: unknown) =>
  String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
const roman = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii"];

const CSS = `
<style>
@page { size: A4; margin: 14mm 14mm 16mm; }
.it402 * { box-sizing: border-box; margin: 0; }
.it402 { font-family: "Times New Roman", Times, serif; font-size: 12pt; color: #000; line-height: 1.38; }
.it402 .header { display: flex; align-items: flex-start; gap: 12px; }
.it402 .titles { flex: 1; text-align: center; font-weight: bold; padding-top: 18px; }
.it402 .titles div { font-size: 13pt; } .it402 .titles .s { font-size: 14pt; }
.it402 .brand { flex: 0 0 214px; border: 1px solid #13213f; border-radius: 6px; padding: 6px 8px; font-family: Arial, sans-serif; font-size: 8.6pt; line-height: 1.5; }
.it402 .brand .top { display: flex; align-items: center; gap: 6px; border-bottom: 1px solid #c9a14a; padding-bottom: 4px; margin-bottom: 3px; }
.it402 .brand img { width: 40px; height: 40px; }
.it402 .brand .bn { font-weight: bold; color: #13213f; font-size: 9.5pt; line-height: 1.15; }
.it402 .brand .bn small { display: block; color: #9a7a2c; font-size: 7.5pt; letter-spacing: 1px; }
.it402 .brand .ln { display: flex; gap: 4px; } .it402 .brand .ln b { white-space: nowrap; }
.it402 .brand .ln span { flex: 1; border-bottom: 1px dotted #555; min-height: 12px; }
.it402 .gradeline { display: flex; justify-content: space-between; font-weight: bold; margin-top: 8px; }
.it402 .center { text-align: center; font-size: 11pt; }
.it402 .timing { margin: 6px 0; text-align: center; font-weight: bold; }
.it402 .gi { border-top: 1px solid #000; margin-top: 8px; padding-top: 4px; }
.it402 .gi h3 { font-size: 12pt; font-weight: bold; text-decoration: underline; }
.it402 .gi ol { padding-left: 24px; } .it402 .gi li { margin: 1.5px 0; text-align: justify; }
.it402 .sec { text-align: center; font-weight: bold; margin: 14px 0 6px; border-top: 1px solid #000; padding-top: 6px; }
.it402 .grp { display: flex; justify-content: space-between; font-weight: bold; margin: 8px 0 4px; }
.it402 .item { display: grid; grid-template-columns: 62px 1fr 34px; margin: 3px 0; page-break-inside: avoid; }
.it402 .item .mk { text-align: center; }
.it402 .opts { display: grid; grid-template-columns: repeat(4, 1fr); margin-top: 2px; font-size: 11.5pt; }
.it402 .opts.two { grid-template-columns: 1fr 1fr; }
.it402 .end { text-align: center; margin-top: 14px; font-weight: bold; }
</style>`;

/** The IT 402 question paper body (question paper mode only). Caller checks it402Problems first. */
export function it402Body(o: { title: string; code: string; klass: number; board: string; items: It402Item[]; tuition: string; logoDataUri?: string }) {
  const byNumber = new Map(o.items.map((i) => [i.number, i]));
  const logo = o.logoDataUri ? `<img src="${o.logoDataUri}" alt="">` : "";
  const field = (k: string, v = "") => `<div class="ln"><b>${k}</b>${v ? `&nbsp;${esc(v)}` : "<span></span>"}</div>`;
  const shown = o.title.replace(/^Information Technology \(402\)\s*[–-]\s*/, "").toUpperCase();
  const header = `<div class="header">
  <div class="titles"><div class="s">INFORMATION TECHNOLOGY (402)</div><div>${esc(shown)}</div><div>Class X</div></div>
  <div class="brand"><div class="top">${logo}<div class="bn">${esc(o.tuition)}<small>WEEKLY TEST SERIES</small></div></div>
    ${field("Date:")}${field("Subject:", "Information Technology (402)")}${field("Class:", `X   Board: ${o.board}`)}${field("Paper:", o.code)}${field("Name:")}${field("Roll No.:")}
  </div></div>`;
  let html = `<div class="it402">${CSS}${header}`;
  html += `<div class="gradeline"><span>GRADE: X</span><span>Maximum Marks: 50</span></div>`;
  html += `<div class="center">Please check that this question paper contains all printed pages.<br>Answers to this paper must be written on the paper provided separately.</div>`;
  html += `<div class="timing">Reading time: 15 minutes &nbsp;&nbsp;|&nbsp;&nbsp; Writing time: 2 hrs</div>`;
  html += `<div class="gi"><h3>General Instructions:</h3><ol>${IT402_GENERAL.map((t) => `<li>${esc(t)}</li>`).join("")}</ol></div>`;

  for (const section of ["A", "B"] as const) {
    html += `<div class="sec">SECTION ${section}: ${section === "A" ? "OBJECTIVE" : "SUBJECTIVE"} TYPE QUESTIONS</div>`;
    for (const b of IT402_BLOCKS.filter((x) => x.section === section)) {
      const heading = section === "A" ? `${b.group} &nbsp;${esc(b.title)}` : esc(b.title);
      html += `<div class="grp"><span>${heading}</span><span>(${b.take} × ${b.perItem} = ${b.take * b.perItem} marks)</span></div>`;
      for (let k = 0; k < b.count; k++) {
        const it = byNumber.get(b.first + k)!;
        const label = section === "A" ? `${roman[k]}.` : `Q.${b.printedFirst + k}`;
        const text = esc(it.text).replace(/\n/g, "<br>");
        const opts =
          it.type === "mcq"
            ? `<div class="opts ${it.text.startsWith("Assertion") || it.options.some((x) => x.length > 22) ? "two" : ""}">${it.options.map((x, i) => `<span>${"abcd"[i]}. ${esc(x)}</span>`).join("")}</div>`
            : "";
        html += `<div class="item"><span>${label}</span><div>${text}${opts}</div><span class="mk">${it.marks}</span></div>`;
      }
    }
  }
  html += `<div class="end">**********</div></div>`;
  return html;
}
