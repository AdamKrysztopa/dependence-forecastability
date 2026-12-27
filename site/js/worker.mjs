// Runs only inside the blob worker that engine.mjs starts.
const PACKAGES = [
  "numpy", "scipy", "scikit-learn", "pandas", "pydantic", "joblib", "threadpoolctl", "pyyaml",
];
const FUNCTIONS = {
  inspect: "inspect_table", screen: "screen_table", present: "present_screens", example: "example_table",
};

// A blob has no usable base, so every address is made absolute from this module's own.
const at = (path) => new URL(`../${path}`, import.meta.url).href;

async function wheelAddress() {
  const response = await fetch(at("build.json"), { cache: "no-cache" });
  if (!response.ok) throw new Error(`build.json: HTTP ${response.status}`);
  return at(`wheels/${(await response.json()).wheel}`);
}

/**
 * Repeat a failed download, and return a promise that rejects when a file cannot be had at all.
 * Chromium's in-memory cache, used in private windows, fails some reads when several workers load
 * at once (ERR_CACHE_WRITE_FAILURE), and Pyodide waits forever if its WebAssembly file is lost.
 */
function guardDownloads() {
  const download = self.fetch.bind(self);
  return new Promise((_, reject) => {
    self.fetch = async (address, options) => {
      let lost;
      for (const cache of ["default", "default", "no-store"]) {
        try {
          const response = await download(address, { cache, ...options });
          const { status, statusText, headers } = response;
          // Read to the end here, because a download can also break off half-way.
          return new Response(await response.arrayBuffer(), { status, statusText, headers });
        } catch (error) {
          lost = error;
        }
      }
      reject(lost);
      throw lost;
    };
  });
}

async function loadBridge() {
  const { loadPyodide } = await import(at("pyodide/pyodide.mjs"));
  const [python, wheel] = await Promise.all([loadPyodide({ indexURL: at("pyodide/") }), wheelAddress()]);
  const quiet = { messageCallback() {} };
  await python.loadPackage(PACKAGES, quiet);
  await python.loadPackage(wheel, quiet);
  return python.pyimport("forecastability.adapters.browser_bridge");
}

try {
  const lost = guardDownloads();
  const bridge = await Promise.race([loadBridge(), lost]);
  self.onmessage = ({ data: { id, kind, payload } }) => {
    try {
      self.postMessage({ id, reply: bridge[FUNCTIONS[kind]](payload) });
    } catch (error) {
      self.postMessage({ failure: String(error) });
    }
  };
  self.postMessage({ id: 0 });
} catch (error) {
  self.postMessage({ failure: String(error) });
}
