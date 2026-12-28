// The built page in real browsers: the example, the options, privacy, keyboard and layout.
import assert from "node:assert/strict";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { cpus, loadavg, tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";
import { chromium, firefox, webkit } from "playwright";
import { fill, strings } from "./harness/built_strings.mjs";
import { finished, openSite, paste, pastedTable } from "./harness/real_page.mjs";
import { repoRoot, serve } from "./harness/server.mjs";

const RUNS = 3;
const BROWSERS = { chromium, firefox, webkit };
// The table in docs/how-to/screen_candidate_drivers.md.
const DOCUMENTED = {
  service_visits_booked: "use",
  pollen_index: "use_with_caution",
  units_commissioned: "use",
  filters_invoiced: "exclude",
  catalogue_views: "borderline",
  support_tickets: "exclude",
  newsletter_signups: "exclude",
};

let site;
const servers = [];
const browsers = new Map();
const launched = async (name) => {
  if (!browsers.has(name)) browsers.set(name, await BROWSERS[name].launch());
  return browsers.get(name);
};

before(async () => {
  site = await serve(join(repoRoot, "outputs/site"));
  servers.push(site);
});
after(async () => {
  for (const browser of browsers.values()) await browser.close();
  for (const server of servers) await server.close();
});

async function open(options = {}, name = "chromium") {
  const context = await (await launched(name)).newContext(options);
  return { context, ...(await openSite(context, site.origin, options)) };
}

/** A cold run: a new context starts with an empty cache. */
async function timedExample(cores) {
  const opened = await open({ cores });
  const { page, seen } = opened;
  const started = performance.now();
  const seconds = () => Number(((performance.now() - started) / 1000).toFixed(2));
  await page.click("#example-action");
  // The page opens step 3 when the first worker has answered.
  await page.waitForSelector("#step-verdicts:not([hidden])", { timeout: 600_000 });
  const engineStart = seconds();
  const view = await finished(page);
  return { ...opened, view, engineStart, lastVerdict: seconds(), workers: seen.workers };
}

let firstExample = null;
/** The finished example on the page; the first timed run, so that it is not repeated. */
const finishedExample = () => (firstExample ??= timedExample());

const calls = (page, kind) => page.evaluate(
  (wanted) => window.engineCalls.filter((call) => call.kind === wanted).map(({ request }) => request), kind,
);
const availability = (page, name) => page.getByLabel(fill(strings.availabilityLabel, { name }), { exact: true });
const delayOf = (page, name) => page.getByLabel(fill(strings.delayLabel, { name }), { exact: true });
const overflow = (page) => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);

/** Wait until the page has let go of its extra workers, then return those that are left. */
async function workersLeft(page) {
  for (let waited = 0; page.workers().length > 1 && waited < 30_000; waited += 50) await delay(50);
  return page.workers();
}

test("example shows the seven expected verdicts", async () => {
  const { page, seen, view } = await finishedExample();
  const drivers = await page.evaluate(async () => (await (await import("/js/engine.mjs")).exampleTable()).drivers);
  assert.deepEqual(Object.fromEntries(view.rows.map(({ driver, verdict }) => [driver, verdict])), DOCUMENTED);
  assert.deepEqual(Object.fromEntries(drivers.map(({ name, expected_verdict: verdict }) => [name, verdict])), DOCUMENTED);
  const shown = await page.$$eval(".verdicts tr[data-input]", (nodes) => nodes.map((row) => [
    row.dataset.input, row.querySelector(".cell-verdict .chip").className, row.querySelector(".cell-verdict .chip").textContent,
    row.querySelector(".cell-reason p").textContent, row.querySelector(".cell-answer span").textContent,
    row.querySelector(".answer-match").textContent,
  ]));
  assert.deepEqual(shown, view.rows.map((row, index) => [
    row.driver, `chip verdict-${DOCUMENTED[row.driver]}`, row.verdict_label, row.reason_text,
    drivers[index].expected_verdict_label, strings.answerAgrees,
  ]));
  assert.deepEqual(seen.errors, []);
  assert.deepEqual(seen.console.filter((line) => /^(error|warning)/.test(line)), []);
});

