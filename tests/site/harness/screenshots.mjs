// node harness/screenshots.mjs OUTPUT_DIR
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const output = process.argv[2];
if (!output) throw new Error("usage: node harness/screenshots.mjs OUTPUT_DIR");
const root = fileURLToPath(new URL("../../../", import.meta.url));
const types = {
  ".html": "text/html", ".css": "text/css", ".mjs": "text/javascript",
  ".json": "application/json", ".woff2": "font/woff2",
};
const server = createServer(async (request, response) => {
  const path = normalize(decodeURIComponent(new URL(request.url, "http://x").pathname));
  try {
    const file = join(root, path.endsWith("/") ? `${path}index.html` : path);
    const body = await readFile(file);
    response.writeHead(200, { "content-type": types[extname(file)] ?? "application/octet-stream" });
    response.end(body);
  } catch {
    response.writeHead(404).end();
  }
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const origin = `http://127.0.0.1:${server.address().port}`;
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

    const stub = await open("/site/");
    await stub.shoot("page_empty");
    await stub.click("#example-action");
    await stub.waitForSelector("#table-error:not([hidden])");
    check((await stub.textContent("#table-error")).includes("engine not built yet"), "stub message is shown");

    await context.route("**/site/js/engine.mjs", (route) => route.fulfill({ contentType: "text/javascript", body: mockEngine }));
    const page = await open("/site/");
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
    await page.keyboard.press("Tab");
    await page.locator("#run-action").focus();
    await page.keyboard.press("Enter");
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
server.close();
console.log(problems.length ? problems.join("\n") : "no console errors, no policy violations, no overflow");
process.exitCode = problems.length ? 1 : 0;
