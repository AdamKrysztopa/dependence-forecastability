import { strings } from "./strings.mjs";

const MAX_WORKERS = 3;
const LOW_MEMORY_GB = 4;
const at = (path) => new URL(`../${path}`, import.meta.url).href;

/** A worker that is lost. Its work is repeated once on a single fresh worker. */
class EngineFailure extends Error {}

const workers = [];
let example = null;
let size = null;
let lastView = null;

// For automated tests: read-only, in memory.
globalThis.__screen = Object.freeze({ lastView: () => lastView });

// Workers

/**
 * Start a worker from a blob. A worker started from an ordinary address would not inherit the
 * page's policy, and could then reach other servers.
 */
function startWorker() {
  // Not a static import: the browser would hold that to worker-src, which allows blobs only.
  const source = `import(${JSON.stringify(at("js/worker.mjs"))})
    .catch((error) => postMessage({ failure: String(error) }));`;
  const address = URL.createObjectURL(new Blob([source], { type: "text/javascript" }));
  const thread = new Worker(address, { type: "module" });
  const calls = new Map();
  let lastId = 0;
  let ended = null;

  const expect = (id) => new Promise((resolve, reject) => { calls.set(id, { resolve, reject }); });
  const worker = {
    loaded: false,
    // The worker answers call 0 by itself once it has loaded.
    ready: expect(0),
    async call(kind, payload) {
      // The worker drops messages that arrive before it has loaded.
      await worker.ready;
      if (ended) throw ended;
      lastId += 1;
      const answer = expect(lastId);
      thread.postMessage({ id: lastId, kind, payload });
      return answer;
    },
    end(error) {
      if (ended) return;
      ended = error;
      thread.terminate();
      URL.revokeObjectURL(address);
      workers.splice(workers.indexOf(worker), 1);
      for (const { reject } of calls.values()) reject(error);
      calls.clear();
    },
  };
  // A worker that is loaded ahead of need may fail before anyone waits for it.
  worker.ready.catch(() => {});

  const fail = (detail) => {
    console.error("Analysis engine:", detail);
    worker.end(new EngineFailure(worker.loaded ? strings.engineErrors.stopped : strings.engineErrors.start));
  };
  thread.onerror = (event) => {
    event.preventDefault();
    fail(event.message);
  };
  thread.onmessage = ({ data: { id, reply, failure } }) => {
    if (failure !== undefined) {
      fail(failure);
      return;
    }
    if (id === 0) worker.loaded = true;
    calls.get(id).resolve(reply);
    calls.delete(id);
  };
  workers.push(worker);
  return worker;
}

const firstWorker = () => workers[0] ?? startWorker();

function stopWorkers(error) {
  for (const worker of [...workers]) worker.end(error);
}

function poolSize(inputs) {
  if (navigator.deviceMemory <= LOW_MEMORY_GB) return 1;
  return Math.max(1, Math.min(MAX_WORKERS, (navigator.hardwareConcurrency ?? 2) - 1, inputs));
}

/** Call the bridge. The answer stays JSON text, so that parts reach `present` unchanged. */
async function ask(worker, kind, payload = "") {
  const { ok, payload_json: answer, error } = JSON.parse(await worker.call(kind, payload));
  if (ok) return answer;
  // Running out of memory inside Python is reported as an internal error.
  if (error.code === "internal_error") throw new EngineFailure(error.message);
  throw new Error(error.message);
}

/** task(retrying) */
async function withRetry(task) {
  try {
    return await task(false);
  } catch (error) {
    if (!(error instanceof EngineFailure)) throw error;
    stopWorkers(error);
  }
  try {
    return await task(true);
  } catch (error) {
    if (error instanceof EngineFailure) stopWorkers(error);
    throw error;
  }
}

// One run

function requestFor(request, name) {
  return {
    ...request,
    columns: request.columns.filter((column) => column.name === request.target || column.name === name),
    availability: { [name]: request.availability[name] },
  };
}