test("the share of the signal left never contradicts the 10% and 30% limits", async () => {
  const { page, view } = await finishedExample();
  const expected = [
    [0.296, "29.6%"], [0.2996, "29.9%"], [0.29999, "29.9%"], [0.3, "30%"], [0.304, "30%"], [0.294, "29%"],
    [0.096, "9.6%"], [0.0996, "9.9%"], [0.1, "10%"], [0.104, "10%"], [0.094, "9%"],
    [0, "0%"], [0.5, "50%"], [1.024, "102%"],
  ];
  const shown = await page.evaluate(async ({ view, term, shares }) => {
    const { renderResult } = await import("/js/view.mjs");
    return shares.map((share) => {
      const changed = structuredClone(view);
      Object.assign(changed.result.screen.rows[0], { retention: share, retention_lag: 7 });
      const container = document.createElement("div");
      renderResult(container, changed);
      const facts = container.querySelector(`tr[data-input="${changed.result.screen.rows[0].driver}"] dl`);
      return [...facts.querySelectorAll("dt")].find((node) => node.textContent === term).nextSibling.textContent;
    });
  }, { view, term: strings.detailsRetention, shares: expected.map(([share]) => share) });
  assert.deepEqual(shown, expected.map(([, share]) => fill(strings.detailsRetentionValue, { share, lag: 7 })));
});

test("example carries the demonstration note", async () => {
  const { page } = await finishedExample();
  assert.ok(await page.locator("#result").getByText(strings.exampleNote, { exact: true }).isVisible());
  assert.ok(await page.locator("#example-loaded").getByText(strings.exampleLoaded, { exact: true }).isVisible());
});

test("verdict chips have text labels", async () => {
  const { page, view } = await finishedExample();
  const chips = await page.$$eval(".chip", (nodes) => nodes.map((chip) => {
    const label = chip.querySelector("span");
    const { width, height } = label.getBoundingClientRect();
    return {
      text: label.textContent, shown: width > 10 && height > 8 && getComputedStyle(label).visibility === "visible",
      iconHidden: chip.querySelector("svg").getAttribute("aria-hidden") === "true",
    };
  }));
  // One chip in the verdict table and one in the comparison for each input.
  const labels = view.rows.map(({ verdict_label: label }) => label);
  assert.ok(labels.every((label) => label.trim()));
  assert.equal(new Set(labels).size, new Set(Object.values(DOCUMENTED)).size, "two verdicts share a label");
  assert.deepEqual(chips.map(({ text }) => text).sort(), [...labels, ...labels].sort());
  assert.ok(chips.every(({ shown, iconHidden }) => shown && iconHidden), JSON.stringify(chips));
  for (const { driver, verdict_label: name } of view.rows) {
    const cell = page.getByRole("row", { name: driver }).getByRole("cell", { name, exact: true });
    assert.ok(await cell.count() > 0, `the verdict for ${driver} is not in the accessible table`);
  }
});

