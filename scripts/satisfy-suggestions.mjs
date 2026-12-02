// Rahul's suggestions for Satisfying-video scenes (sent from /satisfy/ideas).
//
//   node scripts/satisfy-suggestions.mjs                      list the open ones
//   node scripts/satisfy-suggestions.mjs all                  list every suggestion
//   node scripts/satisfy-suggestions.mjs apply <id> "<what changed>"
//   node scripts/satisfy-suggestions.mjs decline <id> "<why not>"
//
// "apply" puts a ✓ mark on the scene's card (with the reply) until Rahul reviews it again.
// Make a fresh preview of the scene after changing it, so he sees the change.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const home = process.env.SATISFY_HOME || path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local"), "RSC Classroom", "satisfy");
const file = path.join(home, "scene-suggestions.json");
const read = () => (fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, "utf8")) : []);
const write = (all) => {
  const tmp = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(all, null, 1), "utf8");
  fs.renameSync(tmp, file);
};

const [cmd = "list", id, ...rest] = process.argv.slice(2);
const all = read();

if (cmd === "list" || cmd === "all") {
  const list = cmd === "all" ? all : all.filter((s) => s.status === "open");
  if (!list.length) console.log(cmd === "all" ? "No suggestions yet." : "No open suggestions.");
  for (const s of list) console.log(`${s.id}  ${s.status.padEnd(8)} ${s.type.padEnd(16)} ${s.at.slice(0, 16)}  "${s.text}"${s.reply ? `  -> ${s.reply}` : ""}`);
} else if (cmd === "apply" || cmd === "decline") {
  const s = all.find((x) => x.id === id);
  const reply = rest.join(" ").trim();
  if (!s) throw new Error(`No suggestion ${id}`);
  if (!reply) throw new Error("Give a short reply: what changed (or why not).");
  Object.assign(s, { status: cmd === "apply" ? "applied" : "declined", reply, doneAt: new Date().toISOString(), seenAt: undefined });
  write(all);
  console.log(`${cmd === "apply" ? "✓ applied" : "declined"}: ${s.type} "${s.text}"`);
} else {
  console.log("Usage: list | all | apply <id> <reply> | decline <id> <reply>");
}
