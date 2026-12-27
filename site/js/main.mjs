import { cancel, downloadSize, exampleTable, prepare, screenTable } from "./engine.mjs";
import { parseTable, TableParseError } from "./parse_table.mjs";
import { fill, strings } from "./strings.mjs";
import { tableCsv } from "./table_csv.mjs";
import {
  applyStrings, createRuler, renderResult, renderSheet, renderTableSummary, showMessage,
} from "./view.mjs";

const DEFAULT_MAX_LAG = 40;
const MAX_LAG_LIMIT = 400;
const EMPTY_VIEW = { status: "screened", rows: [], withheld: [], result: {} };
const byId = (id) => document.getElementById(id);

const state = {
  table: null,
  example: null,
  target: null,
  horizon: 7,
  maxLag: DEFAULT_MAX_LAG,
  maxLagChosen: false,
  maxLagLimit: MAX_LAG_LIMIT,
  trend: true,
  options: new Map(),
  run: null,
  shown: null,
};
let ruler = null;
let loads = 0;

const isCount = (value) => Number.isInteger(value) && value >= 1;
const smallestMaxLag = () => Math.max(state.horizon, 7);

// Step 1

function loadTable(table, example = null) {
  stopRun();
  Object.assign(state, {
    table, example, target: table.columns[0].name, horizon: 7, maxLag: DEFAULT_MAX_LAG,
    maxLagChosen: false, trend: true, shown: null,
    options: new Map(table.columns.map(({ name }) => [name, { role: "past_only", delay: 1 }])),
  });
  if (example) {
    const { request } = example;
    Object.assign(state, {
      target: request.target, horizon: request.horizon, maxLag: request.max_lag,
      maxLagChosen: true, trend: request.trend_removal !== "none",
    });
    for (const [name, { role, publication_delay: delay }] of Object.entries(request.availability)) {
      state.options.set(name, { role, delay: delay || 1 });
    }
  }

  showMessage(byId("table-error"), null);
  renderTableSummary(byId("table-summary"), table);
  renderSheet(byId("sheet"), table);
  byId("paste-panel").hidden = true;
  byId("paste-area").value = "";
  byId("table-preview").hidden = false;
  byId("example-loaded").hidden = !example;

  byId("target").replaceChildren(...table.columns.map(({ name }) => new Option(name, name)));
  byId("target").value = state.target;
  byId("horizon").value = state.horizon;
  byId("trend").checked = state.trend;
  ruler = createRuler(byId("ruler"), table.columns.map(({ name }) => name), (name, option) => {
    state.options.set(name, option);
    refreshSetup();
  });
  byId("step-setup").hidden = false;
  byId("step-verdicts").hidden = true;
  byId("result").replaceChildren();
  refreshSetup();
  byId("table-title").focus();
}

function readTable(input) {
  loads += 1;
  try {
    loadTable(parseTable(input));
  } catch (error) {
    if (!(error instanceof TableParseError)) throw error;
    const { code, column, row, details } = error;
    failTable(fill(strings.parseErrors[code], { ...details, column, row }));
  }
}

function failTable(text) {
  stopRun();
  state.table = null;
  state.example = null;
  showMessage(byId("table-error"), text, strings.parseErrorTitle);
  byId("table-preview").hidden = true;
  byId("paste-panel").hidden = false;
  byId("step-setup").hidden = true;
  byId("step-verdicts").hidden = true;
  byId("table-error").scrollIntoView({ block: "nearest" });
}

async function readFile(file) {
  if (!file) return;
  loads += 1;
  const load = loads;
  const bytes = new Uint8Array(await file.arrayBuffer());
  if (load === loads) readTable(bytes);
}

async function loadExample() {
  const started = performance.now();
  loads += 1;
  const load = loads;
  stopRun();
  const button = byId("example-action");
  button.disabled = true;
  showLoading(byId("example-status"));
  try {
    const example = await exampleTable();
    if (load !== loads) return;
    const { columns } = example.request;
    loadTable({ columns, dateColumn: null, ignored: [], rowCount: columns[0].values.length }, example);
    run(started);
  } catch (error) {
    if (load !== loads) return;
    showMessage(byId("table-error"), fill(strings.engineFailed, { message: error.message }));
    byId("table-error").scrollIntoView({ block: "nearest" });
  } finally {
    byId("example-status").textContent = "";
    button.disabled = false;
  }
}

async function showLoading(node) {
  node.textContent = strings.progressLoading;
  const bytes = await downloadSize();
  if (bytes === null || node.textContent !== strings.progressLoading) return;
  node.textContent = fill(strings.progressLoadingSize, { megabytes: Math.round(bytes / 1e6) });
}