test("the comparison shows the reason next to each verdict", async () => {
  const { page, view } = await finishedExample();
  const size = page.viewportSize();
  const expected = Object.fromEntries(view.rows.map(({ driver, reason_text: reason }) => [driver, reason]));
  const read = () => page.$$eval(".comparison li", (rows) => rows.map((row) => {
    const reason = row.querySelector(".compare-reason");
    const box = (node) => node.getBoundingClientRect().toJSON();
    return {
      name: row.querySelector(".compare-name").textContent, text: reason?.textContent,
      visible: reason?.checkVisibility() ?? false, reason: reason && box(reason),
      chip: box(row.querySelector(".chip")), chart: box(row.querySelector(".compare-chart")),
      scrollWidth: reason?.scrollWidth, clientWidth: reason?.clientWidth,
      scrollHeight: reason?.scrollHeight, clientHeight: reason?.clientHeight,
    };
  }));
  const beside = ({ reason, chip }) =>
    reason.left >= chip.right - 1 && reason.top < chip.bottom - 1 && reason.bottom > chip.top + 1;
  const below = ({ reason, chip }) => reason.top >= chip.bottom - 1;
  const chipBesideBar = ({ chart, chip }) => chip.left >= chart.right - 1;
  const chipBelowBar = ({ chart, chip }) => chip.top >= chart.bottom - 1;
  const reasonNotCutOff = ({ scrollWidth, clientWidth, scrollHeight, clientHeight }) =>
    scrollWidth <= clientWidth + 1 && scrollHeight <= clientHeight + 1;
  const layouts = [
    [size, [beside, chipBesideBar]],
    [{ width: 900, height: 844 }, [below, chipBesideBar]],
    [{ width: 600, height: 844 }, [below, chipBelowBar]],
    [{ width: 390, height: 844 }, [below, chipBelowBar]],
  ];
  assert.ok(await page.locator("#result").getByText(strings.compareHelp, { exact: true }).isVisible());
  try {
    for (const [viewport, arrangement] of layouts) {
      await page.setViewportSize(viewport);
      const rows = await read();
      const at = `${viewport.width} px`;
      assert.equal(rows.length, view.rows.length, at);
      assert.deepEqual(Object.fromEntries(rows.map(({ name, text }) => [name, text])), expected, at);
      for (const row of rows) {
        const state = `${at}: ${JSON.stringify(row)}`;
        assert.ok(row.visible && row.reason.width > 0 && row.reason.height > 0, state);
        for (const holds of [reasonNotCutOff, ...arrangement]) assert.ok(holds(row), `${holds.name}, ${state}`);
      }
      assert.ok(await overflow(page) <= 0, `${at}: ${await overflow(page)} px too wide`);
    }
  } finally {
    await page.setViewportSize(size);
  }
});

test("the engine joins the results, not the page", async () => {
  const { page, view } = await finishedExample();
  const order = (await calls(page, "inspect"))[0].columns
    .map(({ name }) => name).filter((name) => name !== view.result.settings.target);
  assert.deepEqual(order, Object.keys(DOCUMENTED));
  const presented = await page.evaluate(() => window.engineCalls.filter(({ kind }) => kind === "present"));
  for (const { inputs } of presented) assert.deepEqual(inputs, order.filter((name) => inputs.includes(name)));
  const complete = presented.filter(({ inputs }) => inputs.length === order.length);
  assert.equal(complete.length, 1);
  const { ok, payload_json: answer } = JSON.parse(complete[0].reply);
  assert.ok(ok);
  assert.deepEqual(view, JSON.parse(answer));
});

test("one worker is left after a run", async () => {
  const { page, seen } = await finishedExample();
  assert.ok(seen.workers > 1, "the pool did not start");
  const left = await workersLeft(page);
  assert.equal(left.length, 1);
  assert.equal(await left[0].evaluate(() => typeof self.onmessage), "function", "the worker left is not loaded");
});

