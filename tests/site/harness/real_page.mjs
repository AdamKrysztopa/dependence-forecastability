// Helpers for driving the built site (outputs/site) with the real engine.
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { repoRoot } from "./server.mjs";

// JSON.parse cannot tell 1.0 from 1, so Python lists the paths of the floats.
const FLOAT_PATHS = `
def floats(tree, path="$"):
    if isinstance(tree, float):
        yield path
    elif isinstance(tree, (dict, list)):
        for key, value in tree.items() if isinstance(tree, dict) else enumerate(tree):
            yield from floats(value, f"{path}.{key}")
`;

// Reads a TableScreenRequest from stdin, or takes the example if stdin is empty. Follows the page's own
// sequence: one screen per input, then one view of all parts.
const NATIVE = `
import json, sys
from forecastability.adapters import browser_bridge as bridge

def payload(reply):
    reply = json.loads(reply)
    assert reply["ok"], reply["error"]
    return reply["payload_json"]

${FLOAT_PATHS}
example = json.loads(payload(bridge.example_table("")))
request = json.loads(sys.stdin.read() or "null") or example["request"]
overrides = json.loads(sys.argv[1])
request = {**request, **overrides}
assert json.loads(payload(bridge.inspect_table(json.dumps(request))))["runnable"]
parts = []
for name in [c["name"] for c in request["columns"] if c["name"] != request["target"]]:
    parts.append(payload(bridge.screen_table(json.dumps({
        **request,
        "columns": [c for c in request["columns"] if c["name"] in (request["target"], name)],
        "availability": {name: request["availability"][name]},
    }))))
view = json.loads(payload(bridge.present_screens("[" + ",".join(parts) + "]")))
print(json.dumps({"example": example, "view": view, "floats": list(floats(view["result"]))}))
`;

/**
 * Screen with native Python, by the same bridge calls that the page makes:
 * { example, view, floats }, where floats holds the path of every float in view.result.
 * request null stands for the built-in example; overrides replace fields of the request.
 */
export async function nativeScreen(request = null, overrides = {}) {
  const run = promisify(execFile)(
    "uv", ["run", "--no-sync", "python", "-c", NATIVE, JSON.stringify(overrides)],
    { cwd: repoRoot, maxBuffer: 1 << 28 },
  );
  run.child.stdin.end(request ? JSON.stringify(request) : "");
  return JSON.parse((await run).stdout);
}

/** Run the page's Python call in `folder`, where it finds its table: { result, floats } of the InputScreenResult. */
export async function replayCall(call, folder) {
  const code = `${call}
import json
${FLOAT_PATHS}
result = json.loads(result.model_dump_json())
print(json.dumps({"result": result, "floats": list(floats(result))}))
`;
  const { stdout } = await promisify(execFile)(
    "uv", ["run", "--no-sync", "--project", repoRoot, "python", "-c", code], { cwd: folder, maxBuffer: 1 << 28 },
  );
  // The call itself prints a report first.
  return JSON.parse(stdout.trimEnd().split("\n").at(-1));
}

/** The example's TableScreenView from native Python. */
export const nativeExampleView = async () => (await nativeScreen()).view;

/** Walk two JSON trees: { numbers, differing: [{ path, a, b }], other: [path] }. Numbers compare bit for bit. */
export function compareTrees(a, b, path = "$", found = { numbers: 0, differing: [], other: [] }) {
  if (typeof a === "number" && typeof b === "number") {
    found.numbers += 1;
    if (!Object.is(a, b)) found.differing.push({ path, a, b });
  } else if (a && b && typeof a === "object" && typeof b === "object" && Array.isArray(a) === Array.isArray(b)) {
    for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
      if (key in a && key in b) compareTrees(a[key], b[key], `${path}.${key}`, found);
      else found.other.push(`${path}.${key}`);
    }
  } else if (a !== b) found.other.push(path);
  return found;
}

/**
 * Open the page with its console, requests and workers recorded.
 * cores: what the browser reports as its processor count, from which the page sizes its worker pool.
 */
