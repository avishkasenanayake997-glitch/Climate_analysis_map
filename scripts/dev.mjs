// Starts the climate API (4200) and the web page (3200) together.
import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const backend = path.join(root, "backend");
const frontend = path.join(root, "frontend");
const win = process.platform === "win32";
const py = path.join(backend, ".venv", win ? "Scripts/python.exe" : "bin/python");
const next = path.join(frontend, "node_modules/next/dist/bin/next");

if (!existsSync(py) || !existsSync(next)) {
  console.error("Dependencies are missing. Run this first: npm run setup");
  process.exit(1);
}

const children = [
  spawn(py, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "4200"], { cwd: backend, stdio: "inherit" }),
  spawn(process.execPath, [next, "dev", "-p", "3200"], { cwd: frontend, stdio: "inherit" }),
];

let stopping = false;
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  for (const c of children) {
    if (c.exitCode !== null) continue;
    if (win) spawnSync("taskkill", ["/pid", String(c.pid), "/T", "/F"], { stdio: "ignore" });
    else c.kill("SIGTERM");
  }
  process.exit(code);
}
for (const c of children) c.on("exit", (code) => stop(code ?? 0));
process.on("SIGINT", () => stop());
process.on("SIGTERM", () => stop());