test("a stopped run can be repeated", async () => {
  const { page, context } = await open({ cores: 4 });
  await page.click("#example-action");
  await page.waitForSelector("tr[data-input]", { timeout: 600_000 });
  const stopped = page.workers();
  assert.equal(stopped.length, 3);
  const ended = Promise.all(stopped.map((worker) => new Promise((resolve) => { worker.once("close", resolve); })));
  await page.click("#stop-action");
  const state = () => page.evaluate(() => ({
    rows: document.querySelectorAll("tr[data-input]").length, pending: document.querySelectorAll("tr.is-pending").length,
    footer: document.querySelectorAll(".result-footer").length, status: document.getElementById("run-status").textContent,
    html: document.getElementById("result").innerHTML, view: window.__screen.lastView(),
  }));
  const atStop = await state();
  assert.ok(atStop.rows > 0 && atStop.rows < 7, `${atStop.rows} verdicts at the time of the stop`);
  assert.equal(atStop.pending, 7 - atStop.rows);
  assert.deepEqual([atStop.footer, atStop.status, atStop.view], [0, strings.progressStopped, null]);
  await ended;
  assert.deepEqual(await state(), atStop, "the stopped run still changed the page");

  // Every state of the results from the click on, read whenever the page changes them.
  await page.evaluate(() => {
    const result = document.getElementById("result");
    window.states = [];
    const read = () => window.states.push([
      result.querySelectorAll("tr[data-input]").length, result.querySelectorAll(".result-footer").length,
    ]);
    new MutationObserver(read).observe(result, { childList: true });
  });
  await page.click("#run-action");
  await page.waitForSelector(".result-footer", { timeout: 600_000 });
  const view = await finished(page);
  const states = await page.evaluate(() => window.states);
  assert.deepEqual(states[0], [0, 0], "verdicts of the stopped run stayed on the page");
  assert.deepEqual(states.at(-1), [7, 1]);
  for (const [index, [rows, footer]] of states.entries()) {
    assert.ok(rows >= (states[index - 1]?.[0] ?? 0), `verdicts disappeared: ${JSON.stringify(states)}`);
    assert.ok(!footer || rows === 7, `finished too early: ${JSON.stringify(states)}`);
  }
  assert.deepEqual(view, (await finishedExample()).view);
  assert.equal((await workersLeft(page)).length, 1);
  await context.close();
});

test("one failed download does not end the run", async (t) => {
  for (const file of ["pyodide.mjs", "pyodide.asm.wasm", "scipy-*.whl"]) {
    await t.test(file, async () => {
      const context = await (await launched("chromium")).newContext();
      let failed = 0;
      await context.route(`**/pyodide/${file}`, (route) => {
        if (failed) return route.continue();
        failed += 1;
        return route.abort();
      });
      const { page } = await openSite(context, site.origin);
      await paste(page, pastedTable());
      await page.click("#run-action");
      const view = await finished(page);
      assert.equal(failed, 1, "no download was made to fail");
      assert.deepEqual(view.rows.map(({ driver }) => driver), ["promo", "price", "traffic"]);
      assert.equal(await page.locator(".verdicts tr[data-input] .chip").count(), 3);
      assert.equal((await workersLeft(page)).length, 1);
      await context.close();
    });
  }
});

test("availability options reach the request", async () => {
  const { page, context } = await open();
  const names = ["advance", "forecast", "past", "late", "unused"];
  const table = pastedTable().split("\n").map((line, row) => {
    const [date, sales, promo, price, traffic] = line.split("\t");
    const cells = row ? [promo, price, traffic, price.replace("9,", "8,"), traffic.replace("5", "6")] : names;
    return [date, sales, ...cells].join("\t");
  }).join("\n");
  await paste(page, table);
  await page.click("#run-action");
  await finished(page);
  const [before] = await calls(page, "inspect");
  const past = { role: "past_only", publication_delay: 0 };
  assert.deepEqual(before.availability, Object.fromEntries(names.map((name) => [name, past])));

  await page.evaluate(() => { window.engineCalls = []; });
  const choose = (name, option) => availability(page, name).selectOption({ label: strings.availabilityOptions[option] });
  const noteAfter = async (option) => {
    await choose("forecast", option);
    return page.locator("#ruler").getByRole("status").textContent();
  };
  assert.deepEqual([await noteAfter("forecast_proxy"), await noteAfter("past_only")], [strings.forecastOnlyNote, ""]);
  await choose("advance", "known_future");
  await choose("forecast", "forecast_proxy");
  await choose("past", "past_only");
  await choose("late", "delayed");
  await delayOf(page, "late").fill("4");
  await choose("unused", "skip");
  await page.click("#run-action");
  await page.waitForSelector(".result-footer", { state: "detached" });
  const view = await finished(page);

  const expected = {
    advance: { role: "known_future", publication_delay: 0 },
    forecast: { role: "forecast_proxy", publication_delay: 0 },
    past,
    late: { role: "delayed", publication_delay: 4 },
  };
  const [request] = await calls(page, "inspect");
  assert.deepEqual(request.availability, expected);
  assert.deepEqual(request.columns.map(({ name }) => name), ["sales", "advance", "forecast", "past", "late"]);
  const screened = Object.assign({}, ...(await calls(page, "screen")).map(({ availability }) => availability));
  assert.deepEqual(screened, expected);
  assert.deepEqual(view.result.settings.availability, expected);
  await context.close();
});