const present = async (worker, parts) => JSON.parse(await ask(worker, "present", `[${parts.join(",")}]`));

async function presentRun(worker, run) {
  const parts = run.names.filter((name) => run.parts.has(name)).map((name) => run.parts.get(name));
  const view = await present(worker, parts);
  // Two workers can answer out of order; an older view must not replace a newer one.
  if (parts.length <= run.shown) return;
  run.shown = parts.length;
  run.view = view;
  run.onProgress({ phase: "screening", done: parts.length, total: run.names.length, view });
}

async function work(worker, first, run, queue) {
  try {
    // A worker takes an input only when it can start on it.
    await worker.ready;
  } catch (error) {
    // An extra worker that does not load holds no work, so the others carry on without it.
    if (worker !== first && error instanceof EngineFailure) return;
    throw error;
  }
  while (queue.length) {
    const name = queue.shift();
    run.parts.set(name, await ask(worker, "screen", JSON.stringify(requestFor(run.request, name))));
    await presentRun(worker, run);
    if (run.shown === run.names.length) run.finish();
  }
}

async function screenOnce(run, limit) {
  const progress = (phase) => run.onProgress({ phase, done: run.parts.size, total: run.names.length });
  const first = firstWorker();
  if (!first.loaded) progress("loading");
  await first.ready;
  progress("screening");

  const report = JSON.parse(await ask(first, "inspect", JSON.stringify(run.request)));
  if (!report.runnable) {
    return present(first, [await ask(first, "screen", JSON.stringify(run.request))]);
  }

  const queue = run.names.filter((name) => !run.parts.has(name));
  if (!queue.length) {
    await presentRun(first, run);
    return run.view;
  }
  // The other workers start only now, when the browser has the runtime in its cache.
  const wanted = Math.min(limit, queue.length);
  while (workers.length < wanted) startWorker();
  try {
    await new Promise((resolve, reject) => {
      // Do not wait for a worker that is still loading when the last input is done.
      run.finish = resolve;
      Promise.all(workers.slice(0, wanted).map((worker) => work(worker, first, run, queue))).then(resolve, reject);
    });
  } catch (error) {
    queue.length = 0;
    throw error;
  }
  return run.view;
}

// Interface

/** Start loading the engine ahead of the first request. */
export function prepare() {
  firstWorker();
}

/** Bytes that the first visit downloads, or null if unknown. */
export function downloadSize() {
  size ??= fetch(at("runtime.lock.json"))
    .then(async (response) => (response.ok ? (await response.json()).total_bytes : null))
    .catch(() => null);
  return size;
}

/** TableScreenRequest -> InputCheckReport */
export function inspectTable(request) {
  return withRetry(async () => JSON.parse(await ask(firstWorker(), "inspect", JSON.stringify(request))));
}

/**
 * TableScreenRequest -> TableScreenView, also for a refused table.
 * onProgress({ phase: "loading" | "screening", done, total, view? }); view is a partial TableScreenView.
 */
export async function screenTable(request, onProgress = () => {}) {
  const run = {
    request, onProgress, parts: new Map(), shown: 0, view: null,
    names: request.columns.map(({ name }) => name).filter((name) => name !== request.target),
  };
  try {
    lastView = await withRetry((retrying) => screenOnce(run, retrying ? 1 : poolSize(run.names.length)));
    return lastView;
  } finally {
    // Each worker holds several hundred megabytes. One stays, so that the next run starts at once.
    for (const worker of workers.slice(1)) worker.end(new DOMException("Not needed", "AbortError"));
  }
}

/** -> ExampleTable */
export async function exampleTable() {
  example ??= await withRetry(async () => JSON.parse(await ask(firstWorker(), "example")));
  return example;
}

/**
 * Stops all work; whatever was waiting rejects with an error named "AbortError".
 * A busy worker can only be ended, so a fresh one is loaded for the next run.
 */
export async function cancel() {
  stopWorkers(new DOMException("Stopped", "AbortError"));
  startWorker();
}
