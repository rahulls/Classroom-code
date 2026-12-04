// Cleans a typed problem statement before the teacher confirms it. Typed statements are plain text:
// stray LaTeX delimiters such as \( \) \[ \] (often pasted from elsewhere) are removed, so numbers are not
// read as maths and wrapped in brackets.

export function sanitizeStatement(raw: string): string {
  return raw
    .replace(/\r\n?/g, "\n")
    .replace(/\\{1,2}[()[\]]/g, "") // \( \) \[ \] and their doubled forms
    .replace(/[−–]/g, "-") // minus and en dash used as minus
    .replace(/[ \t]+/g, " ")
    .split("\n")
    .map((line) => line.replace(/ {2,}/g, " ").trim())
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}