test("dropped csv reaches the preview", async () => {
  const { page, context } = await open();
  await page.evaluate(() => {
    const dataTransfer = new DataTransfer();
    dataTransfer.items.add(new File(["date;sales;price\n2024-01-01;10,5;3\n2024-01-02;11;4,25\n"], "sales.csv", { type: "text/csv" }));
    const fire = (type) => document.body.dispatchEvent(new DragEvent(type, { dataTransfer, bubbles: true, cancelable: true }));
    window.fireDrag = fire;
    fire("dragover");
  });
  assert.ok(await page.locator("#drop-target").isVisible());
  await page.evaluate(() => window.fireDrag("drop"));
  await page.locator("#table-preview").waitFor();
  assert.ok(await page.locator("#drop-target").isHidden());
  assert.deepEqual(await page.locator(".sheet-name").allTextContents(), ["date", "sales", "price"]);
  assert.deepEqual(
    await page.locator(".sheet tbody tr").evaluateAll((rows) => rows.map((row) => [...row.cells].map((cell) => cell.textContent))),
    [["1", "2024-01-01", "10.5", "3"], ["2", "2024-01-02", "11", "4.25"]],
  );
  assert.deepEqual(await page.locator("#target option").allTextContents(), ["sales", "price"]);
  await context.close();
});

test("a paste with decimal commas runs to verdicts", async () => {
  const { page, context } = await open();
  const table = pastedTable();
  await paste(page, table);
  await availability(page, "promo").selectOption("known_future");
  await page.click("#run-action");
  const view = await finished(page);
  assert.equal(view.status, "screened");
  assert.deepEqual(view.rows.map(({ driver }) => driver), ["promo", "price", "traffic"]);
  assert.equal(await page.locator(".verdicts tr[data-input] .chip").count(), 3);
  assert.equal(view.rows[0].verdict, "use");
  const [request] = await calls(page, "inspect");
  const sales = table.split("\n").slice(1).map((line) => Number(line.split("\t")[1].replace(",", ".")));
  assert.deepEqual(request.columns[0], { name: "sales", values: sales });
  await context.close();
});

// Privacy

const ATTEMPTS = { fetch: "/leak-fetch", post: "/leak-post", xhr: "/leak-xhr", socket: "/leak-socket", module: "/leak.mjs" };

/**
 * Every way in which a worker can open a connection, tried in the worker:
 * { outcomes: attempt -> "sent" or the error, refused: ["directive address"] }.
 */
