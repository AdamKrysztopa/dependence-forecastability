// The built page against native Python, both through the same bridge calls.
import assert from "node:assert/strict";
import { mkdir, rm, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { chromium } from "playwright";
import { compareTrees, finished, nativeScreen, openSite, paste } from "./harness/real_page.mjs";
import { repoRoot, serve } from "./harness/server.mjs";

const REPORT = join(repoRoot, "outputs/site-tests/parity.json");
const PLATFORM = `${process.platform}-${process.arch}`;
// Bit-identical results are a release gate on Apple silicon; elsewhere the repository's tolerance holds.
const TOLERANCE = PLATFORM === "darwin-arm64" ? 0 : 1e-6;

const report = { platform: PLATFORM, compared_floats: 0, differing_floats: 0, max_abs_diff: 0, decisions_equal: true };
let site;
let browser;

before(async () => {
  await rm(REPORT, { force: true });
  site = await serve(join(repoRoot, "outputs/site"));
  browser = await chromium.launch();
});

after(async () => {
  await browser?.close();
  await site?.close();
  if (!report.compared_floats) return;
  await mkdir(join(repoRoot, "outputs/site-tests"), { recursive: true });
  await writeFile(REPORT, `${JSON.stringify(report, null, 2)}\n`);
});

/** Verdicts, reasons, lags and codes are all outside `floats`, so every such value must be equal. */
function compare(result, native) {
  const floats = new Set(native.floats);
  const { differing, other } = compareTrees(result, native.view.result);
  const numbers = differing.filter(({ path }) => floats.has(path));
  // A float on one side only, such as a number against null, is a changed answer too.
  const decisions = [...other, ...differing.map(({ path }) => path).filter((path) => !floats.has(path))];
  const largest = Math.max(0, ...numbers.map(({ a, b }) => Math.abs(a - b)));

  report.compared_floats += floats.size;
  report.differing_floats += numbers.length;
  report.max_abs_diff = Math.max(report.max_abs_diff, largest);
  report.decisions_equal &&= decisions.length === 0;

  assert.ok(floats.size > 0, "nothing was compared");
  assert.deepEqual(decisions, [], "verdicts, reasons, lags or codes differ");
  const worst = numbers.filter(({ a, b }) => TOLERANCE === 0 || Math.abs(a - b) > TOLERANCE);
  assert.deepEqual(worst.slice(0, 10), [], `${worst.length} of ${floats.size} floats differ by more than ${TOLERANCE}`);
}

/** Click the example on a page whose browser reports `cores` processors. */
async function pageExample(cores) {
  const context = await browser.newContext();
  const { page, seen } = await openSite(context, site.origin, { cores });
  await page.click("#example-action");
  const view = await finished(page);
  return { page, view, workers: seen.workers };
}

const sentRequest = (page) => page.evaluate(() => window.engineCalls.findLast(({ kind }) => kind === "inspect").request);

async function rerun(page) {
  await page.click("#run-action");
  await page.waitForSelector(".result-footer", { state: "detached" });
  return finished(page);
}

const once = (make) => {
  let made;
  return () => (made ??= make());
};
const nativeExample = once(() => nativeScreen());
const pooledExample = once(() => pageExample(4));

test("example matches native on one worker", async () => {
  const [{ page, view, workers }, native] = await Promise.all([pageExample(2), nativeExample()]);
  assert.equal(workers, 1);
  assert.deepEqual(await sentRequest(page), native.example.request);
  compare(view.result, native);
  await page.context().close();
});

test("example matches native on the worker pool", async () => {
  const [{ page, view, workers }, native] = await Promise.all([pooledExample(), nativeExample()]);
  assert.equal(workers, 3);
  assert.deepEqual(await sentRequest(page), native.example.request);
  compare(view.result, native);
});

test("example matches native with trend removal on and off", async () => {
  // The run with removal on is the one that the test above compares.
  const { page, view: on } = await pooledExample();
  assert.equal(on.result.settings.trend_removal, "trailing_mean");
  assert.notEqual(on.result.screen.trend_removal, null);

  await page.uncheck("#trend");
  const [off, native] = await Promise.all([rerun(page), nativeScreen(null, { trend_removal: "none" })]);
  assert.equal(off.result.settings.trend_removal, "none");
  assert.equal(off.result.screen.trend_removal, null);
  compare(off.result, native);
  await page.context().close();
});

/** Whole-number sales with a promotion flag. */
function tiedTable(rows = 200) {
  let seed = 11;
  const random = () => {
    seed = (seed * 48271) % 2147483647;
    return seed / 2147483647;
  };
  const lines = ["units\tpromo\tprice"];
  for (let row = 0; row < rows; row += 1) {
    const promo = random() < 0.25 ? 1 : 0;
    lines.push(`${3 + Math.floor(7 * random()) + 4 * promo}\t${promo}\t${(4 + 2 * random()).toFixed(2)}`);
  }
  return lines.join("\n");
}

test("tied target matches native", async () => {
  const context = await browser.newContext();
  const { page } = await openSite(context, site.origin);
  await paste(page, tiedTable());
  await page.getByLabel("When “promo” is known").selectOption("known_future");
  await page.click("#run-action");
  const trendOn = await finished(page);
  const requestOn = await sentRequest(page);
  await page.uncheck("#trend");
  const trendOff = await rerun(page);
  const requestOff = await sentRequest(page);
  assert.deepEqual([requestOn.trend_removal, requestOff.trend_removal], ["trailing_mean", "none"]);
  for (const [view, request] of [[trendOn, requestOn], [trendOff, requestOff]]) {
    assert.ok(view.result.screen.tie_break?.n_repeated > 0, "the tie-break did not run");
    compare(view.result, await nativeScreen(request));
  }
  await context.close();
});
