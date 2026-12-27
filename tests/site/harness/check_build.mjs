// Stops with instructions unless outputs/site/ was built from the present site/ and src/forecastability/.
// Content is compared, not time stamps: a checkout or a branch switch changes those at will.
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { repoRoot } from "./server.mjs";

const built = join(repoRoot, "outputs/site");

const COMPARE_WHEEL = `
import json, sys, zipfile
from pathlib import Path

site, package = Path(sys.argv[1]), Path(sys.argv[2])
wheel = site / "wheels" / json.loads((site / "build.json").read_text(encoding="utf-8"))["wheel"]
prefix = package.name + "/"
with zipfile.ZipFile(wheel) as archive:
    packed = {n: archive.read(n) for n in archive.namelist() if n.startswith(prefix)}
present = {
    prefix + path.relative_to(package).as_posix(): path.read_bytes()
    for path in package.rglob("*")
    if path.is_file() and "__pycache__" not in path.parts and path.name != ".DS_Store"
}
print("\\n".join(sorted(n for n in packed.keys() | present.keys() if packed.get(n) != present.get(n))))
`;

const python = (...args) => execFileSync("uv", ["run", "--no-sync", "python", ...args], {
  cwd: repoRoot, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"],
});

function stop(reason) {
  console.error(`${reason}\nBuild the page first, from the repository root:\n\n    uv run python scripts/build_site.py\n`);
  process.exit(1);
}

try {
  // The build script knows which files belong in the site; it does not know the package sources.
  python("scripts/build_site.py", "--check");
} catch (error) {
  stop(`outputs/site/ is missing or out of date.\n${error.stderr || error.message}`);
}
const changed = python("-c", COMPARE_WHEEL, built, join(repoRoot, "src/forecastability")).split("\n").filter(Boolean);
if (changed.length) {
  const more = changed.length > 5 ? `\n  and ${changed.length - 5} more` : "";
  stop(`The wheel in outputs/site/ is out of date. Changed since it was built:\n  src/${changed.slice(0, 5).join("\n  src/")}${more}`);
}