const tryToReach = (worker, origin) => worker.evaluate(async ({ origin, paths }) => {
  const refused = [];
  const listen = ({ effectiveDirective, blockedURI }) => refused.push(`${effectiveDirective} ${blockedURI}`);
  self.addEventListener("securitypolicyviolation", listen);
  const at = (name) => origin + paths[name];
  const attempts = {
    fetch: () => fetch(at("fetch"), { mode: "no-cors" }),
    post: () => fetch(at("post"), { mode: "no-cors", method: "POST", body: "leak" }),
    xhr: () => new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.onload = resolve;
      xhr.onerror = () => reject(new Error("request error"));
      xhr.open("GET", at("xhr"));
      xhr.send();
    }),
    socket: () => new Promise((resolve, reject) => {
      const connection = new WebSocket(at("socket").replace("http", "ws"));
      connection.onopen = resolve;
      connection.onerror = () => reject(new Error("socket error"));
    }),
    // In a worker of its own, which must inherit the policy too: Firefox crashes on an import() that
    // Playwright evaluates in a worker, but not on one in the worker's own code.
    module: () => new Promise((resolve, reject) => {
      const code = `const refused = [];
        addEventListener("securitypolicyviolation", (event) => refused.push(event.effectiveDirective + " " + event.blockedURI));
        import(${JSON.stringify(at("module"))}).then(() => "sent", (error) => error.name)
          .then((outcome) => setTimeout(() => postMessage({ outcome, refused }), 200));`;
      const nested = new Worker(URL.createObjectURL(new Blob([code], { type: "text/javascript" })), { type: "module" });
      nested.onerror = () => reject(new Error("the nested worker did not start"));
      nested.onmessage = ({ data }) => {
        nested.terminate();
        refused.push(...data.refused);
        if (data.outcome === "sent") resolve();
        else reject(new Error(data.outcome));
      };
    }),
  };
  const outcomes = {};
  for (const [name, attempt] of Object.entries(attempts)) {
    outcomes[name] = await attempt().then(() => "sent", (error) => `failed: ${error.message}`);
  }
  // Violation events are queued as tasks, so they may follow the rejected promise.
  await new Promise((resolve) => setTimeout(resolve, 200));
  self.removeEventListener("securitypolicyviolation", listen);
  return { outcomes, refused };
}, { origin, paths: ATTEMPTS });

test("positive control: a worker cannot reach a second origin", async (t) => {
  const folder = await mkdtemp(join(tmpdir(), "second-origin-"));
  await writeFile(join(folder, "index.html"), "<!doctype html><title>No policy</title>");
  try {
    for (const name of Object.keys(BROWSERS)) {
      await t.test(name, async (each) => {
        const [other, third] = await Promise.all([serve(folder), serve(folder)]);
        each.after(() => Promise.all([other.close(), third.close()]));
        const { page, context } = await open({}, name);
        // The answer to a real call shows that this is the engine's own worker, fully loaded.
        await page.evaluate(async () => { await (await import("/js/engine.mjs")).exampleTable(); });
        const workers = page.workers();
        assert.equal(workers.length, 1);
        assert.match(workers[0].url(), /^blob:/);

        const { outcomes, refused } = await tryToReach(workers[0], other.origin);
        assert.deepEqual(Object.entries(outcomes).filter(([, outcome]) => outcome === "sent"), []);
        // Refused by the policy, and not failed for another reason such as a wrong address.
        const unexplained = Object.values(ATTEMPTS).filter((path) => !refused.some((line) =>
          /^(connect|script)-src/.test(line) && line.includes(other.origin.slice("http".length) + path)));
        assert.deepEqual(unexplained, [], JSON.stringify({ outcomes, refused }));
        assert.deepEqual(other.log, []);
        assert.equal(other.connections(), 0);

        // The same attempts from a page without the policy arrive, so the second server would have noticed.
        const free = await context.newPage();
        await free.goto(`${other.origin}/`);
        const [worker] = await Promise.all([
          free.waitForEvent("worker"),
          free.evaluate(() => { window.held = new Worker(URL.createObjectURL(new Blob(["self.onmessage = () => {};"]))); }),
        ]);
        await tryToReach(worker, third.origin);
        const arrived = new Set(third.log.map(({ url }) => url));
        assert.deepEqual(Object.values(ATTEMPTS).filter((path) => !arrived.has(path)), []);
        await context.close();
      });
    }
  } finally {
    await rm(folder, { recursive: true });
  }
});

const SENTINELS = ["zqsales", "zqpromo", "zqprice", "73519", "84627", "95831"];
/** 73519,25 and the like; larger than any port number, so none can appear in a header by chance. */
function sentinelTable(rows = 200) {
  const lines = ["zqsales\tzqpromo\tzqprice"];
  for (let row = 0; row < rows; row += 1) {
    lines.push(`73519,${10 + ((row * 37) % 89)}\t84627,${10 + ((row * 53) % 83)}\t95831,${10 + ((row * 29) % 79)}`);
  }
  return lines.join("\n");
}

