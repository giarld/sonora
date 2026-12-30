import { spawnSync } from "node:child_process"
import { existsSync } from "node:fs"

const local = process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python"
const python = existsSync(local) ? local : "python"
const result = spawnSync(python, process.argv.slice(2), { stdio: "inherit" })
if (result.error) throw result.error
process.exitCode = result.status ?? 1