export async function openSite(context, origin, { cores = null } = {}) {
  const page = await context.newPage();
  const seen = { console: [], errors: [], failed: [], foreign: [], requests: [], workers: 0 };
  page.on("console", (message) => seen.console.push(`${message.type()}: ${message.text()}`));
  page.on("pageerror", (error) => seen.errors.push(error.message));
  page.on("worker", (worker) => {
    seen.workers += 1;
    // The browser does not report a worker's policy violations to the page's console.
    worker.evaluate(() => self.addEventListener("securitypolicyviolation", (event) =>
      console.error(`policy violation: ${event.violatedDirective} ${event.blockedURI}`))).catch(() => {});
  });
  context.on("requestfailed", (request) => seen.failed.push(`${request.url()} ${request.failure()?.errorText}`));
  context.on("request", (request) => {
    const url = request.url();
    seen.requests.push({ method: request.method(), url, headers: request.headers(), body: request.postData() });
    if (!url.startsWith(`${origin}/`) && !/^(blob|data):/.test(url)) seen.foreign.push(url);
  });
  if (cores) {
    await page.addInitScript((count) => {
      Object.defineProperty(Navigator.prototype, "hardwareConcurrency", { get: () => count });
      Object.defineProperty(Navigator.prototype, "deviceMemory", { get: () => 8 });
    }, cores);
  }
  // What the page asks the engine: { kind, inputs, request, reply } per message; request only for a
  // table, reply (JSON text) only for a view.
  await page.addInitScript(() => {
    const { postMessage } = Worker.prototype;
    window.engineCalls = [];
    Worker.prototype.postMessage = function record(message, ...rest) {
      const { kind, payload } = message;
      const sent = payload ? JSON.parse(payload) : null;
      const settings = kind === "present" ? sent.map((part) => part.settings) : [sent];
      const call = {
        kind, inputs: settings.flatMap((item) => Object.keys(item?.availability ?? {})),
        request: kind === "present" ? null : sent, reply: null,
      };
      window.engineCalls.push(call);
      if (kind === "present") {
        this.addEventListener("message", ({ data }) => { if (data.id === message.id) call.reply = data.reply; });
      }
      return postMessage.call(this, message, ...rest);
    };
  });
  await page.goto(`${origin}/`);
  return { page, seen };
}

export const paste = (page, text) => page.evaluate((value) => {
  const clipboardData = new DataTransfer();
  clipboardData.setData("text/plain", value);
  document.body.dispatchEvent(new ClipboardEvent("paste", { clipboardData, bubbles: true, cancelable: true }));
}, text);

/** Resident memory in MB of the largest renderer process, which is the tab with its workers. */
export async function tabMemory() {
  const { stdout } = await promisify(execFile)("ps", ["-axo", "rss=,command="], { maxBuffer: 1 << 26 });
  const sizes = stdout.split("\n").filter((line) => /playwright/.test(line) && /--type=renderer/.test(line)).map((line) => parseInt(line, 10));
  return Math.round(Math.max(0, ...sizes) / 1024);
}

/** Wait for the end of a run: its view, or an Error with the message on the page. */
export async function finished(page, timeout = 600_000) {
  await page.waitForSelector(".result-footer, #run-error:not([hidden]), #table-error:not([hidden])", { timeout });
  const problem = await page.evaluate(() =>
    ["run-error", "table-error"].map((id) => document.getElementById(id)).find((node) => !node.hidden)?.textContent);
  if (problem) throw new Error(problem);
  return page.evaluate(() => window.__screen.lastView());
}

/** Tab-separated table with decimal commas: date, sales, promo flag, price, traffic. */
export function pastedTable(rows = 240, { emptySales = [], salesRows = rows } = {}) {
  let seed = 7;
  const random = () => {
    seed = (seed * 48271) % 2147483647;
    return seed / 2147483647;
  };
  const comma = (value) => value.toFixed(2).replace(".", ",");
  const lines = ["date\tsales\tpromo\tprice\ttraffic"];
  for (let day = 0; day < rows; day += 1) {
    const promo = random() < 0.2 ? 1 : 0;
    const sales = 100 + 45 * promo + 20 * (random() - 0.5);
    const cell = emptySales.includes(day) || day >= salesRows ? "" : comma(sales);
    const date = new Date(Date.UTC(2024, 0, 1 + day)).toISOString().slice(0, 10);
    lines.push(`${date}\t${cell}\t${promo}\t${comma(9 + 2 * random())}\t${comma(500 + 80 * random())}`);
  }
  return lines.join("\n");
}
