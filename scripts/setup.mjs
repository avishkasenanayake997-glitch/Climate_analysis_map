// Installs everything the project needs, inside this folder only.
import { execSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const backend = path.join(root, "backend");
const win = process.platform === "win32";
const py = path.join(backend, ".venv", win ? "Scripts/python.exe" : "bin/python");
const run = (cmd, cwd) => execSync(cmd, { cwd, stdio: "inherit" });

if (!existsSync(py)) run(`${win ? "python" : "python3"} -m venv .venv`, backend);
run(`"${py}" -m pip install --disable-pip-version-check -q -r requirements.txt`, backend);
run("npm install", path.join(root, "frontend"));
console.log("\nReady. Start the app with: npm run dev");