function openPasteArea() {
  prepare();
  byId("paste-panel").hidden = false;
  byId("paste-area").focus();
}

// Step 2

function refreshSetup() {
  if (!state.maxLagChosen) {
    state.maxLag = Math.min(MAX_LAG_LIMIT, Math.max(DEFAULT_MAX_LAG, state.horizon || 0));
  }
  const maxLag = byId("max-lag");
  if (document.activeElement !== maxLag) maxLag.value = Number.isNaN(state.maxLag) ? "" : state.maxLag;
  if (isCount(state.horizon)) {
    maxLag.min = smallestMaxLag();
    byId("max-lag-help").textContent =
      `${fill(strings.maxLagHelp, { minimum: smallestMaxLag() })} ${fill(strings.maxLagLimit, { maximum: MAX_LAG_LIMIT })}`;
    ruler.update(state);
  }
  if (isCount(state.maxLag)) {
    byId("trend-help").textContent = fill(strings.trendHelp, { window: Math.max(2 * state.maxLag, 28) });
  }
  showMessage(byId("setup-error"), null);
  byId("stale-notice").hidden = !state.shown || state.shown === JSON.stringify(buildRequest());
}

const testedInputs = () => state.table.columns
  .map(({ name }) => name)
  .filter((name) => name !== state.target && state.options.get(name).role !== "skip");

/** The first problem as { text, control }, or null. */
function setupProblem() {
  if (!isCount(state.horizon)) return { text: strings.setupErrors.horizon, control: byId("horizon") };
  if (state.horizon > MAX_LAG_LIMIT) {
    return { text: fill(strings.setupErrors.horizonLimit, { maximum: MAX_LAG_LIMIT }), control: byId("horizon") };
  }
  if (!isCount(state.maxLag) || state.maxLag < smallestMaxLag()) {
    const text = fill(strings.setupErrors.maxLag, { minimum: smallestMaxLag() });
    return { text, control: byId("max-lag") };
  }
  if (state.maxLag > MAX_LAG_LIMIT) {
    return { text: fill(strings.setupErrors.maxLagLimit, { maximum: MAX_LAG_LIMIT }), control: byId("max-lag") };
  }
  const inputs = testedInputs();
  if (!inputs.length) return { text: strings.setupErrors.noInputs };
  const late = inputs.find((name) => {
    const { role, delay } = state.options.get(name);
    return role === "delayed" && !isCount(delay);
  });
  return late ? { text: fill(strings.setupErrors.delay, { name: late }) } : null;
}

/** A TableScreenRequest. Settings the page does not offer are left to the package defaults. */
function buildRequest() {
  const inputs = testedInputs();
  const sent = new Set([state.target, ...inputs]);
  return {
    ...state.example?.request,
    columns: state.table.columns.filter(({ name }) => sent.has(name)),
    target: state.target,
    horizon: state.horizon,
    availability: Object.fromEntries(inputs.map((name) => {
      const { role, delay } = state.options.get(name);
      return [name, { role, publication_delay: role === "delayed" ? delay : 0 }];
    })),
    max_lag: state.maxLag,
    trend_removal: state.trend ? "trailing_mean" : "none",
  };
}

// Step 3

/** started: time of the click that led to this run. */
async function run(started) {
  const problem = setupProblem();
  showMessage(byId("setup-error"), problem?.text);
  if (problem) {
    if (problem.control?.id === "max-lag") byId("advanced").open = true;
    problem.control?.focus();
    return;
  }
  stopRun();
  const request = buildRequest();
  const signature = JSON.stringify(request);
  // The known answers hold only for the settings the example was built with.
  const example = state.example && signature === JSON.stringify(state.example.request) ? state.example : null;
  const names = Object.keys(request.availability);
  const current = {
    screeningFrom: null, view: EMPTY_VIEW,
    draw(stopped = false) {
      const finished = new Set([...this.view.rows, ...this.view.withheld].map(({ driver }) => driver));
      const pending = names.filter((name) => !finished.has(name));
      if (pending.length) renderResult(byId("result"), this.view, { example, pending, stopped });
    },
  };
  state.run = current;
  state.shown = null;

  byId("step-verdicts").hidden = false;
  byId("stale-notice").hidden = true;
  byId("result").replaceChildren();
  showMessage(byId("run-error"), null);
  byId("progress").hidden = false;
  byId("run-action").disabled = true;
  const bar = byId("progress-bar");
  bar.removeAttribute("value");
  byId("run-status").textContent = "";
  current.draw();
  byId("verdicts-title").focus();

  const onProgress = ({ phase, done = 0, total = names.length, view }) => {
    if (state.run !== current) return;
    if (phase === "loading") {
      bar.removeAttribute("value");
      showLoading(byId("run-status"));
      return;
    }
    current.screeningFrom ??= performance.now();
    bar.max = total;
    bar.value = done;
    byId("run-status").textContent = fill(strings.progressScreening, { done, total });
    if (view?.status === "screened") {
      current.view = view;
      current.draw();
    }
  };

  try {
    const view = await screenTable(request, onProgress);
    if (state.run !== current) return;
    const timing = {
      total: (performance.now() - started) / 1000,
      engine: (current.screeningFrom - started) / 1000,
    };
    renderResult(byId("result"), view, { example, timing, actions: resultActions(view, request) });
    state.shown = signature;
    byId("stale-notice").hidden = signature === JSON.stringify(buildRequest());
    endRun(view.status === "screened" ? strings.progressDone : "");
  } catch (error) {
    if (state.run !== current) return;
    endRun("");
    byId("result").replaceChildren();
    showMessage(byId("run-error"), fill(strings.engineFailed, { message: error.message }));
  }
}

