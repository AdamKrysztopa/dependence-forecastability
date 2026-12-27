// uv run python scripts/build_site.py && node harness/drive_site.mjs OUTPUT_DIR
import { join } from "node:path";
import { chromium } from "playwright";
import { compareTrees, finished, nativeExampleView, openSite, paste, pastedTable, tabMemory } from "./real_page.mjs";
import { repoRoot, serve } from "./server.mjs";

const output = process.argv[2];
if (!output) throw new Error("usage: node harness/drive_site.mjs OUTPUT_DIR");
const site = await serve(join(repoRoot, "outputs/site"));
const other = await serve(output);
const browser = await chromium.launch();
const report = (name, value) => console.log(`${name}: ${typeof value === "string" ? value : JSON.stringify(value)}`);
const verdicts = (view) => view.rows.map(({ driver, verdict, reason_text: reason }) => `${driver}=${verdict} (${reason})`);
let exampleView = null;

const shapes = [[1280, "light"], [1280, "dark"], [390, "light"]];
for (const [width, colorScheme] of shapes) {
  const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme });
  const { page, seen } = await openSite(context, site.origin);
  if (!exampleView) report("requests before any interaction that load the engine", site.log.filter(({ url }) => /pyodide|wheels/.test(url)).length);
  const started = performance.now();
  const since = () => ((performance.now() - started) / 1000).toFixed(2);
  await page.click("#example-action");
  report("message", await page.locator("#example-status", { hasText: "MB" }).textContent());
  await page.waitForSelector("#step-verdicts:not([hidden])");
  report(`${width} ${colorScheme} engine ready after, s`, since());
  if (!exampleView) {
    await page.waitForSelector("tr[data-input]");
    await page.locator("#step-verdicts").screenshot({ path: join(output, "example_partial_1280.png") });
  }
  let peak = 0;
  const sampling = setInterval(async () => { peak = Math.max(peak, await tabMemory()); }, 1000);
  const view = await finished(page);
  clearInterval(sampling);
  report("last verdict after, s", since());
  report("workers", seen.workers);
  // A worker sets its handler only once it has loaded, so this finds one that hangs.
  report("workers left after the run", (await Promise.all(page.workers().map((worker) => worker.evaluate(() => typeof self.onmessage === "function")))).filter(Boolean).length);
  report("footer", await page.textContent(".result-footer"));
  const answers = await page.$$eval(".answer-match", (nodes) => nodes.map((node) => node.textContent));
  report("answers", answers);
  report("page is too wide by, px", await page.evaluate(() => document.documentElement.scrollWidth - innerWidth));
  await page.evaluate(() => document.fonts.ready);
  // Let the last row finish fading in.
  await page.waitForTimeout(400);
  await page.screenshot({ path: join(output, `example_${width}_${colorScheme}.png`), fullPage: true });
  if (!exampleView) {
    report("memory while screening, MB", peak);
    for (const seconds of [5, 15]) {
      await page.waitForTimeout(seconds * 1000);
      report(`memory ${seconds} s later, MB`, await tabMemory());
    }
    report("engine calls", (await page.evaluate(() => window.engineCalls)).map(({ kind, inputs }) => `${kind} ${inputs.length}`));
    report("parts always in column order", await page.evaluate(() => {
      const order = window.__screen.lastView().rows.map(({ driver }) => driver);
      return window.engineCalls.filter(({ kind }) => kind === "present")
        .every(({ inputs }) => inputs.join() === order.filter((name) => inputs.includes(name)).join());
    }));
    report("verdicts", verdicts(view));
    for (const text of ["Download the checklist", "Download the result"]) {
      const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: text }).click()]);
      await download.saveAs(join(output, download.suggestedFilename()));
    }
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    await page.getByRole("button", { name: "Copy the Python call" }).click();
    await page.getByText("Python call copied.").waitFor();
    report("copied call matches the view", await page.evaluate(async () => (await navigator.clipboard.readText()) === window.__screen.lastView().python_call));

    await page.click("#run-action");
    await page.waitForSelector(".result-footer", { state: "detached" });
    await finished(page);
    report("second run footer", await page.textContent(".result-footer"));

    await page.click("#run-action");
    await page.waitForSelector("tr[data-input]");
    await page.click("#stop-action");
    // Chromium gives a busy worker about two seconds before it kills it.
    await page.waitForTimeout(4000);
    report("workers alive after Stop", page.workers().length);
    report("status after Stop", await page.textContent("#run-status"));
    await page.click("#run-action");
    const again = await finished(page);
    report("run after Stop differs from the first in", compareTrees(view, again).differing.length);
  } else {
    report("differs from the first context in", compareTrees(exampleView, view).differing.length);
  }
  exampleView ??= view;
  report("seen", seen);
  await context.close();
}

