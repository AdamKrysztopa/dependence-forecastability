// Stops with instructions unless outputs/site/ was built from the present site/ and src/forecastability/.
// Content is compared, not time stamps: a checkout or a branch switch changes those at will.
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { repoRoot } from "./server.mjs";

const source = join(repoRoot, "site");
const built = join(repoRoot, "outputs/site");

const COMPARE_WHEEL = `
import sys, zipfile
from pathlib import Path

wheel, package = Path(sys.argv[1]), Path(sys.argv[2])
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

function stop(reason) {
  console.error(`${reason}\nBuild the page first, from the repository root:\n\n    uv run python scripts/build_site.py\n`);
  process.exit(1);
}

if (!existsSync(join(built, "build.json"))) stop("outputs/site/ is missing or incomplete.");

const changed = readdirSync(source, { recursive: true })
  .filter((name) => !name.split("/").some((part) => part.startsWith(".")) && statSync(join(source, name)).isFile())
  .filter((name) => !existsSync(join(built, name)) || !readFileSync(join(source, name)).equals(readFileSync(join(built, name))))
  .map((name) => `site/${name}`);

const { wheel } = JSON.parse(readFileSync(join(built, "build.json"), "utf8"));
changed.push(...execFileSync(
  "uv", ["run", "--no-sync", "python", "-c", COMPARE_WHEEL, join(built, "wheels", wheel), join(repoRoot, "src/forecastability")],
  { cwd: repoRoot, encoding: "utf8" },
).split("\n").filter(Boolean).map((name) => `src/${name}`));

if (changed.length) {
  const more = changed.length > 5 ? `\n  and ${changed.length - 5} more` : "";
  stop(`outputs/site/ is out of date. Changed since it was built:\n  ${changed.slice(0, 5).join("\n  ")}${more}`);
}