function endRun(status) {
  state.run = null;
  byId("progress").hidden = true;
  byId("run-action").disabled = false;
  byId("run-status").textContent = status;
}

function stopRun() {
  if (!state.run) return;
  state.run.draw(true);
  endRun(strings.progressStopped);
  // The run's own promise reports the outcome; a failed cancel has nothing to add.
  Promise.resolve(cancel()).catch(() => {});
}

function resultActions(view, request) {
  const download = (name, type, text) => {
    const url = URL.createObjectURL(new Blob([text], { type }));
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  };
  return {
    downloadChecklist: () => download(strings.checklistFile, "text/markdown", view.checklist_markdown),
    downloadResult: () => download(strings.resultFile, "application/json", JSON.stringify(view.result, null, 2)),
    downloadTable: () => download(strings.tableFile, "text/csv", tableCsv(request)),
    async copyCall() {
      try {
        await navigator.clipboard.writeText(view.python_call);
        return true;
      } catch {
        return false;
      }
    },
  };
}

// Events

const isField = (node) => node instanceof Element && node.matches("input, select, textarea");

function listen() {
  byId("paste-action").addEventListener("click", openPasteArea);
  byId("file-action").addEventListener("click", () => {
    prepare();
    byId("file-input").click();
  });
  byId("example-action").addEventListener("click", loadExample);
  byId("file-input").addEventListener("change", ({ target }) => {
    readFile(target.files[0]);
    target.value = "";
  });

  const area = byId("paste-area");
  area.addEventListener("input", () => { byId("paste-read").hidden = !area.value.trim(); });
  byId("paste-read").addEventListener("click", () => readTable(area.value));
  document.addEventListener("paste", (event) => {
    if (isField(event.target) && event.target !== area) return;
    const { files } = event.clipboardData;
    const text = event.clipboardData.getData("text/plain");
    if (!text && !files.length) return;
    event.preventDefault();
    prepare();
    if (text) readTable(text);
    else readFile(files[0]);
  });

  const drop = byId("drop-target");
  const hasFile = (event) => event.dataTransfer?.types.includes("Files");
  document.addEventListener("dragover", (event) => {
    if (!hasFile(event)) return;
    event.preventDefault();
    drop.hidden = false;
  });
  document.addEventListener("dragleave", (event) => { if (!event.relatedTarget) drop.hidden = true; });
  document.addEventListener("drop", (event) => {
    if (!hasFile(event)) return;
    event.preventDefault();
    drop.hidden = true;
    prepare();
    readFile(event.dataTransfer.files[0]);
  });

  byId("target").addEventListener("change", ({ target }) => {
    state.target = target.value;
    refreshSetup();
  });
  byId("horizon").addEventListener("input", ({ target }) => {
    state.horizon = target.value === "" ? NaN : Number(target.value);
    refreshSetup();
  });
  byId("trend").addEventListener("change", ({ target }) => {
    state.trend = target.checked;
    refreshSetup();
  });
  byId("max-lag").addEventListener("input", ({ target }) => {
    state.maxLagChosen = target.value !== "";
    state.maxLag = state.maxLagChosen ? Number(target.value) : NaN;
    refreshSetup();
  });
  byId("max-lag").addEventListener("blur", refreshSetup);
  byId("run-action").addEventListener("click", () => run(performance.now()));
  byId("stop-action").addEventListener("click", () => {
    stopRun();
    byId("run-action").focus();
  });
}

applyStrings(document);
listen();