const sentinelRuns = new Map();
/** One finished run of the sentinel table per browser: page, context, the browser's requests, the server's log. */
function sentinelRun(name) {
  if (!sentinelRuns.has(name)) {
    sentinelRuns.set(name, (async () => {
      const own = await serve(join(repoRoot, "outputs/site"));
      servers.push(own);
      const context = await (await launched(name)).newContext();
      const { page, seen } = await openSite(context, own.origin);
      // Typed, because Firefox gives a page no data from a paste event made by a script.
      await page.click("#paste-action");
      await page.fill("#paste-area", sentinelTable());
      await page.click("#paste-read");
      await page.click("#run-action");
      const view = await finished(page);
      return { page, context, seen, own, view };
    })());
  }
  return sentinelRuns.get(name);
}

/** What is wrong with a request, if anything. */
function faults({ method, url, headers, body }, origin) {
  const { origin: target, search, hash } = new URL(url, origin);
  const text = JSON.stringify([url, headers]).toLowerCase();
  return [
    method !== "GET" && `method ${method}`, target !== origin && "another origin", (search || hash) && "query",
    body && "body", ...SENTINELS.filter((word) => text.includes(word)).map((word) => `carries ${word}`),
  ].filter(Boolean).map((fault) => `${url}: ${fault}`);
}

test("no request carries table data", async (t) => {
  for (const name of Object.keys(BROWSERS)) {
    await t.test(name, async () => {
      const { page, seen, own, view } = await sentinelRun(name);
      assert.deepEqual(view.rows.map(({ driver }) => driver), ["zqpromo", "zqprice"]);
      const [request] = await calls(page, "inspect");
      assert.ok(SENTINELS.every((word) => JSON.stringify(request).includes(word)), "the table did not reach the engine");

      const requested = seen.requests.filter(({ url }) => !/^(blob|data):/.test(url));
      assert.ok(own.log.some(({ url }) => url.endsWith("/pyodide.asm.wasm")), "the server did not see the engine load");
      assert.ok(requested.length > 0);
      assert.deepEqual(own.log.flatMap((entry) => faults(entry, own.origin)), []);
      assert.deepEqual(requested.flatMap((entry) => faults(entry, own.origin)), []);

      // The check itself notices a leak from the worker that held the table.
      const clean = own.log.length;
      await page.workers()[0].evaluate((origin) =>
        fetch(`${origin}/?zqsales=73519`, { method: "POST", body: "84627" }), own.origin);
      const leaks = own.log.slice(clean).flatMap((entry) => faults(entry, own.origin)).map((line) => line.split(": ")[1]);
      assert.deepEqual(leaks, ["method POST", "query", "body", "carries zqsales", "carries 73519"]);
    });
  }
});

test("nothing is stored after a run", async () => {
  const { page, context } = await sentinelRun("chromium");
  assert.deepEqual(await context.cookies(), []);
  const stored = await page.evaluate(async () => ({
    cookie: document.cookie,
    local: Object.keys(localStorage),
    session: Object.keys(sessionStorage),
    databases: (await indexedDB.databases()).map(({ name }) => name),
    caches: await caches.keys(),
    serviceWorkers: (await navigator.serviceWorker.getRegistrations()).length,
  }));
  assert.deepEqual(stored, { cookie: "", local: [], session: [], databases: [], caches: [], serviceWorkers: 0 });
});

// Keyboard and layout

