// node harness/screenshots.mjs OUTPUT_DIR
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { chromium } from "playwright";
import { repoRoot, serve } from "./server.mjs";

const output = process.argv[2];
if (!output) throw new Error("usage: node harness/screenshots.mjs OUTPUT_DIR");
const server = await serve(repoRoot);
const { origin } = server;
const mockEngine = await readFile(new URL("mock_engine.mjs", import.meta.url), "utf8");
const problems = [];
const check = (condition, text) => { if (!condition) problems.push(text); };

const pasted = [
  "date\tunits sold\tplanned promo\tshelf price\tshop\tconfidence index",
  ...Array.from({ length: 120 }, (_, day) => {
    const date = new Date(Date.UTC(2024, 0, 1 + day)).toISOString().slice(0, 10);
    const index = day === 4 ? "" : (98 + (day % 9) / 10).toFixed(1).replace(".", ",");
    return `${date}\t${120 + ((day * 37) % 50)}\t${day % 7 === 5 ? 1 : 0}\t${(9 + (day % 5) / 4).toFixed(2).replace(".", ",")}\tNorth\t${index}`;
  }),
].join("\n");

const browser = await chromium.launch();
for (const width of [1280, 390]) {
  for (const colorScheme of ["light", "dark"]) {
    const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme, reducedMotion: "reduce" });
    const open = async (path) => {
      const page = await context.newPage();
      const tag = `${path} ${width} ${colorScheme}`;
      page.on("console", (message) => {
        if (["error", "warning"].includes(message.type())) problems.push(`${tag}: ${message.text()}`);
      });
      page.on("pageerror", (error) => problems.push(`${tag}: ${error.message}`));
      page.shoot = async (name) => {
        await page.evaluate(() => document.fonts.ready);
        const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
        check(extra <= 0, `${tag} ${name}: page is ${extra} px too wide`);
        await page.screenshot({ path: join(output, `${name}_${width}_${colorScheme}.png`), fullPage: true });
      };
      await page.goto(origin + path);
      return page;
    };

    const harness = await open("/tests/site/harness/");
    await harness.waitForSelector("body[data-ready]");
    await harness.shoot("harness");

    await context.route("**/site/js/engine.mjs", (route) => route.fulfill({ contentType: "text/javascript", body: mockEngine }));
    const page = await open("/site/");
    await page.shoot("page_empty");
    const paste = (text) => page.evaluate((value) => {
      const clipboardData = new DataTransfer();
      clipboardData.setData("text/plain", value);
      document.body.dispatchEvent(new ClipboardEvent("paste", { clipboardData, bubbles: true, cancelable: true }));
    }, text);

    await paste("sales\tprice\n1,234\t2\n");
    await page.shoot("page_error");

    await paste(pasted);
    await page.getByLabel("When “planned promo” is known").selectOption("known_future");
    await page.getByLabel("When “shelf price” is known").selectOption("forecast_proxy");
    await page.getByLabel("When “confidence index” is known").selectOption("delayed");
    await page.getByLabel("Rows by which “confidence index” is published late").fill("30");
    await page.locator("#horizon").fill("14");
    await page.locator("#advanced summary").click();
    await page.shoot("page_setup");

    await page.click("#example-action");
    await page.waitForSelector("#example-loaded:not([hidden])");
    await page.waitForSelector(".is-pending");
    await page.waitForSelector(".result-footer");
    const same = await page.evaluate(async () => {
      const example = await (await fetch("/tests/site/fixtures/mock_example.json")).json();
      return JSON.stringify(globalThis.mockRequests.at(-1)) === JSON.stringify(example.request);
    });
    check(same, "the example request is sent unchanged");
    await page.shoot("page_example");

    await page.locator("#horizon").fill("10");
    check(await page.locator("#stale-notice").isVisible(), "stale notice after a change");
    await context.close();
  }
}
await browser.close();
await server.close();
console.log(problems.length ? problems.join("\n") : "no console errors, no policy violations, no overflow");
process.exitCode = problems.length ? 1 : 0;