const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
const { page, seen } = await openSite(context, site.origin);
await paste(page, pastedTable());
report("summary", await page.textContent("#table-summary"));
await page.getByLabel("When “promo” is known").selectOption("known_future");
await page.click("#run-action");
const pasted = await finished(page);
report("pasted verdicts", verdicts(pasted));
report("footer", await page.textContent(".result-footer"));
report("workers", seen.workers);
await page.screenshot({ path: join(output, "pasted_1280.png"), fullPage: true });

const refusals = {
  "empty target cells": pastedTable(240, { emptySales: [11, 40] }),
  "inputs longer than the target": pastedTable(240, { salesRows: 200 }),
};
for (const [name, table] of Object.entries(refusals)) {
  await paste(page, table);
  await page.evaluate(() => { window.engineCalls = []; });
  await page.click("#run-action");
  const view = await finished(page);
  report(`refused, ${name}`, { status: view.status, messages: view.check_messages.map(({ text }) => text) });
  report("engine calls", await page.evaluate(() => window.engineCalls.map(({ kind, inputs }) => `${kind} ${inputs.length}`)));
}
// The page pads short columns with empty cells, so only a direct request can have unequal lengths.
report("columns of unequal length, sent directly", await page.evaluate(async () => {
  const { screenTable } = await import("/js/engine.mjs");
  const column = (name, rows) => ({ name, values: Array.from({ length: rows }, (_, row) => (row * 37) % 101) });
  const request = {
    columns: [column("sales", 200), column("promo", 200), column("price", 230)], target: "sales", horizon: 7,
    availability: { promo: { role: "past_only", publication_delay: 0 }, price: { role: "past_only", publication_delay: 0 } },
  };
  try {
    const { status, check_messages: messages } = await screenTable(request);
    return { status, messages };
  } catch (error) {
    return `error: ${error.message}`;
  }
}));
await page.screenshot({ path: join(output, "refused_1280.png"), fullPage: true });
report("seen", seen);
report("runtime downloads from the server", site.log.filter(({ url }) => /asm.wasm|scipy/.test(url)).length);

// Control: the recorder notices a worker that breaks the policy, and the other server is not reached.
other.log.length = 0;
seen.console.length = 0;
seen.failed.length = 0;
report("cross-origin fetch in a blob worker", await page.evaluate((address) => new Promise((resolve) => {
  const code = `setTimeout(() => fetch(${JSON.stringify(address)}).then(() => postMessage("sent"), () => postMessage("blocked")), 1000)`;
  const worker = new Worker(URL.createObjectURL(new Blob([code], { type: "text/javascript" })), { type: "module" });
  worker.onmessage = ({ data }) => resolve(data);
}), `${other.origin}/leak`));
await page.waitForTimeout(500);
report("control seen", { console: seen.console, failed: seen.failed, reached: other.log.length });
await context.close();

// One failed download: one fresh worker takes over. If it always fails, the page must say so and not wait.
for (const [file, failures] of [["pyodide.mjs", 1], ["pyodide.mjs", Infinity], ["pyodide.asm.wasm", Infinity], ["scipy-*.whl", Infinity]]) {
  const broken = await browser.newContext();
  let left = failures;
  await broken.route(`**/pyodide/${file}`, (route) => (left-- > 0 ? route.abort() : route.continue()));
  const { page: failing } = await openSite(broken, site.origin);
  await failing.click("#example-action");
  report(`load failures of ${file}: ${failures}`, await finished(failing).then((view) => `${view.rows.length} verdicts`, (error) => error.message));
  await broken.close();
}

report("requests other than plain GET", site.log.filter(({ method, url }) => method !== "GET" || url.includes("?")));
await browser.close();
await site.close();
await other.close();

const { numbers, differing, other: rest } = compareTrees(exampleView.result, (await nativeExampleView()).result);
report("page against native", { numbers, differing: differing.length, notNumbers: rest, first: differing.slice(0, 10) });