test("keyboard alone completes the example", async () => {
  const { page, context } = await open({ viewport: { width: 1280, height: 900 } });
  const tabTo = async (find, limit = 60) => {
    for (let press = 0; press < limit; press += 1) {
      await page.keyboard.press("Tab");
      const state = await page.evaluate((source) => {
        const node = document.activeElement;
        const { outlineStyle, outlineWidth } = getComputedStyle(node);
        return {
          found: node.matches(source.selector) && (!source.text || node.textContent.includes(source.text)),
          outlined: outlineStyle !== "none" && parseFloat(outlineWidth) > 0, node: node.outerHTML.slice(0, 80),
        };
      }, find);
      assert.ok(state.outlined, `no visible focus on ${state.node}`);
      if (state.found) return;
    }
    assert.fail(`Tab does not reach ${JSON.stringify(find)}`);
  };
  await tabTo({ selector: "#example-action" });
  await page.keyboard.press("Enter");
  await finished(page);
  assert.equal(await page.locator(".verdicts tr[data-input]").count(), 7);
  assert.equal(await page.evaluate(() => document.activeElement.id), "verdicts-title");

  await tabTo({ selector: "summary", text: strings.detailsAction });
  await page.keyboard.press("Enter");
  assert.ok(await page.locator(".verdicts details").first().evaluate((node) => node.open));
  await tabTo({ selector: "button", text: strings.downloadChecklist });
  const [download] = await Promise.all([page.waitForEvent("download"), page.keyboard.press("Enter")]);
  assert.equal(download.suggestedFilename(), strings.checklistFile);
  await context.close();
});

/** Visible controls that are cut off sideways or covered by something else. */
const unreachable = (page) => page.evaluate(() => {
  const faulty = [];
  for (const node of document.querySelectorAll("button, select, input, textarea, summary, a[href]")) {
    if (!node.checkVisibility()) continue;
    node.scrollIntoView({ block: "center", behavior: "instant" });
    const { left, right, top, width, height } = node.getBoundingClientRect();
    const hit = document.elementFromPoint(left + width / 2, top + height / 2);
    if (left < 0 || right > innerWidth || !(node.contains(hit) || hit?.contains(node))) faulty.push(node.id || node.textContent);
  }
  return faulty;
});

test("usable at 390 px", async () => {
  const { page, context } = await open({ viewport: { width: 390, height: 844 } });
  const check = async (state, target = page) => {
    assert.ok(await overflow(target) <= 0, `${state}: ${await overflow(target)} px too wide`);
    assert.deepEqual(await unreachable(target), [], state);
  };
  await check("empty page");
  await paste(page, pastedTable());
  await availability(page, "price").selectOption("delayed");
  await delayOf(page, "price").fill("5");
  await page.click("#advanced summary");
  await check("table and options");
  await context.close();

  const { page: example } = await finishedExample();
  const { width, height } = example.viewportSize();
  await example.setViewportSize({ width: 390, height: 844 });
  await example.locator(".verdicts summary").first().click();
  await check("example results", example);
  await example.setViewportSize({ width, height });
});

// Times are recorded, never asserted: they depend on the machine and on what else it is doing.

test("example timings are recorded", async () => {
  const load = loadavg()[0];
  const measure = async (cores, first = null) => {
    const runs = first ? [first] : [];
    while (runs.length < RUNS) {
      const run = await timedExample(cores);
      await run.context.close();
      runs.push(run);
    }
    const summary = (key) => {
      const seconds = runs.map((run) => run[key]);
      return { runs: seconds, median: seconds.toSorted((a, b) => a - b)[Math.floor(RUNS / 2)] };
    };
    return { workers: runs[0].workers, engine_start_s: summary("engineStart"), last_verdict_s: summary("lastVerdict") };
  };
  const pool = await measure(undefined, await finishedExample());
  const oneWorker = await measure(2);
  assert.equal(oneWorker.workers, 1);
  const report = {
    note: "Built-in example, cold start in a new browser context. Files are served locally, so download time is hidden.",
    machine: { os: process.platform, arch: process.arch, cpu: cpus()[0].model, cpu_count: cpus().length },
    browser: `chromium ${(await launched("chromium")).version()} (headless)`,
    load_average_before: Number(load.toFixed(1)),
    one_worker: oneWorker,
    pool,
  };
  await mkdir(join(repoRoot, "outputs/site-tests"), { recursive: true });
  await writeFile(join(repoRoot, "outputs/site-tests/timings.json"), `${JSON.stringify(report, null, 2)}\n`);
});
